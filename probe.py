import http.client, re, socket, ssl, time
from endpoints import endpoint
from settings import ASIA, REG
from tasks import guard
CTX=ssl.create_default_context()
def probe(ip,host):
    start=time.monotonic()
    address,port=endpoint(ip)
    with socket.create_connection((address,port),timeout=4) as raw:
        with CTX.wrap_socket(raw,server_hostname=host) as s:
            s.settimeout(4)
            s.sendall(f'GET /cdn-cgi/trace HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nAccept-Encoding: identity\r\n\r\n'.encode('ascii'))
            r=http.client.HTTPResponse(s); r.begin(); body=r.read(8192).decode('utf-8','replace')
            m=re.search(r'(?m)^colo=([A-Z]{3})\s*$',body)
            if r.status!=200 or not m: raise ValueError('trace unavailable')
            return round((time.monotonic()-start)*1000),m.group(1)


def measure(ip,host,region,stop):
    a,c=probe(ip,host)
    guard(stop)
    b,d=probe(ip,host)
    if c!=d:
        raise ValueError('入口地区变化')
    require_region(c,region)
    return ip,c,round((a+b)/2)


def require_region(c,region):
    allowed = ASIA if region=='亚洲' else REG.get(region)
    if allowed and c not in allowed:
        raise ValueError('地区不匹配 '+c)
