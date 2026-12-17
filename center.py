"""Data center UI. All network calls run outside the Tk thread."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import queue
import threading
import time
import json
from pathlib import Path
from urllib.parse import urlsplit
import catalog as cat
import settings as cfg
import storage
import downloads
import domain_pool as dns
import regions
from table_tools import enhance
from tasks import launch,guard,bounded


def texturl(url,proxy,stop):
    return downloads.download(url,proxy,stop,16_000_000,25).decode('utf-8-sig')


def background(app,win,work,done,status):
    if app.busy or getattr(app,'background',False):
        status.set('已有任务进行中')
        return
    import gc
    gc.collect()
    app.background=True
    app.bg_stop=stop=threading.Event()
    result=queue.Queue()
    status.set('处理中…')
    def worker():
        try:
            result.put((True,work(stop)))
        except Exception as exc:
            result.put((False,str(exc)))
    def poll():
        if result.empty():
            app.root.after(80,poll)
            return
        app.background=False
        ok,data=result.get()
        if not win.winfo_exists():
            return
        if stop.is_set():
            status.set('已取消')
        elif ok:
            try:
                status.set('完成')
                done(data)
            except Exception as e:
                status.set('应用失败 '+str(e))
        else:
            status.set('失败 '+data)
    launch(worker)
    poll()


def sync(app,win,status,ask):
    s=cat.state()
    url=s['url']
    if not cat.public(url) or not url.startswith('https://'):
        status.set('请保存可信的 HTTPS 清单地址，不含凭据或查询参数')
        return
    proxy=app.options['proxy']
    def finish(data):
        current=cat.state()
        current['last']=int(time.time())
        cat.store(current)
        old=current.get('active',{})
        if old==data:
            status.set('清单无变化')
            return
        diff=f'新增 {len(data.keys()-old.keys())}，移除 {len(old.keys()-data.keys())}，共 {len(data)} 条'
        if not ask or messagebox.askyesno('应用在线清单',diff+'，是否应用？',parent=win):
            cat.apply(app,data)
            status.set('已更新，请刷新健康表。'+diff)
        else:
            status.set('未修改来源')
    background(app,win,lambda stop:cat.manifest(texturl(url,proxy,stop)),finish,status)


def schedule(app):
    if app.closing:
        return
    app.root.after(60000,lambda:schedule(app))
    if app.busy or getattr(app,'background',False) or app.root.tk.call('grab','current'):
        return
    s=cat.state()
    now=time.time()
    if now-getattr(app,'last_auto',0)<1800:
        return
    if s['url'] and ((s['mode']=='启动自动' and not getattr(app,'started_sync',False)) or
            (s['mode']=='24小时确认' and now-s['last']>=86400)):
        app.started_sync=True
        app.last_auto=now
        sync(app,app.root,app.status,s['mode']=='24小时确认')
        return
    network=app.network.get().strip()
    metrics=cat.profile(s,network)
    due=[u for u,d in app.sources.items() if d['enabled'] and not d.get('retired') and
         0<metrics.get(cat.key(u),{}).get('next',0)<=now]
    if due and s.get('auto_health',False):
        proxy=app.options['proxy']
        app.last_auto=now
        def retry(stop):
            sets={}
            for u,job in bounded(due,lambda u:downloads.fetch(u,proxy,stop),4,stop):
                try:
                    sets[cat.key(u)]=job.result()[0]
                except Exception:
                    sets[cat.key(u)]=set()
            guard(stop)
            cat.record(network,sets,{},set(),set())
        background(app,app.root,retry,lambda _:app.status.set('到期源复查完成'),app.status)
        return
    if s.get('watch') and now-s.get('page_time',0)>=86400:
        app.last_auto=now
        url=s['watch']
        known=set(app.sources)
        proxy=app.options['proxy']
        def notify(rows):
            state=cat.state()
            state['page_time']=int(time.time())
            cat.store(state)
            app.status.set(f'导航页发现 {len(rows.keys()-known)} 个未导入链接，请在数据中心预览')
        background(app,app.root,lambda stop:cat.discover(url,texturl(url,proxy,stop),known)[0],notify,app.status)


def open_center(app):
    if not app.busy and not getattr(app,'background',False):
        Center(app)


class Center:
    def __init__(self,app):
        self.app=app
        self.win=w=tk.Toplevel(app.root)
        w.title('CF Toolbox · 数据中心')
        w.geometry('1110x690')
        w.transient(app.root)
        w.grab_set()
        self.status=tk.StringVar(value='就绪 · 来源标签和 GeoFeed 均不能证明实际接入位置')
        self.network=app.network.get().strip()
        self.proxy=app.options['proxy']
        self.page_host=''
        self.links={}
        self.addresses=set()
        self.dnsrows=[]
        bar=self.line(w)
        self.button(bar,'关闭',self.close)
        self.button(bar,'停止任务',self.cancel)
        ttk.Label(bar,textvariable=self.status,wraplength=850).pack(side='left')
        w.protocol('WM_DELETE_WINDOW',self.close)
        self.book=ttk.Notebook(w)
        self.book.pack(fill='both',expand=True)
        self.health()
        self.web()
        self.domains()
        self.geo()

    def cancel(self):
        if getattr(self.app,'background',False):
            self.app.bg_stop.set()

    def close(self):
        if getattr(self.app,'background',False):
            self.cancel()
            self.win.after(120,self.close)
            return
        self.win.destroy()

    def page(self,label):
        f=ttk.Frame(self.book,padding=8)
        self.book.add(f,text=label)
        return f

    def line(self,parent,text=''):
        f=ttk.Frame(parent)
        f.pack(fill='x',pady=4)
        if text:
            ttk.Label(f,text=text).pack(side='left',padx=5)
        return f

    def button(self,f,text,fn):
        def safe():
            try:
                if text not in ('关闭','停止任务') and getattr(self.app,'background',False):
                    self.status.set('请先等待当前任务结束')
                    return
                fn()
            except Exception as exc:
                self.status.set(str(exc))
        ttk.Button(f,text=text,command=safe).pack(side='left',padx=3)

    def entry(self,f,text,width=25):
        var=tk.StringVar(value=str(text))
        ttk.Entry(f,textvariable=var,width=width).pack(side='left',padx=3)
        return var

    def grid(self,f,columns,widths):
        frame=ttk.Frame(f)
        frame.pack(fill='both',expand=True)
        t=ttk.Treeview(frame,columns=columns.split(),show='headings')
        for col,width in zip(t['columns'],widths):
            t.heading(col,text=col)
            t.column(col,width=width,stretch=False)
        for side,axis in [('bottom','x'),('right','y')]:
            sb=ttk.Scrollbar(frame,orient='horizontal' if axis=='x' else 'vertical',command=getattr(t,axis+'view'))
            t.configure(**{axis+'scrollcommand':sb.set})
            sb.pack(side=side,fill=axis)
        t.pack(fill='both',expand=True)
        enhance(t,self.win)
        return t

    def run(self,work,done):
        background(self.app,self.win,work,done,self.status)

    def add(self,items):
        if not any(data for _,data,_ in items):
            raise ValueError('没有可加入的端点')
        self.close()
        self.app.filter.set('全部')
        self.app.submit('加入候选',items)

    def health(self):
        f=self.page('来源健康与清单')
        s=cat.state()
        bar=self.line(f,'清单 URL')
        self.url=self.entry(bar,s['url'],51)
        self.mode=tk.StringVar(value=s['mode'])
        ttk.Combobox(bar,textvariable=self.mode,values=['手动','启动自动','24小时确认'],state='readonly',width=13).pack(side='left')
        self.button(bar,'保存策略',self.policy)
        self.button(bar,'检查更新',lambda:(self.policy(),sync(self.app,self.win,self.status,True)))
        self.button(bar,'本地导入',self.file_import)
        self.button(bar,'配置导出',self.file_export)
        bar=self.line(f,'版本')
        self.version=ttk.Combobox(bar,state='readonly',width=25)
        self.version.pack(side='left')
        self.button(bar,'回滚',self.rollback)
        self.button(bar,'刷新',self.refresh)
        self.button(bar,'复查选中源',self.recheck)
        self.button(bar,'重置选中健康',self.reset)
        self.button(bar,'查看端点来源',self.origins)
        self.button(bar,'载入选中缓存',self.cached)
        self.autocheck=tk.BooleanVar(value=s.get('auto_health',False))
        opts=self.line(f)
        def toggle():
            data=cat.state()
            data['auto_health']=self.autocheck.get()
            cat.store(data)
        ttk.Checkbutton(opts,text='程序运行期间自动复查到期源',variable=self.autocheck,command=toggle).pack(side='left')
        self.line(f,'网络：'+(self.network or '未标注')+'　独有与重复率按同批有效源计算。通过率含地区过滤。复查选中源仅下载，不测速。')
        self.table=self.grid(f,'编号 状态 评分 有效率 最近条数 独有 重复率 通过率 变化次数 最近变化 分类 来源',[60,80,55,70,76,55,70,70,78,110,56,560])
        self.refresh()

    def policy(self):
        s=cat.state()
        u=self.url.get().strip()
        if u and not (cat.public(u) and u.startswith('https://')):
            raise ValueError('仅支持公开 HTTPS 清单地址')
        s.update(url=u,mode=self.mode.get())
        cat.store(s)
        self.status.set('策略已保存')

    def refresh(self):
        s=cat.state()
        m=cat.profile(s,self.network)
        self.version.configure(values=[f"{i+1} · {v['at']}" for i,v in enumerate(s['versions'])])
        if s['versions']:
            self.version.current(0)
        self.table.delete(*self.table.get_children())
        self.lookup={}
        for i,(u,d) in enumerate(self.app.sources.items(),1):
            k=cat.key(u)
            self.lookup[k]=u
            fields=list(cat.metrics_row(m.get(k,{})))
            if d.get('retired') or not d['enabled']:
                fields[0]='已下架' if d.get('retired') else '已禁用'
            title=urlsplit(u).hostname if u in self.app.session_urls or not cat.public(u) else u
            self.table.insert('','end',iid=k,values=[i,*fields,d['group'],title])

    def cached(self):
        selected=list(self.table.selection())
        def work(stop):
            out=[]
            from endpoints import parse
            for k in selected:
                guard(stop)
                f=storage.ROOT/'source-cache'/(k+'.txt')
                if f.exists():
                    out.append((self.app.sources[self.lookup[k]]['group'],parse(f.read_text('utf8')),k))
            return out
        self.run(work,self.add)

    def origins(self):
        w=tk.Toplevel(self.win)
        w.geometry('860x490')
        w.title('候选来源 · 当前池')
        t=self.grid(w,'端点 来源编号或域名',[280,550])
        codes={k:str(i) for i,k in enumerate(self.lookup,1)}
        rows=list(self.app.batch.origins.items())
        def show(i=0):
            for ip,ids in rows[i:i+200]:
                t.insert('','end',values=(ip,', '.join(codes.get(k,k) for k in ids)))
            if i+200<len(rows):
                w.after(10,lambda:show(i+200))
        show()
        w.protocol('WM_DELETE_WINDOW',lambda:(self.app.renders.pop(t,None),w.destroy()))

    def reset(self):
        s=cat.state()
        metrics=cat.profile(s,self.network)
        for k in self.table.selection():
            metrics.pop(k,None)
        cat.store(s)
        self.refresh()

    def recheck(self):
        urls=[self.lookup[k] for k in self.table.selection()]
        if not urls:
            raise ValueError('请选中需要复查的源')
        def work(stop):
            sets={}
            for u,job in bounded(urls,lambda u:downloads.fetch(u,self.proxy,stop),6,stop):
                try:
                    sets[cat.key(u)]=job.result()[0]
                except Exception:
                    sets[cat.key(u)]=set()
            guard(stop)
            cat.record(self.network,sets,{},set(),set())
        self.run(work,lambda _:self.refresh())

    def rollback(self):
        i=self.version.current()
        if i>=0 and messagebox.askyesno('清单回滚','使用选定版本？本地偏好与统计保留。',parent=self.win):
            cat.apply(self.app,cat.state()['versions'][i]['data'],True)
            self.refresh()

    def file_import(self):
        path=filedialog.askopenfilename(parent=self.win)
        if path:
            new=cat.manifest(Path(path).read_text('utf-8-sig'))
            cat.persist(self.app,new|self.app.sources)
            self.refresh()
            self.status.set('已合并，本地同 URL 设置优先')

    def file_export(self):
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.json')
        if path:
            cfg.save(Path(path),{u:dict(group=d['group'],enabled=d['enabled']) for u,d in self.app.sources.items()
                if u not in self.app.session_urls and cat.public(u) and not d.get('retired')})
            self.status.set('已导出公开源配置，不含临时源。分享前请检查链接路径。')

    def web(self):
        f=self.page('网页发现')
        bar=self.line(f,'导航页')
        self.pageurl=self.entry(bar,cat.state().get('watch') or cfg.BASE,55)
        self.button(bar,'发现 / 增量预览',self.discover)
        self.button(bar,'每日检查此页',lambda:self.watch(True))
        self.button(bar,'取消监测',lambda:self.watch(False))
        bar=self.line(f,'来源信息为网页提示')
        self.button(bar,'全选新增',lambda:self.webtable.selection_set([u for u,d in self.links.items() if d['status']=='新增']))
        self.button(bar,'复查选中链接',self.check_links)
        self.button(bar,'导入选中源',self.import_links)
        self.button(bar,'正文 IP 加入候选',lambda:self.add([('本地',self.addresses,'网页 '+self.page_host)]))
        self.webtable=self.grid(f,'状态 名称 区域提示 运营商 出现次数 公开链接',[65,175,80,85,85,600])

    def watch(self,on):
        s=cat.state()
        url=self.pageurl.get().strip()
        if on and not cat.public(url):
            raise ValueError('请填公开导航页')
        s.update(watch=url if on else '',page_time=0)
        cat.store(s)
        self.status.set('每日检查，仅提示新增' if on else '已取消监测')

    def discover(self):
        url=self.pageurl.get().strip()
        if not cat.public(url):
            raise ValueError('需要公开网页地址')
        known=set(self.app.sources)
        def done(pair):
            self.links,self.addresses=pair
            self.page_host=urlsplit(url).hostname
            self.webtable.delete(*self.webtable.get_children())
            for u,d in self.links.items():
                self.webtable.insert('','end',iid=u,values=(d['status'],d['name'],d['group'],d['isp'] or '未知',d['times'],u))
            self.status.set(f'正文 {len(self.addresses)} 个端点，新增 {len(self.links.keys()-known)} 个链接。尚未联网复查。')
        self.run(lambda stop:cat.discover(url,texturl(url,self.proxy,stop),known),done)

    def check_links(self):
        urls=self.webtable.selection()
        def work(stop):
            result={}
            for url,job in bounded(urls,lambda u:downloads.fetch(u,self.proxy,stop),5,stop):
                try:
                    result[url]='有效' if job.result()[0] else '无端点'
                except Exception:
                    result[url]='失败'
            return result
        def done(result):
            for u,state in result.items():
                self.webtable.set(u,'状态',self.links[u]['status']+' / '+state)
        self.run(work,done)

    def import_links(self):
        new=dict(self.app.sources)
        for u in self.webtable.selection():
            new.setdefault(u,{k:v for k,v in self.links[u].items() if k not in ('status','times')})
        cat.persist(self.app,new)
        for u in self.links.keys() & new.keys():
            self.links[u]['status']='已有'
            self.webtable.set(u,'状态','已有')
        self.refresh()
        self.status.set('导入完成，可在来源健康页选中复查')


    def domains(self):
        f=self.page('DNS 域名')
        self.line(f,'优选域名用空格或换行分隔。系统解析与普通 DNS 使用本机网络，JSON DoH 走下载设置。')
        self.names=tk.Text(f,height=4)
        self.names.pack(fill='x')
        bar=self.line(f,'解析器')
        self.servers=self.entry(bar,'system',66)
        self.button(bar,'示例',lambda:self.servers.set('system 1.1.1.1 https://dns.google/resolve'))
        self.button(bar,'解析',self.query)
        self.button(bar,'本网络历史',self.history)
        self.button(bar,'选中加入候选',self.add_dns)
        self.dtable=self.grid(f,'域名 解析器 类型 变化或状态 地址及TTL 时间',[190,165,60,155,390,155])

    def history(self):
        rows=cfg.load(storage.ROOT/'dns-history.json',dict(rows=[]))['rows']
        self.show_dns([r for r in rows if r['network']==self.network])

    def query(self):
        names=self.names.get('1.0','end')
        servers=self.servers.get()
        self.run(lambda stop:dns.compare(names,servers,self.network,self.proxy,stop),self.show_dns)

    def show_dns(self,rows):
        self.dnsrows=rows
        self.dtable.delete(*self.dtable.get_children())
        health=cat.profile(cat.state(),self.network)
        for i,r in enumerate(rows):
            labels=', '.join(f"{ip} ({ttl if ttl is not None else '未知'})" for ip,ttl in r['answers'].items())
            m=health.get('DNS '+r['domain'],{})
            rate=cat.ratio(m.get('passed',0),m.get('tested',0))
            self.dtable.insert('','end',iid=str(i),values=(r['domain'],r['server'],r['type'],r['change'],labels+'  实测 '+rate,r['at']))
        self.status.set(f"查询 {len(rows)} 次，返回公网地址占比 "+cat.ratio(sum(bool(r['answers']) for r in rows),len(rows))+'。可 Ctrl+A 全选后加入。')

    def add_dns(self):
        data=[]
        for i in self.dtable.selection():
            r=self.dnsrows[int(i)]
            data.extend([('本地',set(r['answers']),tag) for tag in ('DNS '+r['domain'],r['domain']+' @ '+r['server'])])
        self.add(data)

    def geo(self):
        f=self.page('地理字典与抽样')
        self.line(f,'GeoFeed 地址每行一个。多个文件合并时同一前缀后者优先，更具体的前缀优先。仅提供地理提示。')
        self.feeds=tk.Text(f,height=3)
        self.feeds.pack(fill='x')
        self.feeds.insert('1.0',cat.state().get('feeds',regions.DEFAULT))
        bar=self.line(f)
        self.button(bar,'在线更新字典',self.update)
        self.button(bar,'导入本地 GeoFeed',self.local)
        self.button(bar,'查询入口历史',self.app.dictionary)
        self.button(bar,'加载官方 IPv4',lambda:self.official(4))
        self.button(bar,'加载官方 IPv6',lambda:self.official(6))
        self.button(bar,'导入 CIDR',self.load_ranges)
        self.button(bar,'离线 v4',lambda:self.replace((downloads.ROOT/'bundled-v4.txt').read_text('utf8')))
        self.button(bar,'离线 v6',lambda:self.replace((downloads.ROOT/'bundled-v6.txt').read_text('utf8')))
        self.line(f,'每次填写同一地址族的 CIDR。下方留空地区时不需要字典。抽样仅加入候选，不会启动测速。')
        self.ranges=tk.Text(f,height=9)
        self.ranges.pack(fill='both',expand=True)
        bar=self.line(f,'国家或地区代码')
        self.codes=self.entry(bar,'',22)
        self.button(bar,'港日新韩',lambda:self.codes.set('HK JP SG KR'))
        ttk.Label(bar,text=' 数量').pack(side='left')
        self.amount=self.entry(bar,3000,7)
        ttk.Label(bar,text=' 端口').pack(side='left')
        self.port=self.entry(bar,443,6)
        self.even=tk.BooleanVar()
        self.exclude=tk.BooleanVar()
        for label,var in [('分段均衡',self.even),('排除历次已测 IP',self.exclude)]:
            ttk.Checkbutton(bar,text=label,variable=var).pack(side='left')
        self.button(bar,'抽样加入候选',self.generate)

    def replace(self,text):
        self.ranges.delete('1.0','end')
        self.ranges.insert('1.0',text)

    def load_ranges(self):
        file=filedialog.askopenfilename(parent=self.win)
        if file:
            self.replace(Path(file).read_text('utf-8-sig'))

    def official(self,v):
        def work(stop):
            _,note=downloads.official(1,v,443,self.proxy,stop)
            if note=='缓存写入失败':
                raise ValueError(note)
            prefix='bundled' if note.startswith('使用内置') else 'official'
            return (downloads.ROOT/f'{prefix}-v{v}.txt').read_text('utf8'),note
        self.run(work,lambda pair:(self.replace(pair[0]),self.status.set(pair[1] or '已更新官方号段')))

    def save_geo_cache(self,rows,urls):
        cfg.atomic(regions.feed_path(),regions.encode(rows))
        s=cat.state()
        if urls:
            s['feeds']='\n'.join(urls)
        s['feed_time']=int(time.time())
        cat.store(s)
    def save_geo(self,rows,urls):
        self.save_geo_cache(rows,urls)
        self.status.set(f'已缓存 {len(rows)} 个地理前缀')

    def local(self):
        paths=filedialog.askopenfilenames(parent=self.win)
        if paths:
            def work(stop):
                rows={}
                for path in paths:
                    guard(stop)
                    rows.update(regions.read(Path(path).read_text('utf-8-sig')))
                return rows
            self.run(work,lambda rows:self.save_geo(rows,[]))

    def update(self):
        urls=self.feeds.get('1.0','end').split()
        if not urls or not all(cat.public(url) for url in urls):
            raise ValueError('请输入公开 CSV 地址')
        def work(stop):
            rows={}
            for url in urls:
                rows.update(regions.read(texturl(url,self.proxy,stop)))
            return rows
        self.run(work,lambda rows:self.save_geo(rows,urls))

    def generate(self):
        args=(self.ranges.get('1.0','end'),self.codes.get(),int(self.amount.get()),int(self.port.get()),self.even.get(),self.exclude.get())
        urls=self.feeds.get('1.0','end').split()
        def generate_pool(stop):
            if args[1].strip() and not regions.feed_path().exists():
                if not urls or not all(cat.public(url) for url in urls):
                    raise ValueError('请填写公开 GeoFeed 地址')
                rows={}
                for url in urls:
                    rows.update(regions.read(texturl(url,self.proxy,stop)))
                guard(stop)
                self.save_geo_cache(rows,urls)
            return regions.generate(*args,stop)
        self.run(generate_pool,lambda data:self.add([('本地',data,'CIDR 抽样')]))

