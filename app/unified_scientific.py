"""Experimental source-backed algebraic solver. No model-generated Python.

All values in this initial contract use coherent SI units. Source equations
that cannot be executed remain annotations. This is not a renderer integration.
"""
from dataclasses import dataclass
import math
import re
import numpy as np
import sympy as sp
from sympy.physics import units as u
from sympy.physics.units.systems.si import SI
from scipy.optimize import least_squares
from .physical_behavior import expression_ir

UNITS = {"1":sp.S.One,"rad":sp.S.One,"m":u.meter,"s":u.second,
         "kg":u.kilogram,"A":u.ampere,"K":u.kelvin,"mol":u.mole,
         "N":u.newton,"Pa":u.pascal,"J":u.joule,"W":u.watt,
         "V":u.volt,"ohm":u.ohm,"Hz":u.hertz}
DS = SI.get_dimension_system()
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,47}")

def dimension(unit):
    if unit not in UNITS:
        raise ValueError("Unsupported SI unit: "+unit)
    if unit in ("1","rad"):
        return {}
    return DS.get_dimensional_dependencies(SI.get_dimensional_expr(UNITS[unit]))

def combine(a,b,sign=1):
    out=dict(a)
    for k,v in b.items():
        out[k]=out.get(k,0)+sign*v
    return {k:v for k,v in out.items() if v}

@dataclass(frozen=True)
class Variable:
    id: str
    unit: str
    initial: float
    source_note: str
    fixed: bool=False

@dataclass(frozen=True)
class Equation:
    id: str
    lhs: str
    rhs: str
    unit: str
    scale: float
    source_note: str

@dataclass(frozen=True)
class ScientificModel:
    source_sha256: str
    variables: tuple[Variable,...]
    equations: tuple[Equation,...]
    annotations: tuple[str,...]=()

FUN = {"sin":sp.sin,"cos":sp.cos,"tan":sp.tan,"asin":sp.asin,
       "acos":sp.acos,"atan":sp.atan,"atan2":sp.atan2,"sqrt":sp.sqrt,
       "abs":sp.Abs,"exp":sp.exp,"log":sp.log,"min":sp.Min,"max":sp.Max}

def symbolic(expression,symbols,dims):
    """Lower the existing allowlisted AST IR, not raw strings into SymPy."""
    if len(expression)>512:
        raise ValueError("Expression too long")
    ir=expression_ir(expression,list(symbols))
    def visit(n):
        k=n[0]
        if k=="num":
            return sp.Rational(str(n[1])),{}
        if k=="var":
            return (symbols[n[1]],dims[n[1]]) if n[1] in symbols else ({"pi":sp.pi,"e":sp.E}[n[1]],{})
        if k=="un":
            a,da=visit(n[2])
            return (a if n[1]=="+" else -a),da
        if k=="bin":
            a,da=visit(n[2]); b,db=visit(n[3]); op=n[1]
            if op in ("+","-"):
                if da!=db:
                    raise ValueError("Incompatible additive dimensions")
                return (a+b if op=="+" else a-b),da
            if op=="*":
                return a*b,combine(da,db)
            if op=="/":
                return a/b,combine(da,db,-1)
            if op=="**":
                # Bounded literal exponents; no exponent towers or variable powers.
                if n[3][0]!="num" or db or not b.is_Rational or abs(b)>8:
                    raise ValueError("Exponent must be a bounded numeric literal")
                if not a.free_symbols and abs(b)>1:
                    raise ValueError("Constant powers outside initial kernel subset")
                return a**b,{k:v*b for k,v in da.items() if v*b}
            raise ValueError("Unsupported symbolic operator")
        if k=="call":
            name=n[1]; args,ds=zip(*(visit(x) for x in n[2:]))
            if name=="sqrt":
                d={k:v/2 for k,v in ds[0].items()}
            elif name in ("abs","min","max","atan2"):
                if any(x!=ds[0] for x in ds):
                    raise ValueError("Incompatible function dimensions")
                d={} if name=="atan2" else ds[0]
            else:
                if any(ds):
                    raise ValueError("Function requires dimensionless input")
                d={}
            # Initial subset excludes discontinuous derivatives and constant
            # transcendental folding; these are explicit unsupported cases.
            if name in ("min","max","abs") or not any(x.free_symbols for x in args):
                raise ValueError("Unsupported analytic Jacobian operation")
            return FUN[name](*args),d
        raise ValueError("Unsupported symbolic expression")
    return visit(ir)

def solve(model,*,overrides=None,tolerance=1e-8):
    if not re.fullmatch(r"[0-9a-f]{64}",model.source_sha256):
        raise ValueError("Source SHA-256 required")
    if not (0<tolerance<1 and 1<=len(model.variables)<=64 and 1<=len(model.equations)<=128):
        raise ValueError("Invalid model size or tolerance")
    vs={v.id:v for v in model.variables}
    ids=[v.id for v in model.variables]+[e.id for e in model.equations]
    if len(set(ids))!=len(ids) or any(not IDENTIFIER.fullmatch(i) for i in ids):
        raise ValueError("Invalid or duplicate identifiers")
    for v in vs.values():
        if not v.source_note.strip() or not math.isfinite(v.initial):
            raise ValueError("Variable provenance and finite initial value required")
    # Dummy symbols prevent generated identifiers from becoming Python names.
    sy={k:sp.Dummy(k,real=True) for k in vs}
    ds={k:dimension(v.unit) for k,v in vs.items()}
    fixed={k:v.initial for k,v in vs.items() if v.fixed}
    for k,v in (overrides or {}).items():
        if k not in fixed or not math.isfinite(v):
            raise ValueError("Only finite fixed inputs can be overridden")
        fixed[k]=v
    unknown=[k for k in vs if k not in fixed]
    if not unknown:
        raise ValueError("No unknowns")
    sub={sy[k]:v for k,v in fixed.items()}
    raw=[]; scaled=[]
    for e in model.equations:
        if not e.source_note.strip() or not math.isfinite(e.scale) or e.scale<=0:
            raise ValueError("Positive residual scale and provenance required")
        a,da=symbolic(e.lhs,sy,ds); b,db=symbolic(e.rhs,sy,ds)
        target=dimension(e.unit)
        if not ((da==target or (e.lhs.strip()=="0")) and (db==target or (e.rhs.strip()=="0"))):
            raise ValueError("Equation dimension mismatch: "+e.id)
        r=(a-b).subs(sub)
        raw.append(r); scaled.append(r/e.scale)
    args=[sy[k] for k in unknown]
    mat=sp.Matrix(scaled)
    f=sp.lambdify(args,mat,"numpy",dummify=True)
    jac=sp.lambdify(args,mat.jacobian(args),"numpy",dummify=True)
    rf=sp.lambdify(args,sp.Matrix(raw),"numpy",dummify=True)
    def residual(x):
        return np.asarray(f(*x),dtype=float).reshape(-1)
    def jacobian(x):
        return np.asarray(jac(*x),dtype=float).reshape(len(scaled),len(args))
    result=least_squares(residual,[vs[k].initial for k in unknown],
                        jac=jacobian,max_nfev=500,ftol=1e-12,xtol=1e-12,gtol=1e-12)
    maximum=float(np.max(np.abs(residual(result.x))))
    rank=int(np.linalg.matrix_rank(jacobian(result.x)))
    return {"backend":"sympy+scipy","source_sha256":model.source_sha256,
            "values":{**fixed,**dict(zip(unknown,map(float,result.x)))},
            "residuals":[{"id":e.id,"unit":e.unit,"value":float(r)}
                         for e,r in zip(model.equations,np.asarray(rf(*result.x)).reshape(-1))],
            "max_scaled_residual":maximum,"tolerance":tolerance,
            "converged":bool(result.success),"jacobian_rank":rank,
            "locally_identified":rank==len(unknown),
            "accepted":bool(result.success and maximum<=tolerance and rank==len(unknown)),
            "scientific_verification":"not_performed"}
