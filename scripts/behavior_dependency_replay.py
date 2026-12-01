"""Replay archived behavior and spatial JSON without any provider call."""
import argparse
import json
from pathlib import Path
from app.physical_behavior import PhysicalBehaviorModel, behavior_diagnostics

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("behavior",type=Path)
    parser.add_argument("graph",type=Path)
    args=parser.parse_args()
    behavior=PhysicalBehaviorModel.model_validate_json(args.behavior.read_text())
    graph=json.loads(args.graph.read_text())
    parents={p["id"]:p.get("parent_id") for p in graph["parts"]}
    print(json.dumps(behavior_diagnostics(behavior,parents,parents),ensure_ascii=False,indent=2))

if __name__=="__main__":main()
