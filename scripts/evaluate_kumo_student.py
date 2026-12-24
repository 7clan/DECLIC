"""Compare the untouched student base and LoRA student on the same sealed holdout."""
from __future__ import annotations
import argparse, json, math, time
from pathlib import Path


def parse_answer(text):
    start = text.find("{")
    if start < 0: return None
    depth = 0; quoted = False; escaped = False; end = None
    for i in range(start, len(text)):
        ch = text[i]
        if quoted:
            if escaped: escaped = False
            elif ch == "\\": escaped = True
            elif ch == '"': quoted = False
            continue
        if ch == '"': quoted = True
        elif ch == "{": depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0: end = i + 1; break
    if end is None: return None
    try: value = json.loads(text[start:end])
    except json.JSONDecodeError: return None
    if not isinstance(value, dict) or set(value) != {"ra_kN", "rb_kN", "total_load_kN", "checks"}: return None
    if any(type(value[k]) not in (int, float) or not math.isfinite(value[k])
           for k in ("ra_kN", "rb_kN", "total_load_kN")): return None
    checks = value["checks"]
    if not isinstance(checks, dict) or set(checks) != {"sum_fy_kN", "sum_ma_kNm"}: return None
    if any(type(checks[k]) not in (int, float) or not math.isfinite(checks[k]) or abs(checks[k]) > .02 for k in checks): return None
    return value


def score(model, tokenizer, rows, torch):
    results = []
    model.eval()
    for row in rows:
        messages = [{"role": "user", "content": row["prompt"] + "\n\nAnswer JSON only:\n"}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        tokens = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            generated = model.generate(**tokens, max_new_tokens=120, do_sample=False,
                pad_token_id=tokenizer.pad_token_id, eos_token_id=tokenizer.eos_token_id)
        raw = tokenizer.decode(generated[0][tokens["input_ids"].shape[1]:], skip_special_tokens=True)
        got = parse_answer(raw); expected = row["expected"]
        numeric = bool(got) and all(abs(float(got[k])-float(expected[k])) <= .02
                    for k in ("ra_kN", "rb_kN", "total_load_kN"))
        results.append({"case_id": row["case_id"], "numeric_pass": numeric,
                        "schema_valid": got is not None, "prediction": got,
                        "expected": expected, "raw": raw[:400]})
    n = len(results)
    return {"cases": n, "numeric_pass": sum(x["numeric_pass"] for x in results),
            "numeric_accuracy": sum(x["numeric_pass"] for x in results)/n if n else 0,
            "schema_valid": sum(x["schema_valid"] for x in results), "results": results}


def main():
    p=argparse.ArgumentParser(); p.add_argument("--base",type=Path,required=True)
    p.add_argument("--adapter",type=Path,required=True); p.add_argument("--data",type=Path,default=Path("kumo-student-data"))
    p.add_argument("--out",type=Path,default=Path("kumo-student-results/holdout.json")); args=p.parse_args()
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from scripts.kumo_student_data import read_split, validate
    validate(args.data); rows=read_split(args.data/"holdout.jsonl")
    tokenizer=AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    start=time.perf_counter()
    base=AutoModelForCausalLM.from_pretrained(args.base,local_files_only=True)
    baseline=score(base,tokenizer,rows,torch)
    del base
    if torch.cuda.is_available(): torch.cuda.empty_cache()
    student=PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(args.base,local_files_only=True),args.adapter)
    trained=score(student,tokenizer,rows,torch)
    report={"model":"HuggingFaceTB/SmolLM2-360M-Instruct (separate student)",
        "holdout_cases":len(rows),"baseline":{k:v for k,v in baseline.items() if k!="results"},
        "fine_tuned":{k:v for k,v in trained.items() if k!="results"},
        "accuracy_delta":trained["numeric_accuracy"]-baseline["numeric_accuracy"],
        "seconds":round(time.perf_counter()-start,2),
        "holdout_used_for_training_or_selection":False,
        "results":{"baseline":baseline["results"],"fine_tuned":trained["results"]},
        "warning":"Small synthetic beam-statics benchmark only; not evidence of general reasoning or diagram understanding."}
    args.out.parent.mkdir(parents=True,exist_ok=True); args.out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))

if __name__=="__main__": main()
