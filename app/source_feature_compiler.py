"""Compile explicit source path references into geometry data, not AI mesh code.
Coordinates are projected from page points. Source depth is not inferred.
Only selected continuous line/cubic paths are supported; unsupported input
is a targeted diagnostic, not an excuse to invent contours.
"""
import copy,math
def point(p):
    if not isinstance(p,(list,tuple)) or len(p)!=2 or not all(type(x) in (int,float) and math.isfinite(x) for x in p):raise ValueError("Expected finite PDF point")
    return tuple(p)
def contour(path,subdivisions=8,approximation_tolerance=None):
    if not 2<=subdivisions<=16:raise ValueError("Curve sampling budget")
    out=[]
    for cmd in path.get("commands",[]):
        if cmd[0]=="l" and len(cmd)==3:
            a,b=map(point,cmd[1:]);points=[a,b]
        elif cmd[0]=="c" and len(cmd)==5:
            a,b,c,d=map(point,cmd[1:])
            points=[tuple((1-t)**3*a[j]+3*(1-t)**2*t*b[j]+3*(1-t)*t*t*c[j]+t**3*d[j] for j in range(2)) for t in (i/subdivisions for i in range(subdivisions+1))]
        elif cmd[0]=="re" and len(cmd)==3:
            x0,y0,x1,y1=cmd[1];orientation=cmd[2]
            if orientation not in (-1,1) or not x1>x0 or not y1>y0:raise ValueError("Invalid PDF rectangle")
            points=list(map(point,[(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]))
            if orientation==-1:points=points[::-1]
        elif cmd[0]=="qu" and len(cmd)==2 and len(cmd[1])==4:
            ul,ur,ll,lr=map(point,cmd[1]);points=[ul,ur,lr,ll,ul]
        else:raise ValueError("Unsupported path operation: "+str(cmd[0]))
        if out and math.dist(out[-1],points[0])>1e-5:raise ValueError("Discontinuous path; select contiguous contours")
        out.extend(points if not out else points[1:])
    if len(out)<2:raise ValueError("Empty source contour")
    if path.get("closed") and math.dist(out[-1],out[0])>1e-5:out.append(out[0])
    if len(out)>64:
        if approximation_tolerance is None:raise ValueError("Source contour exceeds typed shape budget; select smaller path or explicitly declare sampled approximation tolerance")
        simplified=simplify_sampled_contour(out,approximation_tolerance)
        if simplified["points"] is None:raise ValueError("Contour cannot fit vertex budget within declared tolerance")
        out=simplified["points"]
    return out
def validate_polygon_rings(outer,holes):
    """Explicit 2-D ring containment, not inference of a physical opening.
    Conservative rejection of touching, self-intersecting or nested holes."""
    eps=1e-9
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on(a,b,p):return abs(cross(a,b,p))<=eps and all(min(x,y)-eps<=z<=max(x,y)+eps for x,y,z in zip(a,b,p))
    def intersects(a,b,c,d):
        x,y,z,w=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
        return (x*y<-eps*eps and z*w<-eps*eps) or any((on(a,b,c),on(a,b,d),on(c,d,a),on(c,d,b)))
    def edges(r):return list(zip(r,r[1:]+r[:1]))
    def inside(p,r):
        if any(on(a,b,p) for a,b in edges(r)):return False
        return sum((a[1]>p[1])!=(b[1]>p[1]) and p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0] for a,b in edges(r))%2==1
    rings=[outer,*holes]
    for r in rings:
        if len(r)<3 or len(set(map(tuple,r)))!=len(r):raise ValueError("Degenerate or repeated ring vertices")
        es=edges(r)
        for i,b in enumerate(r):
            a,c=r[i-1],r[(i+1)%len(r)]
            # Adjacent segments may meet at b, but may not retrace each other.
            if abs(cross(a,b,c))<=eps and sum((x-y)*(z-y) for x,y,z in zip(a,b,c))>eps:
                raise ValueError("Overlapping adjacent source edges")
        for i,(a,b) in enumerate(es):
            for j,(c,d) in enumerate(es):
                if j<=i or j==i+1 or (i==0 and j==len(es)-1):continue
                if intersects(a,b,c,d):raise ValueError("Self-intersecting source ring")
        if abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in es))<=eps:raise ValueError("Zero-area source ring")
    for i,h in enumerate(holes):
        if not all(inside(v,outer) for v in h) or any(intersects(a,b,c,d) for a,b in edges(h) for c,d in edges(outer)):raise ValueError("Hole not strictly inside outer contour")
        for other in holes[:i]:
            if inside(h[0],other) or inside(other[0],h) or any(intersects(a,b,c,d) for a,b in edges(h) for c,d in edges(other)):raise ValueError("Overlapping or nested source holes")

def compile_source_features(raw,evidence):
    data=copy.deepcopy(raw);pairs=[((p["page"],x["id"]),x) for p in evidence for x in p.get("paths",[])]
    index=dict(pairs)
    if len(index)!=len(pairs):raise ValueError("Ambiguous delivered source path identity")
    receipts=[]
    for part in data.get("parts",[]):
        features=part.pop("source_features",[])
        if not isinstance(features,list) or len(features)>8:raise ValueError("Source feature budget")
        for f in features:
            if set(f)-{"page","path_id","operator","origin","scale","depth","radius","color","offset","rotation","dimension_basis","hole_path_ids","approximation_tolerance"}:raise ValueError("Unknown source feature field")
            key=(f["page"],f["path_id"])
            if key not in index:raise ValueError("Unknown delivered source path "+str(key))
            origin=point(f["origin"]);scale=f["scale"]
            if type(scale) not in (float,int) or not math.isfinite(scale) or not 0<scale<=10:raise ValueError("Positive page-to-scene scale")
            if f.get("dimension_basis") not in ("illustrative","source_dimension"):raise ValueError("Declare depth/width basis")
            dimension=f.get("depth" if f["operator"]=="extrude" else "radius")
            if f["operator"] in ("extrude","sweep") and (type(dimension) not in (int,float) or not math.isfinite(dimension) or dimension<=0):raise ValueError("Source feature requires finite positive depth or radius")
            p=contour(index[key],approximation_tolerance=f.get("approximation_tolerance"));xy=[[(x-origin[0])*scale,(origin[1]-y)*scale] for x,y in p]
            common={k:f[k] for k in ("color","offset","rotation") if k in f}
            if f["operator"]=="extrude":
                if math.dist(p[0],p[-1])>1e-5:raise ValueError("Extrusion requires closed source contour")
                hole_ids=f.get("hole_path_ids",[])
                if not isinstance(hole_ids,list) or len(hole_ids)>4 or any(not isinstance(k,str) or k==key[1] for k in hole_ids) or len(set(hole_ids))!=len(hole_ids):raise ValueError("Invalid explicit hole path IDs")
                holes=[]
                for hid in hole_ids:
                    if (key[0],hid) not in index:raise ValueError("Unknown delivered hole path")
                    h=contour(index[(key[0],hid)],approximation_tolerance=f.get("approximation_tolerance"))
                    if math.dist(h[0],h[-1])>1e-5:raise ValueError("Hole requires closed source contour")
                    holes.append([[(x-origin[0])*scale,(origin[1]-y)*scale] for x,y in h[:-1]])
                validate_polygon_rings(xy[:-1],holes)
                shape={"kind":"extrudedProfile","profile":xy[:-1],"depth":f["depth"],**({"holes":holes} if holes else {}),**common}
            elif f["operator"]=="sweep":
                if f.get("hole_path_ids"):raise ValueError("Hole paths require extrusion")
                if math.dist(p[0],p[-1])<=1e-5:raise ValueError("Closed sweep not implemented")
                shape={"kind":"variableSweep","points":[[x,y,0] for x,y in xy],"radii":[[f["radius"],f["radius"]] for _ in xy],"subdivisions":1,"caps":"both",**common}
            else:raise ValueError("Unknown source feature operator")
            part.setdefault("shapes",[]).append(shape)
            receipts.append({"component_id":part["id"],"page":key[0],"path_id":key[1],"operator":f["operator"],"sample_count":len(p),"hole_path_ids":f.get("hole_path_ids",[]),"source_endpoint_coordinates":[p[0],p[-1]],"dimension_basis":f["dimension_basis"],"physical_dimension_verification":"unverified_planner_claim","sampled_approximation_tolerance_pdf_points":f.get("approximation_tolerance"),"source_path_kind":index[key].get("source_kind","vector_or_unspecified"),"scale":scale,"origin":origin})
    return data,receipts


def reconstruct_affine_landmarks(views,observations,tolerance=1e-6):
    """Recover 3D landmark coordinates from explicitly calibrated affine views.
    Matrices map world XYZ to the PDF coordinates directly. Matching IDs and
    calibrations must be supplied; depth is not invented from one view."""
    import numpy as np
    if not 1<=len(views)<=8 or not 1<=len(observations)<=128 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Landmark budget")
    by={}
    for v in views:
        k=v["id"];P=np.asarray(v["projection"],float);b=np.asarray(v["offset"],float)
        if k in by or P.shape!=(2,3) or b.shape!=(2,) or not np.isfinite(P).all() or not np.isfinite(b).all() or np.linalg.matrix_rank(P)!=2:raise ValueError("Invalid calibrated view")
        by[k]=(P,b)
    grouped={}
    for o in observations:
        k=o["landmark"];view=o["view"];xy=np.asarray(o["point"],float)
        if view not in by or xy.shape!=(2,) or not np.isfinite(xy).all():raise ValueError("Invalid landmark observation")
        entries=grouped.setdefault(k,{})
        if view in entries:raise ValueError("Duplicate observation")
        entries[view]=xy
    rows=[]
    for k,obs in grouped.items():
        M=np.vstack([by[v][0] for v in obs]);rhs=np.concatenate([xy-by[v][1] for v,xy in obs.items()])
        x,_,rank,sv=np.linalg.lstsq(M,rhs,rcond=None)
        if rank!=3:
            rows.append({"id":k,"status":"unresolved_depth","rank":int(rank),"point":None});continue
        residuals={v:float(np.linalg.norm(by[v][0]@x+by[v][1]-xy)) for v,xy in obs.items()}
        condition=float(sv[0]/sv[-1])
        status="reconstructed_from_declared_calibrations" if max(residuals.values())<=tolerance and condition<=1e8 else "inconsistent_or_ill_conditioned_views"
        rows.append({"id":k,"status":status,"rank":3,"point":x.tolist() if status.startswith("reconstructed") else None,"candidate_point":x.tolist(),"reprojection_errors":residuals,"condition":condition})
    return {"landmarks":rows,"scientific_certification":False,"scope":"explicit affine calibrations and correspondences; not automatic camera calibration"}


def audit_heldout_reprojection(reconstruction,views,observations,tolerance=1e-6):
    """Check a supplied independent view not used to fit the reconstruction.
    Input landmarks/calibrations must be explicit. No inference of depth."""
    import numpy as np
    if not 1<=len(views)<=8 or not 1<=len(observations)<=128 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Reprojection budget")
    by={}
    for v in views:
        P=np.asarray(v["projection"],float);b=np.asarray(v["offset"],float)
        if v["id"] in by or P.shape!=(2,3) or b.shape!=(2,) or not np.isfinite(P).all() or not np.isfinite(b).all() or np.linalg.matrix_rank(P)!=2:raise ValueError("Invalid view")
        by[v["id"]]=(P,b)
    fitted={r["id"]:r for r in reconstruction["landmarks"]}
    rows=[];seen=set()
    for o in observations:
        k,v=o["landmark"],o["view"];xy=np.asarray(o["point"],float)
        if (k,v) in seen or v not in by or xy.shape!=(2,) or not np.isfinite(xy).all():raise ValueError("Ambiguous observation")
        seen.add((k,v));r=fitted.get(k,{})
        if not r.get("point"):rows.append({"id":k,"view":v,"status":"unresolved_landmark"});continue
        if v in r.get("reprojection_errors",{}):rows.append({"id":k,"view":v,"status":"not_independent_fit_view"});continue
        P,b=by[v];x=np.asarray(r["point"],float)
        if x.shape!=(3,) or not np.isfinite(x).all():raise ValueError("Invalid fitted point")
        error=float(np.linalg.norm(P@x+b-xy))
        rows.append({"id":k,"view":v,"status":"matches_heldout_projection" if error<=tolerance else "heldout_projection_mismatch","error":error})
    return {"rows":rows,"scope":"explicit held-out view identity, not independent calibration or semantic proof","scientific_certification":False}



def calibrate_affine_view(view_id,references,tolerance=1e-6):
    """Fit 3D-to-page affine projection from named explicit reference points.
    No guessed image correspondences or missing depth calibration.
    """
    import numpy as np
    if not isinstance(view_id,str) or not view_id or not 4<=len(references)<=64 or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Calibration contract")
    ids=[r["id"] for r in references]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate calibration reference")
    X=np.asarray([r["world"] for r in references],float);Y=np.asarray([r["point"] for r in references],float)
    if X.shape!=(len(ids),3) or Y.shape!=(len(ids),2) or not np.isfinite(X).all() or not np.isfinite(Y).all():raise ValueError("Finite matched calibration points required")
    center=X.mean(0);scale=float(np.linalg.norm(X-center,axis=1).max())
    if scale<=1e-12:return {"status":"underdetermined_calibration","view":None}
    M=np.column_stack(((X-center)/scale,np.ones(len(X))))
    coef,_,rank,sv=np.linalg.lstsq(M,Y,rcond=None)
    if rank<4:return {"status":"underdetermined_calibration","view":None,"rank":int(rank)}
    P=coef[:3].T/scale;b=coef[3]-P@center
    err=float(np.max(np.linalg.norm(X@P.T+b-Y,axis=1)))
    valid=err<=tolerance and sv[0]/sv[-1]<=1e8 and np.linalg.matrix_rank(P)==2
    return {"status":"calibrated_from_explicit_references" if valid else "inconsistent_calibration","view":{"id":view_id,"projection":P.tolist(),"offset":b.tolist()} if valid else None,"max_reference_error":err,"reference_ids":ids,"scientific_certification":False}


def calibrate_metric_scale(references,relative_tolerance=.01):
    """Estimate a common metres-per-page-point factor from explicit dimension pairs.
    Inconsistent drawing scales or perspective remain unresolved, not corrected by guessing.
    """
    if not 2<=len(references)<=64 or type(relative_tolerance) not in (int,float) or not math.isfinite(relative_tolerance) or not 0<relative_tolerance<1:raise ValueError("Metric calibration contract")
    ids=[r["id"] for r in references]
    if len(set(ids))!=len(ids):raise ValueError("Duplicate dimension reference")
    ratios=[]
    for r in references:
        d=math.dist(point(r["a"]),point(r["b"]));m=r["distance_m"]
        if d<=1e-12 or type(m) not in (int,float) or not math.isfinite(m) or m<=0 or not str(r.get("evidence","")).strip():raise ValueError("Explicit finite metric dimension required")
        ratios.append(m/d)
    scale=sorted(ratios)[len(ratios)//2];errors=[abs(x/scale-1) for x in ratios];ok=max(errors)<=relative_tolerance
    return {"status":"consistent_explicit_metric_scale" if ok else "inconsistent_metric_scale","metres_per_page_point":scale if ok else None,"relative_errors":dict(zip(ids,errors)),"scope":"Declared 2D distances; not automatic label reading or perspective calibration","scientific_certification":False}


def simplify_sampled_contour(points,tolerance,max_vertices=64):
    """Simplify explicit sampled linework, retaining endpoints and checking directed sample error.
    Not a guarantee about unsampled Bezier curvature or topology; validate rings separately.
    """
    if not 2<=len(points)<=4096 or type(max_vertices) is not int or not 2<=max_vertices<=64 or type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Contour simplification contract")
    p=list(map(point,points));keys=[0,len(p)-1]
    def deviation(a,b,c):
        d=[y-x for x,y in zip(a,b)];den=sum(x*x for x in d)
        t=max(0,min(1,sum((y-x)*v for x,y,v in zip(a,c,d))/den)) if den else 0
        return math.dist(c,[x+t*v for x,v in zip(a,d)])
    while True:
        worst=0.;idx=None
        for a,b in zip(keys,keys[1:]):
            for i in range(a+1,b):
                e=deviation(p[a],p[b],p[i])
                if e>worst:worst=e;idx=i
        if worst<=tolerance:return {"status":"sampled_contour_within_tolerance","points":[p[i] for i in keys],"max_sample_deviation":worst,"source_indices":keys}
        if len(keys)>=max_vertices:return {"status":"contour_exceeds_vertex_budget","points":None,"max_sample_deviation":worst}
        keys.append(idx);keys.sort()


def audit_projected_landmark_extent(vertices,view,source_bounds,tolerance):
    """Compare a calibrated mesh projection to explicit source drawing bounds.
    Bounds agreement is not silhouette fidelity; no automatic calibration."""
    import numpy as np
    v=np.asarray(vertices,float);P=np.asarray(view["projection"],float);b=np.asarray(view["offset"],float);ref=np.asarray(source_bounds,float)
    if v.ndim!=2 or v.shape[1]!=3 or not 3<=len(v)<=25000 or P.shape!=(2,3) or b.shape!=(2,) or ref.shape!=(4,) or not all(np.isfinite(x).all() for x in (v,P,b,ref)) or np.linalg.matrix_rank(P)!=2 or np.any(ref[:2]>ref[2:]) or type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance<=0:raise ValueError("Explicit calibrated mesh and source bounds required")
    p=v@P.T+b;bounds=np.concatenate([p.min(0),p.max(0)])
    errors=np.abs(bounds-ref)
    return {"projected_bounds":bounds.tolist(),"source_bounds":ref.tolist(),"max_bound_error":float(errors.max()),"status":"bounds_match" if errors.max()<=tolerance else "bounds_mismatch","scope":"Explicit affine projected mesh bounds, not silhouette or source identity validation"}
