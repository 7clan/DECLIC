"""Independent geometry check of the controlled moving-thin-lens PDF.
This is a benchmark oracle only; it is never supplied to the scene builder.
Checks actual cylinder/cone transforms, not author claims or motion pixels.
"""
import json,sys
from pathlib import Path
import numpy as np

def ends(row):
    m=np.asarray(row["matrix_world"],float).reshape(4,4,order="F")
    box=row["local_bounds"]
    lo,hi=np.asarray(box["min"]),np.asarray(box["max"])
    center=(lo+hi)/2
    a=center.copy();b=center.copy()
    a[1]=lo[1];b[1]=hi[1]
    return [(m@np.r_[v,1])[:3] for v in (a,b)]

def segment_error(actual,expected):
    a,b=actual;c,d=expected
    return float(min(max(np.linalg.norm(a-c),np.linalg.norm(b-d)),max(np.linalg.norm(a-d),np.linalg.norm(b-c))))

def audit(receipts,tracks):
    assert len(receipts)==81
    s,v,h=(tracks[k] for k in ("s_calc","v_calc","h_calc"))
    assert len(s)==len(v)==len(h)==81
    errors={k:0. for k in ("object","image","horizontal_ray","refracted_ray","central_ray","lens_normal","lens_center")}
    missing=[]
    measured_lens_phases=0;unnamed_lens_phases=0
    ids=None
    # Source specifies metres and a fixed optical X axis. The benchmark
    # requires this coordinate convention for measurement; no animation
    # templates or subject-dependent runtime code are used.
    for i,frame in enumerate(receipts):
        assert abs(frame["progress"]-i/80)<1e-8
        graph=frame["graph"]
        assert not graph.get("truncated"),"Incomplete mesh receipt"
        rows=[r for r in graph["transforms"] if r.get("visible") and r.get("local_bounds") and r.get("vertices",0)>=3]
        # This fixture's author contract uses the generic solidPath and
        # vectorGlyph helper names, and an explicitly named lens mesh.
        paths=[ends(r) for r in rows if r["name"].startswith("path-segment-")]
        shafts=[r for r in rows if r["name"]=="vector-shaft"]
        heads=[r for r in rows if r["name"]=="vector-head"]
        arrows=[]
        for a in shafts:
            p,q=ends(a)
            for b in heads:
                r,t=ends(b)
                if np.linalg.norm(q-r)<1e-6:arrows.append((p,t))
        obj=np.array([-s[i],0,0]);ot=obj+[0,.03,0]
        img=np.array([v[i],0,0]);it=img+[0,h[i],0]
        incident=np.array([0,.03,0]);focus=np.array([.1,0,0]);center=np.zeros(3)
        def check(key,actual,expected):
            if not actual:
                missing.append({"phase":i,"quantity":key});return
            errors[key]=max(errors[key],min(segment_error(a,expected) for a in actual))
        check("object",arrows,(obj,ot));check("image",arrows,(img,it))
        check("horizontal_ray",paths,(ot,incident))
        # Permit a single segment or two segments split at the focal point.
        options=[segment_error(a,(incident,it)) for a in paths]
        if paths:
            options.append(max(min(segment_error(a,(incident,focus)) for a in paths),min(segment_error(a,(focus,it)) for a in paths)))
            errors["refracted_ray"]=max(errors["refracted_ray"],min(options))
            options=[segment_error(a,(ot,it)) for a in paths]
            options.append(max(min(segment_error(a,(ot,center)) for a in paths),min(segment_error(a,(center,it)) for a in paths)))
            errors["central_ray"]=max(errors["central_ray"],min(options))
        else:missing.append({"phase":i,"quantity":"rays"})
        lenses=[r for r in rows if r["name"].strip().casefold()=="lens"]
        if not lenses:
            # A missing name must not be reported as zero geometric error.
            # Infer a unique thin planar candidate near the source lens centre
            # for diagnostic measurements, while retaining the naming failure.
            unnamed_lens_phases+=1
            missing.append({"phase":i,"quantity":"named lens mesh"})
            for r in rows:
                if r["name"].startswith(("path-segment-","vector-")):continue
                m=np.asarray(r["matrix_world"]).reshape(4,4,order="F")
                lo,hi=np.asarray(r["local_bounds"]["min"]),np.asarray(r["local_bounds"]["max"])
                ext=np.sort((hi-lo)*np.linalg.norm(m[:3,:3],axis=0))
                c=(m@np.r_[(lo+hi)/2,1])[:3]
                if ext[1]>=.03 and ext[0]<=.4*ext[1] and np.linalg.norm(c)<.0005:lenses.append(r)
        if len(lenses)!=1:
            missing.append({"phase":i,"quantity":"unique measurable lens geometry"})
        else:
            measured_lens_phases+=1
            row=lenses[0];m=np.asarray(row["matrix_world"]).reshape(4,4,order="F")
            lo,hi=np.asarray(row["local_bounds"]["min"]),np.asarray(row["local_bounds"]["max"])
            ext=(hi-lo)*np.linalg.norm(m[:3,:3],axis=0)
            j=int(np.argmin(ext));axis=m[:3,j];axis=axis/np.linalg.norm(axis)
            errors["lens_normal"]=max(errors["lens_normal"],float(np.linalg.norm(np.cross(axis,[1,0,0]))))
            errors["lens_center"]=max(errors["lens_center"],float(np.linalg.norm((m@np.r_[(lo+hi)/2,1])[:3])))
            if sorted(ext)[0]>.4*sorted(ext)[1] or sorted(ext)[1]<.03:
                missing.append({"phase":i,"quantity":"thin lens geometry"})
        current={r["id"] for r in rows if r["name"].startswith("path-segment-") or r["name"].strip().casefold() in ("lens","vector-shaft","vector-head")}
        if len(lenses)==1:current.add(lenses[0]["id"])
        if ids is None:ids=current
        elif ids!=current:missing.append({"phase":i,"quantity":"persistent geometry"})
    passed=not missing and all(x<=.0005 for k,x in errors.items() if k!="lens_normal") and errors["lens_normal"]<=.02
    if measured_lens_phases!=81:
        errors["lens_normal"]=None;errors["lens_center"]=None
    return {"measured_lens_phases":measured_lens_phases,"unnamed_lens_phases":unnamed_lens_phases,"status":"passed" if passed else "rejected","scope":"Controlled optical benchmark endpoint and lens geometry only; still requires independent visual and educational review.","maximum_errors":errors,"missing_count":len(missing),"first_missing":missing[:12]}

def main():
    root=Path(sys.argv[1])
    response=json.loads((root/"revised-response.json").read_text())
    tracks=response["scientific_library"]["workspace"]["tracks"]
    receipts=json.loads((root/"causality/phase-receipts.json").read_text())
    result=audit(receipts,tracks)
    (root/"optical-geometry-audit.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)
    if result["status"]!="passed":raise SystemExit(1)
if __name__=="__main__":main()
