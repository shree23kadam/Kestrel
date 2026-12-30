"""Retrieve and verify the latest stable Kestrel installer from its GitHub release."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen

VERSION = "5.8.2"
REPO = "shree23kadam/Kestrel"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_SIZE = 256 * 1024 * 1024


def version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)",value):
        raise ValueError("Invalid release version.")
    parts=tuple(map(int,value.split(".")))
    if any(part>65535 for part in parts):
        raise ValueError("Release version exceeds Windows installer limits.")
    return parts


def latest():
    request = Request(API,headers={"User-Agent":f"Kestrel/{VERSION}","Accept":"application/vnd.github+json"})
    with urlopen(request,timeout=20) as response:
        data=json.load(response)
    return select_release(data)


def select_release(data):
    tag=data.get("tag_name","")
    if not isinstance(tag,str) or not tag.startswith("v") or data.get("draft") or data.get("prerelease"):
        raise ValueError("GitHub did not return a stable Kestrel release.")
    version=tag[1:]
    if version_tuple(version)<=version_tuple(VERSION):
        return None
    name=f"Kestrel-Setup-{version}.exe"
    url=f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    matches=[asset for asset in data.get("assets",[]) if asset.get("name")==name]
    if len(matches)!=1:
        raise ValueError("Latest release has no unique installer.")
    asset=matches[0]
    digest=asset.get("digest","")
    size=asset.get("size")
    if (asset.get("browser_download_url")!=url or asset.get("state")!="uploaded"
        or type(size)!=int or not 0<size<=MAX_SIZE
        or not isinstance(digest,str) or not re.fullmatch(r"sha256:[a-fA-F0-9]{64}",digest)):
        raise ValueError("Latest installer metadata could not be verified.")
    return {"version":version,"name":name,"url":url,"size":size,"sha256":digest[7:].lower()}


def download(release):
    directory=Path(tempfile.mkdtemp(prefix="Kestrel-update-"))
    installer=directory/release["name"]
    h=hashlib.sha256()
    received=0
    try:
        with urlopen(Request(release["url"],headers={"User-Agent":f"Kestrel/{VERSION}"}),timeout=60) as response, installer.open("xb") as out:
            while block:=response.read(1024*1024):
                received+=len(block)
                if received>release["size"]:
                    raise ValueError("Installer is larger than the published size.")
                h.update(block)
                out.write(block)
        if received!=release["size"] or h.hexdigest()!=release["sha256"]:
            raise ValueError("Installer verification failed. No update was launched.")
        return installer
    except Exception:
        installer.unlink(missing_ok=True)
        directory.rmdir()
        raise


def launch(installer,version,autostart):
    # Wait for both processes of the one-file executable to exit, then
    # install and verify startup before removing the previous installation.
    version_tuple(version)
    def quote(value):
        return "'"+str(value).replace("'","''")+"'"
    script=fr"""
$ErrorActionPreference='Stop'
$appName={quote('Kestrel-'+VERSION)}
$installer={quote(installer)}
$deadline=(Get-Date).AddMinutes(2)
while(Get-Process -Name $appName -ErrorAction SilentlyContinue){{
 if((Get-Date) -gt $deadline){{exit 1}}
 Start-Sleep -Milliseconds 500
}}
try {{
 $newDir=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA {quote('Programs/Kestrel/'+version)}))
 $newApp=Join-Path $newDir {quote('Kestrel-'+version+'.exe')}
 $p=Start-Process -FilePath $installer -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-' -WindowStyle Hidden -PassThru -Wait
 if($p.ExitCode -ne 0 -or !(Test-Path -LiteralPath $newApp)){{throw 'Installation failed'}}
 $p=Start-Process -FilePath $newApp -ArgumentList '--smoke' -WindowStyle Hidden -PassThru -Wait
 if($p.ExitCode -ne 0){{throw 'Startup verification failed'}}
 $oldApp={quote(sys.executable)}
 $oldDir=Split-Path -Parent $oldApp
 if($oldDir -eq ([IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA {quote('Programs/Kestrel/'+VERSION)})))){{
  $uninstaller=Join-Path $oldDir 'unins000.exe'
  if(Test-Path -LiteralPath $uninstaller){{
   $p=Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -WindowStyle Hidden -PassThru -Wait
   if($p.ExitCode -ne 0){{throw 'Previous version could not be removed'}}
  }}
 }}
 if({str(autostart).replace('True','$true').replace('False','$false')}){{
  Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name Kestrel4 -Value ('"'+$newApp+'" --startup')
 }}
 Start-Process -FilePath $newApp
}} catch {{
 Add-Type -AssemblyName System.Windows.Forms
 [System.Windows.Forms.MessageBox]::Show($_.Exception.Message,'Kestrel update') | Out-Null
 if(Test-Path -LiteralPath {quote(sys.executable)}){{Start-Process -FilePath {quote(sys.executable)}}}
 else {{if(Test-Path -LiteralPath $newApp){{Start-Process -FilePath $newApp}}}}
}} finally {{
 Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
 Remove-Item -LiteralPath (Split-Path -Parent $installer) -ErrorAction SilentlyContinue
}}
"""
    command=base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.Popen(["powershell.exe","-NoProfile","-EncodedCommand",command],creationflags=subprocess.CREATE_NO_WINDOW)


class UpdateReminder:
    MAX_SKIPPED = 20

    def __init__(self, path=None):
        if path is None:
            path = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Kestrel" / "4.0.0" / "update-reminder.json"
        self.path = Path(path)
        self.data = self._load()

    def _defaults(self):
        return {"skippedVersions": [], "remindAfter": 0.0, "lastCheck": 0.0}

    def _load(self):
        try:
            raw = json.loads(self.path.read_text(encoding="utf8"))
            if not isinstance(raw, dict):
                return self._defaults()
            skipped = []
            for v in raw.get("skippedVersions", []):
                try:
                    version_tuple(v)
                    if v not in skipped:
                        skipped.append(v)
                except ValueError:
                    pass
            remind = raw.get("remindAfter", 0.0)
            last = raw.get("lastCheck", 0.0)
            remind = float(remind) if isinstance(remind, (int, float)) and remind >= 0 and remind < 1e12 else 0.0
            last = float(last) if isinstance(last, (int, float)) and last >= 0 and last < 1e12 else 0.0
            return {"skippedVersions": skipped[-self.MAX_SKIPPED:], "remindAfter": remind, "lastCheck": last}
        except Exception:
            return self._defaults()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".new")
        with tmp.open("w", encoding="utf8") as f:
            f.write(json.dumps(self.data, ensure_ascii=False, separators=(",", ":")))
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(self.path)

    def should_prompt(self, version, now=None):
        try:
            if version_tuple(version) <= version_tuple(VERSION):
                return False
        except ValueError:
            return False
        if version in self.data["skippedVersions"]:
            return False
        current = time.time() if now is None else now
        if current < self.data["remindAfter"]:
            return False
        return True

    def snooze(self, hours=24, now=None):
        current = time.time() if now is None else now
        self.data["remindAfter"] = current + hours * 3600.0
        self.save()

    def skip(self, version):
        version_tuple(version)
        if version not in self.data["skippedVersions"]:
            self.data["skippedVersions"].append(version)
            self.data["skippedVersions"] = self.data["skippedVersions"][-self.MAX_SKIPPED:]
        self.save()

    def record_check(self, now=None):
        self.data["lastCheck"] = time.time() if now is None else now
        self.save()
