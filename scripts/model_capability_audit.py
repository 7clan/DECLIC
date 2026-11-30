"""Compare actual configured models using production prompts and parsers.

This is an isolated development benchmark, not an application validation gate.
One authenticated inference per case, no cross-model substitution and no fake responses.
Educational and audiovisual quality still require separate review.
"""
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from app import providers, whiteboard, experiments

OUT = Path("model-capability-audit")
CASES = (
    ("lesson", "biology_osmosis", "Explain osmosis across a selectively permeable animal cell membrane when the surrounding solution is hypertonic. Show the direction of net water movement and the change in cell volume using a relevant animated diagram."),
    ("experiment", "rc_charging", "Create an interactive time-dependent experiment for charging an initially uncharged capacitor from a 10 V ideal DC supply through a resistor. Make resistance and capacitance independently adjustable, compute the time constant and capacitor voltage, show the changing charge or voltage over time, and use a shared clock.")
)

def save(report):
    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

def summarize(kind, answer):
    if not answer:
        return {"usable": False}
    if kind == "lesson":
        steps = answer.get("steps", [])
        return {
            "usable": bool(steps),
            "visual_mode": answer.get("visual_mode"),
            "scenes": len(steps),
            "drawing_objects": sum(len(s.get("objects", [])) for s in steps),
            "non_text_objects": sum(o.get("kind") != "text" for s in steps for o in s.get("objects", [])),
            "animated_objects": sum(o.get("motion") in ("move", "grow", "rotate", "draw") for s in steps for o in s.get("objects", [])),
            "numerical_checks": answer.get("numerical_checks", []),
        }
    plan = answer.get("plan", {})
    values = {v["id"]: v["value"] for v in plan.get("variables", [])}
    clock = plan.get("clock")
    editable = [v for v in plan.get("variables", []) if v["id"] != clock and v["max"] > v["min"]]
    changes = []
    def readings(snapshot):
        return [experiments.evaluate(o["expr"], snapshot) for o in plan.get("outputs", [])]
    for v in editable:
        try:
            if readings({**values, v["id"]: v["min"]}) != readings({**values, v["id"]: v["max"]}):
                changes.append(v["id"])
        except (ValueError, ArithmeticError, KeyError, TypeError):
            pass
    return {
        "usable": bool(plan.get("objects") and plan.get("outputs")),
        "clock": clock,
        "duration": plan.get("duration"),
        "editable_inputs": [v["id"] for v in editable],
        "inputs_changing_outputs": changes,
        "drawing_objects": len(plan.get("objects", [])),
        "warnings": plan.get("warnings", []),
    }

async def run_case(client, provider, model, key, kind, name, question, transport):
    record = {"provider": provider, "requested_model": model, "role": kind, "case": name, "question": question, "attempts": []}
    started = time.monotonic()
    async def pinned_route(prompt, validator, budget=3000, **kwargs):
        # The production generators may offer retries. Do not run them here:
        # each recorded attempt must represent one specific model and prompt.
        if record["attempts"]:
            return None
        attempt = {"requested_budget": budget}
        record["attempts"].append(attempt)
        sent, effective = providers.groq_request(prompt, budget) if provider == "groq" else (prompt, budget)
        attempt.update(prompt_bytes=len(sent.encode("utf-8")), effective_budget=effective)
        transport.clear()
        start = time.monotonic()
        try:
            raw = await asyncio.wait_for(providers.complete(client, provider, model, key, sent, effective), timeout=40)
            attempt["raw_response"] = raw
            attempt["response_bytes"] = len(raw.encode("utf-8")) if isinstance(raw, str) else 0
        except httpx.HTTPStatusError as error:
            attempt.update(status=error.response.status_code, failure_stage="inference")
            return None
        except (httpx.HTTPError, asyncio.TimeoutError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            attempt.update(error=type(error).__name__, failure_stage="inference")
            return None
        finally:
            attempt.update(transport)
            attempt["elapsed_seconds"] = round(time.monotonic()-start, 3)
        try:
            parsed = validator(raw)
        except (ValueError, ArithmeticError, KeyError, IndexError, TypeError, AttributeError) as error:
            attempt.update(error=type(error).__name__, failure_stage="parsing", reason=getattr(error, "safe_reason", "unclassified"))
            return None
        attempt["parsed"] = True
        return parsed, provider, model
    with patch.object(providers, "route", pinned_route), providers.use_mode("cloud", True):
        try:
            if kind == "lesson":
                answer = await whiteboard.generate(question, "en", [], [])
            else:
                answer = await experiments.generate(question, "", "en", [])
            record["output"] = answer
            record["summary"] = summarize(kind, answer)
        except Exception as error:
            record.update(error=type(error).__name__, summary={"usable": False})
    record["elapsed_seconds"] = round(time.monotonic()-started, 3)
    return record

async def main():
    report = {"commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "scope": "all discovered eligible cloud candidates, one inference per role; no fallback or fabricated output", "quality_review": "not performed", "models": [], "results": []}
    save(report)
    transport = {}
    async def capture(response):
        # Read only response metadata, not authorization headers or credentials.
        transport["status"] = response.status_code
        if response.headers.get("Retry-After"):
            transport["retry_after"] = response.headers["Retry-After"]
        if response.is_success:
            try:
                await response.aread()
                data = response.json()
                if isinstance(data, dict):
                    resolved = data.get("model") or data.get("modelVersion")
                    if isinstance(resolved, str):
                        transport["resolved_model"] = resolved
                    choices = data.get("choices") or data.get("candidates") or []
                    if choices and isinstance(choices[0], dict):
                        finish = choices[0].get("finish_reason") or choices[0].get("finishReason")
                        if finish:
                            transport["finish_reason"] = finish
            except (ValueError, TypeError, AttributeError):
                pass
    async with httpx.AsyncClient(timeout=httpx.Timeout(32, connect=6), trust_env=False, event_hooks={"response":[capture]}) as client:
        with providers.use_mode("cloud", True):
            options = await providers.candidates(client)
        unique = {}
        for provider, model, key in options:
            if provider not in ("ollama", "ollama_cloud"):
                unique.setdefault((provider, model), key)
        report["models"] = [{"provider": p, "model": m} for p, m in unique]
        present = {p for p, _ in unique}
        report["unavailable_in_runner"] = [p for p in ("groq", "cloudflare", "nvidia", "gemini", "openrouter", "bazaarlink", "ollama", "ollama_cloud") if p not in present]
        save(report)
        # Interleave providers so one gateway does not receive a burst of tests.
        groups = {}
        for (p,m), key in unique.items():
            groups.setdefault(p, []).append((p,m,key))
        ordered = [group[i] for i in range(max(map(len,groups.values()),default=0)) for group in groups.values() if i<len(group)]
        for kind, name, question in CASES:
            for provider, model, key in ordered:
                # Preserve explicit rate-limit results. Do not consume further quota
                # on this model in the same short audit if the first call was blocked.
                previous = next((r for r in report["results"] if r["provider"]==provider and r["requested_model"]==model and any(a.get("status") in (401,402,403,429) for a in r.get("attempts",[]))),None)
                if previous:
                    record = {"provider":provider,"requested_model":model,"role":kind,"case":name,"question":question,"attempts":[],"summary":{"usable":False},"status":"not_attempted_after_access_or_quota_failure"}
                else:
                    record = await run_case(client, provider, model, key, kind, name, question, transport)
                report["results"].append(record)
                save(report)
                print("MODEL_RESULT",json.dumps({k:v for k,v in record.items() if k not in ("output","attempts")} | {"attempts":[{k:v for k,v in a.items() if k!="raw_response"} for a in record["attempts"]]},ensure_ascii=False),flush=True)
                await asyncio.sleep(0.6)
    report["completed"] = True
    report["usable_counts"] = {kind:sum(r.get("summary",{}).get("usable",False) for r in report["results"] if r["role"]==kind) for kind,_,_ in CASES}
    save(report)
    # A completed audit can contain failed models. No overall model-quality pass
    # is declared by the workflow; fail if no live usable content was obtained.
    if not any(report["usable_counts"].values()):
        raise SystemExit("No usable live model output; inspect individual results.")

if __name__ == "__main__":
    asyncio.run(main())
