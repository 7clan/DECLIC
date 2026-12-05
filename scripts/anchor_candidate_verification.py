"""Non-destructive rest-pose correction and independent renderer remeasurement.

No subject rules. Do not promote or modify the original recording, graph,
motion code, attachments or mesh definitions. Candidate static assembly only.
"""
import copy,json,math,sys,hashlib
from pathlib import Path
import numpy as np
from app.structural_scene3d import Blueprint,Graph,assemble_payload
from scripts.studio3d_rest_inspection import inspect_assembled_world

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def mats(rows):
    return {x["id"]:np.asarray(x["matrix_world"],dtype=float).reshape((4,4),order="F") for x in rows}
def candidate_graph(graph,frames,proposal):
    parts={p["id"]:p for p in graph["parts"]}
    if not proposal.get("consistent") or proposal.get("before_max",0)<=1e-5:raise ValueError("no consistent nonzero correction")
    # The first experiment intentionally avoids attachment recomputation.
    if any(p.get("attachment") for p in parts.values()):raise ValueError("attachment dependency needs separate solver")
    shifts={k:np.asarray(v,dtype=float) for k,v in proposal["shifts"].items()}
    if not set(shifts)<=set(parts) or not all(np.isfinite(v).all() for v in shifts.values()):raise ValueError("invalid shift inventory")
    matrix=mats(frames)
    inherited={}
    def shift(k):
        if k is None:return np.zeros(3)
        if k in inherited:return inherited[k]
        p=parts[k];parent=p.get("parent_id")
        inherited[k]=shifts[k] if k in shifts else shift(parent)
        return inherited[k]
    result=copy.deepcopy(graph);edits=[]
    for p in result["parts"]:
        k=p["id"];parent=p.get("parent_id")
        delta=shift(k)-shift(parent)
        if np.linalg.norm(delta)<=1e-10:continue
        local=np.linalg.solve(matrix[parent][:3,:3],delta) if parent else delta
        p["local_offset"]=(np.asarray(p["local_offset"])+local).tolist()
        edits.append({"id":k,"local_delta":local.tolist(),"world_delta":shift(k).tolist()})
    assert edits,"nonzero world shifts did not produce local edits"
    before=copy.deepcopy(graph);after=copy.deepcopy(result)
    for x in before["parts"]:x.pop("local_offset")
    for x in after["parts"]:x.pop("local_offset")
    assert before==after,"nontranslation change"
    return result,edits,{k:shift(k).tolist() for k in parts}

def remeasure_pairs(graph,frames,pairs):
    matrix=mats(frames);parts={p["id"]:p for p in graph["parts"]}
    bounds={r["id"]:r.get("local_bounds") for r in frames}
    out=[]
    for pair in pairs:
        u,v=pair["child"],pair["target"]
        a,b=parts[u],parts[v]
        found=[]
        for x in a.get("named_anchors",[]):
            for y in b.get("named_anchors",[]):
                role=x.get("functional_role","")
                if role.startswith("interface:") and role==y.get("functional_role"):found.append((role,x["local_point"],y["local_point"]))
        if len(found)!=1:continue
        role,p,q=found[0]
        def world(k,x):return (matrix[k]@np.array([*x,1.]))[:3]
        def outside(k,x):
            bb=bounds[k]
            if not bb:return None
            return float(np.linalg.norm(np.maximum(0,np.maximum(np.asarray(bb["min"])-x,np.asarray(x)-bb["max"]))))
        out.append({"role":role,"child":u,"target":v,"distance":float(np.linalg.norm(world(u,p)-world(v,q))),"child_anchor_outside_own_bounds":outside(u,p),"target_anchor_outside_own_bounds":outside(v,q)})
    return out

def main(folder):
    output=folder/"anchor-candidate-verification.json"
    result={"status":"unavailable","applied_to_original":False,"scientific_certification":False,"scope":"static rest verification only, not corrected motion or mesh contact"}
    try:
        r=json.loads((folder/"results.json").read_text());proposal=json.loads((folder/"anchor-translation-proposal.json").read_text())
        lib=r["scientific_library"];graph=lib["graph"];frames=r["scene_phase_samples"][0]["graph"]["rest_frames"]
        candidate,edits,shifts=candidate_graph(graph,frames,proposal)
        plan=Blueprint.model_validate(lib["blueprint"])
        # Retain motion code in the candidate file but disable it for both
        # static measurements, so old absolute position writes cannot mask edits.
        def inspect(data):
            static=Graph.model_validate({**data,"motion_code":""})
            return inspect_assembled_world(assemble_payload(plan,static)["world_code"],inspection_only=True)
        before=inspect(graph);after=inspect(candidate)
        first=remeasure_pairs(graph,before["rest_frames"],proposal["pairs"])
        last=remeasure_pairs(candidate,after["rest_frames"],proposal["pairs"])
        old=mats(before["rest_frames"]);new=mats(after["rest_frames"])
        errors={k:float(np.linalg.norm(new[k][:3,3]-old[k][:3,3]-np.asarray(shifts[k]))) for k in shifts}
        rotation_error=max(float(np.max(np.abs(old[k][:3,:3]-new[k][:3,:3]))) for k in shifts)
        bounds_preserved=all(a.get("local_bounds")==b.get("local_bounds") for a,b in zip(sorted(before["rest_frames"],key=lambda x:x["id"]),sorted(after["rest_frames"],key=lambda x:x["id"])))
        max_before=max((a["distance"] for a in first),default=None)
        max_after=max((a["distance"] for a in last),default=None)
        complete=len(first)==len(last)==proposal["constraints"] and bool(first)
        verified=bool(complete and max_before>1e-5 and max_after<1e-5 and max(errors.values(),default=0)<1e-5 and rotation_error<1e-6 and bounds_preserved)
        result.update(status="rest_anchor_alignment_verified" if verified else "rest_candidate_not_verified",verified=verified,edits=edits,
            before=first,after=last,max_before=max_before,max_after=max_after,world_translation_errors=errors,rotation_error=rotation_error,
            local_bounds_preserved=bounds_preserved,original_sha256=digest(graph),candidate_sha256=digest(candidate),
            warning="Anchor location outside own bounds or inside a void requires manual review. Rest alignment does not certify topology, mesh contact or motion.")
        (folder/"anchor-corrected-graph.json").write_text(json.dumps(candidate,indent=2))
    except (ValueError,KeyError,IndexError,RuntimeError,FileNotFoundError,TypeError,np.linalg.LinAlgError) as exc:
        result.update(status="unavailable_or_ineligible",reason=str(exc))
    output.write_text(json.dumps(result,indent=2));print(json.dumps(result))
if __name__=="__main__":main(Path(sys.argv[1]))
