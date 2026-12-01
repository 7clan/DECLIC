"""Exact Run 40 semantic and interface diagnostics, no AI or rendering."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,semantic_mechanism_checks
from app.structural_scene3d import Blueprint,Graph,functional_interface_audit

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="5151afcfa5afc49db3b343f93eadbad2e4df74b88eda965dda5104bd54c30834"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        contract=SourceProcess.model_validate(load("source-process-selected.json"))
        plan=Blueprint.model_validate(load("blueprint.json"))
        graph=Graph.model_validate(load("original/reconciled-construction.json"))
        data=load("original-physics-final.json")
        # Selected original candidate in archived run is candidate 1.
        frames=load("original-physical-candidate-1-causal-samples.json")["frames"]
        semantic=semantic_mechanism_checks(contract,data,frames,list(range(1,16)),legacy_inference=True)
        interfaces=functional_interface_audit(plan,graph,load("original-rest-frames.json"))
        assert any("missing_required_behavior_primitive" in r["diagnostics"] for r in semantic)
        assert interfaces["gap_review_count"]>0
        labels=load("original/diagnostics.json")[0]["visual_inspection"]
        assert labels["label_count"]==0
        return {"source_run":46616451960,"archive_sha256":digest,"semantic_mechanism_checks":semantic,"functional_interface_audit":interfaces,
                "historical_label_diagnostics":labels,"fallback_eligible_physical_ids":[p.id for p in graph.parts if p.id in {c.id for c in plan.components if c.kind=="physical"} and not p.label],
                "note":"Exact archived data; legacy action inference and AABB checks are advisory. New label placement is covered separately by JS tests; no new rendering or AI."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
