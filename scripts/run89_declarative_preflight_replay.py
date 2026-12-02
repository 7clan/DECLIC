"""Pinned exact Run89 declarations and explicitly corrected analytic fixture."""
import argparse,copy,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from app.mechanism_compiler import MechanismGraph,audit_mechanism_declaration,compile_mechanism
from app.structural_scene3d import Graph,anchor_inventory
from app.spatial_interfaces import matrix,point,reconcile

EXPECTED="4a80a3f1c866d318dca6acb9966e4cdd8a08673af5012e267f62b2ecbcb7b2b1"

def replay(path):
    path=Path(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        graph=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json")
        initial=read("original-physics-planner-declaration-raw.json")
        repaired=read("original-physics-planner-declaration-repair-raw.json")
        reports=[]
        for label,d in (("initial",initial),("repaired",repaired)):
            before=copy.deepcopy(d);audit=audit_mechanism_declaration(d,graph,frames)
            assert d==before
            codes={x["code"] for x in audit["findings"]}
            assert {"component_waypoint_reference","independent_linked_follower_actuation","parallel_planar_driver_guide","rest_joint_gap","stage_rest_mismatch","coupled_hierarchy_conflict","lowering_error"}<=codes,(label,codes)
            gaps={x["relationship_ids"][0]:x["evidence"]["gap"] for x in audit["findings"] if x["code"]=="rest_joint_gap"}
            assert abs(gaps["crank_pin_joint"]-.75)<1e-10 and abs(gaps["wrist_pin_joint"]-.25)<1e-10
            assert {x["relationship_ids"][0] for x in audit["findings"] if x["code"]=="component_waypoint_reference"}=={"intake_flow","exhaust_flow"}
            assert {x["relationship_ids"][0] for x in audit["findings"] if x["code"]=="stage_rest_mismatch"}=={"intake_valve_motion","exhaust_valve_motion"}
            reports.append({"candidate":label,"audit":audit})
        # Explicit test-only rest-pose reconstruction from archived anchors.
        corrected=copy.deepcopy(repaired)
        corrected["state_variables"][0].update(domain=[0,4*math.pi],cyclic=False)
        corrected["clock_mode"]="normalized_domain"
        corrected["relationships"]=[r for r in corrected["relationships"] if r["id"]!="piston_linear_actuator"]
        g=graph.model_dump(mode="json");parts={p["id"]:p for p in g["parts"]}
        fm={f["id"]:copy.deepcopy(f) for f in frames};inv={a["id"]:a for a in anchor_inventory(graph)}
        crank=matrix(fm["crankshaft"]);crank[:3,:3]=np.array([[0,-1,0],[1,0,0],[0,0,1]])
        pin=np.asarray(point(crank,inv["crank_pin_anchor"]["local_point"]))
        rod=np.eye(4);rod[:3,3]=pin-np.asarray(inv["rod_big_end"]["local_point"])
        wrist=np.asarray(point(rod,inv["rod_small_end"]["local_point"]))
        piston=np.eye(4);piston[:3,3]=wrist-np.asarray(inv["wrist_pin_anchor"]["local_point"])
        for owner,m,angle in (("crankshaft",crank,math.pi/2),("connecting_rod",rod,0.),("piston",piston,0.)):
            local=np.linalg.inv(matrix(fm["engine_block"]))@m
            parts[owner].update(parent_id="engine_block",attachment=None,local_offset=local[:3,3].tolist(),rotation=[0.,0.,angle])
            fm[owner]["matrix_world"]=m.flatten(order="F").tolist()
        fixed_graph=Graph.model_validate(g);fixed_frames=list(fm.values())
        corrected.setdefault("proposed_spatial_interfaces",{}).setdefault("new_anchors",[]).append({"id":"fixture_chamber_waypoint","component_id":"combustion_chamber_pivot","local_point":[0,0,0],"functional_role":"Explicit illustrative chamber-center waypoint","justification":"Archived helper origin explicitly selected for test transport."})
        for r in corrected["relationships"]:
            if r["kind"]=="revolute_joint":r["axis_world"]=[0,0,1]
            elif r["kind"]=="rotary_actuator":r["axis_local"]=[0,0,1];r["offset_rad"]=0.
            elif r["id"]=="piston_slider":r["moving_anchor_id"]="wrist_pin_anchor"
            elif r["kind"]=="transport_path":r["waypoint_anchor_ids"]=["fixture_chamber_waypoint" if x=="combustion_chamber_pivot" else x for x in r["waypoint_anchor_ids"]]
            elif r["kind"]=="continuous_stage_motion":
                target=r["component_id"];parent=parts[target]["parent_id"];m=np.linalg.inv(matrix(fm[parent]))@matrix(fm[target])
                rest=float(m[1,3]);delta=r["active_value"]-r["rest_value"];r.update(rest_value=rest,active_value=rest+delta)
        d=MechanismGraph.model_validate(corrected)
        audit=audit_mechanism_declaration(d,fixed_graph,fixed_frames)
        assert audit["error_count"]==0 and audit["review_count"]==0,audit
        proposal,ir,report=compile_mechanism(d,fixed_graph,fixed_frames)
        _,canonical,recon=reconcile(fixed_graph,proposal,fixed_frames)
        assert not recon["canonical_anchor_resolution"]["requires_review"] and recon["unapplied"]==0,recon
        assert len(ir["coupled_groups"])==1
        assert report["passive_rigid_body_ids"]==["connecting_rod"]
        assert len([r for r in ir["constraints"] if r["type"]=="directed_transport"])==2
        out={"archive_sha256":EXPECTED,"original_candidates":reports,"corrected_preflight":audit,"declaration":corrected,"ir":ir,"report":report,
             "frames":fixed_frames,"parents":{p.id:p.parent_id for p in fixed_graph.parts},"original_archive_unchanged":True,
             "fixture_decisions":["Analytic fixture rest-pose reconstruction: crank aligned at TDC, rod/piston moved to close measured endpoints and share stable parent. No mesh dimension changes; not renderer-measured geometry.",
             "Explicit source-supported 4*pi cycle, fixture planar axis and no independent piston drive.",
             "Existing chamber helper origin explicitly named as illustrative transport waypoint; not fluid dynamics.",
             "Archived illustrative 0.1-unit valve lift relative to measured closed position; direction and amplitude not measured from PDF.",
             "Not an unmodified AI declaration or proof of live lesson quality."]}
    assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive")
    print(json.dumps(replay(p.parse_args().archive),indent=2))
