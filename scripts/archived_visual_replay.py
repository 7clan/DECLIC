"""Archive-only visual replay. The original AI payloads are never rewritten.
Normal and explicitly requested inspection views stay separate.
"""
import hashlib,json,sys,zipfile
from pathlib import Path
OUT=Path("archived-visual-proof");OUT.mkdir(exist_ok=True)
cases={"arm":15821305768,"heart":15981571175,"pump":15980949363}
receipt={}
for name,artifact in cases.items():
    with zipfile.ZipFile(Path(sys.argv[1])/f"{artifact}.zip") as z:
        d=json.loads(z.read(next(n for n in z.namelist() if n.endswith("/results.json") or n=="results.json")))
        code=d["full_response"]["steps"][0]["code3d"]
        assert code.startswith("return api.assembleGraph(")
        record={"lesson":{"world_code":code}}
        (OUT/(name+".json")).write_text(json.dumps(record))
        receipt[name]={"archive_artifact":artifact,"original_code_sha256":hashlib.sha256(code.encode()).hexdigest(),"source_sha256":d["source_sha256"],"source_pages":d["source_pages"],"original_camera":d.get("camera_motion_framing"),"scope":"Exact historical code, no inference or geometry repair"}
        frames=[n for n in z.namelist() if n.rsplit("/",1)[-1]=="scene-2.png"]
        if frames:(OUT/(name+"-historical.png")).write_bytes(z.read(frames[0]))
        (OUT/(name+"_focus.json")).write_text(json.dumps({**record,"focus_view":True}))
        if name=="pump":
            (OUT/"pump_inspection.json").write_text(json.dumps({**record,"inspection_view":True}))
(OUT/"archive-receipts.json").write_text(json.dumps(receipt,indent=2))
(OUT/"expected-contracts.json").write_text(json.dumps(dict.fromkeys([*cases,"pump_inspection",*[name+"_focus" for name in cases]],[])))
