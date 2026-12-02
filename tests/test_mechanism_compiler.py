import copy,math,pytest
from app.mechanism_compiler import MechanismGraph,compile_relationships,MechanismCompileError,scoped_declaration_change

def frame(i,x=0,y=0,z=0,angle=0):
    c,s=math.cos(angle),math.sin(angle)
    return {"id":i,"matrix_world":[c,s,0,0,-s,c,0,0,0,0,1,0,x,y,z,1]}
def A(i,c,p):return {"id":i,"component_id":c,"local_point":p}
def R(i,c,kind,**fields):return {"id":i,"component_id":c,"kind":kind,"source_note":"Fixture-defined physical relationship",**fields}
def joint(i,c,a,b):return R(i,c,"rigid_link_joint",body_anchor_id=a,other_anchor_id=b)
def state(i="phase",unit="normalized",domain=(0,1)):
    return {"id":i,"unit":unit,"domain":domain,"rate_per_second":1,"cyclic":False}
def fixture(kind):
    if kind=="slider":
        frames=[frame("ground"),frame("driver"),frame("follower",y=4),frame("link")]
        anchors=[A("origin","ground",[0,0,0]),A("pin","driver",[1,0,0]),A("tip","follower",[0,0,0]),A("end_a","link",[0,-2,0]),A("end_b","link",[0,2,0])]
        relations=[R("rotate","driver","revolute_joint",axis_local=[0,0,1],angle_state_id="phase",angle_per_state_unit=720,angle_unit="deg",offset_rad=math.pi/2),
            R("slide","follower","prismatic_slider",guide_anchor_id="origin",moving_anchor_id="tip",axis=[0,1,0],axis_space="world"),
            joint("joint_a","link","end_a","pin"),joint("joint_b","link","end_b","tip")]
    elif kind=="fourbar":
        frames=[frame("base"),frame("driver"),frame("coupler",x=1),frame("rocker",x=3,angle=.6)]
        anchors=[A("ground","base",[3,0,0]),A("pin","driver",[1,0,0]),A("coupler_root","coupler",[0,0,0]),A("coupler_end","coupler",[0,3,0]),A("rocker_root","rocker",[0,0,0]),A("rocker_end","rocker",[0,2,0])]
        relations=[R("drive","driver","revolute_joint",axis_local=[0,0,1],angle_state_id="phase",angle_per_state_unit=360,angle_unit="deg"),
            joint("couple_a","coupler","coupler_root","pin"),joint("couple_b","coupler","coupler_end","rocker_end"),
            joint("rock_a","rocker","rocker_root","ground"),joint("rock_b","rocker","rocker_end","coupler_end")]
    elif kind=="articulated":
        frames=[frame("base"),frame("end",4,1),frame("joint",1),frame("a"),frame("b",1,angle=math.atan2(1,2)),frame("c",3,1)]
        anchors=[A("base_pin","base",[0,0,0]),A("end_pin","end",[0,0,0]),A("guided_pin","joint",[0,0,0]),A("first_root","a",[0,0,0]),A("first_tip","a",[1,0,0]),A("middle_root","b",[0,0,0]),A("middle_tip","b",[math.sqrt(5),0,0]),A("last_root","c",[0,0,0]),A("last_tip","c",[1,0,0])]
        relations=[R("drive","end","prescribed_motion",channel="position.x",inputs=["phase"],expression="3.7+0.3*phase"),
            R("guide","joint","prismatic_slider",guide_anchor_id="base_pin",moving_anchor_id="guided_pin",axis=[1,0,0],axis_space="world"),
            joint("first_a","a","first_root","base_pin"),joint("first_b","a","first_tip","guided_pin"),
            joint("mid_a","b","middle_root","guided_pin"),joint("mid_b","b","middle_tip","last_root"),
            joint("last_a","c","last_root","middle_tip"),joint("last_b","c","last_tip","end_pin")]
    elif kind=="civil":
        frames=[frame("base")];anchors=[];relations=[];equations=[]
        for i,k in enumerate((1,4,7)):
            end=f"end_{i}";link=f"member_{i}";delta=f"delta_{i}"
            frames.extend([frame(end,i,1),frame(link,i)])
            anchors.extend([A(f"base_{i}","base",[i,0,0]),A(f"tip_{i}",end,[0,0,0]),A(f"root_{i}",link,[0,0,0]),A(f"upper_{i}",link,[0,1,0])])
            equations.append({"id":delta,"unit":"length","inputs":["phase"],"expression":f"{k}*phase/10"})
            relations.extend([R(f"move_{i}",end,"prescribed_motion",channel="position.y",inputs=[delta],expression=f"1+{delta}"),
                R(f"stretch_{i}",link,"elastic_member",body_end_a=f"root_{i}",body_end_b=f"upper_{i}",support_end_a=f"base_{i}",support_end_b=f"tip_{i}")])
        return {"state_variables":[state()],"governing_equations":equations,"relationships":relations},anchors,{f["id"]:None for f in frames},frames
    elif kind=="pulse":
        frames=[frame("actuator")];anchors=[]
        relations=[R("motion","actuator","continuous_stage_motion",channel="position.y",rest_value=0,active_value=2,active_intervals=[[.2,.8]],coordinate_space="normalized_progress")]
    else:raise ValueError(kind)
    raw={"state_variables":[state()],"relationships":relations}
    if kind in ("fourbar","articulated"):
        raw["motion_planes"]=[{"component_ids":[f["id"] for f in frames],"world_normal":[0,0,1],"source_note":"Fixture-defined planar geometry"}]
    return raw,anchors,{f["id"]:None for f in frames},frames

@pytest.mark.parametrize("kind",["slider","fourbar","articulated","civil","pulse"])
def test_declaration_lowers_to_deterministic_runtime(kind):
    raw,anchors,parents,frames=fixture(kind);before=copy.deepcopy(raw)
    model,ir,report=compile_relationships(raw,anchors,parents,frames)
    assert raw==before and not report["diagnostics"]["executable_physics_errors"]
    assert not report["diagnostics"]["conflicting_channel_writers"]
    assert compile_relationships(raw,anchors,parents,frames)[1]==ir
    assert len(ir.get("coupled_groups",[]))==(1 if kind in ("slider","fourbar","articulated") else 0)
    if kind=="slider":
        assert ir["constraints"][0]["params"]["ratio"]==4*math.pi
        assert len([x for x in ir["constraints"] if x["type"]=="two_anchor_connection"])==1
        assert len([x for x in ir["constraints"] if x["type"]=="fixed_distance"])==2
        assert next(x for x in ir["constraints"] if x["id"]=="slide")["params"]["projection_seed"]["branch"]==1

def test_bad_external_joint_not_guessed_and_missing_references_precise():
    raw,anchors,parents,frames=fixture("slider")
    raw["relationships"][2]["other_anchor_id"]="end_b"
    with pytest.raises(MechanismCompileError,match="wrong owner"):compile_relationships(raw,anchors,parents,frames)
    raw["relationships"][2]["other_anchor_id"]="unknown"
    with pytest.raises(MechanismCompileError,match="unknown"):compile_relationships(raw,anchors,parents,frames)

def test_repair_cannot_delete_locked_relationship_or_joint():
    raw,anchors,parents,frames=fixture("slider")
    _,_,report=compile_relationships(raw,anchors,parents,frames)
    original=MechanismGraph.model_validate(raw);bad=copy.deepcopy(raw);bad["relationships"].pop()
    with pytest.raises(MechanismCompileError):scoped_declaration_change(original,MechanismGraph.model_validate(bad),report,{"ids":{"constraints":["rotate"]}})

def test_duplicate_writers_rejected_as_compiler_conflict():
    raw,anchors,parents,frames=fixture("pulse")
    raw["relationships"].append(R("other","actuator","prescribed_motion",channel="position.y",inputs=["phase"],expression="phase"))
    with pytest.raises(MechanismCompileError,match="conflicting_channel_writers"):compile_relationships(raw,anchors,parents,frames)
