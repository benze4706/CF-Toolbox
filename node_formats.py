"""Local share-link conversion. Never load arbitrary core configs from a subscription."""
import base64, json, re, uuid
from urllib.parse import urlsplit, urlunsplit, parse_qsl, unquote, quote, urlencode
from endpoints import endpoint

class Invalid(ValueError):
    pass

DEFAULT_NAME_TEMPLATE='{name}-{seq} · {colo}→{country} · {ms}ms'
NAME_FIELDS=('name','seq','colo','country','https','ms','entry','exit')
NAME_PRESETS=(
    ('保留原名 + 入口/出口 + 耗时',DEFAULT_NAME_TEMPLATE),
    ('简洁序号 + 入口/出口 + 耗时','CF-{seq} · {colo}→{country} · {ms}ms'),
    ('出口地区优先','{country}出-{seq} · {colo}入 · {ms}ms'),
    ('原名 + 入口 HTTPS 耗时','{name}-{seq} · {colo} · HTTPS {https}ms'),
)

def decode(s):
    s=''.join(s.split())
    return base64.b64decode(s+'='*(-len(s)%4),altchars=b'-_',validate=True).decode('utf-8-sig')

def encode(s):
    return base64.b64encode(s.encode()).decode()


def clean_name(value):
    return re.sub(r'\s+',' ',re.sub(r'[\x00-\x1f\x7f]+',' ',str(value or ''))).strip()


def format_name(pattern,values,seq=1):
    if not isinstance(pattern,str) or not pattern.strip():
        raise ValueError('命名模板不能为空')
    data={field:'' for field in NAME_FIELDS}
    for key,value in values.items():
        if key in data:data[key]='' if value is None else str(value)
    data['name']=(clean_name(data['name']) or 'CF')[:24]
    data['seq']=f'{int(seq):02d}'
    data['colo']=clean_name(data['colo']) or '未知'
    data['country']=clean_name(data['country']) or '未知'
    data['https']=clean_name(data['https']) or '—'
    data['ms']=clean_name(data['ms']) or '—'
    data['entry']=clean_name(data['entry']) or '—'
    data['exit']=clean_name(data['exit']) or '—'
    try:
        name=pattern.format_map(data)
    except (KeyError,ValueError,IndexError) as exc:
        raise ValueError('命名模板格式无效，请只使用列出的变量') from exc
    name=clean_name(name)
    if not name:
        raise ValueError('命名结果为空')
    return name[:96]


def remark(link):
    try:
        link=str(link).strip()
        scheme,raw=link.split('://',1)
        low=scheme.lower()
        if low=='vmess' and '@' not in raw:
            data=json.loads(decode(raw.split('#')[0]))
            return clean_name(data.get('ps',''))
        if low=='ssr':
            body=decode(raw.split('#')[0])
            if '/?' in body:
                args=dict(parse_qsl(body.split('/?',1)[1],keep_blank_values=True))
                if args.get('remarks'):
                    return clean_name(decode(args['remarks']))
            return ''
        return clean_name(unquote(urlsplit(link).fragment))
    except Exception:
        return ''


def rename(link,name):
    """Replace only the display name, leaving credentials, transport and target intact."""
    clean=clean_name(name) or 'CF'
    link=str(link).strip()
    convert(link)
    scheme,raw=link.split('://',1)
    low=scheme.lower()
    if low=='ssr':
        body=decode(raw.split('#')[0])
        head,_,params=body.partition('/?')
        args=dict(parse_qsl(params,keep_blank_values=True))
        args['remarks']=base64.urlsafe_b64encode(clean.encode()).decode().rstrip('=')
        body=head+'/?'+urlencode(args)
        return 'ssr://'+base64.urlsafe_b64encode(body.encode()).decode().rstrip('=')
    if low=='vmess' and '@' not in raw:
        data=json.loads(decode(raw.split('#')[0]))
        data['ps']=clean
        return 'vmess://'+encode(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    if low=='ss' and '@' not in raw.split('#')[0].split('?')[0]:
        raw_no_frag=raw.split('#')[0]
        payload=decode(raw_no_frag.split('?')[0].rstrip('/'))
        auth,address=payload.rsplit('@',1)
        tail=raw_no_frag[len(raw_no_frag.split('?')[0]):]
        return 'ss://'+quote(auth,safe=':')+'@'+address+tail+'#'+quote(clean,safe='')
    parsed=urlsplit(link)
    return urlunsplit((parsed.scheme,parsed.netloc,parsed.path,parsed.query,quote(clean,safe='')))

def links_from(text):
    if len(text)>2_000_000:
        raise Invalid('节点文本超过 2 MB')
    text=text.strip().lstrip('\ufeff')
    if text and '://' not in text:
        try:
            text=decode(text)
        except Exception:
            raise Invalid('请粘贴分享链接或 Base64 订阅内容，不接受整份客户端配置') from None
    result=[s.strip() for s in re.split(r'[\r\n]+|\s+(?=[a-zA-Z0-9+.-]+://)',text)
            if s.strip() and not s.lstrip().startswith('#')]
    if len(result)>2000:
        raise Invalid('单次最多 2000 个节点')
    return result

def single(text):
    lines=links_from(text)
    if len(lines)!=1:
        raise Invalid('优选入口模式需要一条模板，多条请切换到粘贴的节点')
    return lines[0]

def convert(link,target=None,code='',exit_cc=''):
    try:
        return _convert(link.strip(),target,code,exit_cc)
    except Invalid:
        raise
    except Exception:
        raise Invalid('链接编码、地址、端口或认证信息无效') from None

def _convert(link,target,code,exit_cc):
    if len(link)>65536 or '://' not in link or any(ord(c)<32 for c in link):
        raise Invalid('需要完整的节点分享链接')
    scheme,raw=link.split('://',1)
    scheme=scheme.lower()
    proto={'ss':'shadowsocks','socks5':'socks','https':'http','hy2':'hysteria','hysteria2':'hysteria'}.get(scheme,scheme)
    if proto not in ('vless','vmess','trojan','shadowsocks','socks','http','hysteria','tuic','anytls','ssr') or scheme=='hysteria':
        raise Invalid('不支持该协议，请检查分享格式')
    if target and proto not in ('vless','vmess','trojan'):
        raise Invalid('入口替换仅适用于 VLESS、VMess、Trojan 模板')
    vm=None
    if proto=='ssr':
        head,_,params=decode(raw.split('#')[0]).partition('/?')
        host,port,protocol,method,obfs,pwd=head.rsplit(':',5)
        args=dict(parse_qsl(params))
        proxy=dict(type='ssr',server=host.strip('[]'),port=int(port),protocol=protocol,cipher=method,obfs=obfs,password=decode(pwd))
        for k in ('obfs','protocol'):
            if args.get(k+'param'):
                proxy[k+'-param']=decode(args[k+'param'])
        if not host or not 1<=int(port)<=65535 or not proxy['password']: raise Invalid('SSR 参数无效')
        return {'mihomo':proxy},link,'SSR',proxy['server'],int(port)
    if proto=='vmess' and '@' not in raw:
        vm=json.loads(decode(raw.split('#')[0]))
        host=str(vm['add']).strip('[]')
        port=int(vm['port'])
        user=vm['id']
        remark=vm.get('ps','')
        q={k:str(v) for k,v in vm.items() if v is not None}
        q.update(type=q.get('net') or 'tcp',security=q.get('tls') or 'none',headerType=q.get('type','none'))
    else:
        if proto=='shadowsocks' and '@' not in raw.split('#')[0].split('?')[0]:
            payload=decode(raw.split('#')[0].split('?')[0].rstrip('/'))
            auth,addr=payload.rsplit('@',1)
            raw=quote(auth,safe=':')+'@'+addr+raw[len(raw.split('#')[0].split('?')[0]):]
        u=urlsplit(scheme+'://'+raw)
        q=dict(parse_qsl(u.query))
        host=u.hostname
        port=u.port
        if port is None:
            if proto in ('socks','shadowsocks','tuic') or scheme=='http':raise Invalid('请提供端口')
            port=443
        user=unquote(u.netloc.rsplit('@',1)[0]) if '@' in u.netloc else ''
        remark=unquote(u.fragment)
        if scheme in ('http','https') and (set(q)-{'sni','fp','alpn','security'} or (u.port is None and not user)):
            raise Invalid('HTTP 代理请提供明确端口，不接受订阅网址')
        if u.path not in ('','/'):raise Invalid('不接受订阅网址，请粘贴订阅正文')
    if not host or re.search(r'[\s/@?#\\]',host) or not 1<=port<=65535:
        raise Invalid('地址或端口无效')
    if any(q.get(k,'').lower() in ('1','true','yes') for k in ('insecure','allowInsecure','skip-cert-verify')):
        raise Invalid('不接受关闭证书验证的节点')
    if any(q.get(k) for k in ('plugin','obfs','pinSHA256','pinSHA256Cert','extra','ech','mport','ports','echConfigList')):
        raise Invalid('链接包含暂不支持的插件、混淆、跳端口或扩展参数')
    if proto not in ('http','socks') and not user:raise Invalid('缺少认证信息')
    if proto in ('tuic','anytls'):
        proxy=dict(type=proto,server=host,port=port,sni=q.get('sni') or host)
        if proto=='tuic':
            uid,password=user.split(':',1)
            if not password:raise Invalid('需要 TUIC v5 密码')
            proxy.update(uuid=str(uuid.UUID(uid)),password=password)
            for k in ('congestion_control','udp_relay_mode'):
                if k in q:proxy[k.replace('_','-')]=q[k]
        else:
            proxy['password']=user
        if q.get('alpn'):proxy['alpn']=q['alpn'].split(',')
        return {'mihomo':proxy},link,proto.upper(),host,port
    addr,p=endpoint(target) if target else (host,port)
    server=dict(address=addr,port=p)
    net=q.get('type') or 'tcp'
    net={'raw':'tcp','splithttp':'xhttp'}.get(net,net)
    security=q.get('security') or ('tls' if scheme in ('trojan','https') or proto=='hysteria' else 'none')
    if proto in ('vmess','vless'):
        account=dict(id=user)
        if proto=='vmess':
            account.update(alterId=int(q.get('aid') or 0),security=q.get('scy') or 'auto')
        else:
            account.update(encryption=q.get('encryption') or 'none')
            if q.get('flow'):account['flow']=q['flow']
        server['users']=[account]
        settings=dict(vnext=[server])
    elif proto=='hysteria':
        settings=dict(server,version=2)
        net='hysteria'
    else:
        if proto=='trojan':server['password']=user
        elif proto=='shadowsocks':
            if ':' not in user:user=decode(user)
            method,password=user.split(':',1)
            if not password:raise Invalid('缺少 SS 密码')
            server.update(method=method,password=password)
        elif user:
            if ':' not in user:user=decode(user)
            name,password=user.split(':',1)
            server['users']=[{'user':name,'pass':password}]
        settings=dict(servers=[server])
    stream=dict(network=net,security=security)
    sni=q.get('sni') or q.get('peer') or host
    front=q.get('host') or host
    if security=='tls':
        tls=dict(serverName=sni,allowInsecure=False)
        if proto!='hysteria':tls['fingerprint']=q.get('fp') or 'chrome'
        if q.get('alpn'):tls['alpn']=q['alpn'].split(',')
        stream['tlsSettings']=tls
    elif security=='reality':
        if not q.get('pbk'):raise Invalid('REALITY 缺少公钥')
        stream['realitySettings']=dict(serverName=sni,fingerprint=q.get('fp') or 'chrome',publicKey=q['pbk'],shortId=q.get('sid',''),spiderX=q.get('spx',''))
    elif security!='none':raise Invalid('不支持该安全层')
    path=q.get('path') or '/'
    if net=='ws':stream['wsSettings']=dict(path=path,headers={'Host':front})
    elif net=='grpc':stream['grpcSettings']=dict(serviceName=q.get('serviceName') or q.get('path',''),authority=q.get('authority') or front,multiMode=q.get('mode')=='multi')
    elif net=='xhttp':stream['xhttpSettings']=dict(host=front,path=path,mode=q.get('mode') or 'auto')
    elif net=='httpupgrade':stream['httpupgradeSettings']=dict(host=front,path=path)
    elif net=='hysteria' and proto=='hysteria':stream['hysteriaSettings']=dict(version=2,auth=user)
    elif net!='tcp' or q.get('headerType') not in ('none','',None):raise Invalid('不支持该传输或伪装方式')
    out=dict(protocol=proto,settings=settings,streamSettings=stream)
    if target:
        label=' · '.join(x for x in (remark,code,exit_cc,target) if x)
        if security!='none':q['sni']=sni
        if net in ('ws','xhttp','httpupgrade'):q['host']=front
        if net=='grpc':q['authority']=stream['grpcSettings']['authority']
        if vm is not None:
            vm.update(add=addr,port=str(p),ps=label)
            for k in ('host','sni','authority'):
                if k in q:vm[k]=q[k]
            link='vmess://'+encode(json.dumps(vm,ensure_ascii=False))
        else:
            link=urlunsplit((scheme,u.netloc.rsplit('@',1)[0]+'@'+target,u.path,urlencode(q),quote(label,safe='')))
    return out,link,scheme.upper(),host,port

def outbound(link,ip=None):
    return convert(link,ip)[0]

def make_link(template,target,code,exit_cc):
    return convert(single(template),target,code,exit_cc)[1]

