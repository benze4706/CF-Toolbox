"""Optional per-user deployment from the unpacked Windows preview."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PySide6.QtWidgets import (QApplication,QWizard,QWizardPage,QLineEdit,QLabel,
    QVBoxLayout,QHBoxLayout,QPushButton,QCheckBox,QFileDialog,QMessageBox)

BASE=Path(__file__).resolve().parent

def install(source, dest, progress):
    dest=dest.resolve()
    if source==dest or source in dest.parents:
        raise ValueError('请选择解压目录以外的位置')
    if dest.exists():
        raise ValueError('目标目录已存在。为保留旧文件，请指定新目录。')
    files=json.loads((source/'package.json').read_text('utf8'))
    dest.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(dest.parent).free<sum((source/p).stat().st_size for p in files):
        raise OSError('可用空间不足')
    with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
        tree=Path(staging)/'app'
        for index,(name,digest) in enumerate(files.items()):
            src=(source/name).resolve()
            target=(tree/name).resolve()
            if source not in src.parents or tree not in target.parents or name=='portable.flag':
                raise ValueError('清单中含无效文件路径')
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,target)
            if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                raise ValueError('安装文件校验失败，请重新解压')
            if index%25==0:progress(index,len(files))
        tree.rename(dest)

def shortcut(dest):
    script="""$ErrorActionPreference='Stop'
$path=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'CF Toolbox Preview.lnk'
if(Test-Path -LiteralPath $path){throw 'Shortcut exists'}
$link=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
$link.WorkingDirectory=$env:CF_PREVIEW_FOLDER
$link.TargetPath=Join-Path $env:CF_PREVIEW_FOLDER 'Start-CF.bat'
$link.Save()"""
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',script],check=True,
        env=dict(os.environ,CF_PREVIEW_FOLDER=str(dest)),timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)

class Installer(QWizard):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('安装 CF Toolbox · v1.1 预览版')
        self.setWizardStyle(QWizard.ModernStyle)
        self.resize(625,345)
        page=QWizardPage()
        page.setTitle('选择安装位置')
        page.setSubTitle('仅为当前用户安装，自动创建新目录。不会覆盖 v1.0。')
        box=QVBoxLayout(page)
        line=QHBoxLayout()
        self.path=QLineEdit(str(Path(os.environ['LOCALAPPDATA'])/'Programs'/'CF-Toolbox-Preview'))
        line.addWidget(self.path)
        browse=QPushButton('浏览…')
        browse.clicked.connect(self.choose)
        line.addWidget(browse)
        box.addLayout(line)
        self.link=QCheckBox('创建桌面快捷方式')
        self.link.setChecked(True)
        box.addWidget(self.link)
        size=sum((BASE/p).stat().st_size for p in json.loads((BASE/'package.json').read_text('utf8')))
        box.addWidget(QLabel(f'需要约 {size/1048576:.0f} MB。历史记录独立保存在本机用户数据目录。'))
        self.status=QLabel('可更改盘符和文件夹。目标文件夹必须尚未创建。')
        box.addWidget(self.status)
        self.addPage(page)
        self.setButtonText(QWizard.FinishButton,'开始安装')
        self.setButtonText(QWizard.CancelButton,'取消')

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,'选择安装位置')
        if path:self.path.setText(str(Path(path)/'CF-Toolbox-Preview'))

    def progress(self,n,total):
        self.status.setText(f'正在复制并校验文件  {n}/{total}')
        QApplication.processEvents()

    def accept(self):
        dest=Path(self.path.text()).resolve()
        self.setEnabled(False)
        try:install(BASE,dest,self.progress)
        except (OSError,ValueError) as e:
            self.setEnabled(True)
            self.status.setText('安装未完成')
            QMessageBox.warning(self,'安装失败',str(e))
            return
        note=''
        if self.link.isChecked():
            try:shortcut(dest)
            except (OSError,subprocess.SubprocessError):
                note='\n快捷方式已存在或创建失败。'
        QMessageBox.information(self,'安装完成',f'请运行 {dest / "Start-CF.bat"}'+note)
        super().accept()

if __name__=='__main__':
    app=QApplication(sys.argv)
    window=Installer()
    window.show()
    sys.exit(app.exec())

