"""Compare explicit point placement on an immutable generated graph.
Raw authored anchor pairs are selected for this diagnostic, not inferred for production.
No model calls, geometry edits, subject-specific production rules or certification.
"""
import json,zipfile,sys,copy,hashlib
from pathlib import Path
p=Path(sys.argv[2]);p.mkdir(exist_ok=True)
z=zipfile.ZipFile(sys.argv[1])
r=json.loads(z.read("results.json"))
lib=r["scientific_library"]
raw=json.loads(next(a for a in lib["stage_attempts"] if a["stage"]=="geometry")["raw_responses"][0])
ids={x["id"] for x in raw["parts"] if x.get("attachment") and {"child_anchor","target_anchor"}<=x["attachment"].keys() and x["attachment"].get("gap",0)==0}
assert ids
code=r["full_response"]["steps"][0]["code3d"];prefix="return api.assembleGraph("
assert code.startswith(prefix) and code.endswith(");")
a=json.loads(code[len(prefix):-2]);b=copy.deepcopy(a)
for row in b["parts"]:
    if row["id"] in ids:row["attachment"]["placement_owner"]="point"
for x,y in zip(a["parts"],b["parts"]):
    assert x["module_code"]==y["module_code"] and x["shapes"]==y["shapes"]
assert a["motion_code"]==b["motion_code"]
for name,data in [("original",a),("point-owned",b)]:
    (p/(name+".json")).write_text(json.dumps({"lesson":{"world_code":prefix+json.dumps(data,separators=(",",":"))+");"}}))
(p/"expected-contracts.json").write_text(json.dumps({"original":[],"point-owned":[]}))
(p/"manifest.json").write_text(json.dumps({"archive_sha256":hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest(),"explicit_anchor_pairs":sorted(ids),"scope":"Replay of authored point pairs interpreted as sole rest-placement authority. Motion and geometry unchanged. Independent visual review required."},indent=2))
