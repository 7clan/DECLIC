"""Build zero-inference archive A/B replay and typed geometry render fixture.
No change to archived motion, hierarchy, coordinates or narration.
"""
import sys,zipfile,json,hashlib,copy
from pathlib import Path
from app.geometry_contract import normalize_raw_geometry
from app.blueprint_recovery import recover_blueprint
from app.structural_scene3d import Blueprint,Graph,assemble_payload
OUT=Path("geometry-proof");OUT.mkdir(exist_ok=True)
ids={"building":16000542553,"arm-current":16000303096,"heart-current":16000795632,"pump-current":16000332845,"pump-preferred":15988227963,"arm-run3":15982736435,"arm-run5":15988143286}
report={"scope":"archive diagnostics and controlled geometry replay; no fresh AI generation","scientific_certification":False,"cases":{}}
def read_case(path):
    with zipfile.ZipFile(path) as z:
        n=next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json")
        return json.loads(z.read(n))
def parsed_geometry(report):
    for attempt in report["scientific_library"]["stage_attempts"]:
        if attempt["stage"] in ("geometry","geometry_repair") and attempt["status"]=="parsed":
            for raw in reversed(attempt["raw_responses"]):
                try:
                    data=json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
                    if isinstance(data,dict) and isinstance(data.get("parts"),list):return data
                except ValueError:pass
    raise ValueError("No archived raw geometry")
for name,aid in ids.items():
    d=read_case(Path(sys.argv[1])/(str(aid)+".zip"));raw=parsed_geometry(d)
    candidate,notes=normalize_raw_geometry(raw)
    report["cases"][name]={"artifact":aid,"source_sha256":d["source_sha256"],"normalizations":notes,"raw_parts":len(raw["parts"])}
    if name!="building":
        assert candidate==raw and not notes,(name,notes)
        continue
    assert len(notes)==6,notes
    # Geometry is compared against the exact archived renderer payload, not
    # a guessed reconstruction. Keep even the known wrong motion unchanged.
    prefix="return api.assembleGraph("
    code=d["full_response"]["steps"][0]["code3d"]
    assert code.startswith(prefix) and code.endswith(");")
    before=json.loads(code[len(prefix):-2]);after=copy.deepcopy(before)
    by={p["id"]:p for p in after["parts"]}
    for note in notes:
        p=by[note["component_id"]];s=p["shapes"][note["shape_index"]]
        assert s["kind"]==note["kind"] and s["size"]==note["original_size"]
        s.update(note["fields"])
    # Verify the complete payload is identical when the six known corrections
    # are reverted. We do not label this as improved scientific motion.
    restored=copy.deepcopy(after);rby={p["id"]:p for p in restored["parts"]};bby={p["id"]:p for p in before["parts"]}
    for n in notes:
        for k in n["fields"]:rby[n["component_id"]]["shapes"][n["shape_index"]][k]=bby[n["component_id"]]["shapes"][n["shape_index"]][k]
    assert restored==before
    for key,world in [("building-original",before),("building-dimensions-only",after)]:
        result={"lesson":{"world_code":prefix+json.dumps(world,separators=(",",":"))+");"}}
        (OUT/(key+".json")).write_text(json.dumps(result))
    raw_blueprint=next(x["raw_responses"][0] for x in d["scientific_library"]["stage_attempts"] if x["stage"]=="functional_blueprint")
    repaired,receipts=recover_blueprint(raw_blueprint,preserve_unresolved=True)
    refs=sum(len(c.connects_to) for c in repaired.components)
    assert refs==18,(refs,receipts)
    report["building_blueprint"]={"preserved_valid_references":refs,"unresolved_receipts":receipts,"original_accepted_references":sum(len(c.get("connects_to",[])) for c in d["scientific_library"]["blueprint"]["components"]),"applied_to_replay":False}
    report["building_only_geometry_changed"]=True
shapes=[
 {"kind":"ellipsoid","radii":[.7,1.2,.5]},
 {"kind":"taperedCylinder","top_radius":.3,"bottom_radius":.8,"height":2},
 {"kind":"capsule","radius":.45,"length":1.1},
 {"kind":"revolvedProfile","profile":[[0,-1],[.6,-1],[.7,-.5],[.4,0],[.75,.8],[0,.8]]},
 {"kind":"extrudedProfile","profile":[[-1,-1],[1,-1],[1,1],[-1,1]],"depth":.35,"holes":[[[-.5,-.5],[-.5,.5],[.5,.5],[.5,-.5]]]},
 {"kind":"variableSweep","points":[[-.8,-1,0],[-.5,0,0],[.4,.5,.3],[.9,1.3,.4]],"radii":[[.4,.2],[.6,.35],[.25,.2],[.15,.1]],"caps":"both"},
 {"kind":"indexedSurface","vertices":[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0],[0,0,.9]],"triangles":[[0,1,4],[1,2,4],[2,3,4],[3,0,4]]}
]
colors=["#da9360","#80a9d6","#9dc3a4","#bf9bd3","#b1b7bf","#61b5b1","#e2c064"]
rows=[];components=[]
for i,s in enumerate(shapes):
    cid="shape"+str(i);name=s["kind"];s["color"]=colors[i]
    rows.append({"id":cid,"parent_id":None,"local_offset":[(i%4-1.5)*3,0, (i//4-.5)*3.8],"shapes":[s],"label":name})
    components.append({"id":cid,"name":name,"function":"Controlled geometry fixture","system_id":"assembly","source_basis":"Numerical geometry test; not a PDF model"})
plan=Blueprint.model_validate({"systems":[{"id":"assembly","name":"Typed geometry fixtures","function":"Geometry capability proof","parent_system_id":None}],"components":components,"missing_if_omitted_critique":["All seven fixture operators are required"]})
graph=Graph.model_validate({"parts":rows,"motion_code":"for(const id of Object.keys(parts))parts[id].rotation.y=2*Math.PI*p;","steps":[{"title":"Geometry operator fixtures","narration":"Controlled geometry, not an autonomous reconstruction."}]})
lesson=assemble_payload(plan,graph)
(OUT/"typed-geometry-gallery.json").write_text(json.dumps({"lesson":lesson}))
(OUT/"expected-contracts.json").write_text(json.dumps({"building-original":[],"building-dimensions-only":[],"typed-geometry-gallery":[]}))
(OUT/"archive-contract-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
