"""Bounded, cooperative jobs. No Tk access in worker threads."""
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED


class TaskStop(threading.Event):
    """Cancellation event with a separate gate for dispatching new work."""
    def __init__(self):
        super().__init__()
        self.ready=threading.Event()
        self.paused=threading.Event()
        self.ready.set()

    def set(self):
        super().set()
        self.ready.set()

    def clear(self):
        super().clear()
        self.paused.clear()
        self.ready.set()

    def checkpoint(self):
        if not self.ready.is_set():
            self.paused.set()
            try:
                self.ready.wait()
            finally:
                self.paused.clear()


def guard(stop):
    if stop.is_set():
        raise InterruptedError('已停止')


def launch(fn, *args):
    thread = threading.Thread(target=fn, args=args, daemon=True)
    thread.start()
    return thread


def bounded(items, fn, workers, stop, *, pausable=False):
    it = iter(items)
    pending = {}

    def call(item):
        guard(stop)
        return fn(item)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            while not stop.is_set():
                while len(pending) < workers and not stop.is_set():
                    # Drain in-flight results before acknowledging the pause.
                    if pausable and isinstance(stop,TaskStop) and pending and not stop.ready.is_set():
                        break
                    item = next(it, None)
                    if item is None:
                        break
                    if pausable and isinstance(stop,TaskStop) and not pending:
                        stop.checkpoint()
                        if stop.is_set():return
                    pending[pool.submit(call, item)] = item
                if not pending:
                    break
                for job in wait(pending, timeout=.1, return_when=FIRST_COMPLETED).done:
                    if stop.is_set():
                        return
                    yield pending.pop(job), job
        finally:
            for job in pending:
                job.cancel()
