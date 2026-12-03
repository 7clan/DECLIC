"""Conservative symbolic unit propagation, not a full dimensional verifier."""
import ast
from collections import Counter

ALIASES={"radian":"rad","radians":"rad","degree":"deg","degrees":"deg","second":"s","seconds":"s","meter":"m","metre":"m","meters":"m","metres":"m","dimensionless":"1","unitless":"1"}
def canonical_unit(value):
    if not isinstance(value,str):return ""
    v=value.strip().replace(" ","").replace("·","*").replace("^","**")
    return ALIASES.get(v,v)

def combine(a,b,sign=1):
    out=Counter(a)
    for k,v in b.items():out[k]+=sign*v
    return {k:v for k,v in out.items() if v}

def dimension(unit):
    unit=canonical_unit(unit)
    if not unit or len(unit)>64:raise ValueError("Missing or oversized unit")
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) is int and n.value==1:return {}
        if isinstance(n,ast.Name):return {ALIASES.get(n.id,n.id):1}
        if isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Mult,ast.Div)):
            return combine(walk(n.left),walk(n.right),-1 if isinstance(n.op,ast.Div) else 1)
        if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow) and isinstance(n.right,ast.Constant) and type(n.right.value) is int and abs(n.right.value)<=8:
            return {k:v*n.right.value for k,v in walk(n.left).items() if v*n.right.value}
        raise ValueError("Unsupported unit expression")
    return walk(ast.parse(unit,mode="eval").body)

def format_unit(d):
    def term(k,n):return k if n==1 else k+"**"+str(n)
    return ("*".join(term(k,v) for k,v in sorted(d.items()) if v>0) or "1")+"".join("/"+term(k,-v) for k,v in sorted(d.items()) if v<0)

def infer_expression_unit(source,known):
    used=set()
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):return {}
        if isinstance(n,ast.Name):
            if n.id in ("p","pi","e","tau"):return {}
            if n.id=="t":used.add("t");return {"s":1}
            if not known.get(n.id):raise ValueError("Unknown input unit")
            used.add(n.id);return dimension(known[n.id])
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):return walk(n.operand)
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left),walk(n.right)
            if isinstance(n.op,(ast.Add,ast.Sub)):
                if a!=b:raise ValueError("Incompatible additive units")
                return a
            if isinstance(n.op,(ast.Mult,ast.Div)):return combine(a,b,-1 if isinstance(n.op,ast.Div) else 1)
            if isinstance(n.op,ast.Pow) and isinstance(n.right,ast.Constant) and type(n.right.value) is int and abs(n.right.value)<=8:
                return {k:v*n.right.value for k,v in a.items() if v*n.right.value}
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            args=[walk(a) for a in n.args];name=n.func.id
            if name=="abs" and len(args)==1:return args[0]
            if name=="sqrt" and len(args)==1 and all(v%2==0 for v in args[0].values()):return {k:v//2 for k,v in args[0].items() if v}
            if name in ("sin","cos","tan") and len(args)==1 and args[0] in ({},{"rad":1}):return {}
            if name in ("exp","log") and args==[{}]:return {}
            if name in ("asin","acos") and args==[{}]:return {"rad":1}
            if name=="atan2" and len(args)==2 and args[0]==args[1]:return {"rad":1}
        raise ValueError("Unsupported dimensional expression")
    try:
        tree=ast.parse(source.replace("^","**"),mode="eval")
        if sum(1 for _ in ast.walk(tree))>80:return None
        d=walk(tree.body)
        return {"unit":format_unit(d),"inputs":sorted(used)} if used else None
    except (ValueError,TypeError,SyntaxError,AttributeError,RecursionError):return None

def matching_units(a,b):
    a,b=canonical_unit(a),canonical_unit(b)
    if not a or not b:return False
    if a==b:return True
    try:return dimension(a)==dimension(b)
    except (ValueError,SyntaxError):return False

def annotate_units(workspace,operations):
    known={k:canonical_unit(v.get("unit")) for k,v in workspace["parameters"].items()}
    ops={o["id"]:o for o in operations}
    for receipt in workspace["receipts"]:
        if receipt.get("status")!="computed":continue
        op=ops.get(receipt["id"],{})
        explicit=canonical_unit(receipt.get("unit") or op.get("unit"))
        if explicit:
            receipt["unit"]=explicit;receipt["unit_provenance"]="declared"
        elif op.get("kind")=="expression":
            inferred=infer_expression_unit(op.get("expression",""),known)
            if inferred:
                receipt["unit"]=inferred["unit"];receipt["unit_provenance"]="derived_from_input_units";receipt["unit_inputs"]=inferred["inputs"]
        if not receipt.get("unit"):receipt["unit_provenance"]="unresolved"
        if receipt.get("unit") and receipt["id"] in workspace["tracks"]:known[receipt["id"]]=receipt["unit"]
        outputs=receipt.get("outputs",[])
        output_units=op.get("output_units",{})
        if isinstance(output_units,dict) and outputs:
            receipt["output_units"]={k:canonical_unit(output_units[k]) for k in outputs if k in output_units and canonical_unit(output_units[k])}
            known.update(receipt["output_units"])
    workspace["track_units"]={k:known[k] for k in workspace["tracks"] if known.get(k)}
    return workspace
