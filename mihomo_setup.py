"""Mihomo release management. No administrator privileges or changes to PATH."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
API = 'https://api.github.com/repos/MetaCubeX/mihomo/releases/latest'
BASE = 'https://github.com/MetaCubeX/mihomo'
TAG = r'v\d+\.\d+\.\d+'


def guard(stop):
    if stop.is_set():
        raise InterruptedError('已取消')


def fetch(url,proxy,stop,limit,timeout):
    from downloads import download
    return download(url,proxy,stop,limit=limit,timeout=timeout)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version(exe):
    if not exe or not Path(exe).is_file():
        return ''
    try:
        run = subprocess.run([str(Path(exe).resolve()),'-v'],timeout=8,capture_output=True,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.SubprocessError):
        return ''
    m = re.search(r'\bmihomo\s+(?:Meta\s+)?(v?\d+\.\d+\.\d+)\s+windows\s+amd64\b',
                  (run.stdout+run.stderr).decode('utf8','replace'),re.I)
    return 'v'+m[1].lstrip('vV') if m and not run.returncode else ''


def bundled():
    return ROOT/'bin'/'mihomo'/'mihomo.exe'


def info(proxy,stop,exe=''):
    guard(stop)
    release = json.loads(fetch(API,proxy,stop,8_000_000,30))
    tag = release.get('tag_name','')
    if release.get('draft') or release.get('prerelease') or not re.fullmatch(TAG,tag):
        raise ValueError('未找到可验证的正式版')
    assets = {x['name']:x for x in release.get('assets',[])}
    for arch in ('amd64-compatible','amd64-v1','amd64'):
        name = f'mihomo-windows-{arch}-{tag}.zip'
        if name in assets:
            break
    else:
        raise ValueError('没有匹配的 Windows x64 正式版')
    digest = assets[name].get('digest') or ''
    if not re.fullmatch('sha256:[a-f0-9]{64}',digest):
        raise ValueError('缺少 GitHub SHA-256，已停止')
    guard(stop)
    current = version(exe)
    key = lambda v: tuple(map(int,v[1:].split('.')))
    return dict(tag=tag,url=f'{BASE}/releases/download/{tag}/{name}',
                sha256=digest[7:],current=current,newer=not current or key(tag)>key(current))


def materialize(release,proxy,stop,dest):
    data = fetch(release['url'],proxy,stop,64*1024**2,180)
    guard(stop)
    if sha(data)!=release['sha256']:
        raise ValueError('Mihomo 下载校验失败')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = [f for f in z.infolist() if f.filename.lower().endswith('.exe')]
        if len(files)!=1 or not 0<files[0].file_size<=128*1024**2:
            raise ValueError('Mihomo 压缩包异常')
        binary = z.read(files[0])
    exe = dest/'mihomo.exe'
    exe.write_bytes(binary)
    if version(exe)!=release['tag']:
        raise ValueError('Mihomo 版本或 Windows x64 平台验证失败')
    guard(stop)
    tag = release['tag']
    license_data = fetch(f'https://raw.githubusercontent.com/MetaCubeX/mihomo/{tag}/LICENSE',
                         proxy,stop,500000,30)
    if len(license_data)<200 or b'license' not in license_data.lower() or b'<html' in license_data.lower():
        raise ValueError('无法取得该版本许可证')
    (dest/'LICENSE').write_bytes(license_data)
    meta = dict(version=tag,source=release['url'],sha256=release['sha256'],
                exe_sha256=sha(binary),source_code=f'{BASE}/tree/{tag}')
    (dest/'version.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    guard(stop)


def verified(folder):
    binary = folder/'mihomo.exe'
    meta = json.loads((folder/'version.json').read_text('utf8'))
    if sha(binary.read_bytes())!=meta.get('exe_sha256') or not (folder/'LICENSE').is_file():
        raise ValueError('备份文件不完整或校验失败')
    tag = version(binary)
    if not tag or tag!=meta.get('version'):
        raise ValueError('备份内核版本不符')
    return tag


def activate(dest,new):
    # Only the managed directory is switched. User-selected cores remain untouched.
    old = dest.with_name('mihomo.previous')
    if not dest.exists():
        os.replace(new,dest)
        return
    verified(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        archived = Path(tmp)/'older'
        if old.exists():
            os.replace(old,archived)
        try:
            os.replace(dest,old)
            try:
                os.replace(new,dest)
            except Exception:
                os.replace(old,dest)
                raise
        except Exception:
            if archived.exists():
                os.replace(archived,old)
            raise


def install(release,proxy,stop):
    dest = bundled().parent
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new = Path(tmp)/'new'
        new.mkdir()
        materialize(release,proxy,stop,new)
        guard(stop)
        activate(dest,new)
    return release['tag']


def rollback(stop):
    dest = bundled().parent
    old = dest.with_name('mihomo.previous')
    if not old.is_dir():
        raise ValueError('没有可回滚的 Mihomo 版本')
    tag = verified(old)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new = Path(tmp)/'new'
        shutil.copytree(old,new)
        guard(stop)
        activate(dest,new)
    return tag
