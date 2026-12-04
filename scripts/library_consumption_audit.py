"""Compare declared numerical bindings with the actual 81 worker samples.
A successful recording is not proof of library consumption or scientific validity.
"""
import json,math,sys
from pathlib import Path

def audit(report):
    lib=report.get("scientific_library") or {}
    workspace=lib.get("workspace") or {}
    rows=(lib.get("state_binding_audit") or {}).get("bindings",[])
    samples=report.get("scene_phase_samples") or []
    result={"phase_count":len(samples),"scientific_certification":False,"state_bindings":[],"geometry_calls":None}
    for row in rows:
        if row.get("status")!="bound":continue
        sid,tid=row["state_id"],row["track_id"]
        values=workspace.get("tracks",{}).get(tid,[])
        actual=[(s.get("graph",{}).get("behavior") or {}).get("states",{}).get(sid) for s in samples]
        valid=(len(values)==len(actual)==81 and all(type(v) in (int,float) and math.isfinite(v) for v in values+actual) and all(abs(s.get("progress",-1)-i/80)<1e-8 for i,s in enumerate(samples)))
        error=max(abs(a-b) for a,b in zip(values,actual)) if valid else None
        scale=max(1,max(abs(v) for v in values)) if valid else 1
        result["state_bindings"].append({"state_id":sid,"track_id":tid,"varying":valid and max(values)-min(values)>1e-12*scale,"max_error":error,"matches":valid and error<=1e-7*scale})
    if samples:
        result["geometry_calls"]=samples[0].get("graph",{}).get("geometry_capabilities")
    result["geometry_helper_invocations"]=sum(sum(r["calls"].values()) for r in (result["geometry_calls"] or []))
    result["varying_track_verified"]=any(r["varying"] and r["matches"] for r in result["state_bindings"])
    result["all_bound_tracks_verified"]=bool(result["state_bindings"]) and all(r["matches"] for r in result["state_bindings"])
    result["recording_checks"]=report.get("checks",{})
    return result

if __name__=="__main__":
    folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
    for directory in [folder,folder/"refined"]:
        source=directory/"results.json"
        if not source.exists():continue
        result=audit(json.loads(source.read_text()))
        (directory/"library-consumption.json").write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    # No false pass when recording or actual varying numerical binding is absent.
    main=folder/"library-consumption.json"
    if not main.exists():raise SystemExit("No actual recorded evidence")
    result=json.loads(main.read_text())
    if not (result["varying_track_verified"] and result["all_bound_tracks_verified"] and result["phase_count"]==81 and result["recording_checks"].get("visible_3d_motion")):raise SystemExit("Library consumption not demonstrated")
