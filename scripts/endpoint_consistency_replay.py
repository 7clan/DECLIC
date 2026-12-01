"""Replay endpoint consistency against an archived live artifact (no AI calls)."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from app.endpoint_consistency import endpoint_audit,dynamic_audit,compare_residuals

def replay(path):
    out={"archive_sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"variants":{}}
    with ZipFile(path) as z:
        load=lambda name:json.loads(z.read(name))
        data={name:load(name+"-physics-final.json") for name in ("original","refined")}
        samples={name:load(name+"/behavior-frames.json") for name in data}
        for name,b in data.items():
            out["variants"][name]=endpoint_audit(b,load(name+"-rest-frames.json"))
            out["variants"][name]["sampled"]=dynamic_audit(b,samples[name])
        out["comparison"]=compare_residuals(data["original"],data["refined"],samples["original"],samples["refined"])
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    print(json.dumps(replay(parser.parse_args().archive),indent=2,ensure_ascii=False))
