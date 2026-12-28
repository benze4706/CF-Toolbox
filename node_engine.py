import ipaddress, socket, ssl, http.client, json, time, subprocess, re, secrets
from contextlib import ExitStack, contextmanager
from urllib.parse import urlsplit, urljoin
from tasks import bounded, guard, TaskStop
import unlock_checks, threading, route_checks

SERVICE_URLS={'Google':'https://www.google.com/','ChatGPT':'https://chatgpt.com/','Claude':'https://claude.ai/',
              'Gemini':'https://gemini.google.com/','Copilot':'https://copilot.microsoft.com/','Grok':'https://grok.com/',
              'Netflix':'https://www.netflix.com/','Disney+':'https://www.disneyplus.com/','YouTube':'https://www.youtube.com/',
              'TikTok':'https://www.tiktok.com/','Spotify':'https://open.spotify.com/'}
SERVICES={name:SERVICE_URLS[name] for name in unlock_checks.SERVICE_ORDER}
AI_SERVICES=unlock_checks.AI_SERVICES
VIDEO_SERVICES=unlock_checks.VIDEO_SERVICES
TLS_CONTEXT=ssl.create_default_context()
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


def browse(port,url,auth,method='GET',headers=None,body=None,max_body=262144,timeout=8):
    u=urlsplit(url); h=u.hostname; p=u.port or (443 if u.scheme=='https' else 80)
    if u.scheme not in ('http','https') or not h:raise ValueError('unsupported URL')
    with socket.create_connection(('127.0.0.1',port),timeout=8) as s:
        s.settimeout(timeout); handshake(s,auth)
        name=h.encode('idna'); s.sendall(b'\x05\x01\x00\x03'+bytes([len(name)])+name+p.to_bytes(2,'big'))
        r=exact(s,4)
        if r[0]!=5 or r[3] not in (1,3,4):raise OSError('SOCKS 回复错误')
        if r[1]: raise OSError('SOCKS connect '+str(r[1]))
        n={1:4,4:16}.get(r[3]); n=exact(s,1)[0] if r[3]==3 else n; exact(s,n+2)
        wrapped=TLS_CONTEXT.wrap_socket(s,server_hostname=h) if u.scheme=='https' else s
        try:
            wrapped.settimeout(8)
            path=u.path or '/'; path+=('?'+u.query) if u.query else ''
            payload=body.encode('utf-8') if isinstance(body,str) else (body or b'')
            request_headers={'Host':h,'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36',
                             'Accept':'*/*','Accept-Language':'en-US,en;q=0.9','Accept-Encoding':'identity','Connection':'close'}
            request_headers.update(headers or {})
            if payload:request_headers['Content-Length']=str(len(payload))
            method=method.upper()
            head='\r\n'.join([f'{method} {path} HTTP/1.1',*[f'{key}: {value}' for key,value in request_headers.items() if value is not None]])
            wrapped.sendall((head+'\r\n\r\n').encode('utf-8')+payload)
            response=http.client.HTTPResponse(wrapped); response.begin()
            data=response.read(max_body)
            header_map={key.lower():value for key,value in response.getheaders()}
            return response.status,header_map,data.decode('utf-8','replace')
        finally:
            if wrapped is not s:
                try:wrapped.close()
                except OSError:pass


def request(port,url,auth,timeout=8):
    status,headers,body=browse(port,url,auth,max_body=65536,timeout=timeout)
    return status,headers.get('location',''),body


def follow(port,url,auth,stop,method='GET',headers=None,body=None,max_body=131072,limit=5):
    seen=set(); current=url; hops=0
    while True:
        guard(stop)
        status,located,data=browse(port,current,auth,method=method,headers=headers,body=body,max_body=max_body)
        location=located.get('location','').strip()
        if status in (301,302,303,307,308) and location and hops<limit:
            target=urljoin(current,location)
            if urlsplit(target).scheme not in ('http','https') or len(target)>4096 or target in seen:
                return status,located,data,hops,current
            seen.add(current); current=target; hops+=1
            if status==303:method='GET'; body=None
            continue
        return status,located,data,hops,current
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
    except InterruptedError:
        raise
    except Exception:
        guard(stop)
        try:
            addr,cc,ms,error=route_checks.lookup(request,port,auth,route_checks.TRACE)
            if error:raise ValueError()
            data={'country':cc}
            row=[label,addr,cc,'Cloudflare 备用核验',ms,'']
        except InterruptedError:
            raise
        except route_checks.NETWORK_ERRORS:
            data={}
            row=[label,'','','','','出口查询失败']

    def fetch(url,method='GET',headers=None,body=None,max_body=65536):
        guard(stop)
        return browse(port,url,auth,method=method,headers=headers,body=body,max_body=max_body)

    def follow_url(url,limit=5,max_body=131072,headers=None):
        guard(stop)
        return follow(port,url,auth,stop,limit=limit,max_body=max_body,headers=headers)

    row.extend(unlock_checks.check_services(fetch,follow_url,data.get('country',''),services,stop))
    return row


def find_mihomo(exe):
    root=Path(exe).resolve().parent if exe else Path(__file__).resolve().parent/"bin"/"xray"
    for f in [root/'mihomo.exe',root.parent/'mihomo'/'mihomo.exe',Path(__file__).resolve().parent/'bin'/'mihomo'/'mihomo.exe']:
        if f.is_file():
            return str(f)
    raise RuntimeError('需要本地 Mihomo，请放在 bin/mihomo/mihomo.exe')

@contextmanager
def alternate(exe,proxy,stop,diagnostics=None):
    core=str(Path(exe).resolve())
    proxies=proxy if isinstance(proxy,list) else [dict(proxy,name='candidate')]
    guard(stop)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    password=secrets.token_hex(16)
    cfg={'socks-port':port,'allow-lan':False,'bind-address':'127.0.0.1','mode':'rule',
         'authentication':['cf:'+password],'log-level':'debug' if diagnostics is not None else 'silent','ipv6':not isinstance(proxy,list),
         'proxies':proxies,'rules':['MATCH,'+proxies[-1]['name']]}
    with tempfile.TemporaryDirectory(prefix='cft-') as directory:
        f=Path(directory)/'config.json'
        f.write_text(json.dumps(cfg),encoding='utf8')
        proc=subprocess.Popen([core,'-d',directory,'-f',str(f)],cwd=directory,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE if diagnostics is not None else subprocess.DEVNULL,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        finished=threading.Event()
        def cancel_pending():
            while not finished.wait(.2):
                if stop.is_set():
                    try:
                        if proc.poll() is None:proc.terminate()
                    except OSError:pass
                    return
        if isinstance(proxy,list) or diagnostics is not None:
            threading.Thread(target=cancel_pending,daemon=True).start()
        reader=None
        if diagnostics is not None:
            reader=threading.Thread(target=route_checks.watch,args=(proc.stdout,diagnostics),daemon=True)
            reader.start()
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
            finished.set()
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if reader:reader.join(.5)

def run(items,exe,services,stop,events):
    def fail(label,reason):
        events.put(('row',[label,'','','','',reason]+['未测']*len(SERVICES)))
    def checkpoint():
        if isinstance(stop,TaskStop):stop.checkpoint()
        guard(stop)
    def process(batch):
        checkpoint()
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
            checkpoint()
            if 'invalid' in out:
                fail(label,out['invalid'])
            elif 'mihomo' in out:
                events.put(('running',[label]))
                try:
                    with alternate(out.get('core') or find_mihomo(exe),out['mihomo'],stop) as port:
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
