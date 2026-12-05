"""Variable cross-section surface construction with parallel-transport frames.
Generic procedural shape operator; no anatomical template or inferred depth.
"""
import math
import numpy as np
def tube(points,radii,sides=16):
    p=np.asarray(points,float);r=np.asarray(radii,float)
    if p.ndim!=2 or p.shape[1]!=3 or len(p)<2 or r.shape!=(len(p),2) or not np.isfinite(p).all() or not np.isfinite(r).all() or np.any(r<=0) or not 3<=sides<=64 or len(p)>512:raise ValueError("invalid section contract")
    delta=np.diff(p,axis=0);length=np.linalg.norm(delta,axis=1)
    if np.any(length<1e-8):raise ValueError("duplicate section")
    d=delta/length[:,None];t=np.vstack([d[0],d[:-1]+d[1:],d[-1]])
    if np.any(np.linalg.norm(t,axis=1)<1e-8):raise ValueError("reversing tangent")
    t/=np.linalg.norm(t,axis=1)[:,None]
    axis=np.eye(3)[np.argmin(np.abs(t[0]))];n=axis-np.dot(axis,t[0])*t[0];n/=np.linalg.norm(n)
    verts=[]
    for i in range(len(p)):
        if i:
            # Minimal rotation of the previous frame from tangent i-1 to i.
            v=np.cross(t[i-1],t[i]);s=np.linalg.norm(v);co=np.dot(t[i-1],t[i])
            if co < -1+1e-8:raise ValueError("ambiguous antiparallel frame")
            if s>1e-10:
                k=v/s;n=n*co+np.cross(k,n)*s+k*np.dot(k,n)*(1-co)
            n-=np.dot(n,t[i])*t[i];n/=np.linalg.norm(n)
        b=np.cross(t[i],n)
        for j in range(sides):
            a=2*math.pi*j/sides;verts.append(p[i]+r[i,0]*math.cos(a)*n+r[i,1]*math.sin(a)*b)
    faces=[]
    for i in range(len(p)-1):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides;c=b+sides;d=a+sides
            faces.extend([[a,b,c],[a,c,d]])
    return np.asarray(verts),np.asarray(faces,int)
def demo(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    import json
    from pathlib import Path
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    u=np.linspace(0,1,45);examples={
    "curved-variable-section":(np.c_[2*u,np.sin(np.pi*u),.2*np.sin(2*np.pi*u)],np.c_[.10+.14*np.sin(np.pi*u),.08+.10*np.sin(np.pi*u)]),
    "continuous-return-path":(np.c_[np.cos(np.pi*u),np.sin(np.pi*u),u*.1],np.c_[.08+.02*u,.07+.03*u]),
    "asymmetric-tapered-volume":(np.c_[.1*np.sin(np.pi*u),2*u,.15*u*u],np.c_[.04+.45*np.sin(np.pi*u),.03+.30*np.sin(np.pi*u)])}
    report={}
    for name,(p,r) in examples.items():
        v,f=tube(p,r);s=16
        error=max(float(np.linalg.norm(v[i*s:(i+1)*s].mean(axis=0)-p[i])) for i in range(len(p)))
        assert error<1e-10 and np.isfinite(v).all()
        incidence={}
        for a,b,c in f:
            for x,y in ((a,b),(b,c),(c,a)):
                k=tuple(sorted((int(x),int(y))));incidence[k]=incidence.get(k,0)+1
        assert max(incidence.values())==2 and sum(x==1 for x in incidence.values())==2*s
        fig=plt.figure(figsize=(6,5));ax=fig.add_subplot(projection="3d")
        ax.add_collection3d(Poly3DCollection(v[f],facecolor="#b47770",edgecolor="none"))
        lo=v.min(axis=0);hi=v.max(axis=0);center=(lo+hi)/2;rad=max(hi-lo)/2+.05
        ax.set(xlim=(center[0]-rad,center[0]+rad),ylim=(center[1]-rad,center[1]+rad),zlim=(center[2]-rad,center[2]+rad));ax.set_box_aspect((1,1,1));ax.set_axis_off();ax.set_title(name+" — generic procedural surface");fig.savefig(out/(name+".png"),dpi=140);plt.close(fig)
        report[name]={"vertices":len(v),"triangles":len(f),"centerline_error":error,"boundary_edges":2*s,"scope":"open surface, not anatomy or collision validated"}
    (out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=="__main__":
    import sys
    demo(sys.argv[1])
