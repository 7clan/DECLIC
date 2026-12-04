"""Domain-independent, relationship-first spatial brief.

The model chooses physical semantics and source-grounded layout. The compiler
owns stable endpoint identities and numerical diagnostics; it never turns a
semantic association into an invented physical joint.
"""
from hashlib import sha256
from math import dist,isfinite
from typing import Literal
from pydantic import Field
from .structural_scene3d import Strict,Vec,Graph

class Interface(Strict):
    first: str
    second: str
    relation: Literal["coincident","clearance","containment","transport","functional_only","unknown"]
    source_basis: str=Field(min_length=1,max_length=800)
    description: str=Field(min_length=1,max_length=600)
    provenance: Literal["source","illustrative","inferred","unknown"]
    world_point: Vec|None=None
    tolerance: float|None=Field(default=None,gt=0,le=100)

class Layout(Strict):
    interfaces: list[Interface]=Field(max_length=256)
    assembly_description: str=Field(min_length=1,max_length=1600)

def edges(plan):
    physical={c.id for c in plan.components if c.kind=="physical"}
    return sorted({tuple(sorted((c.id,k))) for c in plan.components if c.id in physical for k in c.connects_to if k in physical})

def compile_layout(plan,raw):
    layout=Layout.model_validate(raw)
    expected=set(edges(plan))
    seen=set();rows=[]
    for x in layout.interfaces:
        pair=tuple(sorted((x.first,x.second)))
        if pair not in expected or pair in seen:raise ValueError("Unknown or duplicate interface pair")
        seen.add(pair)
        if x.relation=="coincident":
            if x.world_point is None or x.tolerance is None or x.provenance=="unknown":raise ValueError("Coincident interface needs explicit scene point, tolerance and provenance")
            if not all(isfinite(v) and abs(v)<=100 for v in x.world_point):raise ValueError("Scene point outside bounded layout")
        elif x.world_point is not None or x.tolerance is not None:
            raise ValueError("Only coincident interfaces receive a common point")
        token=sha256(("|".join(pair)).encode()).hexdigest()[:20]
        row=x.model_dump(mode="json")
        row.update(id="interface_"+token,ports=[{"owner":owner,"anchor_id":"port_"+token+"_"+str(i)} for i,owner in enumerate(pair)])
        rows.append(row)
    if seen!=expected:raise ValueError("Missing blueprint relationships; classify unknown rather than inventing contact")
    return {"assembly_description":layout.assembly_description,"interfaces":rows,"coordinate_system":"shared scene coordinates, Y up, illustrative unless sourced","scientific_certification":False}

def audit_layout(contract,graph,measured):
    anchors={(a["component_id"],a["id"]):a for a in measured.get("anchors",[])}
    parts={p.id:p for p in graph.parts}
    frames={f["id"]:f for f in measured.get("rest_frames",[])}
    rows=[]
    for item in contract["interfaces"]:
        row={"id":item["id"],"relation":item["relation"],"provenance":item["provenance"],"ports":item["ports"]}
        if item["relation"]!="coincident":
            row["status"]="not_point_contact"
        else:
            points=[anchors.get((p["owner"],p["anchor_id"])) for p in item["ports"]]
            if not all(points):
                row["status"]="missing_measured_ports"
            else:
                a,b=points
                gap=dist(a["world_point"],b["world_point"])
                target=max(dist(x["world_point"],item["world_point"]) for x in points)
                # Local AABB evidence is advisory, not proof of surface contact.
                bounds=[]
                for x in points:
                    box=frames.get(x["component_id"],{}).get("local_bounds")
                    q=x["local_point"]
                    bounds.append(None if not box else sum(max(lo-v,0,v-hi)**2 for lo,v,hi in zip(box["min"],q,box["max"]))**.5)
                row.update(gap=gap,target_error=target,tolerance=item["tolerance"],port_aabb_distance=bounds,
                    status="within_declared_tolerance" if gap<=item["tolerance"] and target<=item["tolerance"] and all(v is not None and v<=item["tolerance"] for v in bounds) else "outside_declared_tolerance")
        rows.append(row)
    contacts=[x for x in rows if x["relation"]=="coincident"]
    return {"interfaces":rows,"declared_contacts":len(contacts),"within_tolerance":sum(x["status"]=="within_declared_tolerance" for x in contacts),"missing_ports":sum(x["status"]=="missing_measured_ports" for x in contacts),"scientific_certification":False,"note":"Measured rest-frame port agreement only; not mesh-surface contact, dynamic closure, or scientific proof."}
