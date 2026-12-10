"""Explicit component selection and compatible source assembly.
No subject templates, no registration of unrelated meshes, no invented geometry.
The agent chooses scientific identities; the existing source importer constructs
the scene in its original common frame and verifies source provenance."""
from app.scientific_tool_contract import resolve_id,resolve_list,normalize_limits

def selected_ids(args,atlas,molecules,loaded):
    if not isinstance(args,dict):raise ValueError("Selection must be an object")
    args=normalize_limits(args)
    reason=args.get("reason")
    if not isinstance(reason,str) or not reason.strip() or len(reason)>2000:raise ValueError("Explain scientific relevance of chosen components")
    # A base is an exact previously inspected or loaded selection, never a guessed model.
    base=args.get("base_id")
    members=[]
    if base is not None:
        base=resolve_id(base,[*atlas.inspected,*molecules.inspected])
        if base in atlas.inspected:members=[r["id"] for r in atlas.inspected[base]]
        else:members=[base]
    extras=args.get("component_ids",[])
    known=[*atlas.seen,*molecules.seen]
    if extras:members=list(dict.fromkeys(members+resolve_list(extras,known)))
    if not 1<=len(members)<=12:raise ValueError("Select 1–12 explicit returned components")
    if any(i not in known for i in members):raise ValueError("Unknown source component")
    sources={atlas.seen[i]["source"] if i in atlas.seen else "PubChem" for i in members}
    # Exact source frame is enforced again by ExternalDiscovery.inspect and load.
    # Independent molecular conformers and unrelated STL files have no shared frame.
    if len(sources)!=1 or (len(members)>1 and sources!={"BodyParts3D"}):
        raise ValueError("No verified common coordinate frame; retain independent references rather than fusing them")
    return {"members":members,"source":next(iter(sources)),"base_id":base,"reason":reason,"edits_needed":args["edits_needed"]}

def inspect_selection(args,atlas,molecules,loaded):
    plan=selected_ids(args,atlas,molecules,loaded)
    if plan["source"]=="PubChem":
        provider=molecules
        mid=plan["members"][0]
        metadata=provider.inspect(mid) if mid not in provider.inspected else {"id":mid}
    else:
        provider=atlas
        # Rebuild the union from original source meshes, not normalized GLB scenes.
        metadata=provider.inspect(plan["members"])
        mid=metadata["id"]
    if mid not in provider.inspected:raise ValueError("Inspection did not register source identity")
    return plan,provider,mid,metadata

def selection_receipt(plan,inventory):
    parts=inventory.get("retrieval",{}).get("components",[])
    if plan["source"]=="PubChem":
        if inventory.get("retrieval",{}).get("id")!=plan["members"][0]:raise ValueError("Compound identity mismatch")
    else:
        if {r["source_id"] for r in parts}!=set(plan["members"]):raise ValueError("Assembly membership mismatch")
    if not inventory.get("external_static") or not parts:raise ValueError("Expected verified static geometry")
    return {"base_id":plan["base_id"],"source":plan["source"],"members":plan["members"],"reason":plan["reason"],"missing":plan["edits_needed"],"scope":"Exact selected source geometry; common-frame composition only. No physical simulation or independent scientific certification."}
