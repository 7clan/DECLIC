"""Replay explicit physical relationships evidenced by archived generated plans.
Historical JSON is never rewritten. Corrections are labeled as compiler test
declarations, not newly generated AI plans or verified source motion.
"""
import argparse,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
from app.mechanism_compiler import compile_relationships,MechanismCompileError
EXPECTED={
 "71":"c23e394e9b60807ef01472e81699de83763e38941d4c07ed98f11298212828cf",
 "77":"902744896b4f0c1e9e4efff2fa70eaa9cf1ffa545a1c917091b526fb0d890d72",
 "79":"370747ded6cd085b09f9026dcf9498add42d8ee26d500bff3ceee827b62bfb30"}
def replay(paths):
    results=[]
    for run,path in zip(("71","77","79"),paths):
        blob=Path(path).read_bytes();actual=hashlib.sha256(blob).hexdigest()
        # Run 77's original replay already verifies its pinned digest. Use the
        # exact digest from that replay rather than guessing any new archive.
        if run=="77":
            from scripts.run77_reference_replay import EXPECTED as pinned
            assert actual==pinned
        else:assert actual==EXPECTED[run],(run,actual)
        with ZipFile(path) as z:
            read=lambda n:json.loads(z.read(n))
            prefix="original-physical-candidate-1"
            raw=read("original-physics-final.json" if run=="71" else prefix+"-merged-raw.json")
            # The initial archive hierarchy includes a moving follower parented
            # to the very link it constrains. Use the *actual later archived*
            # reparented assembly and measured frames for the compiler fixture.
            # This is not a successful replay of the unmodified initial plan.
            geometry_stage="original-physical-candidate-"+("3" if run=="71" else "2")
            geometry=read(geometry_stage+"-reconciled-construction.json")
            frames=read(geometry_stage+"-reparent-verification-rest-frames.json")
            parents={p["id"]:p["parent_id"] for p in geometry["parts"]}
            anchors=[{"id":a["id"],"component_id":p["id"],"local_point":a["local_point"]} for p in geometry["parts"] for a in p["named_anchors"]]
            inv={a["id"]:a for a in anchors}
            rotation=next(c for c in raw["constraints"] if c["type"]=="driven_rotation")
            guide=next(c for c in raw["constraints"] if c["type"]=="guided_translation")
            p=rotation["params"];q=guide["params"]
            # A fixture declaration explicitly uses archived source units.
            # In Run79, 720 is degrees (source contract says 4 half turns),
            # not the legacy runtime's implicit radians for normalized state.
            rs=[{"id":rotation["id"],"kind":"revolute_joint","component_id":rotation["target_component_id"],"axis_local":p["axis"],"angle_state_id":p["state_var_id"],
                 "angle_per_state_unit":p["ratio"],"angle_unit":"deg" if run=="79" else "rad","offset_rad":p.get("offset",0),"source_note":"Archived rotation declaration; Run79 unit explicit from archived 720-degree source windows."},
                {"id":guide["id"],"kind":"prismatic_slider","component_id":guide["target_component_id"],"guide_anchor_id":q["guide_origin"],"moving_anchor_id":q["target_anchor_id"],"axis":q["guide_axis"],"axis_space":q["guide_space"],"source_note":"Archived guide declaration."}]
            old_bridges=[c for c in raw["constraints"] if c["type"]=="two_anchor_connection"]
            owner=old_bridges[0]["target_component_id"]
            # 79 has one named local and one external anchor per authored
            # connection. The compiler gets those exact pairs, no name matching.
            if run=="79":
                joint_pairs=[]
                for c in old_bridges:
                    a,b=[c["params"][k] for k in ("anchor_a_id","anchor_b_id")]
                    assert (inv[a]["component_id"]==owner)!=(inv[b]["component_id"]==owner)
                    local,external=(a,b) if inv[a]["component_id"]==owner else (b,a)
                    joint_pairs.append((c["id"],local,external))
            elif run=="71":
                # Explicit replay fixture correspondence from the two named
                # rod bearings, archived guide driver and follower. The old
                # self-referential plan itself remains invalid.
                assert all(inv[old_bridges[0]["params"][k]]["component_id"]==owner for k in ("anchor_a_id","anchor_b_id"))
                joint_pairs=[("big_joint","big_end_bearing",q["driver_anchor_id"]),("small_joint","small_end_bearing",q["target_anchor_id"])]
            else:
                # Archived canonical body interfaces, not the AI's inconsistent
                # arbitrary bridge-local coordinates. Correspondence is explicit
                # in this replay fixture, not inferred from names in production.
                joint_pairs=[("big_joint","rod_big_end",old_bridges[0]["params"]["anchor_a_id"]),("small_joint","rod_small_end",old_bridges[0]["params"]["anchor_b_id"])]
            for i,local,external in joint_pairs:rs.append({"id":i,"kind":"rigid_link_joint","component_id":owner,"body_anchor_id":local,"other_anchor_id":external,"source_note":"Exact archived pair or explicitly bound replay fixture correspondence."})
            declaration={"state_variables":raw["state_variables"],"governing_equations":raw.get("derived_state_variables",[]),"relationships":rs}
            model,ir,report=compile_relationships(declaration,anchors,parents,frames)
            bridges=[c for c in ir["constraints"] if c["type"]=="two_anchor_connection"]
            assert len(bridges)==1 and len(ir["coupled_groups"])==1
            b=bridges[0]["params"]
            assert inv[b["anchor_a_id"]]["component_id"]!=owner and inv[b["anchor_b_id"]]["component_id"]!=owner
            assert {tuple(b["local_endpoint_a"]),tuple(b["local_endpoint_b"])}=={tuple(inv[x[1]]["local_point"]) for x in joint_pairs}
            assert not report["diagnostics"]["executable_physics_errors"] and not report["diagnostics"]["conflicting_channel_writers"]
            results.append({"run":run,"sha256":actual,"archived_joint_pairs":joint_pairs,"geometry_stage":geometry_stage,"initial_parent_hierarchy_preserved":False,"compiled_kinematic_subset":ir,"report":report,
                "limitations":"Kinematic subset only: not a full repaired lesson, no newly generated AI plan, no live samples. Flow, valves, source timing and actual geometry feasibility still need independent verification."})
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==actual
    return {"replays":results}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archives",nargs=3)
    print(json.dumps(replay(p.parse_args().archives),indent=2))
