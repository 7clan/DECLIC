"""Download only a selected official archive, or reuse its verified cached files."""
import json,os,re,sys,subprocess,hashlib,xml.etree.ElementTree as ET,shutil
from pathlib import Path
from app.package_model_discovery import lookup,cache,mm
from app.online_model_discovery import ALLOWED
from app.package_asset_paths import verify_package,prepare_package

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(dest,model_id):
    row=lookup(model_id);r=mm.get(row["model"]);c=cache()
    if row["license"] not in ALLOWED or not r.sha256 or not isinstance(r.download_size,int) or not 0<r.download_size<=150_000_000 or not 0<r.installed_size<=150_000_000:raise ValueError("Unapproved archive license or size")
    warm=c.is_cached(r)
    if os.getenv("DECLIC_REQUIRE_WARM_CACHE")=="1" and not warm:raise ValueError("Selected model not cached; download forbidden in warm test")
    root=r.path(c).resolve()
    if root!=c.model_path(r).resolve():raise ValueError("Unexpected model cache path")
    if c.verify(r):raise ValueError("Cached model file digest mismatch")
    xml=(root/r.entry(row["entry"]).file).resolve()
    if not xml.is_relative_to(root) or not xml.is_file():raise ValueError("Invalid selected XML")
    dest.mkdir(parents=True,exist_ok=True)
    original_xml=xml
    xml,asset_resolution=prepare_package(root,original_xml,dest/"prepared-package")
    (dest/"asset-resolution.json").write_text(json.dumps(asset_resolution,indent=2))
    shutil.copyfile(root/"LICENSE",dest/"LICENSE")
    if (root/"README.md").is_file():shutil.copyfile(root/"README.md",dest/"README.md")
    cmd=[sys.executable,"scripts/online_model_preview.py",str(xml),str(dest),mm.commit()]
    if os.getenv("DECLIC_ISOLATE_NATIVE")=="1" and os.getenv("DECLIC_LOADER_NETWORK_ISOLATED")!="1":
        cmd=["sudo","-n","unshare","--net","--","setpriv","--reuid",str(os.getuid()),"--regid",str(os.getgid()),"--init-groups","env","MUJOCO_GL="+os.getenv("MUJOCO_GL","osmesa"),*cmd]
    subprocess.run(cmd,check=True,timeout=120)
    inv=json.loads((dest/"inventory.json").read_text())
    receipt={"id":model_id,"model":r.name,"entry":row["entry"],"source_revision":mm.commit(),"model_oid":r.oid,"archive_sha256":r.sha256,"package_version":mm.__version__,"source_xml_sha256":sha(original_xml),"prepared_xml_sha256":sha(xml),"asset_normalization":asset_resolution,"license_sha256":sha(root/"LICENSE"),"cached_before_load":warm,"archive_bytes":r.download_size,"downloaded_archive":not warm,"cache_files_verified":True,"retrieval":"official Menagerie package; no Git or REST API","network_isolated":os.getenv("DECLIC_LOADER_NETWORK_ISOLATED")=="1","xml_path":str(xml)}
    (dest/"package-receipt.json").write_text(json.dumps(receipt,indent=2))
    inv["retrieval"]={k:v for k,v in receipt.items() if k!="xml_path"}
    if (dest/"README.md").is_file():inv["source_readme"]=(dest/"README.md").read_text(encoding="utf-8")[:9000]
    (dest/"inventory.json").write_text(json.dumps(inv,indent=2))
    print(json.dumps(inv["retrieval"]),flush=True)
if __name__=="__main__":main(Path(sys.argv[1]),sys.argv[2])
