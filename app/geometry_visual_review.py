"""Source-independent review cues for constructed geometry, never a quality certificate.
Coincident volumes can be intentional, and analytic primitives can be exact.
These cues identify what deserves source-to-render review rather than banning shapes.
"""
import math,itertools
def geometry_review(plan,graph,frames):
    parts={p.id:p for p in graph.parts}
    physical={c.id:c for c in plan.components if c.kind=="physical" and c.id in parts}
    findings=[]
    for k,c in physical.items():
        p=parts[k]
        if p.module_code.strip() and any(s.kind=="box" and tuple(s.size)==(1,1,1) and tuple(s.offset)==(0,0,0) and tuple(s.rotation)==(0,0,0) for s in p.shapes):
            findings.append({"code":"unit_box_with_custom_geometry","ids":[k],"evidence":"Centered unit cube alongside generated geometry; review whether it is intentional"})
        if c.geometry_intent in ("multi_part","curved_profile") and len(p.shapes)==1 and not p.module_code.strip() and p.shapes[0].kind in ("box","sphere","cylinder","cone","taperedCylinder","hollowCylinder"):
            findings.append({"code":"primitive_profile_review","ids":[k],"evidence":c.silhouette_profile})
    bounds={}
    for f in frames or []:
        k=f.get("id");b=f.get("local_bounds");m=f.get("matrix_world")
        if k not in physical or not b or not m or len(m)!=16:continue
        corners=[[sum(m[j*4+i]*p[j] for j in range(3))+m[12+i] for i in range(3)] for p in itertools.product(*zip(b["min"],b["max"]))]
        lo=[min(p[i] for p in corners) for i in range(3)];hi=[max(p[i] for p in corners) for i in range(3)]
        if not all(math.isfinite(x) for x in lo+hi):continue
        bounds[k]=(lo,hi)
    for a,b in itertools.combinations(sorted(bounds),2):
        lo,hi=bounds[a];ql,qh=bounds[b]
        v=math.prod(max(0,h-l) for l,h in zip(lo,hi));w=math.prod(max(0,h-l) for l,h in zip(ql,qh))
        if min(v,w)<=1e-12:continue
        overlap=math.prod(max(0,min(hi[i],qh[i])-max(lo[i],ql[i])) for i in range(3))/min(v,w)
        # Near-identical world bounding volumes, rather than mere shared origin
        # or a small object naturally contained by a larger enclosure.
        ratio=min(v,w)/max(v,w)
        if overlap>=.92 and ratio>=.7:
            findings.append({"code":"coincident_volume_review","ids":[a,b],"overlap_smaller_aabb":round(overlap,6),"volume_ratio":round(ratio,6),"evidence":"Near-identical occupied bounds; possible collapsed layout, legitimate nested solids also possible"})
    return {"findings":findings,"measured_parts":len(bounds),"review_required":bool(findings),"scientific_certification":False,"note":"World AABBs and declared geometry intent are advisory, not visual recognition or mesh intersection tests."}

def recorded_motion_review(samples):
    probes=[s.get("visual",{}).get("motion_framing") for s in samples]
    probe=next((p for p in probes if isinstance(p,dict) and p.get("views")),None)
    if not probe:return {"status":"unmeasured"}
    differences=[float(x) for v in probe["views"] for x in v.get("differences",[]) if isinstance(x,(int,float)) and math.isfinite(x)]
    if not differences:return {"status":"unmeasured"}
    return {"status":"no_probe_pixel_change" if max(differences)==0 else "pixel_change_observed","maximum_changed_fraction":max(differences),"view_count":len(probe["views"]),"note":"Only fixed-camera sampled geometry pixels; does not identify which object moved."}
