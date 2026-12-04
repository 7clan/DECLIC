"""Exact archived renderer failure replay; no new AI, no geometry code edits."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from scripts.studio3d_rest_inspection import inspect_assembled_world

def main():
    archive=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    with ZipFile(archive) as z:
        body=z.read("results.json")
    assert hashlib.sha256(body).hexdigest()=="8bbc8af974e2c13ea0638e31c7e64fd467c7017d897cb0508cb728e39eb794ab"
    source=json.loads(body)
    assert source["error"]=="Point dimension"
    code=source["steps"][0]["code3d"]
    assert all(step["code3d"]==code for step in source["steps"])
    (out/"archived-world.js").write_text(code)
    (out/"archived-report.json").write_bytes(body)
    report={"archive_artifact":15792341469,"original_error":source["error"],"world_sha256":hashlib.sha256(code.encode()).hexdigest(),"scientific_certification":False,"video_verified":False}
    trace={}
    try:
        actual=inspect_assembled_world(code,causal=True,inspection_only=True,trace=trace)
        (out/"actual-scene.json").write_text(json.dumps(actual,indent=2))
        causal=actual["causal_audit"];frames=causal["frames"]
        lib=source["scientific_library"]
        checks=[]
        for r in lib["state_binding_audit"]["bindings"]:
            if r["status"]!="bound":continue
            expected=lib["workspace"]["tracks"][r["track_id"]]
            observed=[f["states"][r["state_id"]] for f in frames]
            error=max(abs(a-b) for a,b in zip(expected,observed))
            checks.append({"state_id":r["state_id"],"max_error":error,"verified":len(observed)==len(expected)==81 and error<=1e-7})
        report.update(phase_count=len(frames),runtime_errors=causal["errors"],bindings=checks,geometry_capabilities=actual.get("geometry_capabilities"),inventory=actual["inventory"])
        report["runtime_recovered"]=len(frames)==81 and not causal["errors"] and bool(checks) and all(c["verified"] for c in checks) and sum(r["calls"].get("sweep",0) for r in actual.get("geometry_capabilities",[]))>=2
        assert report["runtime_recovered"],"Archived renderer recovery not demonstrated"
    except Exception as e:
        report.update(runtime_recovered=False,error=str(e))
        raise
    finally:
        report["inspection_trace"]=trace
        (out/"recovery-report.json").write_text(json.dumps(report,indent=2))
        print(json.dumps(report))
if __name__=="__main__":main()
