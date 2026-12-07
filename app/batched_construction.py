"""Experimental source-to-layout-to-components construction.
One shared assembly plan owns interfaces. Geometry calls construct disjoint
components from source evidence; no subject rules, templates or post-hoc mesh
replacement. The existing isolated worker and motion compiler stay unchanged.
"""
import json
from .structural_scene3d import Graph,Part,order

def layout_candidate(raw,plan):
    if not isinstance(raw,dict):raise ValueError("Layout must be an object")
    graph=Graph.model_validate({**raw,"motion_code":""})
    ids={p.id for p in graph.parts}
    expected={c.id for c in plan.components}
    if not expected<=ids:raise ValueError("Layout missing component IDs: "+str(sorted(expected-ids)))
    if len(ids)!=len(graph.parts):raise ValueError("Duplicate part IDs")
    if any(p.shapes or p.module_code.strip() for p in graph.parts):
        raise ValueError("Layout contains executable geometry; construct geometry in the next stage")
    discoveries={d.id for d in graph.discovered_components}
    if any(p.id not in expected|discoveries and not p.helper for p in graph.parts):
        raise ValueError("Undeclared physical entry")
    rows={p.id:p for p in graph.parts}
    order(rows,lambda k:[x for x in (rows[k].parent_id,rows[k].attachment.target_id if rows[k].attachment else None) if x is not None])
    return graph

def geometry_delta(raw,layout,ids):
    if not isinstance(raw,dict) or set(raw)!={"components"} or not isinstance(raw["components"],list):raise ValueError("Expected components array")
    lookup={p.id:p for p in layout.parts};result={}
    for r in raw["components"]:
        if not isinstance(r,dict) or set(r)!={"id","shapes","module_code","source_basis"}:raise ValueError("Expected id, shapes, module_code and source_basis")
        k=r["id"]
        if k not in ids or k in result:raise ValueError("Unexpected or duplicate component "+str(k))
        if not isinstance(r["source_basis"],str) or not r["source_basis"].strip():raise ValueError("Missing evidence description for "+k)
        part=Part.model_validate({**lookup[k].model_dump(mode="json"),"shapes":r["shapes"],"module_code":r["module_code"]})
        if not(part.shapes or part.module_code.strip()):raise ValueError("No geometry for "+k)
        result[k]=part
    if set(result)!=set(ids):raise ValueError("Missing geometry "+str(sorted(set(ids)-set(result))))
    return result

async def construct_batched(plan,context,ask,geometry_contract):
    def enc(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"))
    schema=Graph.model_json_schema()
    # Explicitly remove code-bearing fields from the layout-only model contract.
    ps=schema["$defs"]["Part"]
    for k in ("shapes","module_code"):ps["properties"].pop(k,None)
    ps["required"]=[k for k in ps.get("required",[]) if k not in ("shapes","module_code")]
    schema["properties"].pop("motion_code",None)
    schema["required"]=[k for k in schema.get("required",[]) if k!="motion_code"]
    prompt=("Plan a coherent scientific assembly from the source and blueprint. Define all component coordinate frames, physical interfaces and real local anchor points. "
            "This is spatial planning only, not drawing. Use exact IDs. Use point placement with explicit paired local coordinates and zero gap for point joints; surface placement only when the actual interface is a surface. "
            "Unattached parts use parent-local offsets. Do not confuse functional edges with parenting. No shapes, module code or motion. Declare justified discoveries and source-sequence lesson steps. "
            "Choose a consistent schematic scale if the source lacks dimensions. SCHEMA "+enc(schema)+"\nBLUEPRINT "+plan.model_dump_json()+"\nSOURCE "+enc(context))
    layout=await ask("assembly_layout",prompt,lambda raw:layout_candidate(raw,plan),7500)
    if layout is None:return None
    physical={c.id for c in plan.components if c.kind=="physical"}|{d.id for d in layout.discovered_components}
    # The entire coordinate/interface context is given to each construction
    # call. Grouping by fixed batch size bounds output, not object complexity.
    todo=[p.id for p in layout.parts if p.id in physical]
    known={c.id:c.model_dump(mode="json") for c in plan.components}
    known.update({d.id:d.model_dump(mode="json") for d in layout.discovered_components})
    full=layout.model_dump(mode="json")
    part_schema=Part.model_json_schema()
    results={}
    for start in range(0,len(todo),3):
        ids=todo[start:start+3]
        prompt=("Construct the actual material geometry of only these components: "+enc(ids)+". Use the original figures and source evidence. "
                "Make recognizable component silhouettes, contours, openings, surface features and thickness where supported. Build each in its already declared local frame and respect its actual named anchors and neighboring interfaces. "
                "Choose the most appropriate executable geometry operations; a simple primitive is fine only when it matches the source. "
                "Each module receives THREE, group, api; no animation, networking, imports, scene or camera changes. "
                "Return exactly {components:[{id,shapes,module_code,source_basis}]}. For procedural geometry set shapes to []; for primitive records use the actual schema. "
                "Do not output or change placements, names, IDs, hierarchy, anchor coordinates, steps or motion. Do not invent measurements. "
                "ACTUAL SHAPE SCHEMA "+enc(part_schema.get("$defs",{}))+"\nGEOMETRY OPERATIONS "+geometry_contract+"\nTARGETS "+enc([known[k] for k in ids])+"\nASSEMBLY "+enc(full)+"\nSOURCE "+enc(context))
        validator=lambda raw,ids=ids:geometry_delta(raw,layout,ids)
        batch=await ask("component_geometry",prompt,validator,8500)
        if batch is None:
            # Retry only the failed batch with exact validator diagnostics;
            # successful batches are never sent for rewriting.
            batch=await ask("component_geometry_repair",prompt+"\nReturn a valid response for the same component IDs; preserve the spatial plan.",validator,8500)
        if batch is None:return None
        results.update(batch)
    data=layout.model_dump(mode="json")
    data["parts"]=[results[p.id].model_dump(mode="json") if p.id in results else p.model_dump(mode="json") for p in layout.parts]
    graph=Graph.model_validate(data)
    return graph,[d.model_dump(mode="json") for d in layout.discovered_components]
