"""Execute the model actually chosen by the online agent, without a model fallback."""
import hashlib,json,os,sys,subprocess
from pathlib import Path
from scripts.focused_reference import run
from scripts.coordinated_control import plan_control
discovery=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
result=json.loads((discovery/"result.json").read_text());decision=result["decision"]
if not decision or decision["decision"]!="reuse":raise ValueError("AI did not select a compatible compiled reference; no substitute")
idx=result["loaded"].index(decision["id"]);folder=discovery/f"loaded-{idx}"
inventory=json.loads((folder/"inventory.json").read_text());root=folder/"checkout";xml=(root/decision["id"]).resolve()
if not xml.is_relative_to(root.resolve()) or not xml.is_file():raise ValueError("Invalid selected source path")
assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==inventory["revision"]
assert hashlib.sha256(xml.read_bytes()).hexdigest()==inventory["xml_sha256"]
source="https://github.com/google-deepmind/mujoco_menagerie/tree/"+inventory["revision"]+"/"+decision["id"].split("/")[0]
os.environ["DECLIC_SOURCE_URL"]=source
(out/"reuse-provenance.json").write_text(json.dumps({"decision":decision,"inventory":inventory,"verified_source_url":source},indent=2))
run(xml,out,control_planner=plan_control)
