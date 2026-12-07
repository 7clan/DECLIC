from app.ai_declic_independent_classification import classify_one
class Fake:
    def __init__(self,choices):self.choices=iter(choices)
    def create_chat_completion(self,**kwargs):
        return {"choices":[{"message":{"content":'{"choice":"'+next(self.choices)+'"}'}}]}
def test_fixed_label_bias_is_not_a_physical_decision():
    c={"name":"example","evidence":"source example"}
    assert classify_one(Fake(["A","A"]),c,"test")["status"]=="label_order_disagreement"
    assert classify_one(Fake(["A","B"]),c,"test")["status"]=="physical object"
    assert classify_one(Fake(["B","A"]),c,"test")["status"]=="not a physical object"


def test_unconstrained_raw_output_and_swapped_meanings():
    from app.ai_declic_independent_classification import unconstrained_one
    class Raw:
        def __init__(self,choices):self.choices=iter(choices)
        def create_chat_completion(self,**kwargs):
            assert "response_format" not in kwargs
            return {"choices":[{"message":{"content":next(self.choices)}}]}
    c={"name":"example","evidence":"source example"}
    assert unconstrained_one(Raw(["A","B"]),c,"test")["status"]=="physical object"
    assert unconstrained_one(Raw(["A","A"]),c,"test")["status"]=="label_order_disagreement"
    assert unconstrained_one(Raw(["maybe","B"]),c,"test")["status"]=="unparsed"


def test_matched_decoder_comparison_changes_only_grammar():
    from app.ai_declic_independent_classification import matched_prompt_comparison
    class Model:
        def __init__(self):self.calls=[]
        def create_chat_completion(self,**kw):
            self.calls.append(kw)
            return {"choices":[{"message":{"content":'{"choice":"A"}'}}]}
    m=Model();r=matched_prompt_comparison(m,{"name":"shaft","evidence":"shaft rotates"},"task")
    assert r["constrained"]["status"]==r["unconstrained"]["status"]=="label_order_disagreement"
    for a,b in zip(m.calls[::2],m.calls[1::2]):
        assert {k:v for k,v in a.items() if k!="response_format"}==b
        assert "response_format" in a


def test_direct_label_scoring_preserves_swapped_meaning_and_reset(monkeypatch):
    from app.ai_declic_independent_classification import score_label_tokens
    class Model:
        def __init__(self):self.n_tokens=0;self.scores=[];self.calls=0
        def tokenize(self,text,add_bos=True):
            if text.endswith(b" A"):return [0,1,2]
            if text.endswith(b" B"):return [0,1,3]
            return [0,1]
        def reset(self):self.n_tokens=0;self.scores=[]
        def eval(self,tokens):
            self.n_tokens=len(tokens);self.calls+=1
            self.scores=[[0,0,0,0],[0,0,2,1] if self.calls==1 else [0,0,1,2]]
    monkeypatch.setattr("app.ai_declic_independent_classification.read_last_logits",lambda m:m.scores[-1])
    m=Model();r=score_label_tokens(m,{"name":"example","evidence":"a physical body"},"test")
    assert r["status"]=="physical object" and m.n_tokens==0
    assert r["trials"][0]["margin_A_minus_B"]==1
    assert r["trials"][1]["margin_A_minus_B"]==-1


def test_backend_logits_are_not_the_unpopulated_scores_buffer(monkeypatch):
    import ctypes,sys,types,pytest
    from app.ai_declic_independent_classification import read_last_logits
    storage=(ctypes.c_float*4)(1,2,3,4)
    backend=types.SimpleNamespace(llama_get_logits_ith=lambda ctx,i:storage)
    monkeypatch.setitem(sys.modules,"llama_cpp",types.SimpleNamespace(llama_cpp=backend))
    model=types.SimpleNamespace(_ctx=types.SimpleNamespace(ctx=None),n_vocab=lambda:4,scores=[[0]*4])
    assert read_last_logits(model).tolist()==[1,2,3,4]
    for i in range(4):storage[i]=0
    with pytest.raises(ValueError,match="constant"):read_last_logits(model)


def test_control_benchmark_reports_negative_accuracy(monkeypatch):
    from app.ai_declic_independent_classification import evaluate_entity_controls
    monkeypatch.setattr("app.ai_declic_independent_classification.score_label_tokens",lambda *a,**k:{"status":"physical object"})
    r=evaluate_entity_controls(None)
    for mode in r["modes"].values():
        assert mode["correct"]==4 and mode["negative_correct"]==0 and mode["total"]==8
