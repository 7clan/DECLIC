"""Optional CPU LoRA support for the local Kumo source selector.

Import this module only in the training or isolated inference process.
"""
import torch
from torch import nn

SYSTEM = ("Select the source line IDs that explicitly give beam length L, point-load "
          "position a, point load P, or uniform load q. Ignore calculated reactions "
          "and commentary. Return JSON with an ids array.")


class LoRALinear(nn.Module):
    def __init__(self, base, rank=4):
        super().__init__()
        self.base = base
        self.a = nn.Parameter(torch.randn(rank, base.in_features) * 0.02)
        self.b = nn.Parameter(torch.zeros(base.out_features, rank))
        self.scale = 2.0

    def forward(self, x):
        y = self.base(x)
        delta = (x.float() @ self.a.T) @ self.b.T
        return y + (delta * self.scale).to(y.dtype)


def load_base(path):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        path, local_files_only=True, dtype=torch.bfloat16, attn_implementation="eager")
    model.eval().requires_grad_(False)
    attention = model.model.layers[-1].self_attn
    adapters = {}
    for name in ("q_proj", "v_proj"):
        layer = LoRALinear(getattr(attention, name))
        setattr(attention, name, layer)
        adapters[name] = layer
    return tokenizer, model, adapters


def prompt(tokenizer, lines):
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": "\n".join(
                    f"{i + 1}: {line}" for i, line in enumerate(lines))}]
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def load_adapter(adapters, path):
    from safetensors.torch import load_file
    weights = load_file(str(path), device="cpu")
    expected = {f"{name}.{key}" for name in adapters for key in ("a", "b")}
    if set(weights) != expected:
        raise ValueError("Unexpected Kumo adapter keys")
    with torch.no_grad():
        for name, layer in adapters.items():
            for key in ("a", "b"):
                target = getattr(layer, key)
                if target.shape != weights[f"{name}.{key}"].shape:
                    raise ValueError("Unexpected Kumo adapter shape")
                target.copy_(weights[f"{name}.{key}"])
