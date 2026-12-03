"""Immutable archive audit, including failures, not an acceptance claim."""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Graph
from app.unified_mechanism_bridge import bridge
from scripts.run97_interface_binding_replay import replay as run97
PINNED={"stanford102":"cdb6908474bd633f0c0ca68100dde9e142d88f319fa5dc59c092db27ae808405",
        "purdue102":"bcc99114a05e7c47071a0a0d47877cdd8c37c6f65e2036b289f9199d8aa3ada9"}
def replay(name,path):
    rawbytes=Path(path).read_bytes();sha=hashlib.sha256(rawbytes).hexdigest()
    if name in PINNED:assert sha==PINNED[name],(name,sha)
    with ZipFile(path) as z:
        names=z.namelist()
        def read(suffix):
            found=[n for n in names if n==suffix or n.endswith("/"+suffix)]
            if len(found)!=1:raise ValueError("Missing or ambiguous archived file: "+suffix)
            return json.loads(z.read(found[0]))
        raw=read("original-physics-planner-declaration-raw.json")
        g=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json")
        def attempt(decl):
            try:return bridge(decl,g,frames)
            except (ValueError,KeyError,TypeError,ArithmeticError,RuntimeError) as e:
                return {"status":"blocked","error_type":type(e).__name__,"detail":str(e)}
        report={"case":name,"archive_sha256":sha,"exact_original":attempt(raw)}
        if name=="stanford97":
            corrected=run97(path)
            report["separate_explicit_historical_fixture"]=attempt(corrected["declaration"])
        # Never relabel the archived original as repaired; record selected
        # declarations only if an exact separately named artifact exists.
        report["archive_files"]=names
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("name",choices=["stanford97","stanford102","purdue102"]);p.add_argument("archive")
    a=p.parse_args();print(json.dumps(replay(a.name,a.archive),indent=2,allow_nan=False))
