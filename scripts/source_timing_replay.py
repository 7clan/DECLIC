"""Replay exact run 30 evidence and compare archived source extractions.
No new AI generation; numeric disagreement is not a scientific truth oracle.
"""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,audit_source_contract,compare_source_contracts,evaluate_process
from app.physical_behavior import PhysicalBehaviorModel,behavior_diagnostics

DIGESTS={"30":"bb20253cb573f6ea2e8364a3447d6bb26b2e4f1e4bb3e2cfd2d17f1499ec0f9b","29":"b1995bc10840e42e01ec013e94c10caa70d20735a264b320bf919cc3fc07f332"}
def replay(run30,run29):
    for tag,path in (("30",run30),("29",run29)):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=DIGESTS[tag]:raise ValueError("Archive digest mismatch: "+tag)
    with ZipFile(run29) as previous,ZipFile(run30) as z:
        load=lambda name:json.loads(z.read(name))
        old=SourceProcess.model_validate(json.loads(previous.read("source-process.json")))
        contract=SourceProcess.model_validate(load("source-process.json"))
        report=load("report.json");prior_report=json.loads(previous.read("report.json"))
        assert report["source_sha256"]==prior_report["source_sha256"]
        disagreement=compare_source_contracts(contract,old,[2,3])
        assert len(disagreement)==1
        out={"source_run":46559648168,"comparison_run":46557980299,"archive_sha256":DIGESTS,"same_source_sha256":report["source_sha256"],
             "source_contract_audit":audit_source_contract(contract,[2,3]),"independent_extraction_disagreement":disagreement,"variants":{},
             "note":"Exact archived samples and declarations. Historical source comparison detects inconsistency, not proof of correct total. No new rendering."}
        for name in ("original","refined"):
            stage=next(x["stage"] for x in reversed(report["physics_repair"][name]) if x.get("accepted"))
            data=load(name+"-physics-final.json");samples=load(stage+"-causal-samples.json")
            graph=load(name+"/reconciled-construction.json")
            parents={p["id"]:p["parent_id"] for p in graph["parts"]}
            d=behavior_diagnostics(PhysicalBehaviorModel.model_validate(data),parents,parents)
            flags=d["event_coordinate_diagnostics"]
            assert len(flags)==3
            old_coverage=load(name+"/source-process-coverage.json")
            coverage=evaluate_process(contract,data,samples["frames"],load(name+"/causal-propagation.json"),[2,3])
            weak=[r for r in coverage["checks"] if r.get("code")=="negligible_stage_motion"]
            assert len(samples["frames"])==81 and {r["requirement_id"] for r in weak}>={"piston_upward","piston_expansion"}
            # Counterfactual schedule only: explicitly interpreting the old
            # numbers as progress, not a new AI solution or rendered effect.
            timing={e["id"]:{"legacy_active_samples":sum(f["events"][e["id"]]["active"] for f in samples["frames"]),
                             "test_only_progress_active_samples":sum(any(a<=f["progress"]<=b for a,b in e["active_intervals"]) for f in samples["frames"])} for e in data["events"]}
            out["variants"][name]={"sample_count":len(samples["frames"]),"event_coordinate_diagnostics":flags,"event_timing_counterfactual":timing,
                                 "old_coverage":old_coverage,"new_coverage":coverage}
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run30",type=Path);p.add_argument("run29",type=Path);args=p.parse_args()
    print(json.dumps(replay(args.run30,args.run29),indent=2,ensure_ascii=False))
