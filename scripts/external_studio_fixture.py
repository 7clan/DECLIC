"""Real source geometry, controlled selection from the archived failed AI trace.
Test-only fixture: no manual mesh drawing, no new AI decision or simulation."""
import sys,json
from pathlib import Path
from app.external_reference import ExternalDiscovery
from app.external_static_lesson import prepare
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
d=ExternalDiscovery()
# The source IDs were actually returned by Gemini's failed experiment 48221114463.
# Reproduce exact selected source, independent of quota; not production routing.
ids=["atlas:FMA7088","atlas:FMA7166","atlas:FMA7165","atlas:FMA73704","atlas:FMA73703"]
for q in ("human heart anatomy cross section","heart","atrium","ventricle","cardiac valve"):
    d.search(q,"atlas")
# Recover exact catalog records if top-16 ranking differs for a test query.
from app.external_reference import ATLAS_SOURCE,ATLAS_LICENSE,ATLAS_CREDIT
for rows in d.atlas.values():
    if len(rows)!=1:continue
    row=rows[0];cid=row["concept id"];mid="atlas:"+cid
    if mid in ids:
        d.seen[mid]={"id":mid,"source":"BodyParts3D","name":row["en"],"format":"obj","kind":"static","license":ATLAS_LICENSE,"attribution":ATLAS_CREDIT,"source_url":ATLAS_SOURCE,"concept_id":cid}
assert set(ids)<=set(d.seen)
candidate=d.inspect(ids);inv=d.load(candidate["id"],out/"asset")
prepare(out/"asset",out/"motion",out/"library")
receipt=inv["retrieval"]
(out/"library"/"focused"/"LICENSE").write_text("\n".join(r["attribution"]+" "+r["license"] for r in receipt["components"]),encoding="utf-8")
print(json.dumps({"source":receipt["source"],"components":receipt["components"],"scope":"Archived AI source choice, freshly downloaded and exported. No live AI or motion."},indent=2))
