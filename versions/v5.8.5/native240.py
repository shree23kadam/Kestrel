import time,io,threading,os,shutil,socket
from pathlib import Path
from urllib.parse import urlsplit
import transfer as tr

class RangePool:
    """One multi handle per adapter and protocol for a single job."""
    def __init__(self):
        import asyncio
        self.loop=asyncio.SelectorEventLoop()
        self.multi=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        from core_pools import assigned
        with assigned(0):
            self.loop.run_forever()

    async def transfer(self,curl):
        if self.multi is None:
            from curl_cffi import AsyncCurl
            from curl_cffi.const import CurlMOpt
            self.multi=AsyncCurl(loop=self.loop)
            self.multi.setopt(CurlMOpt.MAX_HOST_CONNECTIONS,4)
        try:
            await self.multi.add_handle(curl)
        finally:
            curl.clean_handles_and_buffers()

    def perform(self,curl):
        import asyncio
        asyncio.run_coroutine_threadsafe(self.transfer(curl),self.loop).result()

    def close(self):
        import asyncio
        try:
            if self.multi:
                asyncio.run_coroutine_threadsafe(self.multi.close(),self.loop).result()
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join()
            self.loop.close()


class RangeClient:
    def __init__(self):
        from curl_cffi import Curl
        self.curl=Curl()
        self.source_key=None
        self.source=None

    def close(self): self.curl.close()
    def select_source(self,url,link):
        host=urlsplit(url).hostname
        key=(host,link)
        if self.source_key==key:
            return self.source
        for family,ip,_ in link.sources():
            try:
                socket.getaddrinfo(host,0,family,socket.SOCK_STREAM)
            except OSError:
                continue
            self.source_key=key
            self.source=(ip,2 if family==socket.AF_INET6 else 1)
            return self.source
        raise OSError("No address found for the selected adapter")

    def fetch(self,url,link,protocol,start,end,size,tag,sink,pool=None):
        from curl_cffi import CurlOpt as O,CurlHttpVersion as V,CurlInfo,CurlError
        from http.client import parse_headers
        c=self.curl
        c.reset()
        headers=[b"Accept-Encoding: identity",b"User-Agent: "+tr.USER_AGENT.encode("ascii")]
        if tag:headers.append(": ".join(tr.condition(tag)).encode("latin1"))
        buf=bytearray()
        begin=time.monotonic()
        latency=None
        errors=[]
        status=0
        validated=False
        def head(row):
            nonlocal latency,status,validated
            if row.startswith(b'HTTP/'):
                status=int(row.split()[1])
                validated=False
                if row.split()[1:2]==[b'403']:
                    errors.append(tr.AccessDenied())
                    return 0
                buf.clear()
                latency=time.monotonic()-begin
            elif not row.strip() and status>=200:
                headers=parse_headers(io.BytesIO(buf))
                try:
                    tr.validate_range(status,headers,start,end,size,tag)
                    validated=True
                except Exception as exc:
                    errors.append(exc)
                    return 0
            else:buf.extend(row)
            return len(row)
        def write(chunk):
            if not validated:return 0xFFFFFFFF
            try:return sink(chunk)
            except Exception as exc:
                errors.append(exc)
                return 0xFFFFFFFF
        ip,family=self.select_source(url,link)
        opts={O.URL:url.encode(),O.HTTPHEADER:headers,O.INTERFACE:ip.encode(),O.PROXY:b"",O.IPRESOLVE:family,
              O.HTTP_VERSION:V.V3 if protocol=='h3' else V.V2TLS,O.RANGE:f"{start}-{end}".encode(),
              O.CONNECTTIMEOUT:18,O.LOW_SPEED_LIMIT:1,O.LOW_SPEED_TIME:30,O.HEADERFUNCTION:head,O.WRITEFUNCTION:write}
        for k,v in opts.items():c.setopt(k,v)
        try:
            if pool:
                c.setopt(O.PIPEWAIT,1)
                pool.perform(c)
            else:
                c.perform()
        except CurlError as e:
            if errors:raise errors[0]
            raise OSError(f"Native range failed ({e.code})") from None
        if errors:raise errors[0]
        h=parse_headers(io.BytesIO(buf))
        tr.validate_range(c.getinfo(CurlInfo.RESPONSE_CODE),h,start,end,size,tag)
        return latency,{2:"HTTP/1.1",3:"HTTP/2",30:"HTTP/3"}.get(c.getinfo(CurlInfo.HTTP_VERSION),"HTTP")

def torrent_config(links,ledger,rate=0):
    if not links or any(ledger.remaining(l.name)<2**63 for l in links):
        raise ValueError("Select unmetered connections for P2P.")
    speeds=[ledger.row(l.name).get("speed",0)*1048576 for l in links]
    return dict(listen_interfaces=",".join(f"[{l.ip}]:0" if ":" in l.ip else l.ip+":0" for l in links),
                outgoing_interfaces=",".join(l.ip for l in links),enable_lsd=False,enable_upnp=False,enable_natpmp=False,
                download_rate_limit=int(min(filter(bool,[*speeds,rate]),default=0)))

def torrent_preview(source,links,ledger):
    import libtorrent as lt,tempfile
    def describe(info):
        fs=info.files()
        if not 0<fs.num_files()<=100000:raise ValueError("Invalid torrent file count")
        return dict(hash=str(info.info_hashes().v1)+str(info.info_hashes().v2),
                    files=[[i,fs.file_path(i),fs.file_size(i)] for i in range(fs.num_files()) if not (fs.file_flags(i)&lt.file_storage.flag_pad_file)])
    if not source.startswith("magnet:?"):
        if not source.lower().endswith(".torrent") or not Path(source).is_file():raise ValueError("Choose a torrent file")
        return describe(lt.torrent_info(source))
    with tempfile.TemporaryDirectory() as tmp:
        params=lt.parse_magnet_uri(source)
        params.save_path=tmp
        params.flags &= ~(lt.torrent_flags.auto_managed|lt.torrent_flags.paused)
        params.flags |= lt.torrent_flags.upload_mode|lt.torrent_flags.default_dont_download
        session=lt.session(torrent_config(links,ledger))
        h=session.add_torrent(params)
        try:
            until=time.monotonic()+90
            while time.monotonic()<until:
                if h.status().has_metadata:return describe(h.torrent_file())
                time.sleep(.3)
            raise ValueError("No metadata yet. Check peers and retry.")
        finally:
            session.remove_torrent(h)
            del h,session

def torrent(source,folder,name,link,stop,ctl,report,policy,offline=False):
    import libtorrent as lt
    links=link if isinstance(link,(list,tuple)) else [link]
    if any(policy.caps.get(l.name) for l in links):
        raise ValueError("Choose an unmetered connection for P2P.")
    root=Path(folder)/(".kestrel-"+policy.local)
    root.mkdir(exist_ok=True)
    tr.validate_tree(root)
    stage=root/"pieces"
    stage.mkdir(exist_ok=True)
    params=lt.parse_magnet_uri(source) if source.startswith("magnet:?") else lt.add_torrent_params()
    if not source.startswith("magnet:?"):params.ti=lt.torrent_info(source)
    params.save_path=str(stage)
    params.flags &= ~lt.torrent_flags.auto_managed
    params.flags &= ~lt.torrent_flags.paused
    params.flags |= lt.torrent_flags.default_dont_download
    ctl.checkpoint(stop)
    active=[l for l in links if not ctl.paused(l)]
    cfg=torrent_config(active,policy.ledger,policy.rate)
    selection=getattr(policy,"torrent_files",None)
    peers={}
    marker=root/"state.json"
    import json
    hashes=params.ti.info_hashes() if params.ti else params.info_hashes
    token=str(hashes.v1)+str(hashes.v2)
    ident={"job":policy.local,"hash":token}
    if selection:ident["files"]=sorted(set(selection["files"]))
    if marker.exists() and json.loads(marker.read_text())!=ident:raise ValueError("Torrent source changed")
    tr.atomic(marker,ident)
    if offline:cfg.update(enable_dht=False,dht_bootstrap_nodes="",enable_incoming_tcp=False,enable_incoming_utp=False)
    session=lt.session(cfg)
    handle=session.add_torrent(params)
    prev=done=0
    ready=False
    info_name=""
    try:
        report("status","Finding peers and verifying pieces")
        while True:
            tr.check(stop)
            available=[l for l in links if not ctl.paused(l)]
            if available!=active:
                handle.pause()
                ctl.checkpoint(stop)
                active=[l for l in links if not ctl.paused(l)]
                if active:
                    session.apply_settings(torrent_config(active,policy.ledger,policy.rate))
                    handle.resume()
                else:
                    handle.pause()
            s=handle.status()
            if s.errc.value():raise ValueError(s.errc.message())
            if s.has_metadata and not ready:
                info=handle.torrent_file()
                fs=info.files()
                if not 0<fs.num_files()<=100000:raise ValueError("Invalid torrent file count")
                for i in range(fs.num_files()):
                    if fs.file_flags(i)&lt.file_storage.flag_symlink:raise ValueError("Torrent links unsupported")
                    for item in fs.file_path(i).replace(chr(92),'/').split('/'):tr.safe_name(item)
                wanted=set(selection["files"]) if selection else set(range(fs.num_files()))
                if selection and (selection["hash"]!=str(info.info_hashes().v1)+str(info.info_hashes().v2)
                    or not wanted or not wanted.issubset(range(fs.num_files()))):raise ValueError("Torrent metadata changed")
                total=sum(fs.file_size(i) for i in wanted if not (fs.file_flags(i)&lt.file_storage.flag_pad_file))
                tr.space(stage,max(0,info.total_size()-s.total_done))
                for url in handle.url_seeds():handle.remove_url_seed(url)
                for url in handle.http_seeds():handle.remove_http_seed(url)
                handle.prioritize_files([4 if i in wanted else 0 for i in range(fs.num_files())])
                report("total",total)
                report("network_size",total)
                info_name=info.name() or ""
                if info_name: report("entry",info_name)
                ready=True
                continue
            if ready:
                checking=s.state in (lt.torrent_status.checking_files,lt.torrent_status.checking_resume_data)
                if checking:
                    report("phase","verify")
                    report("status","Checking existing data")
                    report("check_total",total)
                    report("check_progress",round(s.progress*total))
                else:
                    report("phase","torrent")
                    report("status","Downloading")
                policy._was_checking=checking
                completed=sum(handle.file_progress()[i] for i in wanted if not (fs.file_flags(i)&lt.file_storage.flag_pad_file))
                report("progress",completed-done)
                done=completed
                counts={}
                if len(links)==1:counts[links[0]]=max(0,s.total_payload_download-prev)
                else:
                    current={}
                    for peer in handle.get_peer_info():
                        addr=peer.local_endpoint[0]
                        key=(addr,str(peer.ip))
                        current[key]=peer.total_download
                        route=next((l for l in links if l.ip==addr),None)
                        if route:
                            counts[route]=counts.get(route,0)+max(0,peer.total_download-peers.get(key,0))
                    peers=current
                prev=s.total_payload_download
                for link,diff in counts.items():
                    if diff:
                        with policy.lock:policy.book(link,diff)
                        policy.account(link,diff,diff)
                        report("bytes",link,diff)
                if s.is_finished and done==total and s.state not in (lt.torrent_status.checking_files,lt.torrent_status.checking_resume_data):break
            stop.wait(.25)
    finally:
        handle.pause()
        session.remove_torrent(handle)
        del handle,session
    tr.validate_tree(stage)
    if selection:
        keep={Path(fs.file_path(i)) for i in wanted}
        for entry in stage.rglob("*"):
            if entry.is_file() and entry.relative_to(stage) not in keep:entry.unlink()
        for i in wanted:
            if fs.file_flags(i)&lt.file_storage.flag_pad_file:continue
            if (stage/fs.file_path(i)).stat().st_size!=fs.file_size(i):raise ValueError("Incomplete torrent file")
    report("integrity","libtorrent piece hashes verified")
    from defender import inspect
    inspect(stage,policy,stop,report)
    ctl.checkpoint(stop)
    if getattr(policy,"create_subfolder",True):
        target=tr.publish(stage,Path(folder)/tr.safe_name(name or info_name or "Torrent"),True)
    else:
        items=[p for p in stage.iterdir()]
        last_target=Path(folder)
        for item in items:
            last_target=tr.publish(item,Path(folder)/tr.safe_name(item.name),item.is_dir())
        shutil.rmtree(stage,ignore_errors=True)
        target=last_target if len(items)==1 else Path(folder)
    marker.unlink()
    root.rmdir()
    return target
