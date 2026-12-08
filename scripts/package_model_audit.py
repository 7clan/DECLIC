"""Benchmark-only identity and cache audit; not a subject-specific production rule."""
import json,sys
from pathlib import Path
def read(folder):
    result=json.loads((folder/"result.json").read_text());d=result["decision"]
    assert d["decision"]=="reuse" and d["id"].startswith("franka_emika_panda/"),d
    return d,folder/f"loaded-{result['loaded'].index(d['id'])}"
baseline=Path(sys.argv[1]);cold=Path(sys.argv[2]);warm=Path(sys.argv[3])
c,cf=read(cold);w,wf=read(warm)
cr=json.loads((cf/"package-receipt.json").read_text());wr=json.loads((wf/"package-receipt.json").read_text())
assert cr["downloaded_archive"] and not cr["cached_before_load"],cr
assert wr["cached_before_load"] and not wr["downloaded_archive"] and wr["network_isolated"],wr
assert cr["model_oid"]==wr["model_oid"] and cr["archive_sha256"]==wr["archive_sha256"]
# Entry point may differ if requested task requires a different source scene.
result={"cold":cr,"warm":wr,"same_model_package":True,"same_entry_point":c["id"]==w["id"],"baseline_result":None}
if (baseline/"result.json").exists():result["baseline_result"]=json.loads((baseline/"result.json").read_text())
Path("cache-comparison.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
