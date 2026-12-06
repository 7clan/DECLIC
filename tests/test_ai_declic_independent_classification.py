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
