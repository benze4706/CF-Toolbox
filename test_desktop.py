import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import desktop as d
import workbench as wb
import probe
import cleanup_data
import core_setup

app=d.QApplication.instance() or d.QApplication([])
app.setStyle('Fusion')

class Preview(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        self.enterContext(patch.object(wb,'BASE',self.p))
        (self.p/'portable.flag').touch()
        self.w=d.Window()
        self.w.show()
        self.w.sources={'https://example.org/list':dict(group='hk',enabled=True)}
        self.fetch=self.enterContext(patch.object(d.downloads,'fetch',
            return_value=({'1.1.1.1:443','8.8.8.8:8443'},[])))
        self.probe=self.enterContext(patch.object(probe,'probe',return_value=(38,'HKG')))

    def tearDown(self):
        self.w.close()
        app.processEvents()

    def wait(self):
        end=time.monotonic()+8
        while self.w.worker:
            app.processEvents()
            time.sleep(.01)
            self.assertLess(time.monotonic(),end)
        app.processEvents()

    def run_job(self,mode):
        self.w.start(mode)
        self.wait()

    def test_reuse_and_preview(self):
        w=self.w
        self.run_job('拉取')
        self.assertEqual(self.probe.call_count,0)
        self.run_job('一键优选')
        self.assertEqual((self.fetch.call_count,self.probe.call_count),(1,4))
        self.assertEqual(len(w.results.items.rows),2)
        w.goto(2)
        self.assertEqual(len(w.nodes_table.items.rows),2)
        self.assertEqual(w.nodes_table.items.rows[0][1:3],['HKG',38])
        w.results.selectRow(0)
        w.preview()
        self.assertEqual(len(w.nodes_table.items.rows),1)
        w.retest()
        self.wait()
        self.assertEqual(len(w.last.rows),1)
        self.assertEqual(len(w.batch.tags),2)

    def test_network_and_restart(self):
        self.run_job('一键优选')
        self.run_job('拉取')
        self.w.network.setText('B')
        self.w.switch()
        self.assertFalse(self.w.batch.tags)
        self.w.network.setText('默认网络')
        self.w.switch()
        self.w.close()
        self.w=d.Window()
        self.assertEqual(len(self.w.last.rows),2)
        self.assertEqual(len(self.w.timeline.items.rows),2)
        self.w.timeline.selectRow(1)
        self.w.restore()
        self.wait()
        self.assertEqual(self.w.stack.currentIndex(),1)

    def test_migration(self):
        self.run_job('一键优选')
        root=self.w.root
        second=wb.Archive(self.p)
        before={p:p.read_bytes() for p in (root/'results').rglob('*') if p.is_file()}
        self.assertIn('已导入 1',second.migrate(root,self.w.stop))
        self.assertIn('重复 1',second.migrate(root,self.w.stop))
        self.assertTrue(all(p.read_bytes()==v for p,v in before.items()))
        second.backup(self.p/'backup.db')
        self.assertTrue((self.p/'backup.db').stat().st_size)

    def test_mixed(self):
        w=self.w
        w.node_mode.setCurrentIndex(1)
        w.core.setText(__file__)
        uid=str(uuid.uuid4())
        w.input.setPlainText(f'vless://{uid}@example.org:443?security=tls&type=ws\nbad://{uid}')
        with patch('node_engine.channels',side_effect=RuntimeError()):
            w.run_nodes()
            self.wait()
        self.assertEqual([r[6] for r in w.node_rows.values()],['失败','失败'])
        self.assertTrue(all(uid.encode() not in f.read_bytes() for f in w.root.rglob('*') if f.is_file()))

    def test_download(self):
        tag='v1.1.0'
        stop=threading.Event()
        name='CF-Toolbox-v1.1.0-Windows-x64.zip'
        url=wb.PROJECT+'/releases/download/'+tag+'/'+name
        digest='sha256:'+hashlib.sha256(b'test').hexdigest()
        data=json.dumps(dict(tag_name=tag,assets=[dict(browser_download_url=url,digest=digest)])).encode()
        with patch.object(d.downloads,'download',side_effect=[data,data,b'test',data,b'wrong']):
            self.assertTrue(wb.check_update('system',stop)[1])
            path=wb.get_asset(tag,True,'system',stop,self.p)
            self.assertEqual(path.read_bytes(),b'test')
            with self.assertRaises(ValueError):wb.get_asset(tag,True,'system',stop,self.p)
            self.assertEqual(path.read_bytes(),b'test')

    def test_older(self):
        self.w.channel.setCurrentIndex(0)
        with patch.object(d.downloads,'download',return_value=b'{"tag_name":"v1.0"}'):
            self.w.update_check()
            self.wait()
            self.assertIn('无需更新',self.w.status.text())

    def test_install(self):
        import install_preview
        source=self.p/'payload'
        source.mkdir()
        (source/'a').write_bytes(b'test')
        (source/'Data').mkdir()
        (source/'Data'/'private').write_bytes(b'private')
        (source/'package.json').write_text(json.dumps({'a':hashlib.sha256(b'test').hexdigest()}))
        dest=self.p/'安装 目录'/'CF'
        install_preview.install(source,dest,lambda *_:None)
        self.assertEqual((dest/'a').read_bytes(),b'test')
        self.assertFalse((dest/'Data').exists())
        with self.assertRaises(ValueError):install_preview.install(source,dest,lambda *_:None)
        (source/'a').write_bytes(b'changed')
        with self.assertRaises(ValueError):install_preview.install(source,self.p/'bad',lambda *_:None)
        self.assertFalse((self.p/'bad').exists())
        (source/'package.json').write_text(json.dumps({'a':'not-a-sha256'}))
        with self.assertRaises(ValueError):install_preview.install(source,self.p/'bad2',lambda *_:None)
        (source/'a').write_bytes(b'test')
        (source/'package.json').write_text(json.dumps({'a':hashlib.sha256(b'test').hexdigest()}))
        old=Path.cwd()
        try:
            os.chdir(self.p)
            install_preview.install(Path('payload'),Path('relative install')/'CF',lambda *_:None)
        finally:
            os.chdir(old)
        self.assertEqual((self.p/'relative install'/'CF'/'a').read_bytes(),b'test')
        (source/'package.json').write_text(json.dumps({'../escape':hashlib.sha256(b'test').hexdigest()}))
        with self.assertRaises(ValueError):install_preview.install(source,self.p/'bad3',lambda *_:None)

    def test_invalid_domain(self):
        self.w.host.setText('invalid.example/abc')
        self.w.start('一键优选')
        self.assertFalse(self.fetch.called)
        self.assertIsNone(self.w.worker)

    def test_cancel(self):
        with patch.object(d.downloads,'fetch',side_effect=lambda u,p,s:(s.wait(.2),[])):
            self.w.start('拉取')
            self.w.stop.set()
            self.wait()
            self.assertFalse(self.w.db.history())
            self.assertTrue(self.w.network.isEnabled())

    def test_ui_install(self):
        import install_preview
        (self.p/'package.json').write_text('{}')
        with patch.object(install_preview,'BASE',self.p),patch.dict(os.environ,LOCALAPPDATA=str(self.p)):
            wizard=install_preview.Installer()
            wizard.show()
            app.processEvents()
            self.assertTrue(wizard.path.text().endswith('CF-Toolbox-Preview'))
            wizard.close()

    def test_preview_update_channel(self):
        stop=threading.Event()
        releases=[
            dict(tag_name='v1.0.0',prerelease=False,draft=False,body='stable'),
            dict(tag_name='v1.1.0-alpha.6',prerelease=True,draft=False,body='old'),
            dict(tag_name='v1.1.0-alpha.7',prerelease=True,draft=False,body='new'),
            dict(tag_name='v1.1.0-alpha.10',prerelease=True,draft=True,body='draft'),
        ]
        data=json.dumps(releases).encode()
        with patch.object(wb.downloads,'download',return_value=data):
            tag,newer,body=wb.check_update('system',stop,'preview')
        self.assertEqual((tag,newer,body),('v1.1.0-alpha.7',True,'new'))
        self.assertGreater(wb.version_key('v1.1.0-alpha.10'),wb.version_key('v1.1.0-alpha.3'))
        self.assertGreater(wb.version_key('v1.1.0-beta.1'),wb.version_key('v1.1.0-alpha.99'))
        self.assertGreater(wb.version_key('v1.1.0'),wb.version_key('v1.1.0-rc.99'))
        tag='v1.1.0-alpha.7'
        name=f'CF-Toolbox-{tag}-Windows-x64.zip'
        url=wb.PROJECT+'/releases/download/'+tag+'/'+name
        digest='sha256:'+hashlib.sha256(b'preview').hexdigest()
        meta=json.dumps(dict(tag_name=tag,prerelease=True,draft=False,
            assets=[dict(browser_download_url=url,digest=digest)])).encode()
        with patch.object(wb.downloads,'download',side_effect=[meta,b'preview']):
            path=wb.get_asset(tag,True,'system',stop,self.p/'updates')
        self.assertEqual(path.read_bytes(),b'preview')

    def test_node_history_and_filter(self):
        w=self.w
        w.node_mode.setCurrentIndex(1)
        w.core.setText(__file__)
        uid=str(uuid.uuid4())
        w.input.setPlainText(f'vless://{uid}@example.org:443?security=tls&type=ws')
        def fake_run(items,exe,services,stop,events):
            for label,_ in items:
                events.put(('running',[label]))
                events.put(('row',[label,'1.1.1.1','HKG','Example Org',77,'']+['未测']*len(d.node_engine.SERVICES)))
            events.put(('done',None))
        with patch('node_engine.run',side_effect=fake_run):
            w.run_nodes()
            self.wait()
        runs=w.db.node_history(w.active)
        self.assertEqual(len(runs),1)
        self.assertEqual(runs[0][5:7],(1,1))
        self.assertNotIn(uid.encode(),w.db.file.read_bytes())
        w.history_kind.setCurrentIndex(2)
        app.processEvents()
        self.assertEqual(len(w.timeline.items.rows),1)
        w.history_search.setText('不存在的网络')
        app.processEvents()
        self.assertEqual(len(w.timeline.items.rows),0)
        w.history_search.setText('节点检测')
        app.processEvents()
        self.assertEqual(len(w.timeline.items.rows),1)
        w.timeline.selectRow(0)
        w.restore()
        app.processEvents()
        self.assertEqual(w.stack.currentIndex(),2)
        self.assertEqual(len(w.node_rows),1)
        self.assertFalse(w.live)
        self.assertIn('不包含原始分享链接',w.detail.text())

    def test_theme_channel_and_config_recovery(self):
        w=self.w
        w.theme.setCurrentIndex(1)
        w.channel.setCurrentIndex(1)
        self.assertTrue(w.save())
        self.assertIn('#0d1b2a',w.styleSheet())
        w.close()
        w=d.Window()
        self.assertEqual((w.theme.currentIndex(),w.channel.currentIndex()),(1,1))
        self.assertIn('#0d1b2a',w.styleSheet())
        w.close()
        data_root=self.p/'Data'
        (data_root/'settings.json').write_text('{bad',encoding='utf8')
        (data_root/'sources.json').write_text('[]',encoding='utf8')
        w=d.Window()
        self.w=w
        self.assertEqual(w.host.text(),'www.cloudflare.com')
        self.assertGreaterEqual(len(w.config_warnings),2)
        self.assertTrue(list(data_root.glob('settings.json.corrupt-*')))
        self.assertTrue(list(data_root.glob('sources.json.corrupt-*')))
        self.assertIsInstance(json.loads((data_root/'settings.json').read_text('utf8')),dict)
        self.assertIsInstance(json.loads((data_root/'sources.json').read_text('utf8')),dict)

    def test_kernel_controls_and_rollback(self):
        w=self.w
        target=str(self.p/'xray.exe')
        with patch.object(d.core_setup,'install',return_value=target):
            w.install_core()
            self.wait()
        self.assertEqual(w.core.text(),target)
        rolled=str(self.p/'xray.previous.exe')
        with patch.object(d.core_setup,'rollback',return_value=rolled):
            w.rollback_core()
            self.wait()
        self.assertEqual(w.core.text(),rolled)
        dest=self.p/'kernel'/'bin'/'xray'
        dest.mkdir(parents=True)
        (dest/'xray.exe').write_bytes(b'current')
        (dest/'xray.previous.exe').write_bytes(b'previous')
        fake=SimpleNamespace(returncode=0,stdout=b'Xray 1.0')
        with patch.object(core_setup,'ROOT',self.p/'kernel'),patch.object(core_setup.subprocess,'run',return_value=fake):
            core_setup.rollback()
        self.assertEqual((dest/'xray.exe').read_bytes(),b'previous')
        self.assertEqual((dest/'xray.previous.exe').read_bytes(),b'current')

    def test_cleanup_removes_preview_updates(self):
        root=self.p/'cleanup'
        updates=root/'Updates'
        updates.mkdir(parents=True)
        names=['CF-Toolbox-v1.1.0-alpha.3-Setup-x64.exe','CF-Toolbox-v1.1.0-Windows-x64.zip',
               'CF-Toolbox-v1.1.0-alpha.4-Setup-x64.part','keep.txt']
        for name in names:(updates/name).write_bytes(b'x')
        cleanup_data.clean(root)
        self.assertEqual(sorted(p.name for p in updates.iterdir()),['keep.txt'])

    def test_history_database_recovery(self):
        self.w.close()
        root=self.p/'Data'
        (root/'history.sqlite3').write_bytes(b'not a sqlite database')
        self.w=d.Window()
        self.assertTrue(self.w.db.recovered)
        self.assertTrue(list(root.glob('history.sqlite3.corrupt-*')))
        self.assertTrue(any('历史数据库损坏' in item for item in self.w.config_warnings))
        self.assertEqual(self.w.db.history(),[])

    def test_navigation_and_idle_controls(self):
        w=self.w
        data_button=w.group.button(4)
        settings_button=w.group.button(5)
        self.assertGreater(settings_button.y(),data_button.y())
        self.assertLess(settings_button.y()-data_button.y(),80)
        self.assertFalse(w.cancel.isVisible())
        self.assertFalse(w.progress.isVisible())
        self.assertFalse(w.open_history_button.isEnabled())
        self.assertEqual(w.timeline.empty_title,'还没有历史记录')

    def test_history_selection_and_empty_filter(self):
        w=self.w
        self.run_job('一键优选')
        self.assertEqual(len(w.timeline.items.rows),1)
        self.assertFalse(w.open_history_button.isEnabled())
        w.timeline.selectRow(0)
        app.processEvents()
        self.assertTrue(w.open_history_button.isEnabled())
        w.history_search.setText('不存在的记录')
        app.processEvents()
        self.assertEqual(w.timeline.empty_title,'没有符合条件的记录')
        self.assertFalse(w.open_history_button.isEnabled())
        w.history_search.setText('')
        app.processEvents()
        self.assertEqual(len(w.timeline.items.rows),1)

    def test_task_controls_visible_while_running(self):
        w=self.w
        with patch.object(d.downloads,'fetch',side_effect=lambda u,p,s:(s.wait(.2),[])):
            w.start('拉取')
            app.processEvents()
            self.assertTrue(w.cancel.isVisible())
            self.assertTrue(w.cancel.isEnabled())
            self.assertTrue(w.progress.isVisible())
            w.stop.set()
            self.wait()
        self.assertFalse(w.cancel.isVisible())
        self.assertFalse(w.progress.isVisible())

    def test_quiet_save_keeps_status(self):
        w=self.w
        w.status.setText('保持状态')
        self.assertTrue(w.save(True))
        self.assertEqual(w.status.text(),'保持状态')
        self.assertTrue(w.save())
        self.assertEqual(w.status.text(),'设置已保存')

    def test_control_assets_and_speed_labels(self):
        w=self.w
        assets=Path(d.__file__).resolve().parent/'assets'
        for name in ('chevron-down-light.png','chevron-up-light.png',
                     'chevron-down-dark.png','chevron-up-dark.png'):
            self.assertTrue((assets/name).is_file(),name)
        self.assertIn('chevron-down-light.png',w.styleSheet())
        self.assertIn('chevron-up-light.png',w.styleSheet())
        self.assertIn('QSpinBox::up-arrow',w.styleSheet())
        labels=[item.text() for item in w.findChildren(d.QLabel)]
        for text in ('协议','抽样数量','端口','并发'):
            self.assertIn(text,labels)
        self.assertEqual((w.version.currentText(),w.count.value(),w.port.value(),w.workers.value()),
                         ('IPv4',500,443,50))
        self.assertLessEqual(w.workers.width(),90)
        self.assertLessEqual(w.port.width(),112)
        w.theme.setCurrentIndex(1)
        self.assertTrue(w.save(True))
        self.assertIn('chevron-down-dark.png',w.styleSheet())

    def test_speed_settings_and_custom_measure(self):
        w=self.w
        self.assertIn('每入口 2 次',w.method_hint.text())
        self.assertIn('单次超时 4 秒',w.method_hint.text())
        self.assertIn('/cdn-cgi/trace',w.method_hint.text())
        self.assertIn('不检测代理节点',w.method_hint.text())
        dialog=d.SpeedSettingsDialog(w,4,2)
        self.assertEqual(dialog.values(),(4,2))
        dialog.timeout.setValue(7)
        dialog.attempts.setValue(3)
        self.assertEqual(dialog.values(),(7,3))
        with patch.object(d.SpeedSettingsDialog,'exec',return_value=d.QDialog.DialogCode.Accepted), \
             patch.object(d.SpeedSettingsDialog,'values',return_value=(7,3)):
            w.speed_settings()
        self.assertEqual((w.options['probe_timeout'],w.options['probe_attempts']),(7,3))
        self.assertIn('每入口 3 次',w.method_hint.text())
        self.assertIn('单次超时 7 秒',w.method_hint.text())
        self.run_job('一键优选')
        self.assertEqual(self.probe.call_count,6)
        self.assertEqual(self.probe.call_args.args[2],7)
        with patch.object(probe,'probe',return_value=(20,'HKG')) as measured:
            result=probe.measure('1.1.1.1:443','example.com',None,threading.Event(),timeout=2,attempts=3)
        self.assertEqual(result,('1.1.1.1:443','HKG',20))
        self.assertEqual(measured.call_count,3)
        measured.assert_called_with('1.1.1.1:443','example.com',2)

    def test_official_sample_dialog(self):
        w=self.w
        dialog=d.SampleSettingsDialog(w,500,4,443)
        self.assertEqual(dialog.values(),(500,4,443))
        dialog.count.setValue(1234)
        dialog.version.setCurrentIndex(1)
        dialog.port.setValue(2053)
        self.assertEqual(dialog.values(),(1234,6,2053))
        with patch.object(d.SampleSettingsDialog,'exec',return_value=d.QDialog.DialogCode.Accepted), \
             patch.object(d.SampleSettingsDialog,'values',return_value=(1234,6,2053)), \
             patch.object(w,'start') as started:
            w.sample_settings()
        self.assertEqual((w.count.value(),4+2*w.version.currentIndex(),w.port.value()),(1234,6,2053))
        started.assert_called_once_with('官方随机')

    def test_node_formats_naming(self):
        uid=str(uuid.uuid4())
        self.assertEqual(d.cfg.DEFAULT['node_name_template'],d.node_formats.DEFAULT_NAME_TEMPLATE)
        link=f'vless://{uid}@example.org:443?security=tls&type=ws&path=%2Fws#OldName'
        renamed=d.node_formats.rename(link,'香港-01 · HKG→HK · 813ms')
        self.assertEqual(d.node_formats.remark(renamed),'香港-01 · HKG→HK · 813ms')
        self.assertEqual(d.node_formats.convert(renamed)[0],d.node_formats.convert(link)[0])
        vm=dict(v='2',add='example.org',port='443',id=uid,net='ws',tls='tls',path='/ws',ps='OldVM')
        vm_link='vmess://'+d.node_formats.encode(json.dumps(vm))
        renamed_vm=d.node_formats.rename(vm_link,'CF-02 · NRT→JP · 765ms')
        self.assertEqual(d.node_formats.remark(renamed_vm),'CF-02 · NRT→JP · 765ms')
        self.assertEqual(d.node_formats.convert(renamed_vm)[0],d.node_formats.convert(vm_link)[0])
        self.assertEqual(d.node_formats.format_name(d.node_formats.DEFAULT_NAME_TEMPLATE,
            dict(name='香港节点',colo='HKG',country='HK',ms='813'),1),'香港节点-01 · HKG→HK · 813ms')
        with self.assertRaises(ValueError):d.node_formats.format_name('{unknown}',{},1)

    def test_node_naming_dialog_and_copy(self):
        w=self.w
        uid=str(uuid.uuid4())
        link=f'vless://{uid}@example.org:443?security=tls&type=ws#香港节点'
        w.live={'43.174.195.1:443':link,'35.189.187.249:443':link}
        w.live_names={'43.174.195.1:443':'香港节点','35.189.187.249:443':'香港节点'}
        w.node_rows={
            '43.174.195.1:443':['43.174.195.1:443','NRT','594','104.28.157.42','JP',765,'成功',''],
            '35.189.187.249:443':['35.189.187.249:443','TPE','602','104.28.159.154','TW',812,'成功',''],
        }
        w.refresh_nodes()
        w.copy_nodes()
        copied=app.clipboard().text().splitlines()
        self.assertEqual([d.node_formats.remark(item) for item in copied],
                         ['香港节点-01 · NRT→JP · 765ms','香港节点-02 · TPE→TW · 812ms'])
        self.assertTrue(all(d.node_formats.convert(item)[0]==d.node_formats.convert(link)[0] for item in copied))
        dialog=d.NodeNamingDialog(w,d.node_formats.DEFAULT_NAME_TEMPLATE)
        dialog.template.setText('CF-{seq} · {country}出 · {ms}ms')
        self.assertEqual(dialog.preview.text(),'CF-01 · HK出 · 813ms')
        self.assertTrue(dialog.save_button.isEnabled())
        dialog.template.setText('{unknown}')
        self.assertFalse(dialog.save_button.isEnabled())
        self.assertIn('模板不可用',dialog.error.text())
        dialog.reset_default()
        self.assertEqual(dialog.values(),d.node_formats.DEFAULT_NAME_TEMPLATE)
        with patch.object(d.NodeNamingDialog,'exec',return_value=d.QDialog.DialogCode.Accepted), \
             patch.object(d.NodeNamingDialog,'values',return_value='CF-{seq} · {country}出 · {ms}ms'):
            w.node_naming()
        self.assertEqual(w.options['node_name_template'],'CF-{seq} · {country}出 · {ms}ms')
        w.copy_nodes()
        copied=app.clipboard().text().splitlines()
        self.assertEqual([d.node_formats.remark(item) for item in copied],
                         ['CF-01 · JP出 · 765ms','CF-02 · TW出 · 812ms'])
        w.options['node_name_template']='CF节点'
        w.copy_nodes()
        copied=app.clipboard().text().splitlines()
        self.assertEqual([d.node_formats.remark(item) for item in copied],['CF节点','CF节点 · 2'])

    def test_screens(self):
        self.run_job('一键优选')
        for i in range(6):
            self.w.goto(i)
            app.processEvents()
            self.assertEqual(self.w.stack.currentIndex(),i)
            if os.getenv('CAPTURE'):
                self.w.grab().save(str(Path(os.environ['CAPTURE']) / f'preview{i}.png'))

if __name__=='__main__':
    unittest.main()

