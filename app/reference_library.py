"""Opt-in curated local reference assets. No client-supplied paths or URLs."""
import json,os,re
from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse

def root():
    configured=os.getenv("DECLIC_REFERENCE_LIBRARY_DIR")
    if not configured:return None
    return Path(configured).resolve()

def catalogue():
    base=root()
    if base is None:return []
    path=base/"catalogue.json"
    if not path.is_file():return []
    rows=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows,list):raise HTTPException(503,"Invalid local reference catalogue")
    return rows

def asset(model_id,kind):
    if not re.fullmatch(r"[a-z0-9_-]{1,64}",model_id):raise HTTPException(404,"Unknown reference model")
    row=next((r for r in catalogue() if r["id"]==model_id),None)
    if row is None:raise HTTPException(404,"Unknown reference model")
    types={"model":("model.glb","model/gltf-binary",32*1024*1024),
           "track":("track.json","application/json",128*1024*1024),
           "license":("LICENSE","text/plain",1024*1024)}
    if kind not in types:raise HTTPException(404,"Unknown reference asset")
    name,media,limit=types[kind]
    base=root();path=(base/model_id/name).resolve()
    if not path.is_relative_to(base) or not path.is_file() or path.stat().st_size>limit:
        raise HTTPException(404,"Reference asset unavailable")
    return FileResponse(path,media_type=media,headers={"Cache-Control":"private, no-store"})
