"""No Internet needed. Supply a trusted Xray executable for local channel tests."""
import uuid, json, secrets, threading, sys, base64, queue
from node_formats import convert, outbound, make_link, encode, links_from, Invalid
from node_engine import channels, alternate, run
from unittest.mock import patch

uid=str(uuid.uuid4())
key=base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('=')
password=secrets.token_hex(10)
dest='example.org:443'
vm={'v':'2','add':'example.org','port':'443','id':uid,'net':'ws','tls':'tls','path':'/ws','ps':'sample'}
cases=[
 f'vless://{uid}@{dest}?type=ws&security=tls&path=%2Fws',
 f'vless://{uid}@{dest}?type=tcp&security=reality&pbk={key}&sni=example.org&flow=xtls-rprx-vision',
 'vmess://'+encode(json.dumps(vm)),
 f'trojan://{password}%40x@{dest}?type=grpc&serviceName=test',
 'ss://'+encode('aes-256-gcm:'+password)+'@'+dest,
 'ss://'+encode('chacha20-ietf-poly1305:'+password+'@'+dest),
 'socks5://user:'+password+'@'+dest,
 'http://'+dest,
 'https://user:'+password+'@'+dest,
 f'hy2://{password}@{dest}?sni=example.org',
 f'vless://{uid}@{dest}?security=tls&type=xhttp&path=%2Ftest',
 f'trojan://{password}@{dest}?type=httpupgrade',
 f'tuic://{uid}:{password}@{dest}?alpn=h3',
 f'anytls://{password}@{dest}?sni=example.org',
 'ssr://'+encode('example.org:443:origin:aes-256-cfb:plain:'+encode(password))
]
def check(title,ok):
    if not ok: raise AssertionError(title)
    print('PASS',title)
for n,s in enumerate(cases):
    out,_,kind,host,port=convert(s)
    check('parse '+str(n)+' '+kind,host=='example.org' and port==443)
    if kind in ('VMESS','TROJAN','VLESS'):
        target='[2606:4700::1]:8443'
        check('roundtrip '+str(n),outbound(make_link(s,target,'SIN','JP'))==outbound(s,target))
check('subscription',links_from(encode('\r\n'.join(cases)))==cases)
for bad in ['https://example.org/sub?token='+password,'ss://invalid','vmess://invalid','unknown://'+password,
            cases[0]+'&insecure=1',cases[4]+'?plugin=invalid','socks://host:0']:
    try:convert(bad)
    except Invalid as e: check('reject without secrets',password not in str(e))
    else:raise AssertionError('invalid accepted')
events=queue.Queue()
stop=threading.Event()
with patch('node_engine.channels',side_effect=RuntimeError('invalid')):
    run([('bad',{'invalid':'format'}),('a',outbound(cases[0])),('b',outbound(cases[2]))],'',set(),stop,events)
check('mixed error isolation',len([r for k,r in events.queue if k=='row'])==3)
if len(sys.argv)>1:
    exe=sys.argv[1]
    failed=[]
    for n,s in enumerate(cases):
        out=outbound(s)
        try:
            ctx=alternate(exe,out['mihomo'],stop) if 'mihomo' in out else channels(exe,[('sample',out)],stop)
            with ctx as value:check('local handshake '+str(n),bool(value))
        except Exception as exc:
            failed.append((n,type(exc).__name__))
    if failed:raise AssertionError(failed)

