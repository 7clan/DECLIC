"""Explicit equation/visual execution without fictitious mechanical bodies.
No parameters, ODEs, spatial fields, or boundary conditions are invented."""
def equation_report(d,ir,parents,frames,anchors,receipts):
    from .unified_mechanism_bridge import sample_states
    result=[]
    for n in range(81):
        p=n/80
        vals,dims,eq=sample_states(d,p,ir,True)
        result.append({"progress":p,"states":vals,"components":{},"anchor_positions":{},
            "equation_results":eq,"joint_count":0,"max_joint_gap_scene_length":0.,
            "accepted":True})
    complete=bool(ir.equations) and all(e["status"]=="evaluated" for f in result for e in f["equation_results"])
    return {"backend":"sympy_equation_visual","coordinate_unit":"scene_length","phase_count":81,
        "frames":result,"mathematics_status":"evaluated" if complete else ("incomplete" if ir.equations else "no_scalar_equations"),
        "equation_annotations":list(ir.annotations),"all_scalar_equations_evaluated":complete,
        "scalar_equation_count":len(ir.equations),"semantic_receipts":receipts,"rigid_pulse_receipts":[],
        "runtime_metadata":{"parents":parents,"rest_frames":frames,"anchors":anchors,"joints":[],"pose_ids":[]},
        "joint_closure":"not_applicable_no_declared_joints","scientific_verification":"not_performed",
        "renderer_verified":False}
