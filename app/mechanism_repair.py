"""Upgrade 26: declarative normalization, sampled source-stage audit, scoped
repair transactions. No name matching, executable expression source or mesh edits.
"""
import copy,hashlib,json,math,operator
from collections import defaultdict
from pydantic import Field,ValidationError
from .structural_scene3d import Strict
from .physical_behavior import Id,DerivedState,expression_ir,MATH_FUNCTIONS
from .mechanism_compiler import (MechanismGraph,MechanismCompileError,audit_mechanism_declaration,
    compile_mechanism,Relation,LinearActuator,PrismaticSlider,PassiveJoint)
from pydantic import TypeAdapter

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def evaluate_numeric_ir(ir,values):
    """Interpret the existing restricted numeric AST, never eval or exec."""
    k=ir[0]
    if k=="num":result=ir[1]
    elif k=="var":result={"pi":math.pi,"e":math.e,**values}[ir[1]]
    elif k=="un":
        v=evaluate_numeric_ir(ir[2],values);result=v if ir[1]=="+" else -v
    elif k=="bin":
        x,y=(evaluate_numeric_ir(i,values) for i in ir[2:4])
        if ir[1]=="**" and abs(y)>64:raise ValueError("Audit exponent exceeds numeric budget")
        result={"+":operator.add,"-":operator.sub,"*":operator.mul,"/":operator.truediv,"**":operator.pow,"%":operator.mod}[ir[1]](x,y)
    elif k=="call":
        name=ir[1]
        if name not in MATH_FUNCTIONS:raise ValueError("Unsupported math operation")
        fn={"abs":abs,"min":min,"max":max}.get(name) or getattr(math,name)
        result=fn(*(evaluate_numeric_ir(i,values) for i in ir[2:]))
    else:raise ValueError("Unsupported numeric IR")
    if not isinstance(result,(int,float)) or not math.isfinite(result) or abs(result)>1e12:raise ValueError("Nonfinite or excessive numeric result")
    return float(result)

def state_sampler(raw):
    """Evaluate the same normalized/physical clock as the existing JS runtime."""
    states=raw.get("state_variables",[]);derived=raw.get("governing_equations",[])
    def sample(p):
        vals={}
        for s in states:
            lo,hi=s["domain"]
            if raw.get("clock_mode","normalized_domain")!="physical_time":x=lo+(hi-lo)*p
            else:
                rate=s["rate_per_second"];x=(hi if rate<0 else lo)+rate*raw.get("duration_seconds",1)*p
                if s["cyclic"]:
                    mod=(x-lo)%(hi-lo);x=(lo if rate<0 else hi) if p==1 and abs(mod)<1e-10 else lo+mod
                else:x=min(hi,max(lo,x))
            vals[s["id"]]=x
        pending=list(derived)
        while pending:
            ready=[s for s in pending if set(s["inputs"])<=vals.keys()]
            if not ready:break
            for s in ready:
                try:vals[s["id"]]=evaluate_numeric_ir(expression_ir(s["expression"],s["inputs"]),vals)
                except (ValueError,ArithmeticError,KeyError,TypeError):pass
                pending.remove(s)
        return vals
    return sample

def source_stage_audit(raw,source,frames,parents,tolerance=1e-7):
    """Sample declared commands at 81 phases and all stage boundaries.
    Stage exclusivity is advisory unless explicitly established by source;
    a held nonzero grip can be physically valid outside its movement window.
    """
    if source is None:return {"findings":[],"sample_count":0,"status":"source_unavailable"}
    source=source.model_dump(mode="json") if hasattr(source,"model_dump") else source
    findings=[];rs=raw.get("relationships",[]);by=defaultdict(list)
    for r in rs:
        if isinstance(r,dict) and r.get("component_id"):by[r["component_id"]].append(r)
    def add(code,ids,detail,**evidence):
        findings.append({"code":code,"relationship_ids":ids,"severity":"review","detail":detail,"evidence":evidence})
    windows=defaultdict(list);global_actions=set()
    for r in source.get("global_requirements",[]):
        if r.get("source_basis")!="background":global_actions.add((r.get("component_id"),r.get("action_family")))
    for stage in source.get("stages",[]):
        win=stage.get("phase_window")
        if not win:continue
        for req in stage.get("requirements",[]):
            if req.get("source_basis")!="background":windows[(req.get("component_id"),req.get("action_family"))].append((list(win),req))
    phases=sorted({i/80 for i in range(81)}|{float(x) for entries in windows.values() for win,_ in entries for x in win})
    sampler=state_sampler(raw)
    vals={}
    for p in phases:
        try:vals[p]=sampler(p)
        except (ValueError,ArithmeticError,KeyError,TypeError):vals[p]={}
    for (body,action),entries in windows.items():
        if not body or action=="static_condition":continue
        candidates=by[body];wins=[win for win,_ in entries]
        if action=="transport" and not any(r.get("kind")=="transport_path" for r in candidates):
            add("source_missing_relationship",[],"Source requires transport but no transport relationship is declared.",component_id=body,allowed_kinds=["transport_path"],requirement_ids=[r["id"] for _,r in entries])
        if action=="deformation" and not any(r.get("kind") in ("deformation_field","elastic_member") or (r.get("kind") in ("prescribed_motion","continuous_stage_motion") and str(r.get("channel","")).startswith("scale.")) for r in candidates):
            add("source_missing_relationship",[],"Source requires deformation but no deformation relationship is declared.",component_id=body,allowed_kinds=["deformation_field","elastic_member"],requirement_ids=[r["id"] for _,r in entries])
        if action not in ("articulation","appearance") or (body,action) in global_actions:continue
        for r in candidates:
            kind=r.get("kind")
            if action=="appearance" and kind!="visual_indicator":continue
            if action=="articulation" and kind not in ("linear_actuator","continuous_stage_motion","prescribed_motion"):continue
            try:
                if kind in ("linear_actuator","prescribed_motion"):
                    ir=expression_ir(r["expression"],r["inputs"])
                    samples=[evaluate_numeric_ir(ir,vals[p]) for p in phases]
                    # For rest-relative linear displacement zero is the
                    # declared inactive reference. For arbitrary position
                    # expressions only flag movement outside, not a held pose.
                    baseline=0. if kind=="linear_actuator" and r.get("reference","assembled_rest")=="assembled_rest" else samples[0]
                else:
                    samples=[]
                    for p in phases:
                        coordinate=p if r.get("coordinate_space")=="normalized_progress" else vals[p][r["state_id"]]
                        match=next(((lo,hi) for lo,hi in r["active_intervals"] if lo<=coordinate<=hi),None)
                        if kind=="visual_indicator":samples.append(float(match is not None))
                        else:
                            q=0. if match is None else 1-abs(2*(coordinate-match[0])/(match[1]-match[0])-1)
                            samples.append(r["rest_value"]+(r["active_value"]-r["rest_value"])*q*q*(3-2*q))
                    baseline=0. if kind=="visual_indicator" else r["rest_value"]
                inside=[i for i,p in enumerate(phases) if any(lo<=p<=hi for lo,hi in wins)]
                outside=[i for i,p in enumerate(phases) if not any(lo-1e-12<=p<=hi+1e-12 for lo,hi in wins)]
                outside_motion=max((abs(samples[i]-samples[i-1]) for i in outside if i>0 and i-1 in outside),default=0.)
                outside_offset=max((abs(samples[i]-baseline) for i in outside),default=0.)
                if outside_motion>tolerance or (kind=="visual_indicator" and outside_offset>tolerance):
                    add("source_stage_window_leak",[r["id"]],"Command varies or is active outside source action windows; check whether out-of-window movement/activation is justified.",component_id=body,windows=wins,outside_step_change=outside_motion,outside_offset=outside_offset,sample_count=len(phases),requirement_ids=[q["id"] for _,q in entries])
                if inside and max(abs(samples[i]-baseline) for i in inside)<=tolerance:
                    add("source_stage_motion_missing",[r["id"]],"No sampled command excursion in source action window.",component_id=body,windows=wins)
            except (ValueError,ArithmeticError,KeyError,TypeError) as exc:
                add("source_timing_unresolved",[r["id"]],"Command could not be sampled; retain explicit timing uncertainty.",component_id=body,reason=str(exc))
    # Use numeric rotation floors only when the source contract supplies them.
    reqs=[(None,r) for r in source.get("global_requirements",[])]+[(s.get("phase_window"),r) for s in source.get("stages",[]) for r in s.get("requirements",[])]
    for win,req in reqs:
        if req.get("source_basis")=="background" or req.get("metric")!="rotation_travel_rad" or req.get("minimum_rotation_rad") is None:continue
        for r in by[req.get("component_id")]:
            if r.get("kind")!="rotary_actuator":continue
            try:
                phase=[p for p in phases if win is None or win[0]<=p<=win[1]]
                ratio=r["angle_per_state_unit"]*(math.pi/180 if r["angle_unit"]=="deg" else 1.)
                angles=[vals[p][r["angle_state_id"]]*ratio for p in phase]
                travel=sum(abs(b-a) for a,b in zip(angles,angles[1:]))
                if travel+tolerance<req["minimum_rotation_rad"]:add("source_rotation_shortfall",[r["id"]],"Commanded angular travel is below explicit source minimum.",requirement_id=req["id"],minimum_rad=req["minimum_rotation_rad"],sampled_travel_rad=travel)
            except (KeyError,TypeError):pass
    return {"findings":findings,"sample_count":len(phases),"status":"sampled_commands_only","limitations":"Not continuous-time proof, measured motion, or proof that every unlisted stage requires a closed/neutral state."}

def full_audit(raw,graph,frames,source=None):
    report=audit_mechanism_declaration(raw,graph,frames)
    timing=source_stage_audit(raw,source,frames,{p.id:p.parent_id for p in graph.parts})
    # Independently validate expressions in actuator declarations even if
    # another schema item prevents the existing compiler from lowering.
    extra=[]
    for r in raw.get("relationships",[]):
        if isinstance(r,dict) and r.get("kind") in ("linear_actuator","prescribed_motion","deformation_field"):
            try:expression_ir(r["expression"],r["inputs"]+(["x","y","z"] if r["kind"]=="deformation_field" else []))
            except (ValueError,KeyError,TypeError) as e:extra.append({"code":"relationship_expression_error","relationship_ids":[r.get("id")],"severity":"error","detail":str(e),"evidence":{}})
    report["findings"].extend(extra+timing["findings"]);report["source_timing"]=timing
    report["error_count"]=sum(x["severity"]=="error" for x in report["findings"])
    report["review_count"]=sum(x["severity"]=="review" for x in report["findings"])
    return report

def normalize_declaration(raw,graph,frames,source=None):
    """Reversible candidate normalization with exact before/after evidence.
    Only equivalent clocks and a topology-proven single-driver link/guide
    candidate are eligible. No deletion of joint IDs or geometry changes.
    """
    original=copy.deepcopy(raw);out=copy.deepcopy(raw);edits=[]
    states={x.get("id"):x for x in out.get("state_variables",[]) if isinstance(x,dict)}
    for r in out.get("relationships",[]):
        if not isinstance(r,dict):continue
        state=states.get(r.get("state_id"),{})
        if r.get("kind") in ("visual_indicator","continuous_stage_motion") and r.get("coordinate_space")=="normalized_progress" and r.get("state_id") is not None and out.get("clock_mode","normalized_domain")=="normalized_domain" and isinstance(state.get("domain"),(list,tuple)) and tuple(state["domain"])==(0,1) and state.get("unit")=="normalized":
            before=copy.deepcopy(r);r["state_id"]=None
            edits.append({"operation":"equivalent_clock_normalization","relationship_id":r["id"],"before":before,"after":copy.deepcopy(r)})
    audit=full_audit(out,graph,frames,source)
    by={r.get("id"):r for r in out.get("relationships",[]) if isinstance(r,dict)}
    remove=set()
    # Exactly one driver and one follower drive in the observed two-pin
    # topology. Reject candidate deletion when extra incident joints or
    # independent source rotation/actuation requirements remain ambiguous.
    for row in audit["findings"]:
        if row["code"]!="independent_linked_follower_actuation":continue
        ids=row["relationship_ids"];selected=[by[i] for i in ids if i in by]
        actuator=[r for r in selected if r.get("kind")=="linear_actuator"]
        driver=[r for r in selected if r.get("kind")=="rotary_actuator"]
        sliders=[r for r in selected if r.get("kind")=="prismatic_slider"]
        if len(actuator)!=1 or len(driver)!=1 or len(sliders)!=1 or actuator[0].get("slider_id")!=sliders[0].get("id"):continue
        target=actuator[0].get("component_id")
        # Retain independently driven components unless the source contract
        # identifies their role as translation/articulation without a
        # separately required rotation or deformation.
        s=source.model_dump(mode="json") if hasattr(source,"model_dump") else source or {}
        reqs=[q for st in s.get("stages",[]) for q in st.get("requirements",[])]+s.get("global_requirements",[])
        role={q.get("action_family") for q in reqs if q.get("component_id")==target and q.get("source_basis")!="background"}
        if not role or not role<={"translation","articulation","static_condition"}:continue
        if sum(r.get("component_id")==target and r.get("kind") in ("linear_actuator","rotary_actuator","prescribed_motion","continuous_stage_motion") for r in by.values())!=1:continue
        # This is an explicit reversible topology alternative, not evidence
        # the actual source has no second actuator. Keep complete removed item.
        remove.add(actuator[0]["id"]);edits.append({"operation":"single_driver_coupled_follower_candidate","relationship_id":actuator[0]["id"],"before":copy.deepcopy(actuator[0]),"after":None,"evidence":row,"source_action_families":sorted(role)})
    out["relationships"]=[r for r in out.get("relationships",[]) if not isinstance(r,dict) or r.get("id") not in remove]
    return out,{"before_sha256":digest(original),"after_sha256":digest(out),"edits":edits,"candidate_only":True}

class DeclarationRepairPatch(Strict):
    relationship_replacements:list[dict]=Field(default_factory=list,max_length=96)
    equation_replacements:list[dict]=Field(default_factory=list,max_length=48)
    relationship_additions:list[dict]=Field(default_factory=list,max_length=48)
    new_anchors:list[dict]=Field(default_factory=list,max_length=64)
    reparent_requests:list[dict]=Field(default_factory=list,max_length=32)

def repair_scope(raw,audit,graph):
    rels={r.get("id"):r for r in raw.get("relationships",[]) if isinstance(r,dict)}
    eqs=raw.get("governing_equations",[]);ids=set();equations=set();additions=set();owners=set()
    anchors={a.id:p.id for p in graph.parts for a in p.named_anchors}
    for row in audit["findings"]:
        ids.update(i for i in row["relationship_ids"] if i in rels)
        ev=row["evidence"];loc=ev.get("location",[])
        if len(loc)>1 and loc[0]=="governing_equations" and isinstance(loc[1],int) and loc[1]<len(eqs) and isinstance(eqs[loc[1]],dict):equations.add(eqs[loc[1]].get("id"))
        if row["code"]=="source_missing_relationship":
            additions.update((ev["component_id"],k) for k in ev["allowed_kinds"]);owners.add(ev["component_id"])
        owners.update(anchors[x] for x in ev.get("anchor_ids",[]) if x in anchors)
    for i in ids:
        r=rels[i]
        if r.get("component_id"):owners.add(r["component_id"])
        for k,v in r.items():
            if k.endswith("anchor_id") and isinstance(v,str) and v in anchors:owners.add(anchors[v])
            if k.endswith("anchor_ids") and isinstance(v,list):owners.update(anchors[x] for x in v if isinstance(x,str) and x in anchors)
    return {"implicated_relationship_ids":sorted(ids),"implicated_equation_ids":sorted(x for x in equations if x),"allowed_additions":[list(x) for x in sorted(additions)],"allowed_spatial_owner_ids":sorted(owners)}

def apply_scoped_repair(raw,patch,scope):
    """Replace only scoped items; reject the complete patch on any violation.
    Unaffected items are compared as canonical JSON digests, never reauthored.
    """
    patch=patch if isinstance(patch,DeclarationRepairPatch) else DeclarationRepairPatch.model_validate(patch)
    out=copy.deepcopy(raw);edits=[]
    all_ids={r.get("id") for k in ("relationships","governing_equations","state_variables") for r in raw.get(k,[]) if isinstance(r,dict)}
    for key,items,allowed in (("relationships",patch.relationship_replacements,scope["implicated_relationship_ids"]),("governing_equations",patch.equation_replacements,scope["implicated_equation_ids"])):
        before=out.get(key,[]);index={r.get("id"):i for i,r in enumerate(before) if isinstance(r,dict)}
        seen=set()
        for item in items:
            ident=item.get("id")
            if ident not in allowed or ident not in index or ident in seen:raise MechanismCompileError("Out-of-scope or duplicate replacement: "+str(ident))
            seen.add(ident);old=before[index[ident]]
            if key=="relationships":
                parsed=TypeAdapter(Relation).validate_python(item)
                if old.get("kind") in ("pin_joint","revolute_joint") and not isinstance(parsed,PassiveJoint):raise MechanismCompileError("Cannot replace a physical joint with a non-joint")
                if old.get("component_id") is not None and item.get("component_id")!=old["component_id"]:raise MechanismCompileError("Replacement cannot change body ownership")
            else:DerivedState.model_validate(item)
            before[index[ident]]=copy.deepcopy(item);edits.append({"operation":"replace","collection":key,"id":ident,"before_sha256":digest(old),"after_sha256":digest(item)})
    for item in patch.relationship_additions:
        ident=item.get("id")
        if ident in all_ids or [item.get("component_id"),item.get("kind")] not in scope["allowed_additions"]:raise MechanismCompileError("Out-of-scope addition: "+str(ident))
        TypeAdapter(Relation).validate_python(item);out.setdefault("relationships",[]).append(copy.deepcopy(item));all_ids.add(ident)
        edits.append({"operation":"add","id":ident})
    # Geometry can only change via explicit, separately reconciled interface
    # requests. No anchor overwrite or arbitrary body motion here.
    from .spatial_interfaces import NewAnchor,ReparentRequest
    interfaces=out.setdefault("proposed_spatial_interfaces",{})
    for key,items,schema in (("new_anchors",patch.new_anchors,NewAnchor),("reparent_requests",patch.reparent_requests,ReparentRequest)):
        existing=interfaces.setdefault(key,[]);id_field="id" if key=="new_anchors" else "component_id"
        known={x[id_field] for x in existing}
        for item in items:
            schema.model_validate(item)
            if item.get("component_id") not in scope["allowed_spatial_owner_ids"] or item[id_field] in known or not item.get("justification","").strip():raise MechanismCompileError("Out-of-scope or duplicate interface request")
            existing.append(copy.deepcopy(item));known.add(item[id_field]);edits.append({"operation":key,"id":item[id_field]})
    locked={}
    for key,allowed in (("relationships",scope["implicated_relationship_ids"]),("governing_equations",scope["implicated_equation_ids"]),("state_variables",[])):
        prev={r["id"]:digest(r) for r in raw.get(key,[]) if isinstance(r,dict) and "id" in r and r["id"] not in allowed}
        after={r["id"]:digest(r) for r in out.get(key,[]) if isinstance(r,dict) and "id" in r}
        if any(after.get(i)!=v for i,v in prev.items()):raise MechanismCompileError("Collateral mutation")
        locked[key]=prev
    return out,{"before_sha256":digest(raw),"after_sha256":digest(out),"edits":edits,"preserved_item_sha256":locked}

def repair_transaction(raw,patch,scope,graph,frames,source,before):
    try:
        candidate,receipt=apply_scoped_repair(raw,patch,scope)
        after=full_audit(candidate,graph,frames,source)
        def keys(report):return {(r["code"],tuple(sorted(str(i) for i in r["relationship_ids"])),str(r["evidence"].get("location",[]))) for r in report["findings"] if r["severity"]=="error" and r["code"]!="lowering_error"}
        new=keys(after)-keys(before)
        if new or after["error_count"]>before["error_count"] or after["review_count"]>before["review_count"]:
            return raw, before,{**receipt,"committed":False,"rollback_reason":"New error identity or increased error/review count","new_errors":sorted(new),"proposed_audit":after}
        return candidate,after,{**receipt,"committed":True}
    except (ValueError,KeyError,TypeError) as exc:
        return raw,before,{"committed":False,"before_sha256":digest(raw),"after_sha256":digest(raw),"rollback_reason":str(exc)}
