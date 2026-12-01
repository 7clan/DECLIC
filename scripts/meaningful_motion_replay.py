"""Replay the exact archived run #26 motion evidence; no AI calls."""
import argparse,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
from app.causal_diagnostics import summarize
from app.behavioral_review import SourceProcess,evaluate_process
EXPECTED="988e01550a0c39a354ed9de76882e3ab7d8e37460f1671a8eb437ba5088a2674"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Archive digest mismatch")
    out={"source_run":46554102209,"archive_sha256":digest,"variants":{}}
    # This manual historical contract is only for the archived regression.
    # Source page 2 figure shows the four successive crank/piston strokes;
    # 720 degrees is inferred from two complete turns in four strokes.
    req=lambda i,c,m,**kw:{"id":i,"component_id":c,"metric":m,"expected":"Source figure: four-stroke cycle","source_page":2,"source_location":"Four-stroke cycle figure (intake, compression, power, exhaust)","source_basis":"inferred_from_source",**kw}
    contract=SourceProcess.model_validate({"kind":"staged","global_requirements":[req("full_cycle","crankshaft","rotation_travel_rad",minimum_rotation_rad=4*math.pi)],
        "stages":[{"id":s,"title":s,"source_page":2,"source_location":"Four-stroke cycle figure","phase_window":[i/4,(i+1)/4],"mapping_basis":"Equal normalized chapter windows for historical lesson; not real timing.","requirements":[req(s+"_motion","piston","position_excursion")]} for i,s in enumerate(("intake","compression","power","exhaust"))],
        "limitations":["Manually transcribed minimal regression requirements; not a full independent scientific review of the source."]})
    with ZipFile(path) as z:
        load=lambda name:json.loads(z.read(name))
        report=load("report.json")
        for name in ("original","refined"):
            stage=next(x["stage"] for x in reversed(report["physics_repair"][name]) if x.get("accepted"))
            data=load(name+"-physics-final.json")
            raw=load(stage+"-causal-samples.json");inf=load(stage+"-dependencies.json")
            new=summarize(data,raw["frames"],inf["inferred_edges"],raw["probes"],dependency_inference=inf)
            coverage=evaluate_process(contract,data,raw["frames"],new,[2,3])
            codes={x["code"] for x in new["diagnostics"]}
            assert new["sample_count"]==81
            assert {"negligible_motion_propagation","low_guide_axis_projection"}<=codes
            assert coverage["behavioral_status"]=="incorrect"
            assert coverage["checks"][0]["status"]=="contradicted"
            out["variants"][name]={"meaningful_motion":new["meaningful_motion"],"diagnostics":new["diagnostics"],"source_process_coverage":coverage}
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2,ensure_ascii=False))
