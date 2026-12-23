"""Isolated local Kumo LoRA selector. Reads a JSON lines array from stdin."""
import argparse
import json
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--adapter", required=True)
    args = parser.parse_args()
    import torch
    from transformers.utils import logging
    from app.kumo_lora import load_base, load_adapter, prompt
    logging.disable_progress_bar()
    torch.set_num_threads(2)
    lines = json.load(sys.stdin)
    if not isinstance(lines, list) or not 1 <= len(lines) <= 20:
        raise ValueError("Expected 1–20 source lines")
    tokenizer, model, adapters = load_base(args.base)
    load_adapter(adapters, args.adapter)
    tokens = tokenizer(prompt(tokenizer, lines), add_special_tokens=False, return_tensors="pt")
    with torch.no_grad():
        generated = model.generate(**tokens, max_new_tokens=min(80, 8 + 3 * len(lines)), do_sample=False,
                                   pad_token_id=tokenizer.eos_token_id)
    answer = tokenizer.decode(generated[0, tokens["input_ids"].shape[1]:],
                              skip_special_tokens=True).strip()
    print(answer, flush=True)


if __name__ == "__main__":
    main()
