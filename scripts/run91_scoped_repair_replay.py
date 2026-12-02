"""Pinned Run91 exact archive normalization, scoped repair and source timing.
Analytically reconstructed kinematic subset is explicitly test-only.
"""
import argparse,copy,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from app.structural_scene3d import Graph,anchor_inventory
from app.mechanism_compiler import compile_mechanism,MechanismGraph
from app.mechanism_repair import normalize_declaration,full_audit,repair_scope,repair_transaction,apply_scoped_repair,digest
from app.spatial_interfaces import matrix,point

EXPECTED="f1ab0c976efe73ba0b2356e0ea7eedf882278c8deac22debbfa4dc42b1460594"
def replay(path):
    path=Path(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        graph=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json");source=read("original/source-process-with-equations.json")
        rows=[]
        for name in ("original-physics-planner-declaration-raw.json","original-physics-planner-declaration-repair-raw.json"):
            raw=read(name);before=full_audit(raw,graph,frames,source)
            normalized,norm=normalize_declaration(raw,graph,frames,source)
            after=full_audit(normalized,graph,frames,source)
            assert {e["relationship_id"] for e in norm["edits"]}=={"spark_event","piston_actuator"},norm
            assert not any(r["code"]=="independent_linked_follower_actuation" for r in after["findings"])
            assert not any(r["code"]=="schema_error" and "spark_event" in r["relationship_ids"] for r in after["findings"])
            gaps={r["relationship_ids"][0]:r["evidence"]["gap"] for r in after["findings"] if r["code"]=="rest_joint_gap"}
            assert abs(gaps["crank_pin_joint"]-math.hypot(.3,.5))<1e-10 and abs(gaps["wrist_pin_joint"]-.35)<1e-10
            assert any(r["code"]=="source_missing_relationship" and r["evidence"]["component_id"]=="fuel_air_mixture" for r in after["findings"])
            rows.append({"archive_path":name,"before":before,"normalization":norm,"after":after})
        assert {"intake_valve_actuator","exhaust_valve_actuator"}<={i for r in after["findings"] if r["code"]=="source_stage_window_leak" for i in r["relationship_ids"]}
        scope=repair_scope(normalized,after,graph)
        replacement=[]
        for name,lo in (("intake_valve_actuator",0),("exhaust_valve_actuator",.75)):
            r=copy.deepcopy(next(x for x in normalized["relationships"] if x["id"]==name))
            r["expression"]=f"0.1*sin(pi*min(1,max(0,(cycle_progress-{lo})/0.25)))**2"
            replacement.append(r)
        # Ignition timing is tied to the explicit source power-stage window.
        spark=copy.deepcopy(next(r for r in normalized["relationships"] if r["id"]=="spark_event"))
        spark["active_intervals"]=[[.5,.55]]
        replacement.append(spark)
        patch={"relationship_replacements":replacement}
        repaired,receipt=apply_scoped_repair(normalized,patch,scope)
        after_repair=full_audit(repaired,graph,frames,source)
        assert not any(x["code"]=="source_stage_window_leak" for x in after_repair["findings"]),after_repair
        assert digest(normalized)==receipt["before_sha256"]
        # This separate negative test proves atomic rollback on a collateral
        # edit, even when the other replacements are valid.
        bad=copy.deepcopy(patch);bad["relationship_replacements"].append({"id":"crank_joint","kind":"pin_joint","anchor_a_id":"rotation_axis","anchor_b_id":"crank_bearing_anchor","source_note":"Unauthorized edit"})
        rolled,_,rollback=repair_transaction(normalized,bad,scope,graph,frames,source,after)
        assert not rollback["committed"] and rolled==normalized
        # Explicit test-only alignment using archived anchors, not a live AI
        # repair. Preserve both pin identities, original link lengths, and
        # measured rest offsets of valves. Full source coverage is not claimed.
        fixed=copy.deepcopy(repaired)
        fixed["relationships"]=[r for r in fixed["relationships"] if r["kind"] not in ("transport_path","deformation_field")]
        rotate=next(r for r in fixed["relationships"] if r["kind"]=="rotary_actuator")
        rotate["angle_per_state_unit"]=4*math.pi;rotate["offset_rad"]=math.pi/2
        g=graph.model_dump(mode="json");parts={p["id"]:p for p in g["parts"]}
        fm={f["id"]:copy.deepcopy(f) for f in frames}
        inv={a["id"]:a for a in anchor_inventory(graph)}
        crank=matrix(fm["crankshaft"]);p=point(crank,[0,.3,0])
        rod=np.eye(4);rod[:3,3]=np.asarray(p)-np.asarray(inv["rod_bottom_anchor"]["local_point"])
        wrist=point(rod,inv["rod_top_anchor"]["local_point"])
        piston=np.eye(4);piston[:3,3]=np.asarray(wrist)-np.asarray(inv["wrist_pin_anchor"]["local_point"])
        for owner,m in (("connecting_rod",rod),("piston",piston)):
            parts[owner]["local_offset"]=m[:3,3].tolist();parts[owner]["attachment"]=None
            fm[owner]["matrix_world"]=m.flatten(order="F").tolist()
        # Rotation offset means phase zero differs from archived crank pose.
        # This intentionally reconstructed fixture is audited at runtime.
        fg=Graph.model_validate(g);ff=list(fm.values())
        _,ir,report=compile_mechanism(MechanismGraph.model_validate(fixed),fg,ff)
        assert len(ir["coupled_groups"])==1 and report["passive_rigid_body_ids"]==["connecting_rod"]
        return {"archive_sha256":EXPECTED,"exact_candidates":rows,"scoped_repair":receipt,"rollback":rollback,"after_scoped_repair":after_repair,
                "declaration":fixed,"ir":ir,"report":report,"frames":ff,"parents":{p.id:p.parent_id for p in fg.parts},
                "limitations":"Explicit analytic fixture: 720-degree drive and TDC offset supplied for test, reconstructed rod/piston positions, illustrative 0.1-unit lift. Missing source transport/deformation/camshaft remain unverified; not automatic geometry repair or full lesson."}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");print(json.dumps(replay(p.parse_args().archive),indent=2))
