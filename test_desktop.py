import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import desktop as d
import workbench as wb
import probe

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

