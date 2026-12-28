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

    def wait_tables(self,*tables):
        end=time.monotonic()+6
        while any(table.items.pending for table in tables):
            app.processEvents()
            time.sleep(.005)
            self.assertLess(time.monotonic(),end)

    def run_job(self,mode):
        self.w.start(mode)
        self.wait()

    def test_url_source_dialog_and_fetch(self):
        w=self.w
        w.goto(4)
        src='https://example.org/asia.txt'
        original='https://example.org/list'
        w.sources[original]['enabled']=False
        file=self.p/'urls.txt'
        file.write_text('# list\n'+original+'\n'+src,encoding='utf-8-sig')
        def submit(dialog):
            dialog.group.setCurrentText('日本')
            dialog.urls.setPlainText(src)
            with patch.object(d.QFileDialog,'getOpenFileName',return_value=(str(file),'')):
                dialog.read_file()
            dialog.submit()
            self.assertIn('跳过重复 2',dialog.summary)
            return dialog.result()
        with patch.object(d.SourceDialog,'exec',submit):w.url_button.click()
        self.assertEqual(w.view.currentIndex(),1)
        self.assertTrue(w.remove_button.isVisible())
        self.assertEqual(self.fetch.call_count,0)
        self.assertEqual(w.sources[src],dict(group='jp',enabled=True))
        self.assertEqual(w.sources[original],dict(group='hk',enabled=False))
        self.assertEqual(d.cfg.load_sources_safe()[0],w.sources)
        self.run_job('拉取')
        self.assertEqual(self.fetch.call_count,1)
        self.assertEqual(self.fetch.call_args.args[0],src)
        w.lookup.setText('asia.txt')
        w.pool.selectRow(0)
        with patch.object(d.QMessageBox,'question',return_value=d.QMessageBox.Yes):
            w.remove_sources()
        self.assertNotIn(src,d.cfg.load_sources_safe()[0])
        self.assertEqual(len(w.batch.tags),2)

    def test_url_source_rejects_invalid_and_preserves_state(self):
        w=self.w
        before=w.sources.copy()
        dialog=d.SourceDialog(w)
        for url in ('ftp://example.org/a','https://localhost/a','https://127.0.0.1/a',
                    'https://[broken','https://example.org:99999/a','https://example.org/a?q=1',
                    'https://example.org/a b','https://example.org/a#part'):
            dialog.urls.setPlainText('https://example.org/new\n'+url)
            dialog.submit()
            self.assertIn('第 2 行',dialog.feedback.text())
            self.assertNotIn(url,dialog.feedback.text())
            self.assertEqual(w.sources,before)
        dialog.urls.setPlainText('https://example.org/new')
        with patch.object(d.cfg,'save',side_effect=OSError):
            dialog.submit()
        self.assertIn('保存失败',dialog.feedback.text())
        self.assertEqual(w.sources,before)
        self.assertEqual(dialog.result(),0)

    def test_single_pull_entry(self):
        w=self.w
        buttons=w.findChildren(d.QPushButton)
        for name in ('仅拉取','一键优选'):
            found=[b for b in buttons if b.text()==name]
            self.assertEqual(len(found),1)
            self.assertTrue(w.stack.widget(1).isAncestorOf(found[0]))
        next(b for b in buttons if b.text()=='前往优选测速').click()
        self.assertEqual(w.stack.currentIndex(),1)
        self.assertIsNone(w.worker)

    def test_large_batch_progress_and_cached_tables(self):
        w=self.w
        def simulate(old,mode,options,sources,group,arg,stop,emit):
            batch=d.jobs.Batch(meta=dict(mode=mode,network=w.active,attempted=10000))
            emit('begin',10000)
            for i in range(10000):
                key=f'192.0.2.1:{i+1}'
                batch.tags[key]={'本地'}
                if i%20==0:emit('status',str(i))
                if i%2:emit('failed',(key,'timeout'))
                else:
                    batch.rows.append((key,'HKG',i))
                    emit('row',batch.rows[-1])
            emit('batch',(batch,'完成'))
        with patch.object(d.jobs,'run',simulate),patch.object(w.db,'load',side_effect=AssertionError), \
             patch.object(w,'apply_theme',side_effect=AssertionError):
            w.start('一键优选')
            w.worker.join(6)
            self.assertFalse(w.worker.is_alive())
            self.assertLess(w.messages.qsize(),100)
            w.poll()
        self.assertEqual(w.attempted,10000)
        self.assertEqual(len(w.results.items.rows),5000)
        self.assertEqual(len(w.pool.items.rows),10000)
        with patch.object(d,'candidate_rows',side_effect=AssertionError),patch.object(d,'iprows',side_effect=AssertionError):
            w.lookup.setText(':10000')
            w.search.setText(':9999')
            self.wait_tables(w.pool,w.results)
            self.assertEqual(len(w.pool.items.rows),1)
            self.assertEqual(len(w.results.items.rows),1)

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
        tag='v1.3.0'
        stop=threading.Event()
        name='CF-Toolbox-v1.3.0-Windows-x64.zip'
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

    def test_speed_pause_resume_no_repeats(self):
        w=self.w
        self.run_job('拉取')
        w.workers.setValue(1)
        entered=threading.Event()
        release=threading.Event()
        seen=[]
        def measure(ip,*args):
            seen.append(ip)
            entered.set()
            release.wait(3)
            return ip,'HKG',23
        with patch.object(probe,'measure',side_effect=measure):
            try:
                w.start('一键优选')
                self.assertTrue(entered.wait(3))
                self.assertTrue(w.pause.isVisible())
                w.pause.click()
                self.assertFalse(w.stop.paused.is_set())
                release.set()
                self.assertTrue(w.stop.paused.wait(3))
                w.poll()
                self.assertIn('已暂停',w.status.text())
                self.assertEqual(len(seen),1)
                w.pause.click()
                self.wait()
            finally:
                release.set()
                if w.worker:w.stop.set();self.wait()
        self.assertEqual(len(seen),2)
        self.assertEqual(set(seen),set(w.batch.tags))
        self.assertEqual(len(w.last.rows),2)
        self.assertFalse(w.pause.isVisible())

    def test_stop_during_pause_keeps_speed_results(self):
        w=self.w
        self.run_job('拉取')
        w.workers.setValue(1)
        def measure(ip,*args):
            w.stop.ready.clear()
            return ip,'HKG',11
        with patch.object(probe,'measure',side_effect=measure):
            w.start('一键优选')
            try:
                self.assertTrue(w.stop.paused.wait(3))
                w.cancel.click()
            finally:
                w.stop.set()
                self.wait()
        self.assertTrue(w.batch.meta['cancelled'])
        self.assertEqual(len(w.last.rows),1)
        self.assertTrue(w.stop.ready.is_set())
        self.run_job('一键优选')
        self.assertEqual(len(w.last.rows),2)

    def test_node_pause_at_batch_boundary(self):
        from contextlib import contextmanager
        stop=d.TaskStop()
        events=d.queue.Queue()
        batches=[]
        items=[(str(i),{}) for i in range(11)]
        @contextmanager
        def channels(exe,batch,stop):
            batches.append(len(batch))
            yield range(len(batch))
            if len(batches)==1:stop.ready.clear()
        with patch.object(d.node_engine,'channels',channels),patch.object(d.node_engine,'check',side_effect=lambda item,*args:item[0]):
            worker=d.launch(d.node_engine.run,items,'',set(),stop,events)
            try:
                self.assertTrue(stop.paused.wait(3))
                self.assertEqual(batches,[10])
                stop.ready.set()
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(batches,[10,1])
                rows=[]
                while not events.empty():
                    kind,value=events.get_nowait()
                    if kind=='row':rows.append(value)
                self.assertCountEqual(rows,[str(i) for i in range(11)])
            finally:
                stop.set()
                worker.join(3)

    def test_pause_drains_parallel_requests(self):
        from tasks import bounded
        stop=d.TaskStop()
        release=threading.Event()
        started=d.queue.Queue()
        results=[]
        def fetch(i):
            started.put(i)
            release.wait(3)
            return i
        def run():
            for i,job in bounded(range(6),fetch,2,stop,pausable=True):
                results.append(job.result())
        worker=d.launch(run)
        try:
            self.assertCountEqual([started.get(timeout=3) for _ in range(2)],[0,1])
            stop.ready.clear()
            release.set()
            self.assertTrue(stop.paused.wait(3))
            self.assertCountEqual(results,[0,1])
            self.assertTrue(started.empty())
            stop.ready.set()
            worker.join(3)
            self.assertCountEqual(results,range(6))
        finally:
            release.set()
            stop.set()
            worker.join(3)

    def test_background_sort_discards_stale_results(self):
        w=self.w
        table=w.results
        rows=[(str(i),'HKG','HK',i) for i in range(10000)]
        table.show_rows(rows)
        table.selectRow(15)
        entered=threading.Event()
        release=threading.Event()
        old=d.prepare_rows
        def slow(source,order,title,predicate):
            if order==(3,False):
                entered.set()
                release.wait(3)
            return old(source,order,title,predicate)
        with patch.object(d,'prepare_rows',side_effect=slow):
            try:
                table.items.sort(3,d.Qt.AscendingOrder)
                table.items.process_table()
                self.assertTrue(entered.wait(2))
                self.assertTrue(table.items.pending)
                table.items.sort(3,d.Qt.DescendingOrder)
                self.wait_tables(table)
                self.assertEqual(table.items.rows[0][-1],9999)
                self.assertEqual(table.chosen(),[rows[15]])
            finally:
                release.set()
        table.show_rows(rows,lambda row:row[0]=='old')
        table.show_rows(rows,lambda row:row[0]=='5')
        self.wait_tables(table)
        self.assertEqual(table.items.rows,[rows[5]])

    def test_large_node_filter_gets_latest_results(self):
        w=self.w
        w.node_rows={str(i):[str(i),'—','—','—','—','—','排队中','—','',''] for i in range(10000)}
        w.refresh_nodes()
        w.set_status_filter('检测中')
        w.messages.put(('node',('running',['15','25'])))
        w.poll()
        self.wait_tables(w.nodes_table)
        self.assertEqual([r[0] for r in w.nodes_table.items.rows],['15','25'])
        self.assertEqual(w.node_count.text(),'2 / 10000')

    def test_busy_stop_and_recovery(self):
        w=self.w
        release=threading.Event()
        try:
            w.request('拉取',lambda:release.wait(5))
            self.assertTrue(all(not c.isEnabled() for c in w.task_controls))
            w.goto(4)
            self.assertTrue(w.lookup.isEnabled())
            w.cancel.click()
            self.assertTrue(w.stop.is_set())
            self.assertFalse(w.cancel.isEnabled())
            w.messages.put(('status','late progress'))
            w.poll()
            self.assertIn('正在停止',w.status.text())
        finally:
            release.set()
            self.wait()
        self.assertIn('已停止',w.status.text())
        self.assertTrue(all(c.isEnabled() for c in w.task_controls))
        self.assertFalse(w.cancel.isVisible())
        self.run_job('拉取')
        self.assertFalse(w.stop.is_set())
        self.assertEqual(len(w.batch.tags),2)

    def test_history_search_uses_snapshot(self):
        w=self.w
        self.run_job('拉取')
        with patch.object(w.db,'history',side_effect=AssertionError),patch.object(w.db,'node_history',side_effect=AssertionError):
            w.history_search.setText('默认网络')
            w.history_kind.setCurrentIndex(2)
            self.assertFalse(w.timeline.items.rows)
            w.history_kind.setCurrentIndex(1)
            self.assertEqual(len(w.timeline.items.rows),1)
        self.run_job('拉取')
        self.assertEqual(len(w.timeline.items.rows),2)

    def test_large_node_table_incremental_updates(self):
        w=self.w
        w.node_rows={str(i):[str(i),'—','—','—','—','—','排队中','—','',''] for i in range(10000)}
        w.refresh_nodes()
        table=w.nodes_table
        header=table.horizontalHeader()
        header.resizeSection(3,180)
        table.selectRow(55)
        changes=[]
        resets=[]
        table.items.dataChanged.connect(lambda a,b,*_:changes.append((a.row(),b.row())))
        table.items.modelReset.connect(lambda:resets.append(True))
        w.messages.put(('node',('running',['54','55','56','9000'])))
        w.poll()
        self.assertEqual(changes,[(54,56),(9000,9000)])
        self.assertFalse(resets)
        self.assertEqual(header.sectionSize(3),180)
        self.assertEqual(table.chosen()[0][0],'55')
        table.items.sort(0,d.Qt.DescendingOrder)
        self.wait_tables(table)
        w.messages.put(('node',('running',['99'])))
        w.poll()
        self.assertEqual(table.items.rows[changes[-1][0]][0],'99')

    def test_node_progress_keeps_visible_selection(self):
        w=self.w
        w.node_rows={k:[k,'—','—','—','—','—','排队中','—','',''] for k in ('A','B','C')}
        w.refresh_nodes()
        w.set_status_filter('排队中')
        w.nodes_table.selectRow(1)
        w.messages.put(('node',('running',['A'])))
        w.poll()
        self.assertEqual([r[0] for r in w.nodes_table.chosen()],['B'])
        w.messages.put(('node',('running',['B'])))
        w.poll()
        self.assertFalse(w.nodes_table.chosen())
        self.assertFalse(w.node_detail_button.isEnabled())
        w.clear_node_filters()
        w.nodes_table.items.sort(5,d.Qt.AscendingOrder)
        w.nodes_table.selectRow(1)
        w.node_rows['C'][5]=20
        w.update_node_rows({'C'})
        self.assertEqual(w.nodes_table.items.rows[0][0],'C')
        self.assertEqual(w.nodes_table.chosen()[0][0],'B')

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
            self.assertTrue(wizard.path.text().endswith('CF-Toolbox'))
            wizard.close()

    def test_renumbered_release(self):
        stop=threading.Event()
        items=[dict(tag_name=t) for t in ('v1.2.1','v1.2')]
        with patch.object(wb,'VERSION','1.2'),patch.object(wb.downloads,'download',return_value=json.dumps(items).encode()):
            self.assertEqual(wb.check_update('system',stop,'preview')[:2],('v1.2',False))
        with patch.object(wb,'VERSION','1.2.1'),patch.object(wb.downloads,'download',return_value=json.dumps(items[1]).encode()):
            self.assertEqual(wb.check_update('system',stop)[:2],('v1.2',False))
        self.assertGreater(wb.version_key('v1.2'),wb.version_key('v1.1.3'))

    def test_preview_update_channel(self):
        stop=threading.Event()
        releases=[
            dict(tag_name='v1.1.0',prerelease=False,draft=False,body='stable'),
            dict(tag_name='v1.3.0-alpha.1',prerelease=True,draft=False,body='old'),
            dict(tag_name='v1.3.0-alpha.2',prerelease=True,draft=False,body='new'),
            dict(tag_name='v1.3.0-alpha.10',prerelease=True,draft=True,body='draft'),
        ]
        data=json.dumps(releases).encode()
        with patch.object(wb.downloads,'download',return_value=data):
            tag,newer,body=wb.check_update('system',stop,'preview')
        self.assertEqual((tag,newer,body),('v1.3.0-alpha.2',True,'new'))
        self.assertGreater(wb.version_key('v1.1.0-alpha.10'),wb.version_key('v1.1.0-alpha.3'))
        self.assertGreater(wb.version_key('v1.1.0-beta.1'),wb.version_key('v1.1.0-alpha.99'))
        self.assertGreater(wb.version_key('v1.1.0'),wb.version_key('v1.1.0-rc.99'))
        tag='v1.3.0-alpha.2'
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
            statuses=dict.fromkeys(d.node_engine.SERVICES,'未测')
            statuses.update({'ChatGPT':'可用 · US','Claude':'受限 · CN','Gemini':'可用（推断）· US','Netflix':'仅原创 · US'})
            for label,_ in items:
                events.put(('running',[label]))
                events.put(('row',[label,'1.1.1.1','HKG','Example Org',77,'']+[statuses[name] for name in d.node_engine.SERVICES]))
            events.put(('done',None))
        with patch('node_engine.run',side_effect=fake_run):
            w.run_nodes()
            self.wait()
        runs=w.db.node_history(w.active)
        self.assertEqual(len(runs),1)
        self.assertEqual(runs[0][5:7],(1,1))
        self.assertNotIn(uid.encode(),w.db.file.read_bytes())
        row=next(iter(w.node_rows.values()))
        self.assertEqual(row[7],'60 分 · 一般')
        self.assertIn('ChatGPT：可用 · US',row[8])
        self.assertIn('Netflix：仅原创 · US',row[8])
        self.assertEqual(json.loads(row[9])[list(d.node_engine.SERVICES).index('ChatGPT')],'可用 · US')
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
        restored=next(iter(w.node_rows.values()))
        self.assertEqual(restored[7],'60 分 · 一般')
        self.assertIn('不包含原始分享链接',w.detail.text())

    def test_numeric_result_sort(self):
        model=d.Data(['评分','查询 ms'])
        model.replace([['100 分 · 优秀','1000'],['90 分 · 优秀','98'],['—','—'],['0 分 · 不可用',200]])
        model.sort(0,d.Qt.DescendingOrder)
        self.assertEqual([r[0] for r in model.rows],['100 分 · 优秀','90 分 · 优秀','0 分 · 不可用','—'])
        model.sort(1,d.Qt.AscendingOrder)
        self.assertEqual([r[1] for r in model.rows],['98',200,'1000','—'])

    def test_node_history_error_preserves_current_input(self):
        w=self.w
        w.input.setPlainText('keep')
        with patch.object(w.db,'load_nodes',side_effect=ValueError('节点历史已损坏，无法打开')),patch.object(w,'say') as say:
            w.open_node_history([1,'network','nodes'])
            say.assert_called_once_with('节点历史已损坏，无法打开')
        self.assertEqual(w.input.toPlainText(),'keep')

    def test_minimum_scores_and_reset(self):
        w=self.w
        def record(key,ai,video):
            values={'ChatGPT':ai,'Netflix':video}
            statuses=[values.get(name,'未测') for name in d.unlock_checks.SERVICE_ORDER]
            score=d.unlock_checks.score_label(statuses,values)
            return [key,'—','—','—','—','—','成功',score,'',json.dumps(statuses)]
        w.node_rows={
            'A':record('A','可用','仅原创'),
            'B':record('B','可用（推断）','可用'),
            'C':record('C','受限','未测'),
            'D':['D','—','—','—','—','—','失败','未检测','',''],
        }
        w.refresh_nodes()
        total,ai,video=w.score_limits
        def visible():return [r[0] for r in w.nodes_table.items.rows]
        total.setValue(80)
        self.assertEqual(visible(),['A','B'])
        ai.setValue(100)
        self.assertEqual(visible(),['A'])
        video.setValue(61)
        self.assertEqual(visible(),[])
        video.setValue(60)
        self.assertEqual(visible(),['A'])
        ai.setValue(80)
        w.exit_filter.setText('B')
        self.assertEqual(visible(),['B'])
        self.assertEqual(w.node_count.text(),'1 / 4')
        w.set_status_filter('失败')
        self.assertEqual(visible(),[])
        w.clear_node_filters()
        self.assertEqual(len(visible()),4)
        ai.setValue(0)
        self.assertEqual(visible(),['A','B','C'])
        video.setValue(0)
        self.assertEqual(visible(),['A','B'])
        w.node_mode.setCurrentIndex(1)
        self.assertEqual([field.value() for field in w.score_limits],[-1]*3)

    def test_minimum_scores_history_and_unrated(self):
        w=self.w
        w.node_services=['Netflix']
        statuses=['可用' if name=='ChatGPT' else '未测' for name in d.unlock_checks.SERVICE_ORDER]
        row=['A','—','—','—','—','—','成功','100 分 · 优秀','',json.dumps(statuses)]
        w.node_rows={'A':row,'B':['B']+row[1:9]+['{'],'C':['C']+row[1:8],
                     'D':['D']+row[1:9]+[json.dumps(['未测']*len(statuses))]}
        w.refresh_nodes()
        self.assertEqual(len(w.nodes_table.items.rows),4)
        w.score_limits[1].setValue(100)
        self.assertEqual(w.nodes_table.items.rows,[row])
        w.nodes_table.selectRow(0)
        dialogs=[]
        with patch.object(d.NodeDetailDialog,'exec',lambda dialog:dialogs.append(dialog)):
            w.node_details()
            breakdown=dialogs[0].breakdown
            self.assertEqual((breakdown['ai'],breakdown['video']),(100,None))
        w.score_limits[2].setValue(0)
        self.assertFalse(w.nodes_table.items.rows)
        self.assertFalse(w.node_detail_button.isEnabled())

    def test_node_score_details_and_status_filter(self):
        w=self.w
        statuses=dict.fromkeys(d.unlock_checks.SERVICE_ORDER,'未测')
        statuses.update({'ChatGPT':'可用 · US','Claude':'可用（推断）· US','Gemini':'受限 · CN','Netflix':'仅原创 · US'})
        status_list=[statuses[name] for name in d.unlock_checks.SERVICE_ORDER]
        selected=['ChatGPT','Claude','Gemini','Netflix']
        score=d.unlock_checks.score_label(status_list,selected)
        detail=d.unlock_checks.detail('Example Org',status_list,selected)
        self.assertEqual(score,'60 分 · 一般')
        breakdown=d.unlock_checks.score_breakdown(status_list,selected)
        self.assertEqual((breakdown['score'],breakdown['band'],breakdown['ai'],breakdown['video']),(60,'一般',60,60))
        w.node_rows={
            '43.174.195.1:443':['43.174.195.1:443','NRT','594','104.28.157.42','JP',765,'成功',score,detail,json.dumps(status_list,ensure_ascii=False)],
            '35.189.187.249:443':['35.189.187.249:443','TPE','602','—','—','—','排队中','—','',''],
        }
        w.refresh_nodes()
        self.assertEqual(len(w.nodes_table.items.rows),2)
        self.assertEqual(w.nodes_table.items.headers[6],'状态 ▾')
        self.assertEqual(w.nodes_table.horizontalHeader().filter_column,6)
        self.assertFalse(w.node_detail_button.isEnabled())
        captured=[action.text() for action in w.build_status_menu().actions()]
        self.assertIn('    成功',captured)
        self.assertIn('✓ 全部',captured)
        w.set_status_filter('成功')
        self.assertEqual(len(w.nodes_table.items.rows),1)
        self.assertEqual(w.nodes_table.items.headers[6],'状态（成功）')
        w.timeline.clearSelection()
        w.nodes_table.selectRow(0)
        app.processEvents()
        self.assertTrue(w.node_detail_button.isEnabled())
        self.assertIn('评分 60 分 · 一般',w.detail.text())
        row=w.nodes_table.chosen()[0]
        dialog=d.NodeDetailDialog(w,row,selected)
        self.assertEqual(dialog.breakdown['score'],60)
        self.assertEqual(dialog.breakdown['band'],'一般')
        self.assertEqual(len(dialog.table.items.rows),4)
        self.assertIn('地区接口或片页响应',str(dialog.table.items.rows))
        with patch.object(d.NodeDetailDialog,'exec',return_value=d.QDialog.DialogCode.Accepted) as shown:
            w.nodes_table.activate(None)
            shown.assert_called_once()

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

    def test_proxy_chain_download(self):
        chain=d.downloads.validate('socks5h://127.0.0.1:1081 -> http://127.0.0.1:7890')
        self.assertEqual(chain,'socks5h://127.0.0.1:1081 -> http://127.0.0.1:7890')
        config=d.downloads.proxy_config('https://github.com/XTLS/Xray-core/releases/download/v1/x.zip',chain)
        self.assertIn('preproxy = "socks5h://127.0.0.1:1081"',config)
        self.assertIn('proxy = "http://127.0.0.1:7890"',config)
        with self.assertRaises(ValueError):
            d.downloads.validate('http://127.0.0.1:7890 -> socks5h://127.0.0.1:1081')
        with self.assertRaises(ValueError):
            d.downloads.validate('socks5h://u:p@127.0.0.1:1081 -> http://127.0.0.1:7890')
        self.assertEqual(d.downloads.validate('system'),'system')

    def test_core_update_check_and_ui(self):
        stop=threading.Event()
        digest='sha256:'+'a'*64
        release=dict(tag_name='v26.11.10',body='notes',assets=[
            dict(name='Xray-windows-64.zip',digest=digest,size=123)])
        with patch.object(core_setup,'download',return_value=json.dumps(release).encode()), \
             patch.object(core_setup,'version',return_value='v26.11.9'):
            result=core_setup.check_update('system',stop)
        self.assertEqual((result['tag'],result['current'],result['newer']),( 'v26.11.10','v26.11.9',True))
        w=self.w
        info=dict(tag='v26.11.9',current='v26.11.9',newer=False)
        with patch.object(d.core_setup,'check_update',return_value=info), \
             patch.object(d.core_setup,'version',return_value='v26.11.9'):
            w.core_update_check()
            self.wait()
            self.assertIn('已是最新',w.status.text())
            self.assertIn('v26.11.9',w.core_info.text())
            with patch.object(d.QMessageBox,'exec',return_value=d.QMessageBox.Yes), \
                 patch.object(w,'install_core') as install:
                w.core_update_ready(dict(tag='v26.11.10',current='v26.11.9',newer=True))
                install.assert_called_once_with()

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
        self.assertEqual(w.channel.currentText(),'预览版' if wb.is_prerelease(wb.VERSION) else '稳定版')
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
        self.assertTrue((assets/'app-icon.svg').is_file())
        self.assertTrue((assets/'app-icon.png').is_file())
        root=Path(d.__file__).resolve().parent
        self.assertTrue((root/'app.ico').is_file())
        self.assertTrue((root/'licenses'/'Xray-MPL-2.0').is_file())
        self.assertTrue((root/'licenses'/'MIT-unlock-check').is_file())
        self.assertFalse(w.windowIcon().isNull())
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

    def test_unlock_checks(self):
        u=d.unlock_checks
        self.assertEqual(u.SERVICE_ORDER,tuple(d.node_engine.SERVICES))
        self.assertEqual(u.parse_trace('ip=1.2.3.4\nloc=US\ncolo=LAX\n')['loc'],'US')
        def fetch_map(mapping):
            def fetch(url,*args,**kwargs):
                for key,value in mapping.items():
                    if key in url:return value
                raise OSError('unexpected '+url)
            return fetch
        chatgpt=fetch_map({'api.openai.com':(200,{},'{"error":{"code":"unsupported_country"}}'),
                           'cdn-cgi/trace':(200,{},'loc=US\n')})
        self.assertEqual(u.CHECKERS['ChatGPT'](chatgpt,None,'US'),'受限 · OpenAI 地区限制')
        chatgpt=fetch_map({'api.openai.com':(200,{},'{}')})
        self.assertIn('未确认',u.CHECKERS['ChatGPT'](chatgpt,None,'US'))
        chatgpt=fetch_map({'api.openai.com':(200,{},'{"cookie_required":false}')})
        self.assertIn('可用 · OpenAI',u.CHECKERS['ChatGPT'](chatgpt,None,'US'))
        def page(url,**kwargs):return 200,{},'normal page',0,url
        def blocked(url,**kwargs):return 200,{},'not available in your region',0,url
        for name,cc in [('Claude','US'),('Gemini','HK'),('YouTube','US')]:
            self.assertIn('推断',u.CHECKERS[name](None,page,cc))
            self.assertIn('受限',u.CHECKERS[name](None,blocked,cc))
            self.assertIn('可达',u.CHECKERS[name](None,page,'CN'))
        def netflix_follow(second_status):
            def follow(url,limit=5,max_body=131072,headers=None):
                status=200 if '81280792' in url else second_status
                body='{"netflix":true,"requestCountry":{"id":"US"}}' if status==200 else 'Not Available'
                return status,{},body,0,url
            return follow
        self.assertEqual(u.CHECKERS['Netflix'](None,netflix_follow(200),'US'),'可用 · US 两个片页可访问')
        self.assertEqual(u.CHECKERS['Netflix'](None,netflix_follow(404),'US'),'仅原创 · US')
        bad_follow=lambda url,limit=5,max_body=131072,headers=None:(404,{},'Not Available',0,url)
        self.assertEqual(u.CHECKERS['Netflix'](None,bad_follow,'US'),'不可用 · US')
        disney_bad=lambda url,limit=5,max_body=100000,headers=None:(200,{},'<html>',0,'https://www.disneyplus.com/unavailable')
        disney_ok=lambda url,limit=5,max_body=100000,headers=None:(200,{},'<html>',0,'https://www.disneyplus.com/')
        self.assertEqual(u.CHECKERS['Disney+'](None,disney_bad,'US'),'不可用 · 地区限制')
        self.assertEqual(u.CHECKERS['Disney+'](None,disney_ok,'US'),'可达 · Disney+ 页面正常')
        statuses=['未测']*len(u.SERVICE_ORDER)
        by_name=dict.fromkeys(u.SERVICE_ORDER,'未测')
        by_name.update({'ChatGPT':'可用 · US','Claude':'受限 · CN','Gemini':'可用（推断）· US','Netflix':'仅原创 · US'})
        statuses=[by_name[name] for name in u.SERVICE_ORDER]
        selected={'ChatGPT','Claude','Gemini','Netflix'}
        self.assertEqual(u.summarize(statuses,selected),'可用 1 · 部分 2 · 不可用 1 · 未确认 0')
        detail=u.detail('Example Org',statuses,selected)
        self.assertIn('ChatGPT：可用 · US',detail)
        self.assertIn('Netflix：仅原创 · US',detail)

    def test_node_engine_uses_unlock_checks(self):
        stop=threading.Event()
        with patch.object(d.node_engine,'request',return_value=(200,'','{"ip":"1.1.1.1","country":"US","org":"Example Org"}')), \
             patch.object(d.node_engine,'browse',return_value=(200,{},'loc=US\n')):
            row=d.node_engine.check(('demo',(123,b'auth')),{'Claude'},stop)
        self.assertEqual(row[0],'demo')
        self.assertEqual(row[3],'Example Org')
        self.assertEqual(len(row),6+len(d.node_engine.SERVICES))
        by_name=dict(zip(d.node_engine.SERVICES,row[6:]))
        self.assertRegex(by_name['Claude'],r'^可用（推断）· US 页面正常 · [0-9]+ ms$')
        self.assertEqual(by_name['ChatGPT'],'未测')
        self.assertEqual(by_name['Netflix'],'未测')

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
