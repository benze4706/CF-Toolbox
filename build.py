"""Build from a clean checkout with the Windows x64 runtime in runtime/."""
from pathlib import Path
import os, re, hashlib, subprocess, zipfile

os.chdir(Path(__file__).resolve().parent)
base='CF-Toolbox-v1.0'
dest=Path('dist')
dest.mkdir(exist_ok=True)
app='catalog center cf_check colo core_setup domain_pool downloads endpoints history_view jobs node_check node_formats node_engine probe regions resume settings storage table_tools tasks'.split()
common=[n+'.py' for n in app]+'start.bat install_xray.ps1 bundled-v4.txt bundled-v6.txt colo-cities.json README.md CHANGELOG.md'.split()
source=common+'build.py regression.py test_center.py test_history.py test_resume.py test_formats.py Setup.cs Launcher.cs .gitignore BUGS.md TODO.md ROADMAP.md REQUIREMENTS.md ARCHITECTURE.md AGENTS.md TEST_PLAN.md'.split()
for f in source:
    if re.search(r'(?i)[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}|[a-z]:\\users\\|github_pat_[a-z0-9]{20}|ghp_[a-z0-9]{30}',Path(f).read_text(encoding='utf-8-sig')):
        raise ValueError('Review '+f)
def archive(name,files):
    p=dest/(base+'-'+name+'.zip')
    with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:
        for f in files:z.write(f,base+'/'+str(f))
    with zipfile.ZipFile(p) as z:
        if z.testzip():raise IOError(p)
    return p
src=archive('Source',source)
csc=[os.environ['WINDIR']+r'\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/target:winexe','/platform:x64','/optimize+','/r:System.Windows.Forms.dll']
subprocess.run(csc+['/out:CF-Toolbox.exe','Launcher.cs'],check=True)
if not Path('runtime/python.exe').exists():raise FileNotFoundError('runtime/python.exe')
portable=archive('Windows-x64',common+['CF-Toolbox.exe']+[p for p in sorted(Path('runtime').rglob('*')) if p.is_file() and '__pycache__' not in p.parts])
setup=dest/(base+'-Setup-x64.exe')
subprocess.run(csc+['/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll','/resource:'+str(portable)+',payload.zip','/out:'+str(setup),'Setup.cs'],check=True)
(dest/(base+'-SHA256.txt')).write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in (src,portable,setup)),encoding='ascii')


