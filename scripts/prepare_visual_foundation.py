"""Disposable benchmark configuration on the corrected visibility runtime."""
import os
from pathlib import Path
def edit(path,old,new):
    p=Path(path);s=p.read_text()
    if old not in s:raise RuntimeError("Expected source missing: "+path)
    p.write_text(s.replace(old,new))
# A scope instruction applies to every PDF, not a mechanism-specific template.
edit("app/library_structural.py","Interpret the actual original PDF figures and text before creating geometry.","Identify the exact process or mechanism requested in the question before creating geometry. Locate its supporting figure, caption and equations; distinguish it from neighboring examples on the same page. Include only components belonging to the selected process and its necessary context. If the source is ambiguous, state that limitation rather than mixing alternative examples. Interpret the actual original PDF figures and text before creating geometry.")
edit("app/library_structural.py","parts is a map of the exact existing component IDs","parts is a plain read-only JavaScript object (use parts[id] or Object.entries(parts), not Map mutation methods) of the exact existing component IDs")
if os.environ["DECLIC_BAN_REVOLVE"]=="1":
    edit("app/library_geometry_contracts.py",'    for r in ranked:\n        out.append','    for r in ranked:\n        if r["id"]=="revolve":continue\n        out.append')
    edit("app/library_structural.py",'    geometry_contract=geometry_master_prompt(plan,question)','    geometry_catalogue=[r for r in geometry_catalogue if "api.revolve" not in encode(r) and r.get("id")!="revolve"]\n    geometry_contract=geometry_master_prompt(plan,question)')
    edit("app/library_structural.py","api.revolve, ","")
    edit("app/library_structural.py","A module receives THREE, group, api;","EXPERIMENT: api.revolve is unavailable. Use alternative helpers or native THREE geometry; use rotational surfaces only if the source supports symmetry. A module receives THREE, group, api;")
    edit("app/library_structural.py","Match silhouette, openings, connections and proportions; avoid bare primitive proxies for complex parts.","Match silhouette, openings, connections and proportions; avoid bare primitive proxies for complex parts. Treat the library as a toolbox, not a visual template. Before emitting the graph, compare each source figure against the planned whole-object silhouette and each functionally essential part; use source-supported organic contours, curved transitions, hollow passages, connected shells and compound mesh construction when appropriate. Do not substitute disconnected blocks or default primitive meshes for a recognizable continuous form. Preserve source-relevant openings; distinguish illustrative styling from sourced dimensions.")
    edit("app/static/studio3d-graph.mjs","  const local=Object.freeze(helpers);",'  helpers.revolve=()=>{throw new Error("api.revolve disabled by geometry experiment")};\n  const local=Object.freeze(helpers);')
print("Prepared",os.environ["DECLIC_GEOMETRY_VARIANT"])
