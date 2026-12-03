"""Experimental scene graph contracts. No AI code is executed on the server."""
import json
import copy
from hashlib import sha256
from collections import Counter
from pydantic import ValidationError
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Vec=tuple[float,float,float]
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)

class System(Strict):
    id: str
    name: str
    function: str
    parent_system_id: str|None

class Component(Strict):
    id: str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    name: str
    function: str
    system_id: str
    connects_to: list[str]=Field(default_factory=list,max_length=48)
    source_basis: str
    kind: Literal["physical","assembly","reference"]="physical"
    silhouette_profile: str=Field(default="",max_length=700)
    geometry_intent: Literal["unspecified","simple_primitive","multi_part","curved_profile"]="unspecified"
    origin: Literal["blueprint","constructor_discovered"]="blueprint"
    justification: str=Field(default="",max_length=1000)

def order(nodes,dependencies):
    remaining=set(nodes);done=set();out=[]
    while remaining:
        ready=sorted(n for n in remaining if set(dependencies(n))<=done)
        if not ready:raise ValueError("Missing dependency or cyclic hierarchy")
        out.extend(ready);done.update(ready);remaining.difference_update(ready)
    return out

class Blueprint(Strict):
    systems: list[System]=Field(min_length=1,max_length=24)
    components: list[Component]=Field(min_length=1,max_length=48)
    missing_if_omitted_critique: list[str]=Field(min_length=1,max_length=24)
    assumptions: list[str]=Field(default_factory=list,max_length=12)
    @model_validator(mode="after")
    def hierarchy(self):
        s={x.id:x for x in self.systems};c={x.id:x for x in self.components}
        if len(s)!=len(self.systems) or len(c)!=len(self.components):raise ValueError("Duplicate identifiers")
        order(s,lambda k:[s[k].parent_system_id] if s[k].parent_system_id else [])
        # Functional connections may form loops; they are not transform parents.
        if any(t not in c or t==x.id for x in c.values() for t in x.connects_to):raise ValueError("Unknown or self-referencing functional connection")
        if any(x.system_id not in s for x in c.values()):raise ValueError("Unknown functional system")
        return self

class Shape(Strict):
    kind: Literal["box","sphere","cylinder","hollowCylinder","torus","cone"]
    size: Vec=(1,1,1)
    radius: float=Field(default=.5,gt=0,le=100)
    height: float=Field(default=1,gt=0,le=100)
    inner_radius: float=Field(default=.25,gt=0,le=100)
    tube_radius: float=Field(default=.1,gt=0,le=100)
    color: str=Field(default="#4488cc",pattern=r"^#[0-9a-fA-F]{6}$")
    opacity: float=Field(default=1,gt=0,le=1)
    offset: Vec=(0,0,0)
    rotation: Vec=(0,0,0)
    @model_validator(mode="after")
    def dimensions(self):
        if not all(0<x<=100 for x in self.size):raise ValueError("Positive bounded dimensions required")
        if self.kind=="hollowCylinder" and self.inner_radius>=self.radius:raise ValueError("Inner radius must be smaller")
        return self

class Attachment(Strict):
    target_id: str
    face: Literal["top","bottom","left","right","front","back","center","anchor"]
    gap: float=Field(default=0,ge=-100,le=100)
    child_anchor: Vec=(0,0,0)
    target_anchor: Vec=(0,0,0)

class NamedAnchor(Strict):
    id: str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    local_point: Vec
    origin: Literal["constructor","behavior_reconciled"]="constructor"
    functional_role: str=Field(default="",max_length=500)
    justification: str=Field(default="",max_length=1000)

class Part(Strict):
    id: str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    helper: bool=False
    parent_id: str|None
    local_offset: Vec
    rotation: Vec=(0,0,0)
    shapes: list[Shape]=Field(default_factory=list,max_length=32)
    module_code: str=Field(default="",max_length=5000)
    attachment: Attachment|None=None
    label: str=Field(default="",max_length=100)
    expose: bool=False
    named_anchors: list[NamedAnchor]=Field(default_factory=list,max_length=16)

class MissingPartsPatch(Strict):
    missing_parts: list[Part]=Field(min_length=1,max_length=48)
    auxiliary_pivots: list[Part]=Field(default_factory=list,max_length=16)

class GeometryFill(Strict):
    component_id: str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    shapes: list[Shape]=Field(default_factory=list,max_length=32)
    module_code: str=Field(default="",max_length=5000)
    justification: str=Field(min_length=1,max_length=1000)
    @model_validator(mode="after")
    def geometry(self):
        if not (self.shapes or self.module_code.strip()):raise ValueError("Geometry fill must provide shapes or custom geometry code")
        if not self.justification.strip():raise ValueError("Geometry fill needs source-grounded justification")
        return self

class EmptyGeometryPatch(Strict):
    geometry_fills: list[GeometryFill]=Field(default_factory=list,max_length=48)

class Chapter(Strict):
    title: str=Field(max_length=160)
    narration: str=Field(min_length=1,max_length=1200)
    formula: str=Field(default="—",max_length=240)

class Discovery(Strict):
    id: str=Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
    name: str=Field(min_length=1,max_length=160)
    function: str=Field(min_length=1,max_length=500)
    system_id: str
    connects_to: list[str]=Field(min_length=1,max_length=48)
    source_basis: str=Field(min_length=1,max_length=1000)
    justification: str=Field(min_length=1,max_length=1000)
    @model_validator(mode="after")
    def nonblank(self):
        if any(not x.strip() for x in (self.name,self.function,self.source_basis,self.justification)):
            raise ValueError("Discovery metadata must be meaningful, nonblank text")
        return self

class DiscoveryPatch(Strict):
    discovered_components: list[Discovery]=Field(default_factory=list,max_length=48)

class Graph(Strict):
    parts: list[Part]=Field(min_length=1,max_length=64)
    motion_code: str=Field(default="",max_length=8000)
    discovered_components: list[Discovery]=Field(default_factory=list,max_length=48)
    steps: list[Chapter]=Field(min_length=1,max_length=6)

class GeometrySchemaEdit(Strict):
    repair_key: str=Field(min_length=1,max_length=160)
    item: dict
    justification: str=Field(min_length=1,max_length=1000)

class GeometrySchemaPatch(Strict):
    edits: list[GeometrySchemaEdit]=Field(default_factory=list,max_length=128)

def _geometry_digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def _geometry_errors(error):
    return error.errors(include_url=False,include_context=False,include_input=False)

def geometry_schema_isolation(raw):
    """Inspect independent raw slots without deleting invalid parts or rendering
    a partial graph. Identity/collection/envelope defects are not guessed.
    A valid primitive, metadata field or sibling part is locked in raw JSON.
    """
    audit={"valid_part_ids":[],"pending":[],"blocking":[]}
    if not isinstance(raw,dict) or not isinstance(raw.get("parts"),list) or not 1<=len(raw["parts"])<=64:
        audit["blocking"].append("Expected a graph object with 1 to 64 parts")
        return audit
    parts=raw["parts"]
    ids=[p.get("id") if isinstance(p,dict) else None for p in parts]
    unique=Counter(i for i in ids if isinstance(i,str))
    def slot(kind,i,j,item,errors,allowed,required=()):
        digest=_geometry_digest(item)
        audit["pending"].append({"kind":kind,"part_index":i,"component_id":ids[i],
             "shape_index":j,"repair_key":f"{kind}:{i}:{j}:{digest}",
             "item_sha256":digest,"item":copy.deepcopy(item),"errors":errors,
             "editable_fields":allowed,"required_explicit_fields":list(required)})
    for i,p in enumerate(parts):
        if not isinstance(p,dict) or not isinstance(ids[i],str) or unique[ids[i]]!=1:
            audit["blocking"].append({"part_index":i,"reason":"Missing or nonunique part identity"})
            continue
        shapes=p.get("shapes",[])
        if not isinstance(shapes,list) or len(shapes)>32:
            audit["blocking"].append({"part_index":i,"component_id":ids[i],"reason":"Invalid shapes collection; no destructive collection repair"})
            continue
        before=len(audit["pending"]);blocked_before=len(audit["blocking"])
        meta={k:v for k,v in p.items() if k!="shapes"}
        try:Part.model_validate(meta)
        except ValidationError as error:
            errors=_geometry_errors(error)
            fields={e["loc"][0] for e in errors if e["loc"] and isinstance(e["loc"][0],str)}
            if not fields or "id" in fields or any(not e["loc"] for e in errors):
                audit["blocking"].append({"part_index":i,"reason":"Unrepairable part identity or metadata scope","errors":errors})
            else:slot("part_metadata",i,None,meta,errors,sorted(fields))
        for j,shape in enumerate(shapes):
            try:Shape.model_validate(shape)
            except ValidationError as error:
                errors=_geometry_errors(error);fields=set();required=set()
                unrestricted=False
                for e in errors:
                    loc=e["loc"]
                    if loc and isinstance(loc[0],str):fields.add(loc[0])
                    elif isinstance(shape,dict) and e["msg"].endswith("Inner radius must be smaller"):
                        # A missing inner radius is not an invitation to enlarge
                        # the specified outer radius or silently use another default.
                        fields.add("inner_radius");required.add("inner_radius")
                        if "inner_radius" in shape:fields.add("radius")
                    elif isinstance(shape,dict) and e["msg"].endswith("Positive bounded dimensions required"):
                        fields.add("size");required.add("size")
                    else:unrestricted=True
                slot("shape",i,j,shape,errors,None if unrestricted else sorted(fields),sorted(required))
        if before==len(audit["pending"]) and blocked_before==len(audit["blocking"]):
            audit["valid_part_ids"].append(ids[i])
    audit["part_count"]=len(parts)
    return audit

def apply_geometry_schema_patch(raw,patch_raw):
    """Merge independently validated corrections keyed to exact original slots.
    One invalid edit does not discard accepted siblings. No component insertion,
    removal, reordering, or modification of already-valid slots is possible.
    """
    data=copy.deepcopy(raw);initial=geometry_schema_isolation(raw)
    pending={p["repair_key"]:p for p in initial["pending"]}
    edits=patch_raw.get("edits") if isinstance(patch_raw,dict) else None
    accepted=[];rejected=[]
    if not isinstance(edits,list) or len(edits)>128:
        return data,{"accepted":[],"rejected":[{"reason":"Invalid edits collection"}],"after":initial}
    counts=Counter(e.get("repair_key") for e in edits if isinstance(e,dict) and isinstance(e.get("repair_key"),str))
    for index,entry in enumerate(edits):
        key=entry.get("repair_key") if isinstance(entry,dict) else None
        try:
            edit=GeometrySchemaEdit.model_validate(entry)
            if counts[edit.repair_key]!=1 or edit.repair_key not in pending:
                raise ValueError("Duplicate, stale or out-of-scope repair key")
            if not edit.justification.strip():raise ValueError("Blank repair justification")
            target=pending[edit.repair_key];old=target["item"];new=edit.item
            allowed=target["editable_fields"]
            if allowed is not None:
                unchanged=lambda x:{k:v for k,v in x.items() if k not in allowed}
                if not isinstance(old,dict) or unchanged(old)!=unchanged(new):
                    raise ValueError("Edit changed a locked field")
            if any(k not in new for k in target["required_explicit_fields"]):
                raise ValueError("Required corrected field must be explicit")
            part=data["parts"][target["part_index"]]
            if target["kind"]=="shape":
                Shape.model_validate(new)
                part["shapes"][target["shape_index"]]=copy.deepcopy(new)
            else:
                if "shapes" in new or new.get("id")!=part["id"]:raise ValueError("Part identity and shape collection are locked")
                Part.model_validate(new)
                shapes_present="shapes" in part
                shapes=part.get("shapes")
                data["parts"][target["part_index"]]=copy.deepcopy(new)
                if shapes_present:data["parts"][target["part_index"]]["shapes"]=shapes
            accepted.append({"repair_key":edit.repair_key,"component_id":target["component_id"],
                "kind":target["kind"],"shape_index":target["shape_index"],"before_sha256":target["item_sha256"],
                "after_sha256":_geometry_digest(new),"justification":edit.justification})
        except (ValidationError,ValueError,TypeError) as error:
            rejected.append({"edit_index":index,"repair_key":key if isinstance(key,str) else None,
                "reason":str(error)[:1000]})
    # Raw JSON equality/digests avoid confusing Pydantic-added defaults with edits.
    locked={i:_geometry_digest(p) for i,p in enumerate(raw.get("parts",[]))
            if isinstance(p,dict) and p.get("id") in initial["valid_part_ids"]}
    assert all(_geometry_digest(data["parts"][i])==digest for i,digest in locked.items())
    assert {k:v for k,v in data.items() if k!="parts"}=={k:v for k,v in raw.items() if k!="parts"}
    return data,{"accepted":accepted,"rejected":rejected,"preserved_valid_part_count":len(locked),
                 "preserved_valid_part_sha256":locked,"after":geometry_schema_isolation(data)}

class Finding(Strict):
    component: str
    evidence: str
    suggestion: str

class FeatureMatch(Strict):
    source_page: int|None
    source_feature: str
    source_location: str
    component_ids: list[str]=Field(max_length=48)
    status: Literal["matched","partial","missing","occluded","incorrect","unverifiable","not_in_source"]
    render_evidence: str
    proposed_fix: str

class Critique(Strict):
    feature_mapping: list[FeatureMatch]=Field(min_length=1,max_length=96)
    findings: list[Finding]=Field(max_length=20)
    revised_blueprint: Blueprint
    limitations: list[str]=Field(default_factory=list,max_length=12)

def mapping_diagnostics(plan:Blueprint,critique:Critique,pages):
    physical={c.id for c in plan.components if c.kind=="physical"}
    declared={c.id for c in plan.components}
    mapped={k for m in critique.feature_mapping for k in m.component_ids}
    return {
        "unreviewed_physical_ids":sorted(physical-mapped),
        "unknown_component_ids":sorted(mapped-declared),
        "invalid_source_pages":sorted({m.source_page for m in critique.feature_mapping if m.source_page is not None and m.source_page not in pages}),
        "matched_without_component_id":sum(m.status=="matched" and not m.component_ids for m in critique.feature_mapping),
        "unresolved_features":[m.source_feature for m in critique.feature_mapping if m.status not in ("matched","not_in_source")],
    }

def assembly_yield(plan:Blueprint,graph:Graph):
    """Report pre-render adherence without mistaking declared parts for meshes."""
    declared={c.id:c for c in plan.components}
    physical={k for k,c in declared.items() if c.kind=="physical"}
    parts={p.id:p for p in graph.parts}
    matched=set(declared)&set(parts)
    specified={k for k in physical&matched if parts[k].shapes or parts[k].module_code.strip()}
    helper_ids={k for k,x in parts.items() if x.helper and k not in declared}
    invalid_helper_ids={k for k,x in parts.items() if x.helper and ((k in declared and declared[k].kind!="reference") or x.shapes or x.module_code.strip())}
    # These are topology diagnostics, not semantic correctness scores.
    spatial_edges=[{"id":k,"parent_id":x.parent_id,"attachment_target":x.attachment.target_id if x.attachment else None} for k,x in parts.items()]
    try:
        order(parts,lambda k:[t for t in (parts[k].parent_id,parts[k].attachment.target_id if parts[k].attachment else None) if t is not None]);dependency_valid=True
    except ValueError:dependency_valid=False
    return {
        "declared_components":len(declared),
        "declared_physical_components":len(physical),
        "generated_part_entries":len(graph.parts),
        "matched_component_ids":len(matched),
        "component_id_yield":len(matched)/len(declared),
        "missing_ids":sorted(set(declared)-set(parts)),
        "empty_physical_component_ids":sorted((physical&matched)-specified),
        "undeclared_ids":sorted(set(parts)-set(declared)-helper_ids),
        "spatial_helper_ids":sorted(helper_ids),
        "invalid_helper_ids":sorted(invalid_helper_ids),
        "duplicate_part_entries":len(graph.parts)-len(parts),
        "physical_geometry_specified":len(specified),
        "physical_specification_yield":len(specified)/len(physical) if physical else None,
        "spatial_dependency_valid":dependency_valid,
        "spatial_edges":spatial_edges,
        "functional_interfaces":[{"id":x.id,"connects_to":x.connects_to} for x in plan.components],
        "runtime_instantiation":None,
    }

def silhouette_geometry_audit(plan:Blueprint,graph:Graph,prior=None):
    """Declared source-derived complexity intent, not automatic anatomy inference."""
    parts={p.id:p for p in graph.parts};rows=[];flags=[]
    for c in plan.components:
        if c.kind!="physical":continue
        p=parts.get(c.id)
        count=len(p.shapes) if p else 0
        module=bool(p and p.module_code.strip())
        # Identical duplicate shapes do not constitute a meaningful assembly.
        distinct=len({s.model_dump_json() for s in p.shapes}) if p else 0
        row={"component_id":c.id,"silhouette_profile":c.silhouette_profile,"geometry_intent":c.geometry_intent,
             "primitive_count":count,"distinct_primitive_count":distinct,"custom_module":module}
        rows.append(row)
        if not c.silhouette_profile.strip() or c.geometry_intent=="unspecified":
            flags.append({"code":"missing_silhouette_profile",**row})
        if c.geometry_intent in ("multi_part","curved_profile") and distinct<=1 and not module:
            flags.append({"code":"single_primitive_assembly",**row})
        if prior:
            old=next((x for x in prior.get("components",[]) if x["component_id"]==c.id),None)
            if old and old["geometry_intent"] in ("multi_part","curved_profile") and (old["distinct_primitive_count"]>1 or old["custom_module"]) and distinct<=1 and not module:
                flags.append({"code":"single_primitive_assembly_regression",**row})
    return {"components":rows,"diagnostics":flags,"review_required":bool(flags),
            "note":"Complexity is source-declared; a single primitive can be correct. Custom code presence or multiple meshes does not prove silhouette fidelity."}

def functional_interface_audit(plan:Blueprint,graph:Graph,rest_frames,relative_gap=.05):
    """Advisory world-AABB and named-anchor gap checks, not mesh contact tests.

    Functional connections may be remote, electrical, fluidic or contactless.
    Never snap geometry or assert correctness from overlap alone.
    """
    import math,itertools
    frames={f["id"]:f for f in rest_frames}
    parts={p.id:p for p in graph.parts}
    physical={c.id for c in plan.components if c.kind=="physical"}
    def world(m,p):
        return [sum(m[j*4+i]*p[j] for j in range(3))+m[12+i] for i in range(3)]
    boxes={};anchors={}
    for k,f in frames.items():
        b=f.get("local_bounds");m=f.get("matrix_world")
        if not b or not m or len(m)!=16:continue
        corners=[world(m,p) for p in itertools.product(*zip(b["min"],b["max"]))]
        boxes[k]=([min(p[i] for p in corners) for i in range(3)],[max(p[i] for p in corners) for i in range(3)])
        anchors[k]=[world(m,a.local_point) for a in parts[k].named_anchors] if k in parts else []
    links=sorted({tuple(sorted((c.id,t))) for c in plan.components if c.id in physical for t in c.connects_to if t in physical})
    rows=[];flags=[]
    for a,b in links:
        row={"component_ids":[a,b],"status":"unmeasured"}
        if a in boxes and b in boxes:
            lo,hi=boxes[a];ql,qh=boxes[b]
            gap=math.hypot(*(max(0,lo[i]-qh[i],ql[i]-hi[i]) for i in range(3)))
            scale=min(math.dist(lo,hi),math.dist(ql,qh))
            threshold=max(1e-8,relative_gap*scale)
            ag=min((math.dist(x,y) for x in anchors[a] for y in anchors[b]),default=None)
            near=gap<=threshold or (ag is not None and ag<=threshold)
            row.update(status="bounded_interface_candidate" if near else "gap_review",aabb_gap=gap,relative_gap=gap/scale if scale else None,
                       tolerance=threshold,nearest_named_anchor_gap=ag,shared_anchor_candidate=ag is not None and ag<=threshold)
            if not near:flags.append({"code":"functional_interface_gap_review",**row})
        rows.append(row)
    simple=sorted(k for k in physical if k in parts and len(parts[k].shapes)==1 and not parts[k].module_code.strip() and parts[k].shapes[0].kind in ("sphere","box"))
    linked={k for a,b in links for k in (a,b)}
    near_ids={k for row in rows if row["status"]=="bounded_interface_candidate" for k in row["component_ids"]}
    isolated=sorted(set(simple)&linked-near_ids)
    if isolated:flags.append({"code":"unconnected_placeholder_geometry","component_ids":isolated})
    if physical and set(simple)==physical and links and rows and all(r["status"]=="gap_review" for r in rows):
        flags.append({"code":"all_single_sphere_or_box_placeholders","component_ids":simple})
    return {"functional_connections":rows,"declared_connection_count":len(links),"bounded_interface_candidates":sum(r["status"]=="bounded_interface_candidate" for r in rows),
            "gap_review_count":sum(r["status"]=="gap_review" for r in rows),"single_primitive_ids":simple,"isolated_single_primitive_ids":isolated,"diagnostics":flags,
            "note":"AABB gap and nearest named-anchor distance are advisory proxies; overlap is not a connected joint and separated functional components may be intentional."}

def missing_components(plan:Blueprint,graph:Graph):
    present={p.id for p in graph.parts}
    return [c for c in plan.components if c.id not in present]

def empty_physical_components(plan:Blueprint,graph:Graph):
    ids=set(assembly_yield(plan,graph)["empty_physical_component_ids"])
    return [c for c in plan.components if c.id in ids]

def merge_empty_geometry(plan:Blueprint,graph:Graph,patch:EmptyGeometryPatch):
    """Fill only empty declared physical entries; preserve every other field."""
    before=graph.model_dump(mode="json");data=graph.model_dump(mode="json")
    allowed={c.id for c in empty_physical_components(plan,graph)}
    parts={p["id"]:p for p in data["parts"]}
    if len(parts)!=len(data["parts"]):raise ValueError("Duplicate graph IDs")
    counts={}
    for fill in patch.geometry_fills:counts[fill.component_id]=counts.get(fill.component_id,0)+1
    edits=[];rejected=[]
    def digest(value):return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    for fill in patch.geometry_fills:
        i=fill.component_id
        if counts[i]>1 or i not in allowed or parts[i]["helper"]:
            rejected.append({"component_id":i,"reason":"duplicate or not an empty declared physical component"});continue
        p=parts[i];old=dict(p)
        p.update(shapes=[s.model_dump(mode="json") for s in fill.shapes],module_code=fill.module_code)
        edits.append({"component_id":i,"before_sha256":digest(old),"after_sha256":digest(p),"justification":fill.justification})
    merged=Graph.model_validate(data)
    changed={e["component_id"] for e in edits};preserved=[];locked=[]
    for p in before["parts"]:
        new=parts[p["id"]]
        if p["id"] not in changed:
            assert digest(p)==digest(new)
            preserved.append({"component_id":p["id"],"sha256":digest(p)})
        else:
            a={k:v for k,v in p.items() if k not in ("shapes","module_code")}
            b={k:v for k,v in new.items() if k not in ("shapes","module_code")}
            assert digest(a)==digest(b)
            locked.append({"component_id":p["id"],"sha256":digest(a)})
    assert all(before[k]==data[k] for k in before if k!="parts")
    return merged,{"edits":edits,"rejected":rejected,"preserved":preserved,"locked_fields_preserved":locked,
                   "remaining_empty_ids":assembly_yield(plan,merged)["empty_physical_component_ids"],
                   "before_sha256":digest(before),"after_sha256":digest(data),
                   "note":"Canonical JSON hashes, not original raw whitespace. Specification repair only; runtime mesh instantiation and scientific fidelity still require verification."}

def merge_missing_parts(plan:Blueprint,graph:Graph,patch:MissingPartsPatch):
    """Append missing declared parts and empty pivots; never overwrite existing data."""
    missing={c.id:c for c in missing_components(plan,graph)}
    existing={p.id for p in graph.parts}
    declared={c.id for c in plan.components}
    additions=patch.missing_parts+patch.auxiliary_pivots
    ids=[p.id for p in additions]
    if len(set(ids))!=len(ids) or existing.intersection(ids):
        raise ValueError("Repair cannot overwrite existing IDs or repeat IDs")
    for part in patch.missing_parts:
        if part.id not in missing or part.helper:
            raise ValueError("Repair may only append missing declared components")
        if missing[part.id].kind=="physical" and not (part.shapes or part.module_code.strip()):
            raise ValueError("Missing physical component must specify geometry")
    for pivot in patch.auxiliary_pivots:
        if pivot.id in declared or not pivot.helper or pivot.shapes or pivot.module_code.strip() or pivot.label or pivot.expose:
            raise ValueError("Auxiliary pivot must be a new empty transform helper")
    available=declared|existing|set(ids)
    for part in additions:
        deps=[part.parent_id,part.attachment.target_id if part.attachment else None]
        if any(x is not None and (x not in available or x==part.id) for x in deps):
            raise ValueError("Repair contains invalid spatial reference")
    data=graph.model_dump(mode="json")
    data["parts"].extend(x.model_dump(mode="json") for x in additions)
    return Graph.model_validate(data)

def merge_missing_parts_partial(plan:Blueprint,graph:Graph,raw):
    """Accept individually valid additions in dependency order; preserve all original parts."""
    if isinstance(raw,MissingPartsPatch):raw=raw.model_dump(mode="json")
    if not isinstance(raw,dict):raise ValueError("Expected repair object")
    missing={c.id:c for c in missing_components(plan,graph)}
    existing={p.id for p in graph.parts}
    declared={c.id for c in plan.components}
    audit={"accepted":[],"rejected":[],"normalized":[]}
    rows=[]
    for field,limit in (("missing_parts",48),("auxiliary_pivots",16)):
        values=raw.get(field,[])
        if not isinstance(values,list) or len(values)>limit:
            audit["rejected"].append({"field":field,"reason":"Invalid repair list or item budget"});continue
        rows.extend((field,x) for x in values)
    counts=Counter(x.get("id") for _,x in rows if isinstance(x,dict) and isinstance(x.get("id"),str))
    candidates={}
    for field,item in rows:
        k=item.get("id") if isinstance(item,dict) else None
        try:
            if not isinstance(k,str) or counts[k]!=1 or k in existing:raise ValueError("Missing, duplicate or existing ID")
            data=dict(item)
            if field=="auxiliary_pivots" and k not in declared and data.get("helper") is True and not data.get("shapes") and isinstance(data.get("module_code",""),str) and not data.get("module_code","").strip():
                removed={f:data[f] for f in ("label","expose","style","styling","visual_style") if f in data}
                if removed:
                    audit["normalized"].append({"id":k,"display_metadata":removed})
                    data.update(label="",expose=False)
                    for f in ("style","styling","visual_style"):data.pop(f,None)
            part=Part.model_validate(data)
            if field=="missing_parts":
                if k not in missing or part.helper:raise ValueError("Only missing declared components may be appended")
                if missing[k].kind=="physical" and not (part.shapes or part.module_code.strip()):raise ValueError("Missing physical geometry")
            elif k in declared or not part.helper or part.shapes or part.module_code.strip() or part.label or part.expose:
                raise ValueError("Auxiliary pivot must be a new empty transform helper")
            candidates[k]=part
        except (ValueError,TypeError) as error:
            audit["rejected"].append({"id":k,"field":field,"reason":str(error),"raw":item})
    # Existing graph is frozen. New nodes may depend only on actual accepted parts.
    added=[];available=set(existing)
    while candidates:
        ready=[k for k,p in candidates.items() if all(d is None or d in available for d in (p.parent_id,p.attachment.target_id if p.attachment else None))]
        if not ready:break
        for k in ready:
            part=candidates.pop(k)
            if len(graph.parts)+len(added)>=64:
                audit["rejected"].append({"id":k,"reason":"Graph part budget exceeded"});continue
            added.append(part);available.add(k);audit["accepted"].append(k)
    for k,p in candidates.items():
        audit["rejected"].append({"id":k,"reason":"Unresolved or cyclic spatial dependency","raw":p.model_dump(mode="json")})
    data=graph.model_dump(mode="json")
    data["parts"].extend(p.model_dump(mode="json") for p in added)
    result=Graph.model_validate(data)
    return result,audit

class IncompleteComponentCoverageError(ValueError):
    """Declared components remain absent after bounded repair."""
    def __init__(self,ids):
        self.missing_ids=tuple(sorted(ids))
        super().__init__("Missing declared components after bounded repair: "+", ".join(self.missing_ids))

def require_component_coverage(plan:Blueprint,graph:Graph):
    missing=[c.id for c in missing_components(plan,graph)]
    if missing:raise IncompleteComponentCoverageError(missing)

def repair_missing_parts_delta(plan:Blueprint,graph:Graph,request,max_attempts=2,on_attempt=None):
    """Recompute unresolved IDs after each attempt; never replace accepted parts."""
    if not 0<=max_attempts<=2:raise ValueError("Delta attempt budget must be between zero and two")
    attempts=[]
    for i in range(max_attempts):
        missing=missing_components(plan,graph)
        if not missing:break
        row={"attempt":i+1,"requested_ids":[c.id for c in missing]}
        try:
            raw=request(missing,graph,i+1)
            graph,merge_audit=merge_missing_parts_partial(plan,graph,raw)
            row["merge_audit"]=merge_audit
            row["appended_ids"]=merge_audit["accepted"]
        except Exception as error:
            row["error"]=type(error).__name__
            row["detail"]=str(error)[:1200]
        row["remaining_missing_ids"]=[c.id for c in missing_components(plan,graph)]
        attempts.append(row)
        if on_attempt:on_attempt(row,graph)
    return graph,attempts

def classify_spatial_assembly_groups(plan:Blueprint,graph:Graph):
    """Normalize undeclared empty parents into existing transform-only helpers.

    Never change declared physical parts, geometry, anchors, transforms, or
    hierarchy. A label/expose flag on a group with no own geometry is not a
    physical enclosure. Archive these discarded render-only flags explicitly.
    """
    data=graph.model_dump(mode="json")
    existing={c.id for c in plan.components}
    parts={p["id"]:p for p in data["parts"]}
    if len(parts)!=len(data["parts"]):raise ValueError("Duplicate spatial IDs")
    order(parts,lambda k:[x for x in (parts[k]["parent_id"],(parts[k]["attachment"] or {}).get("target_id")) if x is not None])
    children={k:[] for k in parts}
    for p in data["parts"]:
        if p["parent_id"] is not None:children[p["parent_id"]].append(p["id"])
    # Require actual geometry somewhere below the group, not a chain of
    # empty groups. This is an assembly classification, not an inferred wall.
    def geometric_descendants(k):
        result=[]
        for child in children[k]:
            p=parts[child]
            if p["shapes"] or p["module_code"].strip():result.append(child)
            result.extend(geometric_descendants(child))
        return result
    classified=[];ignored=[]
    for p in data["parts"]:
        k=p["id"]
        if k in existing or p["shapes"] or p["module_code"].strip() or not children[k]:continue
        descendants=geometric_descendants(k)
        if not descendants:continue
        if p["helper"] and not p["label"] and not p["expose"]:continue
        row={"id":k,"classification":"spatial_assembly_group","physical":False,
             "child_ids":children[k],"geometric_descendants":descendants,
             "original_helper":p["helper"],"original_label":p["label"],"original_expose":p["expose"],
             "note":"Transform-only container; no physical enclosure inferred. Label and exposure flags archived, not applied to empty geometry."}
        p.update(helper=True,label="",expose=False)
        classified.append(row)
    ids={x["id"] for x in classified}
    for d in data["discovered_components"]:
        if d["id"] in ids:ignored.append(d)
    data["discovered_components"]=[d for d in data["discovered_components"] if d["id"] not in ids]
    normalized=Graph.model_validate(data)
    before={p.id:p.model_dump(mode="json") for p in graph.parts}
    for p in normalized.parts:
        old=before[p.id];new=p.model_dump(mode="json")
        locked=set(old)-({"helper","label","expose"} if p.id in ids else set())
        assert all(old[k]==new[k] for k in locked)
    return normalized,{"classified":classified,"archived_group_discoveries":ignored,
                       "preserved_unmodified_part_ids":sorted(set(parts)-ids),
                       "physical_geometry_coverage_before":assembly_yield(plan,graph)["physical_geometry_specified"],
                       "physical_geometry_coverage_after":assembly_yield(plan,normalized)["physical_geometry_specified"]}

def promote_discoveries(plan:Blueprint,graph:Graph,proposals:list[Discovery]):
    """Append justified physical components only; never mutate graph or existing metadata."""
    existing={c.id for c in plan.components}
    systems={s.id for s in plan.systems}
    parts={p.id:p for p in graph.parts}
    if len(parts)!=len(graph.parts):raise ValueError("Duplicate spatial IDs")
    extra={k for k,p in parts.items() if k not in existing and not p.helper}
    ids=[d.id for d in proposals]
    if len(ids)!=len(set(ids)) or set(ids)!=extra:
        raise ValueError("Discovery proposals must exactly cover undeclared non-helper IDs")
    additions=[]
    for d in proposals:
        part=parts[d.id]
        if not (part.shapes or part.module_code.strip()):
            raise ValueError("Discovered physical component has no geometry specification")
        if d.system_id not in systems:
            raise ValueError("Discovered component must belong to an existing functional system")
        if not set(d.connects_to)&existing:
            raise ValueError("Discovered component requires a functional interface to a pre-existing component")
        if d.id in d.connects_to or not set(d.connects_to)<=existing|extra:
            raise ValueError("Invalid discovered functional interface")
        additions.append(Component(**d.model_dump(),kind="physical",origin="constructor_discovered"))
    raw=plan.model_dump(mode="json")
    raw["components"].extend(c.model_dump(mode="json") for c in additions)
    return Blueprint.model_validate(raw)

def reconcile_discovery_items(plan:Blueprint,graph:Graph,raw):
    """Promote only individually valid, ID-matched metadata.

    Constructed geometry is immutable. Already promoted components are
    locked. A candidate must link to a declared component and every
    referenced endpoint must be declared or promoted in the same pass.
    """
    existing={c.id for c in plan.components}
    systems={s.id for s in plan.systems}
    parts={p.id:p for p in graph.parts}
    if len(parts)!=len(graph.parts):raise ValueError("Duplicate spatial IDs")
    unresolved={k for k,p in parts.items() if k not in existing and not p.helper}
    if isinstance(raw,dict):rows=raw.get("discovered_components",[])
    else:rows=raw
    if not isinstance(rows,list):rows=[]
    counts=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    unmatched=[];rejected=[];candidates={}
    for row in rows:
        key=row.get("id") if isinstance(row,dict) else None
        if not isinstance(key,str) or key not in unresolved:
            unmatched.append({"id":key,"proposal":row,"reason":"already_locked" if isinstance(key,str) and key in existing else "not_an_unresolved_constructed_id"})
            continue
        try:
            if counts[key]!=1:raise ValueError("Duplicate proposal for unresolved ID")
            d=Discovery.model_validate(row)
            p=parts[key]
            if not (p.shapes or p.module_code.strip()):raise ValueError("Discovered physical component has no geometry specification")
            if d.system_id not in systems:raise ValueError("Unknown functional system")
            links=set(d.connects_to)
            if not links&existing:raise ValueError("Requires functional interface to a locked declared component")
            if key in links or not links<=existing|unresolved:raise ValueError("Invalid discovered functional interface")
            candidates[key]=d
        except (ValueError,TypeError) as error:
            rejected.append({"id":key,"proposal":row,"reason":str(error)[:1200],"schema_errors":error.errors(include_url=False,include_context=False,include_input=False) if isinstance(error,ValidationError) else []})
    # A valid candidate referencing an unresolved sibling cannot yet enter
    # the strict blueprint. Remove only that dependency-connected subset.
    while True:
        available=existing|set(candidates)
        blocked=[k for k,d in candidates.items() if not set(d.connects_to)<=available]
        if not blocked:break
        for k in blocked:
            d=candidates.pop(k)
            rejected.append({"id":k,"proposal":d.model_dump(mode="json"),"reason":"References unresolved discovery; retry with valid sibling metadata","unresolved_links":sorted(set(d.connects_to)-available)})
    promoted=[]
    # Respect the existing component budget without losing accepted siblings.
    budget=48-len(plan.components)
    if len(candidates)>budget:
        for k,d in candidates.items():
            rejected.append({"id":k,"proposal":d.model_dump(mode="json"),"reason":"Combined discovery batch exceeds remaining blueprint capacity"})
        candidates={}
    for d in candidates.values():
        promoted.append(Component(**d.model_dump(),kind="physical",origin="constructor_discovered"))
    data=plan.model_dump(mode="json")
    data["components"].extend(c.model_dump(mode="json") for c in promoted)
    merged=Blueprint.model_validate(data)
    assert merged.components[:len(plan.components)]==plan.components
    remaining=sorted(unresolved-set(candidates))
    return merged,{"requested_ids":sorted(unresolved),"promoted_ids":list(candidates),"promoted":[c.model_dump(mode="json") for c in promoted],
                   "unmatched_discovery_proposals":unmatched,"rejected_discovery_proposals":rejected,
                   "remaining_undeclared_ids":remaining,"complete":not remaining,
                   "locked_component_ids":sorted(existing),"geometry_modified":False}

def preserve_refinement_interfaces(before:Blueprint,after:Blueprint):
    """Keep physical identities and original functional links during refinement.

    This is an experiment-preservation guard, not proof that an original link
    is scientifically correct. Explicit source-supported deletions require a
    separate decision; they cannot silently improve the gap score.
    """
    raw=after.model_dump(mode="json")
    old={c.id:c.model_dump(mode="json") for c in before.components}
    new={c["id"]:c for c in raw["components"]}
    restored=[];restored_links=[];restored_kinds=[];restored_profiles=[]
    systems={s["id"] for s in raw["systems"]}
    for s in before.systems:
        if s.id not in systems:raw["systems"].append(s.model_dump(mode="json"))
    for k,c in old.items():
        if k not in new:
            new[k]=c.copy();raw["components"].append(new[k]);restored.append(k)
        if c["kind"]=="physical" and new[k]["kind"]!="physical":
            new[k]["kind"]="physical";restored_kinds.append(k)
        if c["silhouette_profile"] and not new[k]["silhouette_profile"]:
            new[k]["silhouette_profile"]=c["silhouette_profile"];restored_profiles.append(k)
        if c["geometry_intent"] in ("multi_part","curved_profile") and new[k]["geometry_intent"] not in ("multi_part","curved_profile"):
            new[k]["geometry_intent"]=c["geometry_intent"]
        for link in c["connects_to"]:
            if link not in new[k]["connects_to"]:
                new[k]["connects_to"].append(link);restored_links.append([k,link])
    # If a revised system hierarchy or total budget is inconsistent, retain
    # the original blueprint, record the rejected candidate, and refine geometry.
    fallback=None
    try:merged=Blueprint.model_validate(raw)
    except ValueError as error:
        merged=before;fallback=str(error)[:1500]
    def ids(plan):return {c.id for c in plan.components if c.kind=="physical"}
    def edges(plan):return {(c.id,t) for c in plan.components for t in c.connects_to}
    assert ids(before)<=ids(merged) and edges(before)<=edges(merged)
    return merged,{"restored_component_ids":restored,"restored_physical_kinds":restored_kinds,"restored_directed_interfaces":restored_links,"restored_silhouette_profiles":restored_profiles,
                   "original_physical_count":len(ids(before)),"proposed_physical_count":len(ids(after)),"retained_physical_count":len(ids(merged)),
                   "original_interface_count":len(edges(before)),"proposed_interface_count":len(edges(after)),"retained_interface_count":len(edges(merged)),
                   "fallback_reason":fallback,"note":"Preserves original interface identities, not measured contact. Original scientific validity remains subject to review."}

def preserve_provenance(before:Blueprint,after:Blueprint):
    """The critic may revise semantics, not retroactively relabel historical origins."""
    original={c.id:c for c in before.components}
    raw=after.model_dump(mode="json")
    for c in raw["components"]:
        old=original.get(c["id"])
        c["origin"]=old.origin if old else "blueprint"
        c["justification"]=old.justification if old else ""
    return Blueprint.model_validate(raw)

def normalize_duplicate_anchors(graph:Graph):
    """Resolve local-name collisions before any behavior or measurement binding.
    Keep every physical point, owner, role and transform. Unique IDs are reserved.
    Same-owner duplicates get distinct slot IDs but cannot be resolved by owner alone.
    The 48-character identifier contract is shared with the physics compiler.
    """
    raw=graph.model_dump(mode="json")
    counts=Counter(a.id for p in graph.parts for a in p.named_anchors)
    reserved=set(counts)
    slots=sorted((p.id,i,j,a.id) for i,p in enumerate(graph.parts)
                 for j,a in enumerate(p.named_anchors) if counts[a.id]>1)
    aliases={}
    for owner,i,j,old in slots:
        base=owner+"__"+old
        name=base
        if len(name)>48 or name in reserved:
            salt=0
            while True:
                suffix=sha256(json.dumps([owner,old,j,salt]).encode()).hexdigest()[:12]
                name=base[:34]+"__"+suffix
                if name not in reserved:break
                salt+=1
        reserved.add(name)
        raw["parts"][i]["named_anchors"][j]["id"]=name
        aliases.setdefault(old,[]).append({"component_id":owner,"canonical_id":name,
                                           "anchor_index":j,"local_point":raw["parts"][i]["named_anchors"][j]["local_point"]})
    result=Graph.model_validate(raw)
    # Check the actual inventory, not just the allocator's bookkeeping.
    anchor_inventory(result)
    def without_ids(g):
        d=g.model_dump(mode="json")
        for part in d["parts"]:
            for anchor in part["named_anchors"]:anchor.pop("id")
        return d
    assert without_ids(result)==without_ids(graph)
    return result,{"anchor_namespaces":aliases,"renamed_count":len(slots),
                   "anchor_count":sum(counts.values()),"geometry_and_points_preserved":True,
                   "same_owner_ambiguities":[{"old_id":old,"component_id":owner}
                      for old,rows in aliases.items() for owner,n in Counter(r["component_id"] for r in rows).items() if n>1]}

def resolve_anchor_alias(value,owner,aliases,path,audit):
    """Resolve only an explicit owner (or one unambiguous candidate).
    Never infer a joint endpoint's owner from its bridge component.
    """
    if not isinstance(value,str) or value not in aliases:return value
    rows=aliases[value]
    matches=[r for r in rows if owner is None or r["component_id"]==owner]
    entry={"path":path,"original_id":value,"component_id":owner,
           "candidates":[r["canonical_id"] for r in rows]}
    if len(matches)==1:
        resolved=matches[0]["canonical_id"]
        audit.append({**entry,"status":"resolved","canonical_id":resolved})
        return resolved
    audit.append({**entry,"status":"ambiguous_or_owner_mismatch"})
    return value

def normalize_equation_anchor_refs(raw,aliases):
    data=copy.deepcopy(raw);audit=[]
    if isinstance(data,dict) and isinstance(data.get("ratios"),list):
        for i,ratio in enumerate(data["ratios"]):
            if not isinstance(ratio,dict) or not isinstance(ratio.get("terms"),list):continue
            for j,term in enumerate(ratio["terms"]):
                if not isinstance(term,dict) or not isinstance(term.get("anchor_ids"),list):continue
                term["anchor_ids"]=[resolve_anchor_alias(v,term.get("component_id"),aliases,
                     ["ratios",i,"terms",j,"anchor_ids",k],audit) for k,v in enumerate(term["anchor_ids"])]
    return data,audit

def normalize_behavior_anchor_refs(raw,aliases):
    """Typed references only. Cross-component endpoints/path names remain
    unresolved for the existing compiler-guided targeted repair.
    """
    data=copy.deepcopy(raw);audit=[]
    if not isinstance(data,dict):return data,audit
    for i,a in enumerate(data.get("anchors",[]) if isinstance(data.get("anchors"),list) else []):
        if isinstance(a,dict) and "id" in a:
            a["id"]=resolve_anchor_alias(a["id"],a.get("component_id"),aliases,["anchors",i,"id"],audit)
    for i,c in enumerate(data.get("constraints",[]) if isinstance(data.get("constraints"),list) else []):
        if not isinstance(c,dict) or not isinstance(c.get("params"),dict):continue
        p=c["params"]
        fields=("target_anchor_id","guide_origin","driver_anchor_id") if c.get("type")=="guided_translation" else ("anchor_a_id","anchor_b_id") if c.get("type") in ("two_anchor_connection","fixed_distance") else ()
        for field in fields:
            if field in p:p[field]=resolve_anchor_alias(p[field],c.get("target_component_id") if field=="target_anchor_id" else None,aliases,["constraints",i,"params",field],audit)
        if c.get("type")=="directed_transport" and isinstance(p.get("waypoint_anchor_ids"),list):
            p["waypoint_anchor_ids"]=[resolve_anchor_alias(v,None,aliases,["constraints",i,"params","waypoint_anchor_ids",j],audit) for j,v in enumerate(p["waypoint_anchor_ids"])]
    interfaces=data.get("proposed_spatial_interfaces",{})
    if isinstance(interfaces,dict):
        transfers=interfaces.get("ownership_transfers",[])
        if isinstance(transfers,list):
            for i,t in enumerate(transfers):
                if isinstance(t,dict) and "anchor_id" in t:
                    t["anchor_id"]=resolve_anchor_alias(t["anchor_id"],t.get("from_component_id"),aliases,["proposed_spatial_interfaces","ownership_transfers",i,"anchor_id"],audit)
        # A colliding old alias must not be reintroduced as a new anchor;
        # retain the rejected proposal in the audit, leave readers unresolved.
        additions=interfaces.get("new_anchors",[])
        if isinstance(additions,list):
            kept=[]
            for i,a in enumerate(additions):
                if isinstance(a,dict) and isinstance(a.get("id"),str) and a["id"] in aliases:
                    audit.append({"path":["proposed_spatial_interfaces","new_anchors",i],
                       "status":"rejected_reserved_alias","original_id":a["id"],"rejected_proposal":a})
                else:kept.append(a)
            interfaces["new_anchors"]=kept
    return data,audit

def anchor_inventory(graph:Graph):
    anchors=[{"id":a.id,"component_id":p.id,"local_point":list(a.local_point)} for p in graph.parts for a in p.named_anchors]
    if len({a["id"] for a in anchors})!=len(anchors):
        raise ValueError("Duplicate spatial anchor IDs")
    return anchors

def assemble_payload(plan:Blueprint,graph:Graph,behavior=None):
    components={c.id:c for c in plan.components};parts={p.id:p for p in graph.parts}
    if len(parts)!=len(graph.parts) or not set(components)<=set(parts):raise ValueError("Every declared component must appear exactly once")
    for k,p in parts.items():
        if k not in components:
            # Extra transform-only nodes are legitimate; extra physical parts
            # require an explicit revision of the semantic blueprint.
            if not p.helper or p.shapes or p.module_code.strip() or p.expose or p.label:
                raise ValueError("Undeclared component must be an empty spatial helper")
        else:
            c=components[k]
            if p.helper and c.kind!="reference":raise ValueError("Declared component cannot be replaced with a helper")
            if c.kind=="reference" and (p.shapes or p.module_code.strip() or p.expose):raise ValueError("Reference-only component must remain an empty coordinate node")
            if c.kind=="physical" and not (p.shapes or p.module_code.strip()):raise ValueError("Physical component has no geometry: "+k)
    def deps(k):
        p=parts[k]
        return [x for x in (p.parent_id,p.attachment.target_id if p.attachment else None) if x is not None]
    sequence=order(parts,deps)
    payload={"parts":[{**parts[k].model_dump(mode="json",exclude={"named_anchors"}),"physical":k in components and components[k].kind=="physical"} for k in sequence],"motion_code":graph.motion_code}
    if behavior is not None:
        from .physical_behavior import compile_bound_behavior
        payload["behavior"]=compile_bound_behavior(behavior,graph)
        # Full inference is archived server-side; the worker only needs preview status.
        payload["behavior"].pop("canonical_anchor_resolution",None)
        payload["behavior"].pop("telemetry_binding_warnings",None)
        payload["behavior"].pop("telemetry_normalizations",None)
        d=payload["behavior"]["dependency_inference"]
        payload["behavior"]["dependency_inference"]={k:d[k] for k in ("requires_repair","execution_status")}
        payload["motion_code"]=""
    code="return api.assembleGraph("+json.dumps(payload,ensure_ascii=False,separators=(",",":"))+");"
    if len(code)>24000:raise ValueError("Graph exceeds existing isolated runtime code limit")
    return {"world_code":code,"visual_plan":[x.function for x in plan.components[:12]],"steps":[x.model_dump(mode="json") for x in graph.steps]}
