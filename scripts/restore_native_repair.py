"""Rehydrate the exact archived native repair candidate, without AI calls."""
import hashlib,json,sys,zipfile
from pathlib import Path
def main(archive,root):
    root.mkdir(parents=True,exist_ok=True)
    target=root/"native";target.mkdir()
    with zipfile.ZipFile(archive) as z:
        def get(suffix):
            hits=[n for n in z.namelist() if n.endswith(suffix)]
            assert len(hits)==1,(suffix,hits)
            return z.read(hits[0])
        result=json.loads(get("/native-proof/result.json"))
        row=result["descriptor"];base="/native-proof/"+row["selected_attempt"]
        model=get(base+"/model.glb");track=json.loads(get(base+"/track.json"))
        labels=json.loads(get("/native-proof/labels-verified-binding.json"))["accepted"]
        assert hashlib.sha256(model).hexdigest()==result["report"]["rest_glb_sha256"]
        assert len(track["phases"])==81
        assert all(r["geom"] in track["meshes"] for r in labels)
        track["labels"]=labels
        (target/"model.glb").write_bytes(model)
        (target/"track.json").write_text(json.dumps(track,separators=(",",":"),allow_nan=False))
        (root/"catalogue.json").write_text(json.dumps([row]))
        (root/"replay-provenance.json").write_text(json.dumps({"archive_sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"model_sha256":hashlib.sha256(model).hexdigest(),"original_result":result,"scope":"Exact archived model and labels; no AI regeneration."},indent=2))
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
