"""Compare local Kumo extraction with independently specified scene facts."""
import argparse
import json
import os
import time
from pathlib import Path

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "2"

from app.ai_declic_controller import train, load
from app.kumo_source import interpret, compile_records, GroundingError


def record(id, name, description, motion, parent, offset, dimensions, axis, amplitude, unit, color):
    return dict(id=id, name=name, description=description, motion_description=motion,
                parent=parent, offset=offset, dimensions=dimensions, axis=axis,
                amplitude=amplitude, motion_unit=unit, color=color)


CASES = {
    "pivot": {
        "source": (
            "The root base named Base has a rectangular beam with flat faces, size [2,0.3,1], "
            "offset [0,0,0], fixed static support, axis z, amplitude 0, color #8899bb. "
            "The child shaft named Shaft has parent base, cylindrical solid round axle, "
            "radius 0.2, height 1, offset [0,0.6,0], periodic swing about pivot, "
            "axis z, amplitude 45 degrees, color #e89236."
        ),
        "expected": [
            record("base", "Base", "rectangular beam with flat faces", "fixed static support",
                   None, [0,0,0], {"size":[2,0.3,1]}, "z", 0, "none", "#8899bb"),
            record("shaft", "Shaft", "cylindrical solid round axle", "periodic swing about pivot",
                   "base", [0,0.6,0], {"radius":0.2,"height":1}, "z", 45, "degrees", "#e89236")
        ]
    },
    "slider": {
        "source": (
            "Root sleeve named Sleeve: annular hollow sleeve with bore, radius 0.6, inner_radius 0.4, "
            "height 2, offset [0,0,0], fixed static support, axis y, amplitude 0, color #336699. "
            "Child pin named Pin has parent sleeve, cylindrical solid round axle, radius 0.3, "
            "height 1, offset [0,0.5,0], reciprocating translation along guide, "
            "axis y, amplitude 0.4 length, color #e89236."
        ),
        "expected": [
            record("sleeve", "Sleeve", "annular hollow sleeve with bore", "fixed static support",
                   None, [0,0,0], {"radius":0.6,"inner_radius":0.4,"height":2}, "y", 0, "none", "#336699"),
            record("pin", "Pin", "cylindrical solid round axle", "reciprocating translation along guide",
                   "sleeve", [0,0.5,0], {"radius":0.3,"height":1}, "y", 0.4, "length", "#e89236")
        ]
    },
    "missing_facts": {
        "source": "A wheel turns inside a housing. The drawing gives no dimensions or motion axis.",
        "expected": []
    },
    "rotor": {
        "source": (
            "Root ring named Ring is a toroidal doughnut ring, radius 1, tube_radius 0.15, "
            "offset [0,0,0], fixed static support, axis z, amplitude 0, color #336699. "
            "Child tip named Tip has parent ring, conical tapered tip, radius 0.4, height 1, "
            "offset [0,0,0.5], steady continuous revolution, axis z, amplitude 360 degrees, "
            "color #e89236."
        ),
        "expected": [
            record("ring", "Ring", "toroidal doughnut ring", "fixed static support",
                   None, [0,0,0], {"radius":1,"tube_radius":0.15}, "z", 0, "none", "#336699"),
            record("tip", "Tip", "conical tapered tip", "steady continuous revolution",
                   "ring", [0,0,0.5], {"radius":0.4,"height":1}, "z", 360, "degrees", "#e89236")
        ]
    }
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--executable", default="llama-completion")
    parser.add_argument("--case", choices=list(CASES), action="append")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--out", default="kumo-results")
    parser.add_argument("--resume", action="store_true", help="Keep completed cases in the output report")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    weights = out / "controller.npz"
    if not weights.exists():
        train(weights)
    controller = load(weights)
    report = {"model_file": str(args.model), "runtime": "local llama.cpp CPU",
              "scope": "text-only controlled facts; no diagram understanding", "cases": {}}
    report_path = out / "report.json"
    if args.resume and report_path.exists():
        previous = json.loads(report_path.read_text(encoding="utf-8"))
        if previous["model_file"] != str(args.model):
            raise ValueError("Cannot resume with a different model path")
        report = previous
    for name in args.case or CASES:
        if args.resume and name in report["cases"]:
            continue
        case = CASES[name]
        start = time.perf_counter()
        result = {"expected": case["expected"]}
        try:
            rows, elapsed = interpret(case["source"], args.model, args.executable, args.timeout)
            result.update(records=rows, inference_seconds=elapsed,
                          exact_facts_match=rows == case["expected"])
            if rows:
                try:
                    compiled = compile_records(rows, controller)
                    result["compiler"] = "accepted"
                    result["decisions"] = compiled["decisions"]
                    (out / (name + "-scene.json")).write_text(json.dumps(compiled, indent=2), encoding="utf-8")
                except (ValueError, KeyError, TypeError) as error:
                    result["compiler"] = "rejected: " + str(error)
            else:
                result["compiler"] = "no scene proposed"
                result["model_abstained"] = True
        except GroundingError as error:
            result.update(error=str(error), exact_facts_match=False, literal_guard_blocked=True)
        except (ValueError, OSError, RuntimeError, TimeoutError) as error:
            result["error"] = str(error)
            result["exact_facts_match"] = False
        except Exception as error:
            result["error"] = type(error).__name__ + ": " + str(error)
            result["exact_facts_match"] = False
        result["wall_seconds"] = round(time.perf_counter() - start, 2)
        report["cases"][name] = result
        result["safe_negative"] = not case["expected"] and (
            result.get("model_abstained", False) or result.get("literal_guard_blocked", False))
        passed = (result["exact_facts_match"] and result.get("compiler") == "accepted") if case["expected"] else result["safe_negative"]
        result["passed"] = passed
        print(name, "PASS" if passed else "FAIL", result.get("compiler", result.get("error", "")), flush=True)
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Report:", out / "report.json")


if __name__ == "__main__":
    main()
