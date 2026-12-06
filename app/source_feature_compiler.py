"""Compile explicit source path references into geometry data, not AI mesh code.
Coordinates are projected from page points. Source depth is not inferred.
Only selected continuous line/cubic paths are supported; unsupported input
is a targeted diagnostic, not an excuse to invent contours.
"""
import copy,math
def point(p):
    if not isinstance(p,(list,tuple)) or len(p)!=2 or not all(type(x) in (int,float) and math.isfinite(x) for x in p):raise ValueError("Expected finite PDF point")
    return tuple(p)
def contour(path,subdivisions=8):
    if not 2<=subdivisions<=16:raise ValueError("Curve sampling budget")
    out=[]
    for cmd in path.get("commands",[]):
        if cmd[0]=="l" and len(cmd)==3:
            a,b=map(point,cmd[1:]);points=[a,b]
        elif cmd[0]=="c" and len(cmd)==5:
            a,b,c,d=map(point,cmd[1:])
            points=[tuple((1-t)**3*a[j]+3*(1-t)**2*t*b[j]+3*(1-t)*t*t*c[j]+t**3*d[j] for j in range(2)) for t in (i/subdivisions for i in range(subdivisions+1))]
        else:raise ValueError("Unsupported path operation: "+str(cmd[0]))
        if out and math.dist(out[-1],points[0])>1e-5:raise ValueError("Discontinuous path; select contiguous contours")
        out.extend(points if not out else points[1:])
    if len(out)<2:raise ValueError("Empty source contour")
    if path.get("closed") and math.dist(out[-1],out[0])>1e-5:out.append(out[0])
    if len(out)>64:raise ValueError("Source contour exceeds typed shape budget; select smaller path")
    return out
def compile_source_features(raw,evidence):
    data=copy.deepcopy(raw);index={(p["page"],x["id"]):x for p in evidence for x in p.get("paths",[])}
    receipts=[]
    for part in data.get("parts",[]):
        features=part.pop("source_features",[])
        if not isinstance(features,list) or len(features)>8:raise ValueError("Source feature budget")
        for f in features:
            if set(f)-{"page","path_id","operator","origin","scale","depth","radius","color","offset","rotation","dimension_basis"}:raise ValueError("Unknown source feature field")
            key=(f["page"],f["path_id"])
            if key not in index:raise ValueError("Unknown delivered source path "+str(key))
            origin=point(f["origin"]);scale=f["scale"]
            if type(scale) not in (float,int) or not math.isfinite(scale) or not 0<scale<=10:raise ValueError("Positive page-to-scene scale")
            if f.get("dimension_basis") not in ("illustrative","source_dimension"):raise ValueError("Declare depth/width basis")
            p=contour(index[key]);xy=[[(x-origin[0])*scale,(origin[1]-y)*scale] for x,y in p]
            common={k:f[k] for k in ("color","offset","rotation") if k in f}
            if f["operator"]=="extrude":
                if math.dist(p[0],p[-1])>1e-5:raise ValueError("Extrusion requires closed source contour")
                shape={"kind":"extrudedProfile","profile":xy[:-1],"depth":f["depth"],**common}
            elif f["operator"]=="sweep":
                if math.dist(p[0],p[-1])<=1e-5:raise ValueError("Closed sweep not implemented")
                shape={"kind":"variableSweep","points":[[x,y,0] for x,y in xy],"radii":[[f["radius"],f["radius"]] for _ in xy],"subdivisions":1,"caps":"both",**common}
            else:raise ValueError("Unknown source feature operator")
            part.setdefault("shapes",[]).append(shape)
            receipts.append({"component_id":part["id"],"page":key[0],"path_id":key[1],"operator":f["operator"],"sample_count":len(p),"source_endpoint_coordinates":[p[0],p[-1]],"dimension_basis":f["dimension_basis"],"scale":scale,"origin":origin})
    return data,receipts
