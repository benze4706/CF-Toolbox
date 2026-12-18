"""Download channel only. Never used by probe or node requests."""
import ipaddress
import os
import random
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from endpoints import fmt, parse
from settings import ROOT, atomic
from tasks import guard


def _validate_single(proxy):
    if proxy in ('system','direct'):
        return proxy
    u = urlsplit(proxy)
    if (u.scheme not in ('http','https','socks5','socks5h') or not u.hostname
            or not u.port or u.username is not None or u.query or u.fragment
            or u.path not in ('','/') or any(x.isspace() for x in proxy)):
        raise ValueError('请填 system、direct 或无凭据的 HTTP/SOCKS5 地址及端口')
    return proxy


def validate(proxy):
    text=str(proxy).strip()
    parts=[part.strip() for part in re.split(r'\s*(?:->|\|)\s*',text)]
    if len(parts)==1:
        return _validate_single(parts[0])
    if len(parts)!=2 or not all(parts):
        raise ValueError('代理链需要两跳：SOCKS5 前置代理 -> HTTP/SOCKS5 下载代理')
    first,second=parts
    _validate_single(first)
    _validate_single(second)
    if urlsplit(first).scheme not in ('socks5','socks5h'):
        raise ValueError('代理链第一跳必须使用 socks5:// 或 socks5h://')
    return first+' -> '+second


def proxy_config(url,proxy):
    """Build curl config for one proxy or a two-hop chain (preproxy -> proxy)."""
    proxy=validate(proxy)
    u=urlsplit(url)
    def quote(x):
        if any(ord(ch)<32 for ch in x):
            raise ValueError('配置含控制字符')
        return '"'+x.replace('\\','\\\\').replace('"','\\"')+'"'
    if proxy=='system':
        proxies=urllib.request.getproxies()
        proxy='' if urllib.request.proxy_bypass(u.hostname) else proxies.get(u.scheme,proxies.get('all',''))
    elif proxy=='direct':
        proxy=''
    preproxy=''
    if ' -> ' in proxy:
        preproxy,proxy=proxy.split(' -> ',1)
    lines=[f'url = {quote(url)}']
    if preproxy:
        lines.append(f'preproxy = {quote(preproxy)}')
    lines.append(f'proxy = {quote(proxy)}')
    return '\n'.join(lines)+'\n'


def download(url, proxy, stop, limit=2_000_000, timeout=12):
    guard(stop)
    proxy=validate(proxy)
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname or any(ord(x)<32 for x in url):
        raise ValueError('无效下载链接')
    guard(stop)
    config = proxy_config(url,proxy)
    curl = str(Path(os.environ['SystemRoot'])/'System32'/'curl.exe') if os.name=='nt' else 'curl'
    cmd=[curl,'-q','--silent','--fail','--location','--max-redirs','5','--globoff',
         '--proto','=http,https','--proto-redir','=https' if u.scheme=='https' else '=http,https',
         '--max-time',str(timeout),'--max-filesize',str(limit),'--noproxy','','--config','-']
    guard(stop)
    if 'dns-query?' in url or '/resolve?' in url:
        cmd.extend(['-H','Accept: application/dns-json'])
    with tempfile.TemporaryFile() as out:
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=out,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            try:
                proc.stdin.write(config.encode())
                proc.stdin.close()
                while proc.poll() is None:
                    if stop.wait(.08) or os.fstat(out.fileno()).st_size>limit:
                        guard(stop)
                        raise ValueError('响应过大')
                guard(stop)
                if proc.returncode==63:
                    raise ValueError('响应过大')
                if proc.returncode:
                    reason={5:'代理域名解析失败',6:'下载域名解析失败',7:'无法连接',22:'服务器返回错误状态',28:'下载超时',60:'证书校验失败'}.get(proc.returncode,'下载失败')
                    raise OSError(f'{reason} (curl {proc.returncode})')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        out.seek(0)
        data=out.read(limit+1)
        if len(data)>limit:
            raise ValueError('响应过大')
        return data


def fetch(url, proxy, stop):
    errors=[]
    data=download(url,proxy,stop).decode('utf-8-sig','replace')
    return parse(data,errors,stop), errors


def networks(text, version):
    nets=[ipaddress.ip_network(x) for x in text.split()]
    if not nets or any(n.version!=version or not n.is_global or n.is_multicast for n in nets):
        raise ValueError('空号段或地址族错误')
    return list(ipaddress.collapse_addresses(nets))


def official(count,version,port,proxy,stop):
    cache=ROOT/f'official-v{version}.txt'
    note=''
    try:
        text=download(f'https://www.cloudflare.com/ips-v{version}',proxy,stop).decode()
        nets=networks(text,version)
    except InterruptedError:
        raise
    except (ValueError,OSError) as exc:
        try:
            nets=networks(cache.read_text('utf8'),version)
        except (ValueError,OSError):
            try:
                nets=networks((Path(__file__).resolve().parent/f'bundled-v{version}.txt').read_text('utf8'),version)
            except (ValueError,OSError):
                raise ValueError(f'{exc}，无有效本地缓存') from exc
            note='使用内置快照 2026-12-17'
        else:
            note='使用缓存'
    else:
        guard(stop)
        try:
            atomic(cache,text)
        except OSError:
            note='缓存写入失败'
    total=sum(n.num_addresses for n in nets)
    picks=set()
    out=set()
    # Floyd sampling works even for IPv6 pools larger than sys.maxsize.
    for j in range(max(0,total-count),total):
        guard(stop)
        i=random.randrange(j+1)
        if i in picks:
            i=j
        picks.add(i)
        for net in nets:
            if i<net.num_addresses:
                out.add(fmt(str(net.network_address+i),port))
                break
            i-=net.num_addresses
    return out,note
