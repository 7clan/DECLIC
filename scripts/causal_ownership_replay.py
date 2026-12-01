"""Replay the actual hash-verified run #24 archive using the committed detector."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from app.causal_diagnostics import summarize
from app.behavior_patch import ownership_repair_guidance

EXPECTED="3afa3e9d71c5eb7be465d468751f0a6288e0217e440140dc3c644291db0f8dfd"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Run 24 archive digest mismatch: "+digest)
    out={"source_run":46551312646,"artifact_id":15439714668,"archive_sha256":digest,"variants":{}}
    with ZipFile(path) as z:
        load=lambda name:json.loads(z.read(name))
        report=load("report.json")
        for name in ("original","refined"):
            stage=next(x["stage"] for x in reversed(report["physics_repair"][name]) if x.get("accepted"))
            b=load(name+"-physics-final.json")
            samples=load(stage+"-causal-samples.json")
            inf=load(stage+"-dependencies.json")
            frames=load(name+"-rest-frames.json")
            graph=load(stage+"-reconciled-construction.json")
            parents={p["id"]:p.get("parent_id") for p in graph["parts"]}
            old=load(name+"/causal-propagation.json")
            new=summarize(b,samples["frames"],inf["inferred_edges"],samples["probes"],dependency_inference=inf)
            flags=new["diagnostics"]
            assert old["sample_count"]==new["sample_count"]==81
            assert not old["diagnostics"]
            assert any(f["code"]=="blocked_by_ownership_inversion" for f in flags)
            assert {f["constraint_id"] for f in flags if f["code"]=="stationary_constrained_component"}=={"piston_motion","rod_connection"}
            out["variants"][name]={"selected_stage":stage,"old_diagnostics":old["diagnostics"],"new_diagnostics":flags,
                "sample_count":new["sample_count"],"anchor_excursion":new["anchor_excursion"],"component_excursion":new["component_excursion"],
                "ownership_repair_guidance":ownership_repair_guidance(b,inf,frames,parents)}
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    print(json.dumps(replay(parser.parse_args().archive),ensure_ascii=False,indent=2))
