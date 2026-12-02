"""Typed cross-collection reference inventory and bounded repair transactions.

No name-based physical binding guesses. Proposed anchors are provisional until
the canonical spatial reconciliation accepts them. Historical inputs are immutable.
"""
from copy import deepcopy
from difflib import get_close_matches

def inventory(raw, components, anchors):
    symbols={k:{} for k in ("component","anchor","state","constraint","event")}
    for c in components:symbols["component"][c]={"id":c}
    for a in anchors:symbols["anchor"][a["id"]]=a
    for collection,kind in (("state_variables","state"),("derived_state_variables","state"),("constraints","constraint"),("events","event")):
        for actor in raw.get(collection,[]):
            if isinstance(actor,dict) and isinstance(actor.get("id"),str):
                symbols[kind][actor["id"]]=actor
    return symbols

def reference_graph(raw,components,anchors,include_proposals=False):
    """Inventory every executable binding, with namespace and exact source path."""
    symbols=inventory(raw,components,anchors)
    provisional=[]
    if include_proposals:
        for a in (raw.get("proposed_spatial_interfaces") or {}).get("new_anchors",[]):
            if a.get("id") not in symbols["anchor"] and a.get("component_id") in symbols["component"] and a.get("justification","").strip():
                symbols["anchor"][a["id"]]=a;provisional.append(a["id"])
    edges=[]
    def add(collection,owner,field,value,kind,required_type=None):
        if value is None:return
        allowed=symbols[kind]
        valid=sorted(k for k,v in allowed.items() if required_type is None or v.get("type")==required_type)
        exists=isinstance(value,str) and value in valid
        row={"collection":collection,"owner":owner,"field":field,"value":value,"namespace":kind,"required_type":required_type,"resolved":exists}
        if not exists:
            row.update(allowed_ids=valid,suggestions=get_close_matches(str(value),valid,n=5,cutoff=.45),
                       other_namespaces=sorted(k for k,v in symbols.items() if isinstance(value,str) and value in v and k!=kind))
        edges.append(row)
    for a in symbols["anchor"].values():add("anchors",a["id"],"component_id",a.get("component_id"),"component")
    for group in ("derived_state_variables","constraints","events"):
        for actor in raw.get(group,[]):
            if not isinstance(actor,dict) or not isinstance(actor.get("id"),str):continue
            i=actor["id"];p=actor.get("params") or actor.get("effect_params") or {};kind=actor.get("type",actor.get("effect"))
            def ref(field,value,ns,required=None):add(group,i,field,value,ns,required)
            if group=="derived_state_variables":
                for v in actor.get("inputs",[]):ref("inputs",v,"state")
                continue
            ref("target_component_id",actor.get("target_component_id"),"component")
            for v in actor.get("depends_on",[]):ref("depends_on",v,"constraint")
            ref("state_var_id",actor.get("state_var_id"),"state")
            ref("params.state_var_id",p.get("state_var_id"),"state")
            for v in p.get("inputs",[]):ref("params.inputs",v,"state")
            for v in (actor.get("predicate") or {}).get("inputs",[]):ref("predicate.inputs",v,"state")
            for k in ("guide_origin","target_anchor_id","driver_anchor_id","anchor_a_id","anchor_b_id"):
                ref("params."+k,p.get(k),"anchor")
            for v in p.get("waypoint_anchor_ids",[]):ref("params.waypoint_anchor_ids",v,"anchor")
            for k in ("gate_event_id","event_id"):ref("params."+k,p.get(k),"event")
            if kind=="particle_flow":ref("effect_params.transport_id",p.get("transport_id"),"constraint","directed_transport")
    return {"symbols":{k:sorted(v) for k,v in symbols.items()},"edges":edges,
            "unresolved":[x for x in edges if not x["resolved"]],"provisional_anchor_ids":sorted(provisional)}

def repair_clusters(graph):
    """Connected missing symbols and their immediate typed readers/writers.
    Do not expand through the common clock or shared static support."""
    edges=graph["edges"];bad=graph["unresolved"]
    groups=[]
    for seed in bad:
        actors={(seed["collection"],seed["owner"])}
        missing={(seed["namespace"],seed["value"])}
        changed=True
        while changed:
            old=(len(actors),len(missing))
            for e in edges:
                actor=(e["collection"],e["owner"]);symbol=(e["namespace"],e["value"])
                if not e["resolved"] and (actor in actors or symbol in missing):
                    actors.add(actor);missing.add(symbol)
                # Include transport producer and its gating event together.
                if e["field"]=="effect_params.transport_id" and (actor in actors or ("constraints",e["value"]) in actors):
                    actors.add(actor);actors.add(("constraints",e["value"]))
                if e["field"]=="params.gate_event_id" and (actor in actors or ("events",e["value"]) in actors):
                    actors.add(actor);actors.add(("events",e["value"]))
            changed=old!=(len(actors),len(missing))
        row={"actors":[{"collection":g,"id":i} for g,i in sorted(actors)],"missing_symbols":[{"namespace":n,"id":i} for n,i in sorted(missing)],
             "unresolved":[e for e in bad if (e["collection"],e["owner"]) in actors]}
        if row not in groups:groups.append(row)
    return groups

def binding_delta(before,after):
    key=lambda e:(e["collection"],e["owner"],e["field"],e["namespace"],e["value"])
    old={key(e) for e in before["unresolved"]}
    return {"introduced":[e for e in after["unresolved"] if key(e) not in old],
            "remaining":after["unresolved"],"resolved_count":len(old-{key(e) for e in after["unresolved"]})}

def transaction_scope(scope,raw,graph):
    out=deepcopy(scope);clusters=repair_clusters(graph)
    ids={g:{x.get("id") for x in raw.get(g,[]) if isinstance(x,dict)} for g in out["ids"]}
    for group in clusters:
        for a in group["actors"]:
            g,i=a["collection"],a["id"]
            if g in ids and i in ids[g] and i not in out["ids"][g]:out["ids"][g].append(i)
    out["typed_reference_repair_clusters"]=clusters
    return out

def action_mapping(raw,contract,pages):
    """Map source-linked physical action to required observable channels.
    Never infer a displacement amplitude, axis or an opening trajectory from a name.
    Legacy open/closed wording is a review cue, not automatic source truth."""
    import re
    if contract is None:return []
    rows=[]
    for stage,req in [(None,r) for r in contract.global_requirements]+[(s,r) for s in contract.stages for r in s.requirements]:
        if req.source_page not in pages or req.source_basis=="background":continue
        family=req.action_family;basis="typed_source_requirement"
        if family in ("appearance","unspecified") and re.search(r"\b(open(?:s|ing)?|clos(?:ed|es|ing|ure)?|shut(?:s|ting)?)\b",req.expected.lower()):
            family="articulation";basis="source_wording_requires_review"
        if family not in ("articulation","translation","rotation","deformation"):continue
        for e in raw.get("events",[]):
            if e.get("target_component_id")!=req.component_id or e.get("effect")!="visibility_toggle":continue
            channels={"articulation":["position","rotation"],"translation":["position"],"rotation":["rotation"],"deformation":["geometry.position","scale"]}[family]
            rows.append({"event_id":e["id"],"target_component_id":req.component_id,"requirement_id":req.id,"source_page":req.source_page,
                         "source_location":req.source_location,"phase_window":stage.phase_window if stage else None,
                         "action_family":family,"classification_basis":basis,"required_channels":channels,
                         "candidate_primitives":["custom_property:smoothstep_pulse","custom_expression","guided_translation","driven_rotation","spatial_expression"],
                         "status":"requires_source_grounded_motion_parameters","hint":"Preserve ID, phase and geometry. If source describes a physical moving solid, replace visibility with a source-justified continuous transform or deformation. Establish axis, magnitude and rest/active pose from source or documented schematic approximation; do not invent them."})
    return rows

def infer_coupled_groups(raw,frames,parents):
    """Promote only unambiguous existing link-projection relationships.
    Confirm measured rigid span and preserve the analytic branch every phase.
    Explicit groups and unsupported/ambiguous relationships remain untouched."""
    import math
    from collections import Counter
    out=deepcopy(raw);actors=out.get("constraints",[]);anchors={a["id"]:a for a in out.get("anchors",[])}
    world={f["id"]:f.get("matrix_world") for f in frames}
    writes=Counter(a.get("target_component_id") for a in actors)
    writes.update(e.get("target_component_id") for e in out.get("events",[]) if e.get("effect")=="custom_property" and (e.get("effect_params") or {}).get("property","").split(".")[0] in ("position","rotation","scale"))
    used={a.get("params",{}).get("loop_group") for a in actors};records=[]
    def ancestry(x):
        seen=set()
        while x is not None and x not in seen:
            seen.add(x);x=parents.get(x)
        return seen
    def position(owner,p):
        m=world.get(owner)
        if not isinstance(m,list) or len(m)!=16:return None
        return [sum(m[k*4+i]*p[k] for k in range(3))+m[12+i] for i in range(3)]
    for guide in actors:
        p=guide.get("params",{})
        if guide.get("type")!="guided_translation" or p.get("mode")!="link_projection":continue
        follower=guide["target_component_id"];driver=p.get("driver_anchor_id");tip=p.get("target_anchor_id");origin=p.get("guide_origin")
        if not all(x in anchors for x in (driver,tip,origin)):continue
        driver_owner=anchors[driver]["component_id"]
        if anchors[tip]["component_id"]!=follower or driver_owner==follower:continue
        if not any(c.get("type") in ("driven_rotation","guided_translation","custom_expression") and c.get("target_component_id") in ancestry(driver_owner) for c in actors):continue
        options=[c for c in actors if c.get("type")=="two_anchor_connection" and c["params"].get("stretch_mode","rigid")=="rigid" and not c["params"].get("loop_group") and {c["params"].get("anchor_a_id"),c["params"].get("anchor_b_id")}=={driver,tip}]
        if len(options)!=1:continue
        bridge=options[0];link=bridge["target_component_id"];b=bridge["params"];owners={follower,link}
        if driver_owner==link or any(writes[x]!=1 for x in owners) or any((ancestry(x)-{x})&owners for x in owners) or ancestry(anchors[origin]["component_id"])&owners or ancestry(driver_owner)&owners:continue
        x=position(link,b["local_endpoint_a"]);y=position(link,b["local_endpoint_b"])
        if x is None or y is None:continue
        length=math.dist(x,y)
        if not math.isclose(length,p["link_length"],rel_tol=1e-8,abs_tol=1e-8):continue
        # A third moving interface on the connector/follower is outside the point-network model.
        used_anchors={e["value"] for e in reference_graph(out,parents,out["anchors"])["edges"] if e["namespace"]=="anchor"}
        if any(a["id"] in used_anchors and a["component_id"]==link and not any(math.dist(a["local_point"],q)<=1e-8 for q in (b["local_endpoint_a"],b["local_endpoint_b"])) for a in anchors.values()):continue
        if any(a["id"] in used_anchors and a["component_id"]==follower and math.dist(a["local_point"],anchors[tip]["local_point"])>1e-8 for a in anchors.values()):continue
        gid="auto_"+guide["id"][:38];suffix=0
        while gid in used:suffix+=1;gid="auto_"+guide["id"][:34]+"_"+str(suffix)
        used.add(gid)
        # Keep original analytic seed contract in the new mode, including branch.
        guide["params"]={k:v for k,v in p.items() if k not in ("mode","link_length","branch","driver_anchor_id")}
        guide["params"].update(mode="closed_loop",loop_group=gid,projection_seed={"driver_anchor_id":driver,"link_length":length,"branch":p.get("branch",1)})
        b["loop_group"]=gid
        records.append({"loop_group":gid,"constraint_ids":[guide["id"],bridge["id"]],"driver_anchor_id":driver,"target_anchor_id":tip,"measured_rigid_span":length,"original_projection":deepcopy(p),"status":"inferred_compatible_projection"})
    return out,records
