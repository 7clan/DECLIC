"""Source-scoped failure receipts, not model training or automatic reuse.
Persist only diagnostic codes and identities, not PDF text, generated code or
user content. Exact source+context+scope matching prevents cross-document reuse."""
import json,hashlib,os,tempfile,re
from pathlib import Path
def identity_key(identity):
    if set(identity)!={"source_sha256","context_sha256","scope_sha256"} or any(not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{64}",v) for v in identity.values()):raise ValueError("Exact source, context and scope digests required")
    return hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
def collect_failure_codes(ledger):
    codes=[]
    if ledger.get("planning_recovery",{}).get("repairs"):codes.append("invalid_tool_assignment_recovered")
    if ledger.get("planning_recovery",{}).get("rejected_records"):codes.append("rejected_plan_record")
    if ledger.get("owners_without_geometry_feature_plan"):codes.append("owner_without_feature_plan")
    if any(r.get("status") in ("missing_owner","missing_geometry") for r in ledger.get("geometry_progress",[])):codes.append("missing_owner_or_geometry")
    if any(r.get("review_status") in ("partial","missing","occluded","incorrect","contradicted_by_geometry_inventory") for r in (ledger.get("review") or {}).get("rows",[])):codes.append("advisory_visual_defect")
    if ledger.get("status")=="planning_unavailable":codes.append("planning_unavailable")
    return sorted(set(codes))
def save_failure_receipt(directory,identity,ledger,report_sha256):
    key=identity_key(identity)
    if not isinstance(report_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",report_sha256):raise ValueError("Report digest required")
    d=Path(directory);d.mkdir(parents=True,exist_ok=True)
    target=d/(key+"-"+report_sha256+".json")
    row={"identity":identity,"report_sha256":report_sha256,"codes":collect_failure_codes(ledger),"scientific_certification":False}
    fd,path=tempfile.mkstemp(dir=d,prefix=".failure-")
    try:
        with os.fdopen(fd,"w") as f:json.dump(row,f,sort_keys=True)
        try:os.link(path,target)
        except FileExistsError:
            if json.loads(target.read_text())!=row:raise ValueError("Conflicting immutable failure receipt")
    finally:
        if os.path.exists(path):os.unlink(path)
    return target
def recall_failure_codes(directory,identity):
    key=identity_key(identity);rows=[]
    matches=sorted(Path(directory).glob(key+"-*.json"))
    for p in matches[:128]:
        row=json.loads(p.read_text())
        if row.get("identity")!=identity or p.name!=key+"-"+row.get("report_sha256","")+".json":raise ValueError("Failure receipt identity mismatch")
        rows.append(row)
    return {"codes":sorted({c for r in rows for c in r["codes"]}),"report_count":len(rows),"available_report_count":len(matches),"unread_report_count":max(0,len(matches)-len(rows)),"scope":"exact source/context/user-selected scope; advisory diagnostics only"}
