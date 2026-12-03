"""Immutable archive audit, including failures, not an acceptance claim."""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Graph
from app.unified_mechanism_bridge import bridge
from app.unified_runtime_replay import build_runtime_behavior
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
        def attempt(decl,bindings=(),assembly=False,coupled=False):
            try:
                r=bridge(decl,g,frames,bindings=bindings,assembly=assembly,coupled=coupled)
                if coupled:
                    try:r["runtime_behavior"]=build_runtime_behavior(decl,r)
                    except (ValueError,KeyError,TypeError,ArithmeticError) as e:
                        r["runtime_behavior_error"]=str(e)
                r["status"]="rigid_closure_solved" if r["all_rigid_samples_accepted"] else "rigid_closure_unsatisfied"
                return r
            except (ValueError,KeyError,TypeError,ArithmeticError,RuntimeError) as e:
                return {"status":"blocked","error_type":type(e).__name__,"detail":str(e),"phase_count":0}
        report={"case":name,"archive_sha256":sha,"exact_original":attempt(raw),
            "original_assembly_candidate":attempt(raw,assembly=True),
            "original_coupled_candidate":attempt(raw,assembly=True,coupled=True)}
        if name=="stanford97":
            corrected=run97(path)
            report["separate_explicit_historical_fixture"]=attempt(corrected["declaration"],corrected["receipt"]["measured_equation_bindings"])
            report["fixture_assembly_candidate"]=attempt(corrected["declaration"],corrected["receipt"]["measured_equation_bindings"],assembly=True)
            report["fixture_coupled_candidate"]=attempt(corrected["declaration"],corrected["receipt"]["measured_equation_bindings"],assembly=True,coupled=True)
        # The initial-mechanism declaration is the committed pre-runtime
        # declaration. The selected stage is checked separately: if a later
        # runtime behavior patch has no equivalent declaration, do not claim
        # that this pre-runtime input is the selected declaration.
        initial=[n for n in names if n.endswith("/initial-mechanism-declaration.json")]
        selection=[n for n in names if n.endswith("/candidate-selection.json")]
        report["selected_declaration"]={"status":"unavailable","phase_count":0}
        if len(initial)==1:
            decl=json.loads(z.read(initial[0]))
            report["selected_declaration"]=attempt(decl)
            report["selected_assembly_candidate"]=attempt(decl,assembly=True)
            report["selected_coupled_candidate"]=attempt(decl,assembly=True,coupled=True)
            report["selected_declaration"]["archive_path"]=initial[0]
            report["selected_declaration"]["selection_status"]="committed_pre_runtime_declaration_not_proven_identical_to_selected_behavior"
            if len(selection)==1:
                report["selected_declaration"]["selected_runtime_stage"]=json.loads(z.read(selection[0])).get("selected_stage")
        report["solved_mechanism_count"]=int(any(v.get("status")=="rigid_closure_solved" for k,v in report.items() if isinstance(v,dict) and k in ("exact_original","selected_declaration")))
        report["archive_files"]=names
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("name",choices=["stanford97","stanford102","purdue102"]);p.add_argument("archive")
    a=p.parse_args();print(json.dumps(replay(a.name,a.archive),indent=2,allow_nan=False))
