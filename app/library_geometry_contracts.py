"""Generate geometry guidance from one executable, versioned registry."""
import json,re
from pathlib import Path
CONTRACT=json.loads(Path(__file__).with_name("library_geometry_contracts.json").read_text(encoding="utf-8"))
def geometry_master_prompt(plan,question=""):
    # All contracts remain available; rank example detail by actual requested
    # operations in the locked semantic blueprint. No subject-name routing.
    text=(str(question)+" "+plan.model_dump_json()).lower()
    terms=set(re.findall(r"[a-z0-9_]+",text))
    ranked=sorted(CONTRACT["operations"],key=lambda r:(-len(terms&set(r["keywords"].split())),r["id"]))
    out=["GEOMETRY OPERATING CONTRACT v"+str(CONTRACT["version"]),*CONTRACT["universal"],"All available geometry operations (most relevant first). Examples use const m=new THREE.MeshStandardMaterial({color:0x4488cc});"]
    for r in ranked:
        out.append(r["signature"]+" | "+r["when"]+" | "+r["requirements"]+" | executable example: "+r["example"])
    return "\n".join(out)
