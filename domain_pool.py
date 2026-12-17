"""Resolver comparison. System TTL is unknown. UDP and DoH keep TTL zero."""
import json
import socket
import struct
import secrets
import re
import time
import ipaddress
import subprocess
import sys
from urllib.parse import urlencode
from endpoints import fmt
from tasks import bounded, guard
import settings as cfg
import storage
import downloads
import catalog


def skip_name(data,pos):
    for _ in range(128):
        size=data[pos]
        pos+=1
        if size==0:
            return pos
        if size>=192:
            return pos+1
        if size>63:
            raise ValueError('DNS 名称无效')
        pos+=size
    raise ValueError('DNS 名称过长')


def unpack(data,ident,kind):
    tx,flags,questions,answers,_,_=struct.unpack_from('!6H',data)
    if tx!=ident or not flags&0x8000 or flags&0x020f or questions!=1:
        raise ValueError('DNS 应答出错或被截断')
    pos=skip_name(data,12)+4
    result=[]
    for _ in range(answers):
        pos=skip_name(data,pos)
        typ,cls,ttl,length=struct.unpack_from('!HHIH',data,pos)
        pos+=10
        if cls==1 and typ==kind and length==(4 if kind==1 else 16):
            result.append((str(ipaddress.ip_address(data[pos:pos+length])),ttl))
        pos+=length
    return result


def resolve(item,proxy,stop):
    domain,server,kind=item
    guard(stop)
    if server=='system':
        # Bound potentially blocking OS resolution with a short-lived interpreter.
        script="import socket,sys,json;print(json.dumps(list({r[4][0] for r in socket.getaddrinfo(sys.argv[1],443,socket.AF_INET if sys.argv[2]=='1' else socket.AF_INET6)})))"
        p=subprocess.run([sys.executable,'-I','-c',script,domain,str(kind)],capture_output=True,
                         timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:
            raise ValueError('系统解析无结果')
        return [(a,None) for a in json.loads(p.stdout)]
    if server.startswith('https://'):
        url=server+'?'+urlencode(dict(name=domain,type='A' if kind==1 else 'AAAA'))
        data=json.loads(downloads.download(url,proxy,stop,65536,8))
        if data.get('Status')!=0:
            raise ValueError('DoH 响应失败')
        return [(a['data'],a.get('TTL')) for a in data.get('Answer',[]) if a.get('type')==kind]
    addr=ipaddress.ip_address(server)
    ident=secrets.randbits(16)
    labels=b''.join(bytes([len(x)])+x.encode('ascii') for x in domain.split('.'))
    packet=struct.pack('!6H',ident,256,1,0,0,0)+labels+b'\0'+struct.pack('!HH',kind,1)
    with socket.socket(socket.AF_INET if addr.version==4 else socket.AF_INET6,socket.SOCK_DGRAM) as sock:
        sock.settimeout(4)
        sock.connect((server,53))
        sock.send(packet)
        return unpack(sock.recv(4096),ident,kind)


def compare(domains,servers,network,proxy,stop):
    names=list(dict.fromkeys(s.strip('.').encode('idna').decode().lower() for s in domains.split()))
    resolvers=list(dict.fromkeys(servers.split()))
    if not names or not resolvers or len(names)>500 or len(resolvers)>10:
        raise ValueError('请输入 1–500 个域名、1–10 个解析器')
    for name in names:
        if '.' not in name or len(name)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',x) for x in name.split('.')):
            raise ValueError('请填纯域名，不含协议或端口')
    for server in resolvers:
        if server!='system' and not (server.startswith('https://') and catalog.public(server)):
            ipaddress.ip_address(server)
    path=storage.ROOT/'dns-history.json'
    history=cfg.load(path,dict(rows=[]))
    old={(r['network'],r['domain'],r['server'],r['type']):r['answers'] for r in history['rows'] if r['answers']}
    items=[(d,s,t) for d in names for s in resolvers for t in (1,28)]
    rows=[]
    for item,job in bounded(items,lambda x:resolve(x,proxy,stop),6,stop):
        domain,server,kind=item
        answers={}
        reason=''
        try:
            for ip,ttl in job.result():
                if ipaddress.ip_address(ip).version!=(4 if kind==1 else 6):
                    continue
                try:
                    answers[fmt(ip,443)]=ttl
                except ValueError:
                    continue
        except Exception as e:
            reason=str(e)[:90]
        label='A' if kind==1 else 'AAAA'
        prev=old.get((network,domain,server,label),{})
        change=f'+{len(answers.keys()-prev.keys())} / -{len(prev.keys()-answers.keys())}' if answers else reason or '无公网结果'
        rows.append(dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),network=network,domain=domain,server=server,type=label,answers=answers,change=change))
    guard(stop)
    cfg.save(path,dict(rows=(history['rows']+rows)[-10000:]))
    return rows

