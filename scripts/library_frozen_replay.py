"""Frozen reference: download verified historical artifact, attach library clock,
then compare 81 real worker samples without changing source or geometry.
"""
import json,hashlib,sys,math
from pathlib import Path
from zipfile import ZipFile
from app.library_frozen_integration import integrate,decode,fingerprint

ARCHIVE="a4b3cb7b31fad2bb585c85490a53bb6bc9d1fadfd036f9faeac77c73c55ee99d"
LESSON="d4150176e459444daa2f010bae8b6d49680e9414a7c8da0734b91c74305a0fc4"
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
def prepare(archive,out):
    out.mkdir(parents=True,exist_ok=True)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE
    with ZipFile(archive) as z:
        raw=z.read("selected-lesson.json")
        assert hashlib.sha256(raw).hexdigest()==LESSON
        assert raw==z.read("original/lesson.json")
        assert json.loads(z.read("variant-selection.json"))["selected_variant"]=="original"
        assert json.loads(z.read("input-manifest.json"))["source_sha256"]=="1eba7319adb7919ebca1ca0fe4c4c170835a560d9523c4325079a972cb1baab8"
        lesson=json.loads(raw)
        chosen=json.loads(z.read("original/candidate-selection.json"))["selected_stage"]
        (out/"historical-causal-samples.json").write_bytes(z.read(chosen+"-causal-samples.json"))
        (out/"historical-input-manifest.json").write_bytes(z.read("input-manifest.json"))
    updated,audit=integrate(lesson)
    dump(out/"integration-audit.json",audit)
    for name,body in [("original",raw),("library",json.dumps(updated,ensure_ascii=False,indent=2).encode())]:
        folder=out/name;folder.mkdir(exist_ok=True)
        (folder/"lesson.json").write_bytes(body)
        (folder/"lesson.sha256").write_text(hashlib.sha256(body).hexdigest())
    assert audit["status"]=="bound" and audit["bound_states"]
    print("Frozen geometry and behavior verified; library-bound states:",audit["bound_states"])

def compare(out):
    from scripts.studio3d_rest_inspection import inspect_assembled_world
    results={}
    for name in ("original","library"):
        code=json.loads((out/name/"lesson.json").read_text())["world_code"]
        trace={}
        try:
            result=inspect_assembled_world(code,causal=True,inspection_only=True,trace=trace)
            dump(out/name/"measured-scene.json",result)
            results[name]=result
        finally:dump(out/name/"inspection-timing.json",trace)
    a,b=results["original"],results["library"]
    af,bf=a["causal_audit"]["frames"],b["causal_audit"]["frames"]
    report={"sample_counts":[len(af),len(bf)],"rest_frames_identical":a["rest_frames"]==b["rest_frames"],"geometry_inventory_identical":a["inventory"]==b["inventory"],"runtime_errors":[a["causal_audit"]["errors"],b["causal_audit"]["errors"]],"max_numeric_differences":{},"categorical_differences":[],"scientific_certification":False}
    def walk(x,y,path,section):
        if type(x) in (int,float) and type(y) in (int,float):
            err=abs(x-y);report["max_numeric_differences"][section]=max(err,report["max_numeric_differences"].get(section,0))
        elif isinstance(x,dict) and isinstance(y,dict) and set(x)==set(y):
            for k in x:walk(x[k],y[k],path+"."+k,section)
        elif isinstance(x,list) and isinstance(y,list) and len(x)==len(y):
            for i,(u,v) in enumerate(zip(x,y)):walk(u,v,path+"."+str(i),section)
        elif x!=y:report["categorical_differences"].append({"path":path,"original":x,"library":y})
    for i,(x,y) in enumerate(zip(af,bf)):
        for section in ("states","events","measurements","components","anchor_positions","guide_axes","warnings"):
            walk(x.get(section),y.get(section),str(i)+"."+section,section)
    report["equivalent_at_sampled_phases"]=(report["sample_counts"]==[81,81] and report["rest_frames_identical"] and report["geometry_inventory_identical"] and not any(report["runtime_errors"]) and not report["categorical_differences"] and all(v<=1e-7 for v in report["max_numeric_differences"].values()))
    dump(out/"equivalence-report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="categorical_differences"}))
    return report["equivalent_at_sampled_phases"]

if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]),Path(sys.argv[3]))
    elif not compare(Path(sys.argv[2])):raise SystemExit(1)
