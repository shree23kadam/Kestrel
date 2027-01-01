"""Windows dual-stack download engine. All output stays private until validation."""
import hashlib
from core_pools import assigned
import http.client as http
import io
import json
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import stat
import struct
import subprocess
import tempfile
import threading
import zipfile
from concurrent.futures import Future, ThreadPoolExecutor
from throughput import Feedback
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlsplit

BLOCK = 2 * 1024**2
BUFFER = 256 * 1024


@dataclass(frozen=True)
class Link:
    name: str
    ip: str
    index: int
    gateway: str = ""
    ipv6: str = ""
    ipv6_index: int = 0

    def sources(self):
        if self.ip and ":" not in self.ip:
            yield socket.AF_INET, self.ip, self.index
        if self.ipv6:
            yield socket.AF_INET6, self.ipv6, self.ipv6_index
        elif self.ip and ":" in self.ip:
            yield socket.AF_INET6, self.ip, self.index


def adapters():
    script = """
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $rows = foreach ($nic in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
      if ($nic.OperationalStatus -ne 'Up') {continue}
      $p = $nic.GetIPProperties()
      $a = $p.UnicastAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetwork'} | Select-Object -First 1
      $gw=$p.GatewayAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetwork'} | Select-Object -First 1
      $v6=$p.UnicastAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetworkV6' -and !$_.Address.IsIPv6LinkLocal -and !$_.Address.IsIPv6Multicast -and !$_.Address.IsIPv6SiteLocal -and $_.Address.IPAddressToString -ne '::1'} | Select-Object -First 1
      $gw6=$p.GatewayAddresses | Where-Object {$_.Address.AddressFamily -eq 'InterNetworkV6'} | Select-Object -First 1
      $row=@{name=$nic.Name; ipv6=''; ipv6_index=0}
      if ($v6 -and $gw6) {
        $row.ipv6=$v6.Address.IPAddressToString
        $row.ipv6_index=$p.GetIPv6Properties().Index
      }
      if ($a -and $gw) {
        $row.ip=$a.Address.IPAddressToString
        $row.index=$p.GetIPv4Properties().Index
        $row.gateway=$gw.Address.IPAddressToString
        $row
      } elseif ($row.ipv6) {
        $row.ip=$row.ipv6
        $row.index=$row.ipv6_index
        $row.gateway=$gw6.Address.IPAddressToString
        $row
      }
    }
    ConvertTo-Json -InputObject @($rows) -Compress
    """
    raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                   "-Command", script], creationflags=subprocess.CREATE_NO_WINDOW,
                                  timeout=15)
    return [Link(**row) for row in json.loads(raw.decode("utf-8-sig"))]


def slow_body(elapsed,received,remaining):
    return elapsed>=15 and received<elapsed*32768 and remaining>131072

class Cancelled(Exception):
    pass


def check(stop):
    if stop.is_set():
        raise Cancelled("Cancelled")


class PauseControl:
    """Independent job and adapter gates. Pausing the job preserves adapter choices."""
    def __init__(self, links):
        self._lock = threading.Lock()
        self._active = frozenset(links)
        self.entry_progress=threading.Lock()
        self._held = set()
        self._global = False

    def set_active(self, links):
        with self._lock:
            self._active = frozenset(links)

    def toggle(self, link=None):
        with self._lock:
            if link is None:
                self._global = not self._global
                return self._global
            self._held.symmetric_difference_update((link,))
            return link in self._held

    def paused(self, link=None):
        with self._lock:
            if self._global:
                return True
            return self._active <= self._held if link is None else link in self._held

    def checkpoint(self, stop):
        while self.paused():
            if stop.wait(0.1):
                break
        check(stop)


def dial(link, address, timeout, source_address=None):
    last = OSError("No address found for the selected adapter")
    for family, ip, index in link.sources():
        try:
            destinations = socket.getaddrinfo(*address, family, socket.SOCK_STREAM)
        except OSError as exc:
            last = exc
            continue
        for family, kind, proto, _, dest in destinations:
            sock = BulkSocket(family, kind, proto)
            try:
                sock.settimeout(timeout)
                if index:
                    if family == socket.AF_INET6:
                        # Winsock IPV6_UNICAST_IF uses host byte order.
                        sock.setsockopt(socket.IPPROTO_IPV6, 31, index)
                    else:
                        sock.setsockopt(socket.IPPROTO_IP, 31, struct.pack("!I", index))
                sock.bind((ip, 0))
                sock.connect(dest)
                return sock
            except OSError as exc:
                last = exc
                sock.close()
    raise last


def connect(url, link):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None:
        raise ValueError("Enter a direct HTTP or HTTPS download URL.")
    cls = http.HTTPSConnection if u.scheme == "https" else http.HTTPConnection
    conn = cls(u.hostname, u.port, timeout=18)
    conn._create_connection = lambda *args: dial(link, *args)
    return conn


USER_AGENT="Kestrel/5.8.5 (+https://github.com/shree23kadam/Kestrel)"
PAGE_ERROR="The server sent a web page instead of the download. Check sign-in and copy a fresh direct file link."
def http_error(status):
    reason={204:"The server returned no file.",206:"Invalid partial response. Use a direct file link.",
            400:"Invalid download request.",401:"Sign in and obtain a fresh download link.",
            402:"The host requires access or payment. Check the link in your browser.",
            404:"File not found. Check the download link.",407:"Proxy authentication required.",
            408:"The server timed out. Try again.",410:"The link expired or was removed.",
            416:"The requested range is unavailable. Refresh the file link.",
            451:"The server restricts access for legal reasons."}.get(status)
    if not reason:reason="Server error. Try again later." if status>=500 else "Download refused. Check the direct file link."
    return ValueError(f"HTTP {status}: {reason}")

def expects_binary(policy,url,name=""):
    names=(url_filename(url),url_filename(getattr(policy,"original","")),name,
           getattr(policy,"filename",""),getattr(policy,"filename_hint",""))
    return any(Path(n or "").suffix.lower() in {".zip",".7z",".rar",".gz",".tgz",".tar",".bz2",".xz",".zst",".exe",".msi",".iso",".pdf",".apk",".jar"} for n in names)

def check_page(path,policy,url,name=""):
    if expects_binary(policy,url,name):
        with path.open("rb") as f:prefix=f.read(4096).removeprefix(b"\xef\xbb\xbf").lstrip().lower()
        if prefix.startswith((b"<!doctype html",b"<html",b"<head",b"<body")):
            raise ValueError(PAGE_ERROR)

def decoded_blocks(response,coding,policy,link,control,stop,report):
    import zlib,brotli
    limit=512*1024
    decoder=None
    received=0
    try:
        while True:
            control.checkpoint(stop)
            with policy.lock:
                amount=min(65536,policy.remaining(link))
                if amount<=0:raise BudgetError("Compressed download reached its payload limit.")
                policy.book(link,amount)
            buf=b""
            try:buf=response.read(amount)
            finally:policy.account(link,amount-len(buf))
            if not buf:break
            policy.account(link,len(buf),len(buf),received)
            received+=len(buf)
            report("bytes",link,len(buf))
            policy.pace(len(buf),stop,link)
            if decoder is None:
                if coding=="br":decoder=brotli.Decompressor()
                elif coding=="gzip":decoder=zlib.decompressobj(31)
                else:
                    wrapped=len(buf)>=2 and buf[0]&15==8 and int.from_bytes(buf[:2],"big")%31==0
                    decoder=zlib.decompressobj(15 if wrapped else -15)
            while True:
                control.checkpoint(stop)
                if coding=="br":
                    out=decoder.process(buf,limit)
                    buf=b""
                    more=not decoder.can_accept_more_data() or (len(out)>=limit and not decoder.is_finished())
                else:
                    out=decoder.decompress(buf,limit)
                    if decoder.unused_data:raise ValueError("Unexpected trailing compressed data.")
                    buf=decoder.unconsumed_tail
                    more=bool(buf)
                if out:yield out
                if not more:break
            if response.length==0:break
        if decoder is None or response.length or not (decoder.is_finished() if coding=="br" else decoder.eof):
            raise ValueError("Incomplete compressed response. Retry the download.")
    except (brotli.error,zlib.error) as exc:
        raise ValueError("Invalid compressed HTTP response. Retry the download.") from exc

def request(conn, url, headers):
    u = urlsplit(url)
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    conn.request("GET", path, headers={"User-Agent":USER_AGENT,"Accept": "*/*", "Accept-Encoding": "identity", **headers})
    return conn.getresponse()


def identity(response):
    if response.getheader("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("Server returned an unexpected encoding.")


class Redirected(OSError):
    pass


import weakref
_pressure={}
_active_origins=weakref.WeakValueDictionary()

def route_saving(remaining,fast,slow,setup):
    """Optimistic seconds saved before contention or rounding."""
    if min(remaining,fast,slow)<=0:return 0.
    return max(0.,remaining/fast-setup)*slow/(fast+slow)

_pressure_lock=threading.Lock()

class Throttled(OSError):
    def __init__(self,status,headers):
        from email.utils import parsedate_to_datetime
        value=headers.get("Retry-After","1")
        try:
            self.delay=int(value) if value.isdecimal() else parsedate_to_datetime(value).timestamp()-time.time()
        except (ValueError,TypeError,OverflowError):
            self.delay=1
        self.delay=max(1,self.delay)
        super().__init__(f"HTTP {status} · Server temporarily busy. Try again later.")


def validate_range(status,headers,start,end,size,tag):
    if status==403: raise AccessDenied()
    if status in (301,302,303,307,308): raise Redirected("Range redirected")
    if status in (429,503): raise Throttled(status,headers)
    if status in (408,500,502,504): raise OSError(f"HTTP {status}")
    if status!=206 or headers.get("Content-Range")!=f"bytes {start}-{end}/{size}":
        raise ValueError(f"Range rejected or source changed (HTTP {status}).")
    if headers.get("Content-Encoding","identity").lower()!="identity":
        raise ValueError("Server returned an unexpected encoding.")
    if tag and tag.startswith("date:"):
        if headers.get("Last-Modified")!=tag[5:] or headers.get("ETag"):
            raise ValueError("Drive file changed during transfer.")
    elif tag and headers.get("ETag")!=tag:
        raise ValueError("File changed during transfer.")


def drive_source(url):
    from urllib.parse import parse_qs,urlencode
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in ("drive.google.com","drive.usercontent.google.com") or u.username or u.port not in (None,443):
        return url,None
    args=parse_qs(u.query)
    shared=re.fullmatch(r"/file/d/([A-Za-z0-9_-]{10,})/(?:view|preview)/?",u.path)
    if shared:
        key=shared[1]
        query=dict(export="download",id=key)
        if "resourcekey" in args:query["resourcekey"]=args["resourcekey"][0]
        return "https://drive.usercontent.google.com/download?"+urlencode(query),key
    keys=args.get("id",[])
    if u.path in ("/uc","/download") and len(keys)==1 and re.fullmatch(r"[A-Za-z0-9_-]{10,}",keys[0]):
        return url,keys[0]
    return url,None

def drive_checksum(key,size,link):
    # Optional local bearer token, never sent to redirects or job storage.
    token=os.environ.get("KESTREL_DRIVE_ACCESS_TOKEN")
    if not token or not key or not size:return ""
    endpoint="https://www.googleapis.com/drive/v3/files/"+key+"?fields=id,size,version,sha256Checksum"
    conn=connect(endpoint,link)
    conn.timeout=2
    try:
        with request(conn,endpoint,{"Authorization":"Bearer "+token}) as response:
            if response.status!=200:return ""
            meta=json.loads(response.read(8192))
            digest=meta.get("sha256Checksum","")
            if meta.get("id")==key and meta.get("size")==str(size) and meta.get("version") and re.fullmatch("[a-fA-F0-9]{64}",digest):
                return digest.lower()
    except (OSError,http.HTTPException,TypeError,AttributeError,ValueError):pass
    finally:conn.close()
    return ""

from contextlib import contextmanager
@contextmanager
def probe_response(conn,url,link,policy):
    response=request(conn,url,{"Range":"bytes=0-0"})
    try:
        # Dynamic JSON can echo the Range header, changing the representation.
        mime=response.getheader("Content-Type","").split(";")[0].strip().lower()
        if ((response.status in (405,406,416) and response.getheader("Content-Range")!="bytes */0")
                or (response.status==206 and (response.getheader("Content-Encoding","identity").lower()!="identity"
                    or (mime in ("application/json","text/html","application/xhtml+xml") and not response.getheader("Content-Disposition"))))):
            response.close()
            conn.close()
            response=request(conn,url,{})
        yield response
    finally:
        if not policy or getattr(policy,"body",None)!=(conn,response,link):
            response.close()

def response_name(headers):
    # Prefer the UTF-8 extended parameter even when a legacy name comes first.
    candidates=[]
    match=re.search(r"(?:^|;)\s*filename\*\s*=\s*UTF-8'[^']*'([^;]+)",headers.get("Content-Disposition",""),re.I)
    if match:
        try:candidates.append(unquote(match[1].strip(),errors="strict"))
        except UnicodeError:pass
    try:candidates.append(headers.get_filename())
    except (AttributeError,ValueError,LookupError):pass
    for candidate in candidates:
        if candidate:
            try:return safe_name(candidate)
            except ValueError:pass
    return ""

SCRIPT_SUFFIXES={".php",".php3",".php4",".php5",".phtml",".asp",".aspx",".ashx",".asmx",
                 ".cgi",".jsp",".do",".action",".cfm"}

def url_filename(url):
    try:
        value=safe_name(unquote(urlsplit(url).path.split("/")[-1]))
    except ValueError:return ""
    return "" if Path(value).suffix.lower() in SCRIPT_SUFFIXES else value

def browser_filename(hint,url):
    if not hint:return ""
    try:hint=safe_name(hint)
    except ValueError:return ""
    if not url_filename(url) and hint.lower()==unquote(urlsplit(url).path.split("/")[-1]).lower():
        return ""
    return hint

def filename_suffix(value):
    return next((x for x in (".tar.gz",".tar.bz2",".tar.xz",".tar.zst") if value.lower().endswith(x)),Path(value).suffix)

def archive_stem(value):
    value=short_default(value,True)
    suffix=filename_suffix(value)
    return (value[:-len(suffix)] or "Archive") if suffix else value

def file_name(name,policy,url,original):
    if getattr(policy,"staging",False):return name
    import mimetypes
    supplied=getattr(policy,"filename","")
    hint=browser_filename(getattr(policy,"filename_hint",""),original)
    resolved=url_filename(url) or getattr(policy,"resolved_filename","")
    mime=getattr(policy,"mime","")
    if Path(supplied).suffix.lower() in SCRIPT_SUFFIXES:
        supplied=""
    if Path(hint).suffix.lower() in SCRIPT_SUFFIXES:
        hint=""
    candidates=[supplied,hint,resolved,url_filename(original)]
    source=supplied or hint or next((c for c in candidates if filename_suffix(c)),next(filter(bool,candidates),"Download"))
    mime=getattr(policy,"mime","")
    suffix=filename_suffix(source)
    if not suffix:
        suffix=next((filename_suffix(c) for c in candidates if filename_suffix(c)),"")
        if not suffix:
            suffix={"application/pdf":".pdf","application/zip":".zip","application/x-zip-compressed":".zip","image/jpeg":".jpg",
                    "application/x-7z-compressed":".7z","application/vnd.rar":".rar",
                    "application/x-rar-compressed":".rar"}.get(mime,"")
            if not suffix and mime not in ("","application/octet-stream"):
                suffix=mimetypes.guess_extension(mime) or ""
        if not suffix and not any(candidates):suffix=".bin"
    base=name or short_default(source,False)
    return safe_name(base if Path(base).suffix else base+suffix)

def packaged_file(policy,url,original):
    value=file_name("",policy,url,original)
    return Path(value).suffix.lower() in {
        ".docx",".docm",".xlsx",".xlsm",".pptx",".pptm",".odt",".ods",".odp",
        ".epub",".jar",".apk",".aab",".ipa",".xpi",".vsix",".whl",".nupkg",".msix",".appx"
    }

def drive_date(url,r):
    from email.utils import parsedate_to_datetime,format_datetime
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname!="drive.usercontent.google.com" or r.getheader("ETag"):return
    try:
        stamp=r.getheader("Last-Modified")
        modified=parsedate_to_datetime(stamp)
        if format_datetime(modified,usegmt=True)==stamp and (parsedate_to_datetime(r.getheader("Date"))-modified).total_seconds()>=60:
            return stamp
    except (TypeError,ValueError,AttributeError,OverflowError):pass

def condition(tag):
    return ("If-Unmodified-Since",tag[5:]) if tag.startswith("date:") else ("If-Match",tag)

# Initial throughput target in bytes per second, tuned conservatively for
# continuous Drive responses. Slow or interrupted streams retain their prefix.
DRIVE_STREAM_FLOOR=3.5*1024**2


def verify_drive(stage,stop,control):
    with zipfile.ZipFile(stage) as archive:
        entries=archive.infolist()
        if sum(z.file_size for z in entries)>min(32*1024**3,200*stage.stat().st_size):
            raise ValueError("ZIP too large for automatic verification. Supply a trusted SHA-256.")
        for z in entries:
            with archive.open(z) as stream:
                while stream.read(1024**2):control.checkpoint(stop)

def probe(url, link, stop, policy=None, control=None, transport_links=None):
    if transport_links is None and policy:
        transport_links=policy.transport_links
    sources=list(link.sources())
    candidates=[link] if len(sources)==1 else [
        Link(link.name,ip,index,link.gateway) for _,ip,index in sources]
    refused=None
    last=None
    for route in candidates:
        try:
            result=probe_route(url,link,route,stop,policy,control)
            if transport_links is not None:
                transport_links[link]=route
            return result
        except AccessDenied as exc:
            refused=exc
        except Throttled:
            raise
        except (OSError,http.HTTPException) as exc:
            last=exc
    raise refused or last or OSError("No address available on this adapter")


def probe_route(url, link, route, stop, policy=None, control=None):
    for _ in range(9):
        check(stop)
        if control and control.paused(link): raise Reassign()
        conn = connect(url, route)
        try:
            with probe_response(conn,url,link,policy) as r:
                if r.status in (301, 302, 303, 307, 308):
                    target = urljoin(url, r.getheader("Location"))
                    if urlsplit(url).scheme == "https" and urlsplit(target).scheme != "https":
                        raise ValueError("Refusing insecure redirect.")
                    url = target
                    continue
                if r.status==403: raise AccessDenied()
                if r.status in (429,503): raise Throttled(r.status,r.headers)
                if r.status==406:
                    raise ValueError("Server rejected the download (HTTP 406), including a request without ranges. Refresh the direct link in your browser.")
                if r.status not in (200,206,416):raise http_error(r.status)
                if r.status!=200:identity(r)
                if policy and r.status in (200,206,416):
                    policy.filename=response_name(r.headers)
                    policy.mime=r.getheader("Content-Type","").split(";")[0].strip().lower()
                    policy.resolved_filename=url_filename(url)
                    policy.modified=drive_date(url,r)
                    policy.archive_name=policy.filename if policy.filename.lower().endswith(".zip") else ""
                    if getattr(policy,"drive",None) and policy.mime in ("text/html","application/xhtml+xml") and not policy.filename:
                        raise ValueError("Google Drive returned a page. Check access, quota and download confirmation in your browser.")
                    if policy.mime in ("text/html","application/xhtml+xml") and expects_binary(policy,url):
                        raise ValueError(PAGE_ERROR)
                    if (policy.mime in ("text/html","application/xhtml+xml") and not policy.filename
                            and not url_filename(url)):
                        raise ValueError("The server returned a web page instead of a named download. Open the original link in your browser.")
                if r.status == 200:
                    if policy and getattr(policy,"reuse_body",False):
                        policy.body=(conn,r,link)
                        conn=None
                    tag=r.getheader("ETag","")
                    return url,r.length,tag if re.fullmatch(r'"[^"]*"',tag) else None,False
                if r.status == 416 and r.getheader("Content-Range") == "bytes */0":
                    return url, 0, None, False
                match = re.fullmatch(r"bytes 0-0/([1-9]\d*)", r.getheader("Content-Range", ""))
                if r.status != 206 or not match:
                    raise http_error(r.status)
                if control and control.paused(link): raise Reassign()
                if r.length not in (None,1): raise ValueError("Invalid probe length.")
                first=r.read(1)
                if not first: raise OSError("Empty range response")
                if policy:
                    policy.seed=first
                    policy.account(link,1,1,0)
                    policy.probes+=1
                tag = r.getheader("ETag", "")
                if policy and policy.keep_warm and conn.sock:
                    policy.stash(url,link,conn)
                    conn=None
                return url, int(match[1]), tag if re.fullmatch(r'"[^"]*"', tag) else None, True
        finally:
            if conn:conn.close()
    raise ValueError("Too many redirects.")


def safe_name(name):
    if (not name or name.endswith((" ", ".")) or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"CON|AUX|NUL|PRN|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]",
                            name.split(".")[0].rstrip(), re.I)):
        raise ValueError(f"Unsafe file name {name!r}")
    return name


def space(folder, needed):
    if needed > shutil.disk_usage(folder).free:
        raise ValueError(f"Insufficient space. Output needs {needed / 1024**3:.2f} GiB.")



import time
import tarfile
import zlib
from collections import deque

UNIT = 512 * 1024


class BudgetError(Exception):
    pass


class Reassign(Exception): pass

class AccessDenied(ValueError):
    def __init__(self):
        super().__init__("HTTP 403: Access denied. The link may be expired or restricted to another IP address. Refresh it in your browser.")
class NeedStage(Exception): pass

class Policy:
    """One job's accounting. Reserve payload before sending a request."""
    def __init__(self, caps=None, used=None, rate=0, local=None):
        self.caps = caps or {}
        self.used = used if used is not None else {}
        self.reserved = {}
        self.rate = rate
        self.until=0
        self.mode="smart"
        self.priority={}
        self.strict=False
        self.password=""
        self.seed=b""
        self.route_note=""
        self.forecast=None
        self.write_stalls=0
        self.probes=self.unique=self.duplicates=0
        self.useful={}
        self.first_byte=None
        self.started=time.monotonic()
        self.spans=[]
        self.next_time = 0
        self.local = local
        self.full_verify=False
        self.keep_warm=False
        self.warm={}
        self.endpoints={}
        self.transport_links={}
        self.lock = threading.Lock()

    def stash(self,url,link,conn):
        previous=self.warm.pop((url,link),None)
        if previous:previous.close()
        self.warm[url,link]=conn

    ledger=None
    selection=None
    def attach(self,ledger):
        self.ledger=ledger
        self.lock=ledger.lock

    def remaining(self, link):
        name = link.name
        return min(self.ledger.remaining(name) if self.ledger else 2**63, (self.caps.get(name) or 2**63) - self.used.get(name, 0)
                - self.reserved.get(name, 0))

    def book(self, link, n):
        if self.remaining(link) < n:
            raise BudgetError("Adapter payload limit reached. Increase the budget or select another adapter.")
        if self.ledger:self.ledger.res[link.name]=self.ledger.res.get(link.name,0)+n
        self.reserved[link.name] = self.reserved.get(link.name, 0) + n

    def account(self, link, n, received=0, offset=None):
        with self.lock:
            self.reserved[link.name] -= n
            if self.ledger:self.ledger.release(link.name,n,received)
            self.used[link.name] = self.used.get(link.name, 0) + received

            if offset is not None and received:
                import bisect
                a,b=offset,offset+received
                i=bisect.bisect_left(self.spans,(a,))
                if i and self.spans[i-1][1]>=a: i-=1
                j=i
                overlap=0
                while j<len(self.spans) and self.spans[j][0]<=b:
                    x,y=self.spans[j]
                    overlap+=min(y,b)-max(x,a)
                    a,b=min(x,a),max(y,b)
                    j+=1
                self.spans[i:j]=[(a,b)]
                self.unique+=received-overlap
                self.useful[link.name]=self.useful.get(link.name,0)+received-overlap
                if self.first_byte is None:self.first_byte=round((time.monotonic()-self.started)*1000)
                self.duplicates+=overlap
                return overlap
            return 0

    def pace(self, n, stop, link=None):
        wait=0
        if self.ledger and link:
            with self.lock:
                if self.ledger.cap:
                    now=time.monotonic()
                    self.ledger.next[None]=max(now,self.ledger.next.get(None,0))+n/(self.ledger.cap*1048576)
                    wait=self.ledger.next[None]-now
                rate=self.ledger.row(link.name).get("speed",0)*1048576
                if rate:
                    now=time.monotonic()
                    self.ledger.next[link.name]=max(now,self.ledger.next.get(link.name,0))+n/rate
                    wait=max(wait,self.ledger.next[link.name]-now)
        if self.rate and (not self.until or time.time()<self.until):
            with self.lock:
                now = time.monotonic()
                self.next_time = max(self.next_time, now) + n/self.rate
                wait = max(wait,self.next_time-now)
        if wait and stop.wait(wait):
                check(stop)


import ctypes
NATIVE=None
planner=Path(__file__).resolve().parent/'Core'/'planner.dll'
if os.name=='nt' and planner.is_file():
    NATIVE=ctypes.CDLL(str(planner))
    I,D=ctypes.c_int,ctypes.c_double
    NATIVE.width.argtypes=[I,D,D,I]
    NATIVE.allocate.argtypes=[I,ctypes.POINTER(D),ctypes.POINTER(I),ctypes.POINTER(I)]
    NATIVE.allocate.restype=None
    NATIVE.batch.argtypes=[I,I,I]

    V=ctypes.c_void_p
    U=ctypes.c_ulong
    Q=ctypes.c_ulonglong
    NATIVE.submit.argtypes=[V,V,V,U,Q]
    NATIVE.finish.argtypes=[V,V,U]
    NATIVE.drain.argtypes=[Q,V,I]

class BulkSocket(socket.socket):
    def recv_into(self,buffer,nbytes=0,flags=0):
        size=nbytes or len(buffer)
        if NATIVE and not flags and 65536<=size<=len(buffer) and self.gettimeout():
            target=ctypes.c_char.from_buffer(buffer)
            got=NATIVE.drain(self.fileno(),ctypes.byref(target),size)
            if got>=0:return got
            if got!=-10035:raise ctypes.WinError(-got)
        return super().recv_into(buffer,nbytes,flags)

class AsyncOutput:
    """Eight independent OVERLAPPED slots. Keep buffers alive until completion."""
    def __init__(self,path,offset):
        import _winapi,msvcrt
        self.pending=deque()
        self.failed=None
        self.pos=offset
        # A scanner can hold the staging file briefly after stream fallback.
        for attempt in range(6):
            try:
                self.handle=_winapi.CreateFile(str(path),0x40000000,0,0,3 if offset else 2,0x40000080,0)
                break
            except PermissionError as exc:
                if getattr(exc,"winerror",None)!=32 or attempt==5:
                    raise
                time.sleep(.02*(2**attempt))
        try:self.fd=msvcrt.open_osfhandle(self.handle,os.O_WRONLY|os.O_BINARY)
        except BaseException:
            _winapi.CloseHandle(self.handle)
            raise
    def __enter__(self):return self
    def __exit__(self,*exc):
        try:self.flush()
        finally:os.close(self.fd)
    def tell(self):return self.pos
    def fileno(self):return self.fd
    def complete(self):
        request,data,ptr=self.pending[0]
        err=NATIVE.finish(self.handle,request,len(data))
        self.pending.popleft()
        if err and not self.failed:self.failed=ctypes.WinError(err)
    def flush(self):
        while self.pending:self.complete()
        if self.failed:raise self.failed
    def write(self,data):
        if len(self.pending)>=8:self.complete()
        if self.failed:raise self.failed
        request=(Q*4)()
        ptr=ctypes.c_char_p(data) if isinstance(data,bytes) else ctypes.byref(ctypes.c_char.from_buffer(data))
        self.pending.append((request,data,ptr))
        err=NATIVE.submit(self.handle,request,ptr,len(data),self.pos)
        if err:
            self.pending.pop()
            self.failed=ctypes.WinError(err)
            raise self.failed
        self.pos+=len(data)

def output(path,offset,parallel,size):
    if NATIVE and parallel and size>=8*1024**2:
        if offset:
            with path.open('r+b') as old:old.truncate(offset)
        return AsyncOutput(path,offset)
    if offset:
        f=path.open("r+b",buffering=2*1024**2 if parallel else -1)
        f.seek(offset)
        f.truncate()
        return f
    # Fresh write. Use r+b when file already exists (stream-extract follower reads it concurrently).
    if path.exists():
        f=path.open("r+b",buffering=2*1024**2 if parallel else -1)
        f.seek(0)
        f.truncate()
        return f
    f=path.open("wb",buffering=2*1024**2 if parallel else -1)
    return f

def batch_size(requested,available,lanes):
    if NATIVE:return NATIVE.batch(requested,available,lanes)
    return min(requested,(available+lanes-1)//lanes)

class Scheduler:
    """Track per-stream capacity and allocate a shared gateway's request slots."""
    def __init__(self,links):
        self.links=links
        self.groups={l:l.gateway or l for l in links}
        self.speed={}
        self.delay={}
        self.jitter={}
        self.samples=dict.fromkeys(links,0)
        self.width=dict.fromkeys(links,1)
        self.count=dict.fromkeys(links,2)

    def observe(self,link,n,elapsed,latency):
        speed=n/max(.001,elapsed)
        self.jitter[link]=.8*self.jitter.get(link,0)+.2*abs(speed-self.speed.get(link,speed))/max(1,speed,self.speed.get(link,speed))
        self.speed[link]=.75*self.speed.get(link,speed)+.25*speed
        self.delay[link]=.8*self.delay.get(link,latency)+.2*latency
        self.samples[link]+=1
        if NATIVE:
            self.width[link]=NATIVE.width(self.width[link],self.speed[link],self.delay[link],self.samples[link])
        elif self.samples[link]%3==0:
            # Aim for short requests, with hysteresis around each boundary.
            goal=self.speed[link]*min(.9,.55+self.delay[link])/UNIT
            w=self.width[link]
            if goal>1.5*w: self.width[link]=min(16,w*2)
            elif goal<.65*w: self.width[link]=max(1,w//2)

    def balance(self,enabled):
        groups={}
        for l in self.links:
            if enabled(l): groups.setdefault(self.groups[l],[]).append(l)
        for group in groups.values():
            if NATIVE:
                n=len(group)
                assigned=(I*n)()
                NATIVE.allocate(n,(D*n)(*(self.speed.get(l,0) for l in group)),
                                (I*n)(*(self.samples[l] for l in group)),assigned)
                self.count.update(zip(group,assigned))
                continue
            if len(group)==1:
                l=group[0]
                self.count[l]=2 if self.samples[l]<3 else 3 if self.samples[l]<8 else 4
                continue
            slots={l:1 for l in group}
            ready=all(self.samples[l]>=3 for l in group)
            for _ in range(4-len(group)):
                def priority(l):
                    return (self.speed[l] if ready else 1)/slots[l]
                slots[max(group,key=priority)]+=1
            self.count.update(slots)

    def timeout(self,link):
        predicted=self.width[link]*UNIT/self.speed.get(link,UNIT)
        return min(5,max(1.25,1.7*predicted+2*self.delay.get(link,.15)))


class Remote(io.RawIOBase):
    """Ordered reader over a pool of adaptive, independently routed workers."""
    def __init__(self, url, size, tag, links, stop, report, control, policy, streaming=False):
        super().__init__()
        self.streaming=streaming
        self.url, self.size, self.tag, self.links = url, size, tag, links
        self.stop, self.report, self.control, self.policy = stop, report, control, policy
        self.pos, self.window = 0, 1
        self.prefetch_end=size
        self.cache, self.pending = {}, deque()
        self.cv = threading.Condition()
        self.ending = False
        self.workers = []
        self.next_tune=0
        self.scheduler=Scheduler(links)
        self.pool={l:deque() for l in links}
        self.multiplex={}
        self.redirect_lock=threading.Lock()
        self.redirects={}
        self.endpoints=dict(getattr(policy,"endpoints",{}))
        for link in links:
            warm=policy.warm.pop((self.endpoint(link),link),None)
            if warm:self.pool[link].append(warm)
        if policy.ledger:
            for l in links:policy.ledger.seed(l,self.scheduler)
        self.width,self.count=self.scheduler.width,self.scheduler.count
        self.denied=set()
        self.standard_only=set()
        self.server_limited=False
        self.fatal=None
        self.cooldown=dict.fromkeys(links,0)
        self.direct=False
        self.busy=0
        self.inflight = {}
        self.rescued = set()
        self.tail_retries=0
        self.prefix={}
        self.progress={}
        self.seed=policy.seed if tag else b""
        policy.seed=b""
        self.large=size>=16*1024**2 and policy.mode in ("smart","max")
        self.lanes=4
        if self.large:
            self.lanes=min(getattr(policy,"ceiling",32),max(4,size//(2*1024**2)))
            if policy.mode=="smart" and not url.startswith("https://"):self.lanes=min(8,self.lanes)
        self.origin=urlsplit(url).netloc
        with _pressure_lock:
            self.origin_jobs=_active_origins.setdefault(self.origin,weakref.WeakSet())
            self.origin_jobs.add(self)
        self.routes={}
        for link in links:self.add_route(link)
        self.feedback=Feedback((urlsplit(url).netloc,tuple(l.ip for l in links),policy.mode,
                                getattr(policy,"protocol","standard"),self.lanes),self.lanes,8 if policy.mode=="max" else 4)
        self.experimental=policy.mode=="smart" and getattr(policy,"predictive",False)
        self.feedback.gentle=policy.mode=="smart" and getattr(policy,"predictive",False)
        self.adaptive=self.large
        if not url.startswith("https://"):
            self.feedback.lanes=self.lanes
            self.feedback.protocol="standard"
        self.read_ahead=512 if self.large and policy.mode=="max" else 256 if self.large else 128 if streaming else 64
        for slot in range(1 if size<=UNIT else 2 if size<=4*UNIT else self.lanes):
            for link in links:
                t = threading.Thread(target=self.worker, args=(link,slot), daemon=True)
                t.start()
                self.workers.append(t)

    def add_route(self,link):
        route=Feedback(("protocol",self.origin,link.ip),1)
        if not self.url.startswith("https://"):route.protocol="standard"
        self.routes[link]=route

    def onboard(self,link):
        # Caller holds cv. Removed lanes park behind the normal pause gate.
        if link in self.links:return
        s=self.scheduler
        s.groups[link]=link.gateway or link
        s.samples[link]=0
        self.width[link]=1
        self.count[link]=0
        self.cooldown[link]=0
        self.pool[link]=deque()
        if self.policy.ledger:self.policy.ledger.seed(link,s)
        self.links.append(link)
        self.add_route(link)
        for slot in range(self.lanes):
            t=threading.Thread(target=self.worker,args=(link,slot),daemon=True)
            t.start()
            self.workers.append(t)

    def tune(self):
        p,s=self.policy,self.scheduler
        ready=[l for l in self.links if l not in self.denied and not self.control.paused(l) and
               time.monotonic()>=self.cooldown[l] and p.remaining(l)+p.reserved.get(l.name,0)>0]
        if p.mode=="failover": ready=ready[:1]
        if p.mode=="saver": ready=[l for l in ready if not p.caps.get(l.name)] or ready[:1]
        def score(l):
            return s.speed.get(l,0)/(1+s.delay.get(l,0)+s.jitter.get(l,0))
        if p.mode in ("smart","stable"):
            ready=[l for l in ready if s.samples[l]<1 or not any(
                s.groups[m]==s.groups[l] and s.samples[m]>=3 and score(l)<.32*score(m) for m in ready)]
        s.balance(ready.__contains__)
        # Reserve slow paths for work with enough lead time.
        p.route_note=""
        if self.experimental and len(ready)==2 and all(s.samples[l]>=2 for l in ready):
            a,b=sorted(ready,key=score,reverse=True)
            left=max(0,self.size-p.unique)
            p.forecast=round(route_saving(left,score(a),score(b),s.delay.get(b,0)),3)
            if (getattr(p,"predictive",False) and not self.streaming and not any(p.caps.values()) and not p.rate and left>0
                    and p.forecast<.08 and score(b)<.45*score(a) and not self.cooldown[a]):
                ready=[a]
                p.route_note="Finishing on the faster adapter"
        self.background={l for l in ready if p.mode=="smart" and s.samples[l] and
                         any(s.samples[m]>=2 and score(l)<.6*score(m) for m in ready)}
        for l in self.links:
            if l not in ready: self.count[l]=0
            elif p.mode=="max": self.count[l]=4
            elif p.mode=="custom": self.count[l]=max(1,min(4,int(p.priority.get(l.name,2))))
            elif p.mode=="stable": self.count[l]=1 if s.jitter.get(l,0)>.4 else 2
            elif p.mode=="smart" and s.jitter.get(l,0)>.7: self.count[l]=2 if len(ready)==1 else 1

        # Amortize latency without increasing saver mode's connection count.
        if p.mode=="saver" and p.selection and self.window>=32 and not p.rate:
            for l in ready:
                if not p.caps.get(l.name) and s.samples[l]>=4 and s.delay.get(l,0)>.18:
                    self.width[l]=max(self.width[l],4)
        # Fill the read-ahead window even when individual ranges vary in speed.
        # Share parallelism across active links and back off after range failures.
        if self.large and self.window>=32 and not p.rate and ready:
            if self.adaptive:
                self.feedback.update(p.unique,time.monotonic())
            lanes=self.feedback.lanes if self.adaptive else self.lanes
            allocation={link:1 for link in ready}
            for _ in range(lanes-len(ready)):
                best=max(ready,key=lambda l:(score(l) if all(s.samples[x]>=2 for x in ready) else 1)/allocation[l])
                allocation[best]+=1
            for link in ready:
                if p.caps.get(link.name) or link in self.background:
                    continue
                if time.monotonic()<self.cooldown[link]+10 and self.cooldown[link]:
                    self.count[link]=min(self.count[link],2)
                    continue
                self.count[link]=allocation[link]
                self.width[link]=16 if s.samples[link]>=6 and score(link)>6*1024**2 else 8
        if self.server_limited:
            p.route_note="Server limited parallel requests"
            for link in ready:
                self.count[link]=min(self.count[link],1)

    def gate(self,link):
        while self.control.paused(link):
            if self.ending or self.stop.wait(.025): raise Cancelled()
            if self.control.paused(link) and any(not self.control.paused(l) and
                    self.policy.remaining(l)>0 for l in self.links if l!=link and l not in self.denied):
                raise Reassign()
        check(self.stop)

    def claim(self, link, slot):
        with self.cv:
            while not self.ending:
                if self.stop.is_set():
                    return
                while self.pending and self.pending[0][1].done():
                    self.pending.popleft()
                if self.pending and time.monotonic()>=self.next_tune:
                    with self.policy.lock:
                        self.tune()
                        self.next_tune=time.monotonic()+.05
                        if not any(self.count.values()) and not self.control.paused() and not any(
                            self.policy.remaining(l)>0 or self.policy.reserved.get(l.name,0)
                            for l in self.links if l not in self.denied and not self.control.paused(l)):
                            self.pending.popleft()[1].set_exception(BudgetError("Insufficient active data budget. Adjust limits and resume."))
                            self.cv.notify_all()
                            continue
                if link in self.denied: return
                rescue=bool(not self.server_limited and self.pending and self.pending[0][1] in self.rescued and self.count[link]==1 and slot==1)
                # Membership changes only at job startup/close. Avoid locking every worker wakeup.
                peers=len(self.origin_jobs) if self.experimental else 1
                if self.busy>=self.lanes or (peers>1 and self.busy>=max(1,32//peers)) or time.monotonic()<_pressure.get(self.origin,0) or not self.pending or (slot >= self.count[link] and not rescue) or self.control.paused(link) or time.monotonic()<self.cooldown[link]:
                    self.cv.wait(.15)
                    continue
                if link in self.background and len(self.pending)>12 and not self.rescued:
                    item=self.pending[8]
                    if not item[1].done() and item[1] not in self.inflight:
                        del self.pending[8]
                        self.pending.appendleft(item)
                start, future, attempt = self.pending[0]
                if future in self.rescued and future in self.inflight:
                    owner=self.inflight[future][0]
                    if (link==owner and len(self.links)>1) or self.policy.caps.get(link.name):
                        self.cv.wait(.1)
                        continue
                if start==0 and self.seed:
                    self.prefix[future]=self.seed
                    self.seed=b""
                length = min(UNIT, self.size-start*UNIT)-len(self.prefix.get(future,b""))
                with self.policy.lock:
                    room = self.policy.remaining(link)
                    if room > 0:
                        length=min(room,length)
                        batch = [self.pending.popleft()]
                        free=max(1,sum(self.count.values())-self.busy)
                        width=1 if attempt else batch_size(self.width[link],len(self.pending)+1,free)
                        if (self.direct or (self.streaming and self.window>=32 and self.policy.mode in ("smart","max"))) and self.size>=64*1024**2 and not self.scheduler.samples[link] and not attempt and not self.policy.rate and not self.policy.caps.get(link.name):
                            width=max(width,min(4,(len(self.pending)+1)//free))
                        if self.large and start*UNIT>=self.size*.90:
                            width=min(width,2 if len(self.pending)>self.lanes else 1)
                        compact=(self.experimental and len(self.links)==1 and self.size<=2*UNIT and start==0 and not attempt
                                 and self.policy.mode=="smart" and not self.streaming and not any(self.policy.caps.values())
                                 and len(self.prefix.get(future,b""))==1 and future not in self.rescued)
                        if compact:width=2
                        elif link in self.background or future in self.prefix or length<UNIT or future in self.rescued:
                            width=1
                        while self.pending and len(batch)<width:
                            i,f,k = self.pending[0]
                            if i!=start+len(batch) or k!=attempt or f.done() or f in self.prefix or f in self.rescued:
                                break
                            extra = min(UNIT,self.size-i*UNIT)
                            if length+extra>room:
                                break
                            length += extra
                            batch.append(self.pending.popleft())
                        self.policy.book(link,length)
                        for i,f,k in batch:
                            self.inflight.setdefault(f,(link,time.monotonic()))
                        self.busy+=1
                        self.policy.live_requests=self.busy
                        return batch,length,self.prefix.get(future,b"")
                    if not any(self.policy.remaining(l)>0 or self.policy.reserved.get(l.name,0)
                               for l in self.links if l not in self.denied and not self.control.paused(l)):
                        self.pending.popleft()
                        future.set_exception(BudgetError("Insufficient active data budget. Adjust limits or adapters and resume."))
                self.cv.wait(.15)

    def worker(self, link, slot):
        with assigned(0 if self.streaming or self.large else None):
            self.network_worker(link,slot)

    def endpoint(self,link):
        return self.endpoints.get(link,getattr(self.policy,"original",self.url))

    def refresh_endpoint(self,old,link):
        with self.redirect_lock:
            if old!=self.endpoint(link):return
            if not self.tag or self.redirects.get(link,0)>=2:
                raise ValueError("Cannot confirm redirected source.")
            self.redirects[link]=self.redirects.get(link,0)+1
            with self.policy.lock:self.policy.book(link,1)
            try:
                url,size,tag,ranges=probe(getattr(self.policy,"original",old),link,self.stop,control=self.control,
                                          transport_links=self.policy.transport_links)
            finally:
                self.policy.account(link,1,1)
            if not ranges or size!=self.size or tag!=self.tag:
                raise ValueError("Redirected source changed.")
            with self.cv:
                self.endpoints[link]=url
                self.policy.endpoints[link]=url
                pool=self.pool[link]
                while pool:pool.pop().close()

    def network_worker(self, link, slot):
        conn = None
        try:
            while (claim := self.claim(link,slot)):
                batch,n,prefix = claim
                start = batch[0][0]*UNIT+len(prefix)
                duplicate=0
                then=time.monotonic()
                request_start=then
                winner=False
                end = start+n-1
                data = bytearray()
                error = None
                protocol=getattr(self.policy,"protocol","standard")
                auto=protocol=="auto"
                request_url=self.endpoint(link)
                released=0
                def consume(piece):
                    nonlocal duplicate,released
                    self.gate(link)
                    if self.ending: raise Cancelled()
                    if len(data)+len(piece)>n:raise ValueError("Oversized response")
                    duplicate+=self.policy.account(link,len(piece),len(piece),start+len(data))
                    data.extend(piece)
                    sample=(time.monotonic(),n-len(data))
                    for _,future,_ in batch[released:]:
                        if self.inflight.get(future,(None,))[0]==link:
                            self.progress[future]=sample
                    # Keep the last block private until response completion.
                    # Copy each earlier block so the receive buffer can still grow.
                    if not prefix and len(batch)>1 and len(data)>=(released+1)*UNIT and released<len(batch)-1:
                        with self.cv:
                            while released<len(batch)-1 and len(data)>=(released+1)*UNIT:
                                future=batch[released][1]
                                if not future.done():
                                    future.set_result(bytes(memoryview(data)[released*UNIT:(released+1)*UNIT]))
                                self.progress.pop(future,None)
                                self.inflight.pop(future,None)
                                released+=1
                            self.cv.notify_all()
                    self.policy.pace(len(piece),self.stop,link)
                    return len(piece)
                try:
                    self.gate(link)
                    if all(f.done() for _,f,_ in batch): raise Reassign()
                    if auto:
                        with self.cv:
                            protocol=self.routes[link].choose() if self.adaptive and n>=UNIT  and link not in self.standard_only else "standard"
                    if protocol in ("h2","h3") and request_url.startswith("https://"):
                        from native240 import RangeClient, RangePool
                        if conn and not isinstance(conn,RangeClient):
                            conn.close()
                            conn=None
                        if not conn:
                            try:conn=RangeClient()
                            except ImportError as exc:
                                if not auto:raise
                                raise OSError("Native transport unavailable") from exc
                        pool=None
                        if not self.policy.rate and not self.policy.caps.get(link.name):
                            with self.cv:
                                key=(link,protocol)
                                if key not in self.multiplex:
                                    self.multiplex[key]=RangePool()
                                pool=self.multiplex[key]
                        route=self.policy.transport_links.get(link,link)
                        latency,version=conn.fetch(request_url,route,protocol,start,end,self.size,self.tag,consume,pool)
                        self.report("http",link,206,latency)
                        self.report("transport",link,version)
                        if len(data)!=n:raise OSError("Short range")
                    else:
                        if conn:
                            conn.close()
                            conn=None
                        if not conn:
                            with self.cv:
                                request_url=self.endpoint(link)
                                if self.pool[link]:conn=self.pool[link].pop()
                            if not conn:conn=connect(request_url,self.policy.transport_links.get(link,link))
                        headers = {"Range":f"bytes={start}-{end}"}
                        if self.tag:
                            headers.update([condition(self.tag)])
                        then=time.monotonic()
                        with request(conn,request_url,headers) as r:
                            latency=time.monotonic()-then
                            self.report("http",link,r.status,latency)
                            self.report("transport",link,"HTTP/1.1")
                            validate_range(r.status,r.headers,start,end,self.size,self.tag)
                            body_start=time.monotonic()
                            while len(data)<n:
                                check(self.stop)
                                if self.ending:
                                    raise Cancelled()
                                self.gate(link)
                                if self.rescued and all(f.done() for _,f,_ in batch): raise Reassign()
                                piece=r.read1(min(65536 if (self.policy.ledger and self.policy.ledger.cap) or self.policy.rate or self.policy.caps.get(link.name) else UNIT,n-len(data)))
                                if not piece:
                                    raise OSError("Short block")
                                consume(piece)
                                elapsed=time.monotonic()-body_start
                                # A trickle keeps socket timeouts alive. Keep validated
                                # prefixes and request only the missing suffix.
                                if (self.tag and slow_body(elapsed,len(data),n-len(data)) and
                                    not self.policy.rate and not self.policy.caps.get(link.name)
                                    and not (self.policy.ledger and self.policy.ledger.cap)):
                                    conn.close()
                                    break
                            if len(data)==n and r.read(1):
                                raise ValueError("Oversized block")
                        if conn.sock:
                            with self.cv:
                                if request_url==self.endpoint(link):
                                    self.pool[link].append(conn)
                                else:
                                    conn.close()
                            conn=None
                except Exception as exc:
                    error=exc
                    if conn:
                        conn.close()
                        conn=None
                finally:
                    self.policy.account(link,n-len(data))
                    if data:
                        self.report("bytes",link,len(data))
                if isinstance(error,Redirected):
                    try:
                        self.refresh_endpoint(request_url,link)
                        error=Reassign()
                    except Exception as exc:
                        error=exc
                with self.cv:
                    self.busy-=1
                    self.policy.live_requests=self.busy
                    if isinstance(error,AccessDenied) and auto and protocol in ("h2","h3") and not data:
                        # The HTTP/1.1 probe succeeded. Confirm denial using that
                        # transport before disabling the entire adapter.
                        self.standard_only.add(link)
                        error=Reassign()
                    if error and not isinstance(error,(Cancelled,Reassign)):
                        self.feedback.failed(None)
                        self.routes[link].failed(protocol if auto else None)
                    elif auto and n>=UNIT and not error:
                        self.routes[link].observe(protocol,len(data)/max(.001,time.monotonic()-request_start))
                    self.next_tune=0
                    if isinstance(error,AccessDenied):
                        if link not in self.denied:
                            self.denied.add(link)
                            self.count[link]=0
                            self.report("denied",link,403)
                        if all(l in self.denied or l not in self.control._active for l in self.links):
                            self.fatal=error
                            for _,future,_ in list(self.pending)+batch:
                                if not future.done(): future.set_exception(error)
                            self.pending.clear()
                            self.cv.notify_all()
                            return
                        # Only retry the failed ranges on other selected adapters.
                        error=Reassign()
                    if isinstance(error,Reassign):
                        for item in reversed(batch):
                            self.inflight.pop(item[1],None)
                            if not item[1].done(): self.pending.appendleft(item)
                    elif error:
                        self.width[link]=1
                        self.scheduler.samples[link]=0
                        until=time.monotonic()+.4*2**min(batch[0][2],3)
                        self.cooldown[link]=max(self.cooldown[link],until)
                        if isinstance(error,Throttled):
                            self.server_limited=True
                            with _pressure_lock:
                                now=time.monotonic()
                                for host in list(_pressure):
                                    if _pressure[host]<=now:del _pressure[host]
                                _pressure[self.origin]=max(_pressure.get(self.origin,0),now+error.delay)
                            for peer in self.links:
                                self.cooldown[peer]=max(self.cooldown[peer],time.monotonic()+error.delay)
                        for i,f,k in reversed(batch):
                            if f.done():
                                continue
                            if isinstance(error,(http.HTTPException,OSError)) and k<4:
                                self.pending.appendleft((i,f,k+1))
                                self.inflight.pop(f,None)
                            else:
                                f.set_exception(error)
                        if not isinstance(error,Cancelled):
                            self.report("retry",link,str(error))
                    else:
                        self.scheduler.observe(link,len(data),time.monotonic()-then,latency)
                        if self.policy.ledger:self.policy.ledger.observe(link,self.scheduler)
                        if len(data)<n:self.width[link]=1
                        # The request offset was fixed at claim time. A concurrent
                        # rescue may have saved overlapping bytes since then.
                        blocks=prefix+bytes(data) if prefix else data
                        for offset,(i,f,k) in enumerate(batch):
                            if not f.done():
                                saved=self.prefix.pop(f,b"")
                                required=min(UNIT,self.size-i*UNIT)
                                part=memoryview(blocks)[offset*UNIT:offset*UNIT+required]
                                if part.readonly or not self.direct or len(part)<UNIT:part=bytes(part)
                                if len(part)<required:
                                    self.prefix[f]=saved if len(saved)>len(part) else part
                                    self.pending.appendleft((i,f,k))
                                else:
                                    winner=True
                                    f.set_result(part)
                            self.progress.pop(f,None)
                            self.inflight.pop(f,None)
                        self.report("tuning",link,self.count[link],self.width[link]*UNIT)
                    self.cv.notify_all()
                self.report("range",link,start,n,len(data),duplicate,winner,round(time.monotonic()-then,4))
                if error and not isinstance(error,Reassign):
                    if not self.ending: self.stop.wait(.4*2**min(batch[0][2],3))
        finally:
            if conn:
                conn.close()

    def close(self):
        if not self.closed:
            with self.cv:
                self.ending=True
                with _pressure_lock:self.origin_jobs.discard(self)
                self.cv.notify_all()
            for t in self.workers:
                t.join()
            for multi in self.multiplex.values():
                multi.close()
            for link,pool in self.pool.items():
                if pool and self.policy.keep_warm and not self.streaming and not self.direct:
                    self.policy.stash(self.endpoint(link),link,pool.pop())
                while pool:pool.pop().close()
            super().close()

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self,offset,whence=0):
        new=(0,self.pos,self.size)[whence]+offset
        if new<0: raise OSError("Negative seek")
        self.pos=new
        return new

    def rescue(self,i,f):
        if not self.server_limited and f in self.inflight and not self.policy.rate and f not in self.rescued and not self.control.paused():
            owner,since=self.inflight[f]
            last,left=self.progress.get(f,(since,UNIT))
            s=self.scheduler
            cost=min((s.delay.get(l,.2)+UNIT/max(1,s.speed.get(l,UNIT)) for l in self.links
                      if (l!=owner or (len(self.links)==1 and self.count[l]>0)) and l not in self.denied and not self.control.paused(l) and not self.policy.caps.get(l.name)),default=float("inf"))
            idle=time.monotonic()-last
            # An otherwise idle adapter can finish the last slow range even
            # when a trickle of bytes keeps resetting the stall timer.
            tail=False
            if (self.large and not self.streaming and self.policy.mode in ("smart","max")
                    and len(self.links)==2 and self.tail_retries<8 and not self.pending
                    and not f.done() and not any(self.policy.caps.values())
                    and self.policy.remaining(owner)>self.size and len(self.inflight)<=16
                    and all(l==owner for l,_ in self.inflight.values())
                    and time.monotonic()-since>max(.75,2*cost)):
                other=next(l for l in self.links if l!=owner)
                tail=(self.count[other]>0 and time.monotonic()>=self.cooldown[other]
                      and self.policy.remaining(other)>self.size and left>=UNIT//2
                      and s.speed.get(other,0)>1.5*s.speed.get(owner,UNIT))
            if (self.policy.mode in ("smart","max","custom") and len(self.prefix.get(f,b""))<=1
                and not self.policy.caps.get(owner.name) and (tail or
                (idle>min(3,s.timeout(owner)) and idle+left/max(1,s.speed.get(owner,UNIT))>cost+.4))):
                if tail:self.tail_retries+=1
                self.rescued.add(f)
                self.pending.appendleft((i,f,0))
                self.report("rescue",owner,i)
                self.cv.notify_all()

    def read(self,n=-1):
        n=self.size-self.pos if n<0 else min(n,self.size-self.pos)
        if n>64*1024**2:
            raise ValueError("ZIP directory exceeds 64 MiB.")
        out=bytearray()
        while len(out)<n:
            self.control.checkpoint(self.stop)
            i,offset=divmod(self.pos,UNIT)
            with self.cv:
                if self.fatal: raise self.fatal
                if self.direct:
                    # Sequential readers never seek backwards during the copy.
                    self.cache.pop(i-1,None)
                for j in (() if self.direct else list(self.cache)):
                    if j!=(self.size-1)//UNIT and (j<i-1 or (j>=i+self.window and self.window==1)):
                        old=self.cache.pop(j)
                        old.cancel()
                        self.prefix.pop(old,None)
                        self.progress.pop(old,None)
                        self.rescued.discard(old)
                        self.inflight.pop(old,None)
                # Refill sequential lookahead in groups, retaining in-flight work.
                refill=self.window<32 or i not in self.cache or i+self.window-32 not in self.cache
                # Always serve the requested block, but bound speculative ZIP reads.
                limit=max(i+1,(min(self.prefetch_end,self.size)+UNIT-1)//UNIT)
                for j in range(i,min(i+self.window,limit)) if refill else ():
                    if j not in self.cache:
                        self.cache[j]=Future()
                        if j==0 and self.seed and len(self.seed)==min(UNIT,self.size):
                            self.cache[j].set_result(self.seed)
                            self.seed=b""
                        else: self.pending.append((j,self.cache[j],0))
                f=self.cache[i]
                if self.experimental and self.streaming and self.pending and self.pending[0][0]!=i and not f.done() and f not in self.inflight:
                    urgent=next((item for item in self.pending if item[1] is f),None)
                    if urgent:
                        self.pending.remove(urgent)
                        self.pending.appendleft(urgent)
                if self.pending:self.cv.notify_all()
                while not f.done():
                    check(self.stop)
                    self.cv.wait(.2)
                    self.rescue(i,f)
            if not out and not offset and n==len(f.result()):
                self.pos+=n
                return f.result()
            chunk=f.result()[offset:offset+n-len(out)]
            out.extend(chunk)
            self.pos+=len(chunk)
        return bytes(out)

def write_ranges(remote,stage,offset,digest,state,meta,report,verified_blocks=None):
    """Write ready blocks immediately. Only a contiguous verified prefix advances offset."""
    size=remote.size
    stop,control=remote.stop,remote.control
    completed={}
    checkpoint=time.monotonic()
    first=offset//UNIT
    count=(size+UNIT-1)//UNIT
    window=min(256,remote.read_ahead)
    scheduled=first
    with stage.open("r+b" if stage.exists() else "w+b",buffering=0) as dst:
        dst.truncate(size)
        # A sparse set of durable out-of-order blocks with their individual hashes.
        for key,checksum in state.get("ahead",{}).items():
            index=int(key)
            if not first<=index<count:continue
            if verified_blocks is not None and index in verified_blocks:
                completed[index]=checksum
                report("progress",min(UNIT,size-index*UNIT))
                continue
            if index>=min(count,first+window):continue
            dst.seek(index*UNIT)
            data=dst.read(UNIT)
            if hashlib.sha256(data).hexdigest()==checksum:
                completed[index]=checksum
                report("progress",len(data))
        while first in completed:
            dst.seek(first*UNIT)
            data=dst.read(min(UNIT,size-first*UNIT))
            if hashlib.sha256(data).hexdigest()!=completed[first]:break
            digest.update(data)
            del completed[first]
            first+=1
            if first%8==0 and first*UNIT<=size:state["blocks"][str(first*UNIT)]=digest.hexdigest()
        scheduled=max(scheduled,first)

        def save():
            start=time.monotonic()
            os.fsync(dst.fileno())
            state.update(offset=min(size,first*UNIT),hash=digest.hexdigest(),ahead=completed.copy())
            _cache_prefix(meta,stage,state["offset"],digest.copy())
            atomic(meta,state)
            report("checkpoint_ms",round((time.monotonic()-start)*1000))

        try:
            while first<count:
                control.checkpoint(stop)
                with remote.cv:
                    if remote.fatal:raise remote.fatal
                    before=scheduled
                    while scheduled<min(count,first+window):
                        if scheduled not in completed:
                            future=remote.cache[scheduled]=Future()
                            remote.pending.append((scheduled,future,0))
                        scheduled+=1
                    if before!=scheduled:remote.cv.notify_all()
                    ready=[i for i,f in remote.cache.items() if f.done()]
                    if not ready and first not in completed:
                        remote.cv.wait(.15)
                        remote.rescue(first,remote.cache[first])
                        continue
                    pieces=[(i,remote.cache.pop(i).result()) for i in ready]
                for i,data in pieces:
                    if len(data)!=min(UNIT,size-i*UNIT):raise OSError("Incomplete range")
                    dst.seek(i*UNIT)
                    if dst.write(data)!=len(data):raise OSError("Short offset write")
                    completed[i]=hashlib.sha256(data).hexdigest()
                    report("progress",len(data))
                while first in completed:
                    dst.seek(first*UNIT)
                    data=dst.read(UNIT)
                    if hashlib.sha256(data).hexdigest()!=completed[first]:raise OSError("Range changed on disk")
                    digest.update(data)
                    del completed[first]
                    first+=1
                    if first%8==0 and first*UNIT<=size:state["blocks"][str(first*UNIT)]=digest.hexdigest()
                if time.monotonic()-checkpoint>=15:
                    save()
                    checkpoint=time.monotonic()
        finally:
            if remote.policy.local:save()

VERIFY_CHUNK = 2 * 1024 * 1024


@dataclass(frozen=True)
class SourceIdentity:
    size: int | None
    validator: str
    filename: str

    @classmethod
    def from_transfer(cls, size, tag, expected, target_name):
        return cls(size, expected or tag or "", target_name)


# In-process verified-prefix cache. state.json keeps byte-0 hash invariants
# so cold starts and externally modified files still trigger full verification;
# a reconnect inside the same process reuses this digest instead of re-hashing
# tens of gigabytes already fsync'd to disk.
_PREFIX_CACHE = {}


def _cache_prefix(meta, stage, offset, digest):
    if meta is None or offset <= 0:
        return
    try:
        st = stage.stat()
    except OSError:
        return
    _PREFIX_CACHE[str(Path(meta).resolve())] = (int(offset), digest.copy(), st.st_size, st.st_mtime_ns)


def _get_anchor(meta, stage, state, limit):
    if meta is None:
        return None
    hit = _PREFIX_CACHE.get(str(Path(meta).resolve()))
    if not hit:
        return None
    offset, digest, size, mtime = hit
    if not 0 < offset <= limit:
        return None
    try:
        st = stage.stat()
    except OSError:
        return None
    if st.st_size != size or st.st_mtime_ns != mtime:
        return None
    if state.get("offset") != offset or state.get("hash") != digest.hexdigest():
        return None
    return offset, digest.copy()


def _clear_anchor(meta):
    if meta is not None:
        _PREFIX_CACHE.pop(str(Path(meta).resolve()), None)


@dataclass
class VerifyPlan:
    verified_prefix: int
    verified_blocks: set[int]
    verified_hash: str
    digest: object

    @classmethod
    def verify(cls, stage, size, state, stop, control, report, expected="", meta=None, anchor=None):
        report("phase", "verify")
        report("status", "Checking existing data")
        digest = hashlib.sha256()
        anchor_offset = 0
        if anchor and not expected:
            checked_anchor, cached = anchor
            if state.get("offset") == checked_anchor and state.get("hash") == cached.hexdigest():
                anchor_offset = checked_anchor
                digest = cached.copy()
                report("check_progress", anchor_offset)
        state.setdefault("blocks", {})
        state.setdefault("ahead", {})
        if not stage.exists():
            report("check_total", size or 0)
            report("check_progress", 0)
            report("verified", 0)
            return cls(0, set(), digest.hexdigest(), digest)
        file_size = stage.stat().st_size
        limit = min(file_size, size) if size is not None else file_size
        report("check_total", limit)
        blocks = state.get("blocks", {})
        ahead = state.get("ahead", {})
        has_expected = bool(expected)
        has_checkpoint = bool(blocks or ahead or state.get("hash"))
        if not has_expected and not has_checkpoint and not anchor_offset:
            report("check_progress", 0)
            report("verified", 0)
            return cls(0, set(), digest.hexdigest(), digest)
        verified_prefix = anchor_offset
        verified_digest = digest.copy()
        verified_blocks = set()
        prefix_broken = False
        checked = anchor_offset
        last_report = anchor_offset
        with stage.open("rb") as existing:
            if anchor_offset:
                existing.seek(anchor_offset)
            while checked < limit:
                control.checkpoint(stop)
                buf = existing.read(min(VERIFY_CHUNK, limit - checked))
                if not buf:
                    break
                pos = 0
                while pos < len(buf):
                    chunk = buf[pos:pos + UNIT]
                    blk_idx = (checked + pos) // UNIT
                    end_pos = checked + pos + len(chunk)
                    if not prefix_broken:
                        digest.update(chunk)
                        if has_expected and size is not None and end_pos == size:
                            if digest.hexdigest() == expected:
                                verified_prefix = size
                                verified_digest = digest.copy()
                        elif str(end_pos) in blocks:
                            if blocks[str(end_pos)] == digest.hexdigest():
                                verified_prefix = end_pos
                                verified_digest = digest.copy()
                            else:
                                prefix_broken = True
                                report("repair", verified_prefix)
                        elif state.get("offset") and end_pos == state.get("offset") and state.get("hash"):
                            if state["hash"] == digest.hexdigest():
                                verified_prefix = end_pos
                                verified_digest = digest.copy()
                            else:
                                prefix_broken = True
                                report("repair", verified_prefix)
                    if str(blk_idx) in ahead:
                        expected_len = min(UNIT, size - blk_idx * UNIT) if size is not None else len(chunk)
                        if len(chunk) == expected_len and hashlib.sha256(chunk).hexdigest() == ahead[str(blk_idx)]:
                            verified_blocks.add(blk_idx)
                    pos += len(chunk)
                checked += len(buf)
                if checked - last_report >= 1 * 1024 * 1024 or checked == limit or checked <= anchor_offset + 1 * 1024 * 1024:
                    report("check_progress", checked)
                    last_report = checked
        if has_expected and size is not None and verified_prefix == size:
            count = (size + UNIT - 1) // UNIT
            verified_blocks.update(range(count))
        state["blocks"] = {k: v for k, v in blocks.items() if int(k) <= verified_prefix}
        state["ahead"] = {str(b): ahead[str(b)] for b in sorted(verified_blocks) if b * UNIT >= verified_prefix and str(b) in ahead}
        state["offset"] = verified_prefix
        state["hash"] = verified_digest.hexdigest()
        if meta is not None:
            atomic(meta, state)
        report("verified", verified_prefix)
        return cls(verified_prefix, verified_blocks, verified_digest.hexdigest(), verified_digest)


def atomic(path, obj):
    tmp=path.with_suffix(".new")
    with tmp.open("w",encoding="utf8") as f:
        f.write(json.dumps(obj,ensure_ascii=False,separators=(",",":")))
        f.flush()
        os.fsync(f.fileno())
    # Windows readers can briefly block replacement of a queue record.
    for delay in (0.01, 0.03, 0.09, 0.27):
        try:
            tmp.replace(path)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32):
                raise
            time.sleep(delay)
    tmp.replace(path)


def validate_tree(root):
    if root.is_symlink() or root.is_junction():
        raise ValueError("Unsafe staging path.")
    if root.is_dir():
        for p in root.rglob("*"):
            if p.is_symlink() or p.is_junction() or (p.is_file() and p.stat().st_nlink>1):
                raise ValueError("Unexpected link in staging folder.")


def short_default(value,extract):
    # Signed paths may contain hundreds of characters and should not be displayed.
    if len(value)>120:
        return "Archive" if extract else "Download"+(Path(value).suffix if re.fullmatch(r"\.[a-zA-Z0-9]{1,10}",Path(value).suffix) else "")
    return value

def stream_zstd(remote,z,dst,stop,report,offset=0):
    from backports import zstd
    remote.seek(z.header_offset)
    header=remote.read(30)
    if len(header)!=30: raise zipfile.BadZipFile("Truncated ZIP header.")
    sig,_,flags,method,_,_,_,_,_,n,extra=struct.unpack("<4s5H3I2H",header)
    if sig!=b"PK\x03\x04" or method!=z.compress_type or flags!=z.flag_bits:
        raise zipfile.BadZipFile("ZIP headers disagree.")
    if remote.read(n).decode("utf8" if flags&2048 else "cp437")!=z.orig_filename:
        raise zipfile.BadZipFile("ZIP paths disagree.")
    start=remote.tell()+extra
    if start+z.compress_size>z._end_offset:
        raise zipfile.BadZipFile("Overlapping ZIP entries.")
    remote.seek(start)
    remain=z.compress_size
    crc=written=0
    skip=offset
    decoder=zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max:27})
    while not decoder.eof:
        remote.control.checkpoint(stop)
        block=b""
        if decoder.needs_input:
            if not remain:raise zipfile.BadZipFile("Truncated Zstandard frame.")
            block=remote.read(min(BUFFER,remain))
            if not block:raise zipfile.BadZipFile("Incomplete ZIP entry.")
            remain-=len(block)
        data=decoder.decompress(block,min(BUFFER,z.file_size-written+1))
        if data:
            written+=len(data)
            if written>z.file_size:raise zipfile.BadZipFile("ZIP size exceeded.")
            crc=zlib.crc32(data,crc)
            if skip:
                data=data[max(0,skip-(written-len(data))):]
            if data:
                dst.write(data)
                report("progress",len(data))
    if remain or decoder.unused_data or written!=z.file_size or crc!=z.CRC:
        raise zipfile.BadZipFile("Zstandard entry failed size or CRC verification.")


ZIP_RESUME_VERSION=1
ZIP_RESUME_INTERVAL=32*1024**2


class ZipResume:
    """Durable CRC-checked prefix checkpoint for each streaming ZIP entry."""
    def __init__(self,path,source=None):
        self.path=Path(path)
        self.source=source
        self.lock=threading.Lock()
        self.entries={}
        if self.path.is_file():
            try:data=json.loads(self.path.read_text(encoding="utf8"))
            except (ValueError,OSError):data={}
            if isinstance(data,dict) and data.get("version")==ZIP_RESUME_VERSION and (source is None or data.get("source")==source):
                entries=data.get("entries")
                if isinstance(entries,dict):
                    self.entries={k:{"size":int(v["size"]),"crc":int(v["crc"])&0xffffffff} for k,v in entries.items()
                                  if isinstance(k,str) and isinstance(v,dict) and isinstance(v.get("size"),int)
                                  and isinstance(v.get("crc"),int) and v["size"]>=0 and 0<=v["crc"]<=0xffffffff}

    def get(self,z):
        with self.lock:
            item=self.entries.get(z.filename)
            return (item["size"],item["crc"]) if item else (0,0)

    def update(self,z,size,crc):
        with self.lock:
            old=self.entries.get(z.filename)
            if old and old["size"]>size:return
            self.entries[z.filename]={"size":int(size),"crc":int(crc)&0xffffffff}
            atomic(self.path,{"version":ZIP_RESUME_VERSION,"source":self.source,"entries":dict(self.entries)})

    def drop(self,z):
        with self.lock:
            if z.filename in self.entries:
                self.entries.pop(z.filename)
                atomic(self.path,{"version":ZIP_RESUME_VERSION,"source":self.source,"entries":dict(self.entries)})


def file_crc(path,limit=None):
    crc=0
    left=limit
    with Path(path).open("rb") as f:
        while chunk:=f.read(BUFFER if left is None else min(BUFFER,left)):
            crc=zlib.crc32(chunk,crc)
            if left is not None:left-=len(chunk)
    return crc,0 if left is None else left


def verify_zip_prefix(remote,archive,z,path,size,crc,resume,control,stop,report):
    """Validate an existing partial entry against the decompressed archive prefix."""
    if not 0<size<z.file_size:return False
    report("status","Verifying existing partial data")
    report("check_total",size)
    done=0
    stream_crc=0
    checkpoint=0
    try:
        with archive.open(z) as src:
            while done<size:
                control.checkpoint(stop)
                chunk=src.read(min(BUFFER,size-done))
                if not chunk:return False
                stream_crc=zlib.crc32(chunk,stream_crc)
                done+=len(chunk)
                report("check_progress",done)
                if done-checkpoint>=ZIP_RESUME_INTERVAL:
                    resume.update(z,done,stream_crc)
                    checkpoint=done
            if done==size and stream_crc==crc:
                resume.update(z,done,stream_crc)
                return True
            return False
    except (zipfile.BadZipFile,OSError,EOFError):
        return False


def zip_local_data_start(remote, z):
    """Byte offset in the archive where ZIP entry z's payload begins."""
    remote.seek(z.header_offset)
    header = remote.read(30)
    if len(header) < 30 or header[:4] != b"PK\x03\x04":
        raise zipfile.BadZipFile("Bad ZIP local header.")
    name_len, extra_len = struct.unpack("<HH", header[26:30])
    return z.header_offset + 30 + name_len + extra_len


def verify_store_prefix(remote, archive, z, path, size, crc, resume, control, stop, report):
    """Validate a STORE ZIP partial file using small head/middle/tail samples."""
    if not 0 < size < z.file_size:
        return False
    report("status", "Verifying existing partial data")
    report("check_total", size)
    try:
        start = zip_local_data_start(remote, z)
    except (zipfile.BadZipFile, OSError, EOFError):
        return False
    window = 256 * 1024
    ranges = []
    for off in (0, size // 2, max(0, size - window)):
        end = min(size, off + window)
        if end > off and not any(a <= off < b for a, b in ranges):
            ranges.append((off, end))
    # Deduplicate overlapping ranges.
    windows = []
    for off, end in ranges:
        if not any(a < end and off < b for a, b in windows):
            windows.append((off, end))
    try:
        with path.open("rb") as f:
            for off, end in windows:
                control.checkpoint(stop)
                n = end - off
                try:
                    remote.seek(start + off)
                    archive_bytes = remote.read(n)
                except (OSError, EOFError):
                    return False
                if len(archive_bytes) < n:
                    return False
                f.seek(off)
                disk_bytes = f.read(n)
                if disk_bytes != archive_bytes:
                    return False
                report("check_progress", end)
    except (OSError, EOFError):
        return False
    report("check_progress", size)
    resume.update(z, size, crc)
    return True

ARCHIVE_FORMATS = [
    ("zip", "ZIP", (".zip",)),
    ("rar", "RAR", (".rar",)),
    ("7z", "7Z", (".7z",)),
    ("tar", "TAR", (".tar",)),
    ("targz", "TAR.GZ / TGZ", (".tar.gz",".tgz")),
    ("gz", "GZ", (".gz",)),
    ("tarxz", "TAR.XZ / TXZ", (".tar.xz",".txz")),
    ("tarbz2", "TAR.BZ2 / TBZ2", (".tar.bz2",".tbz2")),
    ("tarzst", "TAR.ZST / TZST", (".tar.zst",".tzst")),
]
FORCE_FORMATS = {k for k,_,_ in ARCHIVE_FORMATS}

def archive_kind(name):
    lname=(name or "").lower()
    for key,_,exts in ARCHIVE_FORMATS:
        if any(lname.endswith(ext) for ext in exts):
            return key
    return ""

def _worker_exe():
    exe=Path(__file__).resolve().parent/"Core"/"Worker.exe"
    return exe if exe.exists() else None

def list_archive(path):
    path=Path(path)
    lname=path.name.lower()
    if lname.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            entries=[(f.filename,f.file_size,f.compress_size) for f in z.infolist() if not f.is_dir()]
        return "zip", entries
    if lname.endswith(".tar"):
        import tarfile
        with tarfile.open(path, mode="r:") as tf:
            entries=[(m.name,m.size,m.size) for m in tf.getmembers() if m.isfile()]
        return "tar", entries
    exe=_worker_exe()
    if not exe:
        raise ValueError("Archive listing is unavailable on this system.")
    proc=subprocess.Popen([str(exe),"list",str(path)],creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf8",errors="replace")
    entries=[]
    for line in proc.stdout:
        line=line.rstrip("\n").rstrip("\r")
        if not line: continue
        if line.startswith("Error:"):
            proc.stdout.close(); proc.wait(); raise ValueError(line[6:].strip() or "Archive listing failed.")
        if "\t" in line:
            size_s,name=line.split("\t",1)
            try:size=int(size_s)
            except ValueError:size=0
            if name: entries.append((name,size,size))
    proc.stdout.close()
    code=proc.wait()
    if code and not entries:
        raise ValueError("Archive listing failed.")
    kind=archive_kind(lname) or "archive"
    return kind, entries

def _download_to_temp(remote,size,stop,control,report):
    fd, tmp = tempfile.mkstemp(prefix="kestrel-preview-")
    os.close(fd)
    path=Path(tmp)
    try:
        with path.open("wb") as f:
            remaining=size
            while remaining is None or remaining>0:
                control.checkpoint(stop)
                want = BUFFER if remaining is None else min(BUFFER, remaining)
                chunk=remote.read(want)
                if not chunk: break
                f.write(chunk)
                if remaining is not None:
                    remaining-=len(chunk)
        return path
    except Exception:
        try:path.unlink()
        except OSError:pass
        raise

def preview(url,link,ledger):
    stop=threading.Event()
    ctl=PauseControl([link])
    p=Policy()
    p.attach(ledger)
    with p.lock:p.book(link,1)
    try:url,size,tag,ranges=probe(url,link,stop,p,ctl)
    finally:
        if p.reserved.get(link.name):p.account(link,1)
    lname=(url_filename(url) or "").lower()
    kind=archive_kind(lname)
    # Extensionless URLs keep the historical ZIP-preview default.
    if kind in ("zip",""):
        if not tag or not ranges:
            return dict(supported=False,reason="Preview requires range support and a strong ETag.")
        try:
            with Remote(url,size,tag,[link],stop,lambda *a:None,ctl,p) as r, zipfile.ZipFile(r) as z:
                entries = [(f.filename, f.file_size, f.compress_size) for f in z.infolist() if not f.is_dir()]
                if not 0 < len(entries) <= 10000:
                    return dict(supported=False,reason="Preview supports 1 to 10,000 files.")
                return dict(supported=True,format="zip",tag=tag,size=size,entries=entries,read=p.used.get(link.name,0))
        except (zipfile.BadZipFile, Exception):
            return dict(supported=False,reason="This doesn't appear to be a previewable ZIP. The entire file will be downloaded.")
    if kind=="tar":
        if not tag or not ranges:
            return dict(supported=False,reason="Preview requires range support and a strong ETag.")
        try:
            import tarfile, io
            cap = min(size or 0, 64 * 1024 * 1024)
            with Remote(url,size,tag,[link],stop,lambda *a:None,ctl,p) as r:
                r.seek(0)
                data = r.read(cap)
            tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:")
            entries = [(m.name, m.size, m.size) for m in tf.getmembers() if m.isfile()]
            if not 0 < len(entries) <= 10000:
                return dict(supported=False,reason="Preview supports 1 to 10,000 files.")
            return dict(supported=True,format="tar",tag=tag,size=size,entries=entries,read=p.used.get(link.name,0))
        except Exception:
            return dict(supported=False,reason="TAR preview failed. The entire archive will be downloaded.")
    if kind in ("rar","7z","targz","gz","tarxz","tarbz2","tarzst"):
        if not tag or not ranges:
            return dict(supported=False,reason="File selection for this format requires range support. The entire archive will be downloaded.")
        try:
            with Remote(url,size,tag,[link],stop,lambda *a:None,ctl,p) as r:
                r.seek(0)
                tmp=_download_to_temp(r,size,stop,ctl,lambda *a:None)
            try:
                fmt, entries = list_archive(tmp)
            finally:
                try: tmp.unlink()
                except OSError: pass
            if not 0 < len(entries) <= 10000:
                return dict(supported=False,reason="Preview supports 1 to 10,000 files.")
            return dict(supported=True,format=fmt,tag=tag,size=size,entries=entries,read=p.used.get(link.name,0))
        except Exception as e:
            return dict(supported=False,reason=f"File selection isn't available for this archive ({e}). The entire archive will be downloaded.")
    return dict(supported=False,reason="This doesn't appear to be a previewable archive. The entire file will be downloaded.")

def unpack(remote,folder,stop,report):
    meta=folder.parent/"state.json"
    source=None
    if meta.is_file():
        try:source=json.loads(meta.read_text(encoding="utf8")).get("source")
        except (ValueError,OSError):pass
    resume=ZipResume(folder.parent/(".kestrel-zip-resume-"+folder.name+".json"),source)
    with zipfile.ZipFile(remote) as archive:
        plan=[]
        seen=set()
        reused=set()
        offsets={}
        chosen=getattr(getattr(remote,"policy",None),"selection",None)
        if chosen:
            selected=set(chosen["names"])
            if not selected or not selected.issubset(archive.namelist()):raise ValueError("ZIP selection changed.")
            import bisect
            excluded=sorted(z.header_offset for z in archive.infolist()
                            if not z.is_dir() and z.filename not in selected)
            excluded.append(archive.start_dir)
            def prefetch_limit(z):
                remote.prefetch_end=excluded[bisect.bisect_right(excluded,z.header_offset)]
        else:
            prefetch_limit=lambda z:None
        for z in sorted(archive.infolist(),key=lambda z:z.header_offset):
            remote.control.checkpoint(stop)
            if chosen and (z.is_dir() or z.filename not in selected):continue
            if z.flag_bits&0x41:
                raise ValueError("Encrypted ZIP. Save the file and enter its password in Strata.")
            if z.compress_type not in (0,8,20,93):
                raise ValueError(f"ZIP compression method {z.compress_type} cannot stream. Try Advanced extraction.")
            if stat.S_ISLNK(z.external_attr>>16) or z.orig_filename!=z.filename:
                raise ValueError("Unsafe ZIP entry.")
            p=folder.joinpath(*(safe_name(s) for s in z.filename.removesuffix("/").split("/")))
            if p in seen or (z.is_dir() and z.file_size):
                raise ValueError("Duplicate or invalid ZIP entry.")
            seen.add(p)
            plan.append((z,p))
            if p.is_file() and not z.is_dir():
                actual=p.stat().st_size
                if actual==z.file_size:
                    crc,_=file_crc(p)
                    if crc==z.CRC:
                        reused.add(p)
                        resume.update(z,actual,crc)
                        continue
                if z.compress_type==0 and 0<actual<z.file_size:
                    crc,_=file_crc(p,actual)
                    if verify_store_prefix(remote,archive,z,p,actual,crc,resume,remote.control,stop,report):
                        offsets[p]=actual
                        continue
                ck_size,ck_crc=resume.get(z)
                if ck_size and ck_size<=actual:
                    crc,left=file_crc(p,ck_size)
                    if crc==ck_crc:
                        offsets[p]=ck_size
                        if actual>ck_size:
                            with p.open("r+b") as f:f.truncate(ck_size)
                        continue
                if z.compress_type!=0 and 0<actual<z.file_size:
                    prefetch_limit(z)
                    crc,_=file_crc(p,actual)
                    if verify_zip_prefix(remote,archive,z,p,actual,crc,resume,remote.control,stop,report):
                        offsets[p]=actual
                        continue
                resume.drop(z)
                with p.open("wb") as f:f.truncate(0)
        if any(p.is_file() and p not in seen for p in folder.rglob("*")):
            raise ValueError("Unexpected files in partial ZIP output.")
        total=sum(z.file_size for z,p in plan)
        saved=sum(z.file_size for z,p in plan if p in reused)+sum(offsets.values())
        need=sum(max(0,z.file_size-offsets.get(p,0)) for z,p in plan if p not in reused and not z.is_dir())
        report("space",need,shutil.disk_usage(folder).free)
        space(folder,need)
        report("total",total)
        if saved: report("restored",saved)
        remote.next_tune=0
        remote.window=getattr(remote,"read_ahead",128) if remote.policy.mode in ("smart","max") else 64
        report("verified",saved)
        # Only the producer seeks the archive. Queue independent compressed
        # entries after ZipFile has checked the local header and overlap.
        workers=min(8 if remote.policy.mode=="max" else 4,os.cpu_count() or 4)
        pending=deque()
        def finish_entry():
            nonlocal saved
            saved+=pending.popleft().result()
            report("verified",saved)

        with ThreadPoolExecutor(max_workers=workers,thread_name_prefix="zip") as decoders:
            for z,p in plan:
                remote.control.checkpoint(stop)
                if p in reused: continue
                if z.is_dir():
                    p.mkdir(parents=True,exist_ok=True)
                    continue
                prefetch_limit(z)
                offset=offsets.get(p,0)
                _,prefix_crc=resume.get(z) if offset else (0,0)
                report("entry",z.filename)
                p.parent.mkdir(parents=True,exist_ok=True)
                if len(pending)>=workers:
                    finish_entry()
                if z.compress_type in (20,93):
                    with output(p,offset,True,z.file_size) as dst:
                        try:stream_zstd(remote,z,dst,stop,report,offset)
                        finally:
                            try:dst.flush()
                            except BaseException:pass
                    resume.update(z,z.file_size,z.CRC)
                elif z.compress_type==0 and offset:
                    # STORE (uncompressed) entries can seek directly to the saved
                    # offset, so only the remaining bytes are fetched.
                    data_start=zip_local_data_start(remote,z)
                    remote.seek(data_start+offset)
                    crc=prefix_crc
                    checkpoint=offset
                    with output(p,offset,True,z.file_size) as dst:
                        try:
                            while True:
                                control=remote.control
                                control.checkpoint(stop)
                                n=min(1024*1024,z.file_size-dst.tell())
                                if n<=0:break
                                chunk=remote.read(n)
                                if not chunk:raise zipfile.BadZipFile("Truncated ZIP entry.")
                                crc=zlib.crc32(chunk,crc)
                                dst.write(chunk)
                                report("progress",len(chunk))
                                if resume and dst.tell()-checkpoint>=ZIP_RESUME_INTERVAL:
                                    dst.flush()
                                    resume.update(z,dst.tell(),crc)
                                    checkpoint=dst.tell()
                            if dst.tell()!=z.file_size:
                                raise zipfile.BadZipFile("Incomplete ZIP entry.")
                            dst.flush()
                        except BaseException:
                            try:dst.flush()
                            except BaseException:pass
                            if resume and dst.tell()>checkpoint:
                                resume.update(z,dst.tell(),crc)
                            raise
                    if crc!=z.CRC:
                        if resume:resume.drop(z)
                        with p.open("wb") as f:f.truncate(0)
                        raise ValueError("ZIP entry CRC mismatch. Unsafe data discarded.")
                    if resume:resume.update(z,z.file_size,z.CRC)
                else:
                    with archive.open(z) as src:
                        if (len(plan)>1 and z.compress_type in (0,8) and not remote.policy.rate
                            and not remote.policy.caps and remote.policy.mode in ("smart","max")
                            and z.compress_size<=16*1024**2 and z.file_size>0):
                            payload=remote.read(z.compress_size)
                            if len(payload)!=z.compress_size:
                                raise zipfile.BadZipFile("Truncated entry")
                            pending.append(decoders.submit(decode_entry,payload,z,p,remote.control,stop,report,resume,offset,prefix_crc))
                            continue
                        copy_entry(src,z,p,remote.control,stop,report,resume,offset,prefix_crc)
                saved+=z.file_size-offset
                report("verified",saved)
            while pending:finish_entry()
    if resume.path.is_file():resume.path.unlink(missing_ok=True)


def decode_entry(payload,z,path,control,stop,report,resume=None,offset=0,crc=0):
    with assigned(1),zipfile.ZipExtFile(io.BytesIO(payload),"r",z) as src:
        copy_entry(src,z,path,control,stop,report,resume,offset,crc)
    return z.file_size-offset


def copy_entry(src,z,path,control,stop,report,resume=None,offset=0,crc=0):
    checkpoint=offset
    skip=offset
    with output(path,offset,True,z.file_size) as dst:
        try:
            while data:=src.read(1024*1024):
                control.checkpoint(stop)
                if skip:
                    used=min(skip,len(data))
                    skip-=used
                    data=data[used:]
                if data:
                    crc=zlib.crc32(data,crc)
                    dst.write(data)
                    with control.entry_progress:
                        control.checkpoint(stop)
                        report("progress",len(data))
                if resume and dst.tell()-checkpoint>=ZIP_RESUME_INTERVAL:
                    dst.flush()
                    resume.update(z,dst.tell(),crc)
                    checkpoint=dst.tell()
            if dst.tell()!=z.file_size:
                raise ValueError("Incomplete ZIP entry.")
            dst.flush()
        except BaseException:
            try:dst.flush()
            except BaseException:pass
            if resume and dst.tell()>checkpoint:
                resume.update(z,dst.tell(),crc)
            raise
        if crc!=z.CRC:
            if resume:resume.drop(z)
            with path.open("wb") as f:f.truncate(0)
            raise ValueError("ZIP entry CRC mismatch. Unsafe data discarded.")
        if resume:resume.update(z,dst.tell(),z.CRC)


def untar(remote,folder,stop,report):
    remote.window=getattr(remote,"read_ahead",128) if remote.policy.mode in ("smart","max") else 64
    seen=set()
    with tarfile.open(fileobj=remote,mode="r|*",bufsize=BUFFER) as tar:
        for item in tar:
            remote.control.checkpoint(stop)
            name=item.name.removeprefix("./").rstrip("/")
            if name in ("",".") and item.isdir(): continue
            p=folder.joinpath(*(safe_name(s) for s in name.split("/")))
            if p in seen or not (item.isfile() or item.isdir()):
                raise ValueError("Duplicate, link or special TAR entry rejected.")
            seen.add(p)
            if item.isdir():
                p.mkdir(parents=True,exist_ok=True)
                continue
            report("space",item.size,shutil.disk_usage(folder).free)
            space(folder,item.size)
            report("entry",name)
            p.parent.mkdir(parents=True,exist_ok=True)
            with tar.extractfile(item) as src,p.open("wb") as dst:
                while data:=src.read(BUFFER):
                    remote.control.checkpoint(stop)
                    dst.write(data)
                    report("progress",len(data))
                if dst.tell()!=item.size: raise ValueError("Incomplete TAR entry.")
    if any(p.is_file() and p not in seen for p in folder.rglob("*")):
        raise ValueError("Unexpected files in TAR output.")


def publish(stage,target,extract):
    """Keep the original basename for checkpoints. Allocate the copy at commit."""
    suffix="" if extract else target.suffix
    if not extract and target.name.lower().endswith((".tar.gz",".tar.bz2",".tar.xz")):
        suffix="".join(target.suffixes[-2:])
    base=target.name.removesuffix(suffix)
    candidate=target
    number=0
    while True:
        if not os.path.lexists(candidate):
            try:
                # Windows rename refuses an existing destination even if another
                # worker created it immediately after the existence check.
                for attempt in range(7):
                    try:
                        if os.name!="nt" and not extract:
                            os.link(stage,candidate)
                            stage.unlink()
                        else:stage.rename(candidate)
                        break
                    except PermissionError:
                        if attempt==6 or os.path.lexists(candidate): raise
                        time.sleep(.025*(2**attempt))
                return candidate
            except OSError:
                if not os.path.lexists(candidate):
                    raise
        number+=1
        candidate=target.with_name(f"{base} ({number}){suffix}")


def download(url,destination,name,links,extract,stop,report,expected="",control=None,policy=None):
    policy=policy or Policy()
    if extract == "file":
        extract = False
    policy.keep_warm=True
    url,policy.drive=drive_source(url)
    policy.original=url
    policy.reuse_body=not extract
    policy.body=None
    try:
        return _download(url,destination,name,links,extract,stop,report,expected,control,policy)
    finally:
        policy.keep_warm=False
        if policy.body:
            connection,response,_=policy.body
            response.close()
            connection.close()
            policy.body=None
        while policy.warm:
            policy.warm.popitem()[1].close()


def _download(url,destination,name,links,extract,stop,report,expected,control,policy):
    folder=Path(destination).resolve(strict=True)
    if not links or not folder.is_dir():
        raise ValueError("Choose a folder and at least one connection.")
    if expected and (extract or not re.fullmatch("[0-9a-fA-F]{64}",expected)):
        raise ValueError("Use a 64-digit SHA-256 for file downloads only.")
    control=control or PauseControl(links)
    report("status","Checking server")
    control.checkpoint(stop)
    original=url
    policy.seed=b""
    policy.endpoints={}
    policy.transport_links={}
    candidates=list(links)
    if policy.mode=="saver": candidates.sort(key=lambda l:bool(policy.caps.get(l.name)))
    while True:
        control.checkpoint(stop)
        eligible=[l for l in candidates if not control.paused(l) and policy.remaining(l)>0]
        if not eligible: raise BudgetError("No selected connection has payload left.")
        link=eligible[0]
        with policy.lock: policy.book(link,1)
        try:
            url,size,tag,ranges=probe(original,link,stop,policy,control)
            if control.paused(link):
                if policy.body:
                    policy.body[1].close()
                    policy.body[0].close()
                    policy.body=None
                continue
            break
        except Reassign: continue
        except AccessDenied:
            report("denied",link,403)
            candidates.remove(link)
            links=[l for l in links if l!=link]
            if not candidates: raise
        except Throttled:
            raise
        except (OSError,http.HTTPException):
            candidates.remove(link)
            if not candidates: raise
        finally:
            if policy.reserved.get(link.name): policy.account(link,1)
    policy.endpoints[link]=url
    # Redirect targets can be signed for the requesting network. Resolve from
    # the original URL independently, and combine only matching representations.
    if ranges and tag and (url!=original or any(len(list(other.sources()))>1 for other in links)):
        for other in list(links):
            if other==link or control.paused(other) or policy.remaining(other)<=0:
                continue
            with policy.lock: policy.book(other,1)
            try:
                endpoint,other_size,other_tag,other_ranges=probe(original,other,stop,control=control,
                                                              transport_links=policy.transport_links)
                if not other_ranges or other_size!=size or other_tag!=tag:
                    raise ValueError("Connections returned different file versions after redirect. Refresh the download link.")
                policy.endpoints[other]=endpoint
            except AccessDenied:
                report("denied",other,403)
                links=[candidate for candidate in links if candidate!=other]
            except Reassign:
                pass
            except Throttled:
                raise
            except (OSError,http.HTTPException):
                # Keep a healthy transfer running if the optional dual-stack
                # preflight cannot reach the peer. Redirect endpoints still
                # require independent validation before accepting any bytes.
                if url!=original:raise
                links=[candidate for candidate in links if candidate!=other]
            finally:
                policy.account(other,1,1)
    if policy.selection and ((extract not in ("zip","tar","rar","7z","targz","gz","tarxz","tarbz2","tarzst") and not (getattr(policy,"staging",False) and getattr(policy,"protection","off")=="strict")) or policy.selection["tag"]!=tag or policy.selection["size"]!=size):
        raise ValueError("Archive changed since preview. Preview it again.")
    if not expected and not extract and not tag and policy.drive and not getattr(policy,"staging",False):
        expected=drive_checksum(policy.drive,size,policy.transport_links.get(link,link))
    if policy.strict and not (tag or expected):
        raise ValueError("Strict integrity needs a strong ETag or trusted SHA-256.")
    if not ranges: report("status","Server ignored ranges · traffic may exceed payload")
    dated=bool(not extract and not expected and ranges and not tag and getattr(policy,"modified",None)
               and policy.archive_name and policy.mode in ("smart","max") and size>=16*1024**2)
    if dated:tag="date:"+policy.modified
    if url!=original and (not tag or dated):
        links=[link]
    if policy.seed and tag: report("bytes",link,1)
    forced = extract in ("rar","7z","targz","gz","tarxz","tarbz2","tarzst")
    if forced:
        policy.requested_mode = extract
        # Single-file non-multipart archives can be extracted while downloading:
        # download sequentially and let Worker follow the growing file.
        can_stream_extract = bool(
            extract in ("rar","7z","targz","gz","tarxz","tarbz2","tarzst")
            and not expected and not getattr(policy,"selection",None)
            and not getattr(policy,"password","") and not getattr(policy,"strict",False)
            and len(getattr(policy,"spans",[]) or []) <= 1
        )
        if not can_stream_extract:
            raise NeedStage()
        policy.stream_extract = True
        extract = False
        policy._stream_extract_mode = policy.requested_mode
        # fall through to normal download path but force sequential streaming copy

    if extract=="auto":
        if packaged_file(policy,url,original):
            extract=False
        elif not ranges or not tag:
            raise NeedStage()
        else:
            with Remote(url,size,tag,links,stop,report,control,policy) as sniff:
                header=sniff.read(min(size,UNIT))
            policy.seed=header
            lower=urlsplit(url).path.lower()
            if header.startswith((b"PK\x03\x04",b"PK\x05\x06")): extract="zip"
            elif header.startswith((b"7z\xbc\xaf",b"Rar!")) or lower.endswith((".7z",".rar",".001",".part1.rar",".part01.rar")): raise NeedStage()
            elif header[257:262]==b"ustar" or lower.endswith(".tar"): extract="tar"
            elif lower.endswith((".tgz",".tar.gz",".tar.xz",".tar.bz2",".tar.zst")) or header.startswith((b"\x1f\x8b",b"BZh",b"\xfd7zXZ")): raise NeedStage()
            elif header.startswith((b"MSCF",)) or lower.endswith((".gz",".bz2",".xz",".zst",".cab")): raise NeedStage()
            else: extract=False
    report("phase","extract" if extract else "file")
    if not ranges: report("range_warning","Range unsupported · single stream may use extra network traffic")
    report("validator","Drive modification time + ZIP CRC" if dated else "Strong ETag" if tag else "Expected SHA-256" if expected else "No strong validator")
    default=file_name("",policy,url,original)
    if extract:
        default=getattr(policy,"archive_name","") or default
    target=folder/(safe_name(name or archive_stem(default)) if extract else file_name(name,policy,url,original))
    if extract and not ranges:
        if getattr(policy,"requested_mode",None) in ("zip","tar","rar","7z","targz","gz","tarxz","tarbz2","tarzst") and not policy.selection:
            report("status","Server requires a full download before extraction")
            raise NeedStage()
        raise ValueError("This server requires a full download. Choose Automatic to unpack.")
    stream_extract = bool(getattr(policy,"stream_extract",False))
    if stream_extract:
        parallel = False
        ranges = False
    else:
        parallel=bool(extract or (ranges and (tag or expected)))
    report("delivery","Streaming download+extract" if getattr(policy,'stream_extract',False) else "Streaming archive" if extract else "Parallel ranges" if parallel else
           "Single stream · no ranges" if not ranges else "Single stream · no strong validator")
    active=links if parallel else [link]
    control.set_active(active)
    report("connections",active)
    report("network_size",size)
    control.checkpoint(stop)
    tmp=folder/(".kestrel-"+(policy.local or os.urandom(16).hex()))
    tmp.mkdir(exist_ok=bool(policy.local))
    validate_tree(tmp)
    stage=tmp/"output"
    meta=tmp/"state.json"
    signature=[hashlib.sha256(original.encode()).hexdigest(),tag,size,extract,target.name,expected]
    if policy.selection:signature.append(policy.selection["names"])
    resource=hashlib.sha256(urlsplit(url)._replace(query="",fragment="").geturl().encode()).hexdigest()
    state={"source":signature,"offset":0,"resource":resource}
    can_anchor=bool(parallel and not dated and not extract and not expected and not getattr(policy,"full_verify",False))
    anchor=None
    success=False
    adopted_target=False
    stream_extract = bool(getattr(policy,"stream_extract",False))
    follower = None
    follow_done = None
    follow_err = None
    follow_out = None
    follow_proc = {"p": None}
    try:
        if meta.exists():
            state=json.loads(meta.read_text(encoding="utf8"))
            if state["source"]!=signature:
                old=state["source"]
                if not ((expected and old[5]==expected and old[2:5]==signature[2:5]) or
                        (tag and old[1]==tag and old[2:5]==signature[2:5])):
                    raise ValueError("Source changed. Check the replacement link or start a new job.")
                state.update(source=signature,resource=resource)
                atomic(meta,state)
            if can_anchor and stage.exists():
                anchor=_get_anchor(meta,stage,state,min(stage.stat().st_size,size or stage.stat().st_size))
        elif stage.exists():
            raise ValueError("Missing checkpoint. Discard this job and start again.")
        else:
            if not extract and not getattr(policy,"staging",False) and target.is_file() and (expected or tag):
                consent=getattr(policy,"adopt_consent",None)
                if size is not None and target.stat().st_size==size and callable(consent) and consent(target):
                    shutil.copy2(target,stage)
                    adopted_target=True
            atomic(meta,state)
        follow_done = tmp/"extract.done"
        follow_err = tmp/"extract.err"
        follow_out = tmp/"extract-out"
        if extract:
            stage.mkdir(exist_ok=True)
            report("status","Extracting TAR" if extract=="tar" else "Verifying and extracting ZIP")
            with Remote(url,size,tag,links,stop,report,control,policy,streaming=True) as remote:
                control.remote=remote
                with assigned(1):
                    (untar if extract=="tar" else unpack)(remote,stage,stop,report)
        else:
            plan=VerifyPlan.verify(stage,size,state,stop,control,report,expected if parallel and not dated else "",meta,anchor=anchor) if parallel and not dated else VerifyPlan(0,set(),hashlib.sha256().hexdigest(),hashlib.sha256())
            offset=plan.verified_prefix
            digest=plan.digest
            verified_blocks=plan.verified_blocks
            report("phase","file")
            report("total",size)
            if offset: report("restored",offset)

            # stream_extract state initialized above
            if stream_extract and offset != 0:
                # Resume cannot safely replay a partial archive stream from middle.
                raise NeedStage()
            if stream_extract and not follow_out.exists():
                follow_out.mkdir(exist_ok=True)
                stage.touch(exist_ok=True)
                report("status","Downloading and extracting (streaming)")
                def _follow():
                    try:
                        import subprocess
                        worker = str(Path(__file__).with_name("Core")/"Worker.exe")
                        cmd=[worker,"follow",str(stage),str(follow_out),str(follow_done),str(follow_err)]
                        pproc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace")
                        follow_proc["p"]=pproc
                        try:
                            if pproc.stdin: pproc.stdin.close()
                        except Exception:
                            pass
                        for line in (pproc.stdout or []):
                            line=(line or "").rstrip()
                            if line.startswith("P\t"):
                                parts=line.split("\t")
                                if len(parts)>=4:
                                    try:
                                        report("entry",parts[3])
                                        if len(parts)>2 and parts[2].isdigit():
                                            report("files",int(parts[2]))
                                    except Exception:
                                        pass
                            elif line.startswith("Error:"):
                                try:
                                    if not follow_err.exists():
                                        follow_err.write_text(line[6:].strip(),encoding="utf-8")
                                except Exception:
                                    pass
                        rc=pproc.wait()
                        if rc!=0 and not follow_err.exists():
                            try:
                                follow_err.write_text("Extraction failed while following download.",encoding="utf-8")
                            except Exception:
                                pass
                    except Exception as e:
                        try:
                            if not follow_err.exists():
                                follow_err.write_text(str(e),encoding="utf-8")
                        except Exception:
                            pass
                import threading as _th
                follower=_th.Thread(target=_follow,daemon=True,name="archive-follow")
                follower.start()
            elif stream_extract and follow_out.exists():
                # Existing partial stream-extract state is ambiguous; use staged path.
                stream_extract = False
                policy.stream_extract = False
                raise NeedStage()

            if size is not None:
                need=max(0,size-(stage.stat().st_size if stage.exists() else 0))
                report("space",need,shutil.disk_usage(folder).free)
                space(folder,need)

            def copy(src,single=False,adaptive=False):
                # Date-validated Drive files cannot resume across jobs. Avoid
                # checkpoint I/O and keep the full response on the regular writer.
                with output(stage,offset,parallel and not single,size) as dst, ThreadPoolExecutor(max_workers=1) as checkpoints:
                    last=offset
                    saved_at=time.monotonic()
                    interval=(256 if (size or 0)>=10**9 else 8)*1024**2
                    pending_save=None
                    def commit(snapshot):
                        started=time.monotonic()
                        os.fsync(dst.fileno())
                        atomic(meta,snapshot)
                        report("checkpoint_ms",round((time.monotonic()-started)*1000))

                    def save():
                        nonlocal pending_save
                        if pending_save:
                            pending_save.result()
                        # Finish outstanding writes before recording this offset.
                        dst.flush()
                        state.update(offset=dst.tell(),hash=digest.hexdigest())
                        _cache_prefix(meta,stage,state["offset"],digest.copy())
                        snapshot=dict(state,blocks=dict(state.get("blocks",{})))
                        pending_save=checkpoints.submit(commit,snapshot)
                    sampled_at=time.perf_counter()
                    sampled_offset=offset
                    try:
                        while True:
                            control.checkpoint(stop)
                            if adaptive and control.paused(link):
                                return dst.tell()
                            if single:
                                with policy.lock:
                                    room=policy.remaining(link)
                                if size is not None and dst.tell()==size: break
                                if room<=0: raise BudgetError("Single stream reached its payload limit.")
                                amount=min(512*1024,room)
                                with policy.lock:policy.book(link,amount)
                                try:data=src.read(amount) if adaptive else src.read1(amount)
                                except (OSError,http.HTTPException):
                                    policy.account(link,amount)
                                    if adaptive:return dst.tell()
                                    raise
                                except BaseException:
                                    policy.account(link,amount)
                                    raise
                                policy.account(link,amount-len(data))
                                if data:
                                    policy.account(link,len(data),len(data),dst.tell())
                                    report("bytes",link,len(data))
                                    policy.pace(len(data),stop,link)
                            else:
                                waiting=time.monotonic()
                                data=src.read(UNIT)
                                if time.monotonic()-waiting>.05:report("wait_ms",round((time.monotonic()-waiting)*1000))
                            if not data:
                                if adaptive and dst.tell()<size:return dst.tell()
                                break
                            control.checkpoint(stop)
                            before=time.monotonic()
                            dst.write(data)
                            if not single:
                                # Apply backpressure by admitting fewer future requests.
                                # Keep completed and active ranges until consumed.
                                if time.monotonic()-before>.05:
                                    policy.write_stalls+=1
                                    src.window=min(src.window,max(32,src.window//2))
                                elif src.window<src.max_window: src.window+=1
                            digest.update(data)
                            if parallel and not dated and policy.local and dst.tell()%(1024*1024)==0:
                                state["blocks"][str(dst.tell())]=digest.hexdigest()
                            report("progress",len(data))
                            if adaptive and dst.tell()<size:
                                now=time.perf_counter()
                                elapsed=now-sampled_at
                                received=dst.tell()-sampled_offset
                                if elapsed>=4 or received>=8*1024**2:
                                    if received/max(elapsed,1e-6)<DRIVE_STREAM_FLOOR:
                                        return dst.tell()
                                    sampled_at=now
                                    sampled_offset=dst.tell()
                            if policy.local and parallel and not dated and (dst.tell()-last>=interval or time.monotonic()-saved_at>=10):
                                saved_at=time.monotonic()
                                save()
                                last=dst.tell()
                    finally:
                        if policy.local and parallel and not dated and (dst.tell()!=last or not meta.exists()): save()
                        if pending_save:pending_save.result()
                    if size is not None and dst.tell()!=size: raise OSError("Incomplete download.")
                    return dst.tell()

            # Try a continuous response before creating range workers. A date
            # validator is necessary if the remaining bytes come from ranges.
            if dated and not policy.caps and not policy.rate and getattr(policy,"protocol","auto") in ("auto","standard") and not (policy.ledger and policy.ledger.cap):
                report("delivery","Single stream (adaptive)")
                report("transport",link,"HTTP/1.1")
                report("status","Measuring continuous Drive download")
                conn=None
                try:
                    conn=policy.warm.pop((url,link),None) or connect(url,policy.transport_links.get(link,link))
                    header,value=condition(tag)
                    with request(conn,url,{header:value}) as response:
                        identity(response)
                        if response.status==200 and response.length==size and response.getheader("Last-Modified")==tag[5:] and not response.getheader("ETag"):
                            report("connections",[link])
                            offset=copy(response,True,True)
                except (OSError,http.HTTPException):
                    if stage.exists() and stage.stat().st_size:
                        raise
                finally:
                    if conn:conn.close()
                if offset==size:
                    report("delivery","Single stream (adaptive)")
                else:
                    report("delivery","Parallel ranges (adaptive)")
                    report("connections",links)
                    report("status","Continuing with adaptive range requests")
            if parallel and (offset<size or size==0):
                report("status","Downloading")
                with Remote(url,size,tag,links,stop,report,control,policy) as remote:
                    control.remote=remote
                    remote.direct=True
                    remote.max_window=remote.read_ahead
                    remote.window=remote.max_window
                    remote.seek(offset)
                    with assigned(1 if remote.large else None):
                        has_islands=bool(verified_blocks and any(b>=offset//UNIT for b in verified_blocks))
                        if ((policy.mode=="max" and size>=64*1024**2 and not dated and offset%UNIT==0
                                and not policy.caps and not policy.rate and getattr(policy,"offset_writes",False))
                                or (has_islands and not dated and offset%UNIT==0)):
                            write_ranges(remote,stage,offset,digest,state,meta,report,verified_blocks=verified_blocks)
                        else:
                            state.pop("ahead",None)
                            copy(remote)
            elif not parallel:
                report("status","Single stream · restarts on interruption")
                conn=policy.body[0] if policy.body else policy.warm.pop((url,link),None) or connect(url,policy.transport_links.get(link,link))
                try:
                    with (policy.body[1] if policy.body else request(conn,url,{})) as r:
                        coding=r.getheader("Content-Encoding","identity").strip().lower()
                        if coding not in ("gzip","br","deflate","identity"):raise ValueError("Unsupported HTTP encoding: "+coding[:32])
                        if r.status!=200:raise http_error(r.status)
                        if tag and tag!=r.getheader("ETag"):
                            raise ValueError("File version changed. Refresh the download link.")
                        if size is None and r.length is None and not r.chunked and not expected:
                            raise ValueError("Unknown length. Supply a SHA-256.")
                        if r.length is not None and size is not None and size!=r.length:
                            raise ValueError("File size changed.")
                        size=size if size is not None else r.length
                        if coding=="identity":
                            copy(r,True)
                        else:
                            report("total",None)
                            with output(stage,0,False,None) as dst:
                                for block in decoded_blocks(r,coding,policy,link,control,stop,report):
                                    space(folder,len(block))
                                    dst.write(block)
                                    digest.update(block)
                                    report("progress",len(block))
                                size=dst.tell()
                            report("total",size)
                finally:
                    conn.close()
            if dated:
                report("status","Checking Drive ZIP integrity")
                verify_drive(stage,stop,control)
            if expected and digest.hexdigest()!=expected.lower():
                state.update(offset=0,ahead={},blocks={})
                atomic(meta,state)
                raise ValueError("SHA-256 mismatch. Retry from the beginning.")
            check_page(stage,policy,url,name)
            report("hash",digest.hexdigest())
            if expected: report("verified",size or stage.stat().st_size)
        # Stream-extract mode: archive bytes fully downloaded; wait for follower to finish.
        if stream_extract and follower is not None:
            try:
                follow_done.write_text("done",encoding="utf-8")
            except Exception:
                pass
            report("status","Finalizing extraction")
            follower.join(timeout=3600)
            if follower.is_alive():
                try:
                    pproc = follow_proc.get("p")
                    if pproc: pproc.kill()
                except Exception:
                    pass
                raise ValueError("Archive extraction did not finish after download completed.")
            if follow_err.exists():
                # Follower couldn't parse growing stream (seek-required formats etc.).
                # Fall back to normal staged extraction from already-downloaded archive.
                report("status","Stream extraction unavailable · extracting downloaded archive")
                import subprocess
                out = follow_out
                if not out.exists(): out.mkdir(parents=True, exist_ok=True)
                for child in out.iterdir():
                    if child.is_dir(): shutil.rmtree(child, ignore_errors=True)
                    else:
                        try: child.unlink()
                        except Exception: pass
                worker = str(Path(__file__).with_name("Core")/"Worker.exe")
                proc=subprocess.run([worker,"extract",str(stage),str(out)],capture_output=True,text=True,encoding="utf-8",errors="replace")
                if proc.returncode!=0:
                    err=(proc.stdout or proc.stderr or "").strip().splitlines()
                    msg = err[-1] if err else "Archive extraction failed."
                    if msg.startswith("Error:"): msg=msg[6:].strip()
                    raise ValueError(msg)
            # Inspect extracted output before publish.
            if not getattr(policy,"staging",False):
                from defender import inspect
                for item in sorted(follow_out.rglob("*")):
                    if item.is_file():
                        control.checkpoint(stop)
                        inspect(item,policy,stop,report,archive=True)
            # Publish extracted folder to destination.
            final = folder/safe_name(name or archive_stem(default))
            final = publish(follow_out, final, True)
            control.checkpoint(stop)
            success=True
            return final
        control.checkpoint(stop)
        if not getattr(policy,"staging",False):
            from defender import inspect
            inspect(stage,policy,stop,report)
        control.checkpoint(stop)
        if not (adopted_target and target.is_file() and size is not None and offset==size and expected and digest.hexdigest()==expected.lower()):
            target=publish(stage,target,extract)
        success=True
        return target
    finally:
        # Ensure stream-extract follower is not left running on cancel/error.
        try:
            if follower is not None and follower.is_alive():
                try:
                    if not follow_err.exists() and not follow_done.exists():
                        follow_err.write_text("cancelled",encoding="utf-8")
                except Exception:
                    pass
                try:
                    follower.join(timeout=5)
                except Exception:
                    pass
                try:
                    pproc = follow_proc.get("p")
                    if pproc and pproc.poll() is None:
                        pproc.kill()
                except Exception:
                    pass
        except Exception:
            pass
        if success or not policy.local: shutil.rmtree(tmp,ignore_errors=True)

