"""Exact Run 43 actor omission and repair proposal replay."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,component_mechanism_coverage
from app.structural_scene3d import Blueprint
from app.behavior_patch import parse_lenient_patch,apply_patch

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="0dc72ad2cbb9a3bc4f4a440eb7c0e4267066f7bf3227f334c8fabe9a4fd7ba00"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        contract=SourceProcess.model_validate(load("source-process-selected.json"))
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        coverage=component_mechanism_coverage(contract,plan,list(range(1,16)))
        assert coverage["gap_count"]>=4
        repairs=[]
        for variant in ("original","refined"):
            for n in (1,2):
                stem=f"{variant}-physical-patch-{n}"
                historical=load(stem+"-patch-audit.json")
                repairs.append({"stage":stem,"historical_rejected":historical["rejected"]})
        return {"source_run":46625895112,"archive_sha256":digest,"component_mechanism_coverage":coverage,"historical_patch_rejections":repairs,
                "note":"Exact archived source requirements; omitted actors require independent source review. Pairing/consolidation behavior verified in deterministic generic tests; this archive does not invent missing source claims or physical motion."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
