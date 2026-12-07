import json,sys,zipfile
from pathlib import Path
from app.hinge_execution_audit import audit_hinges,audit_scales,audit_translations,audit_transport,audit_marker_envelope
out=Path("hinge-execution-proof");out.mkdir(exist_ok=True)
results={}
for aid in (16010898210,16010344406,16010183005,16010793989):
    with zipfile.ZipFile(Path(sys.argv[1])/(str(aid)+".zip")) as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")))
    lib=d["scientific_library"]
    r=audit_hinges(lib["graph"]["parts"],lib["motion_audit"]["intent"]["actions"],d["scene_phase_samples"])
    r["scales"]=audit_scales(lib["graph"]["parts"],lib["motion_audit"]["intent"]["actions"],d["scene_phase_samples"])
    r["translations"]=audit_translations(lib["graph"]["parts"],lib["motion_audit"]["intent"]["actions"],d["scene_phase_samples"])
    r["transport"]=audit_transport(lib["graph"]["parts"],lib["motion_audit"]["intent"]["actions"],d["scene_phase_samples"])
    r["marker_envelope"]=audit_marker_envelope(lib["graph"]["parts"],lib["motion_audit"]["intent"]["actions"],d["scene_phase_samples"])
    results[str(aid)]={"source_sha256":d["source_sha256"],**r}
(out/"relative-rotation-audit.json").write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
