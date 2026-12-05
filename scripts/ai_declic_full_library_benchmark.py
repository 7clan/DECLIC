"""Local controller + shared numerical and typed physical library, separate from JS baseline."""
import json,math,time,resource,shutil,sys
from pathlib import Path
import fitz
from app.scientific_library import CATALOG,menu,evaluate
from app.library_structural import compile_lesson
from app.structural_scene3d import Blueprint,Graph
from app.physical_behavior import PhysicalBehaviorModel
SRC=Path("ai-declic-proof");OUT=Path("ai-declic-library-proof");OUT.mkdir(exist_ok=True)
contracts=json.loads((SRC/"expected-contracts.json").read_text())
shutil.copyfile(SRC/"expected-contracts.json",OUT/"expected-contracts.json")
report={"catalogue_size":len(CATALOG),"cases":{},"document_capability_retrieval":{},"scientific_certification":False}
for name,expected in contracts.items():
    start=time.perf_counter()
    original=json.loads((SRC/(name+".json")).read_text())
    plan=Blueprint.model_validate(original["blueprint"]);graph=Graph.model_validate(original["graph"])
    rows={p.id:p for p in graph.parts}
    # The learned classifier chooses a supported motion family. Numeric inputs
    # remain explicit source values. Only the shared library computes tracks.
    calls=[];states=[];constraints=[];bindings=[];lookups=[]
    with fitz.open(SRC/(name+".pdf")) as doc:source="\n".join(p.get_text() for p in doc)
    for idx,d in enumerate(original["decisions"]):
        cid=d["id"];move=d["motion"];part=rows[cid]
        desc=next(c for c in plan.components if c.id==cid)
        lookup=menu(desc.silhouette_profile+" "+desc.function)
        lookups.append({"id":cid,"retrieved":lookup["retrieved"],"geometry_operator":d["shape"],"motion_operator":move,"geometry_module":bool(part.module_code)})
        if move=="fixed":continue
        # Axis is in the explicit source record, not benchmark expectations.
        from app.ai_declic_compile import parse_source
        r=next(r for r in parse_source(source) if r["id"]==cid)
        axis=r["axis"];amp=d["normalized_amplitude"];sid="state"+str(idx);tid="track"+str(idx)
        expr=repr(amp)+"*p" if move=="spin" else repr(amp)+"*sin(2*pi*p)"
        # Scene coordinates are illustrative dimensionless lengths. Radians
        # are declared explicitly for angular motion.
        unit="rad" if move in ("spin","oscillate") else "1"
        calls.append({"id":tid,"capability":"expression","operation":{"expression":expr,"unit":unit}})
        states.append({"id":sid,"unit":unit,"domain":[min(0.,amp) if move=="spin" else -abs(amp),max(0.,amp) if move=="spin" else abs(amp)],"rate_per_second":0,"cyclic":False})
        bindings.append({"state_id":sid,"track_id":tid})
        prop="rotation."+axis if move in ("spin","oscillate") else "position."+axis
        val=sid if move in ("spin","oscillate") else repr(float(part.local_offset["xyz".index(axis)]))+"+"+sid
        constraints.append({"id":"motion"+str(idx),"type":"custom_expression","target_component_id":cid,"params":{"inputs":[sid],"target_property":prop,"expression":val}})
    workspace=evaluate({"calls":calls,"parameters":[]})
    behavior=PhysicalBehaviorModel.model_validate({"state_variables":states,"constraints":constraints,"events":[],"telemetry_targets":[]})
    lesson,audit=compile_lesson(plan,graph,behavior,workspace,bindings)
    assert len(workspace["tracks"])==len(calls) and all(len(v)==81 for v in workspace["tracks"].values())
    assert len(audit["bindings"])==len(bindings) and all(x["status"]=="bound" and not x["outside_declared_domain"] for x in audit["bindings"]),audit
    # Independently compare each computed track to the prescribed analytic law.
    max_error=0.
    for call, d in zip(calls,[x for x in original["decisions"] if x["motion"]!="fixed"]):
        expected_track=[d["normalized_amplitude"]*(i/80 if d["motion"]=="spin" else math.sin(2*math.pi*i/80)) for i in range(81)]
        max_error=max(max_error,max(abs(a-b) for a,b in zip(workspace["tracks"][call["id"]],expected_track)))
    assert max_error<1e-8
    (OUT/(name+".json")).write_text(json.dumps({**original,"lesson":lesson,"behavior":behavior.model_dump(mode="json"),"workspace":workspace,"state_binding_audit":audit,"library_lookups":lookups,"baseline_motion_audit":original.get("motion_audit"),"motion_audit":{"library_motion_enabled":True,"scientific_certification":False}},indent=2))
    report["cases"][name]={"geometry_preserved":True,"bound_tracks":len(bindings),"max_analytic_error":max_error,"seconds":time.perf_counter()-start,"lookups":lookups}
# Retrieval from actual lecture text, no fabricated geometry or numerical inputs.
if len(sys.argv)>1:
    with fitz.open(sys.argv[1]) as d:texts=[p.get_text() for p in d]
    report["document_capability_retrieval"]={"pages":len(texts),"page_results":[{"page":i+1,"retrieved":menu(text[:6000])["retrieved"]} for i,text in enumerate(texts)],"scope":"candidate retrieval, not proof of applicability or autonomous reconstruction"}
report["peak_process_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
(OUT/"library-controller-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
