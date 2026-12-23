"""Opt-in local Kumo source interpreter for the experimental scene compiler.

The model proposes data only. The caller must validate it with compile_source.
No model output is executed. Kumo is text-only and cannot inspect diagrams.
"""
import json
import re
import subprocess
import time
from pathlib import Path

SYSTEM = """Extract only explicitly specified scene facts from the user's text.
Return one JSON object with a "records" array, with no commentary.
Each record has exactly these keys:
id, name, description, motion_description, parent, offset, dimensions, axis,
amplitude, motion_unit, color.
Use lowercase ids and parent ids, preserving name capitalization.
Use null for a root parent. offset and size are three numbers. axis is x, y or z.
motion_unit is none, radians, degrees or length. For fixed static support,
set amplitude to 0 and motion_unit to none. For linear sliding use length.
Use these exact description phrases for shapes:
rectangular beam with flat faces; round spherical globe; cylindrical solid round axle;
annular hollow sleeve with bore; toroidal doughnut ring; conical tapered tip;
bent tubular passage following a centerline.
Use these exact motion_description phrases:
fixed static support; steady continuous revolution; periodic swing about pivot;
reciprocating translation along guide.
Dimensions keys for each shape respectively are: size; radius; radius and height;
radius, inner_radius and height; radius and tube_radius; radius and height;
radius and points. Preserve the given numbers, identifiers, relationships and colors.
If any required facts are missing, or the source is unsupported, return {"records":[]}.
Do not invent dimensions, motion, colors or components."""

RECORD_KEYS = {"id", "name", "description", "motion_description", "parent", "offset",
               "dimensions", "axis", "amplitude", "motion_unit", "color"}
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?![\w.])")


class GroundingError(ValueError):
    """The proposed record contains a literal absent from the source."""


def parse_response(output):
    """Read a JSON object, allowing a surrounding Markdown fence."""
    output = output.strip()
    # llama-completion may append this display marker after the generated text.
    if output.endswith("[end of text]"):
        output = output[:-len("[end of text]")].rstrip()
    if output.startswith("```"):
        lines = output.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == "```":
            output = "\n".join(lines[1:-1])
    value = json.loads(output)
    if not isinstance(value, dict) or set(value) != {"records"}:
        raise ValueError("Expected a records object")
    records = value["records"]
    if not isinstance(records, list) or len(records) > 24:
        raise ValueError("Invalid record count")
    if any(not isinstance(r, dict) or set(r) != RECORD_KEYS for r in records):
        raise ValueError("Invalid record fields")
    return records


def check_source_literals(records, source):
    """Reject obvious invented numbers and colors. This is not proof of grounding."""
    source_numbers = {float(n) for n in NUMBER.findall(source)}
    source_lower = source.lower()

    def numbers(value):
        if type(value) in (int, float):
            yield value
        elif isinstance(value, list):
            for item in value:
                yield from numbers(item)
        elif isinstance(value, dict):
            for item in value.values():
                yield from numbers(item)

    for row in records:
        for key in ("id", "name", "color"):
            if not isinstance(row[key], str) or row[key].lower() not in source_lower:
                raise GroundingError("Missing source literal: " + key)
        for n in numbers([row["offset"], row["dimensions"], row["amplitude"]]):
            # Zero is the conventional amplitude for a fixed part.
            if n not in source_numbers and not (n == 0 and row["motion_unit"] == "none"):
                raise GroundingError("Number absent from source: " + str(n))


def normalize_ids(records):
    """Use case-insensitive source identifiers consistently in the scene graph."""
    normalized = []
    for row in records:
        row = dict(row)
        for key in ("id", "parent"):
            if isinstance(row[key], str):
                row[key] = row[key].lower()
        normalized.append(row)
    return normalized


def normalize_explicit_fields(records, source):
    """Resolve named identifiers and the unit convention for explicitly fixed parts."""
    rows = normalize_ids(records)
    for row in rows:
        cid = row["id"]
        if isinstance(cid, str):
            match = re.search(r"\b(?:root|child)\s+" + re.escape(cid) +
                              r"\s+named\s+([A-Za-z][A-Za-z0-9_-]*)", source, re.I)
            if match:
                row["name"] = match.group(1)
        if (row["motion_description"] == "fixed static support" and
                row["amplitude"] == 0 and "fixed static support" in source.lower()):
            row["motion_unit"] = "none"
    return rows


def interpret(source, model, executable="llama-completion", timeout=300, threads=2):
    """Run a local GGUF with llama.cpp. No network or model-generated code execution."""
    if not Path(model).is_file():
        raise FileNotFoundError(model)
    if not source.strip() or len(source) > 4000:
        raise ValueError("Source must contain 1–4000 characters")
    if not 1 <= threads <= 8:
        raise ValueError("threads must be between 1 and 8")
    prompt = ("<|im_start|>system\n" + SYSTEM + "<|im_end|>\n"
              "<|im_start|>user\n" + source + "<|im_end|>\n"
              "<|im_start|>assistant\n")
    command = [executable, "-m", str(model), "--no-conversation", "--no-display-prompt",
               "-ngl", "0", "-t", str(threads), "-c", "2048", "-n", "700",
               "--temp", "0", "-p", prompt]
    start = time.perf_counter()
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=timeout)
    elapsed = time.perf_counter() - start
    if result.returncode:
        raise RuntimeError("llama-completion failed: " + result.stderr[-1200:])
    records = normalize_explicit_fields(parse_response(result.stdout), source)
    check_source_literals(records, source)
    return records, elapsed


def compile_records(records, controller):
    """Pass proposals through the existing strict compiler and operator checks."""
    from .ai_declic_compile import compile_source

    if not records:
        raise ValueError("No supported scene records")
    return compile_source("\n".join(json.dumps(r, allow_nan=False) for r in records), controller)
