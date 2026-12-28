"""Assemble a clean Windows preview; never include current settings or history."""
import hashlib
import json
import shutil
import sys
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent
DEST=ROOT/'dist'
APP=DEST/'staging'
NAME='CF-Toolbox-v1.2.1'
WHEELS={
'PySide6_Essentials-6.8.3-cp39-abi3-win_amd64.whl':'3c0fae5550aff69f2166f46476c36e0ef56ce73d84829eac4559770b0c034b07',
'shiboken6-6.8.3-cp39-abi3-win_amd64.whl':'bca3a94513ce9242f7d4bbdca902072a1631888e0aa3a8711a52cc5dbe93588f'}
FILES=('desktop workbench cleanup_data catalog center cf_check colo core_setup domain_pool '
       'downloads endpoints history_view jobs node_check node_engine node_formats probe regions '
       'entry_ui gate gate_dialog gate_ports mihomo_setup portable_gate route_checks selection_ui resume settings storage table_tools tasks unlock_checks').split()
XRAY_VERSION='v26.11.9'
XRAY_SHA256='1262522266337b824f07beb8e1375786b437683b3890105469088f8e17e0a69d'
XRAY_URL='https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-windows-64.zip'

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def stage(runtime,wheels,xray_zip,mihomo_zip):
    if APP.exists():
        raise ValueError('Move existing dist/staging before building')
    APP.mkdir(parents=True)
    for f in [n+'.py' for n in FILES]+['Start-CF.bat','start.bat','README.md',
            'CHANGELOG.md','THIRD_PARTY.md','bundled-v4.txt','bundled-v6.txt','colo-cities.json']:
        shutil.copyfile(ROOT/f,APP/f)
    shutil.copytree(ROOT/'licenses',APP/'licenses')
    shutil.copytree(ROOT/'assets',APP/'assets')
    xray_zip=Path(xray_zip)
    if not xray_zip.is_file() or digest(xray_zip)!=XRAY_SHA256:
        raise ValueError('Xray archive checksum mismatch')
    core_dir=APP/'bin'/'xray'
    core_dir.mkdir(parents=True)
    with ZipFile(xray_zip) as archive:
        item=archive.getinfo('xray.exe')
        if item.file_size>64*1024*1024:
            raise ValueError('Xray executable size is invalid')
        (core_dir/'xray.exe').write_bytes(archive.read('xray.exe'))
    (core_dir/'version.json').write_text(json.dumps(dict(version=XRAY_VERSION,source=XRAY_URL,sha256=XRAY_SHA256),indent=2),encoding='utf8')
    if sys.platform=='win32':
        check=subprocess.run([str(core_dir/'xray.exe'),'version'],timeout=15,capture_output=True,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if check.returncode or b'Xray' not in check.stdout:
            raise ValueError('Bundled Xray version check failed')
    import mihomo_setup
    folder=APP/'bin'/'mihomo'
    folder.mkdir()
    meta=json.loads((ROOT/'mihomo-bundle.json').read_text(encoding='utf8'))
    if digest(mihomo_zip)!=meta['sha256']:
        raise ValueError('Mihomo archive checksum mismatch')
    with ZipFile(mihomo_zip) as archive:
        [item]=[f for f in archive.infolist() if f.filename.lower().endswith('.exe')]
        exe=folder/'mihomo.exe'
        exe.write_bytes(archive.read(item))
    shutil.copyfile(ROOT/'licenses'/'Mihomo-GPL-3',folder/'LICENSE')
    shutil.copyfile(ROOT/'mihomo-bundle.json',folder/'version.json')
    if digest(exe)!=meta['exe_sha256'] or (sys.platform=='win32' and mihomo_setup.version(exe)!=meta['version']):
        raise ValueError('Mihomo executable check failed')
    shutil.copytree(runtime,APP/'runtime',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for name,expected in WHEELS.items():
        path=wheels/name
        if digest(path)!=expected:
            raise ValueError('Wheel checksum mismatch')
        with ZipFile(path) as archive:
            for member in archive.namelist():
                f=Path(member)
                if "__pycache__" in f.parts: continue
                if (member.startswith('shiboken6/') or '.dist-info/' in member or
                    member.startswith(('PySide6/support/',)) or
                    (f.parent.as_posix()=='PySide6' and
                     (f.suffix=='.py' or f.stem in {'QtCore','QtGui','QtWidgets','Qt6Core','Qt6Gui','Qt6Widgets'} or
                      (f.suffix=='.dll' and not f.name.startswith(('Qt','opengl','pyside6qml'))))) or
                    member in {'PySide6/plugins/platforms/qwindows.dll',
                               'PySide6/plugins/platforms/qoffscreen.dll'}):
                    archive.extract(member,APP)
    if sys.platform=='win32':
        import os
        compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        subprocess.run([str(compiler),'/nologo','/target:winexe','/platform:x64','/optimize+',
                        '/win32icon:'+str(ROOT/'app.ico'),'/out:'+str(APP/'CF-Toolbox.exe'),str(ROOT/'PreviewLauncher.cs')],check=True)
    files={f.relative_to(APP).as_posix():digest(f) for f in APP.rglob('*') if f.is_file()}
    (DEST/'payload.txt').write_text('\n'.join(n.replace('/', '\\') for n in files),encoding='utf-8-sig')
    (APP/'package.json').write_text(json.dumps(files,indent=2),encoding='utf8')
    (APP/'portable.flag').touch()
    output=DEST/(NAME+'-Windows-x64.zip')
    with ZipFile(output,'w',ZIP_DEFLATED) as z:
        for f in sorted(APP.rglob('*')):
            if f.is_file():z.write(f,NAME+'/'+f.relative_to(APP).as_posix())
    with ZipFile(output) as z:
        if z.testzip():raise ValueError('Bad archive')
    print(output,output.stat().st_size,digest(output))

if __name__=='__main__':
    if len(sys.argv)<5:
        raise SystemExit('usage: python build_preview.py RUNTIME WHEELS XRAY_ZIP MIHOMO_ZIP')
    stage(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]))
