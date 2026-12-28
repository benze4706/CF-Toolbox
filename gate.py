"""VPN Gate candidates and end-to-end measurements. Never execute .ovpn directives."""
import base64
import csv
import io
import http.client
import ipaddress
import json
import re
import statistics
import time
from dataclasses import dataclass, field
from heapq import nsmallest

import downloads, route_checks
import node_engine
import node_formats
from tasks import guard, bounded

URL = 'https://www.vpngate.net/api/iphone/'
TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'


def native(out):
    if 'mihomo' in out:
        return out['mihomo']
    proto = out['protocol']
    stream = out['streamSettings']
    net = stream['network']
    if proto not in ('vless', 'vmess', 'trojan') or net not in ('ws', 'tcp'):
        raise ValueError('Mihomo 模板支持 VLESS / VMess / Trojan 的 WS、TCP，请为其他传输选择自动模式')
    if stream['security'] not in ('tls', 'none') or (proto == 'trojan' and stream['security'] != 'tls'):
        raise ValueError('此安全层请使用自动模式')
    server = next(iter(out['settings'].values()))[0]
    p = dict(type=proto, server=server['address'], port=server['port'], network=net)
    if proto == 'trojan':
        p['password'] = server['password']
    else:
        user = server['users'][0]
        p['uuid'] = user['id']
        if proto == 'vmess':
            p.update(alterId=user['alterId'], cipher=user['security'])
        elif user.get('flow') or user.get('encryption') != 'none':
            raise ValueError('暂不支持此 VLESS flow 或加密参数')
    if 'tlsSettings' in stream:
        tls = stream['tlsSettings']
        p['tls'] = True
        p['sni' if proto == 'trojan' else 'servername'] = tls['serverName']
        p['client-fingerprint'] = tls['fingerprint']
        if tls.get('alpn'):
            p['alpn'] = tls['alpn']
    if net == 'ws':
        p['ws-opts'] = stream['wsSettings']
    return p


def public(value):
    ip = ipaddress.ip_address(value)
    if not ip.is_global or ip.is_multicast:
        raise ValueError('地址非公网')
    return str(ip)


def parse_profile(row):
    address = public(row['IP'])
    raw = base64.b64decode(row['OpenVPN_ConfigData_Base64'], validate=True).decode('utf-8-sig')
    opts = {}
    for line in raw.splitlines():
        parts = line.strip().split()
        if parts and parts[0] in ('proto','remote','cipher','auth','key-direction','comp-lzo'):
            opts[parts[0]] = parts[1:]
    remote = opts['remote']
    port = int(remote[1])
    proto = remote[2] if len(remote)>2 else opts['proto'][0]
    if proto not in ('tcp','tcp-client','tcp4','tcp4-client') or not 1 <= port <= 65535:
        raise ValueError('需要 TCP 配置')
    # Pin the CSV public IP. Never dial an arbitrary hostname from the remote line.
    if remote[0] != address and not re.fullmatch(r'[a-z0-9-]+\.opengw\.net',remote[0],re.I):
        raise ValueError('地址不一致')
    p = dict(type='openvpn', server=address, port=port, proto='tcp', dev='tun')
    for tag in ('ca','cert','key','tls-auth','tls-crypt'):
        m = re.search(rf'<{tag}>\s*(.*?)\s*</{tag}>', raw, re.S)
        if m:
            block = m[1].strip()
            if not block.startswith('-----BEGIN ') or '-----END ' not in block:
                raise ValueError('无效内嵌证书')
            p[tag] = block+'\n'
    if 'ca' not in p or ('cert' in p) != ('key' in p):
        raise ValueError('缺少证书')
    p.update(username='vpn', password='vpn')  # public VPN Gate guest account
    for k in ('cipher','auth','key-direction'):
        if k in opts:
            p[k] = opts[k][0]
    allowed=('AES-256-GCM','AES-128-GCM','CHACHA20-POLY1305','AES-128-CBC','AES-256-CBC','AES-192-CBC','AES-192-GCM')
    preferred=p.get('cipher','AES-128-CBC').upper()
    if preferred=='AES-CBC':preferred='AES-128-CBC'
    if preferred in allowed:
        p['cipher']=preferred
        p['data-ciphers']=list(dict.fromkeys([preferred,*allowed[:4]]))
        p['data-ciphers-fallback']=preferred
    if 'comp-lzo' in opts:
        p['comp-lzo'] = (opts['comp-lzo'] or ['adaptive'])[0]
    return p


OWN_NET = ipaddress.ip_network('219.100.37.0/24')


def residential(host, address):
    if host.strip().lower().startswith('public-vpn-'):
        return False
    try:
        return ipaddress.ip_address(address.strip()) not in OWN_NET
    except ValueError:
        return True  # classification only, parse_profile still validates IP


@dataclass
class Source:
    name: str
    ip: str
    cc: str
    score: int
    speed: int
    ping: int
    sessions: int
    home: bool
    proxy: dict = field(default_factory=dict,repr=False)
    reason: str = ''


def catalog(data):
    lines = data.decode('utf-8-sig','replace').splitlines()
    start = next((i for i,x in enumerate(lines) if x.startswith('#HostName,')), None)
    if start is None:
        raise ValueError('VPN Gate 未返回有效的 CSV 列表')
    lines[start] = lines[start][1:]
    output = []
    for row in csv.DictReader(lines[start:]):
        def val(k):
            return (row.get(k) or '').strip()[:128]
        def number(k):
            x = val(k)
            return int(x) if x.isascii() and x.isdigit() and len(x)<=18 else -1
        name,ip,cc = val('HostName'),val('IP'),val('CountryShort').upper()
        if name == '*':
            break
        item = Source(name,ip,cc,number('Score'),number('Speed'),number('Ping'),
                      number('NumVpnSessions'),residential(name,ip))
        output.append(item)
        try:
            row['IP'] = public(ip)
            item.ip = row['IP']
            if not re.fullmatch('[A-Z]{2}',cc):
                item.reason = '地区无效'
            elif not row.get('OpenVPN_ConfigData_Base64'):
                item.reason = '无 OpenVPN 配置'
            else:
                item.proxy = parse_profile(row)
        except (ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
            item.reason = str(exc) if str(exc) in ('需要 TCP 配置','地址不一致','地址非公网','缺少证书','无效内嵌证书') else '地址或配置无效'
    output.sort(key=lambda x:(-x.speed,-x.score))
    seen = set()
    for item in output:
        if not item.reason:
            if item.ip in seen:
                item.reason = '重复 IP'
            seen.add(item.ip)
    if not output:
        raise ValueError('VPN Gate 返回的列表为空')
    return output


def fetch_catalog(proxy,stop):
    data = downloads.download(URL,proxy,stop,limit=8_000_000,timeout=25)
    guard(stop)
    return catalog(data)


def pick(items,countries,limit,only=True,checked=None):
    pool = [x for x in items if not x.reason and (not only or x.home)
            and (not countries or x.cc in countries) and (not checked or x.ip in checked)]
    return pool if checked else pool[:limit]


def candidates(data,countries,limit):
    pool = pick(catalog(data),countries,limit)
    if not pool:
        raise ValueError('没有匹配的 TCP OpenVPN 配置，请放宽地区或稍后更新列表')
    return [(x.score,x.cc,x.proxy) for x in pool]


def top(rows, count):
    fastest = {}
    for address, _, _, ms in rows:
        fastest[address] = min(float(ms),fastest.get(address,float('inf')))
    return nsmallest(count,fastest,key=fastest.get)


def chain(template, address, vpn):
    entry = native(node_formats.convert(template,address)[0])
    if not entry.get('tls'):
        raise ValueError('配对需要启用 TLS 的 CF 模板')
    return [dict(entry,name='CF'),dict(vpn,name='Gate',**{'dialer-proxy':'CF','handshake-timeout':25,'remote-dns-resolve':True,'dns':['1.1.1.1','8.8.8.8']})]


def config(pair):
    return {'mixed-port':7890,'allow-lan':False,'mode':'rule','ipv6':False,'proxies':pair,'rules':['MATCH,Gate']}


@dataclass
class Result:
    entry: str
    country: str
    pair: list = field(repr=False)
    rounds: int
    ip: str = ''
    kind: str = '未知'
    samples: list = field(default_factory=list)
    error: str = ''
    home: bool = True
    actual_cc: str = ""
    diagnostics: list = field(default_factory=list,repr=False)

    @property
    def median(self):
        return round(statistics.median(self.samples)) if self.samples else 0

    @property
    def jitter(self):
        return round(statistics.pstdev(self.samples)) if self.samples else 0

    @property
    def rank(self):
        return (bool(self.error), not self.home,
                -len(self.samples), self.median+self.jitter, self.median)


def identify(port, auth, ip):
    status,_,body = node_engine.request(port,'https://api.ipapi.is/',auth)
    if status != 200:
        return '未知'
    data = json.loads(body)
    if not isinstance(data,dict) or data.get('ip') != ip:
        return '未知'
    company = data.get('company') or {}
    kind = company.get('type') if isinstance(company,dict) else None
    if data.get('is_datacenter') or kind == 'hosting':
        return '机房'
    if data.get('is_mobile'):
        return '移动网络'
    if kind == 'isp' and data.get('is_datacenter') is False and data.get('is_mobile') is False:
        return '疑似家宽'
    return '未知'


def measure(result, core, stop, stage=lambda msg:None):
    route_checks.probe(result,node_engine,core,stop,stage,guard,identify)


def check_front(entry, core, stop, attempts):
    notes = []
    success = 0
    try:
        with node_engine.alternate(core,entry,stop,diagnostics=notes) as (port, auth):
            for i in range(attempts):
                for url in (route_checks.BACKUP,TRACE):
                    guard(stop)
                    try:
                        _,_,_,error = route_checks.lookup(node_engine.request,port,auth,url)
                        if not error:
                            success += 1
                            break
                    except InterruptedError:
                        raise
                    except route_checks.NETWORK_ERRORS as exc:
                        if not notes: notes.append(route_checks.reason(exc))
    except InterruptedError:
        raise
    except (RuntimeError,OSError):
        notes.append('入口内核启动失败')
    return success, [f'CF 前置 HTTPS {success}/{attempts}',*notes]


def run(rows, template, core, proxy, count, limit, rounds, countries, stop, emit,
        *, selected=None, progress=False, workers=1, preflight=0, min_rate=0):
    entries = top(rows,count)
    if not entries:
        raise ValueError('请先完成入口优选')
    chain(template,entries[0],{})
    guard(stop)
    gates = pick(fetch_catalog(proxy,stop),countries,limit) if selected is None else selected
    if not gates:
        raise ValueError('没有匹配的 TCP 出口，请查看节点列表中的原因')
    emit('total',len(entries)*len(gates))

    fronts = {}
    if preflight:
        def validate(addr):
            emit('front', addr)
            return addr,check_front(chain(template,addr,{})[0],core,stop,preflight)
        for _,job in bounded(entries,validate,workers,stop):
            addr,report = job.result()
            fronts[addr] = report
            emit('front_done',(addr,report[0],preflight))

    def test(pair):
        addr,source = pair
        result = Result(addr,source.cc,chain(template,addr,source.proxy),rounds,home=source.home)
        def stage(msg):
            if progress:
                emit('stage',(addr,source.ip,msg))
        if addr in fronts:
            ok, notes = fronts[addr]
            result.diagnostics.extend(['前置 · '+x for x in notes])
            if ok*100 < min_rate*preflight:
                result.error = 'CF 前置成功率未达标'
                return result
        measure(result,core,stop,stage)
        return result

    guard(stop)
    pairs = ((addr,x) for addr in entries for x in gates)
    if workers==1:
        for pair in pairs:
            guard(stop)
            emit('row',test(pair))
    else:
        for _,job in bounded(pairs,test,workers,stop):
            emit('row',job.result())
        guard(stop)
