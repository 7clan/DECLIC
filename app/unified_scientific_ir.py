"""Bounded independent equation front-end. Raw source is never executed.

Unsupported mathematics is recorded, not silently converted to a successful
solution. Only explicit measured bindings can assign scene-length parameters.
"""
import ast
import math
import re
from dataclasses import dataclass
import sympy as sp
from .unified_scientific import symbolic, dimension

SCENE={"scene_length":{"scene_length":1},"scene_length_squared":{"scene_length":2},
       "normalized":{},"normalized_progress":{},"dimensionless":{},
       "deg":{},"degree":{},"degrees":{}}
def units(name):
    name={"seconds":"s","amperes":"A","coulombs":"C","ratio":"1","rad_per_s":"Hz"}.get(name,name)
    if name=="C":return {**dimension("A"),**dimension("s")}
    if name in ("W/mK","W/m^2","K/W"):
        from .unified_scientific import combine
        if name=="W/mK":return combine(combine(dimension("W"),dimension("m"),-1),dimension("K"),-1)
        if name=="W/m^2":return combine(dimension("W"),{k:2*v for k,v in dimension("m").items()},-1)
        return combine(dimension("K"),dimension("W"),-1)
    if name in SCENE:return SCENE[name]
    if name=="m^2":return {k:2*v for k,v in dimension("m").items()}
    if name=="m/s":
        out=dict(dimension("m"))
        for k,v in dimension("s").items():out[k]=out.get(k,0)-v
        return out
    return dimension(name)

def normalize_conditional(expr):
    # Single top-level C-style ternary; nested Python conditionals also work.
    # No rewriting arbitrary identifiers or inferred semantics.
    if "?" not in expr:return expr
    if expr.count("?")!=1 or expr.count(":")!=1:raise ValueError("Unsupported ternary nesting")
    cond,tail=expr.split("?");a,b=tail.split(":")
    return f"({a.strip()}) if ({cond.strip()}) else ({b.strip()})"

def lower(expr,sy,ds):
    if not isinstance(expr,str) or len(expr)>512:raise ValueError("Expression size")
    tree=ast.parse(normalize_conditional(expr),mode="eval")
    if sum(1 for _ in ast.walk(tree))>96:raise ValueError("Expression complexity")
    def scalar(n):
        if isinstance(n,ast.IfExp):
            a,da=scalar(n.body);b,db=scalar(n.orelse)
            if da!=db and not (a==0 or b==0):raise ValueError("Piecewise branch dimension mismatch")
            return sp.Piecewise((a,predicate(n.test)),(b,True)),db if a==0 else da
        # For non-conditional arithmetic reuse the secure, bounded scalar
        # lowering. No sympify/parse_expr on untrusted source.
        return symbolic(ast.unparse(n),sy,ds)
    def predicate(n):
        if isinstance(n,ast.BoolOp):
            fn=sp.And if isinstance(n.op,ast.And) else sp.Or
            return fn(*(predicate(v) for v in n.values))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.Not):return sp.Not(predicate(n.operand))
        if isinstance(n,ast.Compare):
            ops={ast.Lt:sp.Lt,ast.LtE:sp.Le,ast.Gt:sp.Gt,ast.GtE:sp.Ge,ast.Eq:sp.Eq,ast.NotEq:sp.Ne}
            out=[]
            for a,b,op in zip([n.left]+n.comparators,n.comparators,n.ops):
                x,dx=scalar(a);y,dy=scalar(b)
                if dx!=dy and x!=0 and y!=0:raise ValueError("Comparison dimension mismatch")
                out.append(ops[type(op)](x,y))
            return sp.And(*out)
        raise ValueError("Unsupported condition")
    return scalar(tree.body)

def evaluate(expr,inputs,vals,dims):
    sy={k:sp.Dummy(k,real=True) for k in inputs}
    obj,dim=lower(expr,sy,{k:dims[k] for k in inputs})
    value=float(obj.subs({sy[k]:vals[k] for k in inputs}))
    if not math.isfinite(value):raise ValueError("Nonfinite symbolic result")
    return value,dim

def free_names(expr):
    tree=ast.parse(normalize_conditional(expr),mode="eval")
    calls={n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
    return {n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}-calls-{"pi","e"}

@dataclass(frozen=True)
class UnifiedScientificIR:
    equations: tuple
    annotations: tuple
    parameters: dict

    @classmethod
    def from_raw(cls,raw,bindings=()):
        if len(raw.get("governing_equations",[]))>48:raise ValueError("Equation budget")
        params={}
        for b in bindings:
            # Receipt must be computed/validated by the archive's original
            # measured binding transaction, not supplied by a generated plan.
            key=(b["equation_id"],b["symbol"])
            val=float(b["value"])
            if not math.isfinite(val) or val<=0 or key in params:raise ValueError("Invalid measured binding")
            params[key]=val
        equations=[]
        for e in raw.get("governing_equations",[]):
            row=dict(e);expr=e["expression"]
            row["kind"]="conditional_piecewise" if "?" in expr or re.search(r"\bif\b",expr) else "executable_scalar"
            row["status"]="pending"
            try:
                ast.parse(normalize_conditional(expr),mode="eval")
            except (SyntaxError,ValueError):
                # Equality syntax without a fully defined scalar model is
                # not an executable assignment. Preserve the exact text.
                row["kind"]="algebraic_constraint" if "=" in expr else "symbolic_annotation"
                row["status"]="unsupported_unverified"
            equations.append(row)
        return cls(tuple(equations),tuple(raw.get("equation_annotations",[])),params)

    def evaluate_states(self,vals,dims):
        vals=dict(vals);dims=dict(dims);pending=list(self.equations);reports=[]
        while pending:
            changed=False
            for e in pending[:]:
                if e["status"]!="pending":
                    reports.append({**e,"reason":"Explicit scalar residual or vector/function definition required"})
                    pending.remove(e);changed=True;continue
                ev=dict(vals);ed=dict(dims)
                for (eq,s),v in self.parameters.items():
                    if eq==e["id"]:
                        if s in ev:raise ValueError("Measured parameter shadows state")
                        ev[s]=v;ed[s]=units("scene_length")
                try:
                    names=free_names(e["expression"])
                    if not names<=ev.keys():continue
                    val,di=evaluate(e["expression"],sorted(names),ev,ed)
                    if di!=units(e["unit"]):raise ValueError("Dimension mismatch: "+e["unit"])
                    domain=e.get("domain")
                    if domain and not domain[0]-1e-9<=val<=domain[1]+1e-9:raise ValueError("Outside declared domain")
                    vals[e["id"]]=val;dims[e["id"]]=di
                    reports.append({**e,"status":"evaluated","value":val})
                except (ValueError,TypeError,ArithmeticError,SyntaxError,KeyError) as err:
                    reports.append({**e,"status":"unsupported_unverified","reason":str(err)})
                pending.remove(e);changed=True
            if not changed:
                for e in pending:
                    reports.append({**e,"status":"unresolved_unverified","reason":"Undefined or cyclic input symbols"})
                break
        return vals,dims,reports


def measured_parameter_bindings(raw,anchors,existing=()):
    """Bind only explicit equation-symbol-to-same-body anchor pairs.
    No guessing l1/l2 from link order or identifier names. Scene units are
    deliberately not converted to metres without independent calibration.
    """
    import numpy as np
    inv={a["id"]:a for a in anchors}
    rows=list(existing);keys={(b["equation_id"],b["symbol"]) for b in rows}
    equations={e["id"]:e for e in raw.get("governing_equations",[])}
    for b in raw.get("geometric_parameter_bindings",[]):
        eq=b["equation_id"];symbol=b["symbol"];key=(eq,symbol)
        if key in keys:raise ValueError("Ambiguous duplicate geometric binding")
        if eq not in equations or symbol not in free_names(equations[eq]["expression"]):raise ValueError("Geometric binding does not reference equation symbol")
        a,c=(inv[b[k]] for k in ("anchor_a_id","anchor_b_id"))
        if a["component_id"]!=c["component_id"]:raise ValueError("Geometric parameter requires same-body anchors")
        value=float(np.linalg.norm(np.array(a["local_point"])-np.array(c["local_point"])))
        if not math.isfinite(value) or value<=0:raise ValueError("Invalid measured geometric span")
        rows.append({"equation_id":eq,"symbol":symbol,"value":value,"unit":"scene_length",
            "anchor_a_id":a["id"],"anchor_b_id":c["id"],"body":a["component_id"],
            "basis":"explicit_equation_symbol_and_measured_same_body_span"})
        keys.add(key)
    return rows
