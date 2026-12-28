"""Helpers for CF Toolbox. Never store raw core messages, links or auth in diagnostics."""
import http.client
import ipaddress
import json
import re
import ssl
from collections import Counter
from time import monotonic

TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
BACKUP = 'https://ipinfo.io/json'
NETWORK_ERRORS = (OSError, ValueError, http.client.HTTPException)


def select_exits(items, countries, limit, only=True, checked=None, per_country=False):
    result = []
    counts = Counter()
    for x in items:
        if x.reason or (only and not x.home) or (countries and x.cc not in countries):
            continue
        if checked:
            if x.ip not in checked:
                continue
        elif (counts[x.cc] if per_country else len(result)) >= limit:
            continue
        counts[x.cc] += 1
        result.append(x)
    return result


def select_entries(rows, regions=None, manual=None, maximum=0):
    best = {}
    for addr, colo, city, ms in rows:
        if regions is not None and colo not in regions:
            continue
        if manual is not None and addr not in manual:
            continue
        try:
            delay = float(ms)
        except (ValueError, TypeError):
            continue
        if not 0 <= delay < float('inf') or (maximum and delay > maximum):
            continue
        if addr not in best or delay < best[addr][-1]:
            best[addr] = (addr, colo, city, delay)
    return sorted(best.values(), key=lambda x: x[-1])


def platform_match(order, statuses, wanted, require_all=True, allow_inferred=0):
    if not wanted:
        return True
    if not statuses or len(order) != len(statuses):
        return False
    values = dict(zip(order, statuses))
    def valid(name):
        s = values.get(name, '')
        # Only current probes carry timings. Legacy "可用" included region predictions.
        return (' ms' in s and (s.startswith('可用 ·') or
                (allow_inferred==2 and s.startswith('可达')) or
                (allow_inferred and s.startswith('可用（推断）'))))
    return (all if require_all else any)(valid(name) for name in wanted)


def watch(stream, events):
    phases = (
        ('handshake complete:', 'OpenVPN 已握手'),
        ('connect openvpn server:', '经入口连接 Gate 失败'),
        ('make openvpn handshake:', 'OpenVPN 握手失败'),
        ('create openvpn stack device:', 'OpenVPN 虚拟网络初始化失败'),
        ('openvpn link closed', 'OpenVPN 断开'),
        ('websocket:', 'WebSocket 连接失败'),
    )
    reasons = (
        ('x509|certificate verify|unknown authority', '证书校验失败'),
        ('auth_failed|authentication failed', '认证失败'),
        ('no such host|resolve ip|dns resolve|lookup .* failed', 'DNS 解析失败'),
        ('no shared cipher|unsupported cipher|bad cipher', '加密参数不兼容'),
        ('connection refused', '拒绝连接'),
        ('connection reset', '连接被重置'),
        ('tls handshake', 'TLS 握手异常'),
        ('timeout|deadline exceeded', '超时'),
        (r'\beof\b', '对端提前断开'),
        ('network is unreachable', '网络不可达'),
    )
    with stream:
        for raw in iter(lambda: stream.readline(8192), b''):
            msg = raw.decode('utf8','ignore').lower()
            phase = next((v for k,v in phases if k in msg), '')
            reason = next((v for k,v in reasons if re.search(k,msg)), '')
            label = ' · '.join(filter(None,(phase,reason)))
            if label and label not in events and len(events)<40:
                events.append(label)


def reason(exc):
    if isinstance(exc, TimeoutError):
        return '连接超时'
    if isinstance(exc, ssl.SSLCertVerificationError):
        return 'HTTPS 证书校验失败'
    if isinstance(exc, ssl.SSLError):
        return 'TLS 握手或读写失败'
    if 'SOCKS' in str(exc):
        return 'SOCKS 连接失败'
    if isinstance(exc, ConnectionResetError):
        return '连接被重置'
    if isinstance(exc, http.client.HTTPException):
        return 'HTTP 响应异常'
    if isinstance(exc, ValueError):
        return '出口数据无效'
    return '连接中断'


def lookup(request, port, auth, url, warm=False):
    start = monotonic()
    status, _, body = request(port,url,auth,**({'timeout':32} if warm else {}))
    if status != 200:
        return '', '', 0, f'出口查询 HTTP {status}'
    if url == TRACE:
        data = dict(line.split('=',1) for line in body.splitlines() if '=' in line)
        country = data.get('loc','')
    else:
        data = json.loads(body)
        if not isinstance(data,dict):
            raise ValueError()
        country = data.get('country','')
    addr = ipaddress.ip_address(str(data.get('ip','')))
    if not addr.is_global or addr.is_multicast:
        raise ValueError()
    cc = country if isinstance(country,str) and re.fullmatch('[A-Z]{2}',country) else ''
    return str(addr), cc, round((monotonic()-start)*1000), ''


def probe(result, engine, core, stop, stage, guard, identify):
    events = result.diagnostics
    stage('启动 Mihomo')
    last = '未获取出口'
    try:
        with engine.alternate(core,result.pair,stop,diagnostics=events) as (port,auth):
            events.append('本地 SOCKS 已就绪')
            primary = TRACE
            for i in range(result.rounds+1):
                label = f'第 {i}/{result.rounds} 轮' if i else '隧道预热'
                for url in (primary, BACKUP if primary==TRACE else TRACE):
                    guard(stop)
                    source = 'Cloudflare' if url == TRACE else 'ipinfo'
                    stage(label+' · '+source)
                    try:
                        ip, cc, ms, error = lookup(engine.request,port,auth,url,not i and url==TRACE)
                    except InterruptedError:
                        raise
                    except NETWORK_ERRORS as exc:
                        error = reason(exc)
                    if error:
                        guard(stop)
                        last = error
                        events.append(f'{label} {source} · {error}')
                        continue
                    if ip != result.pair[-1]['server']:
                        result.error = '出口与 Gate 不符'
                        events.append(result.error)
                        return
                    result.ip = ip
                    if not cc and not result.actual_cc:
                        last='未返回落地地区'
                        events.append(f'{label} {source} · {last}')
                        continue
                    if cc:
                        result.actual_cc = cc
                        if cc != result.country:
                            result.error = '实测地区与标注不符'
                            events.append(result.error)
                            return
                    events.append(f'{label} {source} · {ms} ms')
                    primary = url
                    if i:
                        result.samples.append(ms)
                    break
            guard(stop)
            if result.samples:
                stage('查询归属')
                try:
                    result.kind = identify(port,auth,result.ip)
                except InterruptedError:
                    raise
                except NETWORK_ERRORS:
                    events.append('ISP 归属未知')
    except InterruptedError:
        raise
    except (OSError,RuntimeError):
        result.error = 'Mihomo 启动或 SOCKS 初始化失败'
        return
    if not result.samples:
        if events and events[0].startswith('前置 · CF 前置 HTTPS 0/'):
            result.error='前置与链路均失败，请先检查入口'
            return
        result.error = next((e for e in events if e.startswith(('经入口','OpenVPN 握手失败','WebSocket','OpenVPN 虚拟','DNS','证书'))),last)

