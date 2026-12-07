"""Controlled two-link joint geometry and sampled closed-chain constraints, not PDF inference."""
import json,math
from pathlib import Path
from app.structural_scene3d import Blueprint,Graph
from app.physical_behavior import PhysicalBehaviorModel
from app.library_structural import compile_lesson
from app.assembly_safety import solve_two_link_joint
from app.library_code_motion import synchronized_motion_keyframes
OUT=Path("integrated-construction-proof")
a=[-1.5,0,0];b0=[1.5,0,0];length_a=2.2;length_b=1.8
def joint(b):
    r=solve_two_link_joint(a,b,length_a,length_b,[0,0,1]);assert r["joint"] is not None;return r["joint"]
j0=joint(b0)
names={"base":"Fixed pivot","slider":"Moving pivot","joint":"Middle joint","link_a":"First rigid link","link_b":"Second rigid link"}
pos={"base":a,"slider":b0,"joint":j0,"link_a":a,"link_b":j0}
plan=Blueprint.model_validate({"systems":[{"id":"s","name":"Two-link linkage","function":"Controlled moving endpoint and two fixed link lengths","parent_system_id":None}],"components":[{"id":k,"name":v,"function":"Explicit controlled rigid assembly","system_id":"s","source_basis":"Hand-authored geometric constraint benchmark"} for k,v in names.items()],"missing_if_omitted_critique":["Both rigid links remain joined at the middle joint as the endpoint moves."]})
parts=[]
for k in names:
    p={"id":k,"parent_id":None,"local_offset":pos[k],"label":names[k]}
    if k in ("base","slider","joint"):
        p["shapes"]=[{"kind":"sphere","radius":.25,"color":"#d8a24d" if k=="joint" else "#54788c"}];p["named_anchors"]=[{"id":k+"_anchor","local_point":[0,0,0]}]
    else:
        length=length_a if k=="link_a" else length_b
        p["shapes"]=[{"kind":"box","size":[.32,length,.32],"offset":[0,length/2,0],"color":"#477eab" if k=="link_a" else "#b87943"}]
    parts.append(p)
parts.append({"id":"midpoint_guide","helper":True,"parent_id":None,"local_offset":[0,0,0],"named_anchors":[{"id":"midpoint_anchor","local_point":[0,0,0]}]})
graph=Graph.model_validate({"parts":parts,"steps":[{"title":"Rigid two-link closure","narration":"Controlled geometric motion; explicit length constraints, not inferred dynamics."}]})
tracks={"slider":[],"joint":[]};expected=[]
for i in range(81):
    b=[1.5+.6*math.sin(math.pi*i/80),0,0];j=joint(b)
    tracks["slider"].append([x-y for x,y in zip(b,b0)]);tracks["joint"].append([x-y for x,y in zip(j,j0)])
    expected.append({"base":a,"slider":b,"joint":j})
tr=synchronized_motion_keyframes(tracks,{"slider":.0005,"joint":.0005},[40])
(OUT/"unequal-linkage-keyframe-limit.json").write_text(json.dumps(tr,indent=2))
# Drive both the endpoint and its midpoint guide from the same exact scalar.
# Guided translation computes the intermediate joint from the rigid radius.
constraints=[{"id":"drive_slider","type":"custom_expression","target_component_id":"slider","params":{"target_property":"position.x","expression":"1.5 + 0.6 * sin(pi * lesson_phase)","inputs":["lesson_phase"]}},{"id":"drive_midpoint","type":"custom_expression","target_component_id":"midpoint_guide","params":{"target_property":"position.x","expression":"0.3 * sin(pi * lesson_phase) + 0.8 / (3 + 0.6 * sin(pi * lesson_phase))","inputs":["lesson_phase"]}},{"id":"drive_joint","type":"guided_translation","target_component_id":"joint","depends_on":["drive_slider","drive_midpoint"],"params":{"mode":"link_projection","guide_origin":"midpoint_anchor","guide_axis":[0,1,0],"guide_space":"world","target_anchor_id":"joint_anchor","driver_anchor_id":"base_anchor","link_length":length_a,"branch":1}}]
for k,x,y in (("link_a","base","joint"),("link_b","joint","slider")):
    length=length_a if k=="link_a" else length_b
    constraints.append({"id":"close_"+k,"type":"two_anchor_connection","target_component_id":k,"depends_on":["drive_"+t for t in (x,y) if t in tracks],"params":{"anchor_a_id":x+"_anchor","anchor_b_id":y+"_anchor","local_endpoint_a":[0,0,0],"local_endpoint_b":[0,length,0],"stretch_mode":"rigid"}})
model=PhysicalBehaviorModel.model_validate({"state_variables":[{"id":"lesson_phase","unit":"1","domain":[0,1],"rate_per_second":1,"cyclic":False}],"constraints":constraints,"events":[],"telemetry_targets":[]})
lesson,_=compile_lesson(plan,graph,model,{"tracks":{},"receipts":[]},[])
(OUT/"unequal_linkage.json").write_text(json.dumps({"lesson":{"world_code":lesson["world_code"]}}))
contracts=json.loads((OUT/"expected-contracts.json").read_text());contracts["unequal_linkage"]=[];(OUT/"expected-contracts.json").write_text(json.dumps(contracts))
(OUT/"unequal-linkage-expected.json").write_text(json.dumps({"samples":expected,"lengths":{"link_a":length_a,"link_b":length_b},"key_count":tr["key_count"],"execution":"analytic drive and exact runtime guided joint","scope":"Controlled constraint fixture, not automatic PDF construction"}))
