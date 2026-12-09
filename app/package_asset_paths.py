"""Conservative, package-scoped MJCF asset normalization.

Never mutate publisher files. Only normalize unambiguous parent-relative asset
references inside verified packages. The compiler receives a copy with no
parent traversal, never the unchecked original. Other resolution layouts remain
fail-closed until equivalence can be demonstrated.
"""
import hashlib, re, shutil, xml.etree.ElementTree as ET
from pathlib import Path

PATH_ATTRIBUTES={"file","meshdir","texturedir","assetdir","fileright","fileleft","fileup","filedown","filefront","fileback"}
FILE_ATTRIBUTES=PATH_ATTRIBUTES-{"meshdir","texturedir","assetdir"}
ASSET_TAGS={"mesh","skin","hfield","texture"}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def contained(root,p):
    return p.resolve().is_relative_to(root)
def unsafe(s):
    return Path(s).is_absolute() or ":" in s or "\\" in s or "\x00" in s

def verify_package(root,entry=None):
    root=Path(root).resolve()
    items=list(root.rglob("*"))
    if any(p.is_symlink() or (not p.is_file() and not p.is_dir()) for p in items):
        raise ValueError("Unsafe package file type or symbolic link")
    if sum(p.stat().st_size for p in items if p.is_file())>150_000_000:
        raise ValueError("Unsafe package or size exceeds limit")
    if not (root/"LICENSE").is_file():raise ValueError("Missing license")
    docs={}; pending=[]; complex_dirs=False; submodels=False
    for p in sorted(root.rglob("*.xml")):
        raw=p.read_text(encoding="utf-8")
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b",raw,re.I):raise ValueError("XML DTDs and entities are forbidden")
        tree=ET.ElementTree(ET.fromstring(raw));docs[p]=tree
        for n in tree.iter():
            if n.tag in {"plugin","extension"}:raise ValueError("External plugins forbidden")
            if n.tag=="include" and "dir" in n.attrib:raise ValueError("Explicit include directory forbidden")
            if n.tag=="model" and "file" in n.attrib:submodels=True
            if n.tag=="compiler":
                complex_dirs |= any(n.get(k,"").strip() not in ("",".") for k in ("meshdir","texturedir","assetdir")) or n.get("strippath","false").lower() not in ("false","0")
            for k,v in n.attrib.items():
                if k not in PATH_ATTRIBUTES:continue
                if unsafe(v):raise ValueError("Unsafe absolute or external asset reference")
                if ".." in Path(v).parts:
                    if k not in FILE_ATTRIBUTES or n.tag not in ASSET_TAGS:
                        raise ValueError("Unsupported parent-relative non-asset reference")
                    pending.append((p,n,k,v))
    if not pending:return {},[]
    if entry is None or Path(entry).resolve().parent!=root or complex_dirs or submodels:
        raise ValueError("Parent-relative assets with nested entry, compiler directories or attached models require explicit resolution support")
    changes={};records=[]
    for p,n,k,v in pending:
        # MuJoCo 3.3.7 checks the entry directory first, then the include
        # directory. Never probe a candidate outside the package.
        candidates=[]
        for directory in (root,p.parent):
            candidate=(directory/v).resolve()
            if contained(root,candidate) and candidate.is_file() and candidate not in candidates:
                candidates.append(candidate)
        if len(candidates)!=1:raise ValueError("Missing or ambiguous contained parent-relative asset")
        target=candidates[0]
        if target.suffix.lower() in (".xml",".mjcf",".mjb"):
            raise ValueError("Parent-relative asset cannot reference a model document")
        normalized=target.relative_to(root).as_posix()
        n.set(k,normalized)
        changes[p]=docs[p]
        records.append({"xml":p.relative_to(root).as_posix(),"attribute":k,"original":v,"resolved":normalized,"asset_sha256":sha(target)})
    return changes,records

def prepare_package(root,entry,destination):
    root=Path(root).resolve();entry=Path(entry).resolve()
    if not contained(root,entry) or not entry.is_file():raise ValueError("Invalid selected XML")
    changes,records=verify_package(root,entry)
    if not changes:return entry,{"normalized":False,"rewrites":[],"source_xml_sha256":sha(entry),"prepared_xml_sha256":sha(entry)}
    destination=Path(destination).resolve()
    if contained(root,destination):raise ValueError("Prepared package must be separate from immutable source")
    shutil.copytree(root,destination)
    for p,tree in changes.items():
        target=destination/p.relative_to(root)
        tree.write(target,encoding="utf-8")
    # Revalidate every prepared XML, now with no parent traversal allowed.
    verify_package(destination)
    prepared=destination/entry.relative_to(root)
    return prepared,{"normalized":True,"rewrites":records,"source_xml_sha256":sha(entry),"prepared_xml_sha256":sha(prepared),"xml_digests":[{"path":p.relative_to(root).as_posix(),"source_sha256":sha(p),"prepared_sha256":sha(destination/p.relative_to(root))} for p in sorted(changes)]}
