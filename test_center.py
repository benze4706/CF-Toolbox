"""Offline V5.1 data-center integration tests. No public requests."""
import ipaddress
import json
import tempfile
import threading
import struct
import time
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
import catalog as cat
import settings as cfg
import storage
import center
import cf_check
import regions
import domain_pool as dns
from endpoints import parse


def ok(name,condition):
    if not condition:
        raise RuntimeError(name)
    print('PASS',name)


def wait(app):
    until=time.monotonic()+10
    while app.busy or getattr(app,'background',False):
        app.root.update()
        if time.monotonic()>until:
            raise TimeoutError
        time.sleep(.005)


with tempfile.TemporaryDirectory() as temp:
    p=Path(temp)
    storage.ROOT=p
    cfg.CONFIG=p/'sources.json'
    cfg.PREFS=p/'settings.json'
    stop=threading.Event()
    a='https://alpha.test/sg.txt'
    b='https://beta.test/jp.json'
    item=dict(enabled=True,group='sg')
    sample=SimpleNamespace(sources={a:dict(enabled=False,group='hk')},session_urls=set())
    for i in range(4):
        new={a:item,b:item,f'https://test.example/{i}.txt':item}
        cat.apply(sample,cat.manifest(json.dumps(new)))
    ok('three versions',len(cat.state()['versions'])==3)
    ok('local disabled preserved',not sample.sources[a]['enabled'] and sample.sources[a]['group']=='hk')
    ok('retired',sample.sources['https://test.example/0.txt']['retired'])
    cat.apply(sample,cat.state()['versions'][2]['data'],True)
    ok('rollback',not sample.sources['https://test.example/1.txt']['retired'])
    for bad in ['{}','bad','{"http://127.0.0.1/foo":{"group":"sg"}}']:
        try:
            cat.manifest(bad)
        except ValueError:
            ok('reject invalid manifest',True)
        else:
            raise RuntimeError(bad)
    links,ips=cat.discover('https://alpha.test/',f'<a href="/sg.txt">新加坡移动</a><a href="{a}">SG</a><a href="{b}">日本</a><a href="extra.csv">地区</a> 1.1.1.1:8443 ',{a})
    ok('discovery',len(links)==3 and links[a]['times']==2 and links[a]['isp']=='移动' and links[b]['group']=='jp')
    ok('page endpoint',ips=={'1.1.1.1:8443'})
    k=cat.key(a)
    cat.record('network',{k:{'a','b','c'},cat.key(b):{'c','d','e'}},{'a':[k],'b':[k]},{'a'},{'b'})
    m=cat.profile(cat.state(),'network')[k]
    ok('unique and real rate',m['unique']==2 and m['passed']==1 and m['tested']==2)
    for _ in range(3):
        cat.record('network',{k:set()},{},set(),set())
    ok('temporary isolation',not cat.available({a:item},'network',{'sg'}))
    ok('ISP separation',cat.available({a:item},'another',{'sg'})==[a])
    cat.record('network',{k:{'a'}},{},set(),set())
    ok('recovery',cat.profile(cat.state(),'network')[k]['status']=='已恢复')
    data=struct.pack('!6H',12,0x8180,1,1,0,0)+b'\1x\0'+struct.pack('!HH',1,1)+b'\xc0\x0c'+struct.pack('!HHIH',1,1,0,4)+b'\1\1\1\1'
    ok('DNS TTL zero',dns.unpack(data,12,1)==[('1.1.1.1',0)])
    with patch.object(dns.downloads,'download',return_value=b'{"Status":0,"Answer":[{"type":1,"TTL":50,"data":"1.1.1.1"}]}'):
        ok('DoH JSON',dns.resolve(('example.org','https://demo.test/resolve',1),'direct',stop)==[('1.1.1.1',50)])
    def fake(item,proxy,stop):
        if item[1]=='system':
            return [('1.1.1.1',None)] if item[2]==1 else [('2606:4700::1',None)]
        raise TimeoutError('offline')
    with patch.object(dns,'resolve',fake):
        rows=dns.compare('test.example','system 1.1.1.1','N','direct',stop)
        ok('resolver isolation',len(rows)==4 and sum(bool(r['answers']) for r in rows)==2)
        rows=dns.compare('test.example','system','N','direct',stop)
        ok('changes',all(r['change']=='+0 / -0' for r in rows))
    rows=regions.read('1.1.1.0/29,SG,,\n1.1.1.0/30,JP,,\n2606:4700::/32,HK,,')
    cfg.atomic(regions.feed_path(),regions.encode(rows))
    result=regions.generate('1.1.1.0/28','SG',20,443,False,False,stop)
    ok('country overlap',result=={f'1.1.1.{i}:443' for i in range(4,8)})
    result=regions.generate('2606:4700::/32','HK',1000,8443,False,False,stop)
    ok('big IPv6',len(result)==1000)
    nets=[ipaddress.ip_network(s) for s in ('1.1.1.0/30','8.8.8.0/24')]
    result=regions.sample(nets,6,443,True,[],stop)
    ok('balanced',sum(ip.startswith('1.') for ip in result)==3)
    excluded=[int(ipaddress.ip_address('1.1.1.1')),int(ipaddress.ip_address('1.1.1.2'))]
    ok('history exclusion',regions.sample(nets[:1],5,443,True,excluded,stop)=={'1.1.1.0:443','1.1.1.3:443'})
    with patch.object(center.downloads,'download',side_effect=OSError('offline')):
        with patch.object(center.downloads,'ROOT',p):
            for v in (4,6):
                f=f'bundled-v{v}.txt'
                (p/f).write_bytes(Path(f).read_bytes())
                pool,note=center.downloads.official(10,v,443,'direct',stop)
                ok('bundled fallback '+str(v),len(pool)==10 and '内置' in note)
    ok('successful source no retry',cat.profile(cat.state(),'network')[k]['next']==0)
    root=cf_check.tk.Tk()
    root.withdraw()
    app=cf_check.App(root)
    page=center.Center(app)
    ok('pages',len(page.book.tabs())==4)
    with patch.object(center,'texturl',return_value='<a href="news.txt">香港</a>'):
        page.discover()
        wait(app)
        ok('web preview',len(page.links)==1 and next(iter(page.links)) not in app.sources)
        page.webtable.selection_set(page.webtable.get_children())
        page.import_links()
        ok('selection import',next(iter(page.links)) in app.sources)
    page.ranges.insert('1.0','1.1.1.0/29')
    page.codes.set('SG')
    page.generate()
    wait(app)
    ok('filtered import GUI',len(app.batch.tags)==4 and not app.batch.rows)
    page=center.Center(app)
    page.names.insert('1.0','test.example')
    with patch.object(dns,'resolve',fake):
        page.query()
        wait(app)
        page.dtable.selection_set(page.dtable.get_children())
        page.add_dns()
        wait(app)
        ok('DNS GUI',len(app.batch.tags)==6 and len(app.batch.origins['1.1.1.1:443'])==2)
    page=center.Center(app)
    page.url.set('https://example.test/manifest.json')
    page.policy()
    with patch.object(center,'texturl',return_value=json.dumps({'https://source.test/ips.txt':item})),patch.object(center.messagebox,'askyesno',return_value=False):
        center.sync(app,page.win,page.status,True)
        wait(app)
        ok('decline online change','https://source.test/ips.txt' not in app.sources)
    with patch.object(center,'texturl',return_value=json.dumps({'https://source.test/ips.txt':item})):
        center.sync(app,page.win,page.status,False)
        wait(app)
        ok('online merge','https://source.test/ips.txt' in app.sources)
    with patch.object(center,'texturl',return_value='not-json'):
        center.sync(app,page.win,page.status,False)
        wait(app)
        ok('invalid update keeps active','https://source.test/ips.txt' in cat.state()['active'])
    page.close()
    root.destroy()

