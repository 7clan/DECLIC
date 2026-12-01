"""Replay the exact archived Run 46 interface and proportional-motion failure."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.source_equations import EquationContract,audit_equations
from app.candidate_selection import choose_refinement

def replay(path):
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=="e9ded25b33145b7aaf440fec598ecf205ef722e30668d403c579a6ba537185a0"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        selection=choose_refinement(load("original/functional-interface-audit.json"),load("refined/functional-interface-audit.json"))
        assert selection["selected_variant"]=="original"
        assert selection["original_comparable_gap_count"]==1 and selection["refined_comparable_gap_count"]==3
        # Manual independent transcription of archived MIT lecture p.6 (test
        # fixture only): common F^d/k; delta = (1,4,7)/12.
        contract=EquationContract.model_validate({"status":"proportional_equations","ratios":[{"id":"archived_displacements","source_page":6,"source_location":"Example II: Truss structure (5), solved displacement equations","formula":"delta_1=F^d/(12k); delta_2=F^d/(3k); delta_3=7F^d/(12k)","common_factor":"F^d/k","factor_direction":"positive","terms":[{"component_id":f"spring_{i}","quantity":"length_change","axis_index":1,"numerator":n,"denominator":12} for i,n in enumerate((1,4,7),1)]}]})
        audits={}
        for variant in ("original","refined"):
            selected=load(variant+"/candidate-selection.json")["selected_stage"]
            frames=load(selected+"-causal-samples.json")["frames"]
            result=audit_equations(contract,load(variant+"-physics-final.json"),frames,list(range(1,7)),load(variant+"-rest-frames.json"))
            assert result["checks"][0]["status"]=="contradicted"
            audits[variant]=result
        return {"archive_sha256":sha,"source_page_6_sha256":hashlib.sha256(z.read("source-page-6.png")).hexdigest(),"variant_selection":selection,"equation_audits":audits,"ai_calls":0}
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
