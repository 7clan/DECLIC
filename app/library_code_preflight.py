"""Compile-only checks for procedural builders; never execute AI JavaScript."""
import json,shutil,subprocess

def syntax_check(body):
    node=shutil.which("node")
    if not node:return {"status":"unavailable","reason":"Node.js parser not installed"}
    if not isinstance(body,str) or len(body)>24000:
        return {"status":"invalid","reason":"Builder exceeds runtime size contract"}
    # The isolated browser accepts either a function expression or a builder
    # body. A function wrapper allows both without evaluating either.
    source="function __declic_builder(THREE,scene,api){\n"+body+"\n}\n"
    try:
        result=subprocess.run([node,"--check"],input=source,text=True,capture_output=True,timeout=5,check=False)
    except (OSError,subprocess.TimeoutExpired):
        return {"status":"unavailable","reason":"Compile-only parser unavailable"}
    if result.returncode==0:return {"status":"parsed","scientific_certification":False}
    return {"status":"invalid","diagnostic":result.stderr[:2400],"scientific_certification":False}

def parse_repair(raw):
    if not isinstance(raw,str) or len(raw)>180000:raise ValueError("Invalid repair response")
    d=json.loads(raw)
    code=d.get("world_code") if isinstance(d,dict) else None
    if not isinstance(code,str) or not code.strip() or len(code)>24000:raise ValueError("Missing bounded builder")
    return code
