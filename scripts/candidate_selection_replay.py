"""Exact archived run 32 candidate selection and boundary-event regression.
No new AI generation or rendering; routing fallback response after historical
404 is mocked explicitly and not a claim of live availability.
"""
import argparse,hashlib,json
from pathlib import Path
from zipfile import ZipFile
import httpx
from app.behavioral_review import SourceProcess,BehavioralCritique,evaluate_process
from app.candidate_selection import candidate_score,select_candidate,rigid_ids
from app.source_review_routing import try_source_review_models
EXPECTED="5257151a7985a615b2cee4320ba9bda309f6c083551e169e3ec74a318367606d"

def replay(path):
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest!=EXPECTED:raise ValueError("Archive digest mismatch")
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        report=load("report.json");contract=SourceProcess.model_validate(load("source-process-selected.json"))
        routing=load("source-review-routing.json")
        critic=BehavioralCritique.model_validate(load("original-behavioral-critique-raw.json"))
        assert any(f.status=="incorrect" for f in critic.findings)
        historical=next(s for s in report["stages"] if s["stage"]=="source-contract-cross-model")
        assert historical["http_status"]==404
        def mock_request(model):
            if model==historical["model"]:
                req=httpx.Request("POST","https://example.invalid")
                raise httpx.HTTPStatusError("historical 404",request=req,response=httpx.Response(404,request=req))
            return "synthetic success only"
        _,test_route=try_source_review_models([historical["model"],"test-only-alternative"],mock_request)
        out={"source_run":46563312098,"archive_sha256":digest,"historical_routing":routing,"historical_http_status":404,
             "mock_cascade":test_route,"normalized_original_critic":critic.model_dump(mode="json"),"variants":{}}
        for name in ("original","refined"):
            scores=[];required=None
            for i in range(1,4):
                stage=f"{name}-physical-candidate-{i}"
                raw=load(stage+"-merged-raw.json")
                if required is None:required=rigid_ids(raw)
                d=load(stage+"-diagnostics.json");causal=load(stage+"-causal-propagation.json")
                frames=load(stage+"-causal-samples.json")["frames"]
                coverage=evaluate_process(contract,raw,frames,causal,[2,3],source_review=report.get("source_contract_review"))
                coverage["static_rotation_checks"]=d["source_process_coverage"].get("static_rotation_checks",[])
                score=candidate_score(raw,frames,causal,d["endpoint_consistency"],coverage,d,required)
                spark=next(x for x in coverage["checks"] if x["requirement_id"]=="req_power_spark")
                scores.append({"stage":stage,"score":score,"spark_check":spark,
                               "old_spark_check":next(x for x in d["source_process_coverage"]["checks"] if x["requirement_id"]=="req_power_spark")})
            selected=select_candidate(scores)
            assert selected==name+"-physical-candidate-2"
            assert scores[1]["spark_check"]["boundary_matching_phases"]==[.5]
            assert scores[1]["spark_check"]["status"]=="supported_by_samples"
            out["variants"][name]={"historical_selected_stage":name+"-physical-candidate-3","new_selected_stage":selected,"candidates":scores}
        out["note"]="Exact archived 81-phase inputs; counterfactual selection only, no new simulation or recording. Mock alternative availability is not real model access."
        return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path);print(json.dumps(replay(p.parse_args().archive),ensure_ascii=False,indent=2))
