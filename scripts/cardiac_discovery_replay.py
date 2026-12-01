"""Exact Run 38 archive replay with explicitly synthetic retry metadata."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Blueprint,Graph,classify_spatial_assembly_groups,reconcile_discovery_items,assembly_yield,assemble_payload

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest=="8f7fc42761c6a56f0241501bbc611593e36732022be158c53bca98d6febedb80"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        plan=Blueprint.model_validate(load("blueprint.json"));graph=Graph.model_validate(load("construction.json"))
        graph,classification=classify_spatial_assembly_groups(plan,graph)
        original=graph.model_dump(mode="json")
        initial,first=reconcile_discovery_items(plan,graph,[d.model_dump(mode="json") for d in graph.discovered_components])
        partial,second=reconcile_discovery_items(initial,graph,load("original-discovery-reconciliation-raw.json"))
        assert second["remaining_undeclared_ids"]==["heart_enclosure"]
        assert {x["id"] for x in second["unmatched_discovery_proposals"]}=={"conduction_system","aorta","pulmonary_artery"}
        assert partial==plan
        # Test-only fixture: prove the retry scope and mechanics, not source
        # correctness of an AI-generated outer enclosure.
        component=plan.components[0]
        mock={"id":"heart_enclosure","name":"Archived enclosure","function":"Test-only enclosure metadata","system_id":component.system_id,
              "connects_to":[component.id],"source_basis":"Synthetic fixture, not a source claim","justification":"Exercise exact unresolved ID promotion"}
        final,third=reconcile_discovery_items(partial,graph,{"discovered_components":[mock]})
        assert third["complete"] and third["promoted_ids"]==["heart_enclosure"]
        assert final.components[:len(plan.components)]==plan.components
        assert graph.model_dump(mode="json")==original
        assert assemble_payload(final,graph)["world_code"]
        return {"source_run":46573870362,"archive_sha256":digest,"classification":classification,"assembly_before":assembly_yield(plan,graph),"passes":[first,second,third],
                "assembly_after":assembly_yield(final,graph),"synthetic_retry":True,
                "note":"Actual archived proposals were unmatched. Retry metadata is synthetic test-only evidence; no new AI, browser render, physiology verification or motion telemetry."}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
