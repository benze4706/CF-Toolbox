import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import os, queue, re, threading, time
from urllib.parse import urlsplit
from table_tools import enhance
from node_check import attach, quick, country
import regions
import settings as cfg
from settings import ROOT, CONFIG, DEFAULTS, CITIES, SOURCES
import center, resume, history_view
import jobs, storage, downloads, tasks

class App:
    def __init__(self,root):
        self.root=root
        root.title('CF Toolbox v1.0')
        root.geometry(f'{min(1220,root.winfo_screenwidth()-36)}x{min(760,root.winfo_screenheight()-92)}')
        root.configure(bg='#f3f6fa')
        style=ttk.Style(root)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('.',background='#f3f6fa',foreground='#17344e')
        style.configure('Treeview',rowheight=29,background='white',fieldbackground='white')
        style.configure('Treeview.Heading',padding=5,background='#e2ebf4')
        style.map('Treeview',background=[('selected','#186493')],foreground=[('selected','white')])
        style.configure('TButton',padding=(9,6),background='#e3ecf5')
        style.configure('Go.TButton',background='#126580',foreground='white')
        style.map('Go.TButton',background=[('active','#164761'),('disabled','#8299a8')])
        style.configure('TNotebook.Tab',padding=(12,7))
        header=tk.Frame(root,bg='#102c46',padx=16,pady=9)
        header.pack(fill='x')
        tk.Label(header,text='CF Toolbox   /   优选测速',font=('Microsoft YaHei UI',13,'bold'),bg='#102c46',fg='white').pack(side='left')
        for name,fn in [('节点检测',lambda:attach(self)),('COLO 字典',self.dictionary),('数据中心',lambda:center.open_center(self))]:
            ttk.Button(header,text=name,command=fn).pack(side='right',padx=4)
        self.q=queue.Queue()
        self.stop=threading.Event()
        self.busy=False
        self.closing=False
        self.renders={}
        self.batch=jobs.Batch()
        self.rows=[]
        self.result_batch=self.batch
        self.last_dir=None
        self.cities=dict(CITIES)
        self.session_urls=set()
        self.sources=cfg.load_sources()
        self.options=cfg.load(cfg.PREFS,cfg.DEFAULT)
        if self.options['region'] not in SOURCES:
            raise ValueError('地区设置错误')
        downloads.validate(self.options['proxy'])
        bar=ttk.Frame(root,padding=12); bar.pack(fill='x'); self.host=tk.StringVar(value=self.options['host']); self.region=tk.StringVar(value=self.options['region']); self.workers=tk.StringVar(value=str(self.options['workers']))
        for label,var,width in [('域名',self.host,30),('并发',self.workers,5)]:
            ttk.Label(bar,text=label).pack(side='left'); ttk.Entry(bar,textvariable=var,width=width).pack(side='left',padx=5)
        ttk.Combobox(bar,textvariable=self.region,values=['亚洲','全球','移动','hk','jp','sg','kr','tw','us'],state='readonly',width=9).pack(side='left')
        ttk.Button(bar,text='下载设置',command=self.preferences).pack(side='left',padx=10)
        
        self.network=tk.StringVar(value=self.options.get('network',''))
        ttk.Label(bar,text='网络 / 运营商').pack(side='left')
        ttk.Entry(bar,textvariable=self.network,width=18).pack(side='left')
        buttons=ttk.Frame(root,padding=8); buttons.pack(fill='x')
        for name,fn in [('一键优选',lambda:self.start(True,True)),('仅拉取',lambda:self.start(True,False)),('仅测速',lambda:self.start(False,True)),('停止',self.cancel),('官方随机',self.random_pool),('导入文件',self.import_ips),('数据源管理',self.manage),('历史记录',self.history),('打开目录',self.open_dir)]:
            ttk.Button(buttons,text=name,command=fn,width=10,style='Go.TButton' if name=='一键优选' else 'TButton').pack(side='left',padx=3)
        self.status=tk.StringVar(value='就绪'); ttk.Label(root,textvariable=self.status,padding=8).pack(fill='x'); self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,padx=10,pady=8)
        def table(title,cols):
            frame=ttk.Frame(self.tabs); self.tabs.add(frame,text=title)
            tree=ttk.Treeview(frame,columns=[c[0] for c in cols],show='headings'); scroll=ttk.Scrollbar(frame,command=tree.yview); tree.configure(yscrollcommand=scroll.set); scroll.pack(side='right',fill='y'); tree.pack(fill='both',expand=True)
            for k,label,w in cols: tree.heading(k,text=label); tree.column(k,width=w)
            enhance(tree,root)
            return tree
        self.tree=table('可用结果',[('ip','IP:端口',200),('colo','实际入口',100),('ms','HTTPS耗时 ms',120)])
        top=ttk.Frame(self.tree.master,padding=5)
        top.pack(before=self.tree.master.winfo_children()[1],side='top',fill='x')
        ttk.Label(top,text='筛选实测入口').pack(side='left')
        self.view=tk.StringVar(value='全部')
        self.place=ttk.Combobox(top,state='readonly',width=17,textvariable=self.view,values=['全部'])
        self.place.pack(side='left',padx=8)
        self.view.trace_add('write',lambda *_:self.show_rows())
        self.shown=ttk.Label(top,text='尚无结果')
        self.shown.pack(side='left')
        self.candidates=table('候选 IP',[('ip','IP:端口',200),('group','来源分类（非实测）',350)])
        self.source_tree=table('数据源统计',[('url','源序号 / 主机',440),('count','IP数',80),('status','状态',520)])
        self.failed=table('失败及过滤',[('ip','IP:端口',200),('reason','原因',650)])
        controls=ttk.Frame(root); controls.pack(fill='x')
        self.filter=tk.StringVar(value='全部'); self.selector=ttk.Combobox(controls,textvariable=self.filter,values=['全部',*SOURCES,'本地','官方随机'],state='readonly',width=12); self.selector.pack(side='left',padx=8); self.filter.trace_add('write',lambda *_:self.show_candidates())
        ttk.Button(controls,text='复制当前候选',command=self.copy_candidates).pack(side='left'); ttk.Button(controls,text='清空候选',command=self.clear_candidates).pack(side='left',padx=8)
        ttk.Button(controls,text='导出批次',command=self.export).pack(side='right',padx=8)
        ttk.Button(controls,text='复制可用 IP',command=self.copy).pack(side='right')
        ttk.Button(controls,text="复制到 v2rayN",command=lambda:quick(self),style="Go.TButton").pack(side="right",padx=6)
        self.count=ttk.Label(controls,text='空池 · 先拉取')
        self.count.pack(side='left')
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(50,self.poll)
        root.after(1200,lambda:center.schedule(self))
        if (storage.ROOT/'results').exists():
            self.restore()

    def history(self):
        if self.busy or getattr(self,'background',False):
            self.status.set('请等待当前任务结束')
            return
        return history_view.History(self)

    def restore(self):
        if self.busy or getattr(self,'background',False):
            return
        self.busy=True
        self.status.set('正在读取本地记录…')
        def work():
            try:
                self.q.put(('restore',resume.recover()))
            except Exception as e:
                self.q.put(('status','恢复失败 '+str(e)))
            finally:
                self.q.put(('done',None))
        tasks.launch(work)

    def random_pool(self):
        if self.busy:return
        count=simpledialog.askinteger('官方随机','生成数量',initialvalue=3000,minvalue=1,maxvalue=50000)
        if not count:return
        version=simpledialog.askinteger('IP版本','输入 4 或 6',initialvalue=4,minvalue=4,maxvalue=6)
        if version not in (4,6):return
        port=simpledialog.askinteger('端口','HTTPS端口',initialvalue=443,minvalue=1,maxvalue=65535)
        if not port:return

        self.submit('官方随机',(count,version,port))

    def dictionary(self):
        win=tk.Toplevel(self.root);win.title('COLO 字典与入口记录');win.geometry('790x600')
        import colo
        colo.panel(win,self)
        colo.browser(win,self)

    def render(self,tree,rows):
        token=object()
        self.renders[tree]=token
        tree.delete(*tree.get_children())
        items=iter(rows)
        def step():
            if self.renders.get(tree)!=token:
                return
            for _ in range(200):
                row=next(items,None)
                if row is None:
                    return
                tree.insert('', 'end',values=row)
            self.root.after(5,step)
        step()

    def visible_rows(self):
        name=self.view.get()
        return [row for row in self.rows if name in ('全部',row[1],country(regions.COUNTRIES.get(row[1],'')))]

    def show_rows(self):
        places={r[1] for r in self.rows}
        places.update(country(regions.COUNTRIES.get(k,'')) for k in list(places))
        self.place.configure(values=['全部']+sorted(places))
        if self.view.get()!='全部' and self.view.get() not in places:
            self.view.set('全部')
        rows=self.visible_rows()
        self.shown.configure(text=f'显示 {len(rows)} / {len(self.rows)} 条')
        self.render(self.tree,rows)

    def selected_ips(self):
        return storage.select(self.batch.tags,self.filter.get())

    def show_candidates(self):
        tags=self.batch.tags
        ips=self.selected_ips()
        self.count.configure(text=f'待测 {len(ips)} / {len(tags)} · 直接测' if tags else '空池 · 先拉取')
        self.render(self.candidates,((ip,', '.join(sorted(tags[ip]))) for ip in ips))
        self.tabs.tab(self.candidates.master,text=f'候选 IP ({len(ips)})')

    def copy_candidates(self):
        self.root.clipboard_clear(); self.root.clipboard_append('\n'.join(self.selected_ips()))

    def clear_candidates(self):
        if not self.busy and not getattr(self,'background',False):
            self.apply_batch(jobs.Batch(),'已清空，历史文件保留')

    def import_ips(self):
        if self.busy:
            return
        path=filedialog.askopenfilename(filetypes=[('IP列表','*.txt *.csv *.json'),('所有文件','*.*')])
        if path:
            self.submit('导入',path)

    def open_dir(self):
        p=self.last_dir or ROOT/'results'
        p.mkdir(exist_ok=True,parents=True)
        if os.name=='nt':
            os.startfile(p)
        else:
            messagebox.showinfo('目录',str(p))

    def preferences(self):
        if self.busy:
            return
        val=simpledialog.askstring('下载设置','社区源、官方号段和内核共用。输入 system（系统）、direct（直连）或代理地址，例如 http://127.0.0.1:10809 或 socks5h://127.0.0.1:10808。失败时不会静默改走直连。',initialvalue=self.options['proxy'])
        if val is not None:
            try:
                opt=dict(self.options,proxy=downloads.validate(val.strip()))
                cfg.save(cfg.PREFS,opt)
                self.options=opt
                self.status.set('下载设置已保存')
            except (ValueError,OSError) as exc:
                messagebox.showerror('下载设置',str(exc))

    def manage(self):
        if self.busy or getattr(self,"background",False):return
        win=tk.Toplevel(self.root); win.title('数据源管理（双击切换启用）'); win.geometry('1000x520'); win.transient(self.root); win.grab_set()
        tree=ttk.Treeview(win,columns=('enabled','group','url'),show='headings',selectmode='extended')
        for k,label,width in [('enabled','启用',70),('group','分类',90),('url','URL',780)]:
            tree.heading(k,text=label); tree.column(k,width=width)
        tree.pack(fill='both',expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            for u,d in self.sources.items():tree.insert('', 'end',iid=u,values=('下架' if d.get('retired') else ('是' if d['enabled'] else '否'),d['group'],urlsplit(u).hostname+'（临时）' if u in self.session_urls else u))
        def save():
            try:
                cfg.save(CONFIG,{u:d for u,d in self.sources.items() if u not in self.session_urls})
            except OSError as exc:
                messagebox.showerror('保存失败',str(exc),parent=win)
            refresh()
        def toggle(event=None):
            for u in tree.selection():self.sources[u]['enabled']=not self.sources[u]['enabled']
            save()
        def add():
            u=simpledialog.askstring('添加源','输入 URL（多个用空格分隔）',parent=win)
            if not u:return
            u=u.strip()
            if any(urlsplit(x).scheme not in ('http','https') or not urlsplit(x).hostname for x in u.split()):messagebox.showerror('错误','请输入 HTTP(S) URL',parent=win);return
            k=simpledialog.askstring('分类','亚洲 / 全球 / 移动 / hk / jp / sg / kr / tw / us',initialvalue='全球',parent=win)
            if k not in SOURCES:return
            private=messagebox.askyesno('仅本次使用','链接中若包含访问令牌，请选“是”。选“否”会把链接保存到本机 sources.json。',parent=win)
            for x in u.split():
                self.sources[x]={'group':k,'enabled':True}
                if private or urlsplit(x).username or urlsplit(x).query:
                    self.session_urls.add(x)
                else:
                    self.session_urls.discard(x)
            save()
        def allset(value):
            for d in self.sources.values():d['enabled']=value
            save()
        def remove():
            for u in tree.selection():
                if u in DEFAULTS:self.sources[u]['enabled']=False
                else:self.sources.pop(u,None)
            save()
        bar=ttk.Frame(win);bar.pack(fill='x')
        for label,fn in [('添加URL',add),('切换选中',toggle),('全部启用',lambda:allset(True)),('全部禁用',lambda:allset(False)),('删除自定义/禁用内置',remove),('关闭',win.destroy)]:ttk.Button(bar,text=label,command=fn).pack(side='left',padx=4,pady=8)
        tree.bind('<Double-1>',toggle);refresh()

    def start(self,pull,test):
        self.submit('一键优选' if pull and test else '拉取' if pull else '测速')

    def submit(self,mode,arg=None):
        if self.busy or self.closing or getattr(self,'background',False):
            self.status.set('请等待当前任务结束或点击停止')
            return
        if mode in ('测速','一键优选'):
            host=self.host.get().strip()
            try:
                n=int(self.workers.get())
                if not 1<=n<=100 or len(host)>253 or not all(
                        re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',s)
                        for s in host.split('.')):
                    raise ValueError
                self.options.update(host=host,workers=n)
            except ValueError:
                messagebox.showerror('参数错误','请输入域名，并发 1–100')
                return
        self.options.update(region=self.region.get(),network=self.network.get().strip())
        try:
            cfg.save(cfg.PREFS,self.options)
        except OSError as exc:
            messagebox.showwarning('未保存设置',str(exc))
        self.busy=True
        self.selector.configure(state='disabled')
        if mode=='一键优选':
            self.status.set('复用当前候选，直接测速…' if self.batch.tags else '候选池为空，先拉取再测速…')
        else:
            self.status.set(mode+'中…')
        self.stop.clear()
        source=self.batch
        if mode=='测速' and isinstance(arg,jobs.Batch):
            source=arg
            self.filter.set('全部')
            self.view.set('全部')
        tasks.launch(jobs.run,source,mode,self.options.copy(),self.sources,self.filter.get(),
                     arg,self.stop,lambda k,v:self.q.put((k,v)))

    def cancel(self):
        if getattr(self,'background',False):
            self.bg_stop.set()
        if self.busy:
            self.stop.set()
            self.status.set('正在停止，等待已开始的请求退出…')

    def close(self):
        if getattr(self,'background',False):
            self.bg_stop.set()
            self.root.after(100,self.close)
            return
        if not self.closing:
            self.closing=True
            self.cancel()
            for child in self.root.winfo_children():
                for sub in child.winfo_children():
                    if hasattr(sub,'cancel_task'):
                        sub.cancel_task()
                if hasattr(child,'cancel_task'):
                    child.cancel_task()
        if self.busy or any(getattr(w,'active',lambda:False)() for child in self.root.winfo_children() for w in [child,*child.winfo_children()]):
            self.root.after(100,self.close)
        else:
            for timer in self.root.tk.call('after','info'):
                self.root.after_cancel(timer)
            self.root.destroy()

    def apply_batch(self,batch,summary):
        self.batch=batch
        self.last_dir=batch.directory
        self.show_candidates()
        self.render(self.source_tree,batch.stats)
        if not batch.scope and batch.tags and self.rows:
            summary+=' | 可用结果仍属上次测速'
            self.tabs.tab(self.tree.master,text='可用结果（上次测速）')
        else:
            self.result_batch=batch
            self.tabs.tab(self.tree.master,text='可用结果')
            self.rows=batch.rows
            self.show_rows()
            self.render(self.failed,batch.failed)
        self.tabs.select(self.tree.master if batch.scope else self.candidates.master)
        if batch.directory or not batch.tags:
            try:
                resume.mark(batch,self.result_batch)
            except OSError:
                summary+=' | 会话标记写入失败'
        self.status.set(summary)

    def poll(self):
        try:
            until=time.monotonic()+.015
            while time.monotonic()<until:
                k,v=self.q.get_nowait()
                if k=='status':
                    self.status.set(v)
                elif k=='stats':
                    self.render(self.source_tree,v)
                elif k=='begin':
                    self.view.set('全部')
                    self.place.configure(state='disabled')
                    self.rows=[]
                    self.render(self.tree,[])
                    self.render(self.failed,[])
                    self.tabs.select(self.tree.master)
                    self.status.set(f'待测 {v}')
                elif k=='row':
                    self.tree.insert('', 'end',values=v)
                elif k=='failed':
                    self.failed.insert('', 'end',values=v)
                elif k=='restore':
                    current,last=v
                    if current:
                        self.rows=[]
                        if last and not current.scope:
                            self.rows=last.rows
                            self.result_batch=last
                            self.show_rows()
                            self.render(self.failed,last.failed)
                        label=current.meta.get('network') or '未标注网络'
                        self.apply_batch(current,f'已恢复 {len(current.tags)} 个候选 · {len(last.rows) if last else 0} 条可用记录 · {label} · 历史结果未复测')
                    else:
                        self.status.set('就绪')
                elif k=='batch':
                    self.apply_batch(*v)
                elif k=='saved':
                    self.last_dir=v
                    self.status.set('已导出 '+str(v))
                elif k=='done':
                    self.busy=False
                    self.selector.configure(state='readonly')
                    self.place.configure(state='readonly')
        except queue.Empty:
            pass
        except Exception as exc:
            self.status.set('界面更新失败 '+str(exc))
        finally:
            self.root.after(15 if not self.q.empty() else 80,self.poll)

    def copy(self):
        self.root.clipboard_clear(); self.root.clipboard_append('\n'.join(r[0] for r in sorted(self.visible_rows(),key=lambda r:r[2])))

    def export(self):
        if self.busy or getattr(self,'background',False):
            return
        batch=self.batch
        if self.tabs.select()==str(self.tree.master) and self.rows:
            batch=self.result_batch
        self.busy=True
        self.status.set('正在导出当前批次…')
        def worker():
            try:
                batch.save()
                self.q.put(('saved',batch.directory))
            except Exception as exc:
                self.q.put(('status','导出失败 '+str(exc)))
            finally:
                self.q.put(('done',None))
        tasks.launch(worker)


if __name__=='__main__':
    import sys
    root=tk.Tk()
    if '--self-test' in sys.argv:
        root.withdraw()
        app=App(root)
        attach(app)
        center.Center(app)
        root.update_idletasks()
        print('PASS',root.title(),len(app.tabs.tabs()),sys.executable)
        root.destroy()
        sys.exit(0)
    try:
        App(root)
    except (ValueError,OSError,TypeError) as exc:
        messagebox.showerror('启动失败','请检查 settings.json 和 sources.json。'+str(exc))
        root.destroy()
    else:
        root.mainloop()
