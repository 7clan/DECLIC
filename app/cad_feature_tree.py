"""Bounded Boolean CAD tree; data only, no subject-specific models."""
import math,re
from collections import Counter
CAD_OPERATION_FIELDS={"elliptic_loft_smooth":{"sections","segments","subdivisions"},"elliptic_loft":{"sections","segments","subdivisions"},"box":{"size"},"extrude_profile":{"profile","height"},"revolve_profile":{"profile","segments","degrees"},"loft_sections":{"sections"},"twisted_profile":{"profile","height","twist_degrees","divisions","scale_top"},"cylinder":{"radius","height"},"cylinder_resolved":{"radius","height","segments"},"ellipsoid":{"radii","segments"},"frustum":{"radius_bottom","radius_top","height","segments"},"translate":{"input","offset"},"scale":{"input","factors"},"mirror":{"input","normal","point"},"rotate":{"input","degrees_xyz"},"linear_pattern":{"input","step","count"},"circular_pattern":{"input","center","axis","count","sweep_degrees"},"union":{"inputs"},"subtract":{"inputs"},"intersect":{"inputs"}}

def cad_capability_menu():
    """One authoritative operation inventory shared by compiler and planner."""
    return [{"op":op,"required_fields":sorted(fields)} for op,fields in sorted(CAD_OPERATION_FIELDS.items())]

def compile_tree(raw):
    from manifold3d import Manifold,CrossSection,FillRule
    import numpy as np
    rows=raw["features"];roots=raw["roots"]
    if not 1<=len(rows)<=48 or not 1<=len(roots)<=8:raise ValueError("Feature budget")
    if any(not isinstance(r.get("id"),str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}",r["id"]) for r in rows):raise ValueError("Feature ID")
    by={r["id"]:r for r in rows}
    if len(by)!=len(rows) or len(set(roots))!=len(roots):raise ValueError("Duplicate feature ID")
    def vec(v,positive=False):
        if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 or (positive and x<=0) for x in v):raise ValueError("Invalid local vector")
        return v
    def number(v):
        if type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=100:raise ValueError("Invalid positive dimension")
        return v
    cache={};visiting=set();receipts=[]
    def build(k):
        if k in cache:return cache[k]
        if k in visiting or k not in by:raise ValueError("Cyclic or unresolved feature dependency")
        visiting.add(k);r=by[k];op=r.get("op")
        fields=CAD_OPERATION_FIELDS
        if op not in fields or set(r)!={"id","op"}|fields[op]:raise ValueError("Invalid CAD operation")
        effect=None
        if op=="box":m=Manifold.cube(vec(r["size"],True),True)
        elif op in ("elliptic_loft","elliptic_loft_smooth"):
            m=build_elliptic_loft(r)
        elif op=="loft_sections":
            from manifold3d import Mesh
            sections=r["sections"]
            if not isinstance(sections,list) or not 2<=len(sections)<=32:raise ValueError("Explicit loft sections required")
            verts=[];previous=-math.inf;n=None
            for sec in sections:
                if set(sec)!={"z","profile"}:raise ValueError("Loft section fields")
                z=sec["z"];p=sec["profile"]
                if type(z) not in (int,float) or not math.isfinite(z) or abs(z)>100 or z<=previous:raise ValueError("Ordered axial sections required")
                if not isinstance(p,list) or not 3<=len(p)<=48 or (n is not None and len(p)!=n) or any(not isinstance(q,list) or len(q)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in q) for q in p):raise ValueError("Consistent explicit section vertices required")
                n=len(p);previous=z
                if len(set(map(tuple,p)))!=n:raise ValueError("Repeated loft section vertices")
                # Strict convex CCW rings permit independent exact cap triangulation.
                for i in range(n):
                    a,b,c=p[i],p[(i+1)%n],p[(i+2)%n]
                    if (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])<=1e-10:raise ValueError("Loft requires strictly convex CCW section rings")
                verts.extend([[x,y,z] for x,y in p])
            faces=[]
            for j in range(len(sections)-1):
                a=j*n;b=(j+1)*n
                for i in range(n):
                    jnext=(i+1)%n;faces.extend([[a+i,a+jnext,b+jnext],[a+i,b+jnext,b+i]])
            end=(len(sections)-1)*n
            for i in range(1,n-1):faces.extend([[0,i+1,i],[end,end+i,end+i+1]])
            m=Manifold(Mesh(vert_properties=np.asarray(verts,np.float32),tri_verts=np.asarray(faces,np.uint32)))
        elif op in ("extrude_profile","twisted_profile","revolve_profile"):
            profile=r["profile"]
            if not isinstance(profile,list) or not 3<=len(profile)<=64 or any(not isinstance(p,list) or len(p)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in p) for p in profile):raise ValueError("Explicit finite polygon required")
            if len(set(map(tuple,profile)))!=len(profile):raise ValueError("Repeated profile vertices")
            edges=list(zip(profile,profile[1:]+profile[:1]))
            cross=lambda a,b,c:(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
            def intersects(a,b,c,d):
                def on(a,b,p):return abs(cross(a,b,p))<=1e-10 and all(min(x,y)-1e-10<=z<=max(x,y)+1e-10 for x,y,z in zip(a,b,p))
                x,y,z,w=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
                return (x*y<0 and z*w<0) or on(a,b,c) or on(a,b,d) or on(c,d,a) or on(c,d,b)
            for i,(a,b) in enumerate(edges):
                c=profile[(i+2)%len(profile)]
                if abs(cross(a,b,c))<=1e-10 and sum((x-y)*(z-y) for x,y,z in zip(a,b,c))>1e-10:raise ValueError("Retraced profile edge")
                if any(intersects(a,b,c,d) for j,(c,d) in enumerate(edges) if j>i+1 and not(i==0 and j==len(edges)-1)):raise ValueError("Self-intersecting profile")
            area=sum(a[0]*b[1]-a[1]*b[0] for a,b in edges)/2
            if abs(area)<=1e-10:raise ValueError("Degenerate polygon")
            section=CrossSection([profile if area>0 else profile[::-1]],FillRule.Positive)
            if op=="revolve_profile":
                n=r["segments"];degrees=r["degrees"]
                if any(x<0 for x,y in profile) or type(n) is not int or not 8<=n<=64 or type(degrees) not in (int,float) or not math.isfinite(degrees) or not 0<degrees<=360:raise ValueError("Explicit nonnegative radial profile and bounded revolution required")
                m=section.revolve(n,degrees)
            elif op=="twisted_profile":
                h=number(r["height"])
                twist=r["twist_degrees"];n=r["divisions"];scale=r["scale_top"]
                if type(twist) not in (int,float) or not math.isfinite(twist) or abs(twist)>360 or type(n) is not int or not 1<=n<=32 or abs(twist)/(n+1)>30 or not isinstance(scale,list) or len(scale)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or not .05<=x<=10 for x in scale):raise ValueError("Invalid bounded twist or taper")
                m=section.extrude(h,n,twist,scale).translate([0,0,-h/2])
            else:
                h=number(r["height"]);m=section.extrude(h).translate([0,0,-h/2])
        elif op in ("cylinder","cylinder_resolved"):
            n=r.get("segments",48)
            if type(n) is not int or not 8<=n<=64 or n%4:raise ValueError("Cylinder segments must be a multiple of four, 8..64")
            m=Manifold.cylinder(number(r["height"]),number(r["radius"]),-1,n,True)
        elif op in ("ellipsoid","frustum"):
            n=r["segments"]
            if type(n)is not int or not 8<=n<=48 or n%4:raise ValueError("Explicit curved mesh resolution must be a multiple of four, 8..48")
            if op=="ellipsoid":m=Manifold.sphere(1.,n).scale(vec(r["radii"],True))
            else:
                a,b=r["radius_bottom"],r["radius_top"]
                if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=100 for x in (a,b)) or max(a,b)<=0:raise ValueError("Invalid taper radii")
                m=Manifold.cylinder(number(r["height"]),a,b,n,True)
        elif op=="translate":m=build(r["input"]).translate(vec(r["offset"]))
        elif op=="rotate":m=build(r["input"]).rotate(vec(r["degrees_xyz"]))
        elif op=="scale":m=build(r["input"]).scale(vec(r["factors"],True))
        elif op=="mirror":
            normal=vec(r["normal"]);point=vec(r["point"]);length=math.hypot(*normal)
            if length<=1e-12:raise ValueError("Mirror plane requires nonzero normal")
            unit=[x/length for x in normal]
            m=build(r["input"]).translate([-x for x in point]).mirror(unit).translate(point)
        elif op in ("linear_pattern","circular_pattern"):
            n=r["count"]
            if type(n)is not int or not 2<=n<=32:raise ValueError("Pattern count")
            body=build(r["input"])
            if body.num_tri()*n>25000:raise ValueError("Pattern exceeds mesh budget")
            if op=="linear_pattern":
                step=vec(r["step"])
                if not any(step):raise ValueError("Zero pattern step")
                instances=[body.translate([x*i for x in step]) for i in range(n)]
            else:
                center=vec(r["center"]);axis=r["axis"];sweep=r["sweep_degrees"]
                if axis not in ("x","y","z") or type(sweep) not in (int,float) or not math.isfinite(sweep) or not 0<abs(sweep)<=360:raise ValueError("Invalid pattern rotation")
                if abs(sweep)==360:denominator=n
                else:denominator=n-1
                instances=[]
                for i in range(n):
                    angles=[0.,0.,0.];angles["xyz".index(axis)]=sweep*i/denominator
                    instances.append(body.translate([-x for x in center]).rotate(angles).translate(center))
            m=instances[0]
            for v in instances[1:]:m=m+v
        else:
            ids=r["inputs"]
            if not isinstance(ids,list) or not 2<=len(ids)<=8 or len(set(ids))!=len(ids):raise ValueError("Invalid Boolean operands")
            meshes=[build(x) for x in ids];m=meshes[0]
            for v in meshes[1:]:m=m+v if op=="union" else m-v if op=="subtract" else m^v
            before=meshes[0].volume();after=m.volume()
            delta=after-before
            tolerance=1e-9*max(abs(before),abs(after),1e-12)
            effect={"first_operand_volume":before,"result_volume":after,"signed_volume_change":delta,"status":"no_measurable_volume_change" if abs(delta)<=tolerance else "volume_changed","note":"Volume change is not geometric correctness; redundant operands may be intentional."}
        if m.is_empty() or not math.isfinite(m.volume()) or m.volume()<=0 or m.num_tri()>25000:raise ValueError("Empty or invalid CAD feature "+k)
        receipts.append({"id":k,"op":op,"volume":m.volume(),"triangles":m.num_tri(),**({"boolean_effect":effect} if effect is not None else {})})
        visiting.remove(k);cache[k]=m
        return m
    result={}
    for k in roots:
        m=build(k);mesh=m.to_mesh()
        v=np.asarray(mesh.vert_properties)[:,:3];f=np.asarray(mesh.tri_verts)
        if not np.isfinite(v).all() or len(v)>25000:raise ValueError("Mesh budget")
        edges=Counter(tuple(sorted((int(t[i]),int(t[(i+1)%3])))) for t in f for i in range(3))
        if any(n!=2 for n in edges.values()):raise ValueError("Nonmanifold mesh edge incidence")
        orientation=mesh_orientation_receipt(v,f,m.volume())
        result[k]={"orientation":orientation,"vertices":v.tolist(),"triangles":f.tolist(),"volume":m.volume(),"bounds":list(m.bounding_box()),"closed_edge_incidence":True,"topology":mesh_topology(v,f)}
    if set(cache)!=set(by):raise ValueError("Unconsumed construction features")
    return {"roots":result,"receipts":receipts,"scientific_certification":False}


def compile_cad_parts(raw):
    """Opt-in data-only feature trees expanded to existing isolated mesh calls.
    The worker contract and code budgets remain unchanged. Z-up CAD becomes
    Y-up scene geometry by a proper rotation, not a reflection.
    """
    import copy,json,re
    data=copy.deepcopy(raw);receipts=[]
    for p in data.get("parts",[]):
        tree=p.pop("cad_tree",None)
        if tree is None:continue
        if p.get("helper") or p.get("module_code","").strip() or p.get("shapes"):
            raise ValueError("CAD tree must be the sole geometry for its physical owner")
        color=tree.pop("color","#8fa5ba")
        if not isinstance(color,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",color):raise ValueError("Invalid CAD material")
        result=compile_tree(tree)
        calls=[];root_receipts=[]
        for k,m in result["roots"].items():
            xyz=[[round(x,6),round(z,6),round(-y,6)] for x,y,z in m["vertices"]]
            faces=m["triangles"]
            # Quantization for the existing code-size budget must not collapse
            # an edge or triangle in the exported mesh.
            for ia,ib,ic in faces:
                a,b,c=xyz[ia],xyz[ib],xyz[ic]
                u=[b[q]-a[q] for q in range(3)];v=[c[q]-a[q] for q in range(3)]
                cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
                if math.hypot(*cross)<=1e-16:raise ValueError("CAD mesh export quantization collapsed a triangle")
            feature=next(r for r in tree["features"] if r["id"]==k)
            if feature["op"] in ("elliptic_loft","elliptic_loft_smooth"):
                args=json.dumps([feature["sections"],feature["segments"],feature["subdivisions"],color],separators=(",",":"))
                calls.append(("api.ellipticLoftSmooth(" if feature["op"]=="elliptic_loft_smooth" else "api.ellipticLoft(")+args[1:-1]+");")
            else:
                args=json.dumps([xyz,faces,color],separators=(",",":"))
                calls.append("api.indexedMesh("+args[1:-1]+");")
            root_receipts.append({"root":k,"vertices":len(xyz),"triangles":len(faces),"topology":m["topology"],"volume":m["volume"],"serialized_chars":len(calls[-1])})
        code="".join(calls)
        if len(code)>5000:raise ValueError("Compiled CAD mesh needs "+str(len(code))+" chars; 5000 available. Root mesh budgets: "+json.dumps(root_receipts,separators=(",",":"))[:1200])
        p["shapes"]=[];p["module_code"]=code
        receipts.append({"component_id":p["id"],"feature_receipts":result["receipts"],"root_mesh_receipts":root_receipts,"module_chars":len(code),"coordinate_transform":"CAD (x,y,z) -> scene (x,z,-y)","scientific_certification":False})
    return data,receipts


def mesh_topology(vertices,triangles):
    """Indexed surface topology, not a claim of scientific fidelity."""
    from collections import defaultdict
    adjacency=defaultdict(set);counts=Counter()
    for face in triangles:
        a,b,c=map(int,face)
        if len({a,b,c})!=3 or min(a,b,c)<0 or max(a,b,c)>=len(vertices):raise ValueError("Invalid topology triangle")
        for x,y in ((a,b),(b,c),(c,a)):
            adjacency[x].add(y);adjacency[y].add(x);counts[tuple(sorted((x,y)))]+=1
    seen=set();components=[]
    for start in sorted(adjacency):
        if start in seen:continue
        stack=[start];group=set()
        while stack:
            k=stack.pop()
            if k in group:continue
            group.add(k);stack.extend(adjacency[k]-group)
        seen.update(group)
        edges=[e for e in counts if e[0] in group]
        face_count=sum(int(f[0]) in group for f in triangles)
        chi=len(group)-len(edges)+face_count
        closed=all(counts[e]==2 for e in edges)
        components.append({"vertices":len(group),"edges":len(edges),"faces":face_count,"euler_characteristic":chi,"closed_edge_incidence":closed,"genus_if_closed_orientable_manifold":(2-chi)//2 if closed and chi<=2 and (2-chi)%2==0 else None})
    return {"surface_component_count":len(components),"unused_vertex_count":len(vertices)-len(seen),"components":components,"scope":"indexed topology, not semantic verification"}


def mesh_orientation_receipt(vertices,triangles,kernel_volume):
    """Independently audit directed edge consistency and signed volume.
    Closed edge counts alone do not establish consistent winding."""
    import numpy as np
    v=np.asarray(vertices,dtype=float);f=np.asarray(triangles,dtype=int)
    from collections import Counter
    directed=Counter((int(a),int(b)) for t in f for a,b in zip(t,(t[1],t[2],t[0])))
    inconsistent=sum(1 for a,b in {tuple(sorted(e)) for e in directed} if directed[a,b]!=1 or directed[b,a]!=1)
    origin=v.mean(axis=0);p=v[f]-origin
    signed=float(np.einsum("ij,ij->i",p[:,0],np.cross(p[:,1],p[:,2])).sum()/6)
    err=abs(signed-kernel_volume)
    return {"inconsistent_directed_edges":inconsistent,"signed_volume":signed,"kernel_volume_difference":err,"status":"consistent_positive_winding" if not inconsistent and signed>0 and err<=1e-5*max(kernel_volume,1e-12) else "winding_or_volume_mismatch","scientific_certification":False}


def elliptic_loft_arrays(sections,segments,subdivisions,smooth=False):
    """Explicit axial elliptical sections; interpolate parameters linearly.
    The CAD and browser use the same construction, no guessed anatomy."""
    if type(segments) is not int or not 12<=segments<=96 or type(subdivisions) is not int or not 1<=subdivisions<=8 or not isinstance(sections,list) or not 2<=len(sections)<=16:raise ValueError("Elliptic loft budget")
    for s in sections:
        if not isinstance(s,list) or len(s)!=5 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100 for v in s) or min(s[3:])<=0:raise ValueError("Section requires finite [z,cx,cy,rx,ry]")
    if any(a[0]>=b[0] for a,b in zip(sections,sections[1:])):raise ValueError("Ordered axial sections")
    # Monotone cubic Hermite on each explicit parameter vs axial distance.
    # Match all supplied sections and prevent overshooting each interval.
    h=[b[0]-a[0] for a,b in zip(sections,sections[1:])]
    slopes=[[ (sections[i+1][k]-sections[i][k])/h[i] for k in range(1,5)] for i in range(len(h))]
    derivatives=[slopes[0]]
    for i in range(1,len(sections)-1):
        a,b=slopes[i-1],slopes[i];w1=2*h[i]+h[i-1];w2=h[i]+2*h[i-1]
        derivatives.append([(w1+w2)/(w1/x+w2/y) if x*y>0 else 0. for x,y in zip(a,b)])
    derivatives.append(slopes[-1])
    rings=[]
    for i,(a,b) in enumerate(zip(sections,sections[1:])):
        for j in range(subdivisions):
            t=j/subdivisions
            if not smooth:rings.append([x+(y-x)*t for x,y in zip(a,b)]);continue
            vals=[a[0]+h[i]*t]
            for k in range(1,5):
                v=(2*t**3-3*t**2+1)*a[k]+(t**3-2*t**2+t)*h[i]*derivatives[i][k-1]+(-2*t**3+3*t**2)*b[k]+(t**3-t**2)*h[i]*derivatives[i+1][k-1]
                vals.append(v)
            rings.append(vals)
    rings.append(sections[-1])
    if len(rings)*segments>12000:raise ValueError("Loft vertex budget")
    verts=[[cx+rx*math.cos(2*math.pi*i/segments),cy+ry*math.sin(2*math.pi*i/segments),z] for z,cx,cy,rx,ry in rings for i in range(segments)]
    faces=[]
    for j in range(len(rings)-1):
        a=j*segments;b=(j+1)*segments
        for i in range(segments):
            n=(i+1)%segments;faces.extend([[a+i,a+n,b+n],[a+i,b+n,b+i]])
    end=(len(rings)-1)*segments
    for i in range(1,segments-1):faces.extend([[0,i+1,i],[end,end+i,end+i+1]])
    return verts,faces

def build_elliptic_loft(r):
    import numpy as np
    from manifold3d import Mesh,Manifold
    v,f=elliptic_loft_arrays(r["sections"],r["segments"],r["subdivisions"],r["op"]=="elliptic_loft_smooth")
    return Manifold(Mesh(vert_properties=np.asarray(v,np.float32),tri_verts=np.asarray(f,np.uint32)))
