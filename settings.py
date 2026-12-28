import os, json, tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parent
BASE='https://bestcf.pages.dev/'
SOURCES={r:[BASE+f'{p}/{r}.txt' for p in ('tiancheng','tiancheng2')] for r in ('hk','jp','sg','kr','tw','us')}
SOURCES['sg'].append(BASE+'gslege/SG.txt')
SOURCES['亚洲']=['https://raw.githubusercontent.com/burylove-baby/cf-ips/refs/heads/main/asia.txt']
SOURCES['移动']=['https://raw.githubusercontent.com/svip-s/cloudflare_ip/refs/heads/main/best_ips.txt','https://raw.githubusercontent.com/meishero/cf-bestip/refs/heads/main/best_ip_yidong.txt']
SOURCES['全球']=[BASE+p for p in ('wetest/ipv4.txt','uouin/all.txt','cfyes/ipv4.txt','tiancheng/all.txt','tiancheng2/all.txt','vvhan/ipv4.txt','zhixuanwang/ipv4-onlyip.txt')]+['https://raw.githubusercontent.com/ymyuuu/IPDB/refs/heads/main/BestCF/bestcfv4.txt','https://raw.githubusercontent.com/joname1/BestCFip/refs/heads/main/ipv4.txt']
SOURCES['全球'] += [BASE+x for x in ('xinyitang3/ipv4.txt','lzj/all.txt','gslege/Cfxyz.txt','cmliu/all.txt','nirevil/ipv4.txt')]
SOURCES['全球'] += ['https://raw.githubusercontent.com/'+x for x in ('yuanxiawan/cfipv4db/refs/heads/main/cfip.txt','yuanxiawan/ipscan-pages/refs/heads/main/output/ips.txt','LancelotRar/best-cf-ips/refs/heads/main/best-cf-ip-scanned-top400.txt','ahang39/router/refs/heads/main/all.txt','cdngogo/CFIP/refs/heads/main/best_ips.txt','bigshark1024/cfip/refs/heads/main/best_ips.txt','Romaluo/cf-ip/refs/heads/main/IP.txt','xianyuyimu/cfip/refs/heads/main/results/ip.txt')]
CONFIG=Path(__file__).resolve().parent/'sources.json'
DEFAULTS={u:k for k,urls in SOURCES.items() for u in urls}
CITIES=dict(zip('SIN NRT HND KIX HKG ICN GMP TPE KHH BKK KUL MNL CGK SGN HAN LAX SJC SFO SEA FRA AMS LHR CDG SYD BOM DEL'.split(),'新加坡 东京 东京 大阪 香港 首尔 首尔 台北 高雄 曼谷 吉隆坡 马尼拉 雅加达 胡志明 河内 洛杉矶 圣何塞 旧金山 西雅图 法兰克福 阿姆斯特丹 伦敦 巴黎 悉尼 孟买 德里'.split()))
ASIA=set('HKG NRT HND KIX SIN ICN GMP TPE KHH MNL BKK KUL CGK SGN HAN PNH VTE RGN MAA BOM DEL BLR HYD DAC CMB KTM KHI LHE ISB'.split())
REG={'hk':{'HKG'},'jp':{'NRT','HND','KIX','FUK','NGO','OKA','CTS'},'sg':{'SIN'},'kr':{'ICN','GMP','PUS'},'tw':{'TPE','KHH'},'us':set('LAX SJC SFO SEA PDX DEN DFW IAH ORD ATL MIA IAD EWR JFK BOS PHX LAS MSP DTW CLT SLC SAN AUS BNA MCI STL PHL PIT CLE RDU'.split())}

CITIES.update(FUK='福冈',NGO='名古屋',OKA='冲绳',CTS='札幌',PUS='釜山')
ASIA.update(*(REG[k] for k in ('hk','jp','sg','kr','tw')))
PREFS = ROOT/'settings.json'
DEFAULT = dict(gate_regions='',gate_each=False,gate_first=10801,gate_slots=3,gate_interval=60,mihomo='',engine='自动',gate_n=3,gate_limit=5,gate_rounds=3,gate_cc='', host='www.cloudflare.com', workers=50, region='亚洲', proxy='system', core='',
               dark_mode=False, update_channel='auto', network='默认网络',
               probe_timeout=4, probe_attempts=2, sample_count=500, sample_version=4, sample_port=443,
               node_name_template='{name}-{seq} · {colo}→{country} · {ms}ms')


def atomic(path, text):
    with tempfile.NamedTemporaryFile('w', encoding='utf8', dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(text,encoding='utf8')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def load(path, defaults):
    obj = defaults.copy()
    if path.exists():
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):
            raise ValueError('需要 JSON 对象')
        obj.update(data)
    return obj


def quarantine(path):
    """Keep an unreadable user file for recovery instead of overwriting it."""
    if not path.exists():
        return ''
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    for index in range(100):
        suffix='' if index==0 else f'-{index}'
        target=path.with_name(f'{path.name}.corrupt-{stamp}{suffix}')
        if not target.exists():
            try:
                os.replace(path,target)
                return str(target)
            except OSError:
                return ''
    return ''


def load_safe(path, defaults):
    """Load preferences with type checks; quarantine malformed JSON instead of crashing."""
    notes=[]
    obj=defaults.copy()
    if not path.exists():
        return obj,notes
    try:
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):
            raise ValueError('需要 JSON 对象')
    except (OSError,ValueError):
        saved=quarantine(path)
        try:save(path,obj)
        except OSError:pass
        return obj,[f'设置文件异常，已恢复默认；原文件已保留为 {saved or path.name}']
    validators={
          'gate_regions':lambda v:isinstance(v,str) and len(v)<=4096,
          'gate_each':lambda v:type(v) is bool,
          'gate_first':lambda v:type(v) is int and 1024<=v<=65535,
          'gate_slots':lambda v:type(v) is int and 1<=v<=10,
          'gate_interval':lambda v:type(v) is int and 10<=v<=3600,
          'mihomo':lambda v:isinstance(v,str) and len(v)<=4096,
          'engine':lambda v:v in ('自动','Mihomo','Xray'),
          'gate_n':lambda v:type(v) is int and 1<=v<=50,
          'gate_limit':lambda v:type(v) is int and 1<=v<=100,
          'gate_rounds':lambda v:type(v) is int and 2<=v<=10,
          'gate_cc':lambda v:isinstance(v,str) and len(v)<=1024,
        'host':lambda v:isinstance(v,str) and 0<len(v)<=253,
        'workers':lambda v:type(v) is int and 1<=v<=100,
        'region':lambda v:isinstance(v,str) and v in SOURCES,
        'proxy':lambda v:isinstance(v,str) and len(v)<=512,
        'core':lambda v:isinstance(v,str) and len(v)<=4096,
        'dark_mode':lambda v:type(v) is bool,
        'update_channel':lambda v:isinstance(v,str) and v in ('auto','stable','preview'),
        'network':lambda v:isinstance(v,str) and len(v)<=60,
        'probe_timeout':lambda v:type(v) is int and 1<=v<=20,
        'probe_attempts':lambda v:type(v) is int and 1<=v<=5,
        'sample_count':lambda v:type(v) is int and 1<=v<=100000,
        'sample_version':lambda v:v in (4,6),
        'sample_port':lambda v:type(v) is int and 1<=v<=65535,
        'node_name_template':lambda v:isinstance(v,str) and 0<len(v.strip())<=160,
    }
    for key,value in data.items():
        if key not in obj:
            continue
        check=validators.get(key)
        if check and not check(value):
            notes.append(f'设置项 {key} 无效，已使用默认值')
            continue
        obj[key]=value
    return obj,notes


def load_sources():
    data=load(CONFIG,{u:dict(group=k, enabled=True) for u,k in DEFAULTS.items()})
    for url, item in data.items():
        u=urlsplit(url)
        if (u.scheme not in ('http','https') or not u.hostname or not isinstance(item,dict)
            or item.get('group') not in SOURCES or type(item.get('enabled')) is not bool):
            raise ValueError('数据源配置格式错误')
    return data


def load_sources_safe():
    """Load source switches, preserving valid rows and isolating bad configuration."""
    defaults={u:dict(group=k,enabled=True) for u,k in DEFAULTS.items()}
    notes=[]
    if not CONFIG.exists():
        return defaults,notes
    try:
        data=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):
            raise ValueError('需要 JSON 对象')
    except (OSError,ValueError):
        saved=quarantine(CONFIG)
        try:save(CONFIG,defaults)
        except OSError:pass
        return defaults,[f'数据源配置异常，已恢复默认；原文件已保留为 {saved or CONFIG.name}']
    valid={}
    invalid=0
    for url,item in data.items():
        u=urlsplit(url)
        if (u.scheme in ('http','https') and u.hostname and isinstance(item,dict)
                and item.get('group') in SOURCES and type(item.get('enabled')) is bool):
            valid[url]=dict(group=item['group'],enabled=item['enabled'])
        else:
            invalid+=1
    if not valid:
        saved=quarantine(CONFIG)
        try:save(CONFIG,defaults)
        except OSError:pass
        return defaults,[f'数据源配置没有有效条目，已恢复默认；原文件已保留为 {saved or CONFIG.name}']
    if invalid:
        notes.append(f'已忽略 {invalid} 条无效数据源配置，可在数据中心重新检查')
    return valid,notes


def save(path, obj):
    atomic(path,json.dumps(obj,ensure_ascii=False,indent=2))
