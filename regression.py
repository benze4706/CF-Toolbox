"""Local regression suite. Requires Tk and cryptography. No external requests."""
import datetime, http.server, os, ssl, tempfile, threading, uuid, io, json, time
from pathlib import Path
from unittest.mock import patch, Mock
import cf_check as c, downloads, jobs, probe, settings, storage, node_engine as n, core_setup
from endpoints import parse
from tasks import bounded


def check(name, value):
    if not value:
        raise RuntimeError(name)
    print('PASS',name)


def rejects(name,fn):
    try:
        fn()
    except (ValueError,OSError,RuntimeError):
        check(name,True)
    else:
        check(name,False)


def wait(app):
    until=time.monotonic()+8
    while app.busy:
        app.root.update()
        if time.monotonic()>until:
            raise TimeoutError(app.status.get())
        time.sleep(.005)


a='1.1.1.1:443'
b='[2606:4700::1]:8443'
check('TXT dedup and port',parse(f'1.1.1.1 {a} {b} 1.1.1.1:8443')=={a,b,'1.1.1.1:8443'})
check('CSV',parse('1.1.1.1,8443')=={'1.1.1.1:8443'})
check('CSV header',parse('Port,IP\n8443,2606:4700::1')=={b})
check('JSON',parse('{"data":[{"ip":"1.1.1.1","port":8443}]}')=={'1.1.1.1:8443'})
check('IPv6 dedup',parse(b+' [2606:4700:0:0:0:0:0:1]:8443')=={b})
errors=[]
check('port bounds',parse('1.1.1.1:0\n1.1.1.1:65535\n1.1.1.1:65536\n1.1.1.1:999999',errors)=={'1.1.1.1:65535'} and errors==[1,3,4])
check('bad structured ports',not parse('ip,port\n1.1.1.1,no') and not parse('{"ip":"1.1.1.1","port":null}'))
check('Asia membership',{'FUK','PUS'}<=settings.ASIA)
uid=str(uuid.uuid4())
o=n.outbound(f'vless://{uid}@example.org:443?security=tls&type=ws&host=h.test&sni=s.test&path=%2Fws',b)
v=o['settings']['vnext'][0]
s=o['streamSettings']
check('template',(v['address'],v['port'],v['users'][0]['id'],s['tlsSettings']['serverName'],s['wsSettings'])==('2606:4700::1',8443,uid,'s.test',{'path':'/ws','headers':{'Host':'h.test'}}))
check('service evidence','未确认' in n.classify('Claude',200,'','') and '跳转' in n.classify('Google',302,'https://google.com.hk/',''))
sock=Mock()
sock.recv.side_effect=[b'\x05\x02',b'\x01\x00']
n.handshake(sock,b'abc')
check('SOCKS explicit handshake',sock.recv.call_count==2)
sock.recv.side_effect=[b'\x05\x00']
rejects('SOCKS rejects wrong channel',lambda:n.handshake(sock,b'abc'))
stop=threading.Event()
with patch.object(n,'request',return_value=(429,'','{}')):
    row=n.check(('test',(1,b'')),set(),stop)
    check('exit error isolated','429' in row[5] and row[6]=='未测')
with patch.object(n,'request',side_effect=[(200,'','{"ip":"1.1.1.1"}'),(200,'','{"ip":"8.8.8.8"}')]):
    check('two mocked channels',[n.check(('test',(i,b'')),set(),stop)[1] for i in (1,2)]==['1.1.1.1','8.8.8.8'])
with patch.object(core_setup,'download',side_effect=[json.dumps({'tag_name':'v1.2','assets':[{'name':'Xray-windows-64.zip','digest':'sha256:'+'0'*64}]}).encode(),b'bad']),patch.object(core_setup.subprocess,'run') as exe:
    rejects('corrupt core rejected',lambda:core_setup.install('direct',stop))
    check('no execution before integrity',not exe.called)
calls=[]
def cancel(i):
    calls.append(i)
    stop.set()
list(bounded(range(50000),cancel,1,stop))
check('bounded cancellation',calls==[0])
stop.clear()
with patch.object(probe,'probe',side_effect=[(1,'HKG'),(2,'NRT')]):
    rejects('COLO drift',lambda:probe.measure(a,'localhost','全球',stop))

with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    settings.CONFIG=p/'sources.json'
    settings.PREFS=p/'settings.json'
    storage.ROOT=downloads.ROOT=core_setup.ROOT=p
    settings.CONFIG.write_text('{"https://example.org":{"group":"hk","enabled":false}}')
    check('config merge',len(settings.load_sources())==39 and not settings.load_sources()['https://example.org']['enabled'])
    for ver,net in [(4,'1.1.1.0/29'),(6,'2606:4700::/32')]:
        with patch.object(downloads,'download',return_value=net.encode()):
            check('sample '+str(ver),len(downloads.official(8,ver,443,'direct',stop)[0])==8)
        for val in (b'',OSError('offline')):
            with patch.object(downloads,'download',side_effect=[val]):
                result,note=downloads.official(5,ver,443,'direct',stop)
                check('cache '+str(ver),len(result)==5 and bool(note))
    with patch.object(downloads,'download',return_value=b'2606:4700::/32'):
        huge,_=downloads.official(50000,6,443,'direct',stop)
        check('50000 IPv6',len(huge)==50000)
    root=c.tk.Tk()
    root.withdraw()
    app=c.App(root)
    check('startup',len(app.tabs.tabs())==4 and 'v1.0' in root.title())
    app.sources={k:dict(group='hk',enabled=True) for k in ['https://one.test','https://two.test']}
    with patch.object(downloads,'fetch',side_effect=lambda u,*_ :({a,b} if 'one' in u else {a},[])),patch.object(probe,'probe') as fn:
        app.start(True,False)
        wait(app)
        check('pull only',not fn.called and set(app.batch.tags)=={a,b} and len(app.batch.stats)==2)
    app.batch.tags[b]={'jp'}
    app.filter.set('hk')
    with patch.object(probe,'probe',return_value=(22,'HKG')) as fn:
        app.start(False,True)
        wait(app)
        check('scope only',fn.call_count==2 and app.batch.scope==[a] and app.rows==[(a,'HKG',22)])
    old=app.last_dir
    before={f:f.read_bytes() for f in old.iterdir()}
    src=p/'file.txt'
    src.write_text('8.8.8.8')
    app.submit('导入',src)
    wait(app)
    check('history immutable',old!=app.last_dir and before=={f:f.read_bytes() for f in old.iterdir()})
    check('no mixed results',not (app.last_dir/'available.txt').read_bytes() and not app.batch.stats)
    app.export()
    wait(app)
    check('fresh export',app.last_dir!=old and (app.last_dir/'batch.json').exists())
    app.sources={}
    app.start(True,False)
    wait(app)
    check('no sources', '失败' in app.status.get())
    with patch.object(storage,'snapshot',side_effect=PermissionError('test')):
        app.submit('导入',src)
        wait(app)
        check('storage error', '保存失败' in app.status.get())
    app.submit('导入',src)
    wait(app)
    check('queue recovers',app.last_dir.is_dir())
    import colo
    app.network.set('测试网络 A')
    app.dictionary()
    check('dictionary window',any(isinstance(w,c.tk.Toplevel) for w in root.winfo_children()))
    app.sources={'https://one.test':dict(group='hk',enabled=True)}
    with patch.object(downloads,'fetch',return_value=({'9.9.9.9:8443'},[])),patch.object(probe,'probe',return_value=(15,'HKG')) as fn:
        app.start(True,True)
        wait(app)
        check('one click respects filter without pulling',fn.call_count==2 and set(app.batch.scope)=={a} and not downloads.fetch.called)
        check('scope file',set((app.last_dir/'scope.txt').read_text().splitlines())==set(app.batch.scope))
    with patch.object(downloads,'fetch',side_effect=OSError('offline')),patch.object(probe,'probe') as fn:
        app.start(True,False)
        wait(app)
        check('failed pull never tests stale pool',not fn.called and '失败' in app.status.get())
    app.region.set('jp')
    with patch.object(probe,'probe',return_value=(35,'HKG')):
        for _ in range(2):
            app.start(False,True)
            wait(app)
    app.export()
    wait(app)
    counts,latest,_=colo.history(p/'results','测试网络 A',app.host.get(),a)
    check('filtered evidence and duplicate export',counts=={'HKG':3} and latest[1]=='HKG' and not app.rows)
    check('network isolation',not colo.history(p/'results','测试网络 B',app.host.get(),a)[0])
    check('history forecast','历史预判入口  HKG' in colo.report(p/'results','测试网络 A',app.host.get(),a,''))
    geo=p/'local.csv'
    geo.write_text('1.1.0.0/16,US,,\n1.1.1.0/24,SG,,\n2606:4700::/32,JP,,'.replace('\\n',chr(10)))
    check('longest v4 prefix','SG' in colo.location('1.1.1.1',geo))
    check('v6 prefix','JP' in colo.location('2606:4700::1',geo))
    app.region.set('亚洲')
    app.workers.set('1')
    def stop_probe(*args):
        app.stop.set()
        return 10,'HKG'
    with patch.object(probe,'probe',side_effect=stop_probe) as fn:
        app.start(False,True)
        wait(app)
        check('stop before retry',fn.call_count==1 and app.batch.meta['cancelled'])
    app.filter.set('kr')
    with patch.object(probe,'probe') as fn:
        app.start(False,True)
        wait(app)
        check('empty filter never expands',not fn.called and '无待测' in app.status.get())
    app.filter.set('全部')
    app.apply_batch(jobs.Batch(tags={x:{'本地'} for x in huge}),'stress')
    tick=[]
    root.after(10,lambda:tick.append(True))
    start=time.monotonic()
    while not tick and time.monotonic()-start<2:
        root.update()
    check('large table yields to Tk',bool(tick) and len(app.candidates.get_children())<50000)
    app.clear_candidates()
    root.update()
    check('clear cancels redraw',not app.candidates.get_children())
    root.destroy()

    class Download(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.path.encode())
        def log_message(self,*args):pass
    with http.server.HTTPServer(('127.0.0.1',0),Download) as srv:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            base=f'http://127.0.0.1:{srv.server_port}'
            with patch.dict(os.environ,{'HTTP_PROXY':'http://127.0.0.1:1'}):
                check('direct download',downloads.download(base+'/ok','direct',stop)==b'/ok')
            check('explicit HTTP proxy',downloads.download('http://source.invalid/path',base,stop)==b'http://source.invalid/path')
            rejects('oversize rejected',lambda:downloads.download(base+'/oversize','direct',stop,3))
        finally:
            srv.shutdown()

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'localhost')])
    now=datetime.datetime.now(datetime.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
          .not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(hours=1))
          .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]),False).sign(key,hashes.SHA256()))
    (p/'cert').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (p/'key').write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(p/'cert',p/'key')
    probe.CTX=ssl.create_default_context(cafile=str(p/'cert'))
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.end_headers()
            if self.path=='/cdn-cgi/trace' and self.headers['Host']=='localhost':self.wfile.write(b'colo=SIN\n')
        def log_message(self,*args):pass
    with http.server.HTTPServer(('127.0.0.1',0),Handler) as srv:
        srv.socket=ctx.wrap_socket(srv.socket,server_side=True)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            connect=probe.socket.create_connection
            def redirect(addr,timeout):
                if addr!=('1.1.1.1',443):
                    raise RuntimeError('unexpected target')
                return connect(('127.0.0.1',srv.server_port),timeout)
            with patch.dict(os.environ,{'HTTPS_PROXY':'http://127.0.0.1:1'}),patch.object(probe.socket,'create_connection',redirect):
                check('loopback HTTPS trace with dead proxy',probe.probe(a,'localhost')[1]=='SIN')
        finally:srv.shutdown()
