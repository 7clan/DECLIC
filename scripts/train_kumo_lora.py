"""Small CPU LoRA experiment on local Kumo weights. No network access required.

Trains only the final attention layer's q/v adapters. The synthetic task selects
source lines containing the four explicit beam inputs. This is an experiment,
not a general PDF or vision training dataset.
"""
import argparse
import json
import os
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

REVISION = "bf98107b71fa09542607fb5ba352dcb1f906b624"


def examples():
    train = []
    for i in range(8):
        length, pos, load, udl = 5 + i, 1 + i / 4, 10 + 2 * i, 1 + i / 4
        lines = [f"L = {length} m", f"a = {pos:g} m", f"P = {load} kN",
                 f"q = {udl:g} kN/m", "RA + RB = P + qL", "Check the moments."]
        shift = i % len(lines)
        lines = lines[shift:] + lines[:shift]
        ids = [n + 1 for n, line in enumerate(lines) if "=" in line and
               line.split(" =")[0] in ("L", "a", "P", "q")]
        train.append((lines, ids))
    heldout = [
        (["P = 23 kN", "The supports are in equilibrium.", "q = 3 kN/m",
          "L = 11 m", "a = 4 m", "RB = 12 kN"], [1, 3, 4, 5]),
        (["RA = 17 kN", "a = 3 m", "L = 9 m", "Moment balance",
          "q = 1.5 kN/m", "P = 16 kN"], [2, 3, 5, 6]),
    ]
    return train, heldout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--out", default=Path(".local-models/kumo-lora"), type=Path)
    parser.add_argument("--steps", default=4, type=int)
    args = parser.parse_args()
    if not 1 <= args.steps <= 8:
        raise ValueError("Use 1–8 steps for this CPU experiment")

    import torch
    from app.kumo_lora import load_base, prompt
    from safetensors.torch import save_file

    torch.set_num_threads(2)
    torch.manual_seed(42)
    start = time.perf_counter()
    print("Loading local frozen Kumo weights", flush=True)
    tokenizer, model, adapters = load_base(args.base)
    params = [p for layer in adapters.values() for p in (layer.a, layer.b)]
    optimizer = torch.optim.AdamW(params, lr=0.002)

    def batch(example):
        lines, ids = example
        prefix = prompt(tokenizer, lines)
        target = json.dumps({"ids": ids}, separators=(",", ":")) + tokenizer.eos_token
        x = tokenizer(prefix, add_special_tokens=False)["input_ids"]
        y = tokenizer(target, add_special_tokens=False)["input_ids"]
        ids_tensor = torch.tensor([x + y])
        labels = torch.tensor([[-100] * len(x) + y])
        return ids_tensor, labels

    train, heldout = examples()

    def evaluate():
        losses = []
        with torch.no_grad():
            for example in heldout:
                x, labels = batch(example)
                losses.append(float(model(input_ids=x, labels=labels, use_cache=False).loss))
        return sum(losses) / len(losses)

    before = evaluate()
    print("Baseline held-out loss", before, flush=True)
    losses = []
    for i in range(args.steps):
        x, labels = batch(train[i])
        optimizer.zero_grad(set_to_none=True)
        loss = model(input_ids=x, labels=labels, use_cache=False).loss
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
        losses.append(float(loss.detach()))
        print("Step", i + 1, "loss", losses[-1], flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    save_file({f"{name}.{key}": getattr(layer, key).detach().cpu().contiguous()
               for name, layer in adapters.items() for key in ("a", "b")},
              str(args.out / "adapter.safetensors"))
    print("Saved adapter; evaluating held-out examples", flush=True)
    after = evaluate()
    report = {"base_revision": REVISION, "steps": args.steps, "rank": 4,
              "layers": "final q_proj and v_proj", "train_losses": losses,
              "heldout_loss_before": before, "heldout_loss_after": after,
              "seconds": time.perf_counter() - start,
              "scope": "synthetic line selection; no demonstrated PDF generalization"}
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
