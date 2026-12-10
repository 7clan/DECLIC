"""External static reference providers. No AI-authored URLs or code.
Original geometry only; never equate a static model with verified motion."""
import csv,hashlib,html,io,json,os,re,struct,tempfile,zipfile
from pathlib import Path
from urllib.parse import urlsplit,urljoin
import httpx
import numpy as np
import trimesh
from scripts.reference_atlas import index,parse_obj

ATLAS="https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/"
ATLAS_SOURCE="https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html"
ATLAS_LICENSE="https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html"
ATLAS_CREDIT="BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International"
ARCHIVE="partof_BP3D_4.0_obj_99.zip"
CATALOGUE="partof_parts_list_e.txt"
ELEMENTS="partof_element_parts.txt"
PINS={ARCHIVE:"1fba9424c85fafa28ccebf939fd4a6b36cce216f51ae5936f790b0419cccee11",CATALOGUE:"9224080557053e6f1322f1e13ab27f0ecde0db19bb3b505f0631afad230eeebd"}
HOSTS={"dbarchive.biosciencedbc.jp","commons.wikimedia.org","upload.wikimedia.org"}
LIMIT=32*1024*1024
def sha(raw):return hashlib.sha256(raw).hexdigest()
def safe_url(url):
    p=urlsplit(url)
    return p.scheme=="https" and p.hostname in HOSTS and p.port in (None,443) and not p.username and not p.password
def fetch(url,cap,params=None):
    with httpx.Client(timeout=httpx.Timeout(50,connect=15),trust_env=False,follow_redirects=False,headers={"User-Agent":"DECLIC-ScientificReference/0.1 (https://github.com/7clan/DECLIC)"}) as c:
        for _ in range(3):
            if not safe_url(url):raise ValueError("Unapproved external asset host")
            with c.stream("GET",url,params=params) as r:
                if r.is_redirect:
                    url=urljoin(str(r.url),r.headers["location"]);params=None;continue
                r.raise_for_status()
                if int(r.headers.get("content-length",0))>cap:raise ValueError("External response exceeds size limit")
                chunks=[];size=0
                for chunk in r.iter_bytes():
                    size+=len(chunk)
                    if size>cap:raise ValueError("External response exceeds size limit")
                    chunks.append(chunk)
                return b"".join(chunks)
    raise ValueError("Excessive external redirects")
def cached_atlas(name,cap):
    if name not in (ARCHIVE,CATALOGUE,ELEMENTS):raise ValueError("Unknown atlas asset")
    root=Path(os.getenv("DECLIC_EXTERNAL_CACHE",str(Path.home()/".cache/declic/external-v1")))
    root.mkdir(parents=True,exist_ok=True);path=root/name
    if path.is_file() and path.stat().st_size<=cap:
        raw=path.read_bytes()
        if name not in PINS or sha(raw)==PINS[name]:return path
    raw=fetch(ATLAS+name,cap)
    if name in PINS and sha(raw)!=PINS[name]:raise ValueError("Atlas revision changed; verify source before accepting")
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as tmp:
        tmp.write(raw);temp=Path(tmp.name)
    temp.replace(path);return path
def plain(s):return html.unescape(re.sub(r"<[^>]*>"," ",str(s)))[:1800]
def terms(s):return set(re.findall(r"[a-z0-9]+",s.casefold()))-{"the","of","and","a","model","3d","in","for"}
def public_query(q):
    if not isinstance(q,str) or not 2<=len(q)<=120 or not re.fullmatch(r"[\w .,'()/+-]+",q):raise ValueError("Use short public scientific search terms only")
    return q.strip()
def license_allowed(url):
    return bool(re.fullmatch(r"https?://creativecommons\.org/(?:licenses/by/(?:2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?",url))
def commons_rows(payload):
    rows=[]
    for p in payload.get("query",{}).get("pages",{}).values():
        i=(p.get("imageinfo") or [{}])[0];meta=i.get("extmetadata",{})
        value=lambda k:meta.get(k,{}).get("value","")
        url=i.get("url","");lic=value("LicenseUrl");author=plain(value("Artist"))
        if not p.get("title","").lower().endswith(".stl") or not isinstance(i.get("size"),int) or not 0<i["size"]<=LIMIT:continue
        if not safe_url(url) or urlsplit(url).hostname!="upload.wikimedia.org" or not license_allowed(lic) or not author:continue
        if not re.fullmatch(r"[a-z0-9]{20,40}",str(i.get("sha1",""))):continue
        rows.append({"id":"commons:"+str(p["pageid"]),"source":"Wikimedia Commons","name":p["title"][5:-4],"description":plain(value("ImageDescription")),"license":lic,"attribution":author,"source_url":"https://commons.wikimedia.org/?curid="+str(p["pageid"]),"url":url,"size":i["size"],"sha1":i["sha1"],"format":"stl","kind":"static"})
    return rows
def base36(n):
    chars="0123456789abcdefghijklmnopqrstuvwxyz";s=""
    while n:n,r=divmod(n,36);s=chars[r]+s
    return s or "0"
def validate_external_finish(decision,mid,inspected,loaded):
    """An explicit source selection and a no-source final decision cannot coexist.
    Do not force retrieval if the AI judges geometry inadequate; accept a null ID."""
    if decision in ("construct","unresolved") and mid is not None and mid in inspected:
        if mid not in loaded:
            raise ValueError("Selected external candidate is only inspected. If its geometry is useful, call load_external with this exact ID, then finish reuse with actual component IDs and disclose missing behavior in edits_needed. If the geometry is insufficient even for a partial explanation, finish construct or unresolved with id null and explain why.")
        raise ValueError("Selected external reference is loaded. Finish reuse if it is useful even as a partial static visualization, listing missing behavior in edits_needed. Otherwise finish construct or unresolved with id null and explain why.")
class ExternalDiscovery:
    def __init__(self):
        self.seen={};self.inspected={};self.atlas=None
    def search(self,query,source="all"):
        q=public_query(query);rows=[];errors={}
        if source not in ("all","atlas","commons"):raise ValueError("Unknown external source")
        if source in ("all","atlas"):
            try:
                if self.atlas is None:self.atlas=index(cached_atlas(CATALOGUE,8*1024*1024))
                ranked=[]
                for name,entries in self.atlas.items():
                    if len(entries)!=1:continue
                    entry=entries[0];score=len(terms(q)&terms(name))
                    if not score:continue
                    cid=entry["concept id"]
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",cid):continue
                    ranked.append((score,len(terms(name)),name,{"id":"atlas:"+cid,"source":"BodyParts3D","name":entry["en"],"format":"obj","kind":"static","license":ATLAS_LICENSE,"attribution":ATLAS_CREDIT,"source_url":ATLAS_SOURCE,"concept_id":cid}))
                ranked.sort(key=lambda x:(-x[0],x[1],x[2]))
                rows.extend(r[-1] for r in ranked[:16])
            except (OSError,ValueError,httpx.HTTPError,AssertionError) as e:errors["atlas"]=type(e).__name__+": "+str(e)[:160]
        if source in ("all","commons"):
            try:
                payload=json.loads(fetch("https://commons.wikimedia.org/w/api.php",2*1024*1024,{"action":"query","generator":"search","gsrsearch":q+" filetype:3d","gsrnamespace":6,"gsrlimit":12,"prop":"imageinfo","iiprop":"url|size|sha1|extmetadata","format":"json"}))
                rows.extend(commons_rows(payload))
            except (OSError,ValueError,httpx.HTTPError,KeyError) as e:errors["commons"]=type(e).__name__+": "+str(e)[:160]
        self.seen.update({r["id"]:r for r in rows})
        return {"external_models":[{k:v for k,v in r.items() if k!="url"} for r in rows],"source_errors":errors,"scope":"Publisher metadata only. Static geometry, not verified motion. Select exact required parts in a common atlas frame."}
    def inspect(self,ids):
        if not isinstance(ids,list) or not 1<=len(ids)<=12 or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids) or any(i not in self.seen for i in ids):raise ValueError("Select 1–12 distinct returned external IDs")
        rows=[self.seen[i] for i in ids]
        if len({r["source"] for r in rows})!=1 or (len(rows)>1 and rows[0]["source"]!="BodyParts3D"):raise ValueError("Do not combine unrelated source coordinate systems")
        mid="external:"+sha(json.dumps(sorted(ids)).encode())[:24]
        self.inspected[mid]=rows
        return {"id":mid,"loadable":True,"components":[{k:v for k,v in r.items() if k!="url"} for r in rows],"scope":"Static reference candidate, source geometry only"}
    def load(self,mid,dest):
        rows=self.inspected.get(mid)
        if not rows:raise ValueError("Inspect external IDs first")
        data=[];evidence={}
        if rows[0]["source"]=="BodyParts3D":
            archive=cached_atlas(ARCHIVE,100*1024*1024);element_file=cached_atlas(ELEMENTS,16*1024*1024)
            mapping={}
            with element_file.open(encoding="utf-8-sig",newline="") as f:
                for r in csv.DictReader(f,delimiter="\t"):mapping.setdefault(r["concept id"],set()).add(r["element file id"])
            evidence={"archive_sha256":PINS[ARCHIVE],"catalogue_sha256":PINS[CATALOGUE],"element_map_sha256":sha(element_file.read_bytes())}
            total=0
            with zipfile.ZipFile(archive) as z:
                members={Path(p.filename).stem.lower():p for p in z.infolist() if p.filename.lower().endswith(".obj")}
                for row in rows:
                    ids=sorted(mapping.get(row["concept_id"],set()));vs=[];fs=[];hashes={};offset=0;face_start=0;ranges=[]
                    if not ids:raise ValueError("Atlas concept has no geometry")
                    for i in ids:
                        info=members.get(i.lower())
                        if info is None or info.file_size>8*1024*1024:raise ValueError("Missing or oversized source mesh")
                        total+=info.file_size
                        if total>LIMIT:raise ValueError("Selected anatomy exceeds mesh budget")
                        raw=z.read(info);v,f=parse_obj(raw);vs.append(v);fs.append(f+offset);offset+=len(v);hashes[i]=sha(raw)
                        ranges.append([hashes[i],face_start,len(f)]);face_start+=len(f)
                    data.append((dict(row,surface_ranges=ranges),np.concatenate(vs),np.concatenate(fs),hashes))
        else:
            row=rows[0];raw=fetch(row["url"],LIMIT)
            if len(raw)!=row["size"]:raise ValueError("Source size mismatch")
            digest=hashlib.sha1(raw).hexdigest()
            if row["sha1"] not in (digest,base36(int(digest,16)).zfill(31),base36(int(digest,16))):raise ValueError("Source SHA1 mismatch")
            mesh=trimesh.load(io.BytesIO(raw),file_type="stl",force="mesh",process=False)
            data.append((row,np.asarray(mesh.vertices),np.asarray(mesh.faces),{"stl":sha(raw)}))
        return export_static(mid,dest,data,evidence)
def flat_static_glb(glb,expected):
    """Remove only the verified identity scene wrapper from our own export.
    Preserve BIN bytes, mesh indices, material data and component transforms."""
    magic,version,total=struct.unpack_from("<4sII",glb)
    n,tag=struct.unpack_from("<I4s",glb,12)
    if (magic,version,total,tag)!=(b"glTF",2,len(glb),b"JSON"):raise ValueError("Invalid exported GLB")
    doc=json.loads(glb[20:20+n]);scene=doc["scenes"][doc.get("scene",0)];nodes=doc["nodes"]
    roots=scene["nodes"]
    if len(roots)==1 and "mesh" not in nodes[roots[0]]:
        wrapper=nodes[roots[0]]
        if set(wrapper)-{"name","children","matrix","translation","rotation","scale"}:raise ValueError("Unexpected wrapper properties")
        if wrapper.get("matrix",np.eye(4).flatten().tolist())!=np.eye(4).flatten().tolist() or wrapper.get("translation",[0,0,0])!=[0,0,0] or wrapper.get("rotation",[0,0,0,1])!=[0,0,0,1] or wrapper.get("scale",[1,1,1])!=[1,1,1]:raise ValueError("Nonidentity scene wrapper")
        roots=wrapper["children"];scene["nodes"]=roots
    if len(roots)!=len(expected) or {nodes[i].get("name") for i in roots}!=set(expected) or any("mesh" not in nodes[i] or nodes[i].get("children") for i in roots):raise ValueError("Export does not match reference mesh inventory")
    raw=json.dumps(doc,separators=(",",":"),allow_nan=False).encode();raw+=b" "*((-len(raw))%4)
    tail=glb[20+n:];return struct.pack("<4sII",b"glTF",2,20+len(raw)+len(tail))+struct.pack("<I4s",len(raw),b"JSON")+raw+tail

def verify_face_order(glb,expected):
    """Prove shared draw ranges refer to original triangle order after export."""
    n=struct.unpack_from("<I",glb,12)[0];doc=json.loads(glb[20:20+n])
    bin_start=20+n+8
    for i in doc["scenes"][doc.get("scene",0)]["nodes"]:
        node=doc["nodes"][i];prims=doc["meshes"][node["mesh"]]["primitives"]
        if len(prims)!=1 or prims[0].get("mode",4)!=4:raise ValueError("Unexpected source primitive")
        primitive=prims[0]
        if "NORMAL" not in primitive["attributes"]:raise ValueError("Missing surface normals")
        acc=doc["accessors"][primitive["indices"]];view=doc["bufferViews"][acc["bufferView"]]
        dtype={5121:"u1",5123:"<u2",5125:"<u4"}.get(acc["componentType"])
        if dtype is None or "sparse" in acc or view.get("byteStride"):raise ValueError("Unexpected source index encoding")
        ix=np.frombuffer(glb,dtype=dtype,count=acc["count"],offset=bin_start+view.get("byteOffset",0)+acc.get("byteOffset",0))
        if not np.array_equal(ix,expected[node["name"]].ravel()):raise ValueError("Exporter reordered source faces")

def export_static(mid,dest,data,evidence):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    if not data or sum(len(f) for _,_,f,_ in data)>500000:raise ValueError("Static triangle budget")
    allv=np.concatenate([v for _,v,_,_ in data]);lo=allv.min(axis=0);hi=allv.max(axis=0);scale=float(max(hi-lo));center=(lo+hi)/2
    if not np.isfinite(allv).all() or not np.isfinite(scale) or scale<=0:raise ValueError("Invalid mesh bounds")
    scene=trimesh.Scene();meshes={};transforms={};labels=[];receipts=[]
    # OBJ atlas and supported STL supply geometry, not verified original display materials.
    # Neutral matte base is explicit presentation, not a fabricated anatomical palette.
    surface_ranges={};surface_counts={};expected_faces={}
    neutral=trimesh.visual.material.PBRMaterial(name="Neutral reference surface",baseColorFactor=[0.68,0.59,0.53,1.0],metallicFactor=0.0,roughnessFactor=0.82,doubleSided=True)
    for n,(row,v,f,hashes) in enumerate(data):
        if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not len(f) or f.min()<0 or f.max()>=len(v):raise ValueError("Invalid source triangles")
        points=(v-center)/scale;origin=(points.min(axis=0)+points.max(axis=0))/2
        matrix=np.eye(4);matrix[:3,3]=origin
        gid="external_"+str(n);mesh=trimesh.Trimesh(vertices=points-origin,faces=f,process=False)
        material=neutral
        if row["source"]=="PubChem":
            color=row.get("presentation_color")
            if not isinstance(color,list) or len(color)!=4 or any(type(c) is not int or not 0<=c<=255 for c in color):raise ValueError("Invalid illustrative element color")
            material=trimesh.visual.material.PBRMaterial(name="Illustrative element color",baseColorFactor=[c/255 for c in color],metallicFactor=0.0,roughnessFactor=.65,doubleSided=True)
        mesh.visual=trimesh.visual.TextureVisuals(material=material)
        expected_faces[gid]=np.asarray(f,dtype=np.int64)
        ranges=row.get("surface_ranges") or [[sha(np.asarray(v,dtype="<f8").tobytes()+np.asarray(f,dtype="<i8").tobytes()),0,len(f)]]
        cursor=0
        for key,start,count in ranges:
            if start!=cursor or count<=0 or (key in surface_counts and surface_counts[key]!=count):raise ValueError("Invalid shared surface provenance")
            cursor+=count;surface_counts[key]=count
        if cursor!=len(f):raise ValueError("Shared surface ranges do not cover source faces")
        surface_ranges[gid]=ranges
        scene.add_geometry(mesh,node_name=gid,geom_name=gid,transform=matrix)
        meshes[gid]={"source_body_name":gid,"source_mesh_name":row["name"],"geom_index":n,"vertices":len(v),"triangles":len(f)}
        transforms[gid]=matrix.tolist()
        labels.append({"geom":gid,"label":row["name"][:48],"display_name":row["name"][:48],"display_group":gid,"explanation":"Source-defined reference geometry; no verified movement.","source_evidence":row["source_url"]})
        receipts.append({"id":gid,"name":row["name"],"source_id":row["id"],"source_url":row["source_url"],"license":row["license"],"attribution":row["attribution"],"source_hashes":hashes,"triangles":len(f)})
    glb=flat_static_glb(scene.export(file_type="glb",include_normals=True),meshes)
    verify_face_order(glb,expected_faces)
    if len(glb)>LIMIT:raise ValueError("GLB exceeds size limit")
    from scripts.prepare_reference_studio import glb_check
    glb_check(glb)
    (dest/"model.glb").write_bytes(glb)
    track={"surface_ranges":surface_ranges,"appearance":{"kind":"neutral_geometry","source_materials_verified":False,"scope":"Neutral matte presentation; focused colors are educational highlights, not source tissue colors."},"meshes":meshes,"phases":[{"progress":0,"time":0,"world_transforms":transforms}],"labels":labels,"scope":"Static source geometry. No simulated motion.","source_up":"z"}
    if data[0][0]["source"]=="PubChem":track["appearance"]={"kind":"illustrative_element_colors","source_materials_verified":False,"scope":"Standard illustrative atom colors; no measured electron density. Single cylinders depict connectivity; bond orders are metadata."}
    receipt={"kind":"external_static","id":mid,"source":data[0][0]["source"],"source_url":data[0][0]["source_url"],"components":receipts,"common_frame_center":center.tolist(),"common_frame_scale":scale,"model_sha256":sha(glb),"evidence":evidence,"surface_ownership":{"source_triangle_instances":sum(len(f) for f in expected_faces.values()),"unique_source_mesh_triangles":sum(surface_counts.values()),"redundant_source_mesh_triangle_instances":sum(len(f) for f in expected_faces.values())-sum(surface_counts.values()),"source_meshes_preserved":True},"appearance":track["appearance"],"scope":"Common-frame normalized source geometry. No physical simulation; source orientation/units are not independently certified."}
    inv={"bodies":list(meshes),"joints":[],"actuators":[],"geometries":list(meshes),"source_readme":json.dumps(receipt,ensure_ascii=False),"external_static":True,"retrieval":receipt}
    for name,obj in (("track.json",track),("inventory.json",inv),("package-receipt.json",receipt)):
        (dest/name).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    return inv
