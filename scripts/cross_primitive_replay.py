"""Exact Run 39 attempt 2 schema failure, with synthetic cross-primitive retry."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from pydantic import ValidationError
from app.behavior_patch import parse_lenient_patch,apply_patch,schema_scope
from app.spatial_interfaces import BehaviorProposal

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="4f0565f997d2edf593010ee8bd0045c4eb8401fec4d7048ae50e3eca140b0c05"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        raw=load("original-schema-patch-2-merged-raw.json")
        historical=load("original-schema-diagnostics-2.json")
        try:BehaviorProposal.model_validate(raw)
        except ValidationError as err:errors=err.errors(include_url=False,include_context=False,include_input=False)
        else:raise AssertionError("Expected archived schema error")
        assert len(errors)==len(historical)==2
        scope=schema_scope(raw,errors)
        # Synthetic schema-only fixture: retain exact IDs and use color cues.
        # This does NOT assert that changing color constitutes contraction.
        rows=[]
        for c in raw["constraints"]:
            assert c["params"]["target_property"]=="visible"
            rows.append({"id":c["id"],"target_component_id":c["target_component_id"],"effect":"color_shift",
                         "effect_params":{"active_color":"#ff0000","inactive_color":"#aa4444"},
                         "predicate":{"inputs":c["params"]["inputs"],"expression":c["params"]["expression"]}})
        patch,rejected=parse_lenient_patch({"remove_constraint_ids":[r["id"] for r in rows],"upsert_events":rows,"justification":"Synthetic schema-only color indicator replacement; not mechanical contraction"})
        assert not rejected
        result,audit=apply_patch(raw,patch,scope)
        BehaviorProposal.model_validate(result)
        assert len(audit["cross_primitive_replacements"])==2 and not audit["rejected"]
        assert result["events"][:len(raw["events"])]==raw["events"] and result["state_variables"]==raw["state_variables"] and result["telemetry_targets"]==raw["telemetry_targets"]
        return {"source_run":46575129416,"source_attempt":2,"archive_sha256":digest,"schema_errors_before":errors,"schema_errors_after":[],"audit":audit,"synthetic_retry":True,
                "note":"Archived malformed constraints and prior valid items are exact. Replacement color events are synthetic schema test fixtures only, not a mechanically or physiologically valid animation. No new AI or runtime render."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
