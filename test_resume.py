import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
import settings as cfg, storage, resume, jobs, cf_check as c, node_check as n
import uuid,tempfile,time,json
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

def check(name,val):
    if not val:raise RuntimeError(name)
    print('PASS',name)

def wait(app,pred):
    until=time.monotonic()+6
    while pred():
        app.root.update()
        time.sleep(.01)
        if time.monotonic()>until:raise TimeoutError
    app.root.update()

def children(widget):
    for w in widget.winfo_children():
        yield w
        yield from children(w)

def click(w,name):
    next(b for b in children(w) if isinstance(b,ttk.Button) and b['text']==name).invoke()

with tempfile.TemporaryDirectory() as d:
    storage.ROOT=p=Path(d)
    cfg.PREFS=p/'settings.json'
    cfg.CONFIG=p/'sources.json'
    a,b='1.1.1.1:8443','[2606:4700::1]:443'
    rows=[(a,'SIN',55),(b,'HKG',90)]
    batch=jobs.Batch(tags={a:{'sg'},b:{'hk'}},rows=rows,scope=[a,b])
    batch.save()
    jobs.Batch(tags={**batch.tags,'8.8.8.8:443':{'本地'}}).save()
    check('legacy snapshot',resume.recover()[1].rows==rows)
    old=p
    storage.ROOT=p/'new'
    storage.ROOT.mkdir()
    resume.migrate(old)
    root=tk.Tk()
    app=c.App(root)
    wait(app,lambda:app.busy)
    check('restore candidates + last test',len(app.batch.tags)==3 and app.rows==rows)
    app.view.set('新加坡')
    check('main region',app.visible_rows()==[rows[0]])
    app.view.set('全部')
    uid=str(uuid.uuid4())
    template=f'vless://{uid}@example.org:443?security=tls&type=ws&path=%2Fws%3Fx%3D1#Demo'
    q=n.quick(app)
    next(e for e in children(q) if isinstance(e,ttk.Entry) and not isinstance(e,ttk.Combobox)).insert(0,template)
    next(e for e in children(q) if isinstance(e,ttk.Combobox)).set('新加坡')
    click(q,'复制链接到剪贴板')
    one=root.clipboard_get()
    u=urlsplit(one)
    check('only SG',u.hostname=='1.1.1.1' and u.port==8443 and u.username==uid and one.count('vless://')==1)
    params=parse_qs(u.query)
    check('host fallback',params['sni']==params['host']==['example.org'] and params['path']==['/ws?x=1'])
    def fake(items,exe,services,stop,events):
        for label,_ in items:
            events.put(('row',[label,'8.8.8.8','JP' if label==b else 'US','sample',80,'']+['未测']*len(n.SERVICES)))
        events.put(('done',None))
    with patch.object(n,'find_core',return_value=__file__),patch.object(n,'run',fake):
        w=n.attach(app)
        next(x for x in children(w) if isinstance(x,tk.Text)).insert('1.0',template)
        combos=[x for x in children(w) if isinstance(x,ttk.Combobox)]
        combos[0].set('主表筛选后入口')
        tree=next(x for x in children(w) if isinstance(x,ttk.Treeview))
        def view():return [tree.item(i,'values') for i in tree.get_children()]
        check('preview',[(r[1],int(r[3]),r[-1]) for r in view()]==[(a,55,'待检测'),(b,90,'待检测')])
        combos[-2].set('香港')
        check('filter preview',len(view())==1 and view()[0][1]==b)
        click(w,'全选 / 取消')
        check('checked preview',view()[0][0]=='☑')
        click(w,'移除选中')
        check('local remove',not view() and app.rows==rows)
        click(w,'刷新入口')
        def halted(items,exe,services,stop,events):
            events.put(('running',[label for label,_ in items]))
            stop.wait(2)
            events.put(('done',None))
        with patch.object(n,'run',halted):
            click(w,'开始检测')
            click(w,'停止')
            wait(app,w.active)
            check('stop keeps rows',len(view())==2 and all(r[-1]=='已停止' for r in view()))
        tree.selection_set(tree.get_children()[0])
        click(w,'复测选中')
        wait(app,w.active)
        check('retest one',sum(r[-1]=='成功' for r in view())==1)
        tree.selection_remove(*tree.selection())
        click(w,'开始检测')
        wait(app,w.active)
        combos[-2].set('香港')
        combos[-1].set('日本')
        click(w,'复制到 v2rayN')
        value=root.clipboard_get()
        check('combined filters IPv6',value.count('vless://')==1 and urlsplit(value).hostname=='2606:4700::1')
        root.clipboard_clear()
        check('no secret in cache',uid not in (storage.ROOT/'node-last.json').read_text())
        w.destroy()
        w=n.attach(app)
        check('restore nodes',len(next(x for x in children(w) if isinstance(x,ttk.Treeview)).get_children())==2)
        click(w,'节点历史')
        hist=next(x for x in w.winfo_children() if isinstance(x,tk.Toplevel))
        click(hist,'查看选中记录')
        check('node archive',len(next(x for x in children(w) if isinstance(x,ttk.Treeview)).get_children())==2 and all(uid not in f.read_text() for f in (storage.ROOT/'node-history').glob('*.json')))
        w.destroy()
        w=n.attach(app)
        next(x for x in children(w) if isinstance(x,ttk.Combobox)).set('粘贴的节点')
        next(x for x in children(w) if isinstance(x,tk.Text)).insert('1.0',template+'\ninvalid://'+uid+'\ntrojan://'+uid+'@example.org:443')
        with patch.object(n,'run',__import__('node_engine').run),patch('node_engine.channels',side_effect=RuntimeError('mock')):
            click(w,'开始检测')
            wait(app,w.active)
        t=next(x for x in children(w) if isinstance(x,ttk.Treeview))
        check('mixed list UI',len(t.get_children())==3 and all(t.item(i,'values')[-1]=='失败' for i in t.get_children()))
        check('no mixed secrets',all(uid not in f.read_text() for f in (storage.ROOT/'node-history').glob('*.json')))
        app.dictionary()
        root.update()
        check('offline cities',len(json.loads(Path('colo-cities.json').read_text()))==303)
        app.clear_candidates()
        check('clear persists',resume.recover()==(None,None))
        root.destroy()
