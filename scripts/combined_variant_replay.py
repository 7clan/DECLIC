"""Exact Run 52 attempt 2 evidence; deterministic regression, zero AI calls."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
from app.behavioral_review import SourceProcess,quantitative_completeness
from app.source_equations import EquationQuantityReview,quantity_compatibility
from app.candidate_selection import choose_combined_variant

def replay(path):
    sha=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert sha=="9cf8875f42d5321e79ce39f23f5d8c856e8fafedb2204f4cd65d077243cca42b"
    with ZipFile(path) as z:
        load=lambda n:json.loads(z.read(n))
        contract=SourceProcess.model_validate(load("original/source-process-with-equations.json"))
        quantitative=quantitative_completeness(contract,[2,3])
        assert any(r["code"]=="cumulative_rotation_unquantified" and r["component_id"]=="crankshaft" for r in quantitative["diagnostics"])
        ratio=next(r for r in contract.governing_equations.ratios if r.id=="piston_stroke_ratio")
        assert ratio.formula=="v_bdc / v_tdc = r (compression ratio)"
        # Source variable classification manually transcribed from archived
        # formula and p-v location, a regression fixture only.
        review=EquationQuantityReview.model_validate({"findings":[{"ratio_id":ratio.id,"source_page":ratio.source_page,"source_location":ratio.source_location,"mapping_supported":False,"reason":"Absolute volume ratio cannot be tested as solid component length changes","terms":[{"term_index":i,"component_id":t.component_id,"source_variable":v,"source_quantity":"volume","mapping_explanation":"Archived formula variable denotes volume, not a solid length change"} for i,(t,v) in enumerate(zip(ratio.terms,["v_bdc","v_tdc"]))]}]})
        compatibility=quantity_compatibility(ratio,review)
        assert compatibility["status"]=="unverified"
        def selected_score(name):
            selection=load(name+"/candidate-selection.json")
            return next(x["score"] for x in selection["candidates"] if x["stage"]==selection["selected_stage"])
        a=load("original/source-process-coverage.json");b=load("refined/source-process-coverage.json")
        decision=choose_combined_variant(load("original/functional-interface-audit.json"),load("refined/functional-interface-audit.json"),selected_score("original"),selected_score("refined"),a,b)
        assert decision["selected_variant"]=="original" and decision["new_contradicted_checks"]
        assert decision["refined_source_counts"]["contradicted"]>decision["baseline_source_counts"]["contradicted"]
        assert load("variant-selection.json")["selected_variant"]=="refined"
        return {"archive_sha256":sha,"quantitative_gap":quantitative,"fixture_quantity_review":compatibility,"combined_selection":decision,"historical_selection":"refined","real_ai_calls":0,"note":"Archived source and telemetry regression; not a fresh scientific validation or proof that live extraction supplies the missing numerical value."}

if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),ensure_ascii=False,indent=2))
