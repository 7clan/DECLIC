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
        try:
            scoring=score_label_tokens(model,c,question)
            r={**scoring,"direct_token_scoring":scoring}
        except (ValueError,TypeError,KeyError) as e:r={"status":"unverified","reason":str(e)}
        rows.append({"id":i,**r})
    accepted=[r["id"] for r in rows if r["status"]=="physical object"]
    return {"rows":rows,"accepted_ids":accepted,"selected_ids":accepted[:6],"omitted_due_to_budget":accepted[6:],"scientific_certification":False}


def unconstrained_one(model,candidate,question):
    """No grammar, no response_format. Preserve raw answer and parse only exact
    A/B choices. This isolates constrained decoding without changing weights."""
    results=[]
    for labels in ({"A":"physical object","B":"not a physical object"},{"A":"not a physical object","B":"physical object"}):
        prompt="Task: "+question+"\nClassify the named candidate in the source evidence. A physical object is a material body or a physical part, not a quantity, coordinate, equation, process, heading or event. A source mention is not automatically a required part. Candidate: "+json.dumps({"name":candidate["name"],"evidence":candidate["evidence"][:220]},ensure_ascii=False)+"\nChoices: "+json.dumps(labels)+". Answer A or B only."
        r=model.create_chat_completion(messages=[{"role":"user","content":prompt}],temperature=0,max_tokens=30,seed=42)
        raw=r["choices"][0]["message"]["content"]
        choice=raw.strip().rstrip(".") if isinstance(raw,str) else ""
        results.append({"choice":choice,"meaning":labels.get(choice),"raw":raw})
    a,b=(r["meaning"] for r in results)
    return {"status":a if a and a==b else "unparsed" if not a or not b else "label_order_disagreement","trials":results}

def compare_decoders(model,candidate,question):
    return {"constrained":classify_one(model,candidate,question),"unconstrained":unconstrained_one(model,candidate,question)}


def matched_prompt_comparison(model,candidate,question):
    """Same messages, seed and token budget; only response_format changes.
    Preserve raw outputs. Stable answers alone do not prove scientific truth."""
    outcomes={"constrained":[],"unconstrained":[]}
    for labels in ({"A":"physical object","B":"not a physical object"},{"A":"not a physical object","B":"physical object"}):
        prompt="Task: "+question+"\nClassify the named candidate in the source evidence. A physical object is a material body or physical part, not a quantity, coordinate, equation, process, heading or event. Candidate: "+json.dumps({"name":candidate["name"],"evidence":candidate["evidence"][:220]},ensure_ascii=False)+"\nChoices: "+json.dumps(labels)+". Return exactly one JSON object with key choice and value A or B."
        kwargs={"messages":[{"role":"user","content":prompt}],"temperature":0,"max_tokens":30,"seed":42}
        schema={"type":"object","properties":{"choice":{"type":"string","enum":["A","B"]}},"required":["choice"],"additionalProperties":False}
        for name,extra in (("constrained",{"response_format":{"type":"json_object","schema":schema}}),("unconstrained",{})):
            result=model.create_chat_completion(**kwargs,**extra)
            raw=result["choices"][0]["message"]["content"]
            choice=None
            try:
                parsed=json.loads(raw)
                if isinstance(parsed,dict) and set(parsed)=={"choice"} and parsed["choice"] in labels:choice=parsed["choice"]
            except (ValueError,TypeError):pass
            outcomes[name].append({"choice":choice,"meaning":labels.get(choice),"raw":raw})
    report={}
    for mode,rows in outcomes.items():
        a,b=(r["meaning"] for r in rows)
        report[mode]={"status":a if a and a==b else "unparsed" if not a or not b else "label_order_disagreement","trials":rows}
    return report


def score_label_tokens(model,candidate,question,chat_format=False):
    """Experimental raw-completion next-token comparison, independent of JSON
    grammar and sampled generation. It is not a semantic ground truth label."""
    import math
    outcomes=[]
    for labels in ({"A":"physical object","B":"not a physical object"},{"A":"not a physical object","B":"physical object"}):
        prompt="Task: "+question+"\nCandidate: "+json.dumps({"name":candidate["name"],"evidence":candidate["evidence"][:220]},ensure_ascii=False)+"\nClassify the candidate in its source context. A material body or physical part is physical; a quantity, equation, abstract state or process is not.\nA = "+labels["A"]+"\nB = "+labels["B"]+"\nAnswer:"
        if chat_format:
            # Qwen2.5 ChatML framing for this pinned local instruct model.
            body=prompt.removesuffix("Answer:")
            prompt="<|im_start|>system\nClassify scientific source entities.<|im_end|>\n<|im_start|>user\n"+body+"<|im_end|>\n<|im_start|>assistant\nAnswer:"
        def tokens(text):
            return model.tokenize(text.encode(),add_bos=not chat_format,special=True) if chat_format else model.tokenize(text.encode(),add_bos=True)
        prefix=tokens(prompt)
        choices={}
        for k in labels:
            full=tokens(prompt+" "+k)
            if full[:len(prefix)]!=prefix or len(full)!=len(prefix)+1:raise ValueError("Answer is not a single continuation token")
            choices[k]=full[-1]
        if len(set(choices.values()))!=2:raise ValueError("Ambiguous label tokens")
        model.reset()
        try:
            model.eval(prefix)
            logits=read_last_logits(model)
            scores={k:float(logits[v]) for k,v in choices.items()}
            if not all(math.isfinite(v) for v in scores.values()):raise ValueError("Invalid answer logits")
            margin=scores["A"]-scores["B"]
            winner="A" if margin>0 else "B" if margin<0 else None
            outcomes.append({"scores":scores,"margin_A_minus_B":margin,"choice":winner,"meaning":labels.get(winner)})
        finally:model.reset()
    a,b=(r["meaning"] for r in outcomes)
    return {"status":a if a and a==b else "label_order_disagreement_or_tie","trials":outcomes,"scope":"raw completion next-token ranking, not verified entity truth"}


def read_last_logits(model):
    """Read live backend logits, not the optional historical Python buffer.
    llama-cpp-python 0.3.16 pinned; no logits_all allocation required."""
    import math
    import numpy as np
    from llama_cpp import llama_cpp
    pointer=llama_cpp.llama_get_logits_ith(model._ctx.ctx,-1)
    if not pointer:raise ValueError("Backend returned no last-token logits")
    values=np.ctypeslib.as_array(pointer,shape=(model.n_vocab(),)).copy()
    if not np.isfinite(values).all() or float(np.ptp(values))<=1e-7:
        raise ValueError("Unavailable or constant backend logits; scoring unverified")
    return values


# Balanced synthetic controls are evaluation data only, never retrieval rules.
def evaluate_entity_controls(model):
    controls=[
      ("shaft","A solid steel shaft transmits torque.","physical object"),
      ("membrane","A thin polymer membrane separates two compartments.","physical object"),
      ("electrode","The electrode is immersed in the electrolyte.","physical object"),
      ("lens","The glass lens is mounted on a holder.","physical object"),
      ("pressure","Pressure is expressed in pascals.","not a physical object"),
      ("frequency","The oscillation frequency is measured in hertz.","not a physical object"),
      ("diffusion","Diffusion describes the net movement down a concentration gradient.","not a physical object"),
      ("coordinate","The coordinate x identifies the horizontal position.","not a physical object")]
    report={}
    for mode in (False,True):
        rows=[]
        for name,evidence,truth in controls:
            try:r=score_label_tokens(model,{"name":name,"evidence":evidence},"Identify physical parts in the provided sentence.",chat_format=mode)
            except (ValueError,TypeError,KeyError) as e:r={"status":"unverified","reason":str(e)}
            rows.append({"candidate":name,"expected":truth,"prediction":r["status"],"correct":r["status"]==truth,"details":r})
        report["chatml" if mode else "raw"]={"rows":rows,"correct":sum(r["correct"] for r in rows),"total":len(rows),"negative_correct":sum(r["correct"] for r in rows if r["expected"]=="not a physical object")}
    return {"modes":report,"scope":"balanced hand-authored control cases, not PDF ground truth","scientific_certification":False}
