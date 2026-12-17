"""Recover immutable snapshots without performing network requests."""
import csv
import json
import re
import shutil
import tempfile
from pathlib import Path
import storage, settings, jobs
from endpoints import endpoint, fmt


def mark(batch=None,result=None):
    def name(b):
        return b.directory.name if b and b.directory else ''
    settings.save(storage.ROOT/'session.json',dict(current=name(batch),result=name(result)))


def read_batch(path):
    def lines(name):
        f=path/name
        return f.read_text('utf-8-sig').splitlines() if f.exists() else []
    def table(name):
        f=path/name
        if not f.exists():
            return []
        with f.open(encoding='utf-8-sig',newline='') as stream:
            rows=csv.reader(stream)
            next(rows,None)
            return list(rows)
    def canonical(ip):
        return fmt(*endpoint(ip))
    tags={canonical(ip):set() for ip in lines('candidates.txt') if ip.strip()}
    for group in [*settings.SOURCES,'本地','官方随机']:
        for ip in lines('候选_'+group+'.txt'):
            if ip in tags:
                tags[ip].add(group)
    for groups in tags.values():
        if not groups:
            groups.add('本地')
    meta=settings.load(path/'batch.json',{})
    origins=meta.pop('sources_by_endpoint',{})
    if not isinstance(origins,dict):
        raise ValueError('来源记录格式错误')
    meta['_observations']=table('observations.csv')
    rows=[(canonical(ip),code,int(ms)) for ip,code,ms in table('result.csv') if re.fullmatch('[A-Z]{3}',code)]
    scope=lines('scope.txt') or [r[0] for r in rows]
    return jobs.Batch(tags=tags,rows=rows,stats=table('sources.csv'),failed=table('failed.csv'),
                      meta=meta,scope=scope,directory=path,origins=origins)


def recover():
    folder=storage.ROOT/'results'
    try:
        session=settings.load(storage.ROOT/'session.json',{})
    except ValueError:
        session={}
    if session.get('current')=='' or not folder.exists():
        return None,None
    paths={p.name:p for p in sorted(folder.iterdir(),reverse=True)
           if p.is_dir() and (p/'candidates.txt').exists()}
    current=result=None
    first=session.get('current')
    for name in dict.fromkeys([first,session.get('result'),*paths]):
        if name not in paths:
            continue
        if current and not (paths[name]/'result.csv').exists():
            continue
        try:
            b=read_batch(paths[name])
        except (ValueError,TypeError,OSError,csv.Error):
            continue
        if current is None:
            current=b
        if b.scope:
            result=b
            break
    return current,result


def migrate(folder,activate=True):
    src=Path(folder)
    if (src/'results').is_dir():
        src=src/'results'
    dest=storage.ROOT/'results'
    dest.mkdir(exist_ok=True)
    paths=[src] if (src/'candidates.txt').exists() else sorted(src.iterdir(),reverse=True)
    valid=[]
    for p in paths:
        if not p.is_dir() or not (p/'candidates.txt').is_file():
            continue
        try:
            read_batch(p)
        except (ValueError,OSError,TypeError,csv.Error):
            continue
        target=dest/p.name
        suffix=0
        while target.exists() and target.resolve()!=p.resolve():
            files=[f for f in p.iterdir() if f.is_file() and not f.is_symlink() and f.suffix in {'.csv','.txt','.json'}]
            if all((target/f.name).is_file() and (target/f.name).read_bytes()==f.read_bytes() for f in files):
                break
            suffix+=1
            target=dest/(p.name+'_import'+str(suffix))
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=dest) as tmp:
                for f in p.iterdir():
                    if f.is_file() and not f.is_symlink() and f.suffix in {'.csv','.txt','.json'}:
                        shutil.copyfile(f,Path(tmp)/f.name)
                Path(tmp).rename(target)
        valid.append(target)
    if not valid:
        raise ValueError('未找到完整批次，请选择旧版程序目录或 results 文件夹')
    first=read_batch(valid[0])
    last=next((b for b in map(read_batch,valid) if b.scope),None)
    if activate:
        mark(first,last)
    return first,last
