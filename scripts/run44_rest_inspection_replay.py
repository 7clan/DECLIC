"""Zero-AI replay of the exact Run 44 construction and unchanged watchdog.

Run against the local application after frontend build. The old graphical
request is measured independently; a transient historical timeout may not
reproduce. Data-only inspection is a required preflight, not visual proof.
"""
import hashlib,json,math,sys
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,assemble_payload
from scripts.studio3d_rest_inspection import inspect_assembled_world

def replay(archive,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    report={"source_run":46631231149,"ai_calls":0,"results":{}}
    def save():
        (out/"replay.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    def attempt(name,code,inspection_only,causal=False):
        trace={}
        report["results"][name]=trace
        try:
            result=inspect_assembled_world(code,causal=causal,inspection_only=inspection_only,trace=trace)
            (out/(name+".json")).write_text(json.dumps(result,ensure_ascii=False,indent=2))
            return result
        except Exception as error:
            trace.setdefault("error",str(error)[:500])
            return None
        finally:save()
    digest=hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    assert digest=="238a49bf66008d89ff2b87a5e289b4b7b43298be523142b1e7161ae3ea62901e"
    report["archive_sha256"]=digest
    with ZipFile(archive) as z:
        plan=Blueprint.model_validate_json(z.read("original-reconciled-blueprint.json"))
        graph=Graph.model_validate_json(z.read("original/original-construction.json"))
    static=graph.model_copy(update={"motion_code":""})
    code=assemble_payload(plan,static)["world_code"]
    report.update(geometry_sha256=hashlib.sha256(code.encode()).hexdigest(),components=[{"id":p.id,"shape_count":len(p.shapes),"module_code_length":len(p.module_code)} for p in graph.parts])
    save()
    baseline=attempt("graphical_baseline",code,False)
    result=attempt("data_only",code,True)
    repeated=attempt("data_only_repeat",code,True)
    assert result is not None and repeated is not None,"Data-only inspection failed; see timings"
    expected={c.id for c in plan.components if c.kind=="physical"}
    frames=result["rest_frames"]
    assert {x["id"] for x in frames}=={p.id for p in graph.parts}
    assert expected<={x["id"] for x in result["inventory"] if x["geometry_objects"]>0}
    assert all(len(f["matrix_world"])==16 and all(math.isfinite(v) for v in f["matrix_world"]) for f in frames)
    assert all(f["local_bounds"] is not None for f in frames if f["id"] in expected)
    assert frames==repeated["rest_frames"],"Repeated data-only rest measurements changed"
    report["repeat_rest_frames_identical"]=True
    report["graphical_baseline_reproduced_timeout"]=baseline is None and "time limit exceeded" in report["results"]["graphical_baseline"].get("error","").lower()
    report["graphical_rest_frames_equal"]=None if baseline is None else frames==baseline["rest_frames"]
    save()
    if baseline is not None:assert report["graphical_rest_frames_equal"],"Data-only inspection changed assembled rest geometry"
    # Test the original initialization watchdog in the new mode and verify that
    # an untrusted public completion message cannot bypass the private port.
    assert attempt("runaway_private_port_guard","self.postMessage({kind:'done',camera:[0,0,1]});while(true){}",True) is None
    trace=report["results"]["runaway_private_port_guard"]
    assert trace["phase"]=="initialization" and "time limit exceeded" in trace.get("error","").lower()
    report["watchdog_preserved"]=True
    report["data_only_preflight_passed"]=True
    save()
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":replay(sys.argv[1],sys.argv[2])
