"""Read-only batch browser. Viewing never changes the active pool."""
import json
import time
from datetime import datetime
from tkinter import ttk, filedialog
import tkinter as tk

import center
import resume
import storage
from tasks import guard
from table_tools import enhance


def size(path):
    if not path.exists():
        return 0
    with path.open('rb') as stream:
        return sum(1 for line in stream if line.strip())


def collect(stop):
    results=[]
    skipped=0
    seen=set()
    root=storage.ROOT/'results'
    for folder in sorted(root.glob('*')):
        guard(stop)
        if not (folder/'candidates.txt').is_file() or folder.is_symlink():
            continue
        try:
            f=folder/'batch.json'
            meta=json.loads(f.read_text('utf-8-sig')) if f.exists() else {}
            if not isinstance(meta,dict):
                raise ValueError
            uid=str(meta.get('run_id') or folder.name)
            if uid in seen:
                continue
            try:
                stamp=datetime.strptime(folder.name[:22],'%Y%m%d_%H%M%S_%f').timestamp()
            except ValueError:
                stamp=(folder/'candidates.txt').stat().st_mtime
            counts=meta.get('summary')
            if not isinstance(counts,list) or len(counts)!=3:
                good=size(folder/'available.txt')
                counts=[size(folder/'candidates.txt'),meta.get('attempted',good+max(0,size(folder/'failed.csv')-1)),good]
            mode=meta.get('mode','旧版')
            if meta.get('cancelled'):
                mode+=' · 中止'
            row=(time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(stamp)),mode,
                 meta.get('network') or '未标注',meta.get('region','—'),*counts,meta.get('host','—'))
            results.append((stamp,folder,row))
            seen.add(uid)
        except (ValueError,TypeError,OSError,OverflowError):
            skipped+=1
    return sorted(results,reverse=True),skipped


class History:
    def __init__(self,app):
        self.app=app
        self.skipped=0
        self.entries=[]
        self.folders={}
        self.win=w=tk.Toplevel(app.root)
        w.title('历史记录  /  CF Toolbox')
        w.geometry(f'{min(1090,w.winfo_screenwidth()-40)}x{min(590,w.winfo_screenheight()-85)}')
        w.transient(app.root)
        w.grab_set()
        w.protocol('WM_DELETE_WINDOW',self.close)
        area=ttk.Frame(w,padding=14)
        area.pack(fill='both',expand=True)
        header=ttk.Frame(area)
        header.pack(fill='x',pady=(0,10))
        ttk.Label(header,text='历史记录',font=('Microsoft YaHei UI',15,'bold')).pack(side='left')
        self.query=tk.StringVar()
        ttk.Entry(header,textvariable=self.query,width=31).pack(side='right')
        ttk.Label(header,text='搜索日期、任务、网络或域名  ').pack(side='right')
        self.query.trace_add('write',self.draw)
        self.note=tk.StringVar()
        ttk.Label(area,textvariable=self.note,wraplength=940).pack(side='bottom',anchor='w',pady=5)
        buttons=ttk.Frame(area)
        buttons.pack(side='bottom',fill='x',pady=9)
        for label,fn in [('查看结果',self.view),('复测原范围',self.retest),('复制可用 IP',self.copy),('导入旧版记录',self.migrate),('刷新',self.refresh)]:
            ttk.Button(buttons,text=label,command=fn,style='Go.TButton' if label=='查看结果' else 'TButton').pack(side='left',padx=3)
        titles=['时间','任务','网络','地区','候选','已测','可用','域名']
        tree=self.tree=ttk.Treeview(area,columns=titles,show='headings',selectmode='browse')
        for col,width in zip(titles,[167,107,120,65,65,65,65,175]):
            tree.heading(col,text=col)
            tree.column(col,width=width,minwidth=48)
        sb=ttk.Scrollbar(area,command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y')
        tree.pack(fill='both',expand=True)
        enhance(tree,w)
        tree.bind('<Double-1>',lambda _:self.view())
        tree.bind('<Return>',lambda _:self.view())
        self.refresh()

    def close(self):
        if getattr(self.app,'background',False):
            self.app.bg_stop.set()
            self.win.after(100,self.close)
        else:
            self.win.destroy()

    def refresh(self):
        def done(result):
            self.entries,self.skipped=result
            self.draw()
        center.background(self.app,self.win,collect,done,self.note)

    def draw(self,*_):
        self.tree.delete(*self.tree.get_children())
        self.folders.clear()
        key=self.query.get().strip().lower()
        for _,folder,row in self.entries:
            if key in ' '.join(map(str,row)).lower():
                i=self.tree.insert('','end',values=row)
                self.folders[i]=folder
        if self.folders:
            self.tree.selection_set(next(iter(self.folders)))
        self.note.set(f'共 {len(self.folders)} 条，跳过异常 {self.skipped} 条。双击查看该批次，复测使用当前域名、网络和地区，不重新拉取。' if self.entries else '暂无历史。拉取、导入和测速都会自动记录。可从旧版目录导入。')

    def migrate(self):
        if getattr(self.app,'background',False):
            return
        path=filedialog.askdirectory(parent=self.win,title='选择旧版目录或 results')
        if path:
            center.background(self.app,self.win,lambda stop:resume.migrate(path,activate=False),lambda _:self.refresh(),self.note)

    def load(self,fn):
        selected=self.tree.selection()
        if not selected:
            self.note.set('请选择一条记录')
            return
        folder=self.folders[selected[0]]
        center.background(self.app,self.win,lambda stop:resume.read_batch(folder),fn,self.note)

    def view(self):
        def done(batch):
            self.win.destroy()
            a=self.app
            a.rows=[]
            a.filter.set('全部')
            a.view.set('全部')
            a.apply_batch(batch,f'历史记录 · {batch.directory.name[:15]} · {batch.meta.get("network") or "未标注网络"} · 未重新测速')
        self.load(done)

    def retest(self):
        def done(batch):
            if not batch.tags:
                self.note.set('此批次没有候选')
                return
            self.win.destroy()
            self.app.submit('测速',batch)
        self.load(done)

    def copy(self):
        def done(batch):
            if not batch.rows:
                self.note.set('此批次没有可用结果')
                return
            self.win.clipboard_clear()
            self.win.clipboard_append('\n'.join(r[0] for r in batch.rows))
            self.note.set(f'已复制 {len(batch.rows)} 个端点')
        self.load(done)
