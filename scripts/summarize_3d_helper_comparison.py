"""Summarize actual evidence, not educational approval."""
import json
from pathlib import Path
root=Path("arabic-pdf-3d-proof")
rows=[]
for variant in ("pure","helpers","examples"):
    p=root/variant
    report=json.loads((p/"results.json").read_text()) if (p/"results.json").exists() else {}
    motions=report.get("motion_checks",[])
    codes=list(dict.fromkeys(s.get("code3d","") for s in report.get("steps",[]) if s.get("code3d")))
    rows.append({"variant":variant,"exit_status":int((p/"exit-status.txt").read_text()),"generation":report.get("generation"),"source_context_sha256":report.get("source_context_sha256"),"checks":report.get("checks",{}),"error":report.get("error"),"motion_chapters":sum(bool(x.get("moving")) for x in motions),"tested_chapters":len(motions),"helper_calls":{name:sum(c.count("api."+name+"(") for c in codes) for name in ("cylinder","hollowCylinder","alignY","segment","pointOn","cutaway","expose","track","phase","chapter")},"videos":[x.name for x in p.glob("*.mp4")],"educational_review":"pending"})
hashes=[r["source_context_sha256"] for r in rows]
result={"arms":rows,"identical_source_context":bool(all(hashes) and len(set(hashes))==1),"limitations":"One stochastic generation per arm; runtime success does not establish scientific accuracy. Pure uses only standard Three.js geometry and animation plus common label/bounds presentation tools. Check actual helper usage. No ranking if quota prevents a comparison."}
(root/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
