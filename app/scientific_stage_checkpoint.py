"""Content-addressed stage receipts; offline prototype, not live cache yet.
An unvalidated or mismatched result must never be resumed.
"""
import json,hashlib,os,tempfile
from pathlib import Path
def identity_digest(identity):
    required={"source_sha256","source_context_sha256","model","compiler_sha256","stage","input_sha256","schema_sha256"}
    if set(identity)!=required or any(not isinstance(v,str) or not v for v in identity.values()):raise ValueError("Incomplete stage identity")
    return hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def save_stage(directory,identity,validated_output):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    key=identity_digest(identity)
    raw=json.dumps(validated_output,sort_keys=True,separators=(",",":"),allow_nan=False)
    receipt={"identity":identity,"output_sha256":hashlib.sha256(raw.encode()).hexdigest(),"output":validated_output}
    fd,path=tempfile.mkstemp(dir=directory,prefix=".stage-")
    try:
        with os.fdopen(fd,"w") as f:json.dump(receipt,f,allow_nan=False)
        os.replace(path,directory/(key+".json"))
    finally:
        if os.path.exists(path):os.unlink(path)
    return key
def load_stage(directory,identity,validator):
    path=Path(directory)/(identity_digest(identity)+".json")
    if not path.exists():return None
    row=json.loads(path.read_text())
    if row["identity"]!=identity:raise ValueError("Mismatched checkpoint identity")
    raw=json.dumps(row["output"],sort_keys=True,separators=(",",":"),allow_nan=False)
    if hashlib.sha256(raw.encode()).hexdigest()!=row["output_sha256"]:raise ValueError("Corrupted checkpoint")
    return validator(row["output"])
