"""Test the known frozen building motion failure using the actual worker.
Subject-specific expectations are test-only, derived from archived descriptions.
No historical source code, geometry, or motion is changed.
"""
import json,sys,zipfile
from pathlib import Path
from scripts.studio3d_rest_inspection import inspect_assembled_world
from app.assembly_safety import measured_verdict
out=Path("geometry-proof")
with zipfile.ZipFile(Path(sys.argv[1])/"16000542553.zip") as z:
    n=next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")
    archive=json.loads(z.read(n))
fixed=[{"kind":"fixed_pose","component_id":c["id"],"evidence":c["function"]} for c in archive["scientific_library"]["blueprint"]["components"] if c["id"] in ("support_A","support_F")]
assert len(fixed)==2
prefix="return api.assembleGraph("
code=json.loads((out/"building-dimensions-only.json").read_text())["lesson"]["world_code"]
assert code.startswith(prefix) and code.endswith(");")
payload=json.loads(code[len(prefix):-2])
payload["motion_preflight"]={"phase_count":81,"invariants":fixed}
observed=inspect_assembled_world(prefix+json.dumps(payload,separators=(",",":"))+");")
receipt=observed["motion_preflight"]
(out/"archived-building-motion-preflight.json").write_text(json.dumps(receipt,indent=2))
assert measured_verdict(receipt)=="violated",receipt
assert receipt["phases"]==81 and len(receipt["checks"])==2
assert all(c["observations"]==81 and c["violations"]>0 and abs(c["max_error"]-.1)<1e-6 for c in receipt["checks"]),receipt
print(json.dumps(receipt,indent=2))
