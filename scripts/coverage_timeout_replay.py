"""Exact archived inputs: Run 47 partial repair, Run 49 timeout and review isolation."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
import httpx
from app.gemini_retry import post_gemini_with_retry
from app.structural_scene3d import Blueprint,Graph,repair_missing_parts_delta,require_component_coverage,IncompleteComponentCoverageError,merge_missing_parts_partial
from app.behavioral_review import parse_source_review_items,parse_source_items

def replay49(path):
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=="ef267cadc2e8d2c0fb6f1d00c0dbb49c0062bbbe852609757478d872a1fa1f70"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        archived=load("report.json")
        failure=next(x for x in archived["stages"] if x["stage"]=="original-missing-repair")
        assert failure["error"]=="ReadTimeout"
        plan=Blueprint.model_validate(load("original-reconciled-blueprint.json"))
        graph=Graph.model_validate(load("original-classified-graph.json"))
        archived_missing=archived["coverage_repairs"]["original"]["remaining_missing_ids"]
        audit={};delays=[];calls=[]
        def mock(req):
            calls.append(req.content)
            raise httpx.ReadTimeout("simulated archived timeout")
        def request(missing,locked,i):
            with httpx.Client(transport=httpx.MockTransport(mock)) as client:
                return post_gemini_with_retry(client,"https://example.invalid",headers={},payload={"missing":[c.id for c in missing]},stage="delta-"+str(i),model="archived",report=audit,save=lambda:None,sleep=delays.append).json()
        result,attempts=repair_missing_parts_delta(plan,graph,request)
        assert len(attempts)==2 and all(x["requested_ids"]==archived_missing for x in attempts)
        assert delays==[5,10,20]*2 and len(calls)==8 and result==graph
        try:require_component_coverage(plan,result)
        except IncompleteComponentCoverageError as error:assert list(error.missing_ids)==sorted(archived_missing)
        else:raise AssertionError("Incomplete graph passed coverage guard")
        review,items=parse_source_review_items(load("source-contract-cross-model-2-raw.json"))
        # The archived strict error count was six FIELD errors, not six
        # malformed requirement slots: four invalid requirements plus two
        # invalid terms in one ratio group. Preserve exact identities.
        malformed=items["contract_items"]["pending"]
        assert {tuple(r["path"]) for r in malformed}=={("stages",0,"requirements",0),("stages",1,"requirements",0),("stages",2,"requirements",1),("stages",3,"requirements",0)}
        assert {r["original_id"] for r in malformed}=={"piston_down_intake","piston_up_compression","piston_down_power","piston_up_exhaust"}
        assert len(malformed)==4 and not items["complete"]
        ratio_errors=items["contract_items"]["equation_items"]["pending"]
        assert len(ratio_errors)==1 and ratio_errors[0]["repair_key"]=="ratios/0:fuel_air_ratio"
        assert {tuple(e["loc"]) for e in ratio_errors[0]["errors"]}=={("terms",0),("terms",1)}
        assert len(ratio_errors[0]["errors"])==2
        assert review.review_notes and items["contract_items"]["valid_requirement_count"]>0
        return {"archive_sha256":sha,"archived_failure":failure,"delta_attempts":attempts,"mock_transport_retries":audit,"simulated_backoffs":delays,"review_item_audit":items,"real_ai_calls":0,"coverage_guard":"blocked_incomplete_graph","note":"No successful missing-part response exists in Run 49; simulated timeout exhaustion, not proof of live recovery."}

def replay47(path):
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=="ff3b9eabb57f869a7c904808419eb638766fbe4fee878f8c8b0e123dbc7468be"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        plan=Blueprint.model_validate(load("refined-reconciled-blueprint.json"))
        graph=Graph.model_validate(load("refined/original-construction.json"))
        repaired,merge=merge_missing_parts_partial(plan,graph,load("refined-missing-repair-raw.json"))
        require_component_coverage(plan,repaired)
        assert repaired.parts[:len(graph.parts)]==graph.parts
        source,items=parse_source_items(load("source-process-raw.json"))
        assert source.stages and not items["equation_items"]["complete"]
        return {"archive_sha256":sha,"merge_audit":merge,"source_item_audit":items,"remaining_missing_ids":[],"real_ai_calls":0,"note":"Archived raw patch and source response only; no fresh rendering or scientific verification."}

if __name__=="__main__":print(json.dumps({"run47":replay47(sys.argv[1]),"run49":replay49(sys.argv[2])},ensure_ascii=False,indent=2))
