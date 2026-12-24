"""Score the separate student on untouched beam cases using exact structured outputs."""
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
            if depth == 0:
                end = i + 1; break
    if end is None: return None
    try: value = json.loads(text[start:end])
    except json.JSONDecodeError: return None
    required = {"ra_kN", "rb_kN", "total_load_kN", "checks"}
    if not isinstance(value, dict) or set(value) != required: return None
    numeric = ("ra_kN", "rb_kN", "total_load_kN")
    if any(type(value[k]) not in (int, float) or not math.isfinite(value[k]) for k in numeric): return None
    checks = value["checks"]
    if not isinstance(checks, dict) or set(checks) != {"sum_fy_kN", "sum_ma_kNm"}: return None
    if any(type(checks[k]) not in (int, float) or not math.isfinite(checks[k]) or abs(checks[k]) > .02 for k in checks): return None
    return value


def main():
    p = argparse.ArgumentParser(); p.add_argument("--base", type=Path, required=True)
    p.add_argument("--adapter", type=Path, required=True); p.add_argument("--data", type=Path, default=Path("kumo-student-data"))
    p.add_argument("--out", type=Path, default=Path("kumo-student-results/holdout.json")); args=p.parse_args()
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from scripts.kumo_student_data import read_split, validate
    validate(args.data); rows=read_split(args.data/"holdout.jsonl")
    tokenizer=AutoTokenizer.from_pretrained(args.base, local_files_only=True)
    model=PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(args.base, local_files_only=True), args.adapter)
    model.eval(); results=[]; start=time.perf_counter()
    for row in rows:
        prompt=row["prompt"]+"\n\nAnswer JSON only:\n"
        tokens=tokenizer(prompt, return_tensors="pt", truncation=True, max_length=768)
        with __import__("torch").no_grad():
            generated=model.generate(**tokens, max_new_tokens=120, do_sample=False, pad_token_id=tokenizer.eos_token_id)
        raw=tokenizer.decode(generated[0][tokens["input_ids"].shape[1]:], skip_special_tokens=True)
        got=parse_answer(raw); expected=row["expected"]
        numeric=bool(got) and all(abs(float(got[k])-float(expected[k])) <= .02 for k in ("ra_kN","rb_kN","total_load_kN"))
        results.append({"case_id":row["case_id"],"numeric_exact_within_0_02":numeric,
                        "schema_valid":got is not None,"prediction":got,"expected":expected,"raw":raw[:500]})
    n=len(results); passed=sum(x["numeric_exact_within_0_02"] for x in results)
    report={"model":"separate local student + LoRA adapter","holdout_cases":n,"numeric_pass":passed,
        "numeric_accuracy":passed/n if n else 0,"schema_valid":sum(x["schema_valid"] for x in results),
        "seconds":round(time.perf_counter()-start,2),"results":results,
        "selection_rule":"Report only; do not train on or tune against this holdout set."}
    args.out.parent.mkdir(parents=True,exist_ok=True); args.out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))

if __name__ == "__main__": main()
