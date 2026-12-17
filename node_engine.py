import ipaddress, socket, ssl, http.client, json, time, subprocess, re, secrets
from contextlib import ExitStack, contextmanager
from urllib.parse import urlsplit, parse_qs, unquote
from tasks import bounded, guard

SERVICES={'Google':'https://www.google.com/search?q=weather','ChatGPT':'https://chatgpt.com/','Claude':'https://claude.ai/','Gemini':'https://gemini.google.com/','Copilot':'https://copilot.microsoft.com/','Grok':'https://grok.com/','Netflix':'https://www.netflix.com/','Disney+':'https://www.disneyplus.com/','YouTube':'https://www.youtube.com/premium','TikTok':'https://www.tiktok.com/','Spotify':'https://open.spotify.com/'}
from node_formats import outbound
from pathlib import Path
import tempfile
def exact(s,n):
    b=b''
    while len(b)<n:
        a=s.recv(n-len(b))
        if not a: raise OSError('SOCKS EOF')
        b+=a
    return b

def handshake(s,auth):
    s.sendall(b'\x05\x01\x02')
    if exact(s,2)!=b'\x05\x02':
        raise OSError('SOCKS 身份验证方式错误')
    s.sendall(b'\x01\x02cf'+bytes([len(auth)])+auth)
    if exact(s,2)!=b'\x01\x00':
        raise OSError('SOCKS 身份验证失败')


def request(port,url,auth):
    u=urlsplit(url); h=u.hostname; p=u.port or 443
    with socket.create_connection(('127.0.0.1',port),timeout=8) as s:
        s.settimeout(8); handshake(s,auth)
        name=h.encode('idna'); s.sendall(b'\x05\x01\x00\x03'+bytes([len(name)])+name+p.to_bytes(2,'big'))
        r=exact(s,4)
        if r[0]!=5 or r[3] not in (1,3,4):raise OSError('SOCKS 回复错误')
        if r[1]: raise OSError('SOCKS connect '+str(r[1]))
        n={1:4,4:16}.get(r[3]); n=exact(s,1)[0] if r[3]==3 else n; exact(s,n+2)
        with ssl.create_default_context().wrap_socket(s,server_hostname=h) as t:
            path=u.path or '/'; path+=('?'+u.query) if u.query else ''
            t.sendall(f'GET {path} HTTP/1.1\r\nHost: {h}\r\nUser-Agent: Mozilla/5.0\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n'.encode())
            res=http.client.HTTPResponse(t); res.begin(); return res.status,res.getheader('Location',''),res.read(65536).decode('utf-8','replace')
def classify(name,status,loc,body):
    if name=='Google' and re.search(r'https?://(?:www\.)?google\.(?:com\.hk|cn)(?:/|$)',loc,re.I): return '香港/中国跳转迹象'
    if status==451:return 'HTTP 451 地区/法律限制'
    if status in (401,403,429):return f'HTTP {status} 未确认（认证/风控等）'
    if 200<=status<400:return f'HTTP {status} 可达，解锁未确认'
    return f'HTTP {status} 未确认'


@contextmanager
def channels(exe, batch, stop):
    ins, outs, rules, ports = [], [], [], []
    with ExitStack() as stack:
        for i, (_,out) in enumerate(batch):
            sock=stack.enter_context(socket.socket())
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
            tag=f'n{i}'
            password=secrets.token_hex(16)
            ports.append((port,password.encode()))
            ins.append(dict(tag=tag,listen='127.0.0.1',port=port,protocol='socks',
                settings={'auth':'password','accounts':[{'user':'cf','pass':password}],'udp':False}))
            outs.append(dict(out,tag=tag))
            rules.append(dict(type='field',inboundTag=[tag],outboundTag=tag))
        config=json.dumps(dict(log=dict(loglevel='none'),inbounds=ins,outbounds=outs,
                             routing=dict(rules=rules))).encode()
    guard(stop)
    proc=subprocess.Popen([exe,'run','-format','json','-c','stdin:'],stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        proc.stdin.write(config)
        proc.stdin.close()
        deadline=time.monotonic()+8
        for port,auth in ports:
            while True:
                guard(stop)
                if proc.poll() is not None:
                    raise RuntimeError('Xray 启动失败，请检查版本、节点格式或端口占用')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.3) as sock:
                        handshake(sock,auth)
                    break
                except OSError:
                    if time.monotonic()>=deadline:
                        raise RuntimeError('Xray 本地通道未就绪')
                    stop.wait(.08)
        yield ports
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if not proc.stdin.closed:
            proc.stdin.close()


def check(item,services,stop):
    label,(port,auth)=item
    try:
        t=time.monotonic()
        code,_,body=request(port,'https://ipinfo.io/json',auth)
        ms=round((time.monotonic()-t)*1000)
        if code!=200:
            raise OSError(f'出口查询 HTTP {code}')
        data=json.loads(body)
        addr=str(ipaddress.ip_address(data.get('ip','')))
        row=[label,addr,data.get('country',''),data.get('org',''),ms,'']
    except Exception as exc:
        return [label,'','','','',str(exc)]+['未测']*len(SERVICES)
    for name,url in SERVICES.items():
        if stop.is_set() or name not in services:
            row.append('未测')
            continue
        try:
            row.append(classify(name,*request(port,url,auth)))
        except Exception as exc:
            row.append('未确认 '+str(exc))
    return row


def find_mihomo(exe):
    root=Path(exe).resolve().parent if exe else Path(__file__).resolve().parent/"bin"/"xray"
    for f in [root/'mihomo.exe',root.parent/'mihomo'/'mihomo.exe',Path(__file__).resolve().parent/'bin'/'mihomo'/'mihomo.exe']:
        if f.is_file():
            return str(f)
    raise RuntimeError('需要本地 Mihomo，请放在 bin/mihomo/mihomo.exe')

@contextmanager
def alternate(exe,proxy,stop):
    core=find_mihomo(exe)
    guard(stop)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    password=secrets.token_hex(16)
    cfg={'socks-port':port,'allow-lan':False,'bind-address':'127.0.0.1','mode':'rule',
         'authentication':['cf:'+password],'log-level':'silent','ipv6':True,
         'proxies':[dict(proxy,name='candidate')],'rules':['MATCH,candidate']}
    with tempfile.TemporaryDirectory(prefix='cft-') as directory:
        f=Path(directory)/'config.json'
        f.write_text(json.dumps(cfg),encoding='utf8')
        proc=subprocess.Popen([core,'-d',directory,'-f',str(f)],cwd=directory,
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+8
            while True:
                guard(stop)
                if proc.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError('Mihomo 通道未就绪，请检查内核版本或节点参数')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.4) as sock:
                        handshake(sock,password.encode())
                    break
                except OSError:
                    stop.wait(.08)
            f.unlink()
            yield port,password.encode()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

def run(items,exe,services,stop,events):
    def fail(label,reason):
        events.put(('row',[label,'','','','',reason]+['未测']*len(SERVICES)))
    def process(batch):
        guard(stop)
        events.put(('running',[label for label,_ in batch]))
        try:
            with channels(exe,batch,stop) as ports:
                pairs=zip((x[0] for x in batch),ports)
                for _,job in bounded(pairs,lambda x:check(x,services,stop),10,stop):
                    events.put(('row',job.result()))
        except InterruptedError:
            raise
        except (RuntimeError,OSError):
            if len(batch)==1:
                fail(batch[0][0],'Xray 启动失败，请检查内核、参数和端口')
            else:
                mid=len(batch)//2
                process(batch[:mid])
                process(batch[mid:])
    try:
        pending=[]
        for label,out in items:
            guard(stop)
            if 'invalid' in out:
                fail(label,out['invalid'])
            elif 'mihomo' in out:
                events.put(('running',[label]))
                try:
                    with alternate(exe,out['mihomo'],stop) as port:
                        events.put(('row',check((label,port),services,stop)))
                except InterruptedError:raise
                except RuntimeError as e:fail(label,str(e))
                except OSError:fail(label,'Mihomo 启动或临时配置失败')
            else:
                pending.append((label,out))
                if len(pending)==10:
                    process(pending)
                    pending=[]
        if pending:process(pending)
    except InterruptedError:
        pass
    except Exception:
        events.put(('error','检测异常，请检查内核和输入格式'))
    finally:
        events.put(('done',None))
