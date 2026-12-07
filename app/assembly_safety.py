"""Protect valid records during schema repairs; verify explicit constraints.
No inferred physical contacts or subject-specific templates.
"""
import copy
from collections import Counter
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field
from .geometry_contract import normalize_raw_geometry

def parent_cycle_owners(rows):
    """Identify only edges participating in parent cycles, not their descendants."""
    parents={r["id"]:r.get("parent_id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str)}
    cycles=set()
    for start in parents:
        visited={};path=[];k=start
        while k in parents:
            if k in visited:
                cycles.update(path[visited[k]:]);break
            visited[k]=len(path);path.append(k);k=parents[k]
    return cycles

def cyclic_spatial_edges(rows):
    """Identify actual cyclic parent/attachment edges; preserve noncyclic
    dependencies, including valid children of an affected component."""
    deps={}
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get("id"),str):continue
        a=r.get("attachment")
        deps[r["id"]]=[(field,k) for field,k in (("parent_id",r.get("parent_id")),("attachment",a.get("target_id") if isinstance(a,dict) else None)) if isinstance(k,str)]
    def reaches(start,target):
        stack=[start];seen=set()
        while stack:
            k=stack.pop()
            if k==target:return True
            if k in seen:continue
            seen.add(k);stack.extend(v for _,v in deps.get(k,[]))
        return False
    return {(k,field) for k,edges in deps.items() for field,v in edges if reaches(v,k)}

def preserve_schema_repair(original,repaired):
    from .structural_scene3d import Part,Chapter
    rows=original.get("parts",[])
    locked={}
    if isinstance(rows,list) and len(rows)<=64:
        counts=Counter(r.get("id") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
        for r in rows:
            if not isinstance(r,dict) or not isinstance(r.get("id"),str) or counts[r["id"]]!=1:continue
            try:
                normalized,_=normalize_raw_geometry({"parts":[r]})
                part=Part.model_validate(normalized["parts"][0])
                if not part.helper and not part.shapes and not part.module_code.strip():continue
                locked[part.id]=normalized["parts"][0]
            except (ValueError,TypeError,AttributeError,KeyError):continue
    # A syntactically valid part may still have an unresolved spatial reference.
    # Do not lock that reference merely because the Part schema accepted it.
    # Geometry, material, pose and valid references remain locked.
    known={r["id"] for r in original.get("parts",[]) if isinstance(r,dict) and isinstance(r.get("id"),str)}
    cyclic=cyclic_spatial_edges(original.get("parts",[]))
    data=copy.deepcopy(repaired);rows=data.get("parts")
    if not isinstance(rows,list) or len(rows)>64:raise ValueError("Invalid repair part list")
    if any(not isinstance(r,dict) or not isinstance(r.get("id"),str) for r in rows):raise ValueError("Invalid repair part ID")
    ids=[r["id"] for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError("Duplicate repair part ID")
    edits=[]
    for i,r in enumerate(rows):
        if r["id"] in locked:
            old=copy.deepcopy(locked[r["id"]])
            unresolved=[]
            for key,ref in (("parent_id",old.get("parent_id")),("attachment",(old.get("attachment") or {}).get("target_id"))):
                if ref is not None and (ref not in known or ref==r["id"] or ((r["id"],key) in cyclic)):
                    if key in r:
                        old[key]=copy.deepcopy(r[key]);unresolved.append(key)
            if unresolved:edits.append({"id":r["id"],"action":"released_only_unresolved_spatial_reference","fields":unresolved})
            if r!=old:edits.append({"id":r["id"],"action":"restored_schema_valid_record"})
            rows[i]=copy.deepcopy(old)
    for k,r in locked.items():
        if k not in ids:
            rows.append(copy.deepcopy(r));edits.append({"id":k,"action":"restored_omitted_record"})
    if len(rows)>64:raise ValueError("Repair exceeds graph budget after preservation")
    if cyclic_spatial_edges(rows):raise ValueError("Unresolved parent cycle or attachment dependency cycle after scoped repair")
    # A duplicate anchor ID can otherwise make behavior silently bind to the wrong owner.
    anchor_ids=[a.get("id") for r in rows for a in r.get("named_anchors",[]) or [] if isinstance(a,dict) and isinstance(a.get("id"),str)]
    if len(set(anchor_ids))!=len(anchor_ids):raise ValueError("Duplicate named anchor identity after scoped repair; resolve ambiguous owner explicitly")
    steps=original.get("steps")
    if isinstance(steps,list) and 1<=len(steps)<=6:
        try:
            for s in steps:Chapter.model_validate(s)
        except (ValueError,TypeError):pass
        else:
            if steps!=data.get("steps"):
                data["steps"]=copy.deepcopy(steps);edits.append({"action":"preserved_valid_chapters"})
    return data,{"locked_ids":sorted(locked),"edits":edits,"scientific_certification":False}

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
class FixedPose(Strict):
    kind:Literal["fixed_pose"]
    component_id:str
    evidence:str=Field(min_length=8,max_length=300)
class AnchorCoincidence(Strict):
    kind:Literal["coincident_anchors"]
    anchor_a:str
    anchor_b:str
    evidence:str=Field(min_length=8,max_length=300)
class ConstantDistance(Strict):
    kind:Literal["constant_anchor_distance"]
    anchor_a:str
    anchor_b:str
    evidence:str=Field(min_length=8,max_length=300)
SourceInvariant=Annotated[FixedPose|AnchorCoincidence|ConstantDistance,Field(discriminator="kind")]

def compile_invariants(invariants,graph):
    parts={p.id:p for p in graph.parts}
    pairs=[(a.id,(p.id,a.local_point)) for p in graph.parts for a in p.named_anchors]
    anchors=dict(pairs)
    if len(anchors)!=len(pairs):raise ValueError("Ambiguous canonical anchor IDs")
    rows=[];seen=set()
    for item in invariants:
        if isinstance(item,FixedPose):
            if item.component_id not in parts:raise ValueError("Unknown fixed component: "+item.component_id)
            key=(item.kind,item.component_id)
            row={"kind":item.kind,"component_id":item.component_id}
        else:
            if item.anchor_a==item.anchor_b or item.anchor_a not in anchors or item.anchor_b not in anchors:raise ValueError("Invariant requires two distinct canonical anchors")
            a,b=anchors[item.anchor_a],anchors[item.anchor_b]
            if item.kind=="coincident_anchors" and a[0]==b[0]:raise ValueError("Coincident interface requires different owners")
            key=(item.kind,*sorted((item.anchor_a,item.anchor_b)))
            row={"kind":item.kind,"a":{"id":item.anchor_a,"component_id":a[0],"local_point":list(a[1])},"b":{"id":item.anchor_b,"component_id":b[0],"local_point":list(b[1])}}
        if key in seen:raise ValueError("Duplicate motion invariant")
        seen.add(key);rows.append({**row,"evidence":item.evidence})
    return rows


def measured_verdict(receipt,expected=None):
    """No observations, missing coverage or unavailable measurement is not a pass."""
    if not isinstance(receipt,dict):return "unverified"
    if receipt.get("status")=="violated":return "violated"
    nonfinite=receipt.get("nonfinite_count",0)
    if type(nonfinite) is not int or nonfinite<0:return "unverified"
    if nonfinite:return "violated"
    if receipt.get("phases")!=81:return "unverified"
    checks=receipt.get("checks")
    if not isinstance(checks,list) or not checks:return "unverified"
    if any(not isinstance(c,dict) for c in checks):return "unverified"
    for c in checks:
        observations=c.get("observations");violations=c.get("violations")
        if type(observations) is not int or type(violations) is not int or not 0<=violations<=observations<=81:return "unverified"
    if any(c["violations"]>0 for c in checks):return "violated"
    if expected is not None:
        def key(row,compiled):
            kind=row.get("kind")
            if kind=="fixed_pose":return (kind,row.get("component_id"))
            if kind not in ("coincident_anchors","constant_anchor_distance"):return None
            if compiled:
                a,b=row.get("a",{}).get("id"),row.get("b",{}).get("id")
            else:a,b=row.get("anchor_a"),row.get("anchor_b")
            if not isinstance(a,str) or not isinstance(b,str) or a==b:return None
            return (kind,*sorted((a,b)))
        want=[key(r,True) for r in expected]
        have=[key(r,False) for r in checks]
        if not want or None in want or None in have or len(set(want))!=len(want) or len(set(have))!=len(have) or set(want)!=set(have):return "unverified"
        # Do not accept a receipt with internally inconsistent numerical fields.
        import math
        for c in checks:
            tol,error=c.get("tolerance"),c.get("max_error")
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (tol,error)) or tol<=0 or error<0:return "unverified"
            if error>tol:return "violated"
            if c["kind"]=="fixed_pose":
                lin=c.get("max_linear_error")
                if type(lin) not in (int,float) or not math.isfinite(lin) or lin<0:return "unverified"
                if lin>1e-6:return "violated"
    if all(c.get("observations")==81 and c.get("violations")==0 for c in checks) and receipt.get("status")=="measured_declared_checks_pass":return "declared_checks_pass"
    return "unverified"


def sampled_clearance_candidates(samples,pairs):
    """Conservative broad phase on measured world AABBs. AABB overlap is
    only a collision candidate; nested shells and contact may be intentional.
    Pairs must be explicitly requested; never assume every pair excludes contact."""
    import math
    if len(samples)!=81 or any(abs(r.get("progress",-1)-i/80)>1e-8 for i,r in enumerate(samples)):raise ValueError("Complete 81 phases required")
    if not isinstance(pairs,list) or len(pairs)>128:raise ValueError("Pair budget")
    def box(row):
        if not row:return None
        a,b=row.get("min"),row.get("max")
        if not isinstance(a,list) or not isinstance(b,list) or len(a)!=3 or len(b)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in a+b) or any(x>y for x,y in zip(a,b)):return None
        return a,b
    rows=[];seen=set()
    for p in pairs:
        a,b=p["a"],p["b"];key=tuple(sorted((a,b)))
        if a==b or key in seen or not isinstance(p.get("evidence"),str) or not p["evidence"].strip():raise ValueError("Explicit unique pair and evidence required")
        required=p.get("minimum_clearance")
        if required is not None and (type(required) not in (int,float) or not math.isfinite(required) or required<0):raise ValueError("Nonnegative finite requested clearance")
        seen.add(key);overlap=[];touch=[];unknown=[];gaps=[];clearance_candidates=[]
        for i,s in enumerate(samples):
            by={r["id"]:r for r in s["graph"].get("parts",[]) if isinstance(r,dict) and "id" in r}
            A,B=box(by.get(a)),box(by.get(b))
            if A is None or B is None:unknown.append(i);continue
            ext=[min(A[1][j],B[1][j])-max(A[0][j],B[0][j]) for j in range(3)]
            if min(ext)>1e-8:overlap.append(i)
            elif min(ext)>=-1e-8:touch.append(i)
            gap=math.hypot(*(max(0,-x) for x in ext));gaps.append(gap)
            if required is not None and gap<required:clearance_candidates.append(i)
        rows.append({"a":a,"b":b,"evidence":p["evidence"],"overlap_candidate_phases":overlap,"touch_candidate_phases":touch,"unmeasured_phases":unknown,"minimum_aabb_gap":min(gaps) if gaps else None,"requested_minimum_clearance":required,"aabb_clearance_candidate_phases":clearance_candidates,"clearance_status":"not_requested" if required is None else "requires_mesh_distance_check" if clearance_candidates else "unverified" if unknown else "sampled_aabb_lower_bound_meets_clearance","status":"overlap_candidates_require_narrow_phase" if overlap else "unverified" if unknown else "sampled_aabbs_no_volume_overlap","mesh_collision_certified":False})
    return {"rows":rows,"phase_count":81,"scientific_certification":False}


def solve_anchor_translations(parts,links,tolerance=1e-7):
    """Solve translation-only assembly with known world-oriented local offsets.
    Fixed origins remain fixed. Underdetermined or conflicting components are
    reported, not silently placed. Does not solve unknown rotations."""
    import math
    import numpy as np
    if not 1<=len(parts)<=64 or len(links)>128 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Assembly solver budget")
    ids=[p["id"] for p in parts]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate owner")
    def vec(v):
        x=np.asarray(v,float)
        if x.shape!=(3,) or not np.isfinite(x).all():raise ValueError("Finite 3D vector required")
        return x
    fixed={p["id"]:vec(p["fixed_origin"]) for p in parts if "fixed_origin" in p}
    free=[k for k in ids if k not in fixed]
    M=[];rhs=[]
    for link in links:
        a,b=link["a"],link["b"]
        if a==b or a not in ids or b not in ids or not str(link.get("evidence","")).strip():raise ValueError("Explicit interface required")
        target=vec(link["offset_b"])-vec(link["offset_a"]);row=np.zeros(len(free))
        for k,sign in ((a,1),(b,-1)):
            if k in fixed:target-=sign*fixed[k]
            else:row[free.index(k)]+=sign
        M.append(row);rhs.append(target)
    A=np.asarray(M,float).reshape((len(M),len(free)));B=np.asarray(rhs,float).reshape((-1,3))
    if free:
        if not len(links):return {"status":"underdetermined","positions":None,"nullity":3*len(free)}
        X,_,rank,_=np.linalg.lstsq(A,B,rcond=None)
        if rank<len(free):
            residual=A@X-B
            error=float(np.max(np.linalg.norm(residual,axis=1))) if len(residual) else 0.
            if error>tolerance:return {"status":"inconsistent_constraints","positions":None,"nullity":3*(len(free)-int(rank)),"max_interface_residual":error,"scientific_certification":False}
            return {"status":"underdetermined","positions":None,"nullity":3*(len(free)-int(rank)),"max_interface_residual":error,"scientific_certification":False}
    else:X=np.empty((0,3))
    residual=A@X-B
    error=float(np.max(np.linalg.norm(residual,axis=1))) if len(residual) else 0.
    positions={**{k:v.tolist() for k,v in fixed.items()},**dict(zip(free,X.tolist()))}
    return {"status":"solved_declared_translation_constraints" if error<=tolerance else "inconsistent_constraints","positions":positions if error<=tolerance else None,"max_interface_residual":error,"scientific_certification":False}


def fit_rigid_anchor_alignment(local_points,target_points,tolerance=1e-6):
    """Proper rotation and translation from explicitly paired landmarks.
    No guessed correspondences or unknown global joint constraints."""
    import math,numpy as np
    A=np.asarray(local_points,float);B=np.asarray(target_points,float)
    if A.shape!=B.shape or A.ndim!=2 or A.shape[1]!=3 or not 3<=len(A)<=64 or not np.isfinite(A).all() or not np.isfinite(B).all() or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Explicit finite paired landmarks required")
    a=A-A.mean(axis=0);b=B-B.mean(axis=0)
    if np.linalg.matrix_rank(a)<2 or np.linalg.matrix_rank(b)<2:
        return {"status":"underdetermined_rotation","rotation":None,"translation":None}
    U,S,Vt=np.linalg.svd(a.T@b);D=np.eye(3);D[-1,-1]=np.sign(np.linalg.det(Vt.T@U.T))
    R=Vt.T@D@U.T;t=B.mean(axis=0)-R@A.mean(axis=0)
    errors=np.linalg.norm((A@R.T+t)-B,axis=1)
    residual=float(max(errors));ok=residual<=tolerance
    return {"status":"solved_declared_rigid_alignment" if ok else "inconsistent_rigid_alignment","rotation":R.tolist() if ok else None,"translation":t.tolist() if ok else None,"max_residual":residual,"determinant":float(np.linalg.det(R)),"scientific_certification":False}



def solve_prismatic_displacement(origin,target,axis,tolerance=1e-6):
    """Resolve translation along a declared axis in one shared frame.
    Report transverse incompatibility rather than silently projecting an inconsistent target.
    """
    import math,numpy as np
    a,b,u=(np.asarray(v,float) for v in (origin,target,axis))
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (a,b,u)) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Finite prismatic interface inputs required")
    n=float(np.linalg.norm(u))
    if n<=1e-12:raise ValueError("Prismatic interface requires nonzero axis")
    u=u/n;delta=b-a;d=float(delta@u);transverse=float(np.linalg.norm(delta-d*u))
    return {"status":"solved_declared_prismatic_displacement" if transverse<=tolerance else "incompatible_prismatic_target","signed_displacement":d if transverse<=tolerance else None,"translation":(d*u).tolist() if transverse<=tolerance else None,"transverse_residual":transverse,"scientific_certification":False}



def solve_revolute_displacement(pivot,axis,rest_point,target_point,tolerance=1e-6):
    """Compute the signed principal rotation taking a known point to a target
    around a declared axis. Reject axial/radial mismatch and undefined angles.
    """
    import math,numpy as np
    o,u,a,b=(np.asarray(v,float) for v in (pivot,axis,rest_point,target_point))
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (o,u,a,b)) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Finite revolute inputs required")
    n=float(np.linalg.norm(u))
    if n<=1e-12:raise ValueError("Revolute axis must be nonzero")
    u=u/n;a=a-o;b=b-o
    za,zb=float(a@u),float(b@u);ar=a-za*u;br=b-zb*u;ra,rb=float(np.linalg.norm(ar)),float(np.linalg.norm(br))
    residual=max(abs(za-zb),abs(ra-rb))
    if residual>tolerance:return {"status":"incompatible_revolute_target","angle_rad":None,"residual":residual}
    if min(ra,rb)<=tolerance:return {"status":"underdetermined_revolute_angle","angle_rad":None,"residual":residual}
    angle=math.atan2(float(u@np.cross(ar,br)),float(ar@br))
    return {"status":"solved_declared_revolute_displacement","angle_rad":angle,"axis":u.tolist(),"pivot":o.tolist(),"residual":residual,"scope":"Principal angle only; unwrapped turns require a trajectory","scientific_certification":False}


def audit_rigid_link_trajectory(endpoints,length,tolerance=1e-6):
    """Check explicit paired XYZ endpoint samples against a fixed rigid length.
    Does not move endpoints, repair loop closure or establish mesh contact.
    """
    import math
    if len(endpoints)!=81 or type(length) not in (int,float) or not math.isfinite(length) or length<=0 or type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Rigid link trajectory contract")
    errors=[]
    for i,r in enumerate(endpoints):
        a,b=r["a"],r["b"]
        if any(not isinstance(v,(list,tuple)) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in (a,b)):raise ValueError("Finite endpoint coordinates required")
        errors.append(abs(math.dist(a,b)-length))
    return {"status":"declared_length_preserved" if max(errors)<=tolerance else "incompatible_rigid_link_trajectory","max_length_error":max(errors),"violating_sample_indices":[i for i,e in enumerate(errors) if e>tolerance],"observations":len(errors),"scientific_certification":False}


def solve_two_link_joint(a,b,length_a,length_b,plane_normal,side=1,tolerance=1e-7):
    """Position an intermediate joint with two prescribed link lengths.
    Explicit plane normal and branch sign; no inferred bend or automatic contact."""
    import math,numpy as np
    vectors=[np.asarray(v,float) for v in (a,b,plane_normal)]
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in vectors) or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in (length_a,length_b,tolerance)) or type(side) is not int or side not in (-1,1):raise ValueError("Explicit finite two-link geometry required")
    a,b,n=vectors;d=b-a;dist=float(np.linalg.norm(d));nl=float(np.linalg.norm(n))
    if dist<=tolerance or nl<=tolerance:return {"status":"underdetermined_joint","joint":None}
    if dist>length_a+length_b+tolerance or dist<abs(length_a-length_b)-tolerance:return {"status":"unreachable_endpoints","joint":None}
    u=d/dist;n=n/nl
    if abs(float(n@u))>tolerance:return {"status":"incompatible_bend_plane","joint":None}
    x=(length_a**2-length_b**2+dist**2)/(2*dist);h2=length_a**2-x*x
    if h2< -tolerance*max(length_a,length_b):return {"status":"unreachable_endpoints","joint":None}
    v=np.cross(n,u);v=v/np.linalg.norm(v);joint=a+x*u+side*math.sqrt(max(0,h2))*v
    residual=max(abs(float(np.linalg.norm(joint-a))-length_a),abs(float(np.linalg.norm(joint-b))-length_b))
    return {"status":"solved_declared_joint" if residual<=tolerance else "numerical_residual_exceeds_tolerance","joint":joint.tolist() if residual<=tolerance else None,"max_length_error":residual,"scientific_certification":False}


def audit_solid_overlap(mesh_a,mesh_b,transform_a,transform_b,tolerance=1e-8):
    """Boolean overlap of closed oriented triangle solids in a common frame.
    Positive volume indicates penetration; zero volume cannot distinguish touch from clearance.
    No inferred exclusion pairs, and no continuous-time collision assertion.
    """
    import math,numpy as np
    from manifold3d import Manifold,Mesh
    if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Positive volume tolerance required")
    def solid(raw,transform):
        v=np.asarray(raw["vertices"],float);f=np.asarray(raw["triangles"]);m=np.asarray(transform,float)
        if v.ndim!=2 or v.shape[1]!=3 or not 4<=len(v)<=12000 or not np.isfinite(v).all() or f.ndim!=2 or f.shape[1]!=3 or not 4<=len(f)<=24000 or f.dtype.kind not in "iu" or f.min()<0 or f.max()>=len(v):raise ValueError("Bounded indexed triangle mesh required")
        if m.shape!=(4,4) or not np.isfinite(m).all() or not np.allclose(m[3],[0,0,0,1],atol=1e-12) or np.linalg.det(m[:3,:3])<=1e-12:raise ValueError("Proper finite affine transform required")
        world=v@m[:3,:3].T+m[:3,3]
        s=Manifold(Mesh(vert_properties=np.ascontiguousarray(world,dtype=np.float32),tri_verts=np.ascontiguousarray(f,dtype=np.uint32)))
        if s.is_empty() or s.volume()<=0 or not math.isfinite(s.volume()):raise ValueError("Mesh not accepted as positive closed solid")
        return s
    a,b=solid(mesh_a,transform_a),solid(mesh_b,transform_b)
    overlap=a^b
    volume=0. if overlap.is_empty() else float(overlap.volume())
    if not math.isfinite(volume) or volume<0:raise ValueError("Invalid solid intersection")
    return {"status":"positive_solid_overlap" if volume>tolerance else "no_positive_overlap_above_tolerance","intersection_volume":volume,"volume_tolerance":tolerance,"scope":"Closed mesh Boolean intersection at supplied transforms; zero is not proven clearance","scientific_certification":False}


def audit_spherical_containment(lumen,transform,centers,radius,tolerance=1e-7,segments=24):
    """Check tracer volume outside the explicitly supplied closed lumen volume.
    Lumen is empty space represented as a positive solid, not enclosing wall.
    Polygonal sphere approximation and sampled phases only."""
    import math,numpy as np
    from manifold3d import Manifold
    if len(centers)!=81 or type(radius) not in (int,float) or not math.isfinite(radius) or radius<=0 or type(segments) is not int or not 8<=segments<=48 or segments%4:raise ValueError("Explicit tracer size and sample contract")
    sphere=Manifold.sphere(radius,segments);m=sphere.to_mesh()
    tracer={"vertices":m.vert_properties[:,:3].tolist(),"triangles":m.tri_verts.tolist()}
    full=float(sphere.volume());rows=[]
    for i,p in enumerate(centers):
        if not isinstance(p,(list,tuple)) or len(p)!=3 or not all(type(x) in (int,float) and math.isfinite(x) for x in p):raise ValueError("Finite center")
        t=np.eye(4);t[:3,3]=p
        r=audit_solid_overlap(lumen,tracer,transform,t,tolerance)
        outside=max(0.,full-r["intersection_volume"])
        rows.append({"phase":i/80,"outside_volume":outside,"status":"outside_declared_lumen" if outside>tolerance else "contained_within_volume_tolerance"})
    return {"rows":rows,"tracer_mesh_volume":full,"scope":"Explicit lumen solid and approximated tracer volume; not proof of fluid dynamics or exact sphere containment","scientific_certification":False}


def audit_declared_interface_bounds(samples,pairs,tolerance=1e-6):
    """Audit explicit pairs over actual world bounding boxes; separation can disprove contact.
    Overlapping boxes cannot prove connection. No automatic inference from functional links."""
    import math
    if len(samples)!=81 or not 1<=len(pairs)<=64 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Bounds interface contract")
    out=[]
    for p in pairs:
        errors=[];missing=[]
        for i,s in enumerate(samples):
            try:
                a,b=s[p["a"]],s[p["b"]]
                if any(len(x[k])!=3 or not all(math.isfinite(v) for v in x[k]) for x in (a,b) for k in ("min","max")) or any(l>h for x in (a,b) for l,h in zip(x["min"],x["max"])):raise ValueError("Invalid bounds")
                gap=math.hypot(*(max(0,a["min"][j]-b["max"][j],b["min"][j]-a["max"][j]) for j in range(3)))
                errors.append((i,gap))
            except (KeyError,TypeError,ValueError):missing.append(i)
        out.append({"a":p["a"],"b":p["b"],"missing_phases":missing,"separated_phases":[i for i,e in errors if e>tolerance],"max_gap":max((e for _,e in errors),default=None),"contact_verified":False})
    return {"rows":out,"scope":"Conservative AABB separation evidence, no positive contact assertion"}


def audit_transport_owner_bounds(samples,tracer,owners,tolerance=1e-6):
    """Detect a tracer AABB separated from every declared waypoint owner.
    Overlap does not establish containment and a gap may be a valid open span."""
    import math
    if len(samples)!=81 or not 1<=len(owners)<=32 or tracer in owners or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Explicit transport owner contract")
    rows=[];missing=[]
    for i,s in enumerate(samples):
        try:
            boxes=[s[k] for k in (tracer,*owners)]
            if any(len(b[k])!=3 or not all(math.isfinite(v) for v in b[k]) for b in boxes for k in ("min","max")) or any(lo>hi for b in boxes for lo,hi in zip(b["min"],b["max"])):raise ValueError("Invalid bounds")
            a=boxes[0];gaps=[math.hypot(*(max(0,a["min"][j]-b["max"][j],b["min"][j]-a["max"][j]) for j in range(3))) for b in boxes[1:]]
            rows.append({"phase":i/80,"minimum_gap":min(gaps)})
        except (KeyError,TypeError,ValueError):missing.append(i)
    return {"rows":rows,"missing_phases":missing,"separated_from_all_owner_phases":[round(r["phase"]*80) for r in rows if r["minimum_gap"]>tolerance],"max_minimum_gap":max((r["minimum_gap"] for r in rows),default=None),"scope":"Conservative spatial separation from declared owner bounds; not material containment proof"}


def audit_declared_anchor_gap(samples,connections,tolerance=1e-6):
    """World-space measured attachment endpoints, not component origins."""
    import math
    if len(samples)!=81 or not 1<=len(connections)<=64 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Explicit attachment contract")
    rows=[]
    for c in connections:
        gaps=[];missing=[]
        for i,s in enumerate(samples):
            try:
                a,b=s[c["a"]],s[c["b"]]
                if any(len(p)!=3 or not all(type(x) in (float,int) and math.isfinite(x) for x in p) for p in (a,b)):raise ValueError("Invalid anchor")
                gaps.append((i,math.dist(a,b)))
            except (KeyError,TypeError,ValueError):missing.append(i)
        rows.append({"id":c["id"],"max_gap":max((e for _,e in gaps),default=None),"missing_phases":missing,"separated_phases":[i for i,e in gaps if e>tolerance],"scope":"Declared anchor coincidence only, not solid contact"})
    return rows


def solve_two_link_trajectory(endpoint_a,endpoint_b,length_a,length_b,plane_normal,side=1,tolerance=1e-7):
    """Solve the same explicitly specified bend branch across all 81 phases.
    Unreachable phases remain unresolved; never interpolate invented joints."""
    if len(endpoint_a)!=81 or len(endpoint_b)!=81:raise ValueError("81 ordered endpoint samples required")
    rows=[]
    for i,(a,b) in enumerate(zip(endpoint_a,endpoint_b)):
        r=solve_two_link_joint(a,b,length_a,length_b,plane_normal,side,tolerance)
        rows.append({"phase":i/80,**r})
    valid=[r for r in rows if r["joint"] is not None]
    return {"rows":rows,"unresolved_phases":[i for i,r in enumerate(rows) if r["joint"] is None],"max_length_error":max((r["max_length_error"] for r in valid),default=None),"joints":[r["joint"] for r in rows] if len(valid)==81 else None,"scientific_certification":False}
