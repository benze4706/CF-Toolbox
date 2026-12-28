import tempfile
import io, time, json, uuid, unittest, threading, base64, os
from unittest.mock import patch
from contextlib import nullcontext
from pathlib import Path
import desktop as d, gate, gate_ports, node_engine as ne, route_checks as r, unlock_checks as u, portable_gate
app=d.QApplication.instance() or d.QApplication([])
ROWS=[('1.1.1.1:443','HKG','香港',19),('1.0.0.1:443','SIN','新加坡',25),('1.1.1.2:443','SIN','新加坡',32)]
def template():return f'vless://{uuid.uuid4()}@example.org:443?security=tls&type=ws&path=%2Ftest&host=example.org&sni=example.org'
def source(ip,cc):
    blob=base64.b64encode(f'proto tcp\nremote {ip} 443\ncipher AES-128-CBC\n<ca>\n-----BEGIN CERTIFICATE-----\n{uuid.uuid4().hex}\n-----END CERTIFICATE-----\n</ca>'.encode())
    return gate.Source('test',ip,cc,1,1,1,1,True,gate.parse_profile({'IP':ip,'OpenVPN_ConfigData_Base64':blob}))
def sources():return [source('8.8.8.8','JP'),source('8.8.4.4','JP'),source('9.9.9.9','KR')]
def ok(*args,**kwargs):return 200,'','ip=8.8.8.8\nloc=JP\n'
def alt(*args,**kwargs):return nullcontext((1,b''))
class Test(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name)/"portable.flag").touch()
        self.enterContext(patch.object(d.wb,"BASE",Path(tmp.name)))
        self.stop=threading.Event()
        self.x=sources()[0]
        self.result=gate.Result(ROWS[0][0],'JP',gate.chain(template(),ROWS[0][0],self.x.proxy),3)
    def probe(self,f):
        with patch.object(ne,'alternate',alt),patch.object(ne,'request',side_effect=f):
            gate.measure(self.result,'',self.stop)
    def test_backup(self):
        def request(port,url,auth,**kw):
            if url==r.TRACE:raise TimeoutError()
            return 200,'',json.dumps({'ip':self.x.ip,'country':'JP'})
        self.probe(request)
        self.assertEqual(len(self.result.samples),3)
        self.assertEqual(self.result.actual_cc,'JP')
        self.assertTrue(gate_ports.eligible([self.result],True))
        with patch.object(ne,'request',side_effect=request):self.assertTrue(gate_ports.verify((1,b''),self.x.ip))
        self.assertEqual(portable_gate.profile([self.result])['proxies'][1]['dialer-proxy'],'CF-01')
    def test_mismatch(self):
        self.probe(lambda *a,**k:(200,'','ip=8.8.4.4\nloc=JP'))
        self.assertIn('出口与 Gate 不符',self.result.error)
    def test_country(self):
        self.probe(lambda *a,**k:(200,'','ip=8.8.8.8\nloc=KR'))
        self.assertIn('地区',self.result.error)
        self.assertFalse(gate_ports.eligible([self.result],True))
    def test_timeout(self):
        self.probe(TimeoutError())
        self.assertEqual(self.result.error,'连接超时')
    def test_cancel(self):
        self.stop.set()
        with self.assertRaises(InterruptedError):self.probe(ok)
    def test_profile(self):
        p=self.result.pair[-1]
        self.assertEqual(p['username'],'vpn')
        self.assertEqual(p['handshake-timeout'],25)
        self.assertIn('AES-128-CBC',p['data-ciphers'])
        self.assertTrue(p['remote-dns-resolve'])
    def test_logs(self):
        secret=uuid.uuid4().hex
        out=[]
        r.watch(io.BytesIO(f'{secret} make OpenVPN handshake: x509 {secret}\n'.encode()),out)
        self.assertIn('OpenVPN 握手失败',out[0])
        self.assertNotIn(secret,str(out))
    def test_exits(self):
        self.assertEqual(len(r.select_exits(sources(),set(),1,True,None,True)),2)
        self.assertEqual(len(r.select_exits(sources(),{'JP'},1)),1)
        self.assertEqual(len(r.select_exits(sources(),{'JP'},1,True,{x.ip for x in sources()})),2)
    def test_platforms(self):
        order=['Claude','Grok']
        ss=['可用 · ok · 123 ms','可用（推断）· JP · 300 ms']
        self.assertFalse(r.platform_match(order,ss,order))
        self.assertTrue(r.platform_match(order,ss,order,False))
        self.assertTrue(r.platform_match(order,ss,order,True,1))
        self.assertFalse(r.platform_match(order,['可用 · JP','未测'],order,False,1))
        self.assertFalse(u._chatgpt(lambda url:(403,'','{}'),None,'JP').startswith('可用'))
        self.assertTrue(u._chatgpt(lambda url:(403,'','unsupported_country'),None,'JP').startswith('受限'))
    def test_probe_platform(self):
        def follow(url,**kw):return 200,'','<title>Claude</title>',0,url
        result=u.check_services(None,follow,'JP',['Claude'],self.stop)
        self.assertIn(' ms',result[u.SERVICE_ORDER.index('Claude')])
        self.assertIn('推断',result[u.SERVICE_ORDER.index('Claude')])
    def test_front_threshold(self):
        events=[]
        with patch.object(gate,'check_front',return_value=(0,['失败'])),patch.object(gate,'measure') as m:
            gate.run(ROWS,template(),'','',2,1,3,set(),self.stop,lambda *e:events.append(e),selected=[self.x],preflight=3,min_rate=66)
            m.assert_not_called()
        self.assertEqual(len([e for e in events if e[0]=='row']),2)
    def test_dialog(self):
        w=d.Window()
        w.results.show_rows(ROWS)
        w.mihomo.setText(str(Path(__file__).resolve()))
        w.input.setPlainText(template())
        w.gate_sources=sources()
        g=w.gate_dialog=d.gate_dialog.GateDialog(w,d.row,d.button,d.spin)
        g.entry_pane.no_hk()
        self.assertEqual(len(g.entries),2)
        g.entry_pane.table.item(1,0).setCheckState(d.Qt.Checked)
        self.assertEqual(g.entries[0][0],ROWS[2][0])
        g.cc.setText('JP')
        g.limit.setValue(1)
        self.assertEqual(len(g.selected()),1)
        with patch.object(ne,'alternate',alt),patch.object(ne,'request',side_effect=ok):
            g.begin()
            end=time.monotonic()+3
            while w.worker and time.monotonic()<end:
                app.processEvents()
                time.sleep(.01)
            self.assertEqual(len(g.results),1,g.status.text())
            self.assertTrue(g.share.isEnabled(),g.status.text())
        g.close()
        w.close()
    def test_nodes(self):
        w=d.Window()
        w.goto(2)
        ss=['未测']*len(u.SERVICE_ORDER)
        ss[u.SERVICE_ORDER.index('Claude')]='可用（推断）· JP · 18 ms'
        w.node_rows={a:[a,c,ms,'—','JP',100,'成功','—','',json.dumps(ss if c=='SIN' else [])] for a,c,city,ms in ROWS}
        w.platforms={'Claude'}
        w.refresh_nodes()
        self.assertEqual(len(w.nodes_table.items.rows),2)
        w.nodes_table.selectRow(0)
        g=d.gate_dialog.GateDialog(w,d.row,d.button,d.spin)
        self.assertEqual(len(g.entries),1)
        self.assertEqual(g.entries[0][1],'SIN')
        g.close()
        w.close()
if __name__=='__main__':unittest.main()

