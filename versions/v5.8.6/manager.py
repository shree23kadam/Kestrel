import defender
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
import re
import shutil
import threading
import time
import uuid
import http.client
from pathlib import Path
from urllib.parse import urlsplit,unquote
import psutil
import transfer as tr
import advanced
import extras


def protect(text,decode=False):
    """Windows per-user protection for URLs, including signed query strings."""
    class Blob(ctypes.Structure):
        _fields_=[("length",ctypes.c_ulong),("ptr",ctypes.c_void_p)]
    raw=bytes.fromhex(text) if decode else text.encode()
    buf=ctypes.create_string_buffer(raw)
    src=Blob(len(raw),ctypes.addressof(buf))
    dst=Blob()
    lib=ctypes.windll.crypt32
    fn=lib.CryptUnprotectData if decode else lib.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise ctypes.WinError()
    result=ctypes.string_at(dst.ptr,dst.length)
    ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))
    return result.decode() if decode else result.hex()


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def recycle_output(path):
    # Single literal target. Ask Windows to warn if recycling is unavailable.
    from ctypes import wintypes as w
    class Operation(ctypes.Structure):
        _fields_=[("hwnd",w.HWND),("func",w.UINT),("src",w.LPCWSTR),("dst",w.LPCWSTR),
                  ("flags",w.WORD),("aborted",w.BOOL),("mapping",w.HANDLE),("title",w.LPCWSTR)]
    op=Operation(func=3,src=str(path)+"\0\0",flags=0x40|0x4000|0x10)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.aborted or path.exists():
        raise OSError("Windows could not delete the output. The download record was kept.")

def removal_path(j):
    if j["state"]=="Complete":
        return j.get("result","")
    return str(Path(j["folder"])/(".kestrel-"+j["id"]))

def delete_output(j,arg):
    path=Path(removal_path(j))
    root=Path(j["folder"])
    if (arg.get("target")!=str(path) or arg.get("state")!=j["state"] or
        not path.is_absolute() or path==root or path.parent!=root or
        path.name in ("",".","..") or any(c in str(path) for c in "*?\0") or
        path.is_symlink() or path.is_junction() or path.resolve().parent!=root.resolve()):
        raise ValueError("Output changed or unsafe. Check the folder before removing.")
    if not path.exists(): return
    if j["state"]=="Complete":
        if path.name!=j["label"]: raise ValueError("Unexpected output name.")
    elif not (path/"state.json").is_file():
        raise ValueError("Unrecognized staging folder.")
    tr.validate_tree(path)
    recycle_output(path)


event_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="events")

class Manager:
    def __init__(self,home):
        self.home=Path(home)
        self.home.mkdir(parents=True,exist_ok=True)
        self.jobs={}
        self.pending_log=None
        self.log_slots=threading.BoundedSemaphore(512)
        self.live={}
        self.missing_links={}
        self.link_grace={}
        self.cancelling={}
        self.keys={}
        from profile240 import Ledger
        self.ledger=Ledger(self.home/"allowances.json")
        self.policies={}
        self.power=self.power_info=None
        self.predictive=False
        self.deadline=None
        self.watch=False
        self.links=[]
        self.scan_lock=threading.Lock()
        self.error=""
        self.pending=""
        self.pending_popup=None
        self.lock=threading.RLock()
        self.exit=threading.Event()
        self.limit=2
        self.prefs=self.home/"preferences.json"
        self.reviewing=False
        self.folder=str(Path.home()/"Downloads")
        self.output="auto"
        self.browserPlan={}
        self.autoStart=False
        self.showDone=True
        self.theme="light"
        self.protection="standard"
        if self.prefs.exists():
            self.defaults(json.loads(self.prefs.read_text(encoding="utf8")),False)
        for p in sorted(self.home.glob("job-*.json"),key=lambda p:p.stat().st_ctime):
            try:
                j=json.loads(p.read_text(encoding="utf8"))
                if not re.fullmatch("[a-f0-9]{32}",j["id"]): continue
                if j["state"] in ("Running","Stopping","Paused"):
                    j.update(state="Saved",message="Session ended · Resume to verify saved data",waiting=False)
                if isinstance(j.get("message"),str):
                    j["message"]=j["message"].replace("\u00c2\u00b7","\u00b7")
                    if j["message"].startswith("HTTP 403"):
                        j["message"]=str(tr.AccessDenied())
                self.jobs[j["id"]]=j
            except (ValueError,KeyError):
                self.error="A queue record could not be read."
        self.resources={}
        self.series={}
        self.last={}
        self.clocks={}
        self.previous_disk=None
        self.logging_error=""

    def save(self,j):
        tr.atomic(self.home/("job-"+j["id"]+".json"),j)

    def event(self,j,kind,message):
        record=json.dumps([now(),kind,message])
        path=self.home/(j["id"]+".jsonl")
        self.log_slots.acquire()
        def write():
            try:
                with path.open("a",encoding="utf8") as f:
                    print(record,file=f)
            except OSError as e:
                self.logging_error=str(e)
            finally:
                self.log_slots.release()
        if kind in ("range","http","sample","retry","rescue"):
            self.pending_log=event_writer.submit(write)
        else:
            self.drain_events()
            write()

    def drain_events(self):
        if self.pending_log:
            self.pending_log.result()

    def refresh(self):
        with self.scan_lock:
            self._scan()
            if self.error: return {"error":self.error}
            return {"links":[vars(link) for link in self.links]}

    def _scan(self):
        try:
            links=tr.adapters()
            self.ledger.routers(links)
            now_mono=time.monotonic()
            with self.lock:
                self.links=links
                for uid,(stop,ctl,current) in list(self.live.items()):
                    j=self.jobs[uid]
                    remote=getattr(ctl,"remote",None)
                    active_links=list(remote.links) if (remote and getattr(remote,"links",None)) else list(current)
                    grace=self.link_grace.setdefault(uid,{})
                    for gname in [k for k,until in grace.items() if now_mono>=until]:
                        grace.pop(gname,None)
                    miss=self.missing_links.setdefault(uid,{})
                    selected_by_name={l.name:l for l in links if l.name in j["names"]}
                    for mname in list(miss):
                        if mname in selected_by_name:
                            miss.pop(mname,None)
                    # Returning/added adapters join on demand; address changes refresh routes;
                    # only genuinely absent required links stop after 2 scans / >= 6s debounce.
                    required_names={
                        l.name for l in active_links
                        if l.name in j["names"]
                        and not j.get("stats",{}).get(l.name,{}).get("denied")
                        and l.name not in grace
                    }
                    lost=False
                    for name in required_names:
                        cur_link=next((l for l in active_links if l.name==name),None)
                        new_link=selected_by_name.get(name)
                        if new_link is None:
                            cnt,first_t=miss.get(name,(0,now_mono))
                            cnt+=1
                            miss[name]=(cnt,first_t)
                            if cnt>=2 or (now_mono-first_t)>=6.0:
                                lost=True
                        elif cur_link is not None and new_link!=cur_link:
                            if remote and getattr(remote,"policy",None):
                                if cur_link in remote.endpoints:
                                    remote.endpoints[new_link]=remote.endpoints[cur_link]
                                if cur_link in remote.policy.endpoints:
                                    remote.policy.endpoints[new_link]=remote.policy.endpoints[cur_link]
                    if (lost and not stop.is_set() and j["state"]=="Running"
                        and j.get("phase") not in ("staged","verify","extract") and not j.get("waiting")):
                        j.update(reconnect=True,state="Stopping",message="Connection changed · saving progress")
                        stop.set()
                for uid in list(self.missing_links):
                    if uid not in self.live: self.missing_links.pop(uid,None)
                for uid in list(self.link_grace):
                    if uid not in self.live: self.link_grace.pop(uid,None)
                self.error=""
        except Exception as e:
            self.error=str(e)

    def monitor(self):
        while not self.exit.is_set():
            self.refresh()
            self.exit.wait(3)

    def capture(self,origin,url,hint="",handoff=""):
        pairing=self.home/"direct-origin.txt"
        if not re.fullmatch(r"chrome-extension://[a-p]{32}",origin) or not pairing.is_file() or pairing.read_text().strip()!=origin:
            return False
        with self.lock:
            if not self.links: raise ValueError("No adapter")
            plan=self.browserPlan or dict(names=[self.links[0].name],mode=self.output,strategy="smart")
            if not set(plan["names"]).issubset(a.name for a in self.links):return False
            self.enqueue(dict(handoff=handoff,url=url,folder=self.folder,mode=plan["mode"],name="",filename_hint=hint,sha="",
                names=plan["names"],strategy=plan["strategy"],priority=plan.get("priority",{}),caps={},rate=0,scheduled=0))
        return True

    def enqueue_form(self,d):
        raw=d["url"].strip()
        urls=[raw]
        if len(raw.splitlines())>1:
            urls=extras.batch(raw).splitlines()
            if not urls: raise ValueError("Check the URLs. Queue at most 100 unique links.")
        if len(urls)>1 and d.get("mirror"):raise ValueError("Use a mirror for a single file only.")
        if len(urls)>1 and d.get("skip_scan"):
            raise ValueError("Skip scanning only for individual downloads.")
        with self.lock:
            before=set(self.jobs)
            try:
                for url in urls:self.enqueue(dict(d,url=url))
            except Exception:
                for uid in set(self.jobs)-before:
                    self.jobs.pop(uid)
                    self.keys.pop(uid,None)
                    (self.home/("job-"+uid+".json")).unlink(missing_ok=True)
                    (self.home/(uid+".jsonl")).unlink(missing_ok=True)
                raise

    def enqueue(self,d):
        torrent=d["mode"]=="torrent"
        if torrent:
            src=d["url"].strip()
            j["create_subfolder"]=bool(d.get("create_subfolder",True))
            if not (src.startswith("magnet:?") or (src.lower().endswith(".torrent") and Path(src).is_file())):
                raise ValueError("Choose a local .torrent file or a magnet link.")
            if not d["names"] or d.get("strict") or d.get("sha"):raise ValueError("P2P requires unmetered connections and piece hashes.")
        u=urlsplit("https://p2p/Torrent" if torrent else d["url"].strip())
        if u.scheme not in ("http","https") or not u.hostname or u.username is not None:
            raise ValueError("Use a direct HTTP or HTTPS link.")
        if not d["folder"] or not Path(d["folder"]).is_dir(): raise ValueError("Choose an existing folder.")
        if not d["names"]: raise ValueError("Select a connection.")
        if d["mode"] not in ("file","zip","tar","advanced","auto","torrent","rar","7z","targz","gz","tarxz","tarbz2","tarzst"): raise ValueError("Select an output format.")
        if d["sha"] and (d["mode"] not in ("file","advanced","auto") or not re.fullmatch("[a-fA-F0-9]{64}",d["sha"])):
            raise ValueError("Expected SHA-256 needs 64 hexadecimal characters in file mode.")
        if d["name"]: tr.safe_name(d["name"])
        hint=tr.browser_filename(d.get("filename_hint",""),d["url"])
        label=d["name"] or hint or tr.url_filename(d["url"]) or "Download from "+u.hostname
        if not d["name"]: label=tr.short_default(label,d["mode"]!="file")
        source=d["url"].strip()
        if d["mode"]=="advanced":
            urls=[source]+[v.strip() for v in d.get("parts","").splitlines() if v.strip()]
            advanced.parts(urls)
            source=json.dumps(urls)
        if d.get("password") and d["mode"] not in ("advanced","auto","rar","7z","targz","gz","tarxz","tarbz2","tarzst","zip","tar"):
            raise ValueError("Select Auto or Advanced for password extraction.")
        protection=defender.mode(d.get("protection",self.protection))
        mirror=d.get("mirror","").strip()
        if mirror:
            candidate=urlsplit(mirror)
            if (candidate.scheme!="https" or not candidate.hostname or candidate.username is not None
                or not d["sha"] or d["mode"] not in ("auto","file") or d.get("password") or d.get("skip_scan")):
                raise ValueError("Mirror needs HTTPS, a trusted SHA-256 and Auto or File without exclusions or passwords.")
        uid=d.get("handoff") or uuid.uuid4().hex
        j=dict(torrent_files=d.get("torrent_files"),predictive=bool(d.get("predictive",self.predictive)),mirror=protect(mirror) if mirror else "",until=float(d.get("until",0)),protection=protection,skip_scan=bool(d.get("skip_scan")),id=uid,offset_writes=bool(d.get("offset_writes")),ceiling=max(1,min(32,int(d.get("ceiling",32)))),protocol=d.get("protocol","auto"),selection=d.get("selection"),label=label,host=u.hostname,source=protect(source),folder=d["folder"],
               name=d["name"],filename_hint=hint,sha=d["sha"],mode=d["mode"],names=d["names"],caps=d["caps"],rate=d["rate"],
               strategy=d.get("strategy","smart"),priority=d.get("priority",{}),strict=d.get("strict",False),
               scheduled=d["scheduled"],state="Saved" if d.get("later") else "Queued",created=now(),used={},held=[],active=[],retries=0,
               seconds=0,paused_seconds=0,total=0,done=0,size=0,entry="",message="",stats={},attempts=0)
        with self.lock:
            receipt=self.home/("receipt-"+uid+".json")
            if d.get("handoff") and receipt.exists() and json.loads(receipt.read_text()).get("state")=="removed":
                raise ValueError("This browser handoff was removed. Keep the download in your browser.")
            if d.get("handoff") and (uid in self.jobs or receipt.exists()):return uid
            self.save(j)
            self.jobs[uid]=j
            if d.get("handoff"):tr.atomic(self.home/("receipt-"+uid+".json"),{"id":uid})
            if self.power and self.power_info["all"]: extras.arm(self,False)
            self.keys[uid]=d.get("password","")
            self.event(j,j["state"],j["scheduled"])
        return uid

    def start(self,j,links,attempt_resume=False):
        uid=j["id"]
        stop=threading.Event()
        ctl=tr.PauseControl(links)
        for l in links:
            if l.name in j["held"]: ctl.toggle(l)
        old=j.copy()
        j.setdefault("protection","standard")
        self.live[uid]=(stop,ctl,list(links))
        self.clocks[uid]=time.monotonic()
        for name in j["names"]:
            self.last[uid+name]=j["used"].get(name,0) if j["mode"]=="torrent" else 0
        for st in j["stats"].values(): st.pop("denied",None)
        has_state=(Path(j["folder"])/(".kestrel-"+uid)/"state.json").exists()
        resuming=attempt_resume or bool(j.pop("_reconnecting",False)) or j.get("done",0)>0 or has_state
        j.update(security="Excluded for this download" if j.get("skip_scan") else "Off" if j.get("protection",self.protection)=="off" else "Waiting for Defender scan",
                 state="Running",transport="",delivery="",wait_ms=0,checkpoint_ms=0,
                 verified=j.get("verified",0) if resuming else 0,unique=0,duplicates=0,
                 phase="file",message="Checking existing data" if (resuming and (j.get("done",0)>0 or has_state)) else "Connecting",
                 active=[l.name for l in links],attempts=j["attempts"]+1,
                 done=j.get("done",0) if resuming else 0,entry="",started=j.get("started",now()))
        try:
            self.save(j)
            threading.Thread(target=self.run,args=(j,stop,ctl,links),daemon=True).start()
        except Exception as e:
            self.live.pop(uid,None)
            self.clocks.pop(uid,None)
            failed=dict(old,state="Failed",message=f"Unable to start · {e}")
            self.jobs[uid]=failed
            try: self.save(failed)
            except OSError: pass
            self.logging_error=failed["message"]
            return
        self.event(j,"Started",j["active"])

    def report_progress(self,j,uid,kind,value,*data):
        with self.lock:
            if kind=="transport":j["transport"]=data[0]
            elif kind in ("checkpoint_ms","wait_ms"):j[kind]=max(j.get(kind,0),value)
            elif kind=="space": j.update(required=value,free=data[0])
            elif kind=="verified": j["verified"]=max(j.get("verified",0),value or 0)
            elif kind in ("delivery","phase","validator","repair","range_warning","check_total"): j[kind]=value
            elif kind=="check_progress": j["checking"]=value
            elif kind=="range": self.event(j,kind,[value.name,*data])
            elif kind=="status": j["message"]=value
            elif kind=="connections": j["active"]=[l.name for l in value]
            elif kind=="network_size": j["size"]=value or 0
            elif kind=="total": j["total"]=value or 0
            elif kind=="progress":
                j["done"]+=value
            elif kind=="restored":
                self.last[uid+"None"]=value
                j["done"]=max(j.get("done",0),value)
                j["verified"]=max(j.get("verified",0),value)
                j["verified_prefix"]=max(j.get("verified_prefix",0),j["verified"])
            elif kind in ("entry","hash","integrity","volumes","security"): j[kind]=value
            elif kind in ("http","retry","tuning","rescue","denied"):
                st=j["stats"].setdefault(value.name,{})
                if kind=="denied":
                    st.update(denied=True,status=403,workers=0)
                    j["active"]=[name for name in j["active"] if name!=value.name]
                elif kind=="http":
                    st.update(ms=round(data[1]*1000),requests=st.get("requests",0)+1,status=data[0])
                elif kind=="tuning":
                    st.update(workers=data[0],block=data[1])
                elif kind=="retry":
                    j["retries"]+=1
                if kind!="tuning": self.event(j,kind,[value.name,*data])

    def run(self,j,stop,ctl,links):
        uid=j["id"]
        def report(kind,value,*data):
            self.report_progress(j,uid,kind,value,*data)
        try:
            policy=tr.Policy(j["caps"],j["used"],j["rate"],uid)
            policy.filename_hint=j.get("filename_hint","")
            policy.offset_writes=j.get("offset_writes",False)
            policy.ceiling=j.get("ceiling",32)
            policy.predictive=j.get("predictive",False)
            policy.until=j.get("until",0)
            policy.attach(self.ledger)
            policy.selection=j.get("selection")
            policy.protocol=j.get("protocol")
            policy.auto=j["mode"]=="auto"
            policy.mode=j.get("strategy","smart")
            policy.priority=j.get("priority",{})
            policy.strict=j.get("strict",False)
            policy.protection="off" if j.get("skip_scan") else defender.mode(j.get("protection","standard"))
            policy.requested_mode=j["mode"]
            policy.password=self.keys.get(uid,"")
            policy.adopt_consent=(lambda _p: bool(j.get("_adopt_allowed")))
            policy.full_verify=bool(j.pop("_full_verify",False))
            self.policies[uid]=policy
            source=protect(j["source"],True)
            root=Path(j["folder"])/(".kestrel-"+uid)
            meta=root/"state.json"
            staged=j["mode"]=="advanced" or (meta.exists() and "advanced" in json.loads(meta.read_text()))
            if j["mode"] in ("rar","7z","targz","gz","tarxz","tarbz2","tarzst"):
                # Prefer streaming extract-while-downloading for single-file, non-multipart, no-password RAR/7z/etc.
                src_name = (j.get("name") or j.get("source") or "").lower()
                multipart = bool(re.search(r'\.(part\d+\.rar|r\d{2}|z\d{2}|7z\.\d{3}|zip\.\d{3})$', src_name)) or (".part" in src_name and src_name.endswith('.rar'))
                can_stream = (not multipart and not j.get("sha") and not policy.password and not getattr(policy,"selection",None) and not policy.strict and not meta.exists() and not root.exists())
                if not can_stream:
                    staged=True
                else:
                    # allow transfer.py to attempt streaming; it will raise NeedStage if it can't
                    staged=False
            if policy.protection=="strict" and j["mode"] in ("auto","zip","tar") and not meta.exists():
                staged=True
            if j["mode"]=="torrent":
                from native240 import torrent
                policy.torrent_files=j.get("torrent_files")
                policy.create_subfolder=j.get("create_subfolder",True)
                result=torrent(source,j["folder"],j["name"],links,stop,ctl,report,policy)
            elif not staged:
                try:
                    if j["mode"]=="auto" and (j["sha"] or policy.password): raise tr.NeedStage()
                    result=tr.download(source,j["folder"],j["name"],links,
                                    False if j["mode"]=="file" else j["mode"],stop,report,j["sha"],ctl,policy)
                except (tr.NeedStage,ValueError) as e:
                    fallback=isinstance(e,tr.NeedStage) and j["mode"] in ("auto","zip","tar","advanced","rar","7z","targz","gz","tarxz","tarbz2","tarzst")
                    if not fallback and not (j["mode"]=="auto" and str(e).startswith(("Encrypted ZIP","ZIP compression method"))):raise
                    if meta.exists():
                        tr.validate_tree(root)
                        if (root/"output").is_dir(): (root/"output").rmdir()
                        elif (root/"output").exists(): raise ValueError("Save this job and use the original mode.")
                        meta.unlink()
                    staged=True
            if staged:
                urls=json.loads(source) if j["mode"]=="advanced" else [source]
                result=advanced.download(urls,j["folder"],j["name"],links,stop,report,j["sha"],ctl,policy)
            state,msg="Complete","Saved to "+str(result)
            j.update(result=str(result),label=result.name,finished=now(),source="",entry="")
        except tr.Cancelled:
            state,msg="Saved","Paused on disk · Resume when ready"
            if j.pop("reconnect",False) and not self.exit.is_set():
                j["_reconnecting"]=True
                state,msg="Queued","Reconnecting"
        except tr.Throttled as e:
            state,msg="Queued",str(e)
            j["scheduled"]=time.time()+max(e.delay,min(120,5*2**min(j["attempts"],5)))
        except (OSError,http.client.HTTPException) as e:
            state,msg="Failed",str(e)
            if (isinstance(e,(ConnectionError,TimeoutError,http.client.HTTPException,tr.socket.gaierror))
                or str(e).startswith(("HTTP ","Short block","Incomplete download")) or getattr(e,"winerror",0) in (10049,10051,10065)):
                state="Queued"
                j["scheduled"]=time.time()+min(120,5*2**min(j["attempts"],5))
                if not stop.is_set() and not self.exit.is_set():
                    j["_reconnecting"]=True
                    j.pop("_full_verify",None)
                msg="Reconnecting · "+msg
                # Never join partial data between publishers. Only switch before staging.
                if (j.get("mirror") and j.get("sha") and not j.get("skip_scan")
                    and not (Path(j["folder"])/(".kestrel-"+uid)).exists() and not stop.is_set()):
                    alternate=protect(j["mirror"],True)
                    j.update(source=j["mirror"],mirror="",host=urlsplit(alternate).hostname,filename_hint="")
                    msg="Trying the verified-hash mirror"
        except Exception as e:
            state,msg="Failed",str(e) or type(e).__name__
            if msg.startswith("SHA-256 mismatch") and not j.get("retriedHash"):
                j["retriedHash"]=True
                state,msg="Queued","Digest mismatch · retrying once"
        with self.lock:
            self.elapsed(uid)
            self.clocks.pop(uid)
            self.metrics(j)
            self.policies.pop(uid,None)
            if state=="Complete":
                j.pop("mirror",None)
                self.keys.pop(uid,None)
                for n in j["names"]:
                    delta=j["used"].get(n,0)-self.last.get(uid+n,0)
                    if delta>0:
                        j["history"][n].append(delta/max(.001,min(1,j["seconds"])))
                        j["history"][n]=j["history"][n][-60:]
            cancel=self.cancelling.pop(uid,None)
            if cancel is not None and state!="Complete":
                state,msg="Saved","Cancelled"
            if state=="Failed" and j.get("security","").startswith(("Waiting for Defender","Scanning ")):
                j["security"]="Scan incomplete" if j["security"].startswith("Scanning ") else "Scan not reached"
            j.update(state=state,message=msg,active=[],waiting=False,reconnect=False)
            try:
                self.event(j,state,msg)
                self.save(j)
                self.summary(j)
            except OSError as exc:
                self.logging_error=f"Could not save final job record or report: {exc}"
            finally:
                self.live.pop(uid,None)
            if cancel is not None and state!="Complete":
                try:
                    self.action(uid,"remove",dict(cancel,state="Saved"))
                except (ValueError,OSError) as exc:
                    j.update(state="Failed",message="Cancelled. Cleanup failed: "+str(exc))
                    self.save(j)

    def metrics(self,j):
        uid=j["id"]
        p=self.policies.get(uid)
        if p:
            j.update(useful=dict(p.useful),forecast=p.forecast,route_note=p.route_note,write_stalls=p.write_stalls,first_byte=p.first_byte,unique=p.unique,duplicates=p.duplicates,probes=p.probes,
                     history={name:list(self.series.get(uid+name,[])) for name in j["names"]})

    def elapsed(self,uid):
        t=time.monotonic()
        key="paused_seconds" if self.live[uid][1].paused() else "seconds"
        self.jobs[uid][key]+=t-self.clocks[uid]
        self.clocks[uid]=t

    def summary(self,j):
        report={k:v for k,v in j.items() if k not in ("source","mirror")}
        report.update(payload_bytes=sum(j["used"].values()),generated=now())
        tr.atomic(self.home/(j["id"]+"-report.json"),report)

    def change_link(self,uid,name,add):
        with self.lock:
            stop,ctl,current=self.live[uid]
            remote=getattr(ctl,"remote",None)
            link=next((l for l in (self.links if add else current) if l.name==name),None)
            if add and remote and remote.policy.remaining(link if link else current[0])<1:raise ValueError("No budget available.")
            if not link:raise ValueError("Refresh connections and try again.")
            if not remote or not remote.tag:raise ValueError("Live connection changes are only available during active multi-connection file transfers.")
        if add:
            with remote.policy.lock:remote.policy.book(link,1)
            transport_links={}
            try:
                endpoint,size,tag,ranges=tr.probe(getattr(remote.policy,"original",remote.url),link,stop,
                                                  transport_links=transport_links)
            finally:remote.policy.account(link,1,1)
            if not ranges or size!=remote.size or tag!=remote.tag:
                raise ValueError("This network did not return the same file and range support.")
        with remote.cv,self.lock:
            j=self.jobs[uid]
            if (remote.ending or stop.is_set() or uid not in self.live or self.live[uid][1] is not ctl
                or j["state"] not in ("Running","Paused") or add==(name in j["names"])):
                raise ValueError("Transfer changed. Refresh and try again.")
            if add:
                if link not in self.links or any(l.name==name and l!=link for l in remote.links):
                    raise ValueError("The adapter address changed. Save and resume to reconnect.")
                if link in remote.denied:raise ValueError("Server previously refused this adapter.")
                remote.endpoints[link]=endpoint
                remote.policy.endpoints[link]=endpoint
                remote.policy.transport_links.update(transport_links)
                remote.onboard(link)
                self.link_grace.setdefault(uid,{})[name]=time.monotonic()+7.0
                if link in ctl._held:ctl.toggle(link)
                j["names"].append(name)
                j["active"].append(name)
                j["used"].setdefault(name,0)
                j["stats"].setdefault(name,{}).pop("denied",None)
                self.last[uid+name]=j["used"][name]
                current=current+[link] if link not in current else current
            else:
                if not any(l!=link and l.name in j["active"] and l.name not in j["held"]
                           and l not in remote.denied and remote.policy.remaining(l)>0 for l in current):
                    raise ValueError("Add or resume another working connection first.")
                if link not in ctl._held:ctl.toggle(link)
                for key in ("names","held","active"):
                    if name in j[key]:j[key].remove(name)
                current=[l for l in current if l!=link]
            self.live[uid]=(stop,ctl,current)
            ctl.set_active([l for l in current if l.name in j["active"]])
            remote.next_tune=0
            remote.cv.notify_all()
            self.save(j)
            self.event(j,"added" if add else "removed",name)

    def remove_history(self,ids):
        if not isinstance(ids,list) or not ids or any(not isinstance(uid,str) for uid in ids):
            raise ValueError("Select history entries to remove.")
        with self.lock:
            ids=list(dict.fromkeys(ids))
            if any(uid not in self.jobs or uid in self.live or self.jobs[uid]["state"] not in ("Complete","Failed") for uid in ids):
                raise ValueError("History changed. Review your selection and try again.")
            removed=[]
            failed=[]
            for uid in ids:
                try:
                    self.action(uid,"remove")
                    removed.append(uid)
                except OSError:
                    failed.append(uid)
            return {"removed":removed,"failed":failed}

    def action(self,uid,action,arg=None):
        if action in ("attach","detach"):return self.change_link(uid,arg,action=="attach")
        with self.lock:
            j=self.jobs[uid]
            if action=="cancel":
                if (j["state"] not in ("Running","Paused","Queued") or not arg or
                    arg.get("state")!=j["state"] or arg.get("target")!=removal_path(j)):
                    raise ValueError("Download changed. Review it again.")
                if uid not in self.live:
                    return self.action(uid,"remove",arg)
                self.cancelling[uid]=dict(arg)
                j.update(waiting=False,state="Stopping",message="Cancelling…")
                self.live[uid][0].set()
                self.save(j)
                return
            if action=="replace" and j["mode"]=="torrent":raise ValueError("Create a new P2P job to change sources.")
            if action=="replace" and uid not in self.live and j["state"]!="Complete":
                value=arg["url"].strip()
                if value:
                    urls=value.splitlines()
                    if j["mode"]=="advanced":
                        advanced.parts(urls)
                        if len(urls)!=len(json.loads(protect(j["source"],True))): raise ValueError("Replace every volume URL.")
                    elif len(urls)!=1: raise ValueError("Use one URL.")
                    u=urlsplit(urls[0])
                    if u.scheme not in ("http","https") or not u.hostname or u.username is not None: raise ValueError("Invalid URL.")
                    if value!=protect(j["source"],True):
                        j.update(mirror="",skip_scan=False,filename_hint="",security="",label=j["name"] or tr.url_filename(urls[0]) or "Download from "+u.hostname)
                    j.update(source=protect(json.dumps(urls) if j["mode"]=="advanced" else urls[0]),host=u.hostname)
                if arg.get("password"): self.keys[uid]=arg["password"]
                j.pop("_reconnecting",None)
                j.pop("_reconnecting",None)
                j.update(message="Updated · Resume to verify",state="Saved")
                self.save(j)
                self.event(j,"replace","Source or password updated")
                return
            if action=="open":
                path=Path(j["result"])
                os.startfile(str(path if path.is_dir() else path.parent))
                return
            if action=="private_report":
                safe={key:j.get(key,0) for key in ("seconds","size","done","unique","duplicates","probes","write_stalls","retries","first_byte","forecast")}
                safe["routes"]=[{"charged":j["used"].get(n,0),"useful":j.get("useful",{}).get(n,0)} for n in j["names"]]
                path=self.home/(uid+"-private.json")
                tr.atomic(path,safe)
                os.startfile("notepad.exe",arguments='"'+str(path)+'"')
                return
            if action=="report":
                self.summary(j)
                os.startfile("notepad.exe",arguments='"'+str(self.home/(uid+"-report.json"))+'"')
                return
            if uid in self.live:
                stop,ctl,links=self.live[uid]
                self.elapsed(uid)
                if action in ("pause","link") and ctl.paused() and (j["state"]=="Paused" if action=="pause" else arg in j["held"] and j["state"]!="Paused"):
                    if sum(not c.paused() for _,c,_ in self.live.values())>=self.limit:
                        j.update(waiting=[action,arg],message="Waiting for slot")
                        self.save(j)
                        return
                j["waiting"]=False
                if j["state"]=="Stopping": raise ValueError("Waiting for the current request to close.")
                if action=="save":
                    j["state"]="Stopping"
                    stop.set()
                elif action=="pause":
                    j["state"]="Paused" if ctl.toggle() else "Running"
                elif action=="link":
                    link=next(l for l in links if l.name==arg)
                    if ctl.toggle(link): j["held"].append(arg)
                    else: j["held"].remove(arg)
                else: raise ValueError("Save the running job before changing it.")
            elif action=="skip_scan" and uid not in self.live and j["state"] in ("Queued","Saved","Failed"):
                j.update(skip_scan=True,security="Excluded for this download")
            elif action=="resume" and j["state"]!="Complete":
                j.pop("_full_verify",None)
                j.pop("_reconnecting",None)
                j.pop("_reconnecting",None)
                j.update(state="Queued",scheduled=0,message="")
            elif action=="verify_continue" and j["state"] in ("Saved","Failed","Complete"):
                j.pop("_full_verify",None)
                j.update(state="Queued",scheduled=0,message="Checking existing data")
            elif action=="full_verify" and j["state"] in ("Saved","Failed","Complete"):
                j["_full_verify"]=True
                j.update(state="Queued",scheduled=0,message="Checking existing data")
            elif action=="adopt" and uid not in self.live:
                j["_adopt_allowed"]=bool(arg and arg.get("allow"))
            elif action=="save" and j["state"]=="Queued":
                j["state"]="Saved"
            elif action=="limits" and j["state"]!="Complete":
                if not arg["names"]: raise ValueError("Select an adapter.")
                if j["mode"]=="torrent" and not arg["names"]:raise ValueError("P2P requires a connection.")
                j.update(predictive=bool(arg.get("predictive")),until=float(arg.get("until",0)),names=arg["names"],offset_writes=bool(arg.get("offset_writes")),ceiling=max(1,min(32,int(arg.get("ceiling",32)))),rate=arg["rate"],caps=arg["caps"],
                         priority=arg.get("priority",{}),strategy=arg.get("strategy","smart"))
            elif action=="remove":
                if j["state"] not in ("Saved","Failed","Complete","Queued"):
                    raise ValueError("Save the download before removing it.")
                if arg and arg.get("delete") is True:
                    delete_output(j,arg)
                self.drain_events()
                receipt=self.home/("receipt-"+uid+".json")
                if receipt.exists():tr.atomic(receipt,{"id":uid,"state":"removed"})
                for fn in ["job-"+uid+".json",uid+".jsonl",uid+"-report.json",uid+"-private.json"]:
                    (self.home/fn).unlink(missing_ok=True)
                self.keys.pop(uid,None)
                del self.jobs[uid]
                return
            else: raise ValueError("Job state changed. Try again.")
            self.save(j)
            self.event(j,action,arg)

    def tick(self,dt):
        with self.lock:
            if self.exit.is_set(): return
            for uid in list(self.live):
                waiting=self.jobs[uid].get("waiting")
                if waiting and sum(not c.paused() for _,c,_ in self.live.values())<self.limit:
                    self.action(uid,*waiting)
                    self.jobs[uid]["message"]="Resumed"
            for j in self.jobs.values():
                if j["state"]!="Queued" or j["scheduled"]>time.time(): continue
                if sum(1 for _,ctl,_ in self.live.values() if not ctl.paused())>=self.limit: break
                links=[l for l in self.links if l.name in j["names"]]
                if not links:
                    j["message"]="Waiting for a selected connection"
                    continue
                self.start(j,sorted(links,key=lambda l:j["names"].index(l.name)))
            for uid,(stop,ctl,links) in list(self.live.items()):
                j=self.jobs[uid]
                paused=ctl.paused()
                self.elapsed(uid)
                self.metrics(j)
                self.event(j,"sample",dict(output=j["done"],payload=j["used"],paused=paused,system=self.resources))
                self.save(j)
            for j in self.jobs.values():
                uid=j["id"]
                for name in [*j["names"],None]:
                    key=uid+str(name)
                    value=j["done"] if name is None else j["used"].get(name,0)
                    p=self.policies.get(uid)
                    if name is not None and p and j["mode"]!="torrent":
                        value=p.useful.get(name,0)
                    hist=self.series.setdefault(key,[])
                    hist.append(max(0,value-self.last.get(key,0))/max(dt,.01) if uid in self.live else 0)
                    self.last[key]=value
                    del hist[:-60]

    def loop(self):
        last=time.monotonic()
        while not self.exit.wait(1):
            t=time.monotonic()
            try:
                disk=psutil.disk_io_counters()
                self.resources=dict(cpu=psutil.cpu_percent(),ram=psutil.virtual_memory().percent,
                    disk=max(0,disk.write_bytes-(self.previous_disk or disk.write_bytes))/(t-last))
                self.previous_disk=disk.write_bytes
                self.tick(t-last)
                self.ledger.flush()
                extras.check_power(self)
                if self.watch:
                    seq=ctypes.windll.user32.GetClipboardSequenceNumber()
                    if seq!=self.sequence and not self.reviewing and not self.pending:
                        self.sequence=seq
                        self.pending=extras.clipboard()
            except Exception as e:
                self.logging_error=str(e)
            last=t

    def defaults(self,options,save=True):
        with self.lock, self.ledger.lock:
            cap=float(options.get("cap",self.ledger.cap))
            if not (cap==0 or .1<=cap<=10000):
                raise ValueError("Use 0 for unlimited or 0.1 to 10000 MiB/s.")
            folder=options.get("folder",self.folder)
            if "folder" in options and save and not Path(folder).is_dir():
                raise ValueError("Choose an existing folder.")
            output=options.get("output",self.output)
            if output not in ("file","auto","zip"): raise ValueError("Invalid output.")
            limit=max(1,min(6,int(options.get("limit",self.limit))))
            protection=defender.mode(options.get("protection",self.protection))
            theme=options.get("theme",self.theme)
            if theme not in ("light","dark"): raise ValueError("Invalid theme.")
            auto=bool(options.get("autoStart",self.autoStart))
            done=bool(options.get("showDone",self.showDone))
            plan=options.get("browserPlan",self.browserPlan)
            if plan and (plan.get("mode") not in ("file","auto","zip","advanced","tar") or
                         plan.get("strategy") not in ("smart","max","stable","saver","failover","custom") or
                         not plan.get("names")): raise ValueError("Invalid browser defaults.")
            if output=="file" or (plan and plan.get("mode")=="file"):
                auto=False
                if output=="file":output="auto"
                if plan and plan.get("mode")=="file":plan=dict(plan,mode="auto")
            predictive=bool(options.get("predictive",self.predictive))
            if save: tr.atomic(self.prefs,dict(predictive=predictive,limit=limit,cap=cap,folder=folder,output=output,theme=theme,protection=protection,autoStart=auto,showDone=done,browserPlan=plan))
            self.predictive=predictive
            self.browserPlan=plan
            self.autoStart,self.showDone=auto,done
            self.theme=theme
            self.protection=protection
            self.limit,self.folder,self.output=limit,folder,output
            if self.ledger.cap!=cap:
                self.ledger.cap=cap
                self.ledger.next.pop(None,None)
            return True

    def snapshot(self):
        with self.lock:
            jobs=[]
            for uid,j in self.jobs.items():
                info={k:v for k,v in j.items() if k not in ("source","mirror")}
                remote=getattr(self.live[uid][1],"remote",None) if uid in self.live else None
                info["editable"]=bool(remote and remote.tag and not remote.ending)
                info["removePath"]=removal_path(j)
                info["curves"]={n:list(self.series.get(uid+n,[])) for n in j["names"]} if uid in self.live else j.get("history",{})
                hist=self.series.get(uid+"None",[])[-8:]
                info["outputRate"]=sum(hist)/max(1,len(hist))
                if uid in self.policies and uid in self.live:
                    p=self.policies[uid]
                    with p.lock:
                        info.update(live_requests=getattr(p,"live_requests",0),first_byte=p.first_byte,unique=p.unique,duplicates=p.duplicates,used=dict(p.used))
                jobs.append(info)
            with self.ledger.lock:
                profiles={l.name:dict(self.ledger.row(l.name),route=self.ledger.routes.get(l.name)) for l in self.links}
            data=dict(profiles=profiles,watch=self.watch,predictive=self.predictive,power=self.power_info,countdown=max(0,int(self.deadline-time.monotonic())) if self.deadline else None,links=[vars(l) for l in self.links],jobs=jobs,system=self.resources,
                warning=self.error or self.logging_error,pending=self.pending,pending_popup=self.pending_popup,limit=self.limit,
                folder=self.folder,cap=self.ledger.cap,output=self.output,protection=self.protection,autoStart=self.autoStart,showDone=self.showDone)
            self.pending=""
            return json.dumps(data)

    def shutdown(self):
        self.exit.set()
        with self.lock:
            for stop,_,_ in self.live.values(): stop.set()
        until=time.monotonic()+25
        while self.live and time.monotonic()<until: time.sleep(.12)
        self.ledger.flush()
        self.drain_events()
