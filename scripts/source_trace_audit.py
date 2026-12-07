"""Trace original source delivery and directed relationships through generation.
Archive-only analysis; never treat an accepted schema as fidelity evidence.
"""
import json,zipfile,sys,hashlib
from pathlib import Path
out=Path("source-trace-proof");out.mkdir(exist_ok=True)
def edges(bp):
    cs=bp.get("components",[]);ids={c["id"] for c in cs if isinstance(c,dict) and isinstance(c.get("id"),str)}
    return {(c["id"],t) for c in cs if isinstance(c,dict) and c.get("id") in ids and isinstance(c.get("connects_to"),list) for t in c["connects_to"] if isinstance(t,str) and t in ids and t!=c["id"]}
def unresolved_edges(bp):
    """Invalid target identities are evidence of an omission, not silently dropped."""
    cs=bp.get("components",[]);ids={c["id"] for c in cs if isinstance(c,dict) and isinstance(c.get("id"),str)}
    rows=[]
    for c in cs:
        if not isinstance(c,dict) or c.get("id") not in ids:continue
        for target in c.get("connects_to",[]) if isinstance(c.get("connects_to"),list) else []:
            if not isinstance(target,str) or target not in ids or target==c["id"]:
                rows.append({"owner":c["id"],"target":target,"status":"invalid_target_identity" if not isinstance(target,str) else "self_reference" if target==c["id"] else "missing_target_component"})
    return rows
def physical_inventory(bp):
    rows=[c for c in bp.get("components",[]) if isinstance(c,dict) and isinstance(c.get("id"),str) and c.get("kind","physical")=="physical"]
    ids=[c["id"] for c in rows]
    from collections import Counter
    return {"ids":sorted(set(ids)),"duplicate_ids":sorted(k for k,v in Counter(ids).items() if v>1)}
def compare_part_detail(old,new):
    """Exact structural change candidates, not inferred visual regressions."""
    from collections import Counter
    def sig(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    before=Counter(sig(x) for x in old.get("shapes") or [])
    after=Counter(sig(x) for x in new.get("shapes") or [])
    anchors=lambda r:{x["id"]:x for x in r.get("named_anchors",[]) or [] if isinstance(x,dict) and isinstance(x.get("id"),str)}
    a,b=anchors(old),anchors(new)
    return {"removed_shape_signatures":list((before-after).elements()),"added_shape_signatures":list((after-before).elements()),"removed_anchor_ids":sorted(a.keys()-b.keys()),"changed_anchor_ids":sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),"module_changed":(old.get("module_code") or "")!=(new.get("module_code") or ""),"changed_pose_fields":[k for k in ("parent_id","local_offset","rotation","local_rotation","local_scale","attachment","expose","helper") if old.get(k)!=new.get(k)],"scope":"Exact raw definitions, not semantic equivalence"}
def audit(d):
    lib=d.get("scientific_library") or {};accepted=lib.get("blueprint") or {}
    final=edges(accepted);stage=[]
    for a in lib.get("stage_attempts",[]):
        if a.get("stage") not in ("functional_blueprint","functional_blueprint_repair","functional_blueprint_recovery","blueprint_repair"):continue
        for raw in a.get("raw_responses",[]):
            try:bp=json.loads(raw)
            except (ValueError,TypeError):continue
            if not isinstance(bp,dict) or not isinstance(bp.get("components"),list):continue
            initial=edges(bp)
            before=physical_inventory(bp);after=physical_inventory(accepted)
            stage.append({"stage":a.get("stage"),"raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),"physical_component_inventory":before,"missing_physical_component_ids":sorted(set(before["ids"])-set(after["ids"])),"new_physical_component_ids":sorted(set(after["ids"])-set(before["ids"])),"valid_directed_references":sorted(initial),"unresolved_references":unresolved_edges(bp),"retained":sorted(initial&final),"missing_same_id_references":sorted(initial-final),"new_same_id_references":sorted(final-initial)})
    graph=lib.get("graph") or {}
    final_parts={p["id"]:p for p in graph.get("parts",[]) if isinstance(p,dict) and isinstance(p.get("id"),str)}
    construction=[]
    for a in lib.get("stage_attempts",[]):
        if a.get("stage") not in ("geometry","geometry_repair","geometry_delta","missing_geometry_delta","geometry_helper_repair"):continue
        for raw in a.get("raw_responses",[]):
            try:g=json.loads(raw)
            except (TypeError,ValueError):continue
            if not isinstance(g,dict) or not isinstance(g.get("parts"),list):continue
            parts={p["id"]:p for p in g["parts"] if isinstance(p,dict) and isinstance(p.get("id"),str)}
            differences=[];definition_changes=[]
            for k in sorted(parts.keys() & final_parts.keys()):
                old,new=parts[k],final_parts[k]
                a_shapes=old.get("shapes") or [];b_shapes=new.get("shapes") or []
                a_code=old.get("module_code") or "";b_code=new.get("module_code") or ""
                if not all(isinstance(x,list) for x in (a_shapes,b_shapes)) or not all(isinstance(x,str) for x in (a_code,b_code)):continue
                change=compare_part_detail(old,new)
                old_anchors={a["id"] for a in (old.get("named_anchors") or []) if isinstance(a,dict) and isinstance(a.get("id"),str)}
                new_anchors={a["id"] for a in (new.get("named_anchors") or []) if isinstance(a,dict) and isinstance(a.get("id"),str)}
                change["missing_canonical_anchor_ids"]=sorted(old_anchors-new_anchors)
                if any(v for k,v in change.items() if k!="scope"):definition_changes.append({"id":k,**change})
                if len(a_shapes)>len(b_shapes) or (a_code.strip() and not b_code.strip()):
                    differences.append({"id":k,"raw_shapes":len(a_shapes),"final_shapes":len(b_shapes),"raw_module_chars":len(a_code),"final_module_chars":len(b_code),"review":"possible lost detail; compare actual meshes"})
            construction.append({"stage":a.get("stage"),"raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),"missing_same_id_parts":sorted(parts.keys()-final_parts.keys()),"definition_change_candidates":definition_changes,"detail_reduction_candidates":differences})
    # Trace each declared physical component through the final graph and
    # observed phase-zero mesh inventory. Missing evidence is not a zero mesh.
    samples=d.get("scene_phase_samples") or []
    inventory=(samples[0].get("graph",{}).get("inventory",[]) if samples else [])
    observed={r["id"]:r for r in inventory if isinstance(r,dict) and isinstance(r.get("id"),str)}
    components=[]
    for c in accepted.get("components",[]):
        k=c["id"];part=final_parts.get(k);mesh=observed.get(k,{}).get("meshes")
        # An assembly can own actual visible meshes; audit these over all phases.
        if c.get("kind","physical")!="physical" and not (type(mesh) is int and mesh>0):continue
        declared=bool(part and (part.get("shapes") or part.get("module_code")))
        status="missing_part" if not part else "empty_geometry" if not declared else "unmeasured" if type(mesh) is not int else "zero_observed_meshes" if mesh==0 else "mesh_observed_not_feature_verified"
        components.append({"id":k,"name":c.get("name"),"geometry_intent":c.get("geometry_intent"),"declared_kind":c.get("kind","physical"),"status":status,"observed_mesh_count":mesh})
    # Phase-zero geometry does not establish presence throughout playback.
    # Visibility flags are not rendered-pixel evidence and include ancestors.
    for c in components:
        missing=[];hidden=[];zero=[];unmeasured=[]
        for i,s in enumerate(samples):
            g=s.get("graph",{});ts={r["id"]:r for r in g.get("transforms",[]) if isinstance(r,dict) and "id" in r}
            inv={r["id"]:r for r in g.get("inventory",[]) if isinstance(r,dict) and "id" in r}
            k=c["id"];mesh=inv.get(k,{}).get("meshes")
            if k not in ts:missing.append(i);continue
            if type(mesh) is not int:unmeasured.append(i)
            elif mesh==0:zero.append(i)
            seen=set();owner=k
            while owner:
                if owner in seen or owner not in ts:
                    if i not in unmeasured:unmeasured.append(i)
                    break
                seen.add(owner)
                if ts[owner].get("visible") is False:hidden.append(i);break
                if ts[owner].get("visible") is not True:
                    if i not in unmeasured:unmeasured.append(i)
                owner=final_parts.get(owner,{}).get("parent_id")
        c["phase_coverage"]={"sample_count":len(samples),"missing_transform_indices":missing,"zero_mesh_indices":zero,"hidden_by_visibility_flag_indices":hidden,"unmeasured_indices":unmeasured,"rendered_pixel_visibility":"unverified"}
    import math
    phases=[r.get("progress") for r in samples]
    valid_phases=[p for p in phases if type(p) in (int,float) and math.isfinite(p)]
    sample_identity={"sample_count":len(samples),"unique_finite_phase_count":len(set(valid_phases)),"complete_ordered_81_phases":len(phases)==81 and len(valid_phases)==81 and all(abs(p-i/80)<=1e-8 for i,p in enumerate(valid_phases)),"duplicate_transform_ids_by_phase":[],"duplicate_inventory_ids_by_phase":[]}
    for i,sample in enumerate(samples):
        for key,field in (("transforms","duplicate_transform_ids_by_phase"),("inventory","duplicate_inventory_ids_by_phase")):
            ids=[r.get("id") for r in sample.get("graph",{}).get(key,[]) if isinstance(r,dict) and isinstance(r.get("id"),str)]
            if len(set(ids))!=len(ids):sample_identity[field].append(i)
    # A static mesh existing at every phase does not establish that the
    # required scientific action has been authored or executed.
    audit=lib.get("motion_audit") or {}
    intent=audit.get("intent") or {}
    actions=intent.get("actions") or []
    motion_rows=[]
    for i,a in enumerate(actions):
        if not isinstance(a,dict):continue
        target=a.get("target");observed=[];missing=[];positions=[];rotations=[];scales=[]
        for j,sample in enumerate(samples):
            g=sample.get("graph",{})
            transform=next((r for r in g.get("transforms",[]) if r.get("id")==target),None)
            measurement=(g.get("behavior") or {}).get("measurements",{}).get("motion"+str(i))
            if transform is None or not isinstance(measurement,dict):missing.append(j);continue
            observed.append(j)
            p=transform.get("position")
            if isinstance(p,list) and len(p)==3 and all(type(v) in (float,int) and math.isfinite(v) for v in p):positions.append(p)
            q=transform.get("quaternion");sc=transform.get("scale")
            if isinstance(q,list) and len(q)==4 and all(type(v) in (float,int) and math.isfinite(v) for v in q) and math.hypot(*q)>1e-12:rotations.append([v/math.hypot(*q) for v in q])
            if isinstance(sc,list) and len(sc)==3 and all(type(v) in (float,int) and math.isfinite(v) for v in sc):scales.append(sc)
        motion_rows.append({"target":target,"kind":a.get("kind"),"target_in_final_graph":target in final_parts,"measured_phase_count":len(observed),"missing_phase_indices":missing,"max_world_displacement_from_first":max((math.dist(positions[0],p) for p in positions),default=None) if positions else None,"sampled_accumulated_shortest_arc_rad":sum(2*math.acos(min(1.,abs(sum(x*y for x,y in zip(a,b))))) for a,b in zip(rotations,rotations[1:])) if len(rotations)==len(samples) and len(samples)>1 else None,"angular_travel_scope":"sampled shortest arcs; hidden turns cannot be recovered","max_world_rotation_rad":max((2*math.acos(min(1.,abs(sum(x*y for x,y in zip(rotations[0],q))))) for q in rotations),default=None) if rotations else None,"max_world_scale_change":max((math.dist(scales[0],v) for v in scales),default=None) if scales else None,"rotation_observations":len(rotations),"scale_observations":len(scales),"scientific_action_correctness":"unverified"})
    # Measure spatial separation of functional links, not inferred contact.
    relationship_geometry=[]
    for a,b in sorted(final):
        gaps=[];missing=[]
        for i,sample in enumerate(samples):
            boxes={r["id"]:r for r in sample.get("graph",{}).get("parts",[]) if "id" in r}
            try:
                A,B=boxes[a],boxes[b]
                if not all(len(v)==3 and all(math.isfinite(x) for x in v) for v in (A["min"],A["max"],B["min"],B["max"])):raise ValueError("invalid bounds")
                if any(lo>hi for box in (A,B) for lo,hi in zip(box["min"],box["max"])):raise ValueError("reversed bounds")
                gaps.append((i,math.hypot(*(max(0,A["min"][j]-B["max"][j],B["min"][j]-A["max"][j]) for j in range(3)))))
            except (KeyError,TypeError,ValueError):missing.append(i)
        relationship_geometry.append({"a":a,"b":b,"measured_phases":len(gaps),"missing_phases":missing,"separated_phases":[i for i,g in gaps if g>1e-6],"max_aabb_gap":max((g for i,g in gaps),default=None),"physical_contact_expected":"not_inferred"})
    # Geometry and presentation must be audited independently.
    kind_history={}
    for attempt in lib.get("stage_attempts",[]):
        if attempt.get("stage") not in ("functional_blueprint","functional_blueprint_repair","functional_blueprint_recovery","blueprint_repair"):continue
        for raw in attempt.get("raw_responses",[]):
            try:doc=json.loads(raw)
            except (ValueError,TypeError):continue
            if not isinstance(doc,dict):continue
            for c in doc.get("components",[]):
                if isinstance(c,dict) and isinstance(c.get("id"),str):kind_history.setdefault(c["id"],[]).append({"stage":attempt["stage"],"kind":c.get("kind","physical")})
    for c in accepted.get("components",[]):
        if isinstance(c,dict) and isinstance(c.get("id"),str):kind_history.setdefault(c["id"],[]).append({"stage":"accepted","kind":c.get("kind","physical")})
    presentation={"declared_enclosure_hint_ids":sorted(k for k,p in final_parts.items() if p.get("expose")),"camera_probes":[{"selected_camera":r.get("selected_camera"),"repeatable_motion":r.get("selected_repeatable_motion"),"all_probed_geometry_motion_zero":bool(r.get("views")) and all(v.get("differences") and all(x==0 for x in v["differences"]) for v in r["views"]),"scope":"Geometry-only pixel probes, not scientific fidelity"} for r in d.get("camera_motion_framing",[]) if isinstance(r,dict)]}
    presentation["kind_changes"]=[{"id":k,"history":v} for k,v in kind_history.items() if len({str(x["kind"]) for x in v})>1]
    presentation["geometry_owner_classification"]=[{"id":k,"declared_kind":next((c.get("kind","physical") for c in accepted.get("components",[]) if c.get("id")==k),None),"observed_mesh_count":r.get("meshes"),"visual_geometry_present":type(r.get("meshes")) is int and r["meshes"]>0} for k,r in {x["id"]:x for x in inventory if isinstance(x,dict) and isinstance(x.get("id"),str)}.items()]
    presentation["assembly_ids_with_observed_geometry"]=[r for r in presentation["geometry_owner_classification"] if r["declared_kind"]=="assembly" and r["visual_geometry_present"]]
    presentation["legacy_motion_code_without_typed_behavior"]=bool(graph.get("motion_code")) and not bool(lib.get("behavior"))
    presentation["visible_transform_count_by_phase"]=[sum(t.get("visible") is True for t in x.get("graph",{}).get("transforms",[])) for x in samples]
    # Exact IDs are not semantic correspondence: renames are unresolved.
    images=lib.get("source_images",[])
    pages=[{"page":x.get("page"),"sha256":x.get("sha256")} for x in images if isinstance(x,dict)]
    return {"source_sha256":d.get("source_sha256"),"presentation_evidence":presentation,"delivered_source_image_identity":pages,"accepted_component_ids":[c["id"] for c in accepted.get("components",[])],"accepted_directed_references":sorted(final),"accepted_unresolved_references":unresolved_edges(accepted),"stage_comparisons":stage,"construction_comparisons":construction,"component_stage_coverage":components,"sample_identity":sample_identity,"motion_action_coverage":motion_rows,"relationship_geometry":relationship_geometry,"motion_intent_available":bool(intent),"final_graph_available":bool(final_parts),"scientific_certification":False,"limitations":["Exact-ID retention only; semantic renames require review.","An absent raw response is unavailable, not proof that nothing was forgotten.","Functional references are not automatically physical joints."]}
cases={}
for p in sys.argv[1:]:
    with zipfile.ZipFile(p) as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")))
    cases[Path(p).stem]=audit(d)
(out/"source-trace-report.json").write_text(json.dumps(cases,indent=2))
print(json.dumps({k:{"accepted_directed_references":len(v["accepted_directed_references"]),"comparisons":len(v["stage_comparisons"]),"source_pages":len(v["delivered_source_image_identity"])} for k,v in cases.items()},indent=2))
