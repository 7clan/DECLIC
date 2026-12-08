"""Benchmark-only measurements, no subject-dependent production behavior."""
import json,re,sys
from pathlib import Path
import numpy as np
d,m=map(Path,sys.argv[1:])
decision=json.loads((d/"result.json").read_text())["decision"]
assert decision["decision"]=="reuse" and decision["id"].startswith("aloha/"),decision
p=json.loads((m/"focus-plan.json").read_text())
labels=[{"label":x["label"],"source":x["source_evidence"],"explanation":x["explanation"],"raw_identifier_only":bool(re.fullmatch(r"(?:link|body|geom|joint)[ _-]*\d+",x["label"],re.I))} for x in p["labels"]]
main=json.loads((m/"coordination-audit.json").read_text())
extras=json.loads((m/"additional-coordination-audits.json").read_text()) if (m/"additional-coordination-audits.json").is_file() else []
tracks=[json.loads((m/"observed-trajectory.json").read_text())]
if extras:tracks.extend(json.loads((m/"additional-observed-trajectories.json").read_text()))
xyz=[np.asarray([r["endpoint_relative_to_base"] for r in t]) for t in tracks]
simultaneous=0
if len(xyz)>=2:
    speed=[np.linalg.norm(np.diff(x,axis=0),axis=1) for x in xyz]
    simultaneous=int(np.count_nonzero(np.logical_and.reduce([v>0.001 for v in speed])))
report={"selected_model":decision["id"],"labels":labels,"raw_identifier_only_count":sum(x["raw_identifier_only"] for x in labels),"endpoint_audits":[main,*extras],"simultaneous_endpoint_motion_intervals":simultaneous,"scope":"Endpoint displacement and simultaneous motion are measured; collision avoidance and exact semantic correctness not certified. 1-mm sample threshold is descriptive."}
Path("semantic-motion-audit.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
assert len(xyz)>=2,"Second endpoint missing"
assert simultaneous>0,"No simultaneous measured endpoint motion"
