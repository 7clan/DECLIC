"""Solve explicit coincident port translations only, before motion generation."""
from math import dist,isfinite
from .structural_scene3d import Graph,order

def linear(a,b):
    n=len(b)
    m=[list(row)+[v] for row,v in zip(a,b)]
    for i in range(n):
        j=max(range(i,n),key=lambda k:abs(m[k][i]))
        if abs(m[j][i])<1e-10:raise ValueError("Unconstrained translation system")
        m[i],m[j]=m[j],m[i];v=m[i][i];m[i]=[x/v for x in m[i]]
        for j in range(n):
            if j==i:continue
            v=m[j][i];m[j]=[x-v*y for x,y in zip(m[j],m[i])]
    return [row[-1] for row in m]

def solve_ports(graph,contract,measured,fixed_ids=()):
    zero=[0.,0.,0.]
    parts={p.id:p for p in graph.parts};frames={f["id"]:f for f in measured.get("rest_frames",[])}
    if graph.motion_code.strip() or any(p.attachment for p in graph.parts):raise ValueError("Solve before motion and without attachment snapping")
    if len(frames)!=len(parts) or any(len(frames.get(k,{}).get("matrix_world",[]))!=16 for k in parts):raise ValueError("Missing measured transforms")
    anchors={(a["component_id"],a["id"]):a for a in measured.get("anchors",[])}
    edges=[];skipped=[]
    for it in contract.get("interfaces",[]):
        if it["relation"]!="coincident":continue
        ports=it["ports"];a,b=[anchors.get((p["owner"],p["anchor_id"])) for p in ports]
        # Never move components based on imaginary or unmeasured mesh endpoints.
        if not a or not b or not a.get("within_local_aabb") or not b.get("within_local_aabb"):
            skipped.append({"id":it["id"],"reason":"missing or out-of-bounds measured port"});continue
        edges.append((a["component_id"],b["component_id"],[x-y for x,y in zip(a["world_point"],b["world_point"])],it["tolerance"],it["id"]))
    if not edges:return graph,{"status":"no_eligible_contacts","skipped":skipped}
    neighbors={}
    for a,b,*_ in edges:neighbors.setdefault(a,set()).add(b);neighbors.setdefault(b,set()).add(a)
    delta={};roots=[];remaining=set(neighbors)
    while remaining:
        group={min(remaining)};queue=list(group)
        for k in queue:
            for j in sorted(neighbors[k]-group):group.add(j);queue.append(j)
        remaining-=group
        fixed=set(fixed_ids)&group
        if not fixed:
            fixed={min(group,key=lambda k:(parts[k].parent_id is not None,k))}
            roots.extend(sorted(fixed))
        free=sorted(group-fixed);idx={k:i for i,k in enumerate(free)};n=len(free)
        A=[[0.]*n for _ in free];B=[[0.]*n for _ in range(3)]
        for a,b,d,tol,i in edges:
            if a not in group:continue
            terms=[(idx[k],s) for k,s in ((a,-1),(b,1)) if k in idx]
            for i,s in terms:
                for j,v in terms:A[i][j]+=s*v
                for axis in range(3):B[axis][i]+=s*d[axis]
        solutions=[linear(A,v) for v in B] if n else [[],[],[]]
        for k in group:delta[k]=[solutions[j][idx[k]] for j in range(3)] if k in idx else zero[:]
    residuals=[{"id":i,"before":dist(d,zero),"predicted_after":dist([delta[b][j]-delta[a][j] for j in range(3)],d),"tolerance":tol} for a,b,d,tol,i in edges]
    if any(x["predicted_after"]>x["tolerance"] for x in residuals):
        return graph,{"status":"inconsistent_constraints","residuals":residuals,"skipped":skipped}
    if any(not isfinite(v) or abs(v)>100 for d in delta.values() for v in d):raise ValueError("Unbounded translation")
    data=graph.model_dump(mode="json");rows={p["id"]:p for p in data["parts"]}
    # A child's requested world displacement is independent of its parent's.
    # Convert the difference back to its parent-local coordinate system.
    for k in order(parts,lambda k:[parts[k].parent_id] if parts[k].parent_id else []):
        parent=parts[k].parent_id;pd=delta.get(parent,zero)
        if k not in delta:delta[k]=pd[:]
        if k in fixed_ids and dist(delta[k],zero)>1e-8:raise ValueError("Inherited motion of fixed component")
        w=[a-b for a,b in zip(delta[k],pd)]
        if parent:
            m=frames[parent]["matrix_world"]
            local=[sum(m[j*4+i]*w[i] for i in range(3)) for j in range(3)]
        else:local=w
        rows[k]["local_offset"]=[a+b for a,b in zip(rows[k]["local_offset"],local)]
    out=Graph.model_validate(data)
    return out,{"status":"candidate","residuals":residuals,"world_translations":delta,"chosen_fixed_roots":roots,"explicit_fixed_ids":list(fixed_ids),"skipped":skipped}
