import copy,json,random,pytest
from app.assembly_safety import preserve_schema_repair
from app.geometry_contract import normalize_raw_geometry,IndexedSurface
from app.library_code_motion import compile_code_motion
from app.structural_scene3d import NamedAnchor
from test_library_structural import fixture
from test_library_code_motion import motion

def test_repair_restores_valid_records_and_chapters():
    valid={"id":"locked","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"box","size":[2,3,4]}]}
    invalid={"id":"bad","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"cylinder"}]}
    original={"parts":[valid,invalid],"steps":[{"title":"Locked","narration":"Source chapter"}]}
    fixed=copy.deepcopy(invalid);fixed["shapes"][0].update(radius=.2,height=2)
    modified=copy.deepcopy(valid);modified["shapes"][0]["size"]=[1,1,1]
    for rows in ([modified,fixed],[fixed]):
        merged,receipt=preserve_schema_repair(original,{"parts":rows,"steps":[{"title":"Changed","narration":"Changed"}]})
        assert {r["id"]:r for r in merged["parts"]}["locked"]==valid
        assert {r["id"]:r for r in merged["parts"]}["bad"]==fixed
        assert merged["steps"]==original["steps"] and receipt["locked_ids"]==["locked"]
        assert original["parts"][0]==valid
        assert preserve_schema_repair(original,merged)[0]==merged

def test_seeded_200_geometry_and_repair_mutations():
    rng=random.Random(20261206)
    for i in range(200):
        diameter=rng.uniform(.001,50);length=rng.uniform(.001,80)
        row={"id":"a","parent_id":None,"local_offset":[0,0,0],"shapes":[{"kind":"cylinder","size":[diameter,length,diameter]}]}
        result,notes=normalize_raw_geometry({"parts":[row]})
        shape=result["parts"][0]["shapes"][0]
        assert shape["radius"]==diameter/2 and shape["height"]==length and len(notes)==1
        assert normalize_raw_geometry(result)[0]==result
        mutated=copy.deepcopy(row);mutated["shapes"][0]["size"][2]*=1.1
        with pytest.raises(ValueError):normalize_raw_geometry({"parts":[mutated]})
        candidate,receipt=preserve_schema_repair(result,{"parts":[]})
        assert candidate["parts"]==result["parts"] and receipt["locked_ids"]==["a"]

def test_source_invariants_compiled_without_geometry_edits():
    plan,graph,_,_=fixture()
    graph.parts[0].named_anchors=[NamedAnchor(id="a",local_point=(0,0,0)),NamedAnchor(id="b",local_point=(1,0,0))]
    raw=motion();raw["invariants"]=[{"kind":"constant_anchor_distance","anchor_a":"a","anchor_b":"b","evidence":"Source specifies rigid length"}]
    lesson,audit,_,_,_,_=compile_code_motion(plan,graph,raw)
    payload=json.loads(lesson["world_code"][len("return api.assembleGraph("):-2])
    assert payload["motion_preflight"]["phase_count"]==81
    assert payload["motion_preflight"]["invariants"][0]["a"]["component_id"]=="object"
    assert audit["geometry_definitions_preserved"]
    raw["invariants"][0]["anchor_b"]="missing"
    with pytest.raises(ValueError):compile_code_motion(plan,graph,raw)

def test_collinear_indexed_triangle_rejected():
    with pytest.raises(ValueError):IndexedSurface(kind="indexedSurface",vertices=[(0,0,0),(1,1,1),(2,2,2)],triangles=[(0,1,2)])


def test_missing_verification_never_passes():
    from app.assembly_safety import measured_verdict
    assert measured_verdict({"status":"measured_no_source_invariants","phases":81,"checks":[]})=="unverified"
    assert measured_verdict({"status":"unavailable"})=="unverified"
    assert measured_verdict({"status":"measured_declared_checks_pass","phases":81,"checks":[{"observations":80,"violations":0}]})=="unverified"
    assert measured_verdict({"status":"measured_declared_checks_pass","phases":81,"checks":[{"observations":81,"violations":0}]})=="declared_checks_pass"
    assert measured_verdict({"status":"violated","phases":81,"checks":[]})=="violated"


def test_schema_repair_can_fix_unknown_parent_without_replacing_geometry():
    from app.assembly_safety import preserve_schema_repair
    original={"parts":[{"id":"a","parent_id":"missing","local_offset":[0,0,0],"shapes":[{"kind":"box","size":[2,3,4]}]}]}
    repaired={"parts":[{"id":"a","parent_id":None,"local_offset":[1,2,3],"shapes":[{"kind":"sphere","radius":1}]}]}
    result,receipt=preserve_schema_repair(original,repaired)
    assert result["parts"][0]["parent_id"] is None
    assert result["parts"][0]["shapes"]==original["parts"][0]["shapes"]
    assert result["parts"][0]["local_offset"]==original["parts"][0]["local_offset"]
    assert any(r["action"]=="released_only_unresolved_spatial_reference" for r in receipt["edits"])


def test_actual_declared_receipt_coverage_and_consistency():
    from app.assembly_safety import measured_verdict
    expected=[{"kind":"fixed_pose","component_id":"base"},{"kind":"coincident_anchors","a":{"id":"a"},"b":{"id":"b"}}]
    base={"kind":"fixed_pose","component_id":"base","observations":81,"violations":0,"tolerance":1e-5,"max_error":0,"max_linear_error":0}
    joint={"kind":"coincident_anchors","anchor_a":"a","anchor_b":"b","observations":81,"violations":0,"tolerance":1e-5,"max_error":0}
    def receipt(rows):return {"status":"measured_declared_checks_pass","phases":81,"checks":rows}
    assert measured_verdict(receipt([base,joint]),expected)=="declared_checks_pass"
    assert measured_verdict(receipt([base]),expected)=="unverified"
    assert measured_verdict(receipt([base,base]),expected)=="unverified"
    assert measured_verdict(receipt([base,{**joint,"anchor_b":"unknown"}]),expected)=="unverified"
    assert measured_verdict(receipt([base,{**joint,"max_error":.2}]),expected)=="violated"
    assert measured_verdict(receipt([base,{**joint,"max_error":float("nan")}]),expected)=="unverified"


def test_cycle_repair_changes_only_invalid_parent_edges():
    from app.assembly_safety import parent_cycle_owners,preserve_schema_repair
    def part(k,p):return {"id":k,"parent_id":p,"local_offset":[0,0,0],"shapes":[{"kind":"box","size":[1,2,3]}]}
    raw={"parts":[part("a","b"),part("b","a"),part("c","a"),part("d",None)]}
    assert parent_cycle_owners(raw["parts"])=={"a","b"}
    candidate={"parts":[part("a",None),part("b","a"),part("c","d"),part("d",None)]}
    candidate["parts"][0]["shapes"]=[{"kind":"sphere","radius":1}]
    result,receipt=preserve_schema_repair(raw,candidate)
    assert result["parts"][0]["parent_id"] is None
    assert result["parts"][0]["shapes"]==raw["parts"][0]["shapes"]
    assert result["parts"][2]["parent_id"]=="a"
    assert not parent_cycle_owners(result["parts"])
    with pytest.raises(ValueError,match="parent cycle"):preserve_schema_repair(raw,raw)


def test_malformed_numeric_receipt_cannot_pass_or_crash():
    from app.assembly_safety import measured_verdict
    base={"status":"measured_declared_checks_pass","phases":81,"checks":[{"observations":81,"violations":0}]}
    assert measured_verdict(base)=="declared_checks_pass"
    for bad in ("0",None,-1,True,float("nan")):
        assert measured_verdict({**base,"checks":[{"observations":81,"violations":bad}]})=="unverified"
        assert measured_verdict({**base,"nonfinite_count":bad})=="unverified"


def test_mixed_spatial_dependency_cycle_detected_without_false_descendant_cycle():
    from app.assembly_safety import cyclic_spatial_edges
    rows=[{"id":"a","parent_id":"b"},{"id":"b","parent_id":None,"attachment":{"target_id":"a"}},{"id":"c","parent_id":"a"},{"id":"d","parent_id":None}]
    assert cyclic_spatial_edges(rows)=={("a","parent_id"),("b","attachment")}
    rows[1]["attachment"]=None
    assert cyclic_spatial_edges(rows)==set()


def test_clearance_checks_distinguish_overlap_from_actual_collision():
    from app.assembly_safety import sampled_clearance_candidates
    samples=[]
    for i in range(81):
        x=i/40
        samples.append({"progress":i/80,"graph":{"parts":[{"id":"a","min":[0,0,0],"max":[1,1,1]},{"id":"b","min":[x,0,0],"max":[x+1,1,1]}]}})
    r=sampled_clearance_candidates(samples,[{"a":"a","b":"b","evidence":"Controlled exclusion pair"}])["rows"][0]
    assert r["overlap_candidate_phases"]==list(range(40))
    assert r["touch_candidate_phases"]==[40]
    assert r["mesh_collision_certified"] is False
    samples[80]["graph"]["parts"].pop()
    assert sampled_clearance_candidates(samples,[{"a":"a","b":"b","evidence":"Controlled exclusion pair"}])["rows"][0]["unmeasured_phases"]==[80]

def test_requested_clearance_uses_conservative_aabb_lower_bound():
    from app.assembly_safety import sampled_clearance_candidates
    samples=[{"progress":i/80,"graph":{"parts":[{"id":"a","min":[0,0,0],"max":[1,1,1]},{"id":"b","min":[1.2,0,0],"max":[2,1,1]}]}} for i in range(81)]
    pair={"a":"a","b":"b","evidence":"Explicit controlled clearance","minimum_clearance":.3}
    r=sampled_clearance_candidates(samples,[pair])["rows"][0]
    assert len(r["aabb_clearance_candidate_phases"])==81 and r["clearance_status"]=="requires_mesh_distance_check"
    assert sampled_clearance_candidates(samples,[{**pair,"minimum_clearance":.1}])["rows"][0]["clearance_status"]=="sampled_aabb_lower_bound_meets_clearance"


def test_anchor_translation_solver_closes_loop_and_preserves_fixed_origins():
    from app.assembly_safety import solve_anchor_translations
    p=[{"id":"a","fixed_origin":[0,0,0]},{"id":"b"},{"id":"c"}]
    def link(a,b,offset):return {"a":a,"b":b,"offset_a":offset,"offset_b":[0,0,0],"evidence":"controlled explicit anchor"}
    l=[link("a","b",[2,0,0]),link("b","c",[0,3,0]),link("a","c",[2,3,0])]
    r=solve_anchor_translations(p,l)
    assert r["positions"]["a"]==[0,0,0]
    assert r["positions"]["c"]==pytest.approx([2,3,0])
    assert r["max_interface_residual"]<1e-10
    assert solve_anchor_translations(p[1:],l[1:2])["status"]=="underdetermined"
    l[-1]["offset_a"]=[2,4,0]
    assert solve_anchor_translations(p,l)["status"]=="inconsistent_constraints"

def test_rigid_alignment_preserves_chirality_and_rejects_unresolved_rotation():
    from app.assembly_safety import fit_rigid_anchor_alignment
    import numpy as np
    a=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]]
    b=[[2,3,4],[2,4,4],[1,3,4],[2,3,5]]
    r=fit_rigid_anchor_alignment(a,b)
    assert r["status"]=="solved_declared_rigid_alignment"
    assert np.allclose(np.asarray(a)@np.asarray(r["rotation"]).T+r["translation"],b)
    assert r["determinant"]==pytest.approx(1)
    assert fit_rigid_anchor_alignment(a,[[0,0,0],[-1,0,0],[0,1,0],[0,0,1]])["status"]=="inconsistent_rigid_alignment"
    assert fit_rigid_anchor_alignment([[0,0,0],[1,0,0],[2,0,0]],[[0,0,0],[0,1,0],[0,2,0]])["status"]=="underdetermined_rotation"


def test_conflicting_free_assembly_is_not_merely_underdetermined():
    from app.assembly_safety import solve_anchor_translations
    parts=[{"id":"a"},{"id":"b"}]
    link={"a":"a","b":"b","offset_a":[0,0,0],"offset_b":[1,0,0],"evidence":"Controlled interface"}
    r=solve_anchor_translations(parts,[link])
    assert r["status"]=="underdetermined" and r["nullity"]==3
    r=solve_anchor_translations(parts,[link,{**link,"offset_b":[2,0,0]}])
    assert r["status"]=="inconsistent_constraints" and r["positions"] is None and r["max_interface_residual"]>0.4


def test_prismatic_constraint_respects_arbitrary_axis_and_signed_motion():
    from app.assembly_safety import solve_prismatic_displacement
    import pytest
    r=solve_prismatic_displacement([3,4,5],[1,2,5],[1,1,0])
    assert r["status"]=="solved_declared_prismatic_displacement"
    assert r["translation"]==pytest.approx([-2,-2,0]) and r["signed_displacement"]<0
    r=solve_prismatic_displacement([3,4,5],[1,2,6],[1,1,0])
    assert r["translation"] is None and r["transverse_residual"]==pytest.approx(1)


def test_revolute_constraint_preserves_radius_and_axial_coordinate():
    from app.assembly_safety import solve_revolute_displacement
    import math,pytest
    r=solve_revolute_displacement([1,2,3],[0,0,2],[2,2,4],[1,1,4])
    assert r["angle_rad"]==pytest.approx(-math.pi/2)
    assert solve_revolute_displacement([0,0,0],[0,0,1],[1,0,0],[0,2,0])["angle_rad"] is None
    assert solve_revolute_displacement([0,0,0],[0,0,1],[0,0,1],[0,0,1])["status"]=="underdetermined_revolute_angle"


def test_rigid_link_length_distinguishes_rotation_from_separation():
    from app.assembly_safety import audit_rigid_link_trajectory
    import math
    points=[{"a":[0,0,0],"b":[math.cos(i/80),math.sin(i/80),0]} for i in range(81)]
    assert audit_rigid_link_trajectory(points,1)["status"]=="declared_length_preserved"
    points[40]["b"]=[2,0,0]
    assert audit_rigid_link_trajectory(points,1)["violating_sample_indices"]==[40]


def test_two_link_joint_preserves_lengths_and_branch():
    from app.assembly_safety import solve_two_link_joint
    a=[0,0,0];b=[2,0,0];n=[0,0,1]
    r=solve_two_link_joint(a,b,2,2,n)
    assert r["joint"]==pytest.approx([1,3**.5,0])
    assert solve_two_link_joint(a,b,2,2,n,-1)["joint"]==pytest.approx([1,-3**.5,0])
    assert solve_two_link_joint(a,[5,0,0],2,2,n)["joint"] is None
    assert solve_two_link_joint(a,b,2,2,[1,0,0])["status"]=="incompatible_bend_plane"


def test_solid_overlap_distinguishes_penetration_and_disjoint_closed_mesh():
    from manifold3d import Manifold
    from app.assembly_safety import audit_solid_overlap
    import numpy as np
    m=Manifold.cube([2,2,2],True).to_mesh();raw={"vertices":m.vert_properties[:,:3].tolist(),"triangles":m.tri_verts.tolist()}
    a=np.eye(4);b=a.copy();b[0,3]=1
    assert audit_solid_overlap(raw,raw,a,b)["intersection_volume"]==pytest.approx(4)
    b[0,3]=3;assert audit_solid_overlap(raw,raw,a,b)["intersection_volume"]==0


def test_spherical_containment_detects_tracer_leaving_lumen():
    from manifold3d import Manifold
    from app.assembly_safety import audit_spherical_containment
    import numpy as np
    m=Manifold.cube([2,2,2],True).to_mesh();raw={"vertices":m.vert_properties[:,:3].tolist(),"triangles":m.tri_verts.tolist()}
    p=[[0.,0,0] for _ in range(81)];p[40]=[2,0,0]
    r=audit_spherical_containment(raw,np.eye(4),p,.2,tolerance=1e-6)
    assert [i for i,x in enumerate(r["rows"]) if x["status"]=="outside_declared_lumen"]==[40]


def test_interface_bounds_never_equates_overlap_to_contact():
    from app.assembly_safety import audit_declared_interface_bounds
    a={"min":[0,0,0],"max":[1,1,1]};b={"min":[2,0,0],"max":[3,1,1]}
    rows=[{"a":a,"b":a} for _ in range(81)];rows[30]={"a":a,"b":b}
    r=audit_declared_interface_bounds(rows,[{"a":"a","b":"b"}])["rows"][0];assert r["separated_phases"]==[30] and r["max_gap"]==1 and r["contact_verified"] is False


def test_transport_owner_bounds_reports_gaps_without_asserting_containment():
    from app.assembly_safety import audit_transport_owner_bounds
    a={"min":[0,0,0],"max":[1,1,1]};b={"min":[2,0,0],"max":[3,1,1]}
    rows=[{"tracer":a,"owner":a} for _ in range(81)];rows[40]={"tracer":b,"owner":a}
    r=audit_transport_owner_bounds(rows,"tracer",["owner"]);assert r["separated_from_all_owner_phases"]==[40] and r["max_minimum_gap"]==1


def test_declared_anchor_gap_detects_detachment_with_missing_sample():
    from app.assembly_safety import audit_declared_anchor_gap
    samples=[{"a":[0,0,0],"b":[0,0,0]} for _ in range(81)];samples[40]["b"]=[0,0,1];samples[60]={}
    r=audit_declared_anchor_gap(samples,[{"id":"joint","a":"a","b":"b"}])[0];assert r["separated_phases"]==[40] and r["missing_phases"]==[60] and r["max_gap"]==1


def test_unequal_link_trajectory_preserves_lengths_and_unreachable_phase():
    from app.assembly_safety import solve_two_link_trajectory
    a=[[0,0,0] for _ in range(81)];b=[[1.3+.2*i/80,0,0] for i in range(81)]
    r=solve_two_link_trajectory(a,b,1,1.2,[0,0,1]);assert r["joints"] is not None and r["max_length_error"]<1e-12
    b[40]=[4,0,0];r=solve_two_link_trajectory(a,b,1,1.2,[0,0,1]);assert r["joints"] is None and r["unresolved_phases"]==[40]
