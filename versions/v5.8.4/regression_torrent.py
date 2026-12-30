"""Real loopback peer transfer, including magnet metadata and selective files."""
import hashlib
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
import libtorrent as lt
import native240
import transfer as tr
from profile240 import Ledger

with tempfile.TemporaryDirectory(prefix='kestrel-peer-') as tmp:
    root=Path(tmp)
    seedpath=root/'seed';(seedpath/'bundle').mkdir(parents=True)
    first=b'kept-content-'*8000
    second=b'skipped-content-'*8000
    (seedpath/'bundle'/'first.bin').write_bytes(first)
    (seedpath/'bundle'/'second.bin').write_bytes(second)
    payload=first+second
    piece=16384
    info={b'name':b'bundle',b'files':[
        {b'length':len(first),b'path':[b'first.bin']},
        {b'length':len(second),b'path':[b'second.bin']}],
        b'piece length':piece,b'pieces':b''.join(hashlib.sha1(payload[i:i+piece]).digest() for i in range(0,len(payload),piece))}
    source=root/'fixture.torrent';source.write_bytes(lt.bencode({b'info':info}))
    real_session=lt.session
    seed=real_session(dict(listen_interfaces='127.0.0.1:0',enable_dht=False,enable_lsd=False,enable_upnp=False,enable_natpmp=False))
    sh=seed.add_torrent(dict(ti=lt.torrent_info(str(source)),save_path=str(seedpath)))
    until=time.monotonic()+10
    while not sh.status().is_seeding:
        assert time.monotonic()<until,'Seed check timed out'
        time.sleep(.1)
    class ConnectedSession:
        def __init__(self,settings):self.inner=real_session(settings)
        def __getattr__(self,name):return getattr(self.inner,name)
        def add_torrent(self,params):
            handle=self.inner.add_torrent(params)
            handle.connect_peer(('127.0.0.1',seed.listen_port()))
            return handle
    link=tr.Link('loopback','127.0.0.1',0)
    ledger=Ledger(root/'ledger.json')
    preview=native240.torrent_preview(str(source),[link],ledger)
    for mode in ('file','magnet'):
        folder=root/mode;folder.mkdir()
        policy=tr.Policy(local=mode);policy.attach(ledger)
        policy.torrent_files=dict(files=[0],hash=preview['hash'])
        stop=threading.Event();timer=threading.Timer(30,stop.set);timer.start()
        events=[]
        try:
            with patch.object(lt,'session',ConnectedSession):
                result=native240.torrent(lt.make_magnet_uri(lt.torrent_info(str(source))) if mode=='magnet' else str(source),folder,'output',link,stop,tr.PauseControl([link]),lambda *a:events.append(a),policy,offline=True)
            assert (result/'bundle'/'first.bin').read_bytes()==first
            assert not (result/'bundle'/'second.bin').exists()
            assert sum(e[2] for e in events if e[0]=='bytes')>0,'No peer traffic recorded'
            assert any(e[0]=='integrity' for e in events)
            print('PASS real peer transfer, selected bytes, skipped cleanup and piece verification:',mode)
        finally:timer.cancel()
    seed.remove_torrent(sh)
    del sh,seed
