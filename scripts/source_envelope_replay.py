"""Replay exact Run 63 source response without contacting any AI provider."""
import hashlib,json,sys,zipfile
from app.behavioral_review import parse_source_items,repair_redundant_actor_static_conditions
path=sys.argv[1]
digest=hashlib.sha256(open(path,"rb").read()).hexdigest()
assert digest=="a4b3cb7b31fad2bb585c85490a53bb6bc9d1fadfd036f9faeac77c73c55ee99d"
with zipfile.ZipFile(path) as z:
    name=next(n for n in z.namelist() if n.endswith("source-process-raw.json"))
    raw=json.loads(z.read(name))
partial,before=parse_source_items(raw,physical_contract=True)
actors=[p for p in before["pending"] if p["kind"]=="actor"]
assert len(actors)==5 and len(partial.stages)==4
merged,repaired,log=repair_redundant_actor_static_conditions(raw,physical_contract=True)
assert len(log["accepted"])==5
assert len(repaired.actor_dispositions)==len(raw["actor_dispositions"])
for field in ("stages","global_requirements","governing_equations","unmodeled_mechanisms","limitations"):
    assert merged.get(field)==raw.get(field)
assert all(p["kind"]!="actor" for p in log["after"]["pending"])
assert before["valid_requirement_count"]==log["after"]["valid_requirement_count"]
print(json.dumps({"archive_sha256":digest,"real_ai_calls":0,"raw_actor_count":len(raw["actor_dispositions"]),
 "isolated_actor_errors":actors,"repaired_actor_count":len(log["accepted"]),
 "valid_stages":len(repaired.stages),"retained_requirements":log["after"]["valid_requirement_count"],
 "remaining_invalid":log["after"]["pending"],"complete":log["after"]["complete"],
 "normalization":log["accepted"],"scientific_verification":"not established by schema replay"},ensure_ascii=False,indent=2))
