import http.client, re, socket, ssl, time
from endpoints import endpoint
from settings import ASIA, REG
from tasks import guard
CTX=ssl.create_default_context()
def probe(ip,host,timeout=4):
    timeout=max(0.2,float(timeout))
    start=time.monotonic()
    address,port=endpoint(ip)
    with socket.create_connection((address,port),timeout=timeout) as raw:
        with CTX.wrap_socket(raw,server_hostname=host) as s:
            s.settimeout(timeout)
            s.sendall(f'GET /cdn-cgi/trace HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nAccept-Encoding: identity\r\n\r\n'.encode('ascii'))
            r=http.client.HTTPResponse(s); r.begin(); body=r.read(8192).decode('utf-8','replace')
            m=re.search(r'(?m)^colo=([A-Z]{3})\s*$',body)
            if r.status!=200 or not m: raise ValueError('trace unavailable')
            return round((time.monotonic()-start)*1000),m.group(1)


def measure(ip,host,region,stop,timeout=4,attempts=2):
    attempts=max(1,int(attempts))
    results=[]
    for _ in range(attempts):
        guard(stop)
        results.append(probe(ip,host,timeout))
        guard(stop)
    colors={color for _,color in results}
    if len(colors)!=1:
        raise ValueError('入口地区变化')
    color=results[0][1]
    require_region(color,region)
    return ip,color,round(sum(ms for ms,_ in results)/len(results))


def require_region(c,region):
    allowed = ASIA if region=='亚洲' else REG.get(region)
    if allowed and c not in allowed:
        raise ValueError('地区不匹配 '+c)
