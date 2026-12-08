"""Bounded checkout of a selected immutable curated model; compile, inventory,
and render a native preview. No arbitrary third-party source code execution."""
import json,os,re,subprocess,sys,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
dest=Path(sys.argv[1]).resolve();revision=sys.argv[2];xml=sys.argv[3]
if not re.fullmatch(r"[0-9a-f]{40}",revision) or not re.fullmatch(r"[A-Za-z0-9_/-]+\.xml",xml) or ".." in xml.split("/") or "/" not in xml:raise ValueError("Invalid model identity")
root=dest/"checkout";root.mkdir()
def git(*args):subprocess.run(["git","-C",str(root),*args],check=True,timeout=90)
git("init");git("remote","add","origin","https://github.com/google-deepmind/mujoco_menagerie.git")
git("sparse-checkout","init","--cone");git("sparse-checkout","set",xml.split("/")[0]);git("fetch","--depth=1","--filter=blob:none","origin",revision);git("checkout","--detach","FETCH_HEAD")
actual=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
if actual!=revision:raise ValueError("Revision mismatch")
package=root/xml.split("/")[0]
files=[p for p in package.rglob("*") if p.is_file()]
if any(p.is_symlink() for p in package.rglob("*")) or sum(p.stat().st_size for p in files)>150_000_000:raise ValueError("Package exceeds safe bounds")
for p in package.rglob("*.xml"):
    raw=p.read_text()
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b",raw,re.I):raise ValueError("XML DTDs and entity declarations are not supported")
    for node in ET.fromstring(raw).iter():
        if node.tag in {"plugin","extension"}:raise ValueError("External plugin not supported")
        for k,v in node.attrib.items():
            if k in {"file","meshdir","texturedir","assetdir"} and (Path(v).is_absolute() or ".." in Path(v).parts or ":" in v or "\\" in v):raise ValueError("External path not supported")
if not (package/"LICENSE").is_file():raise ValueError("Missing model license")
(dest/"LICENSE").write_bytes((package/"LICENSE").read_bytes())
# Run native compilation separately from the network download. CI uses isolated
# network namespace and the existing unprivileged runner identity.
cmd=[sys.executable,"scripts/online_model_preview.py",str(root/xml),str(dest),revision]
if os.environ.get("DECLIC_ISOLATE_NATIVE")=="1":
    cmd=["sudo","-n","unshare","--net","--","setpriv","--reuid",str(os.getuid()),"--regid",str(os.getgid()),"--init-groups","env","MUJOCO_GL="+os.environ.get("MUJOCO_GL","osmesa"),*cmd]
subprocess.run(cmd,check=True,timeout=90)
