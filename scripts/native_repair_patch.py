"""Subject-independent, transactional edits to a previously compiled MJCF plan.
IDs are stable within one revision. Never accept a stale patch or edit the
original plan in place. Compilation and source review remain separate.
"""
import copy
import hashlib
import json
import xml.etree.ElementTree as ET

def revision(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def inventory(plan):
    root = ET.fromstring(plan["mjcf"])
    return [{"id": i, "tag": node.tag, "attributes": dict(node.attrib),
             "parent": parents.get(node)}
            for nodes in [list(root.iter())]
            for parents in [{child: i for i, node in enumerate(nodes) for child in node}]
            for i, node in enumerate(nodes)]

def apply_patch(plan, patch):
    if not isinstance(patch, dict) or set(patch) != {"base_revision", "edits", "plan_updates", "rationale"}:
        raise ValueError("Expected base_revision, edits, plan_updates, rationale")
    if patch["base_revision"] != revision(plan):
        raise ValueError("Stale base_revision: edit the actual compiled model")
    if not isinstance(patch["edits"], list) or len(patch["edits"]) > 100:
        raise ValueError("Expected at most 100 edits")
    updates = patch["plan_updates"]
    if not isinstance(updates, dict) or not set(updates) <= {"title", "duration", "loads", "controls", "assumptions", "camera"}:
        raise ValueError("Unexpected plan update; source_page and mjcf cannot be replaced")
    if not isinstance(patch["rationale"], str):
        raise ValueError("Expected rationale string")
    root = ET.fromstring(plan["mjcf"])
    nodes = list(root.iter())
    parents = {child: node for node in nodes for child in node}
    for edit in patch["edits"]:
        if not isinstance(edit, dict):
            raise ValueError("Invalid edit")
        i = edit.get("id")
        if type(i) is not int or not 0 <= i < len(nodes):
            raise ValueError("Unknown element ID")
        node = nodes[i]
        if node not in set(root.iter()):
            raise ValueError("Element removed earlier in patch")
        op = edit.get("op")
        if op == "set_attribute" and set(edit) == {"op", "id", "key", "old", "value"}:
            key = edit["key"]
            if not isinstance(key, str) or node.get(key) != edit["old"] or not isinstance(edit["value"], str):
                raise ValueError("Attribute precondition failed")
            node.set(key, edit["value"])
        elif op == "remove_attribute" and set(edit) == {"op", "id", "key", "old"}:
            key = edit["key"]
            if not isinstance(key, str) or key not in node.attrib or node.get(key) != edit["old"]:
                raise ValueError("Attribute precondition failed")
            del node.attrib[key]
        elif op == "append_child" and set(edit) == {"op", "id", "xml"}:
            xml = edit["xml"]
            if not isinstance(xml, str) or len(xml) > 100000 or "<!" in xml or "<?" in xml:
                raise ValueError("Invalid XML fragment")
            node.append(ET.fromstring(xml))
        elif op == "remove_element" and set(edit) == {"op", "id"} and node is not root:
            parents[node].remove(node)
        else:
            raise ValueError("Unsupported edit or field set: " + str(op))
    result = copy.deepcopy(plan)
    result.update(copy.deepcopy(updates))
    if patch["edits"]:
        result["mjcf"] = ET.tostring(root, encoding="unicode")
    return result

def plan_delta(before, after):
    """Diagnostic, not a scientific acceptance gate."""
    return {k: {"before": before.get(k), "after": after.get(k)}
            for k in sorted(set(before) | set(after))
            if k != "mjcf" and before.get(k) != after.get(k)}
