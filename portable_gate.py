"""Self-contained Mihomo profiles. No references to the desktop SOCKS pool."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from gate import public
from gate_ports import eligible
from tasks import guard


def choose(results, count, only):
    if not 1 <= count <= 10:
        raise ValueError('导出数量应为 1–10')
    selected = {}
    for r in eligible(results,only):
        selected.setdefault(r.ip,r)
        if len(selected) == count:
            break
    if not selected:
        raise ValueError('没有符合条件的组合，请检查出口核验、家宽筛选和 80% 成功率门槛')
    return list(selected.values())


def profile(routes):
    if not routes:
        raise ValueError('没有可导出的线路')
    proxies, names = [], []
    for i,r in enumerate(routes,1):
        entry,exit_node = r.pair
        if (entry.get('type') not in ('vmess','vless','trojan') or not entry.get('tls')
                or 'dialer-proxy' in entry or exit_node.get('type') != 'openvpn'
                or public(exit_node.get('server','')) != r.ip):
            raise ValueError('入口或出口不满足独立导出条件')
        public(entry.get('server',''))
        for key in ('ca','cert','key','tls-auth','tls-crypt'):
            if key=='ca' or key in exit_node:
                data = exit_node.get(key,'')
                if not data.startswith('-----BEGIN ') or '-----END ' not in data:
                    raise ValueError('证书和密钥必须内嵌，不能引用本机文件')
        front = f'CF-{i:02}'
        name = f'Gate-{i:02}-{r.country}'
        proxies.extend([dict(entry,name=front),
                        dict(exit_node,name=name,**{'dialer-proxy':front})])
        names.append(name)
    groups = []
    choices = names
    if len(names)>1:
        choices = ['自动切换',*names]
        groups.append(dict(name='自动切换',type='fallback',proxies=names,
                           url='https://www.cloudflare.com/cdn-cgi/trace',interval=120,lazy=False))
    groups.insert(0,dict(name='家宽出口',type='select',proxies=choices))
    return {'mixed-port':7890,'allow-lan':False,'mode':'rule','log-level':'warning',
            'ipv6':False,'proxies':proxies,'proxy-groups':groups,'rules':['MATCH,家宽出口']}


def yaml_bytes(config):
    # Each flow-style object is a JSON subset of YAML. Escape all PEM newlines.
    def scalar(v):
        return json.dumps(v,ensure_ascii=False,allow_nan=False).replace('\u0085','\\u0085').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
    lines = ['# CF Toolbox | Mihomo | Private credentials inside']
    for k,v in config.items():
        if isinstance(v,list):
            lines.append(k+':')
            lines.extend('  - '+scalar(item) for item in v)
        else:
            lines.append(k+': '+scalar(v))
    return ('\n'.join(lines)+'\n').encode('utf8')


def check(core, payload, stop):
    guard(stop)
    exe = str(Path(core).resolve())
    with tempfile.TemporaryDirectory(prefix='cft-check-') as folder:
        path = Path(folder)/'profile.yaml'
        path.write_bytes(payload)
        with subprocess.Popen([exe,'-t','-d',folder,'-f',str(path)],cwd=folder,
                              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            deadline = time.monotonic()+20
            try:
                while proc.poll() is None:
                    guard(stop)
                    if time.monotonic() >= deadline:
                        raise ValueError('Mihomo 配置检查超时，未导出')
                    stop.wait(.1)
                if proc.returncode:
                    raise ValueError('Mihomo 拒绝了配置，请检查内核的 OpenVPN 支持和节点参数，未导出')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()


def save(routes, core, path, stop):
    path = Path(path)
    if path.suffix.lower() not in ('.yaml','.yml'):
        raise ValueError('请选择 .yaml 或 .yml 文件')
    payload = yaml_bytes(profile(routes))
    check(core,payload,stop)
    guard(stop)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staging = Path(tmp)/'profile.yaml'
        staging.write_bytes(payload)
        guard(stop)
        os.replace(staging,path)
    return f'已通过本机内核配置检查并导出 {len(routes)} 条线路。请在目标设备导入 YAML 并切换到规则模式。'
