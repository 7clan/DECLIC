"""Export existing atlas meshes to a single binary glTF scene per reference group.

Keep all original triangle indices and a shared coordinate normalization.
No per-organ fitting, geometry synthesis, decimation, or inferred motion.
"""
import json,struct,hashlib
from pathlib import Path
import numpy as np
def export_glb(path,meshes,center,scale,attribution):
    chunks=[];views=[];accessors=[];nodes=[];items=[];materials=[]
    colors=[[.28,.45,.76,1],[.78,.34,.43,1],[.18,.34,.62,1],[.70,.19,.30,1]]
    def accessor(a,target,ctype,typ,limits=False):
        offset=sum(map(len,chunks));raw=a.tobytes(order="C")
        assert offset%4==0
        views.append({"buffer":0,"byteOffset":offset,"byteLength":len(raw),"target":target})
        chunks.append(raw+b"\0"*((-len(raw))%4))
        r={"bufferView":len(views)-1,"componentType":ctype,"count":len(a),"type":typ}
        if limits:r.update(min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist())
        accessors.append(r);return len(accessors)-1
    for i,m in enumerate(meshes):
        v=np.asarray((m["vertices"]-center)/scale,dtype="<f4")
        f=np.asarray(m["faces"],dtype="<u4")
        assert np.isfinite(v).all() and int(f.max())<len(v)
        position=accessor(v,34962,5126,"VEC3",True)
        ix=accessor(f.reshape(-1),34963,5125,"SCALAR")
        materials.append({"name":"Reference color "+str(i),"doubleSided":True,"pbrMetallicRoughness":{"baseColorFactor":colors[i%len(colors)],"metallicFactor":0,"roughnessFactor":.8}})
        name=m["name"]
        extras={"concept_id":m["concept_id"],"source_mesh_sha256":m["sha256"],"reference_only":True}
        items.append({"name":name,"primitives":[{"attributes":{"POSITION":position},"indices":ix,"material":i,"mode":4}]})
        nodes.append({"name":name,"mesh":i,"extras":extras})
    payload=b"".join(chunks)
    doc={"asset":{"version":"2.0","generator":"DECLIC reference atlas exporter","copyright":attribution},"scene":0,"scenes":[{"nodes":list(range(len(nodes)))}],"nodes":nodes,"meshes":items,"materials":materials,"buffers":[{"byteLength":len(payload)}],"bufferViews":views,"accessors":accessors}
    data=json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    data+=b" "*((-len(data))%4)
    raw=struct.pack("<4sII",b"glTF",2,12+8+len(data)+8+len(payload))+struct.pack("<I4s",len(data),b"JSON")+data+struct.pack("<I4s",len(payload),b"BIN\0")+payload
    Path(path).write_bytes(raw)
    return {"file":Path(path).name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"node_count":len(nodes),"triangle_count":sum(len(m["faces"]) for m in meshes),"common_coordinate_frame":True}
