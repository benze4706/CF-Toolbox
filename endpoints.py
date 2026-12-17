"""Canonical public endpoints shared by imports, probes and VLESS."""
import csv
import ipaddress
import json
import re


def fmt(host, port):
    if not re.fullmatch(r'[0-9]{1,5}', str(port)) or not 1 <= int(port) <= 65535:
        raise ValueError('无效端口')
    addr = ipaddress.ip_address(host)
    if not addr.is_global or addr.is_multicast or '%' in host:
        raise ValueError('非公网单播地址')
    return f'[{addr}]:{int(port)}' if addr.version == 6 else f'{addr}:{int(port)}'


def endpoint(value):
    value = value.strip()
    port = '443'
    if value.startswith('['):
        match = re.fullmatch(r'\[([0-9a-fA-F:.]+)\](?::([0-9]+))?', value)
        if not match:
            raise ValueError('IPv6 格式错误')
        value, port = match[1], match[2] or port
    elif value.count(':') == 1:
        value, port = value.split(':')
    canonical = fmt(value, port)
    host, port = canonical.rsplit(':', 1)
    return host.strip('[]'), int(port)


HOSTS = ('ip','address','host','ipv4','ipv6','ip地址','地址')
PORTS = ('port','端口')
MISSING = object()


def parse(text, errors=None, stop=None):
    errors = errors if errors is not None else []
    out = set()

    def add(raw, line, port=MISSING):
        try:
            raw = str(raw).strip()
            host, current = endpoint(raw)
            if port is not MISSING:
                port = str(port).strip()
                if (raw.count(':') == 1 or ']:' in raw) and str(current) != port:
                    raise ValueError('端口冲突')
                current = port
            out.add(fmt(host, current))
        except ValueError:
            errors.append(line)

    def visit(obj, pos):
        if stop and stop.is_set():
            raise InterruptedError
        if isinstance(obj, list):
            for i, item in enumerate(obj, 1):
                visit(item, i)
        elif isinstance(obj, dict):
            row = {k.lower(): v for k,v in obj.items()}
            key = next((k for k in HOSTS if k in row), None)
            if key:
                add(row[key], pos, next((row[k] for k in PORTS if k in row), MISSING))
            else:
                for value in obj.values():
                    visit(value, pos)
        elif isinstance(obj, str):
            tokens(obj, pos)

    def tokens(line, pos):
        for part in re.split(r"""[\s,;'"<>|]+""", line.split('#',1)[0]):
            if re.match(r'^\d+\.\d+\.\d+\.', part) or part.startswith('[') or part.count(':') >= 2:
                add(part, pos)

    text = text.lstrip('\ufeff \t\r\n')
    if text.startswith(('{','[')) and not re.match(r'^\[[\da-fA-F:.]+\]',text):
        try:
            parsed=json.loads(text)
        except json.JSONDecodeError:
            errors.append(1)
            return out
        visit(parsed, 1)
        return out
    header = None
    for num, line in enumerate(text.splitlines(), 1):
        if stop and stop.is_set():
            raise InterruptedError
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        cells = [s.strip() for s in next(csv.reader([line]))]
        keys = [s.lower() for s in cells]
        if header is None and any(k in HOSTS for k in keys):
            header = (next(keys.index(k) for k in HOSTS if k in keys),
                      next((keys.index(k) for k in PORTS if k in keys), None))
        elif header is not None:
            h,p = header
            if h >= len(cells) or (p is not None and p >= len(cells)):
                errors.append(num)
            else:
                add(cells[h],num,cells[p] if p is not None else MISSING)
        elif len(cells)>1 and cells[1].split('#')[0].strip().lstrip('+-').isdecimal():
            add(cells[0],num,cells[1].split('#')[0].strip())
        else:
            tokens(line,num)
    return out
