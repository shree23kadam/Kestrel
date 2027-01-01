"""Staged extraction. The streamed ZIP/TAR paths remain independent."""
import hashlib,json,os,subprocess,threading,shutil,re
from pathlib import Path
from urllib.parse import urlsplit,unquote
import psutil
import transfer as tr

WORKER=Path(__file__).resolve().parent/"Core"/"Worker.exe"

def parts(urls):
    result=[]
    for u in urls:
        parsed=urlsplit(u)
        if parsed.scheme not in ("https","http") or not parsed.hostname or parsed.username is not None:
            raise ValueError("Each volume needs a direct HTTP or HTTPS URL.")
        result.append(tr.safe_name(unquote(parsed.path.split("/")[-1]) or "archive"))
    if len(result)>1:
        base=result[0]
        m=re.search(r'(?i)(?:\.part(\d+)\.rar|\.7z\.(\d+))$',base)
        if m:
            digits=m.group(1) or m.group(2)
            pos=m.start(1 if m.group(1) else 2)
            names=[base[:pos]+str(i+1).zfill(len(digits))+base[pos+len(digits):] for i in range(len(result))]
        elif base.lower().endswith(".rar"):
            names=[base]+[base[:-3]+f"r{i:02}" for i in range(len(result)-1)]
        else: raise ValueError("Start with .part01.rar, .rar or .7z.001 and include every volume in order.")
        if [n.lower() for n in names]!=[n.lower() for n in result]:
            raise ValueError("Expected consecutive volume names starting with the first part.")
    return result

def worker(archive,folder,ctl,stop,report,password=""):
    proc=subprocess.Popen([WORKER,"protected" if password else "extract",archive,folder],creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf8",errors="replace")
    if password:
        import base64
        proc.stdin.write(base64.b64encode(password.encode()).decode()+"\n")
        proc.stdin.flush()
    log=[]
    def receive():
        for line in proc.stdout:
            items=line.strip().split("\t")
            if len(items)==4 and items[0]=="P":
                report("restored",int(items[1]))
                report("status",f"{items[3]} · {items[2]} files")
            else: log.append(items)
    thread=threading.Thread(target=receive,daemon=True)
    thread.start()
    suspended=[]
    try:
        while proc.poll() is None:
            if stop.is_set() or ctl.paused():
                if not stop.is_set():
                    try:
                        parent=psutil.Process(proc.pid)
                        for p in [parent]+parent.children(recursive=True):
                            p.suspend()
                            suspended.append(p)
                        while ctl.paused() and not stop.wait(.1): pass
                    except psutil.NoSuchProcess: pass
                    finally:
                        for p in reversed(suspended):
                            try: p.resume()
                            except psutil.NoSuchProcess: pass
                        suspended.clear()
                if stop.is_set():
                    try:
                        proc.stdin.write("cancel\n")
                        proc.stdin.flush()
                    except OSError: pass
                    proc.wait()
                    break
            stop.wait(.12)
        thread.join()
        if proc.returncode:
            tr.check(stop)
            raise ValueError(" ".join(" ".join(x) for x in log)[-800:] or "Archive extraction failed.")
        ok=log[-1]
        if len(ok)!=4 or ok[0]!="OK": raise ValueError("No extraction receipt.")
        output=Path(ok[3])
        if output.parent!=folder.resolve() or not output.is_dir(): raise ValueError("Invalid output folder.")
        report("restored",int(ok[1]))
        report("total",int(ok[1]))
        report("integrity",f"{ok[2]} files · archive checks passed")
        return output
    finally:
        proc.stdin.close()
        proc.stdout.close()

def download(urls,dest,name,links,stop,report,expected,ctl,policy):
    names=parts(urls) if len(urls)>1 else [tr.short_default(unquote(urlsplit(urls[0]).path.split("/")[-1]) or "archive",False)]
    names=[tr.safe_name(part) for part in names]
    dest=Path(dest).resolve()
    root=dest/(".kestrel-"+policy.local)
    root.mkdir(exist_ok=True)
    tr.validate_tree(root)
    meta=root/"state.json"
    if not meta.exists():
        if any(root.iterdir()):raise ValueError("Unrecognized working folder.")
        tr.atomic(meta,{"advanced":policy.local,"parts":{},"extracted":{}})
    data=json.loads(meta.read_text())
    if data.get("advanced")!=policy.local:raise ValueError("Unrecognized archive job.")
    data.setdefault("extracted",{})
    from defender import inspect
    size=0
    for i,(url,file) in enumerate(zip(urls,names)):
        ctl.checkpoint(stop)
        if i: policy.spans=[]
        path=root/file
        if path.name.lower() in ("state.json","state.new") or file.lower().startswith(".kestrel-") or file.lower()=="strict-extracted":raise ValueError("Reserved staging filename.")
        report("status",f"Volume {i+1} of {len(names)}")
        report("restored",0)
        if file in data["parts"]:
            h=hashlib.sha256()
            with path.open("rb") as f:
                while block:=f.read(1048576):
                    ctl.checkpoint(stop)
                    h.update(block)
            if h.hexdigest()!=data["parts"][file]:raise ValueError("Saved volume changed. Remove and restart.")
        else:
            if path.exists():raise ValueError("Unexpected volume in staging folder.")
            def relay(kind,value,*args):
                if kind=="hash":data["parts"][file]=value
                elif kind=="network_size":report(kind,size+(value or 0))
                else:report(kind,value,*args)
            policy.staging=True
            tr.download(url,root,file,links,False,stop,relay,expected if not i else "",ctl,policy)
            policy.staging=False
            tr.atomic(meta,data)
        if i==0:
            if "source_name" in data:
                policy.filename=data["source_name"]
                policy.mime=data.get("source_mime","")
                policy.resolved_filename=data.get("resolved_filename","")
            else:
                data.update(source_name=getattr(policy,"filename",""),source_mime=getattr(policy,"mime",""),
                            resolved_filename=getattr(policy,"resolved_filename",""))
                tr.atomic(meta,data)
        size+=path.stat().st_size
    report("network_size",size)
    report("volumes",data["parts"])
    if getattr(policy,"auto",False) and not policy.password:
        path=root/names[0]
        tr.check_page(path,policy,urls[0],name)
        with path.open("rb") as f: magic=f.read(512)
        if tr.packaged_file(policy,urls[0],urls[0]) or not (magic.startswith((b"PK\x03\x04",b"PK\x05\x06",b"7z\xbc\xaf",b"Rar!",b"\x1f\x8b",b"BZh",b"\xfd7zXZ",b"MSCF"))
                or magic[257:262]==b"ustar"):
            ctl.checkpoint(stop)
            report("phase","file")
            report("total",size)
            report("restored",size)
            inspect(path,policy,stop,report)
            ctl.checkpoint(stop)
            result=tr.publish(path,dest/tr.file_name(name,policy,urls[0],urls[0]),False)
            shutil.rmtree(root,ignore_errors=True)
            return result
    if getattr(policy,"protection","off")=="strict":
        for file in names:
            inspect(root/file,policy,stop,report,archive=True)
    report("phase","staged")
    report("status","Checking archive and extracting")
    report("restored",0)
    report("total",0)
    ctl.checkpoint(stop)
    requested=getattr(policy,"requested_mode","advanced")
    if requested in ("zip","tar"):
        output=root/"strict-extracted"
        output.mkdir(exist_ok=True)
        tr.validate_tree(output)
        receipts=data.get("extracted",{})
        verified_entries=0
        for rel,info in list(receipts.items()):
            p=output/rel
            if p.is_file() and len(info)==2 and p.stat().st_size==info[0]:
                if hashlib.sha256(p.read_bytes()).hexdigest()==info[1]:
                    verified_entries+=1
                    continue
            receipts.pop(rel,None)
        if not verified_entries or not receipts:
            with (root/names[0]).open("rb") as archive:
                archive.control=ctl
                archive.policy=policy
                (tr.unpack if requested=="zip" else tr.untar)(archive,output,stop,report)
            new_receipts={}
            for p in output.rglob("*"):
                if p.is_file():
                    rel=p.relative_to(output).as_posix()
                    new_receipts[rel]=[p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()]
            data["extracted"]=new_receipts
            tr.atomic(meta,data)
    else:
        output=worker(root/names[0],root,ctl,stop,report,policy.password)
        chosen=getattr(policy,"selection",None)
        if chosen and chosen.get("names"):
            selected=set(chosen["names"])
            for p in sorted(output.rglob("*"), key=lambda x: len(x.parts), reverse=True):
                if p.is_file():
                    rel=p.relative_to(output).as_posix()
                    if rel not in selected:
                        try:p.unlink()
                        except OSError:pass
                elif p.is_dir():
                    try:p.rmdir()
                    except OSError:pass
    inspect(output,policy,stop,report)
    ctl.checkpoint(stop)
    suggestion=tr.file_name("",policy,urls[0],urls[0])
    basename=tr.archive_stem(suggestion) if requested in ("zip","tar") or suggestion.lower().endswith((".zip",".tar",".tar.gz",".tar.bz2",".tar.xz",".tar.zst")) else output.name
    target=dest/tr.safe_name(name or basename)
    result=tr.publish(output,target,True)
    shutil.rmtree(root,ignore_errors=True)
    return result
