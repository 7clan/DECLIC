"""PubChem acquisition using the validated probe parser and existing static mesh adapter.
No reaction simulation or cross-compound coordinate mixing.
"""
import json,time,hashlib
from pathlib import Path
from urllib.parse import quote
import numpy as np
import trimesh
from app.external_reference import public_query,export_static
from scripts.specialist_acquisition_probe import fetch_pubchem,parse_molecule,PALETTE

class MolecularDiscovery:
    def __init__(self):
        self.seen={};self.inspected={}
    def search(self,query):
        q=public_query(query)
        payload=json.loads(fetch_pubchem("/rest/pug/compound/name/"+quote(q,safe="")+"/cids/JSON"))
        cids=payload["IdentifierList"]["CID"]
        if not isinstance(cids,list) or len(cids)!=1 or type(cids[0]) is not int or cids[0]<=0:
            return {"candidates":[],"scope":"Ambiguous or unavailable compound name; refine the query."}
        cid=cids[0];mid="pubchem:"+str(cid)
        row={"id":mid,"cid":cid,"name":q,"source":"PubChem","source_url":f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}","kind":"static"}
        self.seen[mid]=row
        return {"candidates":[row],"scope":"Unique compound identity; inspect before retrieving computed 3D conformer."}
    def inspect(self,mid):
        if mid not in self.seen:raise ValueError("Inspect an exact returned compound ID")
        row=self.seen[mid]
        time.sleep(.25)
        raw=fetch_pubchem(f"/rest/pug/compound/cid/{row['cid']}/SDF",{"record_type":"3d"})
        record=parse_molecule(raw,row["cid"])
        self.inspected[mid]=(raw,record)
        return {"id":mid,"source_url":row["source_url"],"atoms":record["atoms"],"bonds":record["bonds"],"scope":"Computed static conformer; bond orders and coordinates retained. No reaction, electron density or molecular dynamics."}
    def load(self,mid,dest):
        if mid not in self.inspected:raise ValueError("Inspect compound conformer before load")
        raw,record=self.inspected[mid]
        dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
        (dest/"source.sdf").write_bytes(raw)
        (dest/"molecule.json").write_text(json.dumps(record,ensure_ascii=False,allow_nan=False))
        xyz=np.asarray([a["position_angstrom"] for a in record["atoms"]],float)
        data=[];source_hash=record["source_sha256"]
        base={"source":"PubChem","source_url":record["source_url"],"license":"https://pubchem.ncbi.nlm.nih.gov/docs/data-sources","attribution":"PubChem (NCBI/NLM), computed Compound conformer; consult source record and data terms."}
        def add(id,name,mesh,color):
            data.append((dict(base,id=mid+":"+id,name=name,presentation_color=color),np.asarray(mesh.vertices),np.asarray(mesh.faces),{"source_sdf":source_hash}))
        for i,a in enumerate(record["atoms"]):
            mesh=trimesh.creation.icosphere(subdivisions=2,radius=.14 if a["atomic_number"]==1 else .24)
            mesh.apply_translation(xyz[i])
            add(a["id"],f"{a['element']} atom {i+1}",mesh,PALETTE.get(a["atomic_number"],[140,145,150,255]))
        for b in record["bonds"]:
            i,j=b["atoms"];left,right=record["atoms"][i],record["atoms"][j]
            mesh=trimesh.creation.cylinder(radius=.065,segment=xyz[[i,j]],sections=12)
            add(b["id"],f"{left['element']}{i+1}–{right['element']}{j+1} bond (order {b['order']})",mesh,[155,155,155,255])
        inv=export_static(mid,dest,data,{"source_sdf_sha256":source_hash,"representation":"Ball-and-stick; cylinder count depicts connectivity, not bond multiplicity. Positions from computed conformer, no simulated motion."})
        inv["molecule"]={"cid":record["cid"],"atoms":record["atoms"],"bonds":record["bonds"],"formal_charge":record["formal_charge"]}
        # Preserve actual atom and bond metadata for both the explanation and follow-ups.
        inv["source_readme"]+="\n"+json.dumps(inv["molecule"],ensure_ascii=False,allow_nan=False)
        (dest/"inventory.json").write_text(json.dumps(inv,ensure_ascii=False,allow_nan=False))
        return inv
