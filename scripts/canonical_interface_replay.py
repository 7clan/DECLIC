"""Replay an unchanged archived construction and AI proposal using canonical interfaces.

Usage: python -m scripts.canonical_interface_replay ARCHIVE.zip
No AI calls or geometry changes are performed.
"""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from app.structural_scene3d import Graph, anchor_inventory
from app.spatial_interfaces import BehaviorProposal, reconcile
from app.physical_behavior import behavior_diagnostics, compile_bound_behavior

def replay(path):
    if Path(path).suffix==".json":
        fixture=json.loads(Path(path).read_text())
        return replay_inputs(fixture["files"].__getitem__,fixture["archive_sha256"])
    with ZipFile(path) as archive:
        return replay_inputs(lambda name:json.loads(archive.read(name)),hashlib.sha256(Path(path).read_bytes()).hexdigest())

def replay_inputs(load,archive_sha256):
        graph=Graph.model_validate(load("original/original-construction.json"))
        frames=load("original-rest-frames.json")
        result={"archive_sha256":archive_sha256,"attempts":{}}
        for stage in ("original-physics-planner","original-physics-repair"):
            proposal=BehaviorProposal.model_validate(load(stage+"-raw.json"))
            merged,model,audit=reconcile(graph,proposal,frames)
            diagnostic=behavior_diagnostics(model,[p.id for p in merged.parts],{p.id:p.parent_id for p in merged.parts})
            try:
                compile_bound_behavior(model,merged)
                error=None
            except ValueError as exc:error=str(exc)
            result["attempts"][stage]={"original_behavior_anchor_count":len(proposal.anchors),"canonical_inventory":anchor_inventory(merged),"reconciliation":audit,"diagnostics":diagnostic,"compile_error":error,"original_graph_unchanged":merged==graph}
        return result

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    print(json.dumps(replay(args.archive),ensure_ascii=False,indent=2))
