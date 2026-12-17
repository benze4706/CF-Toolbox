"""One new directory per immutable snapshot."""
import csv
import json
import tempfile
from pathlib import Path
from datetime import datetime
from settings import ROOT, SOURCES


def matches(tags, group):
    return group=='全部' or group in tags or (group=='亚洲' and bool(tags & {'hk','jp','sg','kr','tw'}))


def select(tags, group):
    return sorted(ip for ip,groups in tags.items() if matches(groups,group))


def snapshot(tags,rows,stats,failed,meta,scope):
    root=ROOT/'results'
    root.mkdir(exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    with tempfile.TemporaryDirectory(dir=root) as temp:
        p=Path(temp)
        def lines(name,items):
            (p/name).write_text('\n'.join(items),encoding='utf8')
        def table(name,header,items):
            with (p/name).open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f)
                w.writerow(header)
                w.writerows(items)
        lines('available.txt',(r[0] for r in rows))
        lines('candidates.txt',sorted(tags))
        lines('scope.txt',scope)
        table('result.csv',['IP','colo','ms'],rows)
        table('sources.csv',['URL','IP数','状态'],stats)
        table('failed.csv',['IP','原因'],failed)
        for group in [*SOURCES,'本地','官方随机']:
            lines(f'候选_{group}.txt',select(tags,group))
        by_colo={}
        for ip,colo,_ in rows:
            by_colo.setdefault(colo,[]).append(ip)
        for colo,ips in by_colo.items():
            lines(f'可用_{colo}.txt',ips)
        meta=meta.copy()
        meta['summary']=[len(tags),len(rows)+len(failed),len(rows)]
        table('observations.csv',['IP','colo','time'],meta.pop('_observations',[]))
        (p/'batch.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
        target=root/(stamp+'_'+p.name)
        p.rename(target)
        return target
