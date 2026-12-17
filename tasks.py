"""Bounded, cooperative jobs. No Tk access in worker threads."""
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED


def guard(stop):
    if stop.is_set():
        raise InterruptedError('已停止')


def launch(fn, *args):
    thread = threading.Thread(target=fn, args=args, daemon=True)
    thread.start()
    return thread


def bounded(items, fn, workers, stop):
    it = iter(items)
    pending = {}

    def call(item):
        guard(stop)
        return fn(item)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            while not stop.is_set():
                while len(pending) < workers and not stop.is_set():
                    item = next(it, None)
                    if item is None:
                        break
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
