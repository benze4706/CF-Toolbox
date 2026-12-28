"""CF Toolbox • Qt preview, shares the tested v1 engines."""
import csv
import json
import queue
import sqlite3
import re
import sys
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
from functools import lru_cache
from pathlib import Path
from string import Template
from PySide6.QtCore import Qt, QSignalBlocker, QTimer, QUrl, QRect, QAbstractTableModel, QModelIndex, QItemSelection, QItemSelectionModel
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut, QPainter, QColor, QPen, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,QWidget,QMainWindow,QVBoxLayout,QHBoxLayout,QLabel,QFrame,
    QPushButton,QTableView,QAbstractItemView,QHeaderView,QLineEdit,QComboBox,
    QSpinBox,QFileDialog,QMessageBox,QStackedWidget,QPlainTextEdit,QProgressBar,
    QButtonGroup,QMenu,QDialog,QSizePolicy
)
import gate, gate_dialog, mihomo_setup, selection_ui, route_checks
import catalog, core_setup, downloads, jobs, node_engine, node_formats, regions, unlock_checks
import settings as cfg
import workbench as wb
from tasks import launch, TaskStop

PAGES = ['工作台','优选测速','节点检测','历史记录','数据管理','设置']
AREAS = {'全球':'全球','亚洲':'亚洲','新加坡':'sg','香港':'hk','日本':'jp','韩国':'kr','台湾':'tw','美国':'us'}
CITIES = json.loads((wb.BASE/'colo-cities.json').read_text('utf8'))
ASSETS = Path(__file__).resolve().parent/'assets'
IP_COLS = ['IP 与端口','实测入口','城市','HTTPS ms']
SERVICE_MODES={
    '全部服务':list(node_engine.SERVICES),
    'AI 服务':list(node_engine.AI_SERVICES),
    '影音服务':list(node_engine.VIDEO_SERVICES),
    '仅出口':[],
}
PALETTES={
    False:dict(base='#f4f7fb',text='#193047',rail='#122c43',brand='#ffffff',muted='#688094',accent='#00796c',
        card='#ffffff',border='#dbe5ee',input='#ffffff',input_border='#cedbe7',hover='#e9f3fa',
        pressed='#dceaf4',row_hover='#eef6fb',
        primary='#00796c',primary_hover='#00685f',nav_text='#d5e4ed',nav_hover='#21425a',nav_active='#0a746d',
        primary_pressed='#005c53',
        disabled_text='#8393a3',disabled_bg='#edf2f6',table='#ffffff',alt='#f7fafc',sel_bg='#d1f3eb',sel_text='#004c49',
        header='#e8eff6',header_text='#435e75',progress='#dde9ef',progress_chunk='#008877'),
    True:dict(base='#0d1b2a',text='#e6eef6',rail='#07131f',brand='#f5fbff',muted='#9bb0c2',accent='#50d8c8',
        card='#132a3d',border='#29445a',input='#102536',input_border='#34546c',hover='#1b4059',
        pressed='#254b65',row_hover='#1b3b54',
        primary='#008f82',primary_hover='#00a396',nav_text='#c7dce9',nav_hover='#17374e',nav_active='#007f75',
        primary_pressed='#00766c',
        disabled_text='#6f889d',disabled_bg='#172a3b',table='#122638',alt='#183147',sel_bg='#0b5e59',sel_text='#efffff',
        header='#1d3b52',header_text='#bfd6e8',progress='#203b50',progress_chunk='#2bc4b5'),
}
STYLE_TEMPLATE=Template("""
QWidget {color:$text; font-size:14px; font-family:"Microsoft YaHei UI","Noto Sans CJK SC"; }
QWidget#base {background:$base;}
QFrame#rail {background:$rail;border-radius:0;}
QLabel#brand {color:$brand;font-weight:700;font-size:20px;}
QLabel#muted {color:$muted;font-size:13px;}
QLabel#title {font-size:25px;font-weight:700;}
QLabel#metric {font-size:26px;font-weight:700;color:$accent;}
QLabel#section {font-size:17px;font-weight:600;}
QLabel#caption {color:$nav_text;font-size:13px;}
QFrame#card {background:$card;border:1px solid $border;border-radius:12px;}
QPushButton,QComboBox,QLineEdit,QSpinBox,QPlainTextEdit {background:$input;color:$text;border:1px solid $input_border;border-radius:7px;padding:7px 12px;min-height:20px;}
QSpinBox {padding:7px 30px 7px 10px;}
QPushButton:hover {background:$hover;}
QPushButton:pressed {background:$pressed;}
QPushButton:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPlainTextEdit:focus {border-color:$accent;}
QPushButton#nav {text-align:left;background:transparent;border:0;color:$nav_text;padding:12px 15px;font-weight:500;}
QPushButton#nav:hover {background:$nav_hover;}
QPushButton#nav:checked {background:$nav_active;color:white;font-weight:600;}
QPushButton:disabled {color:$disabled_text;background:$disabled_bg;border-color:$border;}
QPushButton#primary {color:white;background:$primary;border-color:$primary;font-weight:600;}
QPushButton#primary:hover {background:$primary_hover;}
QPushButton#primary:pressed {background:$primary_pressed;}
QPushButton#primary:disabled {color:$disabled_text;background:$disabled_bg;border-color:$border;}
QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled,QPlainTextEdit:disabled {color:$disabled_text;background:$disabled_bg;border-color:$border;}
QSpinBox::up-button {subcontrol-origin:border;subcontrol-position:top right;width:26px;margin:1px 1px 0 0;border:0;border-left:1px solid $input_border;border-top-right-radius:6px;background:transparent;}
QSpinBox::down-button {subcontrol-origin:border;subcontrol-position:bottom right;width:26px;margin:0 1px 1px 0;border:0;border-left:1px solid $input_border;border-bottom-right-radius:6px;background:transparent;}
QSpinBox::up-button:hover,QSpinBox::down-button:hover {background:$hover;}
QSpinBox::up-button:pressed,QSpinBox::down-button:pressed {background:$pressed;}
QSpinBox::up-arrow {image:url("$chevron_up");width:12px;height:12px;}
QSpinBox::down-arrow {image:url("$chevron_down");width:12px;height:12px;}
QTableView {border:1px solid $border;border-radius:9px;background:$table;alternate-background-color:$alt;selection-background-color:$sel_bg;selection-color:$sel_text;}
QTableView::item {padding:0px 8px;}
QTableView::item:hover {background:$row_hover;}
QTableView::item:selected {background:$sel_bg;color:$sel_text;}
QHeaderView::section {background:$header;border:0;border-bottom:1px solid $border;padding:10px 12px;text-align:left;color:$header_text;font-weight:600;}
QProgressBar {background:$progress;border:0;border-radius:2px;}
QProgressBar::chunk {background:$progress_chunk;border-radius:2px;}
QMenu {background:$card;color:$text;padding:5px;}
QMenu::item:selected {background:$sel_bg;color:$sel_text;}
QComboBox::drop-down {border:0;width:28px;}
QComboBox::down-arrow {image:url("$chevron_down");width:14px;height:14px;}
QComboBox QAbstractItemView {background:$table;color:$text;selection-background-color:$sel_bg;selection-color:$sel_text;}
QScrollBar:vertical {background:transparent;width:10px;margin:2px;}
QScrollBar::handle:vertical {background:$input_border;border-radius:4px;min-height:28px;margin:0px 2px;}
QScrollBar::handle:vertical:hover {background:$muted;}
QScrollBar:horizontal {background:transparent;height:10px;margin:2px;}
QScrollBar::handle:horizontal {background:$input_border;border-radius:4px;min-width:28px;margin:2px 0px;}
QScrollBar::handle:horizontal:hover {background:$muted;}
QScrollBar::add-line,QScrollBar::sub-line {width:0px;height:0px;background:transparent;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QToolTip {background:$card;color:$text;border:1px solid $border;}
""")


def style(dark=False):
    values=dict(PALETTES[bool(dark)])
    variant='dark' if dark else 'light'
    values['chevron_down']=(ASSETS/f'chevron-down-{variant}.png').as_posix()
    values['chevron_up']=(ASSETS/f'chevron-up-{variant}.png').as_posix()
    return STYLE_TEMPLATE.substitute(values)

def label(s, name=''):
    w=QLabel(str(s))
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w

def button(s, fn, style=''):
    w=QPushButton(s)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda checked=False: fn())
    return w

def row(parent,*widgets):
    b=QHBoxLayout()
    b.setSpacing(9)
    parent.addLayout(b)
    for w in widgets:
        if w is None:b.addStretch()
        else:b.addWidget(w)
    return b

def combo(values):
    c=QComboBox()
    c.addItems(list(values))
    c.setCursor(Qt.PointingHandCursor)
    return c

def spin(lo,hi,val,width=106):
    w=QSpinBox()
    w.setRange(lo,hi)
    w.setValue(val)
    w.setFixedWidth(width)
    w.setAlignment(Qt.AlignCenter)
    return w

def card(box):
    frame=QFrame()
    frame.setObjectName('card')
    layout=QVBoxLayout(frame)
    layout.setContentsMargins(19,15,19,15)
    layout.setSpacing(8)
    box.addWidget(frame)
    return layout

TABLE_WORKERS=ThreadPoolExecutor(max_workers=2,thread_name_prefix='table')
ASYNC_ROWS=5000


def prepare_rows(rows,order,title,predicate):
    """Worker-side sorting/filtering. Never access Qt widgets here."""
    result=list(filter(predicate,rows)) if predicate else list(rows)
    if not order:return result
    i,descending=order
    def key(r):
        value=r[i]
        return (0,value) if isinstance(value,(float,int)) else (1,str(value))
    if title=='评分' or title.endswith(' ms'):
        def numeric(r):
            match=re.fullmatch(r'(\d+(?:\.\d+)?)(?: 分 · .+)?',str(r[i]))
            if match:return float(match[1])
            return float('-inf' if descending else 'inf')
        result.sort(key=numeric,reverse=descending)
    else:
        result.sort(key=key,reverse=descending)
    return result


class Data(QAbstractTableModel):
    def __init__(self,headers):
        super().__init__()
        self.headers=headers
        self.rows=[]
        self.order=None
        self.source=[]
        self.predicate=None
        self.done=None
        self.future=None
        self.pending=False
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.process_table)

    def columnCount(self,parent=QModelIndex()):return len(self.headers)
    def rowCount(self,parent=QModelIndex()):return len(self.rows)
    def headerData(self,i,orientation,role):
        if orientation==Qt.Horizontal:
            if role==Qt.DisplayRole:return self.headers[i]
            if role==Qt.TextAlignmentRole:return int(Qt.AlignLeft|Qt.AlignVCenter)

    def data(self,index,role):
        if not index.isValid():return None
        if role in (Qt.DisplayRole,Qt.ToolTipRole):
            return str(self.rows[index.row()][index.column()])
        if role==Qt.TextAlignmentRole:return int(Qt.AlignLeft|Qt.AlignVCenter)

    def publish(self,rows,preserve=False):
        table=self.parent()
        selected={id(r) for r in table.chosen()} if preserve and table else set()
        self.beginResetModel()
        self.rows=rows
        self.endResetModel()
        if selected:
            selection=QItemSelection()
            for i,row in enumerate(rows):
                if id(row) in selected:
                    selection.select(self.index(i,0),self.index(i,len(self.headers)-1))
            table.selectionModel().select(selection,QItemSelectionModel.Select)

    def replace(self,rows,predicate=None,done=None,preserve=False):
        self.source=list(rows)
        self.predicate=predicate
        self.done=done
        self.preserve=preserve
        self.timer.stop()
        if self.future is not None:
            self.future.cancel()
            self.future=None
        title=self.headers[self.order[0]] if self.order else ''
        self.args=(self.source,self.order,title,predicate)
        self.pending=len(self.source)>=ASYNC_ROWS and bool(self.order or predicate)
        if self.pending:
            if not preserve:self.publish([])
            self.timer.start(75 if predicate and not preserve else 0)
        else:
            self.publish(prepare_rows(*self.args),preserve)
            if done:done(self.rows)

    def process_table(self):
        if not self.pending:return
        if self.future is None:
            self.future=TABLE_WORKERS.submit(prepare_rows,*self.args)
        if not self.future.done():
            self.timer.start(15)
            return
        future,self.future=self.future,None
        self.pending=False
        try:rows=future.result()
        except Exception:
            self.publish([])
            if self.parent():self.parent().set_empty('列表处理失败','请清空筛选条件后重试。')
            return
        self.publish(rows,self.preserve)
        if self.done:self.done(rows)

    def sort(self,i,order):
        self.order=(i,order==Qt.DescendingOrder) if i>=0 else None
        self.replace(self.source,self.predicate,self.done,preserve=True)


class FilterHeader(QHeaderView):
    def __init__(self,orientation,parent=None,filter_column=-1,on_filter=None):
        super().__init__(orientation,parent)
        self.filter_column=filter_column
        self.on_filter=on_filter
        self.setSectionsClickable(True)

    def mousePressEvent(self,event):
        if self.filter_column>=0 and event.button()==Qt.LeftButton:
            point=event.position().toPoint()
            if self.logicalIndexAt(point)==self.filter_column:
                if self.on_filter:self.on_filter(self.mapToGlobal(point))
                event.accept()
                return
        super().mousePressEvent(event)


class Grid(QTableView):
    def __init__(self,headers,filter_column=None,on_filter=None):
        super().__init__()
        if filter_column is not None:
            self.setHorizontalHeader(FilterHeader(Qt.Horizontal,self,filter_column,on_filter))
        self.items=Data(headers)
        self.items.setParent(self)
        self.setModel(self.items)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(38)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.horizontalHeader().setMinimumSectionSize(90)
        self.horizontalHeader().setSortIndicator(-1,Qt.AscendingOrder)
        self.setSortingEnabled(True)
        self.open_handler=None
        self.doubleClicked.connect(self.activate)
        QShortcut(QKeySequence.Copy,self,activated=self.copy).setContext(Qt.WidgetShortcut)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.empty_title='暂无数据'
        self.empty_hint=''
        self.empty_title_color=QColor('#4f6c82')
        self.empty_hint_color=QColor('#7b91a4')

    def set_empty(self,title,hint=''):
        self.empty_title=str(title)
        self.empty_hint=str(hint)
        self.viewport().update()

    def activate(self,index):
        if self.open_handler is not None:
            self.open_handler()
        else:
            self.copy()

    def set_empty_colors(self,title,hint):
        self.empty_title_color=QColor(title)
        self.empty_hint_color=QColor(hint)
        self.viewport().update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.items.rowCount():
            return
        rect=self.viewport().rect()
        if rect.width()<180 or rect.height()<140:
            return
        painter=QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing,True)
        painter.setRenderHint(QPainter.TextAntialiasing,True)
        cx=rect.center().x(); cy=max(82,rect.center().y()-48)
        fill=QColor(self.empty_title_color); fill.setAlpha(20)
        painter.setPen(Qt.NoPen); painter.setBrush(fill)
        painter.drawEllipse(cx-25,cy-25,50,50)
        pen=QPen(self.empty_hint_color); pen.setWidth(2); pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        for offset,length in ((-8,13),(0,18),(8,11)):
            painter.drawLine(cx-9,cy+offset,cx-9+length,cy+offset)
        title_font=QFont(self.font()); title_font.setPointSize(13); title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font); painter.setPen(self.empty_title_color)
        painter.drawText(QRect(24,cy+36,rect.width()-48,28),Qt.AlignHCenter|Qt.AlignVCenter,self.empty_title)
        if self.empty_hint:
            hint_font=QFont(self.font()); hint_font.setPointSize(10)
            painter.setFont(hint_font); painter.setPen(self.empty_hint_color)
            painter.drawText(QRect(38,cy+70,rect.width()-76,56),Qt.AlignHCenter|Qt.AlignTop|Qt.TextWordWrap,self.empty_hint)
        painter.end()

    def chosen(self):
        return [self.items.rows[i.row()] for i in self.selectionModel().selectedRows()]

    def copy(self):
        if self.chosen():
            QApplication.clipboard().setText('\n'.join(str(r[0]) for r in self.chosen()))

    def menu(self,pos):
        m=QMenu(self)
        m.addAction('复制首列',self.copy)
        m.addAction('全选',self.selectAll)
        if hasattr(self,'gate_action'):
            m.addSeparator()
            if self.chosen():m.addAction('选中行 → 家宽优选',self.gate_action)
            def filtered():
                self.clearSelection()
                self.gate_action()
            m.addAction('当前筛选 → 家宽优选',filtered)
            idx=self.indexAt(pos)
            if idx.isValid():
                code=self.items.rows[idx.row()][1]
                if re.fullmatch('[A-Z]{3}',str(code)):
                    m.addAction(f'家宽优选时排除 {code}',lambda:self.gate_action(code))
        m.exec(self.viewport().mapToGlobal(pos))

    def show_rows(self,rows,predicate=None,done=None,preserve=False):
        self.items.replace(rows,predicate,done,preserve)
        self.viewport().update()


class SourceDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('base')
        self.setStyleSheet(parent.styleSheet())
        self.setWindowTitle('导入 URL 源')
        self.resize(650,430)
        box=QVBoxLayout(self)
        box.setContentsMargins(22,20,22,20)
        box.setSpacing(12)
        self.groups={**AREAS,'移动':'移动'}
        self.group=combo(self.groups)
        self.group.setCurrentText(parent.area.currentText())
        row(box,label('来源分组'),self.group,None,button('从 TXT 读取…',self.read_file))
        note=label('每行一个公开的 HTTP(S) 地址，内容应为 IP 列表。请勿输入私密订阅、凭据或查询参数。','muted')
        note.setWordWrap(True)
        box.addWidget(note)
        self.urls=QPlainTextEdit()
        self.urls.setPlaceholderText('https://example.org/ips.txt')
        box.addWidget(self.urls,1)
        box.addWidget(label('新增来源默认启用，重复地址保留原设置。保存后到「优选测速」点「仅拉取」。','muted'))
        self.feedback=label('','muted')
        self.feedback.setWordWrap(True)
        box.addWidget(self.feedback)
        row(box,None,button('取消',self.reject),button('保存来源',self.submit,'primary'))

    def read_file(self):
        path=QFileDialog.getOpenFileName(self,'读取 URL 列表','','UTF-8 文本 (*.txt);;所有文件 (*)')[0]
        if not path:return
        try:
            with open(path,'rb') as f:data=f.read(2_000_001)
            if len(data)>2_000_000:
                return self.feedback.setText('文件过大，请拆分为 2 MB 以内的文本。')
            self.urls.appendPlainText(data.decode('utf-8-sig'))
            self.feedback.clear()
        except (OSError,UnicodeError):
            self.feedback.setText('无法读取文件，请使用 UTF-8 文本。')

    def submit(self):
        owner=self.parent()
        try:
            new,added,duplicates=catalog.import_urls(self.urls.toPlainText(),self.groups[self.group.currentText()],owner.sources)
            if added:cfg.save(cfg.CONFIG,new)
        except ValueError as exc:
            return self.feedback.setText(str(exc))
        except OSError:
            return self.feedback.setText('保存失败，请检查数据目录的写入权限。')
        owner.sources=new
        self.summary=f'新增 {added} 个来源，跳过重复 {duplicates} 个。请到优选测速点「仅拉取」。'
        self.accept()


class SpeedSettingsDialog(QDialog):
    def __init__(self,parent,timeout=4,attempts=2):
        super().__init__(parent)
        self.setObjectName('base')
        if parent is not None:self.setStyleSheet(parent.styleSheet())
        self.setWindowTitle('优选测速设置')
        self.setModal(True)
        self.setMinimumWidth(540)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(14)
        layout.addWidget(label('优选测速设置','section'))
        info=label('测法：对每个入口执行 HTTPS 握手并请求测试域名的 /cdn-cgi/trace，按响应中的 colo 判定实测入口，再按目标地区筛选。','muted')
        info.setWordWrap(True)
        layout.addWidget(info)
        self.timeout=spin(1,20,timeout,112)
        self.timeout.setToolTip('单次 HTTPS 连接与响应读取的超时时间，1 到 20 秒。')
        self.attempts=spin(1,5,attempts,112)
        self.attempts.setToolTip('每个入口独立测试的次数，1 到 5 次，最终取平均值。')
        row(layout,label('单次超时（秒）'),self.timeout,label('每入口测几次'),self.attempts,None)
        hint=label('多次结果中只要实测 COLO 不一致，该入口就记为失败；此测法只验证入口响应和耗时，不验证代理节点、出口 IP 或服务解锁。','muted')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row(layout,None,button('取消',self.reject),button('保存设置',self.accept,'primary'))

    def values(self):
        return self.timeout.value(),self.attempts.value()


class SampleSettingsDialog(QDialog):
    def __init__(self,parent,count=500,version=4,port=443):
        super().__init__(parent)
        self.setObjectName('base')
        if parent is not None:self.setStyleSheet(parent.styleSheet())
        self.setWindowTitle('官方 IP 抽样')
        self.setModal(True)
        self.setMinimumWidth(540)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(14)
        layout.addWidget(label('官方 IP 抽样设置','section'))
        info=label('从 Cloudflare 官方 IPv4 / IPv6 号段随机抽取候选 IP。抽样只生成并保存候选，不会自动测速。','muted')
        info.setWordWrap(True)
        layout.addWidget(info)
        self.version=combo(['IPv4','IPv6'])
        self.version.setCurrentIndex(1 if int(version)==6 else 0)
        self.version.setToolTip('选择 Cloudflare 官方 IPv4 或 IPv6 号段。')
        self.count=spin(1,100000,count,120)
        self.count.setToolTip('本次要随机抽取的 IP 数量，最多 100000 个。')
        self.port=spin(1,65535,port,120)
        self.port.setToolTip('为每个抽样 IP 附加的端口，HTTPS 通常为 443。')
        row(layout,label('IP 协议'),self.version,label('抽样数量'),self.count,label('端口'),self.port,None)
        hint=label('相同 IP 的不同端口会分别保留。抽样完成后可点击「一键优选」复用候选进行测速。','muted')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row(layout,None,button('取消',self.reject),button('开始抽样',self.accept,'primary'))

    def values(self):
        return self.count.value(),4+2*self.version.currentIndex(),self.port.value()


class NodeNamingDialog(QDialog):
    SAMPLE=dict(name='香港节点',colo='HKG',country='HK',https='360',ms='813',
                entry='43.174.195.1:443',exit='104.28.156.209')

    def __init__(self,parent,template):
        super().__init__(parent)
        self.setObjectName('base')
        if parent is not None:self.setStyleSheet(parent.styleSheet())
        self.setWindowTitle('节点命名规则')
        self.setModal(True)
        self.setMinimumWidth(640)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(12)
        layout.addWidget(label('复制到 v2rayN 时的节点名称','section'))
        info=label('只修改节点显示名称，保留协议、地址、端口、认证信息和传输参数。','muted')
        info.setWordWrap(True)
        layout.addWidget(info)
        preset_values=[item[1] for item in node_formats.NAME_PRESETS]
        self.preset=combo([item[0] for item in node_formats.NAME_PRESETS]+['自定义'])
        match=next((index for index,value in enumerate(preset_values) if value==template),len(preset_values))
        self.preset.setCurrentIndex(match)
        self.template=QLineEdit(template)
        self.template.setPlaceholderText(node_formats.DEFAULT_NAME_TEMPLATE)
        self.template.setMaxLength(160)
        row(layout,label('预设'),self.preset)
        row(layout,label('命名模板'),self.template)
        layout.addWidget(label('预览','muted'))
        self.preview=label('','section')
        self.preview.setWordWrap(True)
        layout.addWidget(self.preview)
        self.error=label('','muted')
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        variables=label('可用变量：{name} 原名（最多24字） · {seq} 两位序号 · {colo} 入口 COLO · '
                        '{country} 出口地区 · {https} 入口 HTTPS 耗时 · {ms} 出口查询耗时 · '
                        '{entry} 入口 · {exit} 出口 IP','muted')
        variables.setWordWrap(True)
        layout.addWidget(variables)
        self.save_button=button('保存规则',self.accept,'primary')
        row(layout,None,button('恢复默认',self.reset_default),button('取消',self.reject),self.save_button)
        self.preset.currentIndexChanged.connect(self.preset_changed)
        self.template.textChanged.connect(self.template_changed)
        self.refresh_preview()

    def reset_default(self):
        self.preset.setCurrentIndex(0)

    def preset_changed(self,index):
        presets=node_formats.NAME_PRESETS
        if 0<=index<len(presets):
            self.template.setText(presets[index][1])

    def template_changed(self,*_):
        presets=node_formats.NAME_PRESETS
        index=self.preset.currentIndex()
        if index<len(presets) and self.template.text()!=presets[index][1]:
            self.preset.blockSignals(True)
            self.preset.setCurrentIndex(len(presets))
            self.preset.blockSignals(False)
        self.refresh_preview()

    def refresh_preview(self):
        try:
            name=node_formats.format_name(self.template.text(),self.SAMPLE,1)
        except ValueError as exc:
            self.preview.setText('—')
            self.error.setText('模板不可用：'+str(exc))
            self.save_button.setEnabled(False)
        else:
            self.preview.setText(name)
            self.error.setText('名称中的序号按本次复制的成功节点从 01 开始；重名时会自动追加序号。')
            self.save_button.setEnabled(True)

    def values(self):
        return self.template.text().strip()


def node_statuses(raw):
    try:
        parsed=json.loads(raw) if isinstance(raw,str) else raw
    except ValueError:
        return None
    if (isinstance(parsed,list) and len(parsed)==len(unlock_checks.SERVICE_ORDER)
            and all(isinstance(value,str) and value.strip() for value in parsed)):
        return parsed
    return None


@lru_cache(maxsize=4096)
def node_scores(statuses):
    result=unlock_checks.score_breakdown(statuses,unlock_checks.SERVICE_ORDER)
    return result['score'],result['ai'],result['video']


def meets_minimums(record,limits):
    if record[6]!='成功' or len(record)<10:return False
    statuses=node_statuses(record[9])
    if statuses is None:return False
    scores=node_scores(tuple(statuses))
    return all(low<0 or value is not None and value>=low for value,low in zip(scores,limits))


class NodeDetailDialog(QDialog):
    def __init__(self,parent,record,selected=None):
        super().__init__(parent)
        self.setObjectName('base')
        if parent is not None:self.setStyleSheet(parent.styleSheet())
        self.setWindowTitle('节点详情与可用性评分')
        self.setModal(True)
        self.resize(760,520)
        self.setMinimumSize(640,420)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(12)
        header=row(layout,label('节点详情与可用性评分','section'),None,label(str(record[7] or '—'),'metric'))
        info=label(f'{record[0]}  ·  入口 COLO {record[1]}  ·  入口 HTTPS {record[2]} ms  ·  出口 {record[3]} ({record[4]})  ·  查询 {record[5]} ms','muted')
        info.setWordWrap(True)
        layout.addWidget(info)
        statuses=node_statuses(record[9]) if len(record)>9 else None
        self.statuses=statuses
        self.breakdown=None
        self.table=None
        if statuses is not None:
            if not selected:
                selected=[name for name,status in zip(unlock_checks.SERVICE_ORDER,statuses) if status!='未测']
            breakdown=unlock_checks.score_breakdown(statuses,selected)
            self.breakdown=breakdown
            ai='—' if breakdown['ai'] is None else f'{breakdown["ai"]} 分'
            video='—' if breakdown['video'] is None else f'{breakdown["video"]} 分'
            summary=label(f'AI 评分：{ai}  ·  影音评分：{video}  ·  已评分 {breakdown["measured"]}/{breakdown["expected"]} 个平台','section')
            layout.addWidget(summary)
            table=Grid(['平台','状态','分值','判定依据'])
            header_view=table.horizontalHeader()
            header_view.setSectionResizeMode(0,QHeaderView.ResizeToContents)
            header_view.setSectionResizeMode(1,QHeaderView.Stretch)
            header_view.setSectionResizeMode(2,QHeaderView.ResizeToContents)
            header_view.setSectionResizeMode(3,QHeaderView.Stretch)
            table.setSortingEnabled(False)
            table.set_empty('没有可评分的平台','本次选择仅包含出口查询，或所选平台均未执行检测。')
            table.show_rows((f'{item["category"]} · {item["name"]}',item['status'],item['points'],item['reason']) for item in breakdown['items'] + [dict(category='其他',name=k,status=s,points='—',reason=unlock_checks.status_reason(s)) for k,s in zip(unlock_checks.SERVICE_ORDER,statuses) if k in unlock_checks.OTHER_SERVICES and s!='未测'])
            self.table=table
            layout.addWidget(table,1)
        else:
            notice=label(record[8] or '该记录没有结构化平台状态。','muted')
            notice.setWordWrap(True)
            layout.addWidget(notice)
        note=label('评分规则：可用 100 · 推断可用 80 · 仅原创/仅部分 60 · 可达 50 · 未确认 35 · 受限/不可用/失败 0；未测不计入平均。评分只表示本次探测的相对可用性，不代表账号、订阅或实际播放保证。','muted')
        note.setWordWrap(True)
        layout.addWidget(note)
        row(layout,None,button('关闭',self.accept,'primary'))

def iprows(records):
    return [(a,c,cfg.CITIES.get(c,CITIES.get(c,'未知')),ms) for a,c,ms in records]

def candidate_rows(batch):
    return [(a,'、'.join(sorted(groups)),'候选') for a,groups in batch.tags.items()]


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        icon=QIcon(str(ASSETS/'app-icon.png'))
        if not icon.isNull():
            self.setWindowIcon(icon)
            QApplication.setWindowIcon(icon)
        self.root,self.portable=wb.init_data()
        self.db=wb.Archive(self.root)
        self.options,option_notes=cfg.load_safe(cfg.PREFS,cfg.DEFAULT)
        self.sources,source_notes=cfg.load_sources_safe()
        self.config_warnings=option_notes+source_notes
        if self.db.recovered:
            self.config_warnings.append(f'历史数据库损坏，已隔离并新建；原文件已保留为 {self.db.recovered}')
        self.batch=jobs.Batch()
        self.messages=queue.Queue()
        self.stop=TaskStop()
        self.worker=None
        self.task_controls=[]
        self.gate_pool=None
        self.node_positions=None
        self.node_rows={}
        self.live={}
        self.live_names={}
        self.setWindowTitle('CF Toolbox  ·  '+wb.VERSION)
        self.resize(1170,760)
        self.setMinimumSize(970,610)
        self.apply_theme()
        widget=QWidget()
        widget.setObjectName('base')
        self.setCentralWidget(widget)
        layout=QHBoxLayout(widget)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        rail=QFrame()
        rail.setObjectName('rail')
        rail.setFixedWidth(188)
        layout.addWidget(rail)
        nav=QVBoxLayout(rail)
        nav.setContentsMargins(14,26,14,22)
        nav.addWidget(label('  CF Toolbox','brand'))
        nav.addWidget(label('   v'+wb.VERSION,'caption'))
        nav.addSpacing(30)
        self.group=QButtonGroup(self)
        for i,title in enumerate(PAGES):
            b=button(f'{i+1:02}    {title}',lambda j=i:self.goto(j),'nav')
            nav.addWidget(b)
            self.group.addButton(b,i)
            b.setCheckable(True)
        nav.addStretch()
        footer=label('本地运行 · 本地保存','caption')
        footer.setWordWrap(True)
        nav.addWidget(footer)
        body=QVBoxLayout()
        body.setContentsMargins(26,20,26,14)
        body.setSpacing(14)
        layout.addLayout(body,1)
        self.title=label('','title')
        self.network=QLineEdit(self.options.get('network') or '默认网络')
        self.network.setMaximumWidth(160)
        self.network.setMaxLength(60)
        self.network.setPlaceholderText('例如：家里宽带')
        self.network.setToolTip('按回车切换网络档案；各档案独立保存测速历史。')
        self.network.editingFinished.connect(self.switch)
        row(body,self.title,None,label('网络档案','muted'),self.network,self.task_button('检查更新',self.update_check))
        self.stack=QStackedWidget()
        body.addWidget(self.stack,1)
        self.status=label('就绪 · 本地数据','muted')
        self.status.setWordWrap(True)
        self.pause=button('暂停',self.toggle_pause)
        self.pause.setToolTip('等待在途请求或当前节点批次完成，再暂停分派。关闭程序后不能续测。')
        self.pause.hide()
        self.cancel=button('停止任务',self.stop_task)
        self.cancel.setEnabled(False)
        self.cancel.setToolTip('停止当前正在运行的任务')
        self.cancel.setVisible(False)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setVisible(False)
        body.addWidget(self.progress)
        row(body,self.status,self.pause,self.cancel).setStretch(0,1)
        for setup in (self.home,self.speed,self.nodes,self.history,self.manage,self.preferences):
            page=QWidget()
            box=QVBoxLayout(page)
            box.setContentsMargins(0,0,0,0)
            box.setSpacing(13)
            self.stack.addWidget(page)
            setup(box)
        self.task_controls.extend((self.network,self.host,self.area,self.workers,self.count,self.version,
                                   self.port,self.node_mode,self.service,self.proxy,self.core,self.channel))
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(75)
        self.active=''
        self.switch()
        self.goto(0)
        self.apply_theme()
        if self.config_warnings:
            self.say('配置异常已恢复：'+self.config_warnings[0])

    def apply_theme(self):
        dark=bool(self.options.get('dark_mode'))
        self.setStyleSheet(style(dark))
        title='#c1d3e2' if dark else '#4f6c82'
        hint='#8ca6ba' if dark else '#7b91a4'
        for grid in self.findChildren(Grid):
            grid.set_empty_colors(title,hint)

    def goto(self,i):
        self.group.button(i).setChecked(True)
        self.title.setText(PAGES[i])
        self.stack.setCurrentIndex(i)
        if i==0:self.describe()
        if i==2 and not self.worker and not self.node_mode.currentIndex() and not self.node_rows and self.results.items.rows:
            self.preview()

    def home(self,box):
        hero=card(box)
        row(hero,label('当前网络概览','section'),None,button('前往优选测速',lambda:self.goto(1),'primary'))
        self.summary=label('','muted')
        self.summary.setWordWrap(True)
        hero.addWidget(self.summary)
        metrics=row(box)
        self.metrics=[]
        for s in ('候选端点','可用入口','最低 HTTPS','本网络历史'):
            tile=card(metrics)
            tile.addWidget(label(s,'muted'))
            value=label('—','metric')
            tile.addWidget(value)
            self.metrics.append(value)
        row(box,label('最近一次测速 · 前 10 名','section'),None,self.task_button('复测前十',self.top_test))
        self.top=Grid(IP_COLS)
        self.top.set_empty('还没有优选结果','完成一次拉取和测速后，前 10 个入口会显示在这里。')
        box.addWidget(self.top,1)
        row(box,label('按 HTTPS 耗时排序，切换网络档案可分别查看历史。','muted'),None,self.task_button('导入旧版记录',self.migrate))

    def speed(self,box):
        self.host=QLineEdit(self.options['host'])
        self.host.setMinimumWidth(190)
        self.host.setPlaceholderText('输入实际测试域名')
        self.host.setToolTip('测速时作为 HTTPS Host / SNI，只填写域名。')
        self.area=combo(AREAS)
        self.area.setCurrentText(next((k for k,v in AREAS.items() if v==self.options['region']),'亚洲'))
        self.area.setToolTip('按实测入口地区筛选测速结果。')
        self.workers=spin(1,100,int(self.options.get('workers',50)),88)
        self.workers.setToolTip('并发测速数，允许 1 到 100。')
        form=card(box)
        row(form,label('测试域名'),self.host,label('目标地区'),self.area,label('并发'),self.workers,None,
            self.task_button('仅拉取',lambda:self.start('拉取')),self.task_button('一键优选',lambda:self.start('一键优选'),'primary'))
        self.count=spin(1,100000,int(self.options.get('sample_count',500)),112)
        self.count.setToolTip('官方抽样生成的候选数量。')
        self.version=combo(['IPv4','IPv6'])
        self.version.setCurrentIndex(1 if self.options.get('sample_version')==6 else 0)
        self.version.setToolTip('选择 IPv4 或 IPv6 官方号段。')
        self.port=spin(1,65535,int(self.options.get('sample_port',443)),112)
        self.port.setToolTip('抽样候选使用的端口，HTTPS 通常为 443。')
        row(form,label('协议'),self.version,label('抽样数量'),self.count,label('端口'),self.port,
            self.task_button('官方抽样…',self.sample_settings),self.task_button('测速设置…',self.speed_settings),
            None,self.task_button('导入 IP',self.import_ips),button('查看候选',lambda:self.goto(4)))
        self.method_hint=label('','muted')
        self.method_hint.setWordWrap(True)
        self.method_hint.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        form.addWidget(self.method_hint)
        self.host.textChanged.connect(self.update_method_hint)
        self.workers.valueChanged.connect(self.update_method_hint)
        self.update_method_hint()
        self.search=QLineEdit()
        self.search.setPlaceholderText('搜索 IP、COLO 或城市')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.result_count=label('','muted')
        self.transfer_button=self.task_button('带入节点检测',self.preview,'primary')
        row(box,self.search,self.result_count,None,button('导出 CSV',self.export),self.task_button('复测选中',self.retest),self.transfer_button,self.task_button('家宽优选',self.open_gate))
        self.results=Grid(IP_COLS)
        self.results.gate_action=self.open_gate
        self.results.selectionModel().selectionChanged.connect(self.transfer_caption)
        self.results.items.modelReset.connect(self.transfer_caption)
        self.results.set_empty('还没有测速结果','点击「仅拉取」获取候选，再点「一键优选」开始测速。')
        box.addWidget(self.results,1)

    def nodes(self,box):
        self.node_mode=combo(['主表入口 + 模板','独立节点'])
        self.service=combo(SERVICE_MODES)
        self.service.setToolTip('默认检测出口及全部 AI、影音平台；也可只选 AI、影音或仅出口。')
        row(box,self.node_mode,self.task_button('刷新入口',self.preview),self.service,None,self.task_button('导入节点文件',self.node_file),self.task_button('开始检测',self.run_nodes,'primary'))
        self.engine=combo(['自动','Mihomo','Xray'])
        self.engine.setCurrentText(self.options['engine'])
        self.mihomo=QLineEdit(self.options['mihomo'])
        self.mihomo.setPlaceholderText('留空使用内置 Mihomo，或选择外部路径')
        self.task_controls.extend((self.engine,self.mihomo))
        row(box,label('内核'),self.engine,self.mihomo,self.task_button('浏览',self.choose_mihomo),
            self.task_button('内核更新',self.check_mihomo),self.task_button('家宽优选',self.open_gate,'primary'))
        self.input=QPlainTextEdit()
        self.input.setPlaceholderText('粘贴一条 VLESS / VMess / Trojan 模板，或选择独立节点后每行粘贴一条链接')
        self.input.setMaximumHeight(84)
        box.addWidget(self.input)
        self.node_mode.currentIndexChanged.connect(self.mode_changed)
        self.exit_filter=QLineEdit()
        self.exit_filter.setPlaceholderText('按入口、出口地区或状态筛选')
        self.exit_filter.setClearButtonEnabled(True)
        self.exit_filter.textChanged.connect(self.refresh_nodes)
        self.node_detail_button=button('查看详情',self.node_details)
        self.node_detail_button.setEnabled(False)
        self.copy_action=button('复制筛选内成功节点',self.copy_nodes)
        row(box,self.exit_filter,None,self.node_detail_button,self.task_button('命名规则…',self.node_naming),
            button('清空输入',self.input.clear),self.copy_action)
        self.status_filter='全部'
        self.score_limits=[]
        self.platforms=set()
        self.require_all=True
        self.evidence=1
        self.choose_platforms=button('筛选平台 · 不限',self.platform_dialog)
        controls=[label('最低分')]
        for title in ('综合','AI','影音'):
            field=spin(-1,100,-1,104)
            field.setStyleSheet('QSpinBox {padding: 7px 4px;}')
            field.setSpecialValueText('不限')
            field.setAccessibleName(title+'最低分')
            field.setToolTip('含所填分数。未评分的节点不参与该项筛选，多项条件需同时满足。')
            field.valueChanged.connect(self.refresh_nodes)
            self.score_limits.append(field)
            controls.extend([label(title),field])
        self.node_count=label('','muted')
        self.advanced=QWidget()
        area=QVBoxLayout(self.advanced)
        area.setContentsMargins(0,0,0,0)
        row(area,*controls,None)
        self.advanced.hide()
        self.platform_hint=label('仅筛选已检测的结果','muted')
        row(box,self.choose_platforms,self.platform_hint,None,self.node_count,button('最低分选项',lambda:self.advanced.setVisible(not self.advanced.isVisible())),button('重置筛选',self.clear_node_filters))
        box.addWidget(self.advanced)
        self.nodes_table=Grid(['节点 / 入口','入口 COLO','入口 ms','出口 IP','出口地区','查询 ms','状态 ▾','评分'],
                              filter_column=6,on_filter=self.node_status_menu)
        self.nodes_table.gate_action=self.open_gate
        header=self.nodes_table.horizontalHeader()
        header.setSectionResizeMode(0,QHeaderView.Stretch)
        # ResizeToContents repeatedly measures the table during live detection.
        header.setMinimumSectionSize(72)
        for column,width in enumerate((108,86,138,90,86,118,124),1):
            header.setSectionResizeMode(column,QHeaderView.Interactive)
            header.resizeSection(column,width)
        self.nodes_table.setWordWrap(False)
        self.nodes_table.items.modelReset.connect(self.invalidate_node_positions)
        header.setToolTip('点击「状态」列标题按检测状态筛选；其余列标题可排序。')
        self.nodes_table.open_handler=self.node_details
        self.nodes_table.setToolTip('可用评分为本次探测的估算分；双击行或点「查看详情」查看各平台分值与判定依据。')
        self.nodes_table.set_empty('还没有节点检测记录','从优选结果带入入口，或切换到「独立节点」粘贴分享链接后开始检测。')
        box.addWidget(self.nodes_table,1)
        self.detail=label('选中一行查看评分摘要，双击或点击「查看详情」查看各 AI / 影音平台的判定依据。','muted')
        self.detail.setWordWrap(True)
        self.detail.setMaximumHeight(170)
        box.addWidget(self.detail)
        self.nodes_table.selectionModel().selectionChanged.connect(self.details)

    def history(self,box):
        self.open_history_button=button('打开选中批次',self.restore,'primary')
        self.open_history_button.setEnabled(False)
        self.open_history_button.setToolTip('查看选中的测速批次或节点检测历史')
        row(box,label('全部记录 · 测速批次与节点检测','section'),None,self.task_button('备份数据库',self.backup),
            self.task_button('导入 v1.0',self.migrate),self.open_history_button)
        self.history_kind=combo(['全部记录','测速批次','节点检测'])
        self.history_kind.setMinimumWidth(126)
        self.history_kind.setToolTip('筛选记录类型')
        self.history_search=QLineEdit()
        self.history_search.setPlaceholderText('搜索网络、域名、操作或检测状态')
        self.history_search.setClearButtonEnabled(True)
        self.history_kind.currentIndexChanged.connect(self.filter_history)
        self.history_search.textChanged.connect(self.filter_history)
        row(box,self.history_kind,self.history_search)
        self.timeline=Grid(['时间','网络档案','域名 / 服务','类型','总数','成功'])
        self.timeline.set_empty('还没有历史记录','完成一次拉取、测速或节点检测后，记录会自动保存在这里。')
        self.timeline.selectionModel().selectionChanged.connect(self.history_selection_changed)
        box.addWidget(self.timeline,1)

    def manage(self,box):
        self.view=combo(['候选池','社区数据源','COLO 地点'])
        self.view.currentIndexChanged.connect(self.data_view)
        self.lookup=QLineEdit()
        self.lookup.setPlaceholderText('搜索当前列表')
        self.lookup.setClearButtonEnabled(True)
        self.lookup.textChanged.connect(self.data_view)
        self.toggle_button=self.task_button('启用 / 停用',self.toggle)
        self.remove_button=self.task_button('移除来源',self.remove_sources)
        self.ip_button=self.task_button('导入 IP',self.import_ips)
        self.url_button=self.task_button('导入 URL 源…',self.import_sources,'primary')
        row(box,self.view,self.lookup,None,self.toggle_button,self.remove_button,self.ip_button,self.url_button)
        self.pool=Grid(['地址','分类','状态'])
        self.pool.setWordWrap(False)
        header=self.pool.horizontalHeader()
        for column in (1,2):
            header.setSectionResizeMode(column,QHeaderView.Interactive)
            header.resizeSection(column,146)
        self.pool.set_empty('当前列表为空','切换分类、清空搜索，或导入自己的候选 IP。')
        box.addWidget(self.pool,1)
        self.pool_note=label('','muted')
        self.pool_note.setWordWrap(True)
        box.addWidget(self.pool_note)

    def preferences(self,box):
        panel=card(box)
        panel.addWidget(label('网络与内核','section'))
        self.proxy=QLineEdit(self.options['proxy'])
        self.core=QLineEdit(self.options.get('core') or core_setup.find_core())
        self.proxy.setPlaceholderText('system / direct / http://127.0.0.1:7890 / socks5h://127.0.0.1:1080')
        self.proxy.setToolTip('可填写代理链：socks5h://127.0.0.1:1081 -> http://127.0.0.1:7890。第一跳须为 SOCKS5，凭据请交给你自己的本地代理管理。')
        row(panel,label('下载代理'),self.proxy)
        chain_hint=label('下载代理支持两跳链：socks5h://127.0.0.1:1081 -> http://127.0.0.1:7890，仅用于下载和内核更新。','muted')
        chain_hint.setWordWrap(True)
        panel.addWidget(chain_hint)
        row(panel,label('Xray 路径'),self.core,self.task_button('浏览',self.choose_core))
        self.core_info=label('','muted')
        panel.addWidget(self.core_info)
        row(panel,label('更新会校验 GitHub 发行摘要，并自动保留上一版本用于回滚','muted'),None,
            self.task_button('检查 Xray 更新',self.core_update_check),self.task_button('回滚 Xray',self.rollback_core))
        self.mihomo_info=label('','muted')
        row(panel,self.mihomo_info,None,self.task_button('检查 Mihomo 更新',self.check_mihomo),
            self.task_button('回滚 Mihomo',self.rollback_mihomo))
        self.mihomo.textChanged.connect(self.show_mihomo)
        self.show_mihomo()
        self.core.editingFinished.connect(self.refresh_core_info)
        self.refresh_core_info()
        row(panel,label('测速始终本地直连，服务请求经被测节点发出。','muted'),None,button('保存设置',self.save,'primary'))
        panel=card(box)
        panel.addWidget(label('软件与数据','section'))
        channel=self.options.get('update_channel','auto')
        if channel not in ('stable','preview'):
            channel='preview' if '-' in wb.VERSION else 'stable'
        self.theme=combo(['浅色','深色'])
        self.theme.setCurrentIndex(1 if self.options.get('dark_mode') else 0)
        self.channel=combo(['稳定版','预览版'])
        self.channel.setCurrentIndex(1 if channel=='preview' else 0)
        row(panel,label('界面主题'),self.theme,label('更新通道','muted'),self.channel,None,
            button('保存设置',self.save,'primary'))
        row(panel,label(f'当前版本  {wb.VERSION}  ·  '+('便携版' if self.portable else '用户目录模式')),None,
            button('发行页',lambda:QDesktopServices.openUrl(QUrl(wb.PROJECT+'/releases'))),self.task_button('检查更新',self.update_check))
        row(panel,label('历史记录和配置保存在独立目录','muted'),None,button('打开数据目录',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root)))))
        box.addStretch()


    def say(self,msg):
        self.status.setToolTip(str(msg))
        self.status.setText(str(msg)[:67])

    def describe(self):
        text='将复用当前候选' if self.batch.tags else '候选池为空，点击一键优选将先拉取'
        self.summary.setText(f'{self.host.text()}   /   {self.area.currentText()}   ·   {text}')

    def update_method_hint(self,*_):
        if not hasattr(self,'method_hint'):
            return
        host=self.host.text().strip() or '未填写域名'
        timeout=self.options.get('probe_timeout',4)
        attempts=self.options.get('probe_attempts',2)
        self.method_hint.setText(
            f'测法：HTTPS 握手 + GET https://{host}/cdn-cgi/trace · 每入口 {attempts} 次，'
            f'单次超时 {timeout} 秒，并发 {self.workers.value()} · 仅验证入口响应与实测 COLO，'
            '不检测代理节点或服务解锁。')

    def speed_settings(self):
        if self.worker:return self.say('请先等待当前任务结束')
        dialog=SpeedSettingsDialog(self,int(self.options.get('probe_timeout',4)),
                                   int(self.options.get('probe_attempts',2)))
        if dialog.exec()==QDialog.DialogCode.Accepted:
            timeout,attempts=dialog.values()
            self.options.update(probe_timeout=timeout,probe_attempts=attempts)
            if self.save(True):
                self.update_method_hint()
                self.say(f'测速设置已保存：每入口 {attempts} 次，单次超时 {timeout} 秒')

    def sample_settings(self):
        if self.worker:return self.say('请先等待当前任务结束')
        dialog=SampleSettingsDialog(self,self.count.value(),4+2*self.version.currentIndex(),self.port.value())
        if dialog.exec()==QDialog.DialogCode.Accepted:
            count,version,port=dialog.values()
            self.count.setValue(count)
            self.version.setCurrentIndex(1 if version==6 else 0)
            self.port.setValue(port)
            self.start('官方随机')

    def node_naming(self):
        if self.worker:return self.say('请先等待当前任务结束')
        template=self.options.get('node_name_template') or node_formats.DEFAULT_NAME_TEMPLATE
        dialog=NodeNamingDialog(self,template)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.options['node_name_template']=dialog.values()
            if self.save(True):self.say('节点命名规则已保存')

    def save(self,quiet=False):
        try:
            host=self.host.text().strip().lower()
            if len(host)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in host.split('.')):
                raise ValueError('请只输入域名，勿包含协议、路径或端口')
            proxy=downloads.validate(self.proxy.text().strip())
            dark=self.theme.currentIndex()==1
            theme_changed=dark!=bool(self.options.get('dark_mode'))
            channel='preview' if self.channel.currentIndex()==1 else 'stable'
            self.options.update(engine=self.engine.currentText(),mihomo=self.mihomo.text().strip(),host=host,proxy=proxy,core=self.core.text().strip(),
                network=self.active,workers=self.workers.value(),region=AREAS[self.area.currentText()],
                dark_mode=dark,update_channel=channel,sample_count=self.count.value(),
                sample_version=4+2*self.version.currentIndex(),sample_port=self.port.value())
            cfg.save(cfg.PREFS,self.options)
            if theme_changed:self.apply_theme()
            self.update_method_hint()
            if not quiet:self.say('设置已保存')
            self.describe()
            return True
        except (OSError,ValueError) as e:
            self.say(e)
            return False

    def switch(self):
        name=self.network.text().strip() or '默认网络'
        if self.active==name or self.worker:return
        self.active=name
        self.network.setText(name)
        self.input.clear()
        self.reload()
        self.save(True)
        self.say('当前网络档案 · '+name)

    def reload(self):
        recent=self.db.history(self.active)
        self.batch=self.db.load(recent[0][0]) if recent else jobs.Batch()
        latest=next((r for r in recent if r[4] in ('测速','一键优选','历史复测') or r[6]),None)
        if not latest:self.last=jobs.Batch()
        elif latest==recent[0]:self.last=self.batch
        else:self.last=self.db.load(latest[0])
        self.render()

    def render(self,prepared=None):
        if prepared is None:
            self.candidates=candidate_rows(self.batch)
            self.speed_rows=iprows(self.last.rows)
        else:
            self.candidates,results=prepared
            if results is not None:self.speed_rows=results
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filter()
        self.top.show_rows(self.speed_rows[:10])
        for w,v in zip(self.metrics,(len(self.batch.tags),len(self.last.rows),
                f'{min(r[2] for r in self.last.rows)} ms' if self.last.rows else '—',
                len(self.db.history(self.active)))):
            w.setText(str(v))
        self.data_view()
        self.node_rows.clear()
        self.live.clear()
        self.live_names.clear()
        self.refresh_nodes()
        self.render_history()
        self.describe()

    def render_history(self,*_):
        if not hasattr(self,'timeline'):
            return
        rows=[]
        for item in self.db.history():
            rows.append((item[1][:19].replace('T',' '),item[2] or '默认网络',item[3] or '—',
                         item[4],item[5],item[6],item[0],'speed',item[1]))
        for item in self.db.node_history():
            rows.append((item[1][:19].replace('T',' '),item[2] or '默认网络',item[3],item[4],
                         item[5],item[6],item[0],'nodes',item[1]))
        rows.sort(key=lambda item:(item[8],item[6]),reverse=True)
        self.history_rows=rows
        self.filter_history()

    def filter_history(self):
        rows=self.history_rows
        total=len(rows)
        kind=self.history_kind.currentIndex()
        query=self.history_search.text().strip().casefold()
        def matches(item):
            if kind and item[7]!=('speed' if kind==1 else 'nodes'):return False
            return not query or query in ' '.join(str(value) for value in item[:6]).casefold()
        def ready(visible):
            if not total:
                self.timeline.set_empty('还没有历史记录','完成一次拉取、测速或节点检测后，记录会自动保存在这里。')
            elif not visible:
                self.timeline.set_empty('没有符合条件的记录','调整类型筛选或清空搜索关键词后重试。')
        self.timeline.show_rows(rows,matches if kind or query else None,ready)
        if self.timeline.items.pending:self.timeline.set_empty('正在整理历史记录…','')
        if hasattr(self,'open_history_button'):
            self.open_history_button.setEnabled(False)

    def history_selection_changed(self,*_):
        if hasattr(self,'open_history_button'):
            self.open_history_button.setEnabled(not self.worker and bool(self.timeline.chosen()))

    def filter(self):
        text=self.search.text().strip().casefold()
        predicate=(lambda r:text in str(r).casefold()) if text else None
        if not self.last.rows:
            self.results.set_empty('还没有测速结果','点击「仅拉取」获取候选，再点「一键优选」开始测速。')
        def ready(rows):
            if self.speed_rows and not rows:self.results.set_empty('没有匹配的入口','调整搜索关键词后重试。')
            self.transfer_caption()
            self.result_count.setText(f'{len(rows)} / {len(self.speed_rows)} 条')
        self.results.show_rows(self.speed_rows,predicate,ready)
        if self.results.items.pending:
            self.results.set_empty('正在整理测速结果…','')
            self.result_count.setText('处理中…')

    def data_view(self):
        i=self.view.currentIndex()
        self.toggle_button.setVisible(i==1)
        self.remove_button.setVisible(i==1)
        self.ip_button.setVisible(i==0)
        self.url_button.setVisible(i!=2)
        self.pool_note.setText(['可导入本地 IP 列表，或添加 URL 源后到优选测速拉取。',
            '来源按目标地区参与拉取。新增或启用后，请到「优选测速」点「仅拉取」更新候选池。',
            '地点表用于解释 COLO 代码，入口以本机测速为准。'][i])
        text=self.lookup.text().strip().lower()
        if i==0:all_rows=self.candidates
        elif i==1:all_rows=[(u,d['group'],'启用' if d['enabled'] else '停用') for u,d in self.sources.items()]
        else:all_rows=[(c,regions.COUNTRIES.get(c,'—'),cfg.CITIES.get(c,name)) for c,name in CITIES.items()]
        self.pool.items.headers=[['IP 与端口','来源','状态'],['来源 URL','地区','状态'],['COLO','国家 / 地区','地点']][i]
        predicate=(lambda r:text in str(r).lower()) if text else None
        if not all_rows:
            self.pool.set_empty('当前列表为空','切换分类、清空搜索，或导入自己的候选 IP。')
        def ready(rows):
            if all_rows and not rows:self.pool.set_empty('没有匹配的数据','调整搜索关键词或切换分类后重试。')
        self.pool.show_rows(all_rows,predicate,ready)
        if self.pool.items.pending:self.pool.set_empty('正在整理数据…','')

    def import_sources(self):
        if self.worker:return self.say('请等待当前任务结束后再导入来源')
        dialog=SourceDialog(self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            with QSignalBlocker(self.view),QSignalBlocker(self.lookup):
                self.view.setCurrentIndex(1)
                self.lookup.clear()
            self.data_view()
            self.pool.scrollToBottom()
            self.say(dialog.summary)

    def remove_sources(self):
        if self.worker:return self.say('请等待当前任务结束后再移除来源')
        selected={r[0] for r in self.pool.chosen()}
        if self.view.currentIndex()!=1 or not selected:return self.say('请选中要移除的自定义来源')
        if selected.intersection(cfg.DEFAULTS):return self.say('内置来源可停用，请仅选择自定义来源移除')
        new={k:v for k,v in self.sources.items() if k not in selected}
        if not new:return self.say('请至少保留一个来源')
        if QMessageBox.question(self,'移除来源',f'移除 {len(selected)} 个来源？已有候选和历史会保留。')!=QMessageBox.Yes:return
        try:cfg.save(cfg.CONFIG,new)
        except OSError:return self.say('来源保存失败，请检查数据目录权限')
        self.sources=new
        self.data_view()
        self.say(f'已移除 {len(selected)} 个来源')

    def toggle(self):
        if self.worker:return self.say('请等待当前任务结束后再切换来源')
        if self.view.currentIndex()!=1 or not self.pool.chosen():
            return self.say('请在社区数据源中选中一项或多项')
        new={k:v.copy() for k,v in self.sources.items()}
        for url,*_ in self.pool.chosen():new[url]['enabled']=not new[url]['enabled']
        try:cfg.save(cfg.CONFIG,new)
        except OSError as e:return self.say(e)
        self.sources=new
        self.data_view()

    def restore(self):
        if self.worker:return
        if not self.timeline.chosen():return self.say('请先选择一条历史记录')
        item=self.timeline.chosen()[0]
        if item[-2]=='nodes':
            self.open_node_history(item)
            return
        key=item[-3]
        self.request('打开历史',lambda:(item,self.db.load(key)))

    def open_history(self,item,batch):
        self.active=item[1]
        self.network.setText(self.active)
        self.input.clear()
        self.batch=self.last=batch
        if item[2] and item[2]!='—':self.host.setText(item[2])
        self.render()
        self.goto(1 if self.last.rows else 4)
        self.view.setCurrentIndex(0)
        self.lookup.clear()
        self.say('正在查看历史 · '+item[0])

    def open_node_history(self,item):
        try:
            data=self.db.load_nodes(item[-3])
        except ValueError as exc:
            return self.say(str(exc))
        except sqlite3.Error:
            return self.say('无法读取节点历史，请检查数据库后重试')
        self.active=item[1]
        self.network.setText(self.active)
        self.input.clear()
        self.live.clear()
        self.live_names.clear()
        self.node_rows={}
        for raw in data['rows']:
            old_message=raw[7] if len(raw)==8 else ''
            row=list(raw[:10])+['']*(10-len(raw[:10]))
            if len(raw)==8:
                row[8]=old_message
                row[7]='—'
            if row[0]:
                self.node_rows[row[0]]=row
        self.reset_node_filters()
        self.refresh_nodes()
        self.render_history()
        self.goto(2)
        self.detail.setText('正在查看节点检测历史：仅保存结果，不包含原始分享链接或凭据。')
        self.say(f'正在查看节点检测历史 · {len(self.node_rows)} 条')

    def backup(self):
        path=QFileDialog.getSaveFileName(self,'备份测速历史','CF-history.sqlite3','SQLite (*.sqlite3)')[0]
        if path and Path(path).resolve()!=self.db.file.resolve():
            self.request('备份',lambda:self.db.backup(path) or '备份成功')

    def migrate(self):
        folder=QFileDialog.getExistingDirectory(self,'选择 v1.0 程序目录或 results 文件夹')
        if folder:self.request('迁移',lambda:self.db.migrate(Path(folder),self.stop))

    def import_ips(self):
        path=QFileDialog.getOpenFileName(self,'导入候选','','IP (*.txt *.csv *.json)')[0]
        if path:self.start('导入',path)

    def choose_core(self):
        path=QFileDialog.getOpenFileName(self,'选择可信 Xray 内核','','Xray (xray.exe xray)')[0]
        if path:
            self.core.setText(path)
            self.refresh_core_info()

    def export(self):
        if self.results.items.pending:return self.say('正在整理测速结果，请稍后再导出')
        rows=self.results.chosen() or self.results.items.rows
        if not rows:return self.say('当前没有可导出结果')
        path=QFileDialog.getSaveFileName(self,'导出结果','CF-results.csv','CSV (*.csv)')[0]
        if path:
            try:
                with open(path,'w',encoding='utf-8-sig',newline='') as f:
                    csv.writer(f).writerows([IP_COLS,*rows])
                self.say(f'已导出 {len(rows)} 条')
            except OSError as e:self.say(e)

    def top_test(self):self.subset(self.top.items.rows)
    def retest(self):self.subset(self.results.chosen())

    def subset(self,rows):
        if not rows:return self.say('请先选择待复测入口')
        tags={r[0]:self.last.tags.get(r[0],{'本地'}) for r in rows}
        self.start('测速',jobs.Batch(tags=tags,scope=list(tags),directory=self.last.directory or self.root))

    def start(self,mode,arg=None):
        if self.worker:return self.say('请先等待当前任务结束')
        if not self.save(True):return
        if mode=='官方随机' and arg is None:
            arg=(self.count.value(),4+2*self.version.currentIndex(),self.port.value())
        source=self.batch
        if isinstance(arg,jobs.Batch):
            source=jobs.Batch(tags={**self.batch.tags,**arg.tags},origins=self.batch.origins)
        options=self.options.copy()
        def run():
            attempted=0
            last_update=last_status=0
            pending_status=None
            def emit(k,v):
                nonlocal attempted,last_update,last_status,pending_status
                if k=='batch':
                    batch,msg=v
                    self.db.save(batch)
                    results=iprows(batch.rows) if mode in ('测速','一键优选') else None
                    self.messages.put(('batch',(batch,msg,candidate_rows(batch),results)))
                    pending_status=None
                elif k in ('row','failed'):
                    attempted+=1
                    now=time.monotonic()
                    if now-last_update>=.075:
                        self.messages.put(('progress',attempted))
                        last_update=now
                elif k=='status':
                    now=time.monotonic()
                    if now-last_status>=.075:
                        self.messages.put((k,v))
                        last_status=now
                        pending_status=None
                    else:pending_status=v
                elif k=='begin':
                    self.messages.put((k,v))
            jobs.run(source,mode,options,self.sources,'全部',arg,self.stop,emit)
            if pending_status is not None:self.messages.put(('status',pending_status))
        self.request(mode,run)

    def update_check(self):
        if self.worker:return self.say('当前任务进行中，请稍后检查更新')
        if self.save(True):
            proxy=self.options['proxy']
            channel='preview' if self.channel.currentIndex()==1 else 'stable'
            self.request('检查更新',lambda:wb.check_update(proxy,self.stop,channel))

    def install_core(self):
        if self.worker:return self.say('当前任务进行中，请稍后安装内核')
        if self.save(True):
            proxy=self.options['proxy']
            self.request('安装内核',lambda:core_setup.install(proxy,self.stop))

    def rollback_core(self):
        if self.worker:return self.say('当前任务进行中，请稍后回滚内核')
        self.request('回滚内核',core_setup.rollback)

    def refresh_core_info(self):
        if not hasattr(self,'core_info'):return
        path=self.core.text().strip() or core_setup.find_core()
        version=core_setup.version(path)
        if version:
            try:
                bundled=Path(path).resolve().parent==(core_setup.ROOT/'bin'/'xray').resolve()
            except OSError:
                bundled=False
            self.core_info.setText(f'当前内核：Xray {version}（'+('随包内核' if bundled else '外部内核')+'）')
        elif path:
            self.core_info.setText('当前内核：路径无效或无法读取版本')
        else:
            self.core_info.setText('当前内核：未找到，请点击「检查内核更新」下载')

    def core_update_check(self):
        if self.worker:return self.say('当前任务进行中，请稍后检查内核更新')
        if self.save(True):
            proxy=self.options['proxy']
            exe=self.core.text().strip() or core_setup.find_core()
            self.request('检查内核更新',lambda:core_setup.check_update(proxy,self.stop,exe))

    def core_update_ready(self,result):
        self.refresh_core_info()
        if not result.get('newer'):
            self.say(f'Xray 已是最新：{result.get("current") or "未知版本"}')
            return
        current=result.get('current') or '未安装'
        dialog=QMessageBox(self)
        dialog.setTextFormat(Qt.PlainText)
        dialog.setWindowTitle('发现 Xray 内核更新')
        dialog.setText(f'发现 Xray {result.get("tag","")}（当前 {current}）。\n\n是否通过当前下载代理下载并更新？更新前会保留上一版本。')
        dialog.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
        if dialog.exec()==QMessageBox.Yes:
            self.install_core()

    def update_ready(self,result):
        tag,newer,body=result
        if not newer:
            self.say(f'当前 {wb.VERSION}，最新正式版 {tag}，无需更新')
            return
        dialog=QMessageBox(self)
        dialog.setTextFormat(Qt.PlainText)
        dialog.setWindowTitle('发现新版本')
        dialog.setText(f'下载并校验 {tag} ？\n\n{body[:650]}')
        dialog.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
        if dialog.exec()==QMessageBox.Yes:
            proxy=self.options['proxy']
            self.request('下载更新',lambda:wb.get_asset(tag,self.portable,proxy,self.stop,self.root/'Updates'))

    def mode_changed(self):
        self.live.clear()
        self.live_names.clear()
        self.node_rows.clear()
        self.reset_node_filters()
        if not self.node_mode.currentIndex():self.preview()
        else:self.refresh_nodes()

    def transfer_caption(self,*_):
        n=len(self.results.selectionModel().selectedRows())
        scope=f'选中 {n}' if n else f'筛选 {len(self.results.items.rows)}'
        self.transfer_button.setText(f'{scope} 条 → 节点检测')

    def preview(self):
        if self.results.items.pending:return self.say('正在整理测速结果，请稍后再带入')
        if self.worker:return self.say('任务结束后可刷新入口')
        if not self.results.items.rows:return self.say('当前没有可带入的入口，请调整筛选')
        self.node_mode.blockSignals(True)
        self.node_mode.setCurrentIndex(0)
        self.node_mode.blockSignals(False)
        self.live.clear()
        self.live_names.clear()
        self.node_rows={a:[a,c,ms,'—','—','—','待检测','—','',''] for a,c,_,ms in
                       (self.results.chosen() or self.results.items.rows)}
        self.reset_node_filters()
        self.refresh_nodes()
        if self.stack.currentIndex()!=2:self.goto(2)
        self.say(f'带入 {len(self.node_rows)} 个入口 · 请粘贴一条模板')

    def platform_dialog(self):
        options={k:k for k in unlock_checks.SERVICE_ORDER}
        choice=selection_ui.choose(self,'按平台筛选',options,self.platforms,(self.require_all,self.evidence))
        if choice is None:return
        self.platforms,self.require_all,self.evidence=choice
        self.platform_caption()
        self.refresh_nodes()

    def platform_caption(self):
        names=', '.join(sorted(self.platforms))
        self.choose_platforms.setText('筛选平台 · '+(str(len(self.platforms))+' 项' if names else '不限'))
        info=('全部' if self.require_all else '任一')+' · '+['严格','含推断','含可达'][self.evidence]+' · '+names
        self.platform_hint.setText((info[:30]+'…' if len(info)>30 else info) if names else '仅筛选已检测的结果')
        self.platform_hint.setToolTip(names)

    def reset_node_filters(self):
        self.platforms.clear()
        self.platform_caption()
        self.status_filter='全部'
        with QSignalBlocker(self.exit_filter):
            self.exit_filter.clear()
        for field in self.score_limits:
            with QSignalBlocker(field):
                field.setValue(-1)

    def clear_node_filters(self):
        self.reset_node_filters()
        self.refresh_nodes()

    def invalidate_node_positions(self):
        self.node_positions=None

    def update_node_rows(self,keys):
        # The model shares row objects with node_rows. Rebuild only if membership
        # or the current ordering can change as columns 3–7 are updated.
        table=self.nodes_table
        model=table.items
        if (self.exit_filter.text().strip() or self.status_filter!='全部'
                or self.platforms or any(field.value()>=0 for field in self.score_limits)
                or (model.order and model.order[0]>=3)):
            if model.pending:
                self.node_refresh_due=True
            else:
                self.refresh_nodes(preserve=True)
            return
        if self.node_positions is None:
            self.node_positions={row[0]:i for i,row in enumerate(model.rows)}
        positions=sorted(self.node_positions[key] for key in keys if key in self.node_positions)
        if not positions:return
        start=end=positions[0]
        for i in positions[1:]:
            if i!=end+1:
                model.dataChanged.emit(model.index(start,3),model.index(end,7))
                start=i
            end=i
        model.dataChanged.emit(model.index(start,3),model.index(end,7))
        self.details()

    def refresh_nodes(self,*_,preserve=False):
        self.node_refresh_due=False
        query=self.exit_filter.text().strip().lower()
        status=getattr(self,'status_filter','全部')
        limits=[field.value() for field in self.score_limits]
        filtering=any(low>=0 for low in limits)
        wanted,all_needed,evidence=frozenset(self.platforms),self.require_all,self.evidence
        def matches(r):
            return ((not wanted or (len(r)>9 and r[6]=='成功' and route_checks.platform_match(unlock_checks.SERVICE_ORDER,node_statuses(r[9]),wanted,all_needed,evidence)))
                    and (status=='全部' or r[6]==status)
                    and (not query or query in str(r[:8]).lower())
                    and (not filtering or meets_minimums(r,limits)))
        predicate=matches if query or status!='全部' or filtering or wanted else None
        title='状态 ▾' if status=='全部' else f'状态（{status}）'
        if self.nodes_table.items.headers[6]!=title:
            self.nodes_table.items.headers[6]=title
            self.nodes_table.items.headerDataChanged.emit(Qt.Horizontal,6,6)
        def ready(rows):
            self.node_count.setText(f'{len(rows)} / {len(self.node_rows)}')
            if self.node_rows and not rows:
                self.nodes_table.set_empty('没有匹配的节点','请检查平台检测范围、实测结果及其他筛选条件，或点击「重置筛选」。')
            elif not self.node_rows:
                self.nodes_table.set_empty('还没有节点检测记录','从优选结果带入入口，或切换到「独立节点」粘贴分享链接后开始检测。')
            self.details()
            if self.node_refresh_due:self.refresh_nodes(preserve=True)
        self.nodes_table.show_rows(self.node_rows.values(),predicate,ready,preserve)
        if self.nodes_table.items.pending and not preserve:
            self.nodes_table.set_empty('正在整理节点…','')
            self.node_count.setText('处理中…')
            self.details()

    def build_status_menu(self):
        menu=QMenu(self)
        for status in ('全部','待检测','排队中','检测中','成功','失败','已停止','未完成'):
            action=menu.addAction(('✓ ' if status==getattr(self,'status_filter','全部') else '    ')+status)
            action.triggered.connect(lambda checked=False,value=status:self.set_status_filter(value))
        return menu

    def node_status_menu(self,pos):
        self.build_status_menu().exec(pos)

    def set_status_filter(self,status):
        if status not in ('全部','待检测','排队中','检测中','成功','失败','已停止','未完成'):
            return
        self.status_filter=status
        self.refresh_nodes()

    def details(self):
        selected=self.nodes_table.chosen()
        self.copy_action.setText(f'复制选中 {len(selected)} 条中的成功节点' if selected else '复制筛选内成功节点')
        self.node_detail_button.setEnabled(bool(selected))
        if selected:
            row=selected[0]
            self.detail.setText(f'{row[0]} · 评分 {row[7] or "—"} · 出口 {row[3]} ({row[4]}) · 双击或点击「查看详情」查看各平台判定依据')
        else:
            self.detail.setText('选中一行查看评分摘要，双击或点击「查看详情」查看各 AI / 影音平台的判定依据。')

    def node_details(self):
        selected=self.nodes_table.chosen()
        if not selected:
            return self.say('请先选择一条节点记录')
        dialog=NodeDetailDialog(self,selected[0])
        dialog.exec()

    def node_file(self):
        if self.worker:return
        path=QFileDialog.getOpenFileName(self,'选择节点文件','','UTF-8 (*.txt *.b64 *.base64)')[0]
        if not path:return
        try:
            with open(path,encoding='utf-8-sig') as f:lines=node_formats.links_from(f.read(2000001))
            if not lines:raise ValueError()
        except (OSError,ValueError):
            return self.say('文件无效，请选择 UTF-8 分享链接或 Base64 正文')
        self.node_mode.setCurrentIndex(1)
        self.input.setPlainText(chr(10).join(lines))
        self.say(f'已导入 {len(lines)} 条，请开始检测')

    def choose_mihomo(self):
        path,_=QFileDialog.getOpenFileName(self,'选择可信的 Mihomo 内核','','Windows 程序 (*.exe)')
        if path:self.mihomo.setText(path)

    def mihomo_path(self):
        path=self.mihomo.text().strip()
        return path or str(mihomo_setup.bundled())

    def show_mihomo(self):
        try:
            meta=json.loads(mihomo_setup.bundled().with_name('version.json').read_text('utf8'))
            tag=meta['version'] if mihomo_setup.bundled().is_file() else '缺失'
        except (OSError,ValueError,KeyError,TypeError):
            tag='待检查'
        self.mihomo_info.setText('Mihomo · 随包 '+tag+('（当前使用外部路径）' if self.mihomo.text().strip() else '（使用中）'))

    def check_mihomo(self):
        if self.worker or not self.save(True):return
        proxy=self.options['proxy']
        exe=self.mihomo_path()
        self.request('检查 Mihomo',lambda:mihomo_setup.info(proxy,self.stop,exe))

    def offer_mihomo(self,info):
        current=info['current'] or '未识别'
        if not info['newer']:
            self.say('Mihomo '+current+' 已是最新或更高版本')
            return
        if self.gate_pool:
            self.say('发现 Mihomo '+info['tag']+'，请先关闭本地家宽出口再更新')
            return
        text=f"当前 {current}，可用 {info['tag']}。\n更新随包内核并切换使用？会保留上一版，外部程序不会被修改。"
        if QMessageBox.question(self,'更新 Mihomo',text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            proxy=self.options['proxy']
            self.request('更新 Mihomo',lambda:mihomo_setup.install(info,proxy,self.stop))

    def rollback_mihomo(self):
        if self.worker:return
        if self.gate_pool:return self.say('请先关闭本地家宽出口')
        if QMessageBox.question(self,'回滚 Mihomo','恢复上一个随包版本并切换使用？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.request('回滚 Mihomo',lambda:mihomo_setup.rollback(self.stop))


    def open_gate(self,exclude=None):
        if self.worker:return
        if not self.gate_pool and (self.results.items.pending or self.nodes_table.items.pending):return self.say('请等待主表整理完成')
        self.gate_dialog=gate_dialog.GateDialog(self,row,button,spin)
        if exclude:
            pane=self.gate_dialog.entry_pane
            pane.scope.setCurrentIndex(int(self.stack.currentIndex()==2))
            pane.exclude(exclude)
        self.gate_dialog.exec()
        self.gate_dialog.clock.stop()
        self.gate_dialog.deleteLater()
        self.gate_dialog=None

    def run_nodes(self):
        if self.nodes_table.items.pending:return self.say('正在整理节点，请稍后再检测')
        if self.worker or not self.save(True):return
        exe=self.options['core']
        items=[]
        originals={}
        base_names={}
        try:
            text=self.input.toPlainText()
            if self.node_mode.currentIndex():
                for n,line in enumerate(node_formats.links_from(text),1):
                    try:
                        out,_,kind,host,port=node_formats.convert(line)
                        key=f'#{n} {kind} {host}:{port}'
                        originals[key]=line
                        base_names[key]=node_formats.remark(line) or 'CF'
                    except node_formats.Invalid as exc:
                        key=f'#{n} 格式错误'
                        out={'invalid':str(exc)}
                    items.append((key,out))
            else:
                template=node_formats.single(text)
                base_name=node_formats.remark(template) or 'CF'
                for a,c,*_ in self.nodes_table.chosen() or self.nodes_table.items.rows:
                    out,link,*_=node_formats.convert(template,a,c)
                    originals[a]=link
                    base_names[a]=base_name
                    items.append((a,out))
            if not items:raise ValueError('请提供节点或刷新优选入口')
            engine=self.engine.currentText()
            core=self.mihomo_path()
            for i,(key,out) in enumerate(items):
                if 'invalid' in out:continue
                if engine=='Xray' and 'mihomo' in out:
                    items[i]=(key,{'invalid':'此协议需要 Mihomo'})
                elif engine=='Mihomo' or 'mihomo' in out:
                    try:
                        if not core or not Path(core).is_file():raise ValueError('请先下载或选择 Mihomo')
                        items[i]=(key,{'mihomo':gate.native(out),'core':core})
                    except ValueError as exc:
                        items[i]=(key,{'invalid':str(exc)})
            if any('protocol' in o for _,o in items) and not Path(exe).is_file():
                raise ValueError('请在设置中选择可信的 Xray 内核')
        except ValueError as e:return self.say(e)
        if self.node_mode.currentIndex():
            self.node_rows.clear()
            self.live.clear()
            self.live_names.clear()
        for key,_ in items:
            r=self.node_rows.get(key,[key,'—','—'])
            self.node_rows[key]=r[:3]+['—','—','—','排队中','—','','']
        self.live.update(originals)
        self.live_names.update(base_names)
        self.refresh_nodes()
        self.node_services=list(SERVICE_MODES[self.service.currentText()])
        services=set(self.node_services)
        self.node_run_id=uuid.uuid4().hex
        class Events:
            def put(_,event):
                if event[0]!='done':self.messages.put(('node',event))
        self.request('节点检测',lambda:node_engine.run(items,exe,services,self.stop,Events()))

    def copy_nodes(self):
        if self.nodes_table.items.pending:return self.say('正在整理节点，请稍后再复制')
        rows=self.nodes_table.chosen() or self.nodes_table.items.rows
        selected=[row for row in rows if row[6]=='成功' and row[0] in self.live]
        if not selected:return self.say('当前范围没有成功节点')
        template=self.options.get('node_name_template') or node_formats.DEFAULT_NAME_TEMPLATE
        values=[]
        display_names=[]
        used=set()
        for seq,row in enumerate(selected,1):
            key=row[0]
            raw=self.live[key]
            fields=dict(name=self.live_names.get(key) or node_formats.remark(raw) or 'CF',
                        colo=row[1],country=row[4],https=row[2],ms=row[5],entry=key,exit=row[3])
            try:
                name=node_formats.format_name(template,fields,seq)
            except ValueError as exc:
                return self.say(f'命名规则无效：{exc}')
            if name in used:
                base=name[:90]
                index=2
                while f'{base} · {index}' in used:index+=1
                name=f'{base} · {index}'
            used.add(name)
            display_names.append(name)
            try:
                values.append(node_formats.rename(raw,name))
            except ValueError as exc:
                return self.say(f'节点命名失败：{exc}')
        QApplication.clipboard().setText('\n'.join(values))
        self.say(f'已复制 {len(values)} 条到剪贴板，跳过 {len(rows)-len(values)} 条。请在 v2rayN 按 Ctrl+V 导入')

    def task_button(self,*args):
        control=button(*args)
        self.task_controls.append(control)
        return control

    def set_busy(self,busy):
        for control in self.task_controls:control.setEnabled(not busy)
        self.history_selection_changed()
        self.pause.hide()
        self.cancel.setText('停止任务')
        self.cancel.setEnabled(busy)
        self.cancel.setVisible(busy)
        self.progress.setVisible(busy)

    def toggle_pause(self):
        if not self.worker or self.stop.is_set():return
        if self.stop.ready.is_set():
            self.stop.ready.clear()
            self.pause.setText('继续')
            self.say('正在暂停，等待当前请求或节点批次完成…')
        else:
            self.stop.ready.set()
            self.pause.setText('暂停')
            self.say('任务已继续')

    def stop_task(self):
        if not self.worker or self.stop.is_set():return
        self.stop.set()
        self.pause.hide()
        self.cancel.setEnabled(False)
        self.cancel.setText('正在停止…')
        self.say('正在停止，请等待当前操作结束')

    def request(self,kind,fn):
        if self.worker:return self.say('已有任务运行中')
        self.stop.clear()
        self.progress.setRange(0,0)
        self.say(kind+'中…')
        self.attempted=0
        def run():
            try:
                result=fn()
                self.messages.put(('finish',(kind,result,None)))
            except Exception as e:
                self.messages.put(('finish',(kind,None,'任务已停止' if self.stop.is_set() else str(e) or type(e).__name__)))
        self.worker=launch(run)
        self.set_busy(True)
        self.pause.setText('暂停')
        self.pause.setVisible(kind in ('拉取','测速','一键优选','节点检测'))
        if kind in ('打开历史','备份','回滚内核'):
            self.cancel.setVisible(False)

    def poll(self):
        changed=set()
        progress=None
        status=None
        for _ in range(500):
            try:k,v=self.messages.get_nowait()
            except queue.Empty:break
            if k=='status':status=v
            elif k=='begin':self.progress.setRange(0,v)
            elif k=='progress':progress=v
            elif k=='batch':
                batch,status,candidates,results=v
                self.batch=batch
                if results is not None:self.last=batch
                self.attempted=batch.meta.get('attempted',0)
                progress=None
                self.render((candidates,results))
            elif k=='gate':self.gate_dialog.update_result(*v)
            elif k=='node':
                event,data=v
                if event=='running':
                    for a in data:self.node_rows[a][6]='检测中'
                    changed.update(data)
                elif event=='row':
                    a,ip,cc,org,ms,err,*services=data
                    changed.add(a)
                    summary='未检测' if err else unlock_checks.score_label(services,self.node_services)
                    msg=(err+' · ' if err else '')+unlock_checks.detail(org,services,self.node_services)
                    self.node_rows[a][3:]=[ip or '—',cc or '—',ms or '—','失败' if err else '成功',summary,msg,
                                           '' if err and all(x=='未测' for x in services) else json.dumps(services,ensure_ascii=False)]
                elif event=='error':self.say(data)
            elif k=='finish':
                final_status=status
                if status is not None:self.say(status)
                status=None
                progress=None
                kind,result,error=v
                self.worker=None
                self.set_busy(False)
                self.progress.setRange(0,100)
                self.progress.setValue(0 if error or self.stop.is_set() else 100)
                if kind=='导出跨设备配置':
                    self.gate_dialog.busy(False)
                    self.gate_dialog.note.setText(error or result)
                    self.say(error or result)
                elif kind=='拉取家宽列表':
                    self.gate_dialog.received(result,error)
                    self.say(error or 'VPN Gate 列表已更新')
                elif kind=='家宽优选':
                    self.gate_dialog.finish(error)
                    self.say(error or '家宽优选结束')
                elif kind=='节点检测':
                    for r in self.node_rows.values():
                        if r[6] in ('检测中','排队中'):
                            r[6]='已停止' if self.stop.is_set() else '未完成'
                            changed.add(r[0])
                    save_error=''
                    if self.node_rows:
                        try:
                            self.db.save_nodes(self.node_run_id,self.active,list(self.node_rows.values()),
                                              getattr(self,'node_services',[]))
                        except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
                            save_error=str(exc)
                    self.render_history()
                    if error:self.say(error)
                    elif save_error:self.say('节点检测结束，但历史保存失败：'+save_error)
                    elif self.stop.is_set():self.say('已停止')
                    else:self.say('节点检测结束')
                elif error:self.say(error)
                elif self.stop.is_set() and kind not in ('安装内核','回滚内核','备份','打开历史','迁移'):
                    self.say(final_status if final_status and final_status.startswith('已停止') else '任务已停止')
                elif kind=='检查 Mihomo':self.offer_mihomo(result)
                elif kind in ('更新 Mihomo','回滚 Mihomo'):
                    self.mihomo.clear()
                    self.show_mihomo()
                    if self.save(True):self.say(kind+' 成功 · '+result)
                elif kind=='检查更新':self.update_ready(result)
                elif kind=='下载更新':
                    self.say('校验通过，请手动运行安装程序或解压至新目录')
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(result.parent)))
                elif kind=='打开历史':
                    self.open_history(*result)
                elif kind=='检查内核更新':self.core_update_ready(result)
                elif kind in ('安装内核','回滚内核'):
                    self.core.setText(str(result))
                    if self.save(True):
                        self.refresh_core_info()
                        if kind=='安装内核':
                            version=core_setup.version(result)
                            self.say('Xray 已更新：'+version if version else 'Xray 内核已就绪')
                        else:self.say('Xray 内核已回滚')
                elif kind in ('迁移','备份'):
                    self.reload()
                    self.say(result)
        if self.worker and not self.stop.ready.is_set():
            if self.stop.paused.is_set() and self.status.text()!='已暂停，可继续或停止任务':
                self.say('已暂停，可继续或停止任务')
        elif status is not None and not self.stop.is_set():self.say(status)
        if progress is not None and not self.stop.is_set():
            self.attempted=progress
            self.progress.setValue(progress)
        if changed:self.update_node_rows(changed)

    def closeEvent(self,event):
        if self.gate_pool:
            self.gate_pool.close()
            if self.gate_pool.alive():
                event.ignore()
                self.say('正在关闭本地出口…')
                QTimer.singleShot(250,self.close)
                return
            self.gate_pool=None
        if self.worker:
            if self.cancel.isVisible():self.stop_task()
            else:
                self.say('任务正在执行，请等待完成后再次关闭')
                event.ignore()
                return
            self.say('正在停止，请等待任务退出后再次关闭')
            event.ignore()
        else:
            self.save(True)
            event.accept()

if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    window=Window()
    window.show()
    if '--self-test' in sys.argv:QTimer.singleShot(300,app.quit)
    sys.exit(app.exec())

