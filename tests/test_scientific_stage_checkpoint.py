import json,pytest
from app.scientific_stage_checkpoint import save_stage,load_stage
def test_identity_and_revalidation(tmp_path):
    identity={k:k+"_fixture" for k in ("source_sha256","source_context_sha256","model","compiler_sha256","stage","input_sha256","schema_sha256")}
    key=save_stage(tmp_path,identity,{"parts":[1,2]})
    assert load_stage(tmp_path,identity,lambda x:x["parts"])==[1,2]
    assert load_stage(tmp_path,{**identity,"model":"different"},lambda x:x) is None
    def reject(x):raise ValueError("invalid current schema")
    with pytest.raises(ValueError):load_stage(tmp_path,identity,reject)
    path=tmp_path/(key+".json");row=json.loads(path.read_text());row["output"]["parts"].append(3);path.write_text(json.dumps(row))
    with pytest.raises(ValueError):load_stage(tmp_path,identity,lambda x:x)
