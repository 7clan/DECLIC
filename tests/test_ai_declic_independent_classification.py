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
