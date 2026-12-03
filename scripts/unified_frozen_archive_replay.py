"""Read-only replay of the six exact failed/partial frozen compilation archives.
A successful test run means the audit executed, not that all archived lessons
were scientifically recovered. No live inference or invented missing stages."""
import hashlib,json,sys,traceback
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,assemble_payload
from app.unified_semantics import reconcile_blueprint,reconcile_references,reconcile_declaration
from app.unified_live_pipeline import build_unified_lesson,summarize_inspection
from scripts.studio3d_rest_inspection import inspect_assembled_world

PINNED={
 "stanford-arm":"f94fad6f142f3b7fbdf9e1a188304845dc0180d2569a3d940cbf4913a953496e",
 "four-stroke-engine":"5ab40aff0502496050609728a7a703da3f4b98890cee41b94c8d6e2174142d66",
 "pendulum":"68198ce083e3805c39ab8bbbe1a212b54418415efaa8eb7bd23fc08aadb8d558",
 "rc-circuit":"bef00ed022579da5735747acac62a8d92009b14835f7ad4cd3853ca66b7f9b89",
 "thin-lens":"27a28013f3edc8c66053f40104c5db1caf2f4cdc595136b9dc45fb1c6d28d696",
 "heat-conduction":"3f6c337fdf8506f544e0a9e9df7b23dafce883649d41b20ca3cfc61401508118",
}

def run(name,path,out):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest==PINNED[name],(name,digest)
    row={"case":name,"archive_sha256":digest,"status":"not_started","scientific_certification":False,"live_ai":False}
    folder=out/name;folder.mkdir(parents=True,exist_ok=True)
    def save(n,v):(folder/(n+".json")).write_text(json.dumps(v,indent=2,allow_nan=False))
    try:
        with ZipFile(path) as z:
            def read(s):
                matches=[n for n in z.namelist() if n.endswith("/"+s) or n==s]
                if not matches:return None
                assert len(matches)==1,(s,matches)
                return json.loads(z.read(matches[0]))
            raw_plan=read("original-reconciled-blueprint.json") or read("blueprint-raw.json")
            plan_raw,receipt=reconcile_blueprint(raw_plan);save("blueprint-receipt",receipt)
            plan=Blueprint.model_validate(plan_raw)
            row["blueprint_valid"]=True
            raw_graph=read("original/original-construction.json")
            raw=read("original-physics-planner-declaration-raw.json")
            frames=read("original-rest-frames.json")
            if raw_graph is None:
                row.update(status="blueprint_recovered_downstream_missing",missing=["construction","mechanism_declaration","rest_frames"])
                return row
            graph=Graph.model_validate(raw_graph)
            plan,graph,receipt=reconcile_references(plan,graph);save("reference-receipt",receipt)
            static=assemble_payload(plan,graph.model_copy(update={"motion_code":""}))
            row["geometry_payload_valid"]=True
            trace={}
            try:
                measured=inspect_assembled_world(static["world_code"],inspection_only=True,trace=trace)
            finally:save("rest-browser-trace",trace)
            assert not trace.get("page_errors"),trace["page_errors"]
            row["rest_browser_inspected"]=True
            save("measured-rest",measured)
            if raw is None:
                row.update(status="geometry_recovered_declaration_missing",missing=["mechanism_declaration"])
                return row
            # Retain both archived rest evidence and fresh actual browser
            # observation; solve against the current exact graph.
            if frames is not None:save("archived-rest",frames)
            normalized,receipt=reconcile_declaration(raw);save("declaration-receipt",receipt)
            lesson,report=build_unified_lesson(plan,graph,raw,measured["rest_frames"],semantic=True)
            save("lesson",lesson);save("solver",report)
            row.update(backend=report["backend"],mathematics_status=report["mathematics_status"],joint_count=len(report["runtime_metadata"]["joints"]),
                       solver_accepted_phases=sum(f["accepted"] for f in report["frames"]),
                       visual_diagnostics=report.get("runtime_visual_diagnostics",[]))
            trace={}
            try:
                observed=inspect_assembled_world(lesson["world_code"],causal=True,inspection_only=True,unified_behavior=lesson["unified_behavior"],trace=trace)
            finally:save("runtime-browser-trace",trace)
            save("browser",observed)
            row.update(summarize_inspection(observed,meaningful=True,report=report))
            row["page_errors"]=trace.get("page_errors",[])
            if row["page_errors"]:row["status"]="browser_error"
            return row
    except Exception as e:
        row.update(status="blocked",error_type=type(e).__name__,detail=str(e)[:3000])
        (folder/"traceback.txt").write_text(traceback.format_exc())
        return row
    finally:
        save("summary",row)

if __name__=="__main__":
    root=Path(sys.argv[1]);out=Path("unified-frozen-replay-evidence");out.mkdir(exist_ok=True)
    rows=[run(n,root/(n+".zip"),out) for n in PINNED]
    (out/"summary.json").write_text(json.dumps(rows,indent=2))
    for r in rows:print(json.dumps(r),flush=True)
    # Do not convert a diagnostic fixture failure into a false pass. The
    # replay step preserves all outcomes and CI has a separate readiness gate.
    assert len(rows)==6 and all(r["archive_sha256"]==PINNED[r["case"]] for r in rows)
