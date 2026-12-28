from PySide6.QtCore import Qt, QLocale, QSize
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,
    QListWidget,QListWidgetItem,QCheckBox,QComboBox,QDialogButtonBox,QAbstractItemView)


def country(cc):
    area=QLocale.codeToTerritory(cc)
    if area==QLocale.AnyTerritory:return cc
    name=QLocale('zh_CN').territoryToString(area)
    return cc+'  '+{'JP':'日本','KR':'韩国','SG':'新加坡','US':'美国','HK':'中国香港','TW':'中国台湾',
        'TH':'泰国','VN':'越南','CA':'加拿大','DE':'德国','FR':'法国','GB':'英国','IN':'印度',
        'CN':'中国','AU':'澳大利亚','RU':'俄罗斯','ID':'印度尼西亚','MY':'马来西亚'}.get(cc,name)


def choose(parent,title,items,current,platform=None):
    dlg=QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(450,510)
    box=QVBoxLayout(dlg)
    extra=QHBoxLayout()
    box.addLayout(extra)
    listing=QListWidget()
    listing.setSelectionMode(QAbstractItemView.NoSelection)
    listing.setAlternatingRowColors(True)
    box.addWidget(listing,1)
    for key,text in items.items():
        item=QListWidgetItem(text)
        item.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked if key in current else Qt.Unchecked)
        item.setData(Qt.UserRole,key)
        item.setSizeHint(item.sizeHint().expandedTo(QSize(100,34)))
        listing.addItem(item)
    def mark(mode):
        for i in range(listing.count()):
            item=listing.item(i)
            yes=item.checkState()==Qt.Checked
            item.setCheckState(Qt.Checked if mode=='全选' or (mode=='反选' and not yes) else Qt.Unchecked)
    for mode in ('全选','反选','清空'):
        b=QPushButton(mode)
        b.clicked.connect(lambda _,m=mode:mark(m))
        extra.addWidget(b)
    if platform is not None:
        how=QComboBox()
        how.addItems(['所选平台全部满足','所选平台任一满足'])
        how.setCurrentIndex(int(not platform[0]))
        box.addWidget(how)
        evidence=QComboBox()
        evidence.addItems(['仅地区接口或片页通过','也接受页面正常且地区匹配（推断）','也接受仅可达'])
        evidence.setCurrentIndex(platform[1])
        box.addWidget(evidence)
    hint=QLabel('清空后不限制平台。仅筛选新版有实测耗时的结果，不保证登录或播放。' if platform is not None else '清空后恢复全部地区。')
    hint.setWordWrap(True)
    box.addWidget(hint)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('应用')
    buttons.button(QDialogButtonBox.Cancel).setText('取消')
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    box.addWidget(buttons)
    if not dlg.exec():return None
    keys={listing.item(i).data(Qt.UserRole) for i in range(listing.count()) if listing.item(i).checkState()==Qt.Checked}
    if platform is not None:return keys,how.currentIndex()==0,evidence.currentIndex()
    return keys if len(keys)<len(items) else set()

