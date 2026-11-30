"""Advisory sampled measurements. No physical approval or automatic rejection."""
import math
from collections import defaultdict

def summarize_frames(frames):
    metrics=defaultdict(list);events={};warning_counts=defaultdict(int);prior={}
    for i,f in enumerate(frames):
        for cid,values in f.get("measurements",{}).items():
            for key,value in values.items():
                if isinstance(value,(int,float)) and math.isfinite(value):metrics[(cid,key)].append((f["progress"],value))
        for w in f.get("warnings",[]):warning_counts[(w["id"],w["message"])]+=1
        for eid,e in f.get("events",{}).items():
            s=events.setdefault(eid,{"fire_count":0,"active_samples":0,"active_duration_ratio":0,"first_trigger_state":None})
            active=bool(e["active"])
            was=prior.get(eid,False)
            if active:
                s["active_samples"]+=1
                if not was:
                    s["fire_count"]+=1
                    if s["first_trigger_state"] is None:s["first_trigger_state"]={"progress":f["progress"],"states":f["states"]}
            if i:s["active_duration_ratio"]+=(int(active)+int(was))*(f["progress"]-frames[i-1]["progress"])/2
            prior[eid]=active
    ranges={}
    for (cid,key),series in metrics.items():
        phase,peak=max(series,key=lambda v:abs(v[1]))
        vals=[v for _,v in series]
        ranges.setdefault(cid,{})[key]={"min":min(vals),"max":max(vals),"mean":sum(vals)/len(vals),"peak_abs":abs(peak),"peak_phase":phase,"samples":len(vals)}
    sample_ids=sorted({round(i*(len(frames)-1)/8) for i in range(9)}) if frames else []
    return {"sample_count":len(frames),"complete":len(frames)==81 and frames[0]["progress"]==0 and frames[-1]["progress"]==1,
            "constraints":ranges,"events":events,"warnings":[{"id":k[0],"message":k[1],"count":v} for k,v in warning_counts.items()],
            "state_trace":[{"progress":frames[i]["progress"],"states":frames[i]["states"]} for i in sample_ids],
            "note":"Sampled condition firing and geometric measurements, not proof of visible effects or scientific accuracy. Duration ratio is relative to the full normalized cycle; incomplete scans are marked."}

def compare_frames(before,after):
    earlier={round(f["progress"],9):f for f in before}
    later={round(f["progress"],9):f for f in after}
    stats={}
    for phase in sorted(earlier.keys()&later.keys()):
        old={p["id"]:p for p in earlier[phase].get("transforms",[])}
        new={p["id"]:p for p in later[phase].get("transforms",[])}
        for cid in sorted(old.keys()&new.keys()):
            a,b=old[cid],new[cid];s=stats.setdefault(cid,{"max_world_position_shift":0,"max_rotation_shift_rad":0,"max_scale_shift":0,"visibility_different_samples":0,"samples":0})
            dot=abs(sum(x*y for x,y in zip(a["quaternion"],b["quaternion"])))
            s["max_world_position_shift"]=max(s["max_world_position_shift"],math.dist(a["position"],b["position"]))
            s["max_rotation_shift_rad"]=max(s["max_rotation_shift_rad"],2*math.acos(min(1,dot)))
            s["max_scale_shift"]=max(s["max_scale_shift"],math.dist(a["scale"],b["scale"]))
            s["visibility_different_samples"]+=a["visible"]!=b["visible"];s["samples"]+=1
    return {"matched_phases":len(earlier.keys()&later.keys()),"component_shifts":stats,"note":"Changes may be intended; only compare same component IDs and normalized phases. Different model scales or semantics limit comparability. No automatic regression verdict."}
