"""Run fresh physics on the AI-selected, verified cached package entry."""
import hashlib,json,os,sys
from pathlib import Path
from app.package_model_discovery import lookup,cache,mm
from scripts.focused_reference import run
from scripts.coordinated_control import plan_control
discovery=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
result=json.loads((discovery/"result.json").read_text());decision=result["decision"]
if not decision or decision["decision"]!="reuse":raise ValueError("AI did not select a compatible compiled reference; no substitute")
idx=result["loaded"].index(decision["id"]);folder=discovery/f"loaded-{idx}"
inv=json.loads((folder/"inventory.json").read_text());receipt=json.loads((folder/"package-receipt.json").read_text())
row=lookup(decision["id"]);r=mm.get(row["model"]);c=cache();xml=Path(receipt["xml_path"]).resolve()
assert c.is_cached(r) and not c.verify(r)
assert xml==(c.model_path(r)/r.entry(row["entry"]).file).resolve()
assert r.oid==receipt["model_oid"] and mm.commit()==inv["revision"]
assert hashlib.sha256(xml.read_bytes()).hexdigest()==inv["xml_sha256"]==receipt["source_xml_sha256"]
os.environ["DECLIC_SOURCE_URL"]="https://github.com/google-deepmind/mujoco_menagerie/tree/"+mm.commit()+"/"+r.name
(out/"reuse-provenance.json").write_text(json.dumps({"decision":decision,"inventory":inv,"receipt":receipt,"verified_source_url":os.environ["DECLIC_SOURCE_URL"]},indent=2))
run(xml,out,control_planner=plan_control)
