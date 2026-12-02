"""Exact Run 71 selected original: preserve archive bytes, reject false zero bridge residual."""
import argparse, hashlib, json
from pathlib import Path
from zipfile import ZipFile
from app.physical_behavior import PhysicalBehaviorModel, compile_bound_behavior
from app.structural_scene3d import Graph

EXPECTED="c23e394e9b60807ef01472e81699de83763e38941d4c07ed98f11298212828cf"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Run 71 archive digest mismatch")
    with ZipFile(path) as z:
        raw=json.loads(z.read("original-physics-final.json"))
        graph=Graph.model_validate(json.loads(z.read("original/reconciled-construction.json")))
    model=PhysicalBehaviorModel.model_validate(raw)
    before=model.model_dump(mode="json")
    geometry=graph.model_dump(mode="json")
    try:
        compile_bound_behavior(model,graph)
    except ValueError as exc:
        details=json.loads(str(exc).split(": ",1)[1])
    else:raise AssertionError("Run 71's self-referential rigid bridge unexpectedly compiled")
    failures=[x for x in details["unresolved_bindings"] if x.get("code")=="self_referential_bridge_endpoints"]
    failure=next(x for x in failures if x["owner"]=="rod_connection")
    assert failure["value"]==["small_end_bearing","big_end_bearing"]
    assert failure["actual_component_ids"]==["connecting_rod","connecting_rod"]
    assert {"crank_pin_anchor","piston_wrist_pin"}<=set(failure["allowed_ids"])
    assert model.model_dump(mode="json")==before and graph.model_dump(mode="json")==geometry
    return {"source_run":46882035984,"archive_sha256":digest,"compiled":False,
            "diagnostics":failures,"behavior_unchanged":True,"geometry_unchanged":True,
            "note":"Exact archive regression; no repair or simulation performed."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2))
