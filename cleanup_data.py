"""Remove only known preview data after explicit interactive uninstall consent."""
import os
import re
import sys
from pathlib import Path

def linked(p):
    return p.is_symlink() or getattr(p,'is_junction',lambda:False)()

def clean(root):
    if linked(root):
        raise ValueError('Data root is a link')
    if not root.is_dir():
        return
    for name in ('settings.json','sources.json','catalog.json','history.sqlite3',
                 'history.sqlite3-journal','history.sqlite3-shm','history.sqlite3-wal',
                 'official-v4.txt','official-v6.txt','session.json','node-last.json'):
        (root/name).unlink(missing_ok=True)
    for folder, pattern in [('source-cache',r'[0-9a-f]{16}\.(txt|json)'),
                             ('Updates',r'CF-Toolbox-v\d+\.\d+(?:\.\d+)?(?:-(?:alpha|beta|rc)\.\d+)?-'
                                        r'(?:(?:Setup-x64\.exe|Windows-x64\.zip)|(?:Setup-x64|Windows-x64)\.part)')]:
        parent=root/folder
        if parent.is_dir() and not linked(parent):
            for item in parent.iterdir():
                if item.is_file() and re.fullmatch(pattern,item.name):
                    item.unlink()
            if not any(parent.iterdir()):parent.rmdir()
    results=root/'results'
    if results.is_dir() and not linked(results):
        for batch in results.iterdir():
            if not batch.is_dir() or linked(batch) or not re.fullmatch(r'\d{8}_\d{6}_\d{6}_tmp[\w-]+',batch.name):
                continue
            for item in batch.iterdir():
                if item.is_file() and re.fullmatch(r'batch\.json|(result|observations|sources|failed)\.csv|(available|candidates|scope|候选_[^\\/]+|可用_[A-Z]{3})\.txt',item.name):
                    item.unlink()
            if not any(batch.iterdir()):batch.rmdir()
        if not any(results.iterdir()):results.rmdir()
    if not any(root.iterdir()):root.rmdir()

if __name__=='__main__' and sys.argv[1:]==['--delete-preview-data']:
    clean(Path(os.environ['LOCALAPPDATA'])/'CF-Toolbox')
