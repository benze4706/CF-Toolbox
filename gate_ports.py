"""Process-local TCP SOCKS endpoints backed only by verified Mihomo channels."""
import http.client
import re
import select
import socket
import threading

import gate
import node_engine
from tasks import launch

LOOP = '127.0.0.1'


def eligible(results, only):
    return sorted((r for r in results if not r.error and r.ip and
                   len(r.samples)*5 >= 4*r.rounds and
                   (not only or r.home)), key=lambda r:r.rank)


def verify(channel, expected):
    port, auth = channel
    from route_checks import lookup, BACKUP, NETWORK_ERRORS
    for url in (gate.TRACE, BACKUP):
        try:
            ip,_,_,error=lookup(node_engine.request,port,auth,url,warm=url==gate.TRACE)
            if not error:return ip==expected
        except NETWORK_ERRORS:
            pass
    return False


class Slot:
    def __init__(self, port):
        self.sock = socket.socket()
        try:
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            self.sock.bind((LOOP,port))
            self.port = self.sock.getsockname()[1]
            self.sock.listen(48)
            self.sock.settimeout(.3)
        except OSError:
            self.sock.close()
            raise
        self.channel = None
        self.status = '等待核验'
        self.capacity = threading.BoundedSemaphore(96)

    def accept(self, stop):
        try:
            while not stop.is_set():
                try:
                    client,_ = self.sock.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                channel = self.channel
                if channel is None or not self.capacity.acquire(False):
                    client.close()
                    continue
                launch(self.serve,client,channel,stop)
        finally:
            self.sock.close()

    def serve(self, client, channel, stop):
        # Local clients speak SOCKS5 CONNECT. Only the internal hop needs a password.
        try:
            with client:
                client.settimeout(8)
                version,count = node_engine.exact(client,2)
                if version != 5 or 0 not in node_engine.exact(client,count):
                    client.sendall(b'\x05\xff')
                    return
                client.sendall(b'\x05\x00')
                head = node_engine.exact(client,4)
                if head[:3] != b'\x05\x01\x00':
                    client.sendall(b'\x05\x07\x00\x01'+bytes(6))
                    return
                if self.channel is not channel or stop.is_set():
                    return
                port,auth = channel
                with socket.create_connection((LOOP,port),timeout=3) as backend:
                    backend.settimeout(8)
                    node_engine.handshake(backend,auth)
                    backend.sendall(head)
                    peers = {client:backend,backend:client}
                    while self.channel is channel and not stop.is_set():
                        ready,_,_ = select.select(list(peers),[],[],.5)
                        for src in ready:
                            data = src.recv(65536)
                            if not data:
                                peers.pop(src).shutdown(socket.SHUT_WR)
                                if not peers:
                                    return
                            else:
                                peers[src].sendall(data)
        except OSError:
            pass
        finally:
            self.capacity.release()


class Pool:
    def __init__(self, core, results, first, count, interval, only=False):
        self.routes = eligible(results,only)
        total = min(count,len({r.ip for r in self.routes}))
        if not total:
            raise ValueError('没有符合条件的出口，成功率需至少 80%')
        if not 1 <= total <= 10 or not 1024 <= first <= 65536-total:
            raise ValueError('端口范围无效')
        self.core = core
        self.interval = interval
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.claimed = set()
        self.slots = []
        self.threads = []
        try:
            for port in range(first,first+total):
                self.slots.append(Slot(port))
        except OSError:
            for s in self.slots:
                s.sock.close()
            raise ValueError(f'本机端口 {port} 无法监听，请换一个起始端口') from None
        for slot in self.slots:
            self.threads.append(launch(slot.accept,self.stop))
            self.threads.append(launch(self.monitor,slot))

    def close(self):
        self.stop.set()
        for slot in self.slots:
            slot.channel = None
            slot.sock.close()

    def alive(self):
        return any(t.is_alive() for t in self.threads)

    def monitor(self, slot):
        while not self.stop.is_set():
            for r in self.routes:
                if self.stop.is_set():
                    return
                with self.lock:
                    if r.ip in self.claimed:
                        continue
                    self.claimed.add(r.ip)
                label = f'{r.entry} → {r.country} {r.ip}'
                slot.status = '核验中 · '+label
                try:
                    with node_engine.alternate(self.core,r.pair,self.stop) as channel:
                        try:
                            while not self.stop.is_set():
                                if not verify(channel,r.ip):
                                    slot.status = '出口变化，切换中'
                                    break
                                if self.stop.is_set():
                                    return
                                slot.channel = channel
                                slot.status = '在线 · '+label
                                if self.stop.wait(self.interval):
                                    return
                        finally:
                            slot.channel = None
                except (RuntimeError,OSError,ValueError,http.client.HTTPException):
                    slot.status = '核验失败，切换中'
                finally:
                    with self.lock:
                        self.claimed.discard(r.ip)
            slot.status = '暂无可用线路，等待重试'
            self.stop.wait(self.interval)
