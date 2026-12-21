"""Optional scans with the Windows Defender installation."""
import os
import subprocess
import time
from pathlib import Path

MODES=("off","standard","strict")
TIMEOUT=1800

class ScanError(ValueError):
    pass

def mode(value):
    if value not in MODES:
        raise ValueError("Choose Off, Standard or Strict protection.")
    return value

def executable():
    if os.name!="nt":
        return None
    platform=Path(os.environ.get("ProgramData",r"C:\ProgramData"))/"Microsoft"/"Windows Defender"/"Platform"
    try:
        versions=sorted(platform.iterdir(),key=lambda p:p.name,reverse=True)
    except OSError:
        versions=[]
    for version in versions:
        if not version.name[:1].isdigit():
            continue
        exe=version/"MpCmdRun.exe"
        if exe.is_file():
            return exe
    exe=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Windows Defender"/"MpCmdRun.exe"
    return exe if exe.is_file() else None

def fingerprint(path):
    from transfer import validate_tree
    validate_tree(path)
    if not path.exists():
        raise ScanError("Scan target is missing.")
    files=[path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
    result={}
    for file in files:
        stat=file.stat()
        if stat.st_nlink>1:
            raise ScanError("Unexpected hard link in scan target.")
        result[str(file)]=(stat.st_size,stat.st_mtime_ns)
    return result

def scan(path,stop):
    """Exit 0 with remediation disabled means the custom scan passed."""
    from transfer import check
    check(stop)
    exe=executable()
    if exe is None:
        raise ScanError("Microsoft Defender is unavailable.")
    path=Path(path).absolute()
    before=fingerprint(path)
    try:
        proc=subprocess.Popen([str(exe),"-Scan","-ScanType","3","-File",str(path),"-DisableRemediation"],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError as exc:
        raise ScanError("Microsoft Defender could not start: "+str(exc)) from exc
    try:
        deadline=time.monotonic()+TIMEOUT
        while True:
            check(stop)
            if time.monotonic()>=deadline:
                raise ScanError("Microsoft Defender scan timed out.")
            try:
                proc.communicate(timeout=.25)
                break
            except subprocess.TimeoutExpired:
                continue
        if proc.returncode!=0:
            raise ScanError(f"Microsoft Defender reported a detection or scan error (code {proc.returncode}). Check the files and retry.")
        if fingerprint(path)!=before:
            raise ScanError("Scan target changed during the Defender check.")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()

def inspect(path,policy,stop,report,archive=False):
    protection=getattr(policy,"protection","off")
    if protection=="off" or (archive and protection!="strict"):
        return
    phase="archive" if archive else "output"
    report("security",f"Scanning {phase} with Microsoft Defender")
    report("status",f"Scanning {phase} with Microsoft Defender")
    try:
        scan(path,stop)
    except ScanError as exc:
        report("security","Blocked: "+str(exc))
        raise
    except OSError as exc:
        report("security","Blocked: scan target unavailable")
        raise ScanError("Defender could not verify the scan target: "+str(exc)) from exc
    report("security",f"Defender {phase} scan passed")
