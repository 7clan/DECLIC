"""Independent candidate classification experiment. No subject dictionary.
Swap binary label semantics to expose fixed-token bias; disagreement is unverified.
"""
import json
def classify_one(model,candidate,question):
    results=[]
    for labels in ({"A":"physical object","B":"not a physical object"},{"A":"not a physical object","B":"physical object"}):
        prompt="Task: "+question+"\nClassify the named candidate in the source evidence. A physical object is a material body or a physical part, not a quantity, coordinate, equation, process, heading or event. A source mention is not automatically a required part. Candidate: "+json.dumps({"name":candidate["name"],"evidence":candidate["evidence"][:220]},ensure_ascii=False)+"\nChoices: "+json.dumps(labels)+". Return JSON with choice A or B only."
        schema={"type":"object","properties":{"choice":{"type":"string","enum":["A","B"]}},"required":["choice"],"additionalProperties":False}
        r=model.create_chat_completion(messages=[{"role":"user","content":prompt}],response_format={"type":"json_object","schema":schema},temperature=0,max_tokens=30,seed=42)
        raw=r["choices"][0]["message"]["content"];choice=json.loads(raw)["choice"]
        results.append({"choice":choice,"meaning":labels[choice],"raw":raw})
    return {"status":results[0]["meaning"] if results[0]["meaning"]==results[1]["meaning"] else "label_order_disagreement","trials":results}
def classify_candidates(model,by,question):
    rows=[]
    for i,c in by.items():
        try:r=classify_one(model,c,question)
        except (ValueError,TypeError,KeyError) as e:r={"status":"unverified","reason":str(e)}
        rows.append({"id":i,**r})
    accepted=[r["id"] for r in rows if r["status"]=="physical object"]
    return {"rows":rows,"accepted_ids":accepted,"selected_ids":accepted[:6],"omitted_due_to_budget":accepted[6:],"scientific_certification":False}
