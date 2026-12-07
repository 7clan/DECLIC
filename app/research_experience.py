"""Small positive/negative experience store inspired by ManimAgent.
Only evidence-backed generalizable records; no subject templates, no automatic
promotion of a model's self-assessment. Retrieval is advisory, not a gate."""
import hashlib,json,re,math
def record_experience(records,entry):
    required={"kind","capability","failure_mode","lesson","before_sha256","after_sha256","verification","source_run"}
    if set(entry)!=required or entry["kind"] not in ("positive","negative") or entry["verification"]!="measured_and_reviewed":raise ValueError("Explicit reviewed evidence required")
    for k in ("before_sha256","after_sha256"):
        if not re.fullmatch("[0-9a-f]{64}",entry[k]):raise ValueError("Invalid evidence identity")
    if entry["before_sha256"]==entry["after_sha256"] or not all(isinstance(entry[k],str) and entry[k].strip() for k in ("capability","failure_mode","lesson","source_run")):raise ValueError("Distinct evidence and nonempty general lesson required")
    ident=hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()
    return [*records,{"id":ident,**entry}] if not any(r["id"]==ident for r in records) else records
def retrieve_experience(records,query,limit_per_kind=3):
    if not 1<=limit_per_kind<=8:raise ValueError("Retrieval budget")
    tokens=lambda s:set(re.findall(r"[a-z0-9]+",s.lower()))
    q=tokens(query);out={}
    for kind in ("positive","negative"):
        ranked=[]
        for r in records:
            if r["kind"]!=kind:continue
            w=tokens(" ".join(r[k] for k in ("capability","failure_mode","lesson")))
            score=len(q&w)/math.sqrt(max(1,len(q)*len(w)))
            # Single generic word overlap is weak evidence for a multiword query.
            # Leave the memory empty rather than inject an unrelated lesson.
            if len(q&w)>=min(2,len(q)) and score:ranked.append((score,r["id"],r))
        out[kind]=[{"score":s,**r} for s,_,r in sorted(ranked,key=lambda x:(-x[0],x[1]))[:limit_per_kind]]
    return out
