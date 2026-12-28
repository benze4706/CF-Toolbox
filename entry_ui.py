from collections import Counter
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox,QLabel,QTableWidget,QTableWidgetItem,QAbstractItemView,
    QHeaderView,QCheckBox,QWidget,QVBoxLayout)
import route_checks, selection_ui


class EntryPane(QWidget):
    def __init__(self,g,parent,row,button,spin):
        super().__init__()
        self.g=g
        chosen=parent.results.chosen()
        nodes=parent.nodes_table.chosen()
        speed=chosen or parent.results.items.rows
        tested=[(a,c,'',ms) for a,c,ms,*rest in (nodes or parent.nodes_table.items.rows)
                if rest[3]=='成功' and not a.startswith('#')]
        self.sources=[route_checks.select_entries(speed),route_checks.select_entries(tested)]
        self.scope=QComboBox()
        for title,sel,rows in zip(('优选测速','节点检测成功项'),(chosen,nodes),self.sources):
            self.scope.addItem(f'{title} · {"选中" if sel else "筛选"} {len(rows)} 条')
        if parent.stack.currentIndex()==2 and (tested or nodes or any(r[6] in ('成功','失败') for r in parent.nodes_table.items.rows) or parent.platforms or parent.exit_filter.text() or parent.status_filter!='全部' or any(f.value()>=0 for f in parent.score_limits)):
            self.scope.setCurrentIndex(1)
        self.regions=set(filter(None,parent.options.get('gate_regions','').split(',')))
        self.manual=set()
        self.rates={}
        box=QVBoxLayout(self)
        self.region_button=button('入口地区',self.select_regions)
        self.maximum=spin(0,9999,0,130)
        self.maximum.setSpecialValueText('不限')
        self.rate=QComboBox()
        self.rate.addItems(['只诊断','至少 1/3','至少 2/3','全部成功'])
        self.maximum.setStyleSheet('QSpinBox {padding: 6px 29px 6px 4px;} QSpinBox QLineEdit {padding:0;}')
        self.rate.setToolTip('通过 CF 前置节点做 3 次 HTTPS 测试。只诊断时测 1 次，不淘汰入口。')
        row(box,self.scope,self.region_button,button('排除 HKG',self.no_hk),None,button('清除勾选',self.clear))
        row(box,QLabel('入口耗时上限 ms'),self.maximum,QLabel('前置成功率'),self.rate,None)
        self.info=QLabel()
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        self.table=QTableWidget(0,6)
        self.table.setHorizontalHeaderLabels(['手选','CF 地址','入口地区','HTTPS ms','本次参与','前置 HTTPS'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        for i,width in [(0,68),(2,150),(3,125),(4,112),(5,154)]:self.table.setColumnWidth(i,width)
        box.addWidget(self.table,1)
        self.table.itemChanged.connect(self.toggle)
        self.maximum.valueChanged.connect(self.clear)
        self.scope.currentIndexChanged.connect(self.clear)
        g.count.valueChanged.connect(self.update_rows)
        self.page=0
        self.previous=button('上一页',lambda:self.move(-1))
        self.next=button('下一页',lambda:self.move(1))
        self.pages=QLabel()
        row(box,self.previous,self.pages,self.next,None,QLabel('手选优先，最多取入口数量指定的条数。'))

    def move(self,step):
        self.page+=step
        self.update_rows()

    def rows(self):
        return self.sources[self.scope.currentIndex()]

    def clear(self,*_):
        self.page=0
        self.manual.clear()
        self.update_rows()

    def no_hk(self):
        self.exclude('HKG')

    def exclude(self,code):
        codes={r[1] for r in self.rows()}
        self.regions=(self.regions or codes)-{code}
        if not self.regions:self.regions={'(无)'}
        self.clear()

    def select_regions(self):
        counts=Counter(r[1] for r in self.rows())
        cities={r[1]:r[2] for r in self.rows()}
        opts={cc:f'{cc}  {cities[cc]}  ({n})' for cc,n in counts.most_common()}
        selected=selection_ui.choose(self,'CF 入口地区',opts,self.regions or set(opts))
        if selected is not None:
            self.regions=selected
            self.clear()

    def toggle(self,item):
        if item.column()!=0:return
        key=item.data(Qt.UserRole)
        (self.manual.add if item.checkState()==Qt.Checked else self.manual.discard)(key)
        self.update_rows()

    def update_rows(self,*_):
        rows=[r for r in self.rows() if (not self.regions or r[1] in self.regions)
              and (not self.maximum.value() or r[3]<=self.maximum.value())]
        g=self.g
        g.entries=[r for r in rows if not self.manual or r[0] in self.manual][:g.count.value()]
        chosen={r[0] for r in g.entries}
        g.entry_label='手选' if self.manual else ('节点检测' if self.scope.currentIndex() else '测速')
        self.region_button.setText('入口地区 · '+(('无' if '(无)' in self.regions else str(len(self.regions))+' 项') if self.regions else '全部'))
        self.region_button.setToolTip(', '.join(sorted(self.regions)))
        regions=Counter(r[1] for r in g.entries)
        self.info.setText(f'符合 {len(rows)} 条，按 HTTPS 耗时取 {len(chosen)} 条    '+ '   '.join(f'{cc} × {n}' for cc,n in regions.items()) if chosen else '无匹配入口。请调整地区、来源或延迟。独立节点不能替代 CF 入口。')
        start=self.page*100
        self.pages.setText(f'{self.page+1} / {max(1,(len(rows)+99)//100)}')
        self.previous.setEnabled(self.page>0)
        self.next.setEnabled(start+100<len(rows))
        grid=self.table
        grid.blockSignals(True)
        grid.setRowCount(len(rows[start:start+100]))
        for i,(a,c,city,ms) in enumerate(rows[start:start+100]):
            for j,val in enumerate(['',a,c+' '+city,f'{ms:g}','✓ 参与' if a in chosen else '—',self.rates.get(a,'—')]):
                cell=QTableWidgetItem(val)
                if not j:
                    cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable)
                    cell.setData(Qt.UserRole,a)
                    cell.setCheckState(Qt.Checked if a in self.manual else Qt.Unchecked)
                grid.setItem(i,j,cell)
        grid.blockSignals(False)
        g.summary()

