"""Materialize original geometry with the identical generated motion for replay."""
import json,sys
from pathlib import Path
from app.library_component_refinement import original_motion_response
p=Path(sys.argv[1])
f=p/"results.json"
if f.exists():
    try:
        report=json.loads(f.read_text())
        old=original_motion_response(report["full_response"])
        (p/"original-matched-response.json").write_text(json.dumps(old,ensure_ascii=False))
    except (KeyError,TypeError,ValueError) as e:
        (p/"matched-replay-unavailable.txt").write_text(str(e))
