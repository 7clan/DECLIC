import json
from pathlib import Path
OUT=Path("integrated-construction-proof")
prefix="return api.assembleGraph("
code=json.loads((OUT/"coupled.json").read_text())["lesson"]["world_code"]
payload=json.loads(code[len(prefix):-2])
for p in payload["parts"]:
    raw=p["module_code"]
    assert raw.startswith("api.indexedMesh(") and raw.endswith(");")
    p["module_code"]=raw[:-2]+',{"creaseAngleDegrees":45});'
new=prefix+json.dumps(payload,separators=(",",":"),ensure_ascii=False)+");"
assert len(new)<=24000
(OUT/"crease.json").write_text(json.dumps({"lesson":{"world_code":new}}))
contracts=json.loads((OUT/"expected-contracts.json").read_text());contracts["crease"]=[];(OUT/"expected-contracts.json").write_text(json.dumps(contracts))
(OUT/"crease-scope.json").write_text(json.dumps({"scope":"Controlled CAD geometry, identical triangle positions, altered normal attributes only","crease_degrees":45,"not_autonomous_pdf":True}))
