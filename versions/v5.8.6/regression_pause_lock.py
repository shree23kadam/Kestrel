"""Regressions for the two reported-but-unconfirmed B2 suspicions.

1. Ordinary pause-all (global PauseControl.toggle) already waits in checkpoint().
2. Normal startup/snapshot/tick work shares the same Manager.lock.
"""
import tempfile, threading, time
from pathlib import Path
from manager import Manager
from transfer import Cancelled, PauseControl

# 1. Global pause-all blocks at checkpoint() until resumed.
ctl = PauseControl(['Ethernet', 'Wi-Fi'])
stop = threading.Event()
entered, released = threading.Event(), threading.Event()
def worker():
    ctl.checkpoint(stop)
    released.set()
ctl.toggle()  # ordinary pause-all (link=None)
assert ctl.paused()
t = threading.Thread(target=worker, daemon=True)
t.start()
time.sleep(0.05)
assert not released.is_set(), 'Global pause must block checkpoint()'
ctl.toggle()  # resume
assert released.wait(2), 'checkpoint() must resume after pause-all is toggled off'
t.join(2)
assert not ctl.paused()

# Stop event interrupts a paused checkpoint without hanging.
cancelled = []
def stopped_checkpoint():
    entered.set()
    try:
        ctl.checkpoint(stop)
    except Cancelled as exc:
        cancelled.append(str(exc))
ctl.toggle()
stop.set()
t = threading.Thread(target=stopped_checkpoint, daemon=True)
t.start()
assert entered.wait(1)
t.join(2)
assert not t.is_alive() and cancelled == ['Cancelled']
stop.clear()
ctl.toggle()

# 2. Startup/snapshot/tick serialize on the same Manager.lock.
with tempfile.TemporaryDirectory() as tmp:
    m = Manager(Path(tmp) / 'profile')
    m.lock.acquire(); m.lock.acquire(); m.lock.release(); m.lock.release()  # reentrant
    results = []
    def snapshot():
        with m.lock:
            results.append('snapshot')
    def tick():
        with m.lock:
            results.append('tick')
    for fn in (snapshot, tick):
        held = threading.Event()
        def body(held=held):
            with m.lock:
                held.set()
                time.sleep(0.25)
        owner = threading.Thread(target=body, daemon=True)
        owner.start()
        assert held.wait(1)
        contender = threading.Thread(target=fn, daemon=True)
        contender.start()
        time.sleep(0.08)
        assert contender.is_alive(), fn.__name__ + ' must wait on the shared Manager.lock'
        # Release by letting the owner thread finish (its `with m.lock` exits).
        owner.join(2)
        contender.join(2)
        assert not contender.is_alive()
    assert results == ['snapshot', 'tick']
print('PASS pause-all waits in checkpoint(); startup/snapshot/tick share Manager.lock')
