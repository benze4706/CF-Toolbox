"""Local evidence only. Geofeed data never supplies an observed entrance."""
import csv
import ipaddress
import json
import queue
from collections import Counter
from tkinter import ttk, filedialog
from endpoints import endpoint, fmt
from settings import ROOT, CITIES
from tasks import launch


def location(addr, path):
    if not path:
        return '无地理提示（不影响入口查询）'
    address = ipaddress.ip_address(addr)
    best = -1
    value = '无匹配'
    with open(path, encoding='utf-8-sig', newline='') as stream:
        for row in csv.reader(stream):
            if len(row) < 2 or row[0].strip().startswith('#'):
                continue
            try:
                net = ipaddress.ip_network(row[0].strip())
            except ValueError:
                continue
            if address in net and net.prefixlen > best:
                best = net.prefixlen
                label = ' / '.join(x.strip() for x in row[1:4] if x.strip())
                value = f'{net}  {label or "位置未知"}'
    return value


def history(root, network, host, target):
    seen = set()
    counts = Counter()
    latest = ('','')
    skipped = 0
    for file in root.glob('*/batch.json'):
        try:
            meta = json.loads(file.read_text('utf8'))
            if not isinstance(meta,dict) or meta.get('network') != network or meta.get('host') != host:
                continue
            key = meta.get('run_id')
            if not key or key in seen:
                continue
            with file.with_name('observations.csv').open(encoding='utf-8-sig',newline='') as f:
                for row in csv.reader(f):
                    if len(row)==3 and row[0]==target:
                        _,code,stamp=row
                        counts[code]+=1
                        latest=max(latest,(stamp,code))
                        break
            seen.add(key)
        except (ValueError,OSError,csv.Error,TypeError):
            skipped+=1
    return counts,latest,skipped


def report(root,network,host,raw,path):
    addr,port=endpoint(raw)
    target=fmt(addr,port)
    geo=location(addr,path)
    head=f'{target} · {network} · {host}\nGeoFeed 地理位置  {geo}\n'
    if not network:
        return head+'请先在主窗口填写网络和运营商，再进行测速。'
    counts,(stamp,last),skipped=history(root,network,host,target)
    total=sum(counts.values())
    ranked=counts.most_common()
    hint='样本不足或并列'
    if total>=3 and (len(ranked)==1 or ranked[0][1]>ranked[1][1]):
        hint=ranked[0][0]+' '+CITIES.get(ranked[0][0],'')
    if total:
        # Wilson lower bound of the observed leading proportion, not a routing guarantee.
        p=ranked[0][1]/total
        lower=(p+1.96**2/(2*total)-1.96*((p*(1-p)+1.96**2/(4*total))/total)**.5)/(1+1.96**2/total)
        hint+=f'  首位频率下界 {lower:.0%}'
    stats='  '.join(f'{k} {v/total:.0%}' for k,v in ranked[:8])
    return (head+f'历史预判入口  {hint}    样本 {total} 次    {stats}\n'
            f'最近实测入口  {last or "未知"}  {stamp}    跳过异常批次 {skipped}\n'
            '占比为历史频率，未经概率校准。实际出口请在节点检测页单独核实。')


def panel(win,app):
    bar=ttk.Frame(win)
    bar.pack(fill='x',padx=8,pady=6)
    entry=ttk.Entry(bar,width=36)
    entry.pack(side='left')
    for tree in (app.tree,app.candidates):
        if tree.selection():
            entry.insert(0,tree.item(tree.selection()[0],'values')[0])
            break
    label=ttk.Label(win,text='下方城市表已内置。输入 IP 查询本地实测历史，无需导入。',wraplength=735)
    label.pack(anchor='w',padx=8,pady=6)
    from regions import feed_path
    files=[str(feed_path()) if feed_path().exists() else '']
    def choose():
        path=filedialog.askopenfilename(parent=win,filetypes=[('GeoFeed','*.csv *.txt'),('全部','*.*')])
        if path:
            files[0]=path
            label.configure(text='已选择 '+path+'，点击查询')
    def query():
        args=(ROOT/'results',app.network.get().strip(),app.host.get().strip(),entry.get().strip(),files[0])
        messages=queue.Queue()
        button.configure(state='disabled')
        label.configure(text='查询中…')
        def work():
            try:
                messages.put(report(*args))
            except Exception as exc:
                messages.put('无法查询 '+str(exc))
        def poll():
            try:
                label.configure(text=messages.get_nowait())
                button.configure(state='normal')
            except queue.Empty:
                win.after(80,poll)
        launch(work)
        poll()
    ttk.Button(bar,text='可选地理文件',command=choose).pack(side='left')
    button=ttk.Button(bar,text='查询历史与位置',command=query)
    button.pack(side='left')

def browser(win,app):
    import json
    import tkinter as tk
    import regions
    from table_tools import enhance
    cities=json.loads((ROOT/'colo-cities.json').read_text('utf8'))
    bar=ttk.Frame(win,padding=8)
    bar.pack(fill='x')
    ttk.Label(bar,text='搜索代码、城市或国家').pack(side='left')
    term=tk.StringVar()
    ttk.Entry(bar,textvariable=term,width=26).pack(side='left',padx=8)
    count=ttk.Label(bar)
    count.pack(side='right')
    tree=ttk.Treeview(win,columns=('code','city','name','freq'),show='headings')
    for k,label,w in zip(tree['columns'],('COLO','中文提示','内置地点','当前可用数'),(90,120,370,110)):
        tree.heading(k,text=label)
        tree.column(k,width=w)
    sb=ttk.Scrollbar(win,command=tree.yview)
    sb.pack(side='right',fill='y')
    tree.configure(yscrollcommand=sb.set)
    tree.pack(fill='both',expand=True)
    freq=Counter(row[1] for row in app.rows)
    def update(*args):
        tree.delete(*tree.get_children())
        for k in sorted(set(cities)|set(app.cities)|set(freq),key=lambda k:(-freq[k],k)):
            row=(k,app.cities.get(k,''),cities.get(k,regions.COUNTRIES.get(k,'未知')),freq[k])
            if term.get().strip().lower() in ' '.join(row[:3]).lower():
                tree.insert('','end',values=row)
        count.configure(text=f'显示 {len(tree.get_children())} 条 · 离线可用')
    term.trace_add('write',update)
    update()
    enhance(tree,win)
