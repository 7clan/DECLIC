"""Parse a JSON object or a single fenced JSON block from a local model."""
import json
import re


def parse_object(text):
    text = text.strip().removesuffix("[end of text]").strip()
    fence = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", text, re.I | re.S)
    if fence:
        text = fence[1]
    obj = json.loads(text)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj
