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

def torrent(source,folder,name,link,stop,ctl,report,policy,offline=False):
    import libtorrent as lt
    if policy.ledger and policy.ledger.remaining(link.name)<2**63 or policy.caps.get(link.name):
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
    speed=policy.ledger.row(link.name).get("speed",0)*1048576
    listen_address=f"[{link.ip}]:0" if ":" in link.ip else link.ip+":0"
    cfg=dict(listen_interfaces=listen_address,outgoing_interfaces=link.ip,enable_lsd=False,enable_upnp=False,enable_natpmp=False,
             download_rate_limit=int(min(filter(bool,[speed,policy.rate]),default=0)))
    marker=root/"state.json"
    import json
    hashes=params.ti.info_hashes() if params.ti else params.info_hashes
    token=str(hashes.v1)+str(hashes.v2)
    ident={"job":policy.local,"hash":token}
    if marker.exists() and json.loads(marker.read_text())!=ident:raise ValueError("Torrent source changed")
    tr.atomic(marker,ident)
    if offline:cfg.update(enable_dht=False,dht_bootstrap_nodes="",enable_incoming_tcp=False,enable_incoming_utp=False)
    session=lt.session(cfg)
    handle=session.add_torrent(params)
    prev=done=0
    ready=False
    try:
        report("status","Finding peers and verifying pieces")
        while True:
            tr.check(stop)
            if ctl.paused(link):
                handle.pause()
                ctl.checkpoint(stop)
                handle.resume()
            s=handle.status()
            if s.errc.value():raise ValueError(s.errc.message())
            if s.has_metadata and not ready:
                info=handle.torrent_file()
                fs=info.files()
                if not 0<fs.num_files()<=100000:raise ValueError("Invalid torrent file count")
                for i in range(fs.num_files()):
                    if fs.file_flags(i)&lt.file_storage.flag_symlink:raise ValueError("Torrent links unsupported")
                    for item in fs.file_path(i).replace(chr(92),'/').split('/'):tr.safe_name(item)
                tr.space(stage,info.total_size()-s.total_done)
                for url in handle.url_seeds():handle.remove_url_seed(url)
                for url in handle.http_seeds():handle.remove_http_seed(url)
                handle.prioritize_files([4]*fs.num_files())
                report("total",info.total_size())
                ready=True
            if ready:
                report("progress",s.total_done-done)
                done=s.total_done
                diff=max(0,s.total_payload_download-prev)
                prev=s.total_payload_download
                if diff:
                    with policy.lock:policy.book(link,diff)
                    policy.account(link,diff,diff)
                    report("bytes",link,diff)
                if s.is_seeding:break
            stop.wait(.25)
    finally:
        handle.pause()
        session.remove_torrent(handle)
        del handle,session
    tr.validate_tree(stage)
    report("integrity","libtorrent piece hashes verified")
    from defender import inspect
    inspect(stage,policy,stop,report)
    ctl.checkpoint(stop)
    target=tr.publish(stage,Path(folder)/tr.safe_name(name or "Torrent"),True)
    marker.unlink()
    root.rmdir()
    return target
