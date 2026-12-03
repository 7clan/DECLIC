"""Bounded, optional scientific tools for one shared, source-grounded lesson.
No generated Python or unrestricted expression evaluation. Missing inputs remain unresolved.
Tracks are sampled on a normalized presentation timeline; time is an explicit separate variable.
"""
import ast, json, math, re, hashlib
import numpy as np
import sympy as sp
from scipy.integrate import solve_ivp

N=81
ID=re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
OPS={ast.Add:lambda a,b:a+b,ast.Sub:lambda a,b:a-b,ast.Mult:lambda a,b:a*b,ast.Div:lambda a,b:a/b,ast.Pow:lambda a,b:a**b}
FUN={"sin":sp.sin,"cos":sp.cos,"tan":sp.tan,"sqrt":sp.sqrt,"exp":sp.exp,"log":sp.log,"abs":sp.Abs,"atan2":sp.atan2}
def identifier(v):
    if not isinstance(v,str) or not ID.fullmatch(v) or v in {"p","t","pi","__proto__","constructor","prototype"}:raise ValueError("Invalid or reserved identity")
    return v
def scalar(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or abs(x)>1e12:raise ValueError("Expected bounded finite scalar")
    return float(x)
def expression(source,env):
    if not isinstance(source,str) or len(source)>400:raise ValueError("Expression length")
    root=ast.parse(source,mode="eval")
    if len(list(ast.walk(root)))>80:raise ValueError("Expression complexity")
    def rec(n):
        if isinstance(n,ast.Constant):return sp.Float(scalar(n.value))
        if isinstance(n,ast.Name):
            if n.id not in env:raise ValueError("Missing parameter or state: "+n.id)
            return env[n.id]
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):return rec(n.operand)*(1 if isinstance(n.op,ast.UAdd) else -1)
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            a,b=rec(n.left),rec(n.right)
            if isinstance(n.op,ast.Pow) and (not b.is_number or abs(float(b))>8):raise ValueError("Power must be a bounded constant")
            return OPS[type(n.op)](a,b)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in FUN and not n.keywords and len(n.args)==(2 if n.func.id=="atan2" else 1):
            return FUN[n.func.id](*[rec(x) for x in n.args])
        raise ValueError("Unsupported expression operation")
    return rec(root.body)
def finite(values):
    a=np.asarray(values,dtype=float)
    if a.ndim==0:a=np.full(N,float(a))
    if a.shape!=(N,) or not np.all(np.isfinite(a)) or np.max(np.abs(a))>1e12:raise ValueError("Invalid numerical track")
    return a.tolist()
def parse(raw):
    if not isinstance(raw,str) or len(raw)>80000:raise ValueError("Workspace response size")
    decoder=json.JSONDecoder()
    errors=[]
    for match in list(re.finditer(r"\{",raw))[:128]:
        try:
            d,end=decoder.raw_decode(raw,match.start())
        except (ValueError,RecursionError) as e:
            if len(errors)<4:errors.append(str(e)[:180])
            continue
        if isinstance(d,dict) and any(isinstance(d.get(k),list) for k in ("parameters","operations")):
            d["_parse_receipt"]={"status":"parsed","extraction":"whole" if not raw[:match.start()].strip() and not raw[end:].strip() else "embedded_json","raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),"offset":match.start()}
            return d
    raise ValueError("Workspace JSON extraction failed: "+("; ".join(errors) or "no object with parameters/operations array"))
def execute(d):
    p=np.linspace(0,1,N); ps=sp.Symbol("p"); ts=sp.Symbol("t")
    tracks={}; receipts=[]; params={}; env={"p":ps,"pi":sp.pi}
    if d.get("_parse_receipt"):receipts.append({"id":"workspace_parse",**d["_parse_receipt"]})
    def receipt(name,status,**kw):receipts.append({"id":str(name)[:60],"status":status,**kw})
    for item in (d.get("parameters") if isinstance(d.get("parameters"),list) else [])[:32]:
        try:
            k=identifier(item["id"]);v=scalar(item["value"])
            if k in env:raise ValueError("Duplicate identity")
            provenance=item.get("provenance")
            if provenance not in ("source","illustrative"):raise ValueError("Missing provenance")
            params[k]={"value":v,"unit":str(item.get("unit",""))[:40],"provenance":provenance,"evidence":str(item.get("evidence",""))[:250]}
            env[k]=sp.Float(v)
        except Exception as e:receipt(item.get("id","parameter") if isinstance(item,dict) else "parameter","unresolved",reason=str(e)[:200])
    for item in (d.get("operations") if isinstance(d.get("operations"),list) else [])[:24]:
        name=item.get("id","operation") if isinstance(item,dict) else "operation"
        try:
            k=identifier(name)
            if k in env or k in tracks:raise ValueError("Duplicate identity")
            kind=item["kind"]
            if kind=="expression":
                e=expression(item["expression"],env)
                tracks[k]=finite(sp.lambdify(ps,e,modules="numpy")(p))
                env[k]=e
                receipt(k,"computed",backend="sympy",unit=str(item.get("unit",""))[:40],expression=str(e))
            elif kind=="ode":
                duration=scalar(item["duration_seconds"])
                if not 0<duration<=10000:raise ValueError("Invalid time interval")
                state=identifier(item["state"]); ys=sp.Symbol(state)
                if state in env:raise ValueError("State shadows parameter")
                e=expression(item["rhs"],{**env,state:ys,"t":ts,"p":ts/duration})
                f=sp.lambdify((ts,ys),e,modules="numpy");count=0
                def rhs(t,y):
                    nonlocal count
                    count+=1
                    if count>12000:raise ValueError("ODE evaluation budget")
                    return [scalar(float(f(t,y[0])))]
                sol=solve_ivp(rhs,(0,duration),[scalar(item["initial"])],t_eval=p*duration,rtol=1e-7,atol=1e-9)
                if not sol.success:raise ValueError(sol.message)
                tracks[k]=finite(sol.y[0]);receipt(k,"computed",backend="scipy.solve_ivp",duration_seconds=duration,unit=str(item.get("unit",""))[:40],evaluations=count)
            elif kind=="serial_fk":
                # General open serial hinge chain, not dynamics or closed-loop mechanics.
                import mujoco
                import xml.etree.ElementTree as ET
                links=item["links"]
                if not isinstance(links,list) or not 1<=len(links)<=8:raise ValueError("Chain size")
                root=ET.Element("mujoco");world=ET.SubElement(root,"worldbody");parent=world;angles=[]
                def vector(v):
                    if not isinstance(v,list) or len(v)!=3:raise ValueError("Expected 3-vector")
                    return " ".join(str(scalar(x)) for x in v)
                for i,l in enumerate(links):
                    parent=ET.SubElement(parent,"body",name="b"+str(i),pos=vector(l["offset"]))
                    ET.SubElement(parent,"joint",name="j"+str(i),type="hinge",axis=vector(l["axis"]))
                    ET.SubElement(parent,"inertial",pos="0 0 0",mass="1",diaginertia="1 1 1")
                    angles.append(tracks[l["angle_track"]])
                ET.SubElement(parent,"site",name="tip",pos=vector(item["tip_offset"]),size=".01")
                model=mujoco.MjModel.from_xml_string(ET.tostring(root,encoding="unicode"));data=mujoco.MjData(model)
                xyz=[]
                for i in range(N):
                    data.qpos[:]=[a[i] for a in angles];mujoco.mj_forward(model,data);xyz.append(data.site_xpos[0].copy())
                outputs={k+"_"+axis:finite(np.asarray(xyz)[:,i]) for i,axis in enumerate("xyz")}
                if any(x in tracks or x in env for x in outputs):raise ValueError("Duplicate FK output")
                tracks.update(outputs);receipt(k,"computed",backend="mujoco.forward_kinematics",outputs=list(outputs),scope="open chain; inertial placeholders not dynamics")
            else:raise ValueError("Unsupported operation")
        except Exception as e:receipt(name,"unresolved",reason=str(e)[:250])
    return {"parameters":params,"tracks":tracks,"receipts":receipts,"sample_count":N,"scientific_certification":False}
def bind(body,workspace):
    # Builder body only; generated JavaScript stays in existing isolated renderer.
    tracks=json.dumps(workspace["tracks"],allow_nan=False,separators=(",",":"))
    helper="const science=(id,p)=>{const a="+tracks+"[id];if(!Array.isArray(a))return undefined;const x=Math.max(0,Math.min(1,p))*(a.length-1),i=Math.floor(x);return a[i]+(a[Math.min(i+1,a.length-1)]-a[i])*(x-i);};\n"
    clean=body.strip().rstrip(";")
    if re.match(r"^(?:\(\s*[^()]{0,120}\s*\)|[A-Za-z_$][\w$]*)\s*=>\s*\{",clean) or re.match(r"^function\s*\(",clean):
        body="return ("+clean+")(THREE,scene,api);"
    return "(THREE,scene,api)=>{\n"+helper+body+"\n}"


# Checkpoints are enabled only for the explicitly pinned public-PDF audit.
# No arbitrary user uploads or credentials may enter the CI artifact cache.
import os, tempfile, logging
from pathlib import Path
STAGES=("extraction","workspace","visualization","recording")
CHECKPOINT_VERSION=1
def stable_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def checkpoint_key(pdf_bytes,scope,model,provider):
    return stable_digest({"schema":CHECKPOINT_VERSION,"implementation":os.getenv("GITHUB_SHA","local"),"pdf_sha256":hashlib.sha256(pdf_bytes).hexdigest(),"scope":scope,"model":model,"provider":provider})
class Checkpoints:
    def __init__(self,root,key):
        if not re.fullmatch(r"[0-9a-f]{64}",key):raise ValueError("Invalid checkpoint key")
        self.key=key
        self.directory=Path(root)/key
    def path(self,stage):
        if stage not in STAGES:raise ValueError("Unknown stage")
        return self.directory/(stage+"_checkpoint.json")
    def read(self,stage,statuses=("complete",),parent=None):
        try:
            path=self.path(stage)
            if path.stat().st_size>8_000_000:raise ValueError("Checkpoint too large")
            row=json.loads(path.read_text(encoding="utf-8"))
            if row["key"]!=self.key or row["schema"]!=CHECKPOINT_VERSION or row["stage"]!=stage or row["status"] not in statuses or row["parent"]!=parent or row["payload_sha256"]!=stable_digest(row["payload"]):raise ValueError("Checkpoint identity, status or digest mismatch")
            return row
        except (OSError,ValueError,TypeError,KeyError,RecursionError):return None
    def write(self,stage,status,payload,parent=None):
        row={"schema":CHECKPOINT_VERSION,"key":self.key,"stage":stage,"status":status,"parent":parent,"payload_sha256":stable_digest(payload),"payload":payload}
        path=self.path(stage);path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=stage+"-",suffix=".tmp")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as out:
                json.dump(row,out,ensure_ascii=False,allow_nan=False);out.flush();os.fsync(out.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        return row
def audit_checkpoints(pdf_bytes,scope):
    root=os.getenv("DECLIC_CHECKPOINT_DIR")
    model=os.getenv("DECLIC_AUDIT_MODEL")
    provider=os.getenv("DECLIC_AUDIT_PROVIDER")
    digest=os.getenv("DECLIC_TEST_PDF_SHA256")
    if not (root and model and provider and digest and hashlib.sha256(pdf_bytes).hexdigest()==digest):return None
    return Checkpoints(root,checkpoint_key(pdf_bytes,scope,model,provider))
def remap_document(value,document_id):
    if isinstance(value,list):return [remap_document(x,document_id) for x in value]
    if isinstance(value,dict):return {k:(document_id if k=="document_id" else remap_document(v,document_id)) for k,v in value.items()}
    return value
def solved_workspace_valid(w):
    try:
        return w["sample_count"]==N and bool(w["tracks"]) and all(len(finite(a))==N for a in w["tracks"].values()) and any(r.get("status")=="computed" for r in w["receipts"])
    except (KeyError,TypeError,ValueError,OverflowError):return False
