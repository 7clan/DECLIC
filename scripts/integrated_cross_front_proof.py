"""Cross-front integration receipts based on actual compiled controlled cases."""
import json,math
from pathlib import Path
from app.dimensioned_linear_solver import audit_phase_time_alignment,audit_sampled_rate_balance
from app.library_code_motion import bind_dimensioned_motion_tracks
from app.source_feature_compiler import audit_projected_landmark_extent
from app.assembly_safety import solve_two_link_trajectory
OUT=Path("integrated-construction-proof")
coupled=json.loads((OUT/"coupled-report.json").read_text())
solution=coupled["solution"]
assert audit_phase_time_alignment(solution,1)["status"]=="aligned"
assert solution["state_dimensions"]=={"a":[1,0,0,0,0,0,0],"b":[1,0,0,0,0,0,0]}
bindings=[{"target":"pin_"+k,"state":k,"kind":"translate","factor":1,"factor_dimension":[-1,0,0,0,0,0,0],"axis":[0,1,0],"tolerance":.001,"evidence":"Controlled explicitly declared scene-unit conversion"} for k in ("a","b")]
bound=bind_dimensioned_motion_tracks(solution,bindings,[20,40,60])
assert bound["state_dimensions_verified"] and bound["actions"] is not None
for k in ("a","b"):
    assert max(math.dist(x,y) for x,y in zip(coupled["expected_tracks"][k],bound["expected_tracks"]["pin_"+k]))<1e-10
# Explicit controlled section extents from analytic source data, compared to the
# actual compiled CAD mesh. Not a PDF-derived projection or silhouette proof.
mesh=json.loads((OUT/"loft-smooth-report.json").read_text())["mesh"]
views=[{"id":"front","projection":[[1,0,0],[0,0,1]],"offset":[0,0]},{"id":"side","projection":[[0,1,0],[0,0,1]],"offset":[0,0]}]
# Monotone interpolation of section parameters does not imply that center
# plus radius is monotone. Use the original source-ring vertices for the
# explicit source extent contract; test whole-surface extent separately.
rings=[[-1,0,0,.35,.45],[-.4,-.15,.1,.9,.6],[.3,.1,.2,1,.7],[1,.4,-.1,.35,.3]]
bounds=[[-1.05,-1,1.1,1],[-.5,-1,.9,1]]
receipts=[audit_projected_landmark_extent(mesh["vertices"],v,b,.025) for v,b in zip(views,bounds)]
unequal=json.loads((OUT/"unequal-linkage-expected.json").read_text())
samples=unequal["samples"]
joints=solve_two_link_trajectory([s["base"] for s in samples],[s["slider"] for s in samples],2.2,1.8,[0,0,1])
assert joints["joints"] is not None
assert max(math.dist(x,s["joint"]) for x,s in zip(joints["joints"],samples))<1e-10
(OUT/"cross-front-report.json").write_text(json.dumps({"time_alignment":audit_phase_time_alignment(solution,1),"dimensioned_binding":bound,"projected_extent":receipts,"unequal_link_solver":joints,"scope":"Controlled integrated measurements; extent discrepancies are reported rather than repaired; not autonomous source reconstruction","scientific_certification":False},indent=2))
