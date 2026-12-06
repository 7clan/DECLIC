"""Generic local reference-mesh retrieval. Exact atlas names only; no network at inference."""
import csv,hashlib,json,re,zipfile,sys,time
from pathlib import Path
import numpy as np

def norm(s):return " ".join(re.findall(r"[a-z0-9]+",s.lower()))
def index(path):
    with open(path,encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f,delimiter="\t"))
    assert rows and {"concept id","representation id","en"}<=rows[0].keys()
    result={}
    for row in rows:result.setdefault(norm(row["en"]),[]).append(row)
    return result
def parse_obj(data):
    v=[];tri=[]
    for line in data.decode("utf-8",errors="replace").splitlines():
        s=line.split()
        if not s:continue
        if s[0]=="v":v.append([float(x) for x in s[1:4]])
        elif s[0]=="f":
            ids=[int(x.split("/")[0]) for x in s[1:]]
            ids=[i-1 if i>0 else len(v)+i for i in ids]
            for j in range(1,len(ids)-1):tri.append([ids[0],ids[j],ids[j+1]])
    v=np.asarray(v,float);tri=np.asarray(tri,int)
    assert v.ndim==2 and v.shape[1]==3 and tri.ndim==2 and tri.shape[1]==3
    assert np.isfinite(v).all() and tri.min()>=0 and tri.max()<len(v)
    return v,tri
def retrieve(catalog,archive,names,elements):
    result=[];missing=[]
    with zipfile.ZipFile(archive) as z:
        members={Path(p).stem.lower():p for p in z.namelist() if p.lower().endswith(".obj")}
        for name in names:
            rows=catalog.get(norm(name),[])
            if len(rows)!=1:missing.append({"name":name,"reason":"no unique exact atlas match"});continue
            row=rows[0];ids=sorted(elements.get(row["concept id"],set()))
            if not ids:missing.append({"name":name,"reason":"no element mapping"});continue
            absent=[i for i in ids if i.lower() not in members]
            if absent:missing.append({"name":name,"reason":"missing mapped element mesh","elements":absent});continue
            vs=[];ts=[];hashes={};offset=0
            for i in ids:
                raw=z.read(members[i.lower()]);v,t=parse_obj(raw)
                hashes[i]=hashlib.sha256(raw).hexdigest();vs.append(v);ts.append(t+offset);offset+=len(v)
            result.append({"name":name,"concept_id":row["concept id"],"representation_id":row["representation id"],"sha256":hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),"element_hashes":hashes,"vertices":np.concatenate(vs),"faces":np.concatenate(ts)})
    return result,missing
def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    catalog=index(sys.argv[1]);archive=sys.argv[2];out=Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True)
    groups=json.loads(Path(sys.argv[4]).read_text())
    from collections import defaultdict
    elements=defaultdict(set)
    with open(sys.argv[5],encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f,delimiter="\t"):elements[row["concept id"]].add(row["element file id"])
    (out/"archive-members.json").write_text(json.dumps({"element_map_count":len(elements),"archive_members":zipfile.ZipFile(archive).namelist()},indent=2))
    report={"source":"BodyParts3D 4.0 PART-OF archive","attribution":"BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International","license":"https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html","archive_sha256":hashlib.sha256(Path(archive).read_bytes()).hexdigest(),"catalogue_sha256":hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest(),"cases":{},"scope":"static reference mesh preview, not generated lesson or physiology"}
    for group,names in groups.items():
        start=time.perf_counter();meshes,missing=retrieve(catalog,archive,names,elements)
        if not meshes:report["cases"][group]={"missing":missing,"meshes":[]};continue
        allv=np.concatenate([m["vertices"] for m in meshes]);lo=allv.min(axis=0);hi=allv.max(axis=0);center=(lo+hi)/2;scale=max(hi-lo)
        assert scale>0
        # One common affine transform preserves source-relative coordinates.
        receipts=[]
        fig=plt.figure(figsize=(9,4.5))
        for col,(elev,azim) in enumerate(((10,-90),(20,35))):
            ax=fig.add_subplot(1,2,col+1,projection="3d")
            for j,m in enumerate(meshes):
                v=(m["vertices"]-center)/scale;t=m["faces"]
                ax.add_collection3d(Poly3DCollection(v[t],facecolor=plt.get_cmap("tab10")(j%10),edgecolor="none",alpha=.83))
                if col==0:receipts.append({k:m[k] for k in ("name","concept_id","representation_id","sha256","element_hashes")}|{"vertices":len(v),"triangles":len(t),"bbox":[v.min(axis=0).tolist(),v.max(axis=0).tolist()]})
            ax.set(xlim=(-.55,.55),ylim=(-.55,.55),zlim=(-.55,.55));ax.set_box_aspect((1,1,1));ax.view_init(elev,azim);ax.set_axis_off()
        fig.suptitle(group+" — reference anatomy (not simulated)")
        fig.text(.02,.01,report["attribution"],fontsize=7);fig.savefig(out/(group+".png"),dpi=140);plt.close(fig)
        from atlas_glb import export_glb
        package=export_glb(out/(group+".glb"),meshes,center,scale,report["attribution"])
        report["cases"][group]={"mesh_package":package,"meshes":receipts,"missing":missing,"shared_center":center.tolist(),"shared_scale":float(scale),"seconds":time.perf_counter()-start}
    (out/"atlas-report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    assert any(c["meshes"] for c in report["cases"].values()),"No real source meshes retrieved"
if __name__=="__main__":main()
