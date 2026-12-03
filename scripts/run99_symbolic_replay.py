"""Pinned exact Run99 syntax-crash regression and separate annotation repair.
No claim to solve the archived symbolic Jacobian or certify source coverage.
"""
import argparse,copy,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Graph
from app.mechanism_compiler import MechanismGraph,compile_mechanism
from app.mechanism_repair import full_audit,repair_scope,repair_transaction,digest
EXPECTED="97321230ff3da81386d9046174b7b9f1529c0386f6207230a21702b46b89ebde"

def replay(path):
    path=Path(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==EXPECTED
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        raw=read("original-physics-planner-declaration-raw.json")
        graph=Graph.model_validate(read("original/original-construction.json"))
        frames=read("original-rest-frames.json");source=read("original/source-process-with-equations.json")
        before=full_audit(raw,graph,frames,source);scope=repair_scope(raw,before,graph)
        old=read("original-physics-planner-declaration-scoped-repair-1-raw.json")
        sha=digest(raw);geometry=graph.model_dump(mode="json")
        candidate,_,rollback=repair_transaction(raw,old,scope,graph,frames,source,before)
        assert not rollback["committed"] and digest(candidate)==sha and "Non-executable scalar expression syntax" in rollback["rollback_reason"],rollback
        assert len([r for r in before["findings"] if r["evidence"].get("expression_preflight")=="non_executable_scalar_syntax"])==2
        patch={"redundant_writer_removals":copy.deepcopy(old["redundant_writer_removals"]),
            "equation_reclassifications":[{"id":e["id"],"kind":kind,"expression":e["expression"],"source_note":"Preserve exact archived mathematical statement; not an executable scalar equation or verified condition."}
            for e,kind in zip(raw["governing_equations"],("symbolic_equation","singularity_condition"))]}
        repaired,after,receipt=repair_transaction(raw,patch,scope,graph,frames,source,before)
        assert receipt["committed"] and after["error_count"]==0,receipt
        assert not repaired["governing_equations"] and len(repaired["equation_annotations"])==2
        assert [x["expression"] for x in repaired["equation_annotations"]]==[x["expression"] for x in raw["governing_equations"]]
        prior={r["id"]:r for r in raw["relationships"]};assert all(r==prior[r["id"]] for r in repaired["relationships"])
        assert graph.model_dump(mode="json")==geometry and digest(raw)==sha
        _,ir,report=compile_mechanism(MechanismGraph.model_validate(repaired),graph,frames)
        assert len([c for c in ir["constraints"] if c["type"]=="driven_rotation"])==2
        assert not ir["derived_state_variables"]
        return {"archive_sha256":EXPECTED,"before":before,"exact_archived_patch":old,"rollback":rollback,"explicit_repair":patch,"receipt":receipt,"after":after,"declaration":repaired,"ir":ir,"report":report,"frames":frames,"parents":{p.id:p.parent_id for p in graph.parts},"limitations":["Original malformed patch rolls back; separate explicit reclassification preserves text only, not numerical Jacobian or velocity verification.","Measured shoulder-to-elbow and elbow-to-end-effector distances are both 2.15 scene units. No geometry changed."]}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");print(json.dumps(replay(p.parse_args().archive),indent=2))
