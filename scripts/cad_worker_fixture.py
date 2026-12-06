"""Create an actual worker-compatible graph from a controlled CAD tree."""
import json
from pathlib import Path
from app.cad_feature_tree import compile_cad_parts
out=Path("cad-tree-proof");out.mkdir(exist_ok=True)
raw={"parts":[{"id":"perforated_solid","parent_id":None,"local_offset":[0,0,0],"rotation":[0,0,0],"attachment":None,"label":"Controlled CAD","expose":False,"physical":True,"cad_tree":{"features":[{"id":"outer","op":"box","size":[4,4,2]},{"id":"cutter","op":"box","size":[1,1,3]},{"id":"solid","op":"subtract","inputs":["outer","cutter"]}],"roots":["solid"],"color":"#8fa5ba"}}],"motion_code":""}
graph,receipts=compile_cad_parts(raw)
(out/"worker-graph.json").write_text(json.dumps({"graph":graph,"receipts":receipts},indent=2))
