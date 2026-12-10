"""Isolated source acquisition probe. No application routing or lesson changes.
PubChem computed conformers are static molecular geometry, not reaction dynamics.
"""
import hashlib, json, re, sys, time, math
from pathlib import Path
from urllib.parse import quote
import httpx
import numpy as np
import trimesh
from rdkit import Chem
from app.external_reference import ExternalDiscovery,public_query

def write(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")

def fetch_pubchem(path,params=None):
    if not path.startswith("/rest/pug/compound/"):
        raise ValueError("Invalid PubChem route")
    url="https://pubchem.ncbi.nlm.nih.gov"+path
    with httpx.Client(timeout=30,follow_redirects=False,trust_env=False) as client:
        with client.stream("GET",url,params=params) as r:
            r.raise_for_status()
            chunks=[]; size=0
            for chunk in r.iter_bytes():
                size+=len(chunk)
                if size>2_000_000:raise ValueError("Molecular response exceeds limit")
                chunks.append(chunk)
            return b"".join(chunks)

def parse_molecule(raw,cid):
    if len(raw)>2_000_000:raise ValueError("Molecular record too large")
    text=raw.decode("utf-8",errors="strict")
    records=[s for s in text.split("$$$$") if s.strip()]
    if len(records)!=1:raise ValueError("Expected exactly one source conformer")
    mol=Chem.MolFromMolBlock(records[0].split("\n>")[0],sanitize=True,removeHs=False,strictParsing=True)
    if mol is None or mol.GetNumAtoms()<2 or mol.GetNumAtoms()>200 or mol.GetNumConformers()!=1:
        raise ValueError("Unsupported or invalid molecular graph")
    conf=mol.GetConformer()
    if not conf.Is3D():raise ValueError("No source 3D conformer")
    xyz=np.asarray(conf.GetPositions(),float)
    if xyz.shape!=(mol.GetNumAtoms(),3) or not np.isfinite(xyz).all() or np.max(np.abs(xyz))>10000:raise ValueError("Invalid atomic positions")
    atoms=[{"id":f"atom_{a.GetIdx()}","element":a.GetSymbol(),"atomic_number":a.GetAtomicNum(),"formal_charge":a.GetFormalCharge(),"position_angstrom":xyz[a.GetIdx()].tolist()} for a in mol.GetAtoms()]
    bonds=[]
    for b in mol.GetBonds():
        i,j=b.GetBeginAtomIdx(),b.GetEndAtomIdx()
        length=float(np.linalg.norm(xyz[j]-xyz[i]))
        if not .2<=length<=10:raise ValueError("Invalid bond geometry")
        bonds.append({"id":f"bond_{b.GetIdx()}","atoms":[i,j],"order":b.GetBondTypeAsDouble(),"aromatic":b.GetIsAromatic(),"length_angstrom":length})
    if not bonds:raise ValueError("No molecular bonds")
    return {"cid":cid,"atoms":atoms,"bonds":bonds,"formal_charge":Chem.GetFormalCharge(mol),"source_sha256":hashlib.sha256(raw).hexdigest(),"source_url":f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}","scope":"Computed source conformer; no simulated reaction or electron density."}

# Standard illustrative colors. The source record supplies positions and connectivity,
# not a colored mesh or atomic electron cloud.
PALETTE={1:[235,235,235,255],6:[65,65,65,255],7:[52,89,220,255],8:[218,54,46,255],9:[81,182,86,255],15:[245,140,28,255],16:[230,199,42,255],17:[57,160,72,255]}
def render_geometry(record,dest):
    xyz=np.array([a["position_angstrom"] for a in record["atoms"]]); center=xyz.mean(axis=0)
    pts=xyz-center
    scene=trimesh.Scene(); nodes=[]
    for i,a in enumerate(record["atoms"]):
        radius=.14 if a["atomic_number"]==1 else .24
        mesh=trimesh.creation.icosphere(subdivisions=2,radius=radius)
        mesh.visual.vertex_colors=PALETTE.get(a["atomic_number"],[140,145,150,255])
        mesh.apply_translation(pts[i])
        scene.add_geometry(mesh,node_name=a["id"],geom_name=a["id"]);nodes.append(a["id"])
    for b in record["bonds"]:
        i,j=b["atoms"]
        # Single cylinder represents graph connectivity; actual bond order remains metadata.
        mesh=trimesh.creation.cylinder(radius=.065,segment=np.array([pts[i],pts[j]]),sections=12)
        mesh.visual.vertex_colors=[155,155,155,255]
        scene.add_geometry(mesh,node_name=b["id"],geom_name=b["id"]);nodes.append(b["id"])
    glb=scene.export(file_type="glb")
    imported=trimesh.load(__import__("io").BytesIO(glb),file_type="glb",force="scene",process=False)
    if set(imported.graph.nodes_geometry)!=set(nodes):raise ValueError("Lost independently addressable molecular nodes")
    (dest/"model.glb").write_bytes(glb)
    record.update(geometry_sha256=hashlib.sha256(glb).hexdigest(),node_count=len(nodes),presentation="Illustrative ball-and-stick. Cylinder count does not depict bond multiplicity; actual orders retained in metadata.",source_center_angstrom=center.tolist())
    write(dest/"receipt.json",record)
    # Source-coordinate projection, not a screenshot of DÉCLIC.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig=plt.figure(figsize=(7,6));ax=fig.add_subplot(projection="3d")
    for b in record["bonds"]:
        i,j=b["atoms"];ax.plot(*pts[[i,j]].T,color="0.55",linewidth=3)
    for i,a in enumerate(record["atoms"]):
        color=np.array(PALETTE.get(a["atomic_number"],[140,145,150,255]))/255
        ax.scatter(*pts[i],s=160 if a["atomic_number"]==1 else 350,color=color,edgecolors="0.25")
        ax.text(*pts[i],a["element"]+" "+str(i+1),fontsize=8)
    span=max(float(np.ptp(pts,axis=0).max()),1.)*.65
    for setter in (ax.set_xlim,ax.set_ylim,ax.set_zlim):setter(-span,span)
    ax.set_box_aspect((1,1,1));ax.set_axis_off();ax.set_title("PubChem CID "+str(record["cid"])+" — source conformer, static preview")
    fig.savefig(dest/"preview.png",dpi=140,bbox_inches="tight");plt.close(fig)

def molecule(name,dest):
    query=public_query(name)
    raw=fetch_pubchem("/rest/pug/compound/name/"+quote(query,safe="")+"/cids/JSON")
    cids=json.loads(raw)["IdentifierList"]["CID"]
    if len(cids)!=1 or type(cids[0])!=int or cids[0]<=0:raise ValueError("Compound name is ambiguous or unavailable")
    cid=cids[0];time.sleep(.3)
    data=fetch_pubchem(f"/rest/pug/compound/cid/{cid}/SDF",{"record_type":"3d"})
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"source.sdf").write_bytes(data)
    result=parse_molecule(data,cid)
    result["query"]=query
    render_geometry(result,dest)
    return {"cid":cid,"atoms":len(result["atoms"]),"bonds":len(result["bonds"]),"nodes":result["node_count"],"source_url":result["source_url"]}

def anatomy(names,dest):
    # Benchmark names are inputs, not provider routing rules.
    d=ExternalDiscovery();selected=[];missing=[];queries=[]
    for name in names:
        result=d.search(name,"atlas")
        queries.append({"query":name,"result":result})
        hits=[r for r in result["external_models"] if r["name"].casefold()==name.casefold()]
        if len(hits)==1:selected.append(hits[0]["id"])
        else:missing.append({"name":name,"errors":result["source_errors"],"exact_matches":len(hits)})
    dest.mkdir(parents=True,exist_ok=True);write(dest/"search.json",queries)
    if not selected:return {"status":"unavailable","missing":missing}
    inspected=d.inspect(list(dict.fromkeys(selected)))
    write(dest/"inspection.json",inspected)
    inv=d.load(inspected["id"],dest)
    receipt=inv["retrieval"]
    return {"status":"partial" if missing else "retrieved","components":[c["name"] for c in receipt["components"]],"missing":missing,"surface_ownership":receipt["surface_ownership"],"appearance":receipt["appearance"]}

def self_test():
    # Synthetic records are parser fixtures only; never presented as retrieved results.
    from rdkit.Chem import AllChem
    m=Chem.AddHs(Chem.MolFromSmiles("O"))
    if AllChem.EmbedMolecule(m,randomSeed=17)!=0:raise AssertionError("Fixture embed failed")
    raw=(Chem.MolToMolBlock(m)+"\n$$$$\n").encode()
    r=parse_molecule(raw,0)
    assert len(r["atoms"])==3 and len(r["bonds"])==2
    for bad in [b"not SDF",raw+raw]:
        try:parse_molecule(bad,0)
        except ValueError:pass
        else:raise AssertionError("Malformed record accepted")
    print("Parser fixture: valid graph retained, malformed and multi-record input rejected",flush=True)

def main():
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
    self_test()
    report={}
    cases=[("heart",lambda p:anatomy(["right atrium","left atrium","right ventricle","left ventricle","tricuspid valve","mitral valve","aortic valve","pulmonary valve"],p)),
           ("renal",lambda p:anatomy(["left kidney","right kidney","nephron","glomerulus","loop of Henle"],p)),
           ("lung",lambda p:anatomy(["left lung","right lung","trachea","bronchus","alveolar sac"],p))]
    cases += [(name,lambda p,n=name:molecule(n,p)) for name in ("water","ammonia","methane","benzene","ethanol")]
    for name,call in cases:
        try:report[name]=call(out/name)
        except Exception as exc:report[name]={"status":"error","type":type(exc).__name__,"reason":str(exc)[:500]}
        write(out/"report.json",report)
        print(name,json.dumps(report[name],ensure_ascii=False),flush=True)
    print("Acquisition evidence only; not an autonomous PDF lesson or physiological/molecular simulation.",flush=True)

if __name__=="__main__":main()
