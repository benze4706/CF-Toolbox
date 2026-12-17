"""Node workbench. Full links exist only in memory and on explicit copy."""
from core_setup import find_core, setup
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading, queue, csv, json
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urlunsplit,urlencode,quote,unquote
import settings as cfg
import regions,storage
from tasks import launch
from node_engine import SERVICES, run, outbound, classify
from table_tools import enhance

NAMES={'HK':'香港','JP':'日本','SG':'新加坡','KR':'韩国','TW':'台湾','US':'美国','GB':'英国','DE':'德国','FR':'法国','AU':'澳大利亚','CA':'加拿大','IN':'印度','MY':'马来西亚','TH':'泰国','NL':'荷兰','CN':'中国大陆'}
def country(code):
    return NAMES.get(code,code or '未知')

from node_formats import make_link, convert, links_from, single, Invalid

def matches(row,code,entry,exit_cc,success):
    return ((entry in ('全部',code,country(regions.COUNTRIES.get(code,'')))) and
            exit_cc in ('全部',country(row[2])) and (not success or bool(row[1] and not row[5])))

def attach(app):
    old=getattr(app,'nodes',None)
    if old and old.winfo_exists():
        old.deiconify()
        old.lift()
        return old
    win=app.nodes=tk.Toplevel(app.root)
    win.title('CF Toolbox  /  节点检测')
    left,top,right,bottom=0,0,win.winfo_screenwidth(),win.winfo_screenheight()
    if __import__('os').name=='nt':
        import ctypes
        from ctypes.wintypes import RECT
        area=RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48,0,ctypes.byref(area),0):
            left,top,right,bottom=area.left,area.top,area.right,area.bottom
    width,height=min(1320,right-left-24),min(810,bottom-top-64)
    win.geometry(f'{width}x{height}+{left+(right-left-width)//2}+{top+6}')
    win.transient(app.root)
    win.configure(bg='#f3f6fa')
    def bar(parent):
        f=ttk.Frame(parent)
        f.pack(fill='x',pady=4)
        return f
    def button(f,title,fn,primary=False):
        obj=ttk.Button(f,text=title,command=fn,style='Go.TButton' if primary else 'TButton')
        obj.pack(side='left',padx=3)
        return obj
    def combo(f,var,values,width):
        obj=ttk.Combobox(f,textvariable=var,values=values,state='readonly',width=width)
        obj.pack(side='left',padx=4)
        return obj
    def caption(f,title):
        ttk.Label(f,text=title).pack(side='left',padx=5)
    head=tk.Frame(win,bg='#102c46',padx=16,pady=10)
    head.pack(fill='x')
    tk.Label(head,text='节点检测',bg='#102c46',fg='white',font=('Microsoft YaHei UI',14,'bold')).pack(side='left')
    summary=tk.StringVar(value='等待检测')
    tk.Label(head,textvariable=summary,bg='#102c46',fg='#aee9e4').pack(side='right')
    base=ttk.Frame(win,padding=(14,6))
    base.pack(fill='both',expand=True)
    path=tk.StringVar(value=find_core() or app.options.get('core',''))
    def choose():
        value=filedialog.askopenfilename(parent=win,filetypes=[('Xray','*.exe')])
        if value:
            path.set(value)
            app.options['core']=value
            try:
                cfg.save(cfg.PREFS,app.options)
            except OSError as exc:
                messagebox.showwarning('未保存路径',str(exc),parent=win)
    f=bar(base)
    caption(f,'Xray')
    ttk.Entry(f,textvariable=path,width=35).pack(side='left',fill='x',expand=True,padx=4)
    button(f,'选择内核',choose)
    button(f,'按需下载',lambda:setup(win,path,app))
    f=bar(base)
    caption(f,'节点来源')
    modes=['粘贴的节点','主表选中入口','主表筛选后入口']
    mode=tk.StringVar(value=modes[1] if app.tree.selection() else modes[2] if app.rows else modes[0])
    source_box=combo(f,mode,modes,16)
    hint=tk.StringVar()
    def explain(*_):
        hint.set('多协议链接 / Base64 订阅正文' if mode.get()==modes[0] else '模板：VLESS / VMess / Trojan')
    mode.trace_add('write',explain)
    explain()
    ttk.Label(f,textvariable=hint).pack(side='left',padx=6)
    links=tk.Text(base,height=2,wrap='none',relief='flat',highlightthickness=1,highlightbackground='#bdcddd',padx=9,pady=5)
    links.pack(fill='x')
    def paste():
        try:
            value=win.clipboard_get()
        except tk.TclError:
            return
        links.delete('1.0','end')
        links.insert('1.0',value)
    def import_file():
        filename=filedialog.askopenfilename(parent=win,filetypes=[('节点文本','*.txt *.b64 *.base64'),('全部文件','*.*')])
        if not filename:return
        try:
            with open(filename,'r',encoding='utf-8-sig') as src:
                data=src.read(2000001)
            parsed=links_from(data)
            if not parsed:raise Invalid('没有找到节点')
            if len(parsed)>1:mode.set(modes[0])
            links.delete('1.0','end')
            links.insert('1.0','\n'.join(parsed))
        except (OSError,UnicodeError,Invalid):
            messagebox.showerror('文件无效','请使用 UTF-8 分享链接或 Base64 订阅正文（最多 2 MB）',parent=win)
    button(f,'粘贴',paste)
    button(f,'导入文件',import_file)
    def formats():
        messagebox.showinfo('支持的分享格式','每行一条分享链接，或粘贴整段 Base64 订阅正文。请勿粘贴订阅网址。\n\nXray：VLESS、VMess、Trojan、Shadowsocks、SOCKS5、HTTP(S)、Hysteria2。\n需本机 Mihomo：TUIC v5、AnyTLS、SSR（从 Xray 相邻目录查找，检测时会短暂写入临时配置）。\n\n优选入口联动仅限 VLESS、VMess、Trojan，需服务端支持对应入口。',parent=win)
    button(f,'格式',formats)
    button(f,'清空输入',lambda:links.delete('1.0','end'))
    flags={k:tk.BooleanVar(value=True) for k in SERVICES}
    line=bar(base)
    caption(line,'服务检测')
    choices=tk.StringVar(value='全部服务')
    combo(line,choices,['仅出口','全部服务','AI 服务','影音服务','自选'],13)
    custom=ttk.Frame(base)
    for i,(name,v) in enumerate(flags.items()):
        ttk.Checkbutton(custom,text=name,variable=v).grid(row=i//6,column=i%6,sticky='w',padx=4)
    def change(*_):
        if choices.get()=='自选':
            custom.pack(after=line,fill='x')
        else:
            custom.pack_forget()
            for i,v in enumerate(flags.values()):
                v.set(choices.get()=='全部服务' or choices.get()=='AI 服务' and 1<=i<=5 or choices.get()=='影音服务' and i>=6)
    choices.trace_add('write',change)
    status=tk.StringVar(value='就绪')
    events=queue.Queue()
    stop=threading.Event()
    busy=[False]
    records={}
    latency={}
    phase={}
    index={}
    completed=set()
    checked=set()
    session=[0]
    preview_mode=[False]
    def blank(label):
        return [label,'','','','','']+['未测']*len(SERVICES)
    live={}
    codes={}
    file=storage.ROOT/'node-last.json'
    entry=tk.StringVar(value='全部')
    exit_cc=tk.StringVar(value='全部')
    success=tk.BooleanVar(value=False)
    filters=bar(base)
    caption(filters,'实测入口')
    inc=combo(filters,entry,['全部'],11)
    caption(filters,'代理出口')
    outc=combo(filters,exit_cc,['全部'],11)
    ttk.Checkbutton(filters,text='只看成功',variable=success).pack(side='left')
    def reset():
        entry.set('全部')
        exit_cc.set('全部')
        success.set(False)
    button(filters,'重置筛选',reset)
    bottom=ttk.Frame(base)
    bottom.pack(side='bottom',fill='x',pady=4,before=base.winfo_children()[0])
    progress=ttk.Progressbar(base,mode='determinate')
    progress.pack(side='bottom',fill='x')
    body=ttk.Panedwindow(base,orient='horizontal')
    body.pack(fill='both',expand=True,pady=5)
    left=ttk.Frame(body)
    right=ttk.Frame(body,padding=(8,0,0,0))
    body.add(left,weight=3)
    body.add(right,weight=1)
    def table(parent,labels,widths):
        t=ttk.Treeview(parent,show='headings',columns=labels,height=7)
        for k,w in zip(labels,widths):
            t.heading(k,text=k)
            t.column(k,width=w,minwidth=42)
        for axis,side,ori in [('x','bottom','horizontal'),('y','right','vertical')]:
            sb=ttk.Scrollbar(parent,command=getattr(t,axis+'view'),orient=ori)
            t.configure(**{axis+'scrollcommand':sb.set})
            sb.pack(side=side,fill=axis)
        t.pack(fill='both',expand=True)
        enhance(t,win)
        return t
    tree=table(left,['选','节点 / 入口','入口地区','HTTPS ms','出口 IP','出口地区','查询 ms','状态'],[43,155,99,87,123,84,77,78])
    tree.tag_configure('err',foreground='#b23b31')
    tree.tag_configure('ok',foreground='#116754')
    info=tk.StringVar(value='选择左侧节点查看服务详情')
    ttk.Label(right,textvariable=info,wraplength=316).pack(fill='x',pady=4)
    details=table(right,['服务','可达性 · 非解锁结论'],[95,218])
    def detail(*_):
        details.delete(*details.get_children())
        ids=tree.selection()
        if not ids:
            info.set('选中节点查看服务详情')
            return
        row=records[ids[0]]
        info.set(row[5] or row[3] or '未返回组织信息')
        for key,val in zip(SERVICES,row[6:]):
            details.insert('','end',values=(key,val))
    tree.bind('<<TreeviewSelect>>',detail)
    def insert(i,r):
        code=codes.get(r[0],'')
        if not matches(r,code,entry.get(),exit_cc.get(),success.get()):
            if tree.exists(i):
                tree.delete(i)
            return
        state=phase.get(i,'失败' if r[5] else '成功' if r[1] else '待检测')
        values=('☑' if i in checked else '☐',r[0],code+' '+cfg.CITIES.get(code,'') if code else '未知',
                latency.get(r[0],'—'),r[1] or '—',country(r[2]) if r[2] else '—',r[4] or '—',state)
        tags=('err' if state=='失败' else 'ok' if state=='成功' else 'pending',)
        if tree.exists(i):
            tree.item(i,values=values,tags=tags)
        else:
            tree.insert('','end',iid=i,values=values,tags=tags)
    def counts():
        summary.set(f'显示 {len(tree.get_children())} / {len(records)}   ·   勾选 {len(checked)}   ·   成功 {sum(bool(r[1]) for r in records.values())}   ·   独立出口 {len({r[1] for r in records.values() if r[1]})}')
    def toggle(event):
        if tree.identify_column(event.x)=='#1' and tree.identify_row(event.y):
            i=tree.identify_row(event.y)
            checked.symmetric_difference_update([i])
            insert(i,records[i])
            counts()
            return 'break'
    tree.bind('<Button-1>',toggle)
    def chosen():
        return [i for i in tree.get_children() if i in checked] or list(tree.selection())
    def choose_visible():
        ids=set(tree.get_children())
        if ids<=checked:
            checked.difference_update(ids)
        else:
            checked.update(ids)
        refresh()
    def drop():
        if busy[0]:
            return
        for i in chosen():
            label=records.pop(i)[0]
            live.pop(label,None)
            checked.discard(i)
            phase.pop(i,None)
            index.pop(label,None)
        options()
        refresh()
        status.set('只移除本页记录，主表不变')
    def prepare(rows):
        records.clear()
        phase.clear()
        latency.clear()
        checked.clear()
        index.clear()
        live.clear()
        codes.clear()
        for n,(ip,code,ms) in enumerate(rows):
            i=str(n)
            index[ip]=i
            codes[ip]=code
            latency[ip]=ms
            records[i]=blank(ip)
            phase[i]='待检测'
        reset()
        options()
        progress.configure(value=0)
    def preview(*_):
        if busy[0]:
            return
        preview_mode[0]=mode.get()!=modes[0]
        if not preview_mode[0]:
            prepare([])
            status.set('请粘贴节点')
            return
        rows=app.visible_rows() if mode.get()==modes[2] else [app.tree.item(i,'values') for i in app.tree.selection()]
        prepare(rows)
        status.set(f'已载入 {len(rows)} 个入口 · 可按地区筛选' if rows else '主表没有匹配入口，请检查选择与筛选')
    def restore_state(data):
        preview_mode[0]=False
        checked.clear()
        phase.clear()
        index.clear()
        latency.clear()
        latency.update(data.get('latency',{}))
        for i,r in records.items():
            index[r[0]]=i
            if not r[1] and not r[5]:
                phase[i]='待检测'
    tree.tag_configure('pending',foreground='#385f83')
    def refresh(*_):
        tree.delete(*tree.get_children())
        for i,r in records.items():
            insert(i,r)
        counts()
        detail()
    def options():
        values={codes.get(r[0],'') for r in records.values()}
        inc.configure(values=['全部']+sorted((values-{''})|{country(regions.COUNTRIES.get(k,'')) for k in values}))
        outc.configure(values=['全部']+sorted({country(r[2]) for r in records.values()}))
    for v in (entry,exit_cc,success):
        v.trace_add('write',refresh)
    button(filters,'全选 / 取消',choose_visible)
    button(filters,'移除选中',drop)
    button(filters,'刷新入口',preview)
    mode.trace_add('write',preview)
    def start(selected=False):
        if busy[0] or app.closing:
            return
        try:
            exe=str(Path(path.get()).resolve()) if path.get() else ''
            lines=links_from(links.get('1.0','end'))
            if not lines:
                raise ValueError('请先粘贴节点或模板')
            items=[]
            originals={}
            if mode.get()==modes[0] and not selected:
                for i,line in enumerate(lines,1):
                    try:
                        out,_,kind,host,port=convert(line)
                        label=f'#{i} {kind} {host} 端口 {port}'
                        originals[label]=line
                    except Invalid as err:
                        label=f'#{i} 格式错误'
                        out={'invalid':str(err)}
                    items.append((label,out))
            else:
                ids=chosen() if selected else [i for i in tree.get_children() if i in checked] if checked else list(tree.get_children())
                if not ids:
                    raise ValueError('当前没有待测项，请检查勾选、地区筛选或刷新入口')
                if not preview_mode[0] and not selected:
                    raise ValueError('当前显示历史记录，请先点击刷新入口')
                for i in ids:
                    label=records[i][0]
                    if label.startswith('#'):
                        if label not in live:
                            raise ValueError('独立节点请重新粘贴后开始检测')
                        template=live[label]
                        items.append((label,outbound(template)))
                    else:
                        if len(lines)!=1:
                            raise Invalid('需要一条模板，多条请切换到粘贴的节点')
                        template=lines[0]
                        items.append((label,outbound(template,label)))
                    originals[label]=template
            if any('protocol' in out for _,out in items) and not Path(exe).is_file():
                raise ValueError('请选择或下载 Xray 内核')
        except Exception as e:
            messagebox.showerror('无法检测',str(e),parent=win)
            return
        if mode.get()==modes[0] and not selected:
            prepare([(k,'','—') for k,_ in items])
        live.update(originals)
        completed.clear()
        session[0]=len(items)
        for label,_ in items:
            i=index[label]
            records[i]=blank(label)
            phase[i]='待检测'
        success.set(False)
        exit_cc.set('全部')
        refresh()
        source_box.configure(state='disabled')
        stop.clear()
        busy[0]=True
        progress.configure(maximum=len(items),value=0)
        status.set('检测中…')
        launch(run,items,exe,{k for k,v in flags.items() if v.get()},stop,events)
    def copy_nodes():
        ids=chosen() or (() if checked else tree.get_children())
        selected=[records[i] for i in ids if records[i][1] and not records[i][5]]
        if not selected:
            status.set('当前范围没有成功节点')
            return
        templates=links.get('1.0','end').strip()
        output=[]
        try:
            for row in selected:
                label=row[0]
                if label.startswith('#'):
                    if label not in live:
                        raise ValueError('历史独立节点需重新粘贴并检测')
                    output.append(live[label])
                else:
                    source=live.get(label) or templates
                    if not source:
                        raise ValueError('请重新粘贴原模板')
                    output.append(make_link(source,label,codes.get(label,''),row[2]))
        except ValueError as exc:
            status.set(str(exc))
            return
        win.clipboard_clear()
        win.clipboard_append('\r\n'.join(output))
        status.set(f'已复制 {len(output)} 条，在 v2rayN 按 Ctrl+V')
    def export():
        p=filedialog.asksaveasfilename(parent=win,defaultextension='.csv')
        if p:
            try:
                with open(p,'w',encoding='utf-8-sig',newline='') as f:
                    w=csv.writer(f)
                    w.writerow(['入口','COLO','出口IP','国家','ASN / 组织','出口查询ms','错误',*SERVICES])
                    for i in tree.get_children():
                        r=records[i]
                        w.writerow([r[0],codes.get(r[0],''),*r[1:]])
            except OSError as exc:
                status.set(str(exc))
    button(line,'开始检测',start,True)
    button(line,'复测选中',lambda:start(True))
    button(line,'停止',stop.set)
    ttk.Label(line,textvariable=status).pack(side='left',padx=6)
    button(bottom,'复制到 v2rayN',copy_nodes,True)
    caption(bottom,'复制勾选或选中项，默认全部可见成功项')
    button(bottom,'导出当前 CSV',export)
    archives=storage.ROOT/'node-history'
    def history():
        if busy[0]:
            status.set('请等当前检测结束')
            return
        history_win=tk.Toplevel(win)
        history_win.title('节点检测历史')
        history_win.transient(win)
        history_win.geometry('550x420')
        history_win.grab_set()
        items=tk.Listbox(history_win,activestyle='none',relief='flat',font=('TkDefaultFont',11))
        files=sorted(archives.glob('*.json'),key=lambda f:f.stat().st_mtime_ns,reverse=True)
        if not files and file.is_file():
            files.insert(0,file)
        for f in files:
            items.insert('end','上次打开的结果' if f==file else f.stem)
        if files:
            items.selection_set(0)
        else:
            items.insert('end','暂无记录')
        def load(*args):
            if not files or not items.curselection():
                return
            try:
                data=cfg.load(files[items.curselection()[0]],{})
                values=data['rows']
                if not values or not all(len(v)==len(SERVICES)+6 for v in values):
                    raise ValueError('记录格式错误')
                records.clear()
                records.update({str(i):r for i,r in enumerate(values)})
                codes.clear()
                codes.update(data.get('codes',{}))
                live.clear()
                restore_state(data)
                links.delete('1.0','end')
                reset()
                options()
                progress.configure(value=0)
                status.set('历史结果 · '+data.get('date','')+' '+data.get('network',''))
                history_win.destroy()
            except (KeyError,TypeError,OSError,ValueError) as exc:
                messagebox.showerror('读取失败',str(exc),parent=history_win)
        ttk.Button(history_win,text='查看选中记录',command=load).pack(side='bottom',pady=6)
        items.pack(fill='both',expand=True,padx=10,pady=8)
        items.bind('<Double-1>',load)
    button(bottom,'节点历史',history)
    def forget():
        if not busy[0]:
            if not messagebox.askyesno('清除节点记录','删除本机全部节点检测历史？此操作无法撤销。',parent=win):
                return
            file.unlink(missing_ok=True)
            for previous in archives.glob('*.json'):
                previous.unlink()
            records.clear()
            live.clear()
            codes.clear()
            restore_state({})
            reset()
            options()
            status.set('已清除上次节点结果')
    button(bottom,'清除记录',forget)
    try:
        cached=cfg.load(file,{})
        codes.update(cached.get('codes',{}))
        for i,row in enumerate(cached.get('rows',[])):
            if len(row)==6+len(SERVICES):
                records[str(i)]=row
        if records:
            restore_state(cached)
            status.set('历史结果 · '+cached.get('date','未复测'))
            options()
            refresh()
    except (ValueError,OSError,TypeError):
        status.set('上次记录无法读取')
    if mode.get()!=modes[0]:
        preview()
    win.active=lambda:busy[0]
    win.cancel_task=stop.set
    def close():
        stop.set()
        for child in win.winfo_children():
            if hasattr(child,'cancel_task'):
                child.cancel_task()
        if busy[0] or any(getattr(w,'active',lambda:False)() for w in win.winfo_children()):
            win.after(100,close)
        else:
            live.clear()
            win.destroy()
    def poll():
        dirty=False
        try:
            for _ in range(60):
                k,v=events.get_nowait()
                if k=='running':
                    for label in v:
                        i=index[label]
                        phase[i]='检测中'
                        insert(i,records[i])
                    dirty=True
                elif k=='row':
                    i=index[v[0]]
                    phase.pop(i,None)
                    completed.add(i)
                    records[i]=v
                    insert(i,v)
                    if i in tree.selection():
                        detail()
                    dirty=True
                    status.set(f'已检测 {len(completed)} / {session[0]}')
                elif k=='error':
                    status.set('检测失败')
                    if not app.closing:
                        messagebox.showerror('检测错误',v,parent=win)
                else:
                    busy[0]=False
                    source_box.configure(state='readonly')
                    for i in list(phase):
                        if phase[i]=='检测中':
                            phase[i]='已停止' if stop.is_set() else '未完成'
                            insert(i,records[i])
                    dirty=True
                    if status.get()!='检测失败':
                        status.set('已停止' if stop.is_set() else '检测完成')
                    if completed:
                        import time
                        try:
                            from datetime import datetime
                            archives.mkdir(exist_ok=True)
                            now=datetime.now()
                            data=dict(rows=list(records.values()),codes=codes,latency=latency,date=now.strftime('%Y-%m-%d %H:%M:%S'),network=app.network.get().strip())
                            if file.exists() and not any(archives.glob('*.json')):
                                cfg.save(archives/'上版最后一次检测.json',cfg.load(file,{}))
                            name=now.strftime('%Y-%m-%d  %H-%M-%S.%f')+f'    {len(records)} 条.json'
                            cfg.save(archives/name,data)
                            cfg.save(file,data)
                        except OSError:
                            status.set('无法保存结果')
        except queue.Empty:
            pass
        finally:
            if dirty:
                options()
                counts()
                progress.configure(value=len(completed))
            if win.winfo_exists():
                win.after(100,poll)
    win.protocol('WM_DELETE_WINDOW',close)
    poll()
    return win

def quick(app):
    ids=app.tree.selection()
    rows=[app.tree.item(i,'values') for i in ids] if ids else app.visible_rows()
    if not rows:
        messagebox.showinfo('复制到 v2rayN','请先测速或找回历史可用结果。',parent=app.root)
        return
    w=tk.Toplevel(app.root)
    w.title('复制到 v2rayN')
    w.transient(app.root)
    box=ttk.Frame(w,padding=18)
    box.pack(fill='both',expand=True)
    ttk.Label(box,text='选中入口' if ids else '主表筛选后入口',font=('Microsoft YaHei UI',13,'bold')).pack(anchor='w')
    ttk.Label(box,text='粘贴一条 VLESS / VMess / Trojan 模板。只替换地址和端口，保留原域名与路径。').pack(pady=8)
    template=tk.StringVar()
    ttk.Entry(box,textvariable=template,show='•',width=65).pack(fill='x')
    bar=ttk.Frame(box)
    bar.pack(fill='x',pady=12)
    ttk.Label(bar,text='入口地区').pack(side='left')
    value=tk.StringVar(value='全部')
    choices={'全部':rows}
    for r in rows:
        k=r[1]
        choices.setdefault(country(regions.COUNTRIES.get(k,'')),[]).append(r)
        choices.setdefault(k+' '+cfg.CITIES.get(k,''),[]).append(r)
    ttk.Combobox(bar,values=list(choices),textvariable=value,state='readonly',width=18).pack(side='left',padx=8)
    count=ttk.Label(bar)
    count.pack(side='left')
    def update(*args):
        count.configure(text=f'将生成 {len(choices[value.get()])} 条')
    value.trace_add('write',update)
    update()
    def copy():
        try:
            links=[make_link(template.get().strip(),r[0],r[1],'') for r in choices[value.get()]]
        except Exception:
            messagebox.showerror('模板无效','请粘贴一条有效的 VLESS / VMess / Trojan 链接',parent=w)
            return
        app.root.clipboard_clear()
        app.root.clipboard_append('\r\n'.join(links))
        app.status.set(f'已复制 {len(links)} 条链接 · 请在 v2rayN 按 Ctrl+V，导入后清理剪贴板')
        template.set('')
        w.destroy()
    ttk.Label(box,text='此处只验证过入口。需要按出口筛选，请打开节点检测。').pack(anchor='w',pady=5)
    ttk.Button(box,text='复制链接到剪贴板',command=copy,style='Go.TButton').pack(fill='x')
    return w
