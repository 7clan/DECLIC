"""Pinned Run 79 attempt 3: prevent partial replacement and executable regressions."""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
from app.behavior_patch import BehaviorPatchProposal,apply_atomic_patch,digest
from app.behavior_reference_graph import binding_delta
EXPECTED="370747ded6cd085b09f9026dcf9498add42d8ee26d500bff3ceee827b62bfb30"
def replay(path):
    content=Path(path).read_bytes()
    assert hashlib.sha256(content).hexdigest()==EXPECTED
    rows=[]
    with ZipFile(path) as z:
        read=lambda n:json.loads(z.read(n))
        candidates=[]
        for i in range(1,4):
            s=f"original-physical-candidate-{i}"
            d=read(s+"-diagnostics.json")
            inf=d["dependency_inference"]
            candidates.append({"typed_reference_graph":d["typed_reference_graph"],
                "executable_physics_errors":d["executable_physics_errors"],
                "conflicting_channel_writers":inf["conflicting_channel_writers"],
                "unresolved_cycles":[x["cycle_constraint_ids"] for x in inf["dependency_cycles"]],
                "ownership_inversions":inf["ownership_inversions"],"dependency_error":d["dependency_error"]})
        assert [len(c["typed_reference_graph"]["unresolved"]) for c in candidates]==[0,0,0]
        assert [len(c["executable_physics_errors"]) for c in candidates]==[5,7,8]
        assert [len(c["conflicting_channel_writers"]) for c in candidates]==[3,3,8]
        for i in (1,2):
            s=f"original-physical-patch-{i}"
            raw=read(f"original-physical-candidate-{i}-merged-raw.json")
            archived=read(s+"-patch-audit.json")
            patch=BehaviorPatchProposal.model_validate(read(s+".json"))
            before=digest(raw)
            out,report=apply_atomic_patch(raw,patch,archived["scope"])
            assert not report["atomic_replacement_transaction"]["committed"]
            assert digest(out)==digest(raw)==before
            assert set(patch.remove_constraint_ids)=={"rod_crank_connection","rod_piston_connection"}
            a,b=candidates[i-1:i+1]
            delta=binding_delta(a["typed_reference_graph"],b["typed_reference_graph"],a,b)
            assert not delta["introduced"] and not delta["committed"]
            assert "executable_physics_errors" in delta["physics"]["regressions"]
            rows.append({"patch":i,"atomic_transaction":report["atomic_replacement_transaction"],"rolled_back_edits":report["rolled_back_edits"],
                "before_sha256":before,"after_sha256":digest(out),"archived_candidate_delta":delta})
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==EXPECTED
    return {"archive_sha256":EXPECTED,"run":46909814260,"attempt":3,"transactions":rows,"historical_archive_unchanged":True}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path)
    print(json.dumps(replay(p.parse_args().archive),indent=2))
