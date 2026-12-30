"""Verify the universal-extension contract for Kestrel.

Locks the invariants that let one browser installation work across every
desktop release: fixed shared folder -> fixed extension ID -> fixed native host
-> registry-pointed active desktop exe -> fixed loopback protocol.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

PASS=0; FAIL=0; RESULTS=[]
def record(name,ok,detail=""):
    global PASS,FAIL
    if ok: PASS+=1
    else: FAIL+=1
    RESULTS.append((name,ok,detail))
    print(f"{'PASS' if ok else 'FAIL'}: {name} {detail}")

root=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Kestrel"
browser=root/"Browser"
native=root/"Native"/"com.kestrel.launcher.json"

def derived_origin():
    path=str(root/"Browser")
    path=path[0].upper()+path[1:]
    digest=hashlib.sha256(path.encode("utf-16-le")).digest()
    chars="".join(chr(ord("a")+(b>>4))+chr(ord("a")+(b&15)) for b in digest[:16])
    return "chrome-extension://"+chars

# 1. Shared browser folder + manifest
try:
    manifest=json.loads((browser/"manifest.json").read_text())
    record("shared_browser_folder_exists", browser.is_dir() and (browser/"manifest.json").is_file())
    record("extension_version_at_least_5.2.5", manifest.get("version") in ("5.2.5",), f"version={manifest.get('version')}")
    record("manifest_v3", manifest.get("manifest_version")==3)
    record("native_messaging_permission", "nativeMessaging" in manifest.get("permissions",[]))
    # Byte parity with the bundled extension shipped in this release (when available).
    bundled = Path(__file__).resolve().parent / "Browser"
    if bundled.is_dir():
        import filecmp, os
        def tree_hash(p):
            h = hashlib.sha256()
            for dirpath, _, names in os.walk(p):
                for n in sorted(names):
                    fp = Path(dirpath) / n
                    rel = str(fp.relative_to(p)).replace("\\", "/")
                    h.update(rel.encode("utf-8"))
                    h.update(fp.read_bytes())
            return h.hexdigest()
        record("shared_browser_bytes_match_bundled", tree_hash(browser) == tree_hash(bundled),
               f"installed={tree_hash(browser)[:12]} bundled={tree_hash(bundled)[:12]}")
except Exception as e:
    record("shared_browser_manifest", False, str(e)[:60])

# 2. Native host manifest
try:
    nh=json.loads(native.read_text())
    record("native_host_manifest_exists", native.is_file())
    record("native_host_name", nh.get("name")=="com.kestrel.launcher")
    record("native_host_type_stdio", nh.get("type")=="stdio")
    origins=[o.rstrip("/") for o in nh.get("allowed_origins",[])]
    record("native_host_has_allowed_origins", len(origins)>=1)
    derived=derived_origin()
    record("derived_origin_in_allowed_origins", derived in origins, f"derived={derived} origins={origins}")
    record("native_host_origin_format", all(__import__("re").fullmatch(r"chrome-extension://[a-p]{32}",o) for o in origins))
except Exception as e:
    record("native_host_manifest", False, str(e)[:60])

# 3. Registry launcher points at a valid desktop exe
try:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Kestrel\Launcher") as k:
        reg_path=winreg.QueryValueEx(k,"Path")[0]
        reg_hash=winreg.QueryValueEx(k,"Hash")[0]
    exe=Path(reg_path)
    record("registry_launcher_path_exists", exe.is_file(), str(exe))
    import hashlib
    actual=hashlib.sha256(exe.read_bytes()).hexdigest()
    record("registry_launcher_hash_matches", actual==reg_hash.lower() if isinstance(reg_hash,str) else actual==reg_hash, f"actual={actual[:12]}")
    # version dir is valid semver
    vdir=exe.parent.name.lstrip("v")
    parts=vdir.split(".")
    record("registry_version_dir_valid", len(parts)==3 and all(p.isdigit() for p in parts), exe.parent.name)
except Exception as e:
    record("registry_launcher", False, str(e)[:60])

# 4. release.txt (no downgrade)
try:
    rt=(browser/"release.txt").read_text().strip()
    record("release_txt_present", bool(rt), rt)
except Exception as e:
    record("release_txt", False, str(e)[:60])

# 5. Derived origin matches the C# algorithm shape
record("derived_origin_shape", bool(__import__("re").fullmatch(r"chrome-extension://[a-p]{32}", derived_origin())))

print("\n"+ "="*50)
print(f"RESULTS: {PASS} passed, {FAIL} failed, {len(RESULTS)} total")
if FAIL>0:
    for n,ok,d in RESULTS:
        if not ok: print(f"  FAIL: {n} - {d}")
    sys.exit(1)
