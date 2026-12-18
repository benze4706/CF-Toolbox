import os, shutil, subprocess, threading, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
ROOT=Path(__file__).resolve().parent

def find_core():
    candidates=[ROOT/'xray.exe', ROOT/'bin'/'xray'/'xray.exe']
    p=shutil.which('xray'); candidates += [Path(p)] if p else []
    for base in [ROOT.parent, Path.home()/'Downloads', Path.home()/'Desktop', Path(os.environ.get('LOCALAPPDATA',str(Path.home()))), Path(os.environ.get('ProgramFiles','C:/Program Files'))]:
        for folder in [base/'v2rayN',base/'v2rayN-windows-64',base/'v2rayN-With-Core']:
            candidates.extend([folder/'bin'/'xray'/'xray.exe',folder/'bin'/'xray.exe',folder/'xray.exe'])
    return str(next((p for p in candidates if p.is_file()),''))

import hashlib
import io
import json
import re
import tempfile
import zipfile
from downloads import download
from tasks import guard, launch


def install(proxy,stop):
    release=json.loads(download('https://api.github.com/repos/XTLS/Xray-core/releases/latest',proxy,stop))
    tag=release['tag_name']
    if not re.fullmatch(r'v[0-9.]+',tag):
        raise ValueError('版本格式无效')
    asset=next((i for i in release['assets'] if i['name']=='Xray-windows-64.zip'),None)
    if not asset or not re.fullmatch(r'sha256:[0-9a-f]{64}',asset.get('digest') or ''):
        raise ValueError('发行信息缺少 SHA-256，请手选本机内核')
    url=f'https://github.com/XTLS/Xray-core/releases/download/{tag}/{asset["name"]}'
    data=download(url,proxy,stop,128*1024*1024,180)
    if 'sha256:'+hashlib.sha256(data).hexdigest()!=asset['digest']:
        raise ValueError('内核校验失败')
    dest=ROOT/'bin'/'xray'
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as d, zipfile.ZipFile(io.BytesIO(data)) as z:
        exe=Path(d)/'xray.exe'
        if z.getinfo('xray.exe').file_size>200*1024*1024:
            raise ValueError('内核体积异常')
        exe.write_bytes(z.read('xray.exe'))
        guard(stop)
        test=subprocess.run([str(exe),'version'],timeout=10,capture_output=True,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if test.returncode or b'Xray' not in test.stdout:
            raise ValueError('版本检查失败')
        guard(stop)
        target=dest/'xray.exe'
        if target.exists():
            shutil.copy2(target,Path(d)/'old.exe')
            os.replace(Path(d)/'old.exe',dest/'xray.previous.exe')
        os.replace(exe,target)
        return str(target)


def rollback():
    """Switch back to the validated previous Xray binary, keeping the current one as backup."""
    dest=ROOT/'bin'/'xray'
    active=dest/'xray.exe'
    previous=dest/'xray.previous.exe'
    if not previous.is_file():
        raise ValueError('没有可回滚的 Xray 内核')
    test=subprocess.run([str(previous),'version'],timeout=10,capture_output=True,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if test.returncode or b'Xray' not in test.stdout:
        raise ValueError('备份内核校验失败，已保留当前内核')
    hold=dest/'xray.rollback.tmp'
    if active.exists():
        os.replace(active,hold)
    try:
        os.replace(previous,active)
    except OSError:
        if hold.exists() and not active.exists():
            os.replace(hold,active)
        raise
    if hold.exists():
        os.replace(hold,previous)
    return str(active)


def setup(win,path,app):
    proxy=app.options['proxy']
    dialog=tk.Toplevel(win)
    dialog.title('下载安装 Xray')
    dialog.transient(win)
    dialog.grab_set()
    stop=threading.Event()
    result=[]
    ttk.Label(dialog,text=f'通过 {proxy} 下载并校验 Windows x64 内核…',padding=15).pack()
    ttk.Button(dialog,text='取消',command=stop.set).pack()
    dialog.protocol('WM_DELETE_WINDOW',stop.set)
    dialog.cancel_task=stop.set
    dialog.active=lambda:not result
    def worker():
        try:
            result.append((True,install(proxy,stop)))
        except InterruptedError:
            result.append((False,'已停止'))
        except Exception as exc:
            result.append((False,str(exc)))
    def poll():
        if not result:
            dialog.after(100,poll)
            return
        ok,msg=result[0]
        dialog.destroy()
        if app.closing:
            return
        if ok:
            path.set(msg)
            messagebox.showinfo('内核','已校验并安装 '+msg,parent=win)
        elif not stop.is_set():
            messagebox.showerror('下载失败',msg+'。可调整主窗口下载设置或选择本机内核。',parent=win)
    launch(worker)
    dialog.after(100,poll)
