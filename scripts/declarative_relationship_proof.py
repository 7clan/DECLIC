"""Seeded independent solver experiment. No AI, no drawing templates."""
import json
from pathlib import Path
import numpy as np
from app.declarative_relationships import solve_sequence,solve_relationships

def run():
    rng=np.random.default_rng(20261204)
    residuals=[];baseline=[];failures=[]
    for case in range(24):
        l1,l2=rng.uniform(1.2,2.5,size=2)
        # Feasible separation strictly inside triangle inequality.
        low=abs(l1-l2)+.3;high=l1+l2-.3
        distances=np.linspace(low+.1*(high-low),low+.9*(high-low),81)
        d=distances[0];x=(l1*l1-l2*l2+d*d)/(2*d)
        h=np.sqrt(l1*l1-x*x)
        points={"a":[0.,0.,0.],"b":[float(d),0.,0.],"j":[float(x),float(h),0.]}
        frames=[]
        for d in distances:
            frames.append([{"id":"fixed_a","kind":"fixed","point":"a","value":[0,0,0]},{"id":"fixed_b","kind":"fixed","point":"b","value":[float(d),0,0]},{"id":"left","kind":"distance","a":"a","b":"j","length":float(l1)},{"id":"right","kind":"distance","a":"b","b":"j","length":float(l2)}])
            a=np.zeros(3);b=np.array([d,0.,0.]);v=np.array(points["j"])
            v=a+(v-a)/np.linalg.norm(v-a)*l1
            v=b+(v-b)/np.linalg.norm(v-b)*l2
            baseline.append(float(max(abs(np.linalg.norm(v-a)-l1),abs(np.linalg.norm(v-b)-l2))))
        rows=solve_sequence(points,frames)
        for i,r in enumerate(rows):
            residuals.append(r["max_residual"])
            if not r["satisfied"]:failures.append([case,i,r["max_residual"]])
    impossible=solve_relationships({"a":[0,0,0],"b":[5,0,0],"j":[2.5,1,0]},[{"id":"a0","kind":"fixed","point":"a","value":[0,0,0]},{"id":"b0","kind":"fixed","point":"b","value":[5,0,0]},{"id":"l","kind":"distance","a":"a","b":"j","length":1},{"id":"r","kind":"distance","a":"b","b":"j","length":1}])
    # Generic coincidence and axis constraint, independent of triangle tests.
    simple=solve_relationships({"origin":[0,0,0],"a":[1,2,0],"b":[3,2,1]},[{"id":"fixed","kind":"fixed","point":"origin","value":[0,0,0]},{"id":"axis","kind":"on_axis","point":"a","origin":"origin","axis":[1,0,0]},{"id":"length","kind":"distance","a":"a","b":"origin","length":2},{"id":"join","kind":"coincident","a":"a","b":"b"}])
    report={"seed":20261204,"cases":24,"phases":81,"samples":len(residuals),"simultaneous_success":sum(x<=1e-7 for x in residuals),"sequential_single_pass_success":sum(x<=1e-7 for x in baseline),"max_simultaneous_residual":max(residuals),"max_sequential_residual":max(baseline),"impossible_rejected":not impossible["satisfied"],"impossible_residual":impossible["max_residual"],"coincidence_axis_satisfied":simple["satisfied"],"failures":failures,"limitations":["synthetic feasible 3D point geometry","single-pass baseline is not full DÉCLIC","underdetermined branches use continuation","no AI/PDF interpretation or animation","not scientific certification"]}
    Path("declarative-proof").mkdir(exist_ok=True)
    Path("declarative-proof/results.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    assert not failures and report["impossible_rejected"] and simple["satisfied"]
if __name__=="__main__":run()
