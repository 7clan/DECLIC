"""Audit original archived rendered geometry and tracks, no AI or replay changes."""
import hashlib,json,sys
from pathlib import Path
from app.process_geometry import mesh_data,audit_scene,inspect_geometry
def load(p):return json.loads(p.read_text())
def main(root,out):
    root=Path(root);out=Path(out)
    track=load(root/"track.json");plan=load(root/"authored-plan.json");report=load(root/"motion-report.json")
    assert hashlib.sha256((root/"model.glb").read_bytes()).hexdigest()==report["source_model_sha256"]
    data=mesh_data(root/"model.glb",track)
    audit=audit_scene(data,track,plan);audit["source_run"]=report["source_run"];audit["source_model_sha256"]=report["source_model_sha256"]
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({"audit":audit,"geometry":inspect_geometry(data)},indent=2))
    print(json.dumps(audit),flush=True)
    assert audit["status"]=="rejected",audit
    assert any(p.get("surface_crossings") for p in audit["paths"]),"Expected actual surface crossing in archived failed visual"
if __name__=="__main__":main(*sys.argv[1:])
