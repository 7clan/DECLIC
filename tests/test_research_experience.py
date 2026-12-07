import pytest
from app.research_experience import record_experience,retrieve_experience
def test_verified_dual_channel_memory_is_deduplicated_and_retrievable():
    e={"kind":"negative","capability":"camera coverage","failure_mode":"hidden geometry","lesson":"Measure rendered geometry owners before scoring camera motion","before_sha256":"a"*64,"after_sha256":"b"*64,"verification":"measured_and_reviewed","source_run":"controlled test"}
    a=record_experience([],e);assert record_experience(a,e)==a
    b=record_experience(a,{**e,"kind":"positive","lesson":"Preserve camera baseline","after_sha256":"c"*64})
    r=retrieve_experience(b,"camera geometry");assert len(r["positive"])==len(r["negative"])==1
    with pytest.raises(ValueError):record_experience(b,{**e,"verification":"model_claim"})
