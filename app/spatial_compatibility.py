"""General spatial contract compilation before any motion is authored.

Rename colliding identifiers, not coordinates. Fill absent physical geometry
only with source-grounded proposals; existing mesh definitions remain locked.
"""
from collections import Counter
from hashlib import sha256
from .structural_scene3d import (Graph,anchor_inventory,assembly_yield,
    EmptyGeometryPatch,merge_empty_geometry,assemble_payload)

def spatial_diagnostics(plan,graph):
    counts=Counter(a.id for p in graph.parts for a in p.named_anchors)
    audit=assembly_yield(plan,graph)
    return {"empty_physical_ids":audit["empty_physical_component_ids"],
            "missing_ids":audit["missing_ids"],
            "duplicate_anchors":{k:[{"owner":p.id,"local_point":list(a.local_point)} for p in graph.parts for a in p.named_anchors if a.id==k] for k,n in counts.items() if n>1},
            "dependency_valid":audit["spatial_dependency_valid"] if "spatial_dependency_valid" in audit else audit.get("dependency_order_valid")}

def namespace_anchors(graph):
    if graph.motion_code.strip():raise ValueError("Anchor identity repair must precede motion authorship")
    data=graph.model_dump(mode="json")
    counts=Counter(a.id for p in graph.parts for a in p.named_anchors)
    reserved=set(counts)
    edits=[]
    for p in data["parts"]:
        local=Counter(a["id"] for a in p["named_anchors"])
        if any(v>1 for v in local.values()):
            raise ValueError("Ambiguous duplicate anchor on one owner: "+p["id"])
        for a in p["named_anchors"]:
            old=a["id"]
            if counts[old]<2:continue
            seed=p["id"]+"_"+old
            name=seed if len(seed)<=48 and seed not in reserved else seed[:35]+"_"+sha256(seed.encode()).hexdigest()[:12]
            salt=0
            while name in reserved:
                salt+=1;name=seed[:35]+"_"+sha256((seed+str(salt)).encode()).hexdigest()[:12]
            reserved.add(name)
            a["id"]=name
            edits.append({"owner":p["id"],"original":old,"canonical":name,"local_point":a["local_point"]})
    result=Graph.model_validate(data)
    anchor_inventory(result)
    return result,edits

def fill_empty_parts(plan,graph,raw):
    return merge_empty_geometry(plan,graph,EmptyGeometryPatch.model_validate(raw))

def compile_spatial_contract(plan,graph):
    return assemble_payload(plan,graph),anchor_inventory(graph)
