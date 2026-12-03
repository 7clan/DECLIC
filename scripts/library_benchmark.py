"""Analytic reference problems, not subject animation templates."""
import json,time,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.scientific_library import evaluate,CATALOG,CATALOG_PATH,search
def law(id,cap,params,duration=2):
    return {"id":id,"capability":cap,"inputs":{k:{"value":v,"provenance":"illustrative","evidence":"analytic fixture"} for k,v in params.items()},"duration_seconds":duration}
cases=[
("electrical",law("v","first_order_relaxation",{"initial":0,"equilibrium":5,"tau_seconds":2}),"v",5*(1-math.exp(-1))),
("thermal",law("T","first_order_relaxation",{"initial":80,"equilibrium":20,"tau_seconds":10}),"T",20+60*math.exp(-.2)),
("biology",law("pop","logistic",{"initial":10,"capacity":100,"rate":1}),"pop",100/(1+9*math.exp(-2))),
("mechanics",law("pos","constant_acceleration",{"initial":0,"velocity":2,"acceleration":3}),"pos",10),
("optics",law("ray","snell",{"n1":1,"n2":1.5,"angle":math.pi/6}),"ray",math.asin(1/3)),
("chemistry",{"id":"reaction","capability":"coupled_ode","operation":{"states":["a","b"],"initial":[1,0],"rhs":["-a","a"],"duration_seconds":2}},"reaction_a",math.exp(-2))]
results=[]
for domain,call,key,expected in cases:
    start=time.perf_counter();w=evaluate({"calls":[call]});elapsed=time.perf_counter()-start
    actual=w["tracks"].get(key,[None])[-1]
    error=abs(actual-expected) if actual is not None else None
    results.append({"domain":domain,"capability":call["capability"],"seconds":elapsed,"expected":expected,"actual":actual,"abs_error":error,"pass":error is not None and error<1e-6,"workspace":w})
report={"catalog_count":len(CATALOG),"catalog_bytes":CATALOG_PATH.stat().st_size,"cases":results,"scientific_certification":False,"scope":"offline analytical checks, no live AI or visual proof"}
Path("library-benchmark.json").write_text(json.dumps(report,indent=2,allow_nan=False))
print(json.dumps({k:v for k,v in report.items() if k!="cases"}));print([(r["domain"],r["pass"],r["abs_error"],r["seconds"]) for r in results])
if not all(r["pass"] for r in results):raise SystemExit(1)
