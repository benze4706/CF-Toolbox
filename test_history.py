import tempfile
import time
from pathlib import Path
from unittest.mock import patch
import cf_check as c
import settings,storage,downloads,probe,resume


def check(name,condition):
    if not condition:
        raise RuntimeError(name)
    print('PASS',name)


def wait():
    end=time.monotonic()+6
    while app.busy or getattr(app,'background',False):
        root.update()
        time.sleep(.01)
        if time.monotonic()>end:
            raise TimeoutError
    root.update()


with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    settings.PREFS=p/'settings.json'
    settings.CONFIG=p/'sources.json'
    storage.ROOT=p
    root=c.tk.Tk()
    root.withdraw()
    app=c.App(root)
    app.sources={'https://example.org/list':dict(group='hk',enabled=True)}
    app.network.set('测试网络 A')
    ips={'1.1.1.1:443','8.8.8.8:8443'}
    with patch.object(downloads,'fetch',return_value=(ips,[])) as fetch, patch.object(probe,'probe',return_value=(28,'HKG')) as measure:
        app.start(True,False)
        wait()
        check('pull only',fetch.call_count==1 and not measure.called)
        app.start(True,True)
        wait()
        check('one request total',fetch.call_count==1 and measure.call_count==4)
        old=app.last_dir
        before={f:f.read_bytes() for f in old.iterdir()}
        app.filter.set('jp')
        app.start(True,True)
        wait()
        check('no refetch on empty filter',fetch.call_count==1 and measure.call_count==4 and '无待测' in app.status.get())
        app.filter.set('全部')
        app.export()
        wait()
        app.clear_candidates()
        h=app.history()
        wait()
        check('export dedup',len(h.entries)==2)
        h.query.set('测试网络 A')
        check('network search',len(h.folders)==2)
        h.query.set('拉取')
        check('type search',len(h.folders)==1)
        h.view()
        wait()
        check('view only restores',set(app.batch.tags)==ips and not app.rows and fetch.call_count==1 and measure.call_count==4)
        h=app.history()
        wait()
        h.copy()
        wait()
        check('copy successful',set(root.clipboard_get().splitlines())==ips)
        h.retest()
        wait()
        check('retest no pull',app.batch.meta['mode']=='历史复测' and fetch.call_count==1 and measure.call_count==8)
        check('no overwrite',app.last_dir!=old and before=={f:f.read_bytes() for f in old.iterdir()})
        app.clear_candidates()
        app.start(True,True)
        wait()
        check('empty pool one click',fetch.call_count==2 and measure.call_count==12)
        app.start(True,False)
        wait()
        check('explicit refresh',fetch.call_count==3 and measure.call_count==12)
        app.close()
        root=c.tk.Tk()
        root.withdraw()
        app=c.App(root)
        wait()
        app.start(True,True)
        wait()
        check('restart reuse',fetch.call_count==3 and measure.call_count==16)
        app.close()
