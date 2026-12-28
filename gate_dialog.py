import time
from collections import Counter
import json
import re
from pathlib import Path
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QLabel,QLineEdit,
                               QTableWidget,QTableWidgetItem,QAbstractItemView,QProgressBar,
                               QMessageBox,QCheckBox,QFileDialog,QComboBox,QTabWidget,QWidget,QSizePolicy)
import gate, route_checks, selection_ui, entry_ui
import gate_ports
import portable_gate
from PySide6.QtCore import QTimer, Qt
import node_formats


class GateDialog(QDialog):
    def __init__(self, parent, row, button, spin):
        super().__init__(parent)
        self.setWindowTitle('家宽优选 · VPN Gate')
        self.resize(1110,715)
        box = QVBoxLayout(self)
        box.setSpacing(9)
        self.sources = getattr(parent,'gate_sources',[])
        self.checked = set()
        self.active = {}
        self.started = None
        self.running = False
        self.entries = list(parent.results.chosen() or parent.results.items.rows)
        self.entry_label = '选中' if parent.results.chosen() else '筛选'
        self.count = spin(1,50,parent.options['gate_n'],96)
        self.limit = spin(1,100,parent.options['gate_limit'],96)
        self.rounds = spin(2,10,parent.options['gate_rounds'],94)
        self.cc = QLineEdit(parent.options['gate_cc'])
        self.cc.setPlaceholderText('全部或 JP,KR')
        self.cc.setMaximumWidth(168)
        self.cc.setMaxLength(1024)
        self.cc.hide()
        self.pick_cc=button('落地地区 · 全部',self.choose_cc)
        self.each=QCheckBox('每地区单独取')
        self.each.setChecked(parent.options.get('gate_each',False))
        self.each.toggled.connect(self.summary)
        self.fetch = button('拉取 VPN Gate 列表',self.pull)
        self.start = button('开始家宽优选',self.begin,'primary')
        self.stop = button('停止',self.cancel)
        self.only = QCheckBox('仅家宽候选')
        self.only.setChecked(True)
        self.only.setToolTip('排除 public-vpn- 及 219.100.37.0/24，自愿共享的节点不保证为住宅宽带')
        row(box,self.fetch,self.pick_cc,self.each,self.only,None,self.stop,self.start)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.hint.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        row(box,QLabel('入口数量'),self.count,QLabel('自动测出口数'),self.limit,
            QLabel('每组轮数'),self.rounds,self.hint)
        self.template = QLineEdit()
        self.template.setMaxLength(65536)
        self.template.setEchoMode(QLineEdit.Password)
        self.template.setPlaceholderText('已从节点检测读取，留空沿用；也可粘贴另一条链接' if parent.input.toPlainText().strip()
                                         else '粘贴一条自己的 VLESS / VMess / Trojan TLS 链接，仅本次使用')
        self.template.setClearButtonEnabled(True)
        row(box,QLabel('节点模板'),self.template)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setValue(0)
        box.addWidget(self.bar)
        self.status = QLabel('先拉取列表查看节点。开始优选还需要测速入口、TLS 模板和 Mihomo。')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs,1)
        def page(name):
            widget = QWidget()
            self.tabs.addTab(widget,name)
            return QVBoxLayout(widget)
        source = page('VPN Gate 节点')
        results = page('优选结果')
        local = page('本地 SOCKS5')
        self.entry_pane=entry_ui.EntryPane(self,parent,row,button,spin)
        self.tabs.addTab(self.entry_pane,'CF 入口')
        self.tabs.tabBar().moveTab(3,0)
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_label.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.clear = button('清除勾选',self.clear_checks)
        row(source,self.summary_label,self.clear)
        self.catalog = QTableWidget(0,10)
        self.catalog.setHorizontalHeaderLabels(['选用','地区','节点名称','服务器 IP','类型','TCP / 状态','Mbps','Ping ms','会话','评分'])
        self.catalog.setAlternatingRowColors(True)
        source.addWidget(self.catalog,1)
        self.legend = QLabel('速度和延迟为源站数据。勾选后只测勾选项，忽略出口上限。未勾选时按源站速度选取。')
        self.legend.setWordWrap(True)
        source.addWidget(self.legend)
        self.unique = QCheckBox('同一出口只看最佳入口')
        self.unique.setChecked(False)
        self.unique.toggled.connect(self.render)
        self.all_results = button('查看全部记录',self.show_all)
        self.count_label = QLabel()
        self.copy = button('复制选中配置',self.export)
        row(results,self.unique,self.all_results,button('线路诊断',self.diagnose),None,self.count_label,self.copy)
        self.table = QTableWidget(0,9)
        self.table.setHorizontalHeaderLabels(['CF 入口','标注 / 实测','Gate 地址','实测出口','归属参考','成功','中位 ms','波动 ms','状态'])
        for grid,widths in ((self.catalog,[52,60,130,136,98,145,82,85,64,90]),
                            (self.table,[155,115,130,130,90,62,80,80,190])):
            grid.setSelectionBehavior(QAbstractItemView.SelectRows)
            grid.setSelectionMode(QAbstractItemView.SingleSelection)
            grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
            grid.verticalHeader().setVisible(False)
            grid.verticalHeader().setDefaultSectionSize(34)
            grid.horizontalHeader().setStretchLastSection(True)
            grid.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
            for i,width in enumerate(widths):
                grid.setColumnWidth(i,width)
        self.table.cellDoubleClicked.connect(self.diagnose)
        results.addWidget(self.table,1)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        results.addWidget(self.stats)
        self.scope = QComboBox()
        self.scope.addItems(['排名前 N 个不同出口','仅选中线路'])
        self.bundle_n = spin(1,10,3,96)
        self.scope.currentIndexChanged.connect(lambda i:self.bundle_n.setVisible(i==0))
        self.share = button('导出跨设备 YAML',self.export_portable,'primary')
        row(results,QLabel('导出范围'),self.scope,self.bundle_n,None,self.share)
        self.auto = QCheckBox('优选后自动启动本地出口')
        local.addWidget(self.auto)
        self.first = spin(1024,65535,parent.options['gate_first'],130)
        self.slots = spin(1,10,parent.options['gate_slots'],96)
        self.interval = spin(10,3600,parent.options['gate_interval'],116)
        self.enable = button('启动本地出口',self.activate,'primary')
        self.disable = button('关闭出口',self.shutdown)
        self.links = button('复制 SOCKS5',self.copy_links)
        row(local,QLabel('起始端口'),self.first,QLabel('出口数'),self.slots,
            QLabel('核验间隔（秒）'),self.interval,None)
        row(local,self.enable,self.disable,self.links,None)
        self.ports = QTableWidget(0,2)
        self.ports.setHorizontalHeaderLabels(['本地 SOCKS5 · TCP','当前线路'])
        self.ports.setColumnWidth(0,200)
        self.ports.horizontalHeader().setStretchLastSection(True)
        self.ports.setEditTriggers(QAbstractItemView.NoEditTriggers)
        local.addWidget(self.ports,1)
        local.addStretch()
        notice=QLabel('仅监听本机，无密码。按排名选用成功率 ≥ 80% 的不同出口。关闭此窗口后继续运行，退出软件时停止。')
        notice.setWordWrap(True)
        local.addWidget(notice)
        self.note = QLabel('志愿者出口可能记录流量。家宽候选按来源筛选，归属查询仅供参考。')
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        box.addWidget(self.note)
        for w in (self.count,self.limit,self.rounds,self.bundle_n,self.first,self.slots,self.interval):
            w.setStyleSheet('QSpinBox {padding: 6px 29px 6px 6px;} QSpinBox QLineEdit {padding:0; margin:0; border:none;}')
            w.setFixedWidth(max(w.width(),w.fontMetrics().horizontalAdvance(str(w.maximum()))+74))
        self.result_only = True
        self.results = []
        self.visible_rows = []
        self.count.valueChanged.connect(self.summary)
        self.limit.valueChanged.connect(self.summary)
        self.cc.textChanged.connect(self.clear_checks)
        self.only.toggled.connect(self.clear_checks)
        self.catalog.itemChanged.connect(self.check_item)
        self.pending_render=QTimer(self)
        self.pending_render.setSingleShot(True)
        self.pending_render.timeout.connect(self.render)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.refresh_ports)
        self.clock.timeout.connect(self.tick)
        self.clock.start(500)
        self.busy(False)
        self.entry_pane.update_rows()
        self.show_sources()
        self.tabs.setCurrentIndex(0)
        if self.sources:
            self.fetch.setText('刷新 VPN Gate 列表')
            self.status.setText('使用已拉取的列表。先确认 CF 入口，再选择落地地区。')
        self.render()
        if parent.gate_pool:self.tabs.setCurrentIndex(3)

    def refresh_ports(self):
        pool = self.parent().gate_pool
        if pool and not pool.alive():
            pool.close()
            self.parent().gate_pool = pool = None
        slots = pool.slots if pool else []
        self.ports.setVisible(bool(slots))
        self.ports.setRowCount(len(slots))
        for i,s in enumerate(slots):
            for j,val in enumerate((f'127.0.0.1:{s.port}','停止中' if pool.stop.is_set() else s.status)):
                if not self.ports.item(i,j) or self.ports.item(i,j).text()!=val:
                    self.ports.setItem(i,j,QTableWidgetItem(val))
        for w in (self.first,self.slots,self.interval,self.enable):
            w.setEnabled(not pool and not self.parent().worker)
        self.auto.setEnabled(not pool and not self.parent().worker)
        if not pool and not gate_ports.eligible(self.results,self.result_only):self.enable.setEnabled(False)
        self.disable.setEnabled(bool(pool and not pool.stop.is_set()))
        self.links.setEnabled(bool(pool and not pool.stop.is_set()))

    def activate(self):
        p = self.parent()
        if p.gate_pool or p.worker:
            return
        if not self.results:
            self.note.setText('先点击「开始家宽优选」，完成后再启用本地出口')
            return
        first,count,seconds = self.first.value(),self.slots.value(),self.interval.value()
        p.options.update(gate_first=first,gate_slots=count,gate_interval=seconds)
        if not p.save(True):
            self.note.setText(p.status.text())
            return
        try:
            p.gate_pool = gate_ports.Pool(p.mihomo_path(),self.results,first,count,seconds,self.result_only)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.auto.setChecked(False)
        self.refresh_ports()
        self.tabs.setCurrentIndex(3)
        self.note.setText(f'已分配 {len(p.gate_pool.slots)} 个本机端口。当前备选池仅包含本次通过筛选的组合。')

    def shutdown(self):
        pool = self.parent().gate_pool
        if pool:
            pool.close()
        self.refresh_ports()
        self.note.setText('正在释放端口和临时内核')

    def copy_links(self):
        pool = self.parent().gate_pool
        if pool and not pool.stop.is_set():
            QApplication.clipboard().setText('\n'.join(f'socks5://127.0.0.1:{s.port}' for s in pool.slots))
            self.note.setText('已复制本地端口列表。仅在线端口可用，本地应用均可访问。')

    def diagnose(self,*_):
        i=self.table.currentRow()
        if i<0 or i>=len(self.visible_rows):
            self.stats.setText('请先选中一条线路，再查看诊断。')
            return
        r=self.visible_rows[i]
        msg=QMessageBox(self)
        msg.setWindowTitle('线路诊断')
        msg.setTextFormat(Qt.PlainText)
        msg.setText(f'{r.entry} → {r.pair[-1]["server"]}   {r.country} / {r.actual_cc or "未知"}')
        msg.setInformativeText('\n'.join(r.diagnostics+([r.error] if r.error else [])))
        msg.exec()

    def choose_cc(self):
        counts=Counter(x.cc for x in self.sources if not x.reason and (not self.only.isChecked() or x.home))
        if not self.sources:
            self.choose_after_pull=True
            self.pull()
            return
        if not counts:
            self.status.setText('当前没有可测落地，请刷新列表或调整家宽筛选。')
            return
        opts={cc:f'{selection_ui.country(cc)}    ({n})' for cc,n in counts.most_common()}
        selected=selection_ui.choose(self,'选择家宽落地地区',opts,self.countries() or set(opts))
        if selected is not None:self.cc.setText(','.join(sorted(selected)))

    def countries(self):
        return set(re.findall(r'[^,，\s]+',self.cc.text().upper()))

    def selected(self):
        return route_checks.select_exits(self.sources,self.countries(),self.limit.value(),self.only.isChecked(),self.checked,self.each.isChecked())

    def clear_checks(self,*_):
        self.checked.clear()
        self.show_sources()

    def check_item(self,item):
        if item.column()!=0 or not item.data(Qt.UserRole):return
        ip = item.data(Qt.UserRole)
        if item.checkState()==Qt.Checked:self.checked.add(ip)
        else:self.checked.discard(ip)
        self.summary()

    def show_sources(self):
        countries = self.countries()
        names=','.join(sorted(countries))
        self.pick_cc.setText('落地地区 · '+((names if len(names)<=12 else str(len(countries))+' 项') if names else '全部'))
        self.pick_cc.setToolTip(names)
        visible = [x for x in self.sources if (not countries or x.cc in countries)
                   and (not self.only.isChecked() or x.home)]
        self.catalog.blockSignals(True)
        self.catalog.clearContents()
        self.catalog.setRowCount(len(visible))
        for i,x in enumerate(visible):
            vals = ['',x.cc,x.name,x.ip,'家宽候选' if x.home else '自营机房',
                    x.reason or f"TCP {x.proxy['port']}",
                    f'{x.speed/1000000:.1f}' if x.speed>=0 else '—',x.ping,x.sessions,x.score]
            for j,v in enumerate(vals):
                cell = QTableWidgetItem(str(v) if v not in (-1,'') or not j else '—')
                if not j and not x.reason:
                    cell.setFlags(Qt.ItemIsEnabled if self.running else Qt.ItemIsEnabled|Qt.ItemIsUserCheckable)
                    cell.setData(Qt.UserRole,x.ip)
                    cell.setCheckState(Qt.Checked if x.ip in self.checked else Qt.Unchecked)
                self.catalog.setItem(i,j,cell)
        self.catalog.blockSignals(False)
        counts = Counter(x.cc for x in visible if not x.reason)
        text = '  '.join(f'{cc} {n}' for cc,n in counts.most_common())
        self.summary_label.setText(f'源站 {len(self.sources)} 条  ·  显示 {len(visible)} 条  ·  可测 {sum(counts.values())} 个    '+text[:52])
        self.summary_label.setToolTip(text)
        self.tabs.setTabText(1,f'VPN Gate 节点  {len(visible)}')
        self.summary()

    def show_all(self):
        self.unique.setChecked(False)
        self.render()

    def summary(self):
        n = min(self.count.value(),len(self.entries))
        m = len(self.selected()) if self.sources else self.limit.value()
        how = '勾选' if self.checked else ('自动取' if self.sources else '最多')
        self.limit.setEnabled(not self.running and not self.checked)
        self.each.setEnabled(not self.running and not self.checked)
        ips={x.ip for x in self.selected()}
        self.catalog.blockSignals(True)
        for i in range(self.catalog.rowCount()):
            cell=self.catalog.item(i,0)
            if cell and cell.data(Qt.UserRole):
                cell.setText('✓' if cell.data(Qt.UserRole) in ips and not self.checked else '')
        self.catalog.blockSignals(False)
        self.tabs.setTabText(0,f'CF 入口  {n}')
        self.legend.setText('✓ 为自动入选。手动勾选后仅测勾选项。源站速度仅供初筛，按本机实测排名。')
        if not self.sources:
            self.hint.setText(f'{self.entry_label}入口 {n} 条 · 拉取列表后计算组合数')
            self.clear.setEnabled(False)
            return
        self.hint.setText(f'{self.entry_label}入口取前 {n} × {how} {m} 个出口，共 {n*m} 组')
        self.clear.setEnabled(bool(self.checked) and not self.running)

    def busy(self, active):
        self.running = active
        for w in (self.entry_pane,self.pick_cc,self.start,self.fetch,self.count,self.rounds,self.cc,self.template,self.only,self.copy,self.share,self.scope):
            w.setEnabled(not active)
        self.catalog.blockSignals(True)
        for i in range(self.catalog.rowCount()):
            cell=self.catalog.item(i,0)
            if cell and cell.data(Qt.UserRole):
                cell.setFlags(Qt.ItemIsEnabled if active else Qt.ItemIsEnabled|Qt.ItemIsUserCheckable)
        self.catalog.blockSignals(False)
        self.bundle_n.setEnabled(not active and self.scope.currentIndex()==0)
        self.stop.setEnabled(active)
        self.summary()
        self.refresh_ports()
        if not active:self.render()

    def cancel(self):
        self.parent().stop_task()
        self.stop.setEnabled(False)
        self.status.setText('正在停止，等待本轮请求结束…')

    def tick(self):
        if self.started is None or self.parent().stop.is_set():return
        elapsed = int(time.monotonic()-self.started)
        if getattr(self,'fronts',None):
            text=f'正在检查 CF 前置 · {next(iter(self.fronts))} · {len(self.fronts)} 条进行中'
        elif self.bar.maximum()==0:
            text = '正在拉取 VPN Gate 列表（超时 25 秒）'
        else:
            text = f'已完成 {len(self.results)}/{self.bar.maximum()} 组'
            if self.active:
                (addr,ip),msg = list(self.active.items())[-1]
                text += f'  ·  {len(self.active)} 组进行中  ·  {addr} → {ip}  ·  {msg}'
        self.status.setText(f'{text}  ·  已用 {elapsed} 秒')

    def pull(self):
        p = self.parent()
        if p.worker:return
        try:
            proxy = gate.downloads.validate(p.proxy.text().strip())
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.fronts=set()
        self.tabs.setCurrentIndex(1)
        self.busy(True)
        self.bar.setRange(0,0)
        self.started = time.monotonic()
        p.request('拉取家宽列表',lambda:gate.fetch_catalog(proxy,p.stop))
        self.tick()

    def received(self,sources,error):
        self.started = None
        self.bar.setRange(0,100)
        self.busy(False)
        choose=getattr(self,'choose_after_pull',False)
        self.choose_after_pull=False
        if error or self.parent().stop.is_set():
            self.bar.setValue(0)
            self.status.setText((error or '已停止')+('，保留上次列表' if self.sources else '，请检查下载代理后重试'))
            return
        self.bar.setValue(100)
        self.parent().gate_sources = self.sources = sources
        self.clear_checks()
        self.fetch.setText('刷新 VPN Gate 列表')
        self.status.setText(f'已拉取 {len(sources)} 条。'+('选择出口或直接点「开始家宽优选」。' if self.selected() else '当前无可测出口，请检查地区和 TCP 状态。'))

        if choose:QTimer.singleShot(0,self.choose_cc)

    def begin(self):
        p = self.parent()
        if p.worker:return
        try:
            if not self.entries:raise ValueError('没有匹配的入口，请在 CF 入口页检查来源和地区。')
            template = node_formats.single(self.template.text().strip() or p.input.toPlainText())
            countries = self.countries()
            if any(not re.fullmatch('[A-Z]{2}',cc) for cc in countries):
                raise ValueError('地区请填两位代码，如 JP,KR')
            core = p.mihomo_path()
            if not Path(core).is_file():
                raise ValueError('请先在「节点检测」选择 Mihomo，或点击「检查更新」下载')
            if len(self.checked)>100:
                raise ValueError('请将勾选的出口控制在 100 个以内')
            if self.sources and not self.selected():
                raise ValueError('当前筛选没有可测出口，请调整地区或查看节点列表')
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        n,limit,rounds = self.count.value(),self.limit.value(),self.rounds.value()
        each=self.each.isChecked()
        rate=self.entry_pane.rate.currentIndex()
        self.entry_pane.rates.clear()
        self.entry_pane.update_rows()
        self.fronts=set()
        p.options.update(gate_each=each,gate_regions=','.join(sorted(self.entry_pane.regions)),gate_n=n,gate_limit=limit,gate_rounds=rounds,gate_cc=','.join(sorted(countries)))
        if not p.save(True):
            self.status.setText(p.status.text())
            return
        self.result_only = self.only.isChecked()
        self.results.clear()
        self.active.clear()
        self.render()
        self.bar.setRange(0,0)
        self.busy(True)
        self.started = time.monotonic()
        self.tabs.setCurrentIndex(2)
        self.note.setText('可切回「VPN Gate 节点」查看来源。停止后保留已完成的记录。')
        rows,proxy = self.entries,p.options['proxy']
        chosen = self.selected() if self.sources else None
        only = self.result_only
        def emit(event,value):
            p.messages.put(('gate',(event,value)))
        def run():
            selected = chosen
            if selected is None:
                sources = gate.fetch_catalog(proxy,p.stop)
                emit('sources',sources)
                selected = route_checks.select_exits(sources,countries,limit,only,per_country=each)
            gate.run(rows,template,core,proxy,n,limit,rounds,countries,p.stop,emit,
                     selected=selected,progress=True,workers=3,preflight=3 if rate else 1,min_rate=(0,33,66,100)[rate])
        p.request('家宽优选',run)
        self.tick()

    def update_result(self,event,value):
        if event=='sources':
            self.parent().gate_sources = self.sources = value
            self.clear_checks()
            self.fetch.setText('刷新 VPN Gate 列表')
        elif event=='front':
            self.fronts.add(value)
        elif event=='front_done':
            addr,ok,attempts=value
            self.fronts.discard(addr)
            self.entry_pane.rates[addr]=f'{ok}/{attempts}'
            if not self.fronts:self.entry_pane.update_rows()
        elif event=='total':
            self.bar.setRange(0,value)
            self.bar.setValue(0)
        elif event=='stage':
            addr,ip,msg = value
            self.active[(addr,ip)] = msg
        elif event=='row':
            self.active.pop((value.entry,value.pair[-1]['server']),None)
            self.results.append(value)
            self.bar.setValue(len(self.results))
            if not self.pending_render.isActive():self.pending_render.start(80)
        self.tick()

    def render(self):
        self.last_render=time.monotonic()
        index=self.table.currentRow()
        previous=self.visible_rows[index] if 0<=index<len(self.visible_rows) else None
        rows = []
        seen = set()
        for r in sorted(self.results,key=lambda x:x.rank):
            key = r.pair[-1]['server']
            if self.unique.isChecked() and key in seen:continue
            seen.add(key)
            rows.append(r)
        self.visible_rows = rows[:200] if self.running else rows
        rows = self.visible_rows
        good=bool(gate_ports.eligible(self.results,self.result_only))
        for widget in (self.share,self.copy):widget.setEnabled(good and not self.running)
        self.count_label.setText(f'显示 {len(rows)} / {len(self.results)} 条')
        self.tabs.setTabText(2,f'优选结果  {len(self.results)}')
        self.table.clearSelection()
        self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            values = [r.entry,r.country+' / '+(r.actual_cc or '—'),r.pair[-1]['server'],r.ip or '—',r.kind,
                      f'{len(r.samples)}/{r.rounds}',r.median if r.samples else '—',
                      r.jitter if len(r.samples)>1 else '—',r.error or ('可用' if 5*len(r.samples)>=4*r.rounds else '成功率不足')]
            for j,v in enumerate(values):
                cell = QTableWidgetItem(str(v))
                cell.setToolTip('\n'.join(r.diagnostics) if j==8 else str(v))
                self.table.setItem(i,j,cell)
        for i,record in enumerate(rows):
            if record is previous:
                self.table.selectRow(i)
                break
        failures = Counter(r.error or '成功率不足' for r in self.results if r.error or len(r.samples)*5<4*r.rounds)
        self.stats.setText('    '.join(f'{why} {num} 组' for why,num in failures.most_common(3)) or '可用门槛为出口核验通过，且 HTTPS 成功率至少 80%。')

    def finish(self,error):
        self.started = None
        self.active.clear()
        self.fronts=set()
        self.pending_render.stop()
        self.entry_pane.update_rows()
        self.busy(False)
        usable = {r.ip for r in gate_ports.eligible(self.results,False)}
        home = {r.ip for r in gate_ports.eligible(self.results,True)}
        if not usable:self.unique.setChecked(False)
        self.render()
        if self.bar.maximum()==0:
            self.bar.setRange(0,1)
            self.bar.setValue(0)
        state = error or ('已停止' if self.parent().stop.is_set() else '优选完成')
        self.status.setText(f'{state}  ·  已测 {len(self.results)} 组  ·  可用出口 {len(usable)} 个  ·  其中家宽候选 {len(home)} 个')
        if not usable and self.results:self.tabs.setCurrentIndex(2)
        self.note.setText('可导出 YAML 到其他设备，或在「本地 SOCKS5」启动出口。' if usable else '暂无可用出口。双击失败行查看前置与握手诊断，也可切回 VPN Gate 更换出口。')
        if usable and not error and not self.parent().stop.is_set() and self.auto.isChecked() and not self.parent().gate_pool:
            self.activate()

    def export_portable(self):
        p = self.parent()
        if p.worker:
            return
        results = self.results
        if self.scope.currentIndex():
            selection = self.table.selectionModel().selectedRows()
            if not selection:
                self.note.setText('请先在表格中选中一条线路')
                return
            results = [self.visible_rows[selection[0].row()]]
        try:
            routes = portable_gate.choose(results,self.bundle_n.value(),self.result_only)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        core = p.mihomo_path()
        if not Path(core).is_file():
            self.note.setText('需要本机 Mihomo 检查配置，请先选择内核')
            return
        if QMessageBox.question(self,'导出跨设备配置',
                f'将导出 {len(routes)} 个出口。文件含明文节点凭据和证书，取得文件的人可使用这些线路。'
                '请仅传到可信设备。目标客户端必须支持 Mihomo OpenVPN 和 dialer-proxy。'
                '规则模式会把全部匹配流量交给所选出口。继续吗？',
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        path,_ = QFileDialog.getSaveFileName(self,'保存独立 Mihomo 配置','CF-Gate.yaml','Mihomo (*.yaml *.yml)')
        if not path:
            return
        self.busy(True)
        self.note.setText('正在用本机 Mihomo 检查配置…')
        p.request('导出跨设备配置',lambda:portable_gate.save(routes,core,path,p.stop))

    def export(self):
        selection = self.table.selectionModel().selectedRows()
        if not selection:
            self.note.setText('请先选中一条可用结果')
            return
        r = self.visible_rows[selection[0].row()]
        if r.error or len(r.samples)*5<4*r.rounds:
            self.note.setText('未通过出口核验或成功率不足 80%，无法导出')
            return
        if QMessageBox.question(self,'复制 Mihomo 配置','配置含模板凭据和证书，剪贴板可能被同步。确认复制？',
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            QApplication.clipboard().setText(json.dumps(gate.config(r.pair),indent=2))
            self.note.setText('已复制 Mihomo JSON 配置，使用本机端口 7890。请妥善处理剪贴板。')

    def reject(self):
        if self.parent().worker:
            self.parent().stop_task()
            self.note.setText('正在停止，请等当前请求结束再关闭。')
            return
        super().reject()
