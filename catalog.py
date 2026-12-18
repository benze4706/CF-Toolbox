"""Source catalog, discovery, per-network quality and durable snapshots."""
import hashlib
import json
import re
import time
import ipaddress
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, urldefrag
import settings as cfg
import storage
from endpoints import parse


def key(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def path():
    return storage.ROOT/'catalog.json'


def state():
    return cfg.load(path(),dict(versions=[],profiles={},pages={},last=0,mode='手动',url=''))


def store(data):
    cfg.save(path(),data)


def public(url):
    u=urlsplit(url)
    host=u.hostname or ''
    if u.scheme not in ('http','https') or not host or u.username is not None or u.fragment or u.query:
        return False
    try:
        ip=ipaddress.ip_address(host)
        return ip.is_global and not ip.is_multicast
    except ValueError:
        return bool(re.fullmatch(r'[A-Za-z0-9.-]+\.[A-Za-z]{2,}',host)) and not host.endswith(('.local','.localhost'))


def import_urls(text,group,sources):
    """Validate the entire paste before changing the local source list."""
    if group not in cfg.SOURCES:
        raise ValueError('请选择来源分组')
    result=dict(sources)
    count=duplicates=0
    for number,line in enumerate(text.lstrip('\ufeff').splitlines(),1):
        url=line.strip()
        if not url or url.startswith('#'):continue
        count+=1
        if count>2000:raise ValueError('每次最多导入 2000 条来源')
        try:
            u=urlsplit(url)
            if (len(url)>2048 or re.search(r'[\s\\?#\x00-\x1f\x7f]',url)
                    or not public(url) or u.port==0 or u.netloc.endswith(':')
                    or '..' in u.hostname or u.hostname.startswith('.')):
                raise ValueError
        except ValueError:
            raise ValueError(f'第 {number} 行无效，请填写不含凭据、查询参数或片段的公开 HTTP(S) 地址') from None
        if url in result:
            duplicates+=1
        else:
            result[url]=dict(group=group,enabled=True)
    if not count:raise ValueError('请填写至少一条 URL')
    return result,count-duplicates,duplicates


def manifest(text):
    obj=json.loads(text)
    if not isinstance(obj,dict) or not obj or len(obj)>2000:
        raise ValueError('清单应为非空 URL 对象，最多 2000 条')
    out={}
    for url,d in obj.items():
        if not public(url) or not isinstance(d,dict) or d.get('group') not in cfg.SOURCES or type(d.get('enabled',True)) is not bool:
            raise ValueError('清单含无效 URL、分组或启用状态，已拒绝整份更新')
        out[url]=dict(group=d['group'],enabled=d.get('enabled',True))
    return out


def combine(sources, incoming):
    result={u:dict(d) for u,d in sources.items()}
    for u,d in result.items():
        if d.get('online'):
            d['retired']=u not in incoming
            if not d['retired']:
                d['group']=incoming[u]['group']
    for u,d in incoming.items():
        result.setdefault(u,dict(d,online=True,retired=False))
    return result


def persist(app, new):
    cfg.save(cfg.CONFIG,{u:d for u,d in new.items() if u not in app.session_urls})
    app.sources=new


def apply(app, incoming, rollback=False):
    s=state()
    merged=combine(app.sources,incoming)
    versions=s['versions']
    if not rollback and (not versions or versions[0]['data']!=incoming):
        s['versions']=([dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),data=incoming)]+versions)[:3]
    s['active']=incoming
    old=app.sources
    persist(app,merged)
    try:
        store(s)
    except OSError:
        persist(app,old)
        raise


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items=[]
        self.text=[]
        self.href=''
        self.label=[]
        self.hidden=False

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):
            self.hidden=True
        if tag=='a':
            self.href=dict(attrs).get('href') or ''
            self.label=[]

    def handle_data(self,s):
        if not self.hidden:
            self.text.append(s)
            if self.href:
                self.label.append(s)

    def handle_endtag(self,tag):
        if tag in ('script','style'):
            self.hidden=False
        if tag=='a' and self.href:
            self.items.append((self.href,' '.join(self.label).strip()))
            self.href=''


def discover(base,html,known):
    page=Links()
    page.feed(html)
    text='\n'.join(page.text)
    records={}
    for href,label in page.items+[(u,'') for u in re.findall(r'https?://[^\s<>"\']+',text)]:
        url=urldefrag(urljoin(base,href.strip())).url
        if not public(url) or not re.search(r'\.(txt|csv|json)$',url,re.I):
            continue
        if url in records:
            records[url]['times']+=1
            continue
        hint=(label+' '+urlsplit(url).path).lower()
        group='全球'
        for code,alias in [('hk','香港'),('jp','日本'),('sg','新加坡'),('kr','韩国'),('tw','台湾'),('us','美国'),('亚洲','亚洲')]:
            if alias in hint or re.search(r'(?<![a-z])'+code+r'(?![a-z])',hint):
                group=code
                break
        isp=next((v for k,v in [('移动','移动'),('电信','电信'),('联通','联通'),('cmcc','移动'),('ctcc','电信'),('cucc','联通')] if k in hint),'')
        if isp=='移动' and group=='全球':
            group='移动'
        records[url]=dict(group=group,enabled=True,name=label[:80],isp=isp,origin=base,
                          times=1,status='已有' if url in known else '新增')
    return records,parse(text)


def profile(s,network):
    return s['profiles'].setdefault(network or '未标注',{})


def available(sources,network,keys):
    metrics=profile(state(),network)
    urls=[u for u,d in sources.items() if d['enabled'] and not d.get('retired') and
          d['group'] in keys and metrics.get(key(u),{}).get('next',0)<=time.time()]
    return sorted(urls,key=lambda u:-metrics.get(key(u),{}).get('score',100))


def record(network, sets, origins, passed, failed):
    s=state()
    metrics=profile(s,network)
    freq=Counter(ip for data in sets.values() for ip in data)
    now=int(time.time())
    for k,data in sets.items():
        m=metrics.setdefault(k,{})
        m['tries']=m.get('tries',0)+1
        m['ok']=m.get('ok',0)+int(bool(data))
        m['size']=len(data)
        m['unique']=sum(freq[ip]==1 for ip in data)
        m['checked']=now
        prev=m.get('streak',0)
        m['streak']=0 if data else prev+1
        if data:
            digest=key('\n'.join(sorted(data)))
            if digest!=m.get('digest'):
                m.update(digest=digest,changed=now,changes=m.get('changes',0)+1)
            status='已恢复' if prev else ('低贡献' if not m['unique'] else '健康')
        else:
            m['score']=round(60*m['ok']/m['tries'])
            status='失效隔离' if prev>=2 else '不稳定'
        m['status']=status
        m['next']=now+{'失效隔离':86400,'不稳定':1800}.get(status,0) if not data else 0
    for ip in passed|failed:
        for k in origins.get(ip,[]):
            m=metrics.setdefault(k,{})
            m['tested']=m.get('tested',0)+1
            m['passed']=m.get('passed',0)+int(ip in passed)
    for m in metrics.values():
        if m.get('size'):
            m['score']=round(60*m['ok']/m['tries']+20*m['unique']/m['size']+20*(m.get('passed',0)/m['tested'] if m.get('tested') else .5))
    store(s)


def ratio(n,d):
    return f'{n/d:.1%}' if d else '—'


def metrics_row(m):
    n=m.get('size',0)
    unique=m.get('unique',0)
    return (m.get('status','未检'),m.get('score','—'),ratio(m.get('ok',0),m.get('tries',0)),n,unique,
            ratio(n-unique,n),ratio(m.get('passed',0),m.get('tested',0)),
            m.get('changes',0),time.strftime('%m-%d %H:%M',time.localtime(m['changed'])) if m.get('changed') else '—')


def cache(k,data):
    folder=storage.ROOT/'source-cache'
    folder.mkdir(exist_ok=True)
    cfg.atomic(folder/(k+'.txt'),'\n'.join(sorted(data)))
