"""Test-only diverse native loader benchmark, with no AI source selection."""
import json,os,sys,subprocess
from pathlib import Path
from app.package_model_discovery import registry_rows
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
names=["ms_human_700","flybody","bitcraze_crazyflie_2","iit_softfoot","dynamixel_2r","aloha","shadow_hand"]
rows=list(registry_rows());reports=[]
for name in names:
    candidates=[r for r in rows if r["model"]==name]
    if not candidates:
        reports.append({"model":name,"status":"missing_registry"});continue
    selected=next((r for r in candidates if r["entry_kind"]=="scene"),candidates[0])
    target=out/name;target.mkdir(exist_ok=True)
    result=subprocess.run([sys.executable,"scripts/package_model_load.py",str(target),selected["id"]],capture_output=True,text=True,timeout=240)
    (target/"loader.log").write_text(result.stdout+"\n"+result.stderr)
    record={"model":name,"entry":selected["id"],"status":"loaded" if result.returncode==0 else "failed","exit_code":result.returncode}
    if result.returncode==0:
        inv=json.loads((target/"inventory.json").read_text())
        receipt=json.loads((target/"asset-resolution.json").read_text())
        record.update(bodies=len(inv["bodies"]),joints=len(inv["joints"]),actuators=len(inv["actuators"]),normalized=receipt["normalized"],rewrites=len(receipt["rewrites"]))
    else:record["error"]=result.stderr.splitlines()[-1][:500] if result.stderr else "no stderr"
    reports.append(record);print("Native loader result:",json.dumps(record),flush=True)
    (out/"loader-report.json").write_text(json.dumps(reports,indent=2))
assert all(r["status"]=="loaded" for r in reports),reports
