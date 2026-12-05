"""Read-only construction evidence. No generation decisions or quality gates."""
import json,sys
from pathlib import Path

def audit(report):
    lib=report.get("scientific_library") or {}
    bp={r["id"]:r for r in (lib.get("blueprint") or {}).get("components",[])}
    graph={r["id"]:r for r in (lib.get("graph") or {}).get("parts",[])}
    samples=report.get("scene_phase_samples") or []
    first=(samples[0].get("graph") or {}) if samples else {}
    inv={r["id"]:r for r in first.get("inventory",[])}
    caps={r["id"]:r.get("calls",{}) for r in first.get("geometry_capabilities",[])}
    rows=[]
    for k,c in bp.items():
        if c.get("kind")!="physical":continue
        p=graph.get(k,{})
        kinds=[x.get("kind") for x in p.get("shapes",[])]
        calls=caps.get(k,{})
        rows.append({"id":k,"name":c.get("name"),"intent":c.get("geometry_intent"),"profile":c.get("silhouette_profile"),"source_basis":c.get("source_basis"),"function":c.get("function"),
            "primitive_kinds":kinds,"custom_module":bool(p.get("module_code","").strip()),"actual_helper_calls":calls,
            "runtime_meshes":inv.get(k,{}).get("meshes"),"runtime_geometry_objects":inv.get(k,{}).get("geometry_objects"),
            "primitive_plus_custom_review":bool(kinds and p.get("module_code","").strip()),
            "complex_profile_without_profile_helper_review":c.get("geometry_intent")=="curved_profile" and not any(calls.get(x,0)>0 for x in ("sweep","extrude","revolve")),
            "declared_but_missing":k not in graph})
    return {"source_context_sha256":report.get("source_context_sha256"),"geometry_sha256":(lib.get("motion_audit") or {}).get("geometry_sha256"),
            "source_images":lib.get("source_images"),"phase_count":len(samples),"physical_parts":rows,
            "stage_attempts":[{"stage":r.get("stage"),"provider":r.get("provider"),"model":r.get("model"),"status":r.get("status"),"response_count":len(r.get("raw_responses",[]))} for r in lib.get("stage_attempts",[])],
            "note":"Review flags are not proof of duplicate surfaces or fidelity. Intent, mesh inventory and helper invocation counts are diagnostic only; no visual acceptance or scientific certification."}
if __name__=="__main__":
    folder=Path(sys.argv[1]);p=folder/"results.json"
    result=audit(json.loads(p.read_text())) if p.exists() else {"status":"no_recording_report"}
    (folder/"construction-fidelity-audit.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
