"""Exact Run 84 archive regression plus explicitly corrected kinematic fixture.
The raw historical declarations must remain invalid under the separated
schema. This script is not automatic recovery, new AI output, or a video.
"""
import argparse,copy,hashlib,json,math
from pathlib import Path
from zipfile import ZipFile
from pydantic import ValidationError
from app.mechanism_compiler import MechanismGraph,compile_relationships

EXPECTED="b570a12dc3026d3154a56df8c6cc365fcc8e3e58ebe1f6e180181bcc2d2e97c7"

def replay(path):
    path=Path(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        original=read("original-physics-planner-declaration-raw.json")
        repaired=read("original-physics-planner-declaration-repair-raw.json")
        geometry=read("original/original-construction.json")
        frames=read("original-rest-frames.json")
        contract=read("original/source-process-with-equations.json")
        parents={p["id"]:p["parent_id"] for p in geometry["parts"]}
        anchors=[{"id":a["id"],"component_id":p["id"],"local_point":a["local_point"]} for p in geometry["parts"] for a in p["named_anchors"]]
        inventory={a["id"]:a for a in anchors}
        rejection=[]
        for label,old in (("initial",original),("repaired",repaired)):
            by_id={r["id"]:r for r in old["relationships"]}
            for ident in ("wrist_pin_joint","crank_pin_joint"):
                actor=by_id[ident]
                assert actor["kind"]=="revolute_joint" and actor["angle_state_id"]=="crank_angle"
                assert inventory[actor["pivot_anchor_id"]]["component_id"]=="connecting_rod"
            try:MechanismGraph.model_validate(old)
            except ValidationError as e:rejection.append({"declaration":label,"new_schema_rejects_legacy_actuation":True,"errors":e.errors(include_url=False,include_context=False,include_input=False)})
            else:raise AssertionError("Legacy passive pin incorrectly accepted as motor")
        old={r["id"]:r for r in repaired["relationships"]}
        bad=old["connecting_rod_link"]
        assert inventory[bad["body_anchor_id"]]["component_id"]==inventory[bad["other_anchor_id"]]["component_id"]=="connecting_rod"
        assert [s["phase_window"] for s in contract["stages"]]==[[0,.25],[.25,.5],[.5,.75],[.75,1]]
        # Explicit test correspondence from archived part/anchor inventory
        # and source stages, not production name-matching or auto-repair.
        corrected=copy.deepcopy(repaired)
        corrected["passive_rigid_body_ids"]=["connecting_rod"]
        corrected["clock_mode"]="normalized_domain"
        corrected["state_variables"]=[{**repaired["state_variables"][0],"domain":[0,4*math.pi],"cyclic":False}]
        # Archived sinusoidal piston/valve equations were unsupported by PDF
        # measurements and are not used to drive the corrected kinematics.
        corrected["governing_equations"]=[]
        rotation={**old["crank_main_bearing"],"kind":"rotary_actuator","offset_rad":math.pi/2,
                  "source_note":"Four strokes imply two crank revolutions; +pi/2 is fixture TDC alignment for archived XY geometry."}
        pins=[]
        for ident,external in (("wrist_pin_joint","wrist_pin_anchor"),("crank_pin_joint","crank_pin_anchor")):
            local=old[ident]["pivot_anchor_id"]
            assert inventory[local]["component_id"]!=inventory[external]["component_id"]
            pins.append({"id":ident,"kind":"revolute_joint","anchor_a_id":local,"anchor_b_id":external,
                "axis_world":[0,0,1],"source_note":"Explicit archive fixture binding of named physical pin; planar source depiction."})
        lift=[]
        for name,stage in (("intake",0),("exhaust",3)):
            sid=name+"_valve_slider";slider=old[sid]
            # Source provides ordering/windows, not valve lift or exact cam
            # timing. 0.1 scene units is an explicitly illustrative fixture
            # displacement; the unchanged archived rest offset is measured.
            lift.append(slider)
            lift.append({"id":name+"_lift","component_id":slider["component_id"],"kind":"linear_actuator",
                "slider_id":sid,"inputs":["crank_angle"],"reference":"assembled_rest",
                "expression":f"-0.1*sin(pi*min(1,max(0,(crank_angle-{stage}*pi)/pi)))**2",
                "source_note":"Illustrative continuous lift in archived stage window; amplitude and detailed cam profile not quantified by PDF."})
        corrected["relationships"]=[rotation,old["piston_bore_slider"],*pins,*lift]
        # Exclude fluid transport and spark from this narrowly scoped
        # kinematic test; do not certify or erase them in a live lesson.
        model,ir,report=compile_relationships(corrected,anchors,parents,frames)
        assert not report["diagnostics"]["executable_physics_errors"] and not report["diagnostics"]["conflicting_channel_writers"]
        assert len(ir["coupled_groups"])==1
        assert len([c for c in ir["constraints"] if c["type"]=="driven_rotation"])==1
        assert len([c for c in ir["constraints"] if c["type"]=="two_anchor_connection"])==1
        assert len([c for c in ir["constraints"] if c["type"]=="fixed_distance"])==2
        assert len([c for c in ir["constraints"] if c["type"]=="guided_translation" and c["params"]["mode"]=="direct_state"])==2
        out={"archive_sha256":EXPECTED,"original_declaration_rejections":rejection,"declaration":corrected,"ir":ir,"report":report,
             "frames":frames,"parents":parents,"original_archive_unchanged":True,
             "fixture_decisions":["Explicitly replace invalid driven rod pins by two passive cross-body joints.",
             "Use archived anchor coordinates and measured frames; no mesh or parent edits.",
             "Use unwrapped 0..4pi state domain and pi/2 TDC alignment for four source stages.",
             "Illustrative 0.1 scene-unit valve lift, not measured from PDF; preserve measured closed rest offsets.",
             "Omit unused unsupported equations, invalid self-link, transport and spark from this kinematic subset; not a full lesson.",
             "The rest crank pin extends beyond the archived crankshaft mesh bounds; joint closure alone cannot verify visual geometry."]}
    assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive")
    print(json.dumps(replay(p.parse_args().archive),indent=2))
