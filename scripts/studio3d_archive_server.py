"""Test-only zero-generation playback of a checksum-verified historical lesson.
The normal app and live inference route are not modified. External socket
connections are blocked after imports; replay is not new AI inference.
"""
import hashlib
import json
import os
import sys
from pathlib import Path
from app import providers, ai
from app import main

path=Path(os.environ["DECLIC_STRUCTURAL_REPLAY"])
raw=path.read_text()
digest=hashlib.sha256(path.read_bytes()).hexdigest()
expected=os.environ["DECLIC_ARCHIVED_LESSON_SHA256"]
if digest!=expected:raise RuntimeError("Archived lesson hash mismatch")
model=os.environ["DECLIC_AUDIT_MODEL"]
# Test-only capability advertisement enables the actual Studio UI without
# an API secret. All lesson requests are served from this exact archived file.
def modes():return {"local":False,"cloud":True,"hybrid":False}
def status():return {"enabled":True,"provider":"archive-replay","model":model}
main.configured_modes=providers.configured_modes=modes
main.ai_status=ai.ai_status=status

async def replay(prompt,validator,budget=3000,**kwargs):
    if kwargs.get("role")!="custom3d":
        print("ZERO_AI_BLOCKED_ROUTE",kwargs.get("role"),flush=True)
        return None
    value=validator(raw)
    print("STRUCTURAL_REPLAY",json.dumps({"provider":"archive-replay","archived_model":model,"lesson_sha256":digest,"new_generation_calls":0}),flush=True)
    return value,"archive-replay",model

async def deny(*args,**kwargs):raise RuntimeError("Provider completion forbidden in zero-AI replay")
providers.route=replay
providers.complete=deny

def guard(event,args):
    if event=="socket.connect":
        address=args[1]
        if isinstance(address,tuple) and address[0] not in ("127.0.0.1","::1"):
            print("ZERO_AI_BLOCKED_NETWORK",flush=True)
            raise PermissionError("External network forbidden in archived replay server")
    if event=="socket.getaddrinfo" and args[0] not in (None,"localhost","127.0.0.1","::1"):
        print("ZERO_AI_BLOCKED_DNS",flush=True)
        raise PermissionError("External DNS forbidden in archived replay server")
sys.addaudithook(guard)
app=main.app
