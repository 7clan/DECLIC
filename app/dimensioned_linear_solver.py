"""Bounded linear solver with explicit dimensional signatures and evidence.
A dimensionally valid model is not necessarily a correct physical model.
No guessed coefficients, no least-squares substitution for unresolved systems.
"""
import math
def solve_linear(raw):
    import numpy as np
    if set(raw)!={"variables","equations"}:raise ValueError("Linear system contract")
    variables=raw["variables"];equations=raw["equations"]
    if not 1<=len(variables)<=64 or not 1<=len(equations)<=128:raise ValueError("System budget")
    def dims(v):
        if not isinstance(v,list) or len(v)!=7 or any(type(i) is not int or abs(i)>12 for i in v):raise ValueError("Seven SI base dimensions required")
        return tuple(v)
    def number(v):
        if type(v) not in (int,float) or not math.isfinite(v):raise ValueError("Finite SI value required")
        return float(v)
    ids=[v["id"] for v in variables]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate variable")
    dimensions={v["id"]:dims(v["dimension"]) for v in variables}
    matrix=[];rhs=[];receipts=[]
    for row in equations:
        dim=dims(row["dimension"])
        if not isinstance(row.get("evidence"),str) or not row["evidence"].strip():raise ValueError("Equation evidence required")
        coeffs=row["terms"];seen=set();a=[0.]*len(ids)
        for c in coeffs:
            k=c["variable"]
            if k not in dimensions or k in seen:raise ValueError("Unknown/duplicate coefficient variable")
            cd=dims(c["dimension"])
            if tuple(x+y for x,y in zip(cd,dimensions[k]))!=dim:raise ValueError("Dimensionally incompatible term")
            a[ids.index(k)]=number(c["coefficient_si"]);seen.add(k)
        b=number(row["rhs_si"])
        if not any(a):raise ValueError("Empty coefficient row")
        matrix.append(a);rhs.append(b);receipts.append({"id":row["id"],"evidence":row["evidence"],"dimension":dim})
    A=np.array(matrix,float);b=np.array(rhs,float)
    scale=np.linalg.norm(A,axis=1)
    if not np.isfinite(scale).all() or np.any(scale==0):raise ValueError("Invalid row scale")
    Ar=A/scale[:,None];br=b/scale
    col=np.linalg.norm(Ar,axis=0)
    if np.any(col==0):raise ValueError("Unconstrained variable")
    An=Ar/col[None,:]
    x,resid,rank,sv=np.linalg.lstsq(An,br,rcond=None)
    if rank!=len(ids):raise ValueError("Underdetermined or singular system")
    x=x/col
    if not np.isfinite(x).all():raise ValueError("Nonfinite solution")
    err=A@x-b
    z=x*col
    normalized_err=An@z-br
    roundoff=64*np.finfo(float).eps*max(float(np.max(np.abs(z))),float(np.max(np.abs(br))),np.finfo(float).tiny)
    tol=1e-9*(np.abs(An)@np.abs(z)+np.abs(br))+roundoff
    if not np.isfinite(normalized_err).all() or np.any(np.abs(normalized_err)>tol):raise ValueError("Inconsistent linear system")
    condition=float(sv[0]/sv[-1])
    if not math.isfinite(condition) or condition>1e10:raise ValueError("Ill-conditioned normalized system")
    return {"values_si":dict(zip(ids,x.tolist())),"rank":int(rank),"condition_estimate":condition,"equation_receipts":[{**r,"residual_si":float(e)} for r,e in zip(receipts,err)],"scientific_certification":False}


def solve_phase_series(system,load_factors):
    """Prescribed load schedule, not time integration or automatic source inference."""
    import copy
    if not isinstance(load_factors,list) or len(load_factors)!=81 or any(type(f) not in (int,float) or not math.isfinite(f) for f in load_factors):raise ValueError("Exactly 81 finite load factors required")
    phases=[]
    for i,f in enumerate(load_factors):
        data=copy.deepcopy(system)
        for row in data["equations"]:row["rhs_si"]*=f
        r=solve_linear(data)
        phases.append({"phase":i/80,"load_factor":f,**r})
    return {"phases":phases,"scientific_certification":False,"note":"Quasi-static linear response to explicit load factors; not inertial dynamics"}


def solve_independent_load_series(system,loads):
    """Explicit per-equation RHS schedules in SI units. Unlisted equations
    retain their original right hand sides, including boundary conditions.
    Quasi-static, not a time-dependent differential equation solver."""
    import copy
    ids=[r["id"] for r in system["equations"]]
    if len(ids)!=len(set(ids)) or not isinstance(loads,dict) or not set(loads)<=set(ids):raise ValueError("Ambiguous or unknown equation ID")
    for values in loads.values():
        if not isinstance(values,list) or len(values)!=81 or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError("Each load requires 81 finite SI values")
    phases=[]
    for i in range(81):
        data=copy.deepcopy(system)
        for r in data["equations"]:
            if r["id"] in loads:r["rhs_si"]=loads[r["id"]][i]
        phases.append({"phase":i/80,"rhs_si":{r["id"]:r["rhs_si"] for r in data["equations"]},**solve_linear(data)})
    return {"phases":phases,"scientific_certification":False,"note":"Prescribed independent quasi-static loads; unscheduled conditions held constant"}


def integrate_linear_state(raw,forcing=None,nonlinear_terms=None,method="rk4"):
    """Bounded SI first-order system dx/dt=A*x+b with explicit initial states.
    RK4 step refinement estimates numerical error, not scientific validity."""
    import numpy as np
    if set(raw)!={"states","rates","duration_seconds","substeps_per_phase"}:raise ValueError("Dynamic system contract")
    states=raw["states"];rates=raw["rates"];duration=raw["duration_seconds"];sub=raw["substeps_per_phase"]
    def finite(v):return type(v) in (int,float) and math.isfinite(v)
    def dim(v):
        if not isinstance(v,list) or len(v)!=7 or any(type(i) is not int or abs(i)>12 for i in v):raise ValueError("Seven SI base dimensions required")
        return tuple(v)
    if not 1<=len(states)<=32 or len(rates)!=len(states) or not finite(duration) or duration<=0 or type(sub) is not int or not 1<=sub<=32:raise ValueError("Dynamic integration budget")
    ids=[r["id"] for r in states]
    if len(set(ids))!=len(ids) or any(not isinstance(k,str) or not k for k in ids):raise ValueError("Invalid state identities")
    ds={r["id"]:dim(r["dimension"]) for r in states}
    x0=np.array([r["initial_si"] for r in states],float)
    if not all(finite(r["initial_si"]) for r in states):raise ValueError("Finite initial condition required")
    # Dimension convention: length, mass, time, current, temperature,
    # amount, luminous intensity. Derivative subtracts one time power.
    A=np.zeros((len(ids),len(ids)));b=np.zeros(len(ids));seen=set()
    for r in rates:
        k=r["state"]
        if k not in ds or k in seen or not isinstance(r.get("evidence"),str) or not r["evidence"].strip():raise ValueError("One source-supported rate per state")
        seen.add(k);i=ids.index(k);wanted=tuple(v-(j==2) for j,v in enumerate(ds[k]))
        if dim(r["constant_dimension"])!=wanted or not finite(r["constant_si"]):raise ValueError("Invalid rate constant dimension")
        b[i]=r["constant_si"];terms=set()
        for term in r["terms"]:
            v=term["state"]
            if v not in ds or v in terms or not finite(term["coefficient_si"]):raise ValueError("Invalid state coupling")
            terms.add(v);cd=dim(term["dimension"])
            if tuple(x+y for x,y in zip(cd,ds[v]))!=wanted:raise ValueError("Dimensionally incompatible rate term")
            A[i,ids.index(v)]=term["coefficient_si"]
    # Per-state additive derivative schedules at the same 81 physical times.
    extra=np.zeros((81,len(ids)))
    if forcing is not None:
        if not isinstance(forcing,dict) or not set(forcing)<=set(ids):raise ValueError("Unknown forcing state")
        for k,row in forcing.items():
            wanted=tuple(v-(j==2) for j,v in enumerate(ds[k]))
            if dim(row["dimension"])!=wanted or not isinstance(row.get("evidence"),str) or not row["evidence"].strip():raise ValueError("Invalid forcing dimension or evidence")
            values=row["values_si"]
            if not isinstance(values,list) or len(values)!=81 or not all(finite(v) for v in values):raise ValueError("Forcing requires 81 finite rate values")
            extra[:,ids.index(k)]=values
    # Explicit bounded monomials: coefficient times products of state powers.
    # No expression execution and no inferred coefficients.
    polynomial=[]
    if nonlinear_terms is not None:
        if not isinstance(nonlinear_terms,list) or len(nonlinear_terms)>64:raise ValueError("Polynomial coupling budget")
        seen_terms=set()
        for row in nonlinear_terms:
            k=row["state"];powers=row["powers"];c=row["coefficient_si"]
            if k not in ds or not isinstance(powers,dict) or not powers or not set(powers)<=set(ids) or any(type(p) is not int or not 1<=p<=4 for p in powers.values()) or not 2<=sum(powers.values())<=4 or not finite(c) or not str(row.get("evidence","")).strip():raise ValueError("Invalid polynomial coupling")
            wanted=tuple(v-(j==2) for j,v in enumerate(ds[k]))
            cd=dim(row["dimension"])
            actual=tuple(cd[j]+sum(ds[v][j]*p for v,p in powers.items()) for j in range(7))
            if actual!=wanted:raise ValueError("Dimensionally incompatible polynomial coupling")
            key=(k,tuple(sorted(powers.items())))
            if key in seen_terms:raise ValueError("Duplicate polynomial coupling")
            seen_terms.add(key);polynomial.append((ids.index(k),c,[(ids.index(v),p) for v,p in powers.items()]))
    if method not in ("rk4","implicit_euler_linear"):raise ValueError("Unsupported integration method")
    if method=="implicit_euler_linear" and polynomial:raise ValueError("Implicit linear method requires a linear model")
    def run(n):
        x=x0.copy();out=[x.tolist()];h=duration/(80*n)
        if method=="implicit_euler_linear":
            matrix=np.eye(len(ids))-h*A
            if not np.isfinite(matrix).all() or np.linalg.cond(matrix)>1e12:raise ValueError("Ill-conditioned implicit step")
        def f(v,i,t):
            out=A@v+b+(1-t)*extra[i]+t*extra[i+1]
            for k,c,powers in polynomial:
                out[k]+=c*math.prod(float(v[j])**p for j,p in powers)
            return out
        for i in range(80):
            for j in range(n):
                if method=="implicit_euler_linear":
                    t=(j+1)/n
                    x=np.linalg.solve(matrix,x+h*(b+(1-t)*extra[i]+t*extra[i+1]))
                else:
                    k1=f(x,i,j/n);k2=f(x+h*k1/2,i,(j+.5)/n);k3=f(x+h*k2/2,i,(j+.5)/n);k4=f(x+h*k3,i,(j+1)/n)
                    x=x+h*(k1+2*k2+2*k3+k4)/6
                if not np.isfinite(x).all() or np.max(np.abs(x))>1e100:raise ValueError("Unstable numerical integration")
            out.append(x.tolist())
        return np.array(out)
    coarse=run(sub);fine=run(sub*2);finer=run(sub*4)
    diff=np.max(np.abs(coarse-fine),axis=0)
    scale=np.maximum(np.max(np.abs(fine),axis=0),1e-12)
    fine_diff=np.max(np.abs(fine-finer),axis=0)
    convergence={k:{"coarse_to_fine_si":float(d),"fine_to_finer_si":float(e),"observed_error_ratio":float(d/e) if e>1e-14*max(v,1e-12) else None,"status":"decreasing_difference" if e<d else "near_roundoff_or_not_decreasing"} for k,d,e,v in zip(ids,diff,fine_diff,scale)}
    return {"state_dimensions":{r["id"]:r["dimension"] for r in raw["states"]},"duration_seconds":duration,"phases":[{"phase":i/80,"time_seconds":duration*i/80,"values_si":dict(zip(ids,row))} for i,row in enumerate(fine.tolist())],"three_resolution_convergence":convergence,"step_refinement_max_difference_si":dict(zip(ids,diff.tolist())),"step_refinement_relative_difference":dict(zip(ids,(diff/scale).tolist())),"scientific_certification":False,"forcing_schedule_supplied":forcing is not None,"polynomial_coupling_count":len(polynomial),"integration_method":method,"note":"Explicit linear or bounded polynomial ODE with optional rate forcing; three-resolution refinement is not scientific certification"}


def audit_linear_conservation(system,result,invariants):
    """Test explicitly declared linear conserved totals on the solved states.
    Each coefficient is dimensionless; all summed states must have equal SI
    dimensions. A numerical match does not establish a source law."""
    import numpy as np
    if len(invariants)>32 or len(result.get("phases",[]))!=81:raise ValueError("Conservation audit budget")
    dims={r["id"]:r["dimension"] for r in system["states"]}
    rows=[]
    for inv in invariants:
        weights=inv["weights"];tol=inv["absolute_tolerance_si"]
        if not weights or not set(weights)<=set(dims) or any(type(v) not in (int,float) or not math.isfinite(v) for v in weights.values()) or not any(weights.values()) or type(tol) not in (int,float) or not math.isfinite(tol) or tol<=0 or not str(inv.get("evidence","")).strip():raise ValueError("Invalid explicit conservation law")
        if len({tuple(dims[k]) for k in weights})!=1:raise ValueError("Cannot sum unlike physical dimensions")
        totals=[sum(w*p["values_si"][k] for k,w in weights.items()) for p in result["phases"]]
        if not all(math.isfinite(v) for v in totals):raise ValueError("Nonfinite conserved total")
        err=max(abs(v-totals[0]) for v in totals)
        rows.append({"id":inv["id"],"initial_total_si":totals[0],"final_total_si":totals[-1],"max_drift_si":err,"status":"matches_declared_constant_total" if err<=tol else "conservation_mismatch","observations":len(totals)})
    return {"rows":rows,"scientific_certification":False}


def audit_conservation_equations(system,invariants,tolerance=1e-10):
    """Test w^T A=0 and w^T b=0 for explicitly declared linear equations.
    Use the existing dimension-checked integrator before algebraic inspection.
    Conservation of a particular trajectory can occur by coincidence."""
    import numpy as np
    integrate_linear_state(system)
    if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Positive tolerance")
    ids=[r["id"] for r in system["states"]];dims={r["id"]:r["dimension"] for r in system["states"]}
    A=np.zeros((len(ids),len(ids)));b=np.zeros(len(ids))
    for r in system["rates"]:
        i=ids.index(r["state"]);b[i]=r["constant_si"]
        for term in r["terms"]:A[i,ids.index(term["state"])]=term["coefficient_si"]
    rows=[]
    for inv in invariants:
        weights=inv["weights"]
        if not weights or not set(weights)<=set(ids) or len({tuple(dims[k]) for k in weights})!=1:raise ValueError("Incompatible conserved state dimensions")
        w=np.array([weights.get(k,0) for k in ids],float)
        if not np.isfinite(w).all() or not np.any(w):raise ValueError("Invalid weights")
        residual=w@A;constant=float(w@b)
        scale=np.maximum(np.abs(w)@np.abs(A),1e-30)
        constant_scale=max(float(np.abs(w)@np.abs(b)),1e-30)
        holds=bool(np.all(np.abs(residual)<=tolerance*scale) and abs(constant)<=tolerance*constant_scale)
        rows.append({"id":inv["id"],"rate_coefficients":dict(zip(ids,residual.tolist())),"constant_rate":constant,"status":"algebraic_invariant" if holds else "not_an_invariant_of_declared_equations"})
    return {"rows":rows,"scope":"explicit linear equations only; physical applicability not verified"}


def integrate_to_tolerance(system,tolerances,forcing=None,nonlinear_terms=None,method="rk4"):
    """Use explicitly declared SI tolerances; unresolved results never replace motion tracks."""
    import copy
    ids={r["id"] for r in system["states"]}
    if not isinstance(tolerances,dict) or set(tolerances)!=ids or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in tolerances.values()):raise ValueError("One positive absolute SI tolerance per state")
    d=copy.deepcopy(system);attempts=[]
    for n in (1,2,4,8,16,32):
        d["substeps_per_phase"]=n
        try:r=integrate_linear_state(d,forcing,nonlinear_terms,method)
        except ValueError as e:
            if str(e)!="Unstable numerical integration":raise
            attempts.append({"substeps_per_phase":n,"status":"unstable"});continue
        errors=r["step_refinement_max_difference_si"]
        attempts.append({"substeps_per_phase":n,"refinement_differences_si":errors})
        if all(errors[k]<=tolerances[k] for k in ids):
            return {"status":"sampled_refinement_within_tolerance","solution":r,"attempts":attempts,"scope":"Estimated refinement differences, not rigorous solution error or physical validation"}
    return {"status":"refinement_budget_exhausted","solution":None,"attempts":attempts}


def sampled_threshold_events(solution,events):
    """Detect bracketed crossings, including exact sample hits, without claiming substep accuracy."""
    rows=solution.get("phases",[])
    if len(rows)!=81 or not 1<=len(events)<=32:raise ValueError("Threshold event budget")
    times=[p["time_seconds"] for p in rows]
    if any(type(t) not in (int,float) or not math.isfinite(t) for t in times) or any(b<=a for a,b in zip(times,times[1:])):raise ValueError("Ordered physical time required")
    out=[];seen=set()
    for event in events:
        k=event["id"];state=event["state"];value=event["threshold_si"];direction=event["direction"]
        if k in seen or direction not in ("rising","falling","both") or type(value) not in (int,float) or not math.isfinite(value) or not str(event.get("evidence","")).strip():raise ValueError("Explicit threshold event required")
        seen.add(k);v=[p["values_si"][state]-value for p in rows]
        if not all(math.isfinite(x) for x in v):raise ValueError("Nonfinite threshold sample")
        hits=[]
        for i,(a,b) in enumerate(zip(v,v[1:])):
            rising=a<0<=b;falling=a>0>=b
            if not ((rising and direction in ("rising","both")) or (falling and direction in ("falling","both"))):continue
            fraction=-a/(b-a)
            hits.append({"direction":"rising" if rising else "falling","bracket_sample_indices":[i,i+1],"estimated_time_seconds":times[i]+fraction*(times[i+1]-times[i]),"time_bracket_seconds":[times[i],times[i+1]]})
        out.append({"id":k,"hits":hits,"initial_at_threshold":v[0]==0,"scope":"Sampled brackets and linear interpolation; grazing or multiple crossings between samples may be missed"})
    return {"events":out,"scientific_certification":False}


def audit_polynomial_conservation(system,nonlinear_terms,invariants,tolerance=1e-10):
    """Check linear conserved totals against each explicit polynomial coefficient.
    Numerical coefficient cancellation is not an inferred physical law."""
    integrate_linear_state(system,nonlinear_terms=nonlinear_terms)
    if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Positive tolerance")
    dims={r["id"]:r["dimension"] for r in system["states"]}
    rows=[]
    for inv in invariants:
        w=inv["weights"]
        if not w or not set(w)<=set(dims) or len({tuple(dims[k]) for k in w})!=1 or any(type(x) not in (int,float) or not math.isfinite(x) for x in w.values()) or not any(w.values()):raise ValueError("Compatible explicit invariant weights")
        buckets={}
        def add(key,x):buckets.setdefault(key,[]).append(x)
        for r in system["rates"]:
            weight=w.get(r["state"],0.)
            add((),weight*r["constant_si"])
            for t in r["terms"]:add(((t["state"],1),),weight*t["coefficient_si"])
        for r in nonlinear_terms:add(tuple(sorted(r["powers"].items())),w.get(r["state"],0.)*r["coefficient_si"])
        coefficients=[{"powers":dict(k),"residual":math.fsum(v),"scale":math.fsum(abs(x) for x in v)} for k,v in buckets.items()]
        holds=all(abs(c["residual"])<=tolerance*max(c["scale"],1e-30) for c in coefficients)
        rows.append({"id":inv["id"],"status":"algebraic_invariant" if holds else "not_an_invariant_of_declared_equations","coefficients":coefficients})
    return {"rows":rows,"scope":"Explicit unforced polynomial model only; no inferred law","scientific_certification":False}


def audit_state_domains(solution,domains):
    """Observe all 81 samples against explicitly declared physical domains."""
    rows=solution.get("phases",[])
    if len(rows)!=81 or not 1<=len(domains)<=32:raise ValueError("State domain audit budget")
    out=[]
    for d in domains:
        k=d["state"];lo,hi=d["bounds_si"];tol=d["tolerance_si"]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (lo,hi,tol)) or lo>hi or tol<0 or not str(d.get("evidence","")).strip():raise ValueError("Explicit finite state domain")
        vals=[r["values_si"][k] for r in rows]
        if not all(math.isfinite(x) for x in vals):raise ValueError("Nonfinite state sample")
        err=[max(lo-v,0,v-hi) for v in vals]
        out.append({"state":k,"minimum_si":min(vals),"maximum_si":max(vals),"maximum_domain_violation_si":max(err),"violating_phases":[i for i,e in enumerate(err) if e>tol],"status":"domain_matches_samples" if max(err)<=tol else "domain_violated"})
    return {"rows":out,"scope":"Sampled state domain only; no clipping or physical-law inference","scientific_certification":False}


def audit_sampled_rate_balance(solution,state,rate_samples,tolerance_si):
    """Compare sampled state increments against trapezoidal integration of explicitly supplied rates.
    Reports discretization residual, not an exact differential equation proof."""
    rows=solution.get("phases",[])
    if len(rows)!=81 or len(rate_samples)!=81 or type(tolerance_si) not in (int,float) or not math.isfinite(tolerance_si) or tolerance_si<0:raise ValueError("Rate balance contract")
    t=[r["time_seconds"] for r in rows];v=[r["values_si"][state] for r in rows]
    if not all(type(x) in (float,int) and math.isfinite(x) for x in [*t,*v,*rate_samples]) or any(b<=a for a,b in zip(t,t[1:])):raise ValueError("Finite ordered sampled trajectory")
    e=[abs(v[i+1]-v[i]-(t[i+1]-t[i])*(rate_samples[i]+rate_samples[i+1])/2) for i in range(80)]
    return {"max_increment_residual_si":max(e),"violating_intervals":[i for i,x in enumerate(e) if x>tolerance_si],"status":"sampled_rate_balance_matches" if max(e)<=tolerance_si else "sampled_rate_balance_mismatch","scope":"Trapezoidal sampled residual includes quadrature error"}


def sampled_cycle_closure(solution,states):
    """Verify only explicitly periodic state variables, not all end states."""
    rows=solution.get("phases",[])
    if len(rows)!=81 or not isinstance(states,list) or not 1<=len(states)<=32:raise ValueError("Explicit periodic state contract")
    results=[]
    for s in states:
        k=s["state"];tol=s["tolerance_si"]
        if type(tol) not in (int,float) or not math.isfinite(tol) or tol<0 or not str(s.get("evidence","")).strip():raise ValueError("Periodic state evidence and tolerance required")
        a,b=rows[0]["values_si"][k],rows[-1]["values_si"][k]
        if not all(type(v) in (float,int) and math.isfinite(v) for v in (a,b)):raise ValueError("Finite sampled state")
        e=abs(a-b)
        results.append({"state":k,"endpoint_error_si":e,"status":"sampled_endpoints_close" if e<=tol else "cycle_not_closed"})
    return {"rows":results,"scope":"Declared periodic state endpoints only; not proof of a steady-state cycle"}


def audit_phase_time_alignment(solution,duration_seconds):
    """Check physical time against normalized lesson phase; never assume a video
    duration is the modeled scientific duration."""
    rows=solution.get("phases",[])
    if len(rows)!=81 or type(duration_seconds) not in (float,int) or not math.isfinite(duration_seconds) or duration_seconds<=0:raise ValueError("Explicit positive physical duration and 81 samples required")
    errors=[]
    for i,r in enumerate(rows):
        t=r["time_seconds"]
        if type(t) not in (float,int) or not math.isfinite(t):raise ValueError("Finite time required")
        errors.append(abs(t-duration_seconds*i/80))
    tol=max(1e-12,1e-10*duration_seconds)
    return {"max_time_error_seconds":max(errors),"violating_phases":[i for i,e in enumerate(errors) if e>tol],"status":"aligned" if max(errors)<=tol else "physical_time_mismatch","scope":"Declared time alignment, not proof of scientific timing"}
