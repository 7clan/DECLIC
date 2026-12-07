"""Evidence-backed memory replay, not automated scientific verification.
Human/assistant visual observations are explicitly identified; every archived
frame identity must match before it can become a retrieved experience.
"""
import json,hashlib,zipfile,sys
from pathlib import Path
from app.research_experience import record_experience,retrieve_experience
root=Path(sys.argv[1]);out=Path("research-memory-proof");out.mkdir(exist_ok=True)
def read(artifact,case):
    with zipfile.ZipFile(root/(str(artifact)+".zip")) as z:
        n=next(n for n in z.namelist() if n.endswith("/"+case+"/frame-040.png"))
        data=z.read(n);return hashlib.sha256(data).hexdigest()
a=read(16066295328,"loft_dense");b=read(16066295328,"loft_smooth")
c=read(16060324638,"pump_inspection");d=read(16062256005,"pump_inspection")
assert [a,b,c,d]==["d97e5de03f1a81cc1cd1952b37af9ddbd7e2121c75646ad34c57efbc07b3a6e3","52072b2f1bc19b2af068ccefb1bf58c44d6745ffd3e905de69c6015f3af05669","fac61b0af379134a547055ba8c9981cfd8ce896cd4be27681a35c34aea1d1354","fd4305e28f3347d65252afc8df5d4892204cbf2938e27ff4053f0bff20428f68"]
records=[]
for r in [
 {"kind":"negative","capability":"parametric geometry surface interpolation","failure_mode":"Dense linear sections have slope discontinuity and visible shading bands","lesson":"Do not equate triangle count with smooth curvature; preserve explicit section correspondences and compare interpolation variants.","before_sha256":a,"after_sha256":b,"source_run":"47832064678"},
 {"kind":"positive","capability":"parametric geometry surface interpolation","failure_mode":"Curved surfaces need continuous slope between explicit cross sections","lesson":"Shape-preserving cubic interpolation retains the explicit sections; review intermediate shape fidelity before adopting.","before_sha256":a,"after_sha256":b,"source_run":"47832064678"},
 {"kind":"negative","capability":"camera inspection visual coverage","failure_mode":"Motion pixel score rewards overlapping disconnected projected components","lesson":"Include every visual mesh owner and assess projection overlap of world-disjoint components, not just motion pixels.","before_sha256":c,"after_sha256":d,"source_run":"47822198661 and 47823289395"},
 {"kind":"positive","capability":"camera inspection visual coverage","failure_mode":"An assembly classified nonphysical still owns rendered meshes","lesson":"Separate presentation participation from scientific classification; preserve normal view and geometry when changing inspection camera.","before_sha256":c,"after_sha256":d,"source_run":"47822198661 and 47823289395"}
]:
    records=record_experience(records,{**r,"verification":"measured_and_reviewed"})
queries=["curved surface interpolation mesh","inspection camera overlapping components","scientific transport equations"]
result={q:retrieve_experience(records,q) for q in queries}
assert len(result[queries[0]]["positive"])==1 and len(result[queries[1]]["negative"])==1
assert not result[queries[2]]["positive"] and not result[queries[2]]["negative"] # Negative control: no unrelated memory injection
(out/"experience-records.json").write_text(json.dumps(records,indent=2))
(out/"retrieval-report.json").write_text(json.dumps({"queries":result,"scope":"Manually reviewed historical evidence, not self-generated VLM feedback or proof of generalization"},indent=2))
