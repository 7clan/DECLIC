"""Exact Run 77 regression: reference dependency closure and source action mapping."""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.behavior_reference_graph import reference_graph,repair_clusters,binding_delta,action_mapping
from app.behavioral_review import SourceProcess
from app.structural_scene3d import Graph,anchor_inventory

EXPECTED="902744896b4f0c1e9e4efff2fa70eaa9cf1ffa545a1c917091b526fb0d890d72"
def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest==EXPECTED,"Archive digest mismatch"
    with ZipFile(path) as z:
        contract=SourceProcess.model_validate(json.loads(z.read("original/source-process-with-equations.json")))
        reports=[]
        for i in range(1,4):
            stage=f"original-physical-candidate-{i}"
            raw=json.loads(z.read(stage+"-merged-raw.json"))
            graph=Graph.model_validate(json.loads(z.read(stage+"-reconciled-construction.json")))
            g=reference_graph(raw,[p.id for p in graph.parts],anchor_inventory(graph))
            groups=repair_clusters(g)
            fields={(e["owner"],e["field"],e["value"]) for e in g["unresolved"]}
            expected={("intake_flow_event","effect_params.transport_id","intake_flow"),("exhaust_flow_event","effect_params.transport_id","exhaust_flow")} if i<3 else {("intake_flow","params.waypoint_anchor_ids","chamber_center"),("exhaust_flow","params.waypoint_anchor_ids","chamber_center")}
            assert fields==expected,(i,fields)
            assert {c["params"].get("loop_group") for c in raw["constraints"] if c["id"] in ("piston_slide","rod_connection")}=={"engine_linkage"}
            actions=action_mapping(raw,contract,[2,3])
            assert {"intake_valve_event","exhaust_valve_event"}<={a["event_id"] for a in actions}
            reports.append({"stage":stage,"reference_graph":g,"clusters":groups,"physical_actions":actions,"explicit_loop_group":"engine_linkage"})
        delta=binding_delta(reports[1]["reference_graph"],reports[2]["reference_graph"])
        assert len(delta["introduced"])==2 and delta["resolved_count"]==2
        assert len(reports[2]["clusters"])==1
        assert {a["id"] for a in reports[2]["clusters"][0]["actors"]}>={"intake_flow","exhaust_flow","intake_flow_event","exhaust_flow_event"}
    return {"source_run":46890806670,"archive_sha256":digest,"candidates":reports,"patch_binding_delta":delta,
            "note":"Historical diagnosis only; explicit coupled groups existed, but no live runtime or video. No invented spatial coordinates or motion parameters."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2))
