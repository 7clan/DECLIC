"""Exact metadata matching and lossless common-frame reference geometry.
No subject rules, inferred scale, fabricated motion, or cross-frame assembly.
A match is advisory identity evidence, never automatic scientific approval.
"""
import re,json,hashlib,io,zipfile,sys
from pathlib import Path
from collections import defaultdict
import numpy as np
import trimesh

def norm(s):return ' '.join(re.findall(r'[a-z0-9]+',str(s).casefold()))
def digest(b):return hashlib.sha256(b).hexdigest()

def match(components,entries):
    """Unique exact full labels/IDs only; never substring or fuzzy guesses."""
    index=defaultdict(list)
    for i,e in enumerate(entries):
        for key in {norm(x) for x in (e['name'],e.get('concept_id',''),e.get('representation_id','')) if x}:index[key].append(i)
    proposed={};missing=[]
    for c in components:
        if c.get('kind','physical')!='physical':continue
        hits={i for key in {norm(c['name']),norm(c['id'])} for i in index.get(key,[])}
        if len(hits)!=1:missing.append({'id':c['id'],'name':c['name'],'reason':'no exact match' if not hits else 'ambiguous exact match'});continue
        proposed[c['id']]=next(iter(hits))
    counts=defaultdict(int)
    for i in proposed.values():counts[i]+=1
    for k,i in list(proposed.items()):
        if counts[i]>1:missing.append({'id':k,'reason':'reference node requested more than once'});del proposed[k]
    return proposed,missing

def load_bundles(archive):
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('atlas-report.json'));bundles=[]
        for key,case in manifest['cases'].items():
            pkg=case.get('mesh_package')
            if not pkg or not pkg.get('common_coordinate_frame'):continue
            raw=z.read(pkg['file']);assert digest(raw)==pkg['sha256']
            scene=trimesh.load(io.BytesIO(raw),file_type='glb',force='scene',process=False)
            entries=case['meshes'];nodes={}
            for node in scene.graph.nodes_geometry:
                tf,g=scene.graph[node];mesh=scene.geometry[g]
                nodes[node]=(trimesh.transform_points(mesh.vertices,tf),np.asarray(mesh.faces,dtype=np.int64))
            assert {x['name'] for x in entries}==set(nodes)
            assert all(len(nodes[x['name']][1])==x['triangles'] for x in entries)
            bundles.append({'id':key,'entries':entries,'nodes':nodes,'sha256':pkg['sha256'],'source':manifest['source'],'attribution':manifest['attribution'],'license':manifest['license']})
    return bundles

def select_bundle(components,bundles):
    candidates=[]
    for b in bundles:
        found,missing=match(components,b['entries']);candidates.append((b,found,missing))
    # Never mix independently normalized coordinate systems. Stable tie order.
    b,found,missing=min(candidates,key=lambda row:(-len(row[1]),len(row[0]['entries']),row[0]['id']))
    return (b,found,missing) if found else (None,{},[{'id':c['id'],'name':c['name'],'reason':'no available reference match'} for c in components if c.get('kind','physical')=='physical'])

def shared_surface(b,found):
    """Deduplicate only exactly coincident triangles, retaining every membership.
    This is static reference data; shared faces are not independently movable.
    """
    vertices=[];faces=[];owners=[];offset=0
    for cid,i in sorted(found.items()):
        e=b['entries'][i];v,f=b['nodes'][e['name']]
        assert np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
        vertices.append(v);faces.append(f+offset);owners.extend([cid]*len(f));offset+=len(v)
    v=np.concatenate(vertices);f=np.concatenate(faces)
    # Canonical exact coordinates; do not weld close but distinct vertices.
    u,iv=np.unique(v,axis=0,return_inverse=True);mapped=iv[f]
    # Cyclic canonicalization preserves winding, including opposite-facing sides.
    canon=np.take_along_axis(mapped,(np.argmin(mapped,axis=1)[:,None]+np.arange(3))%3,axis=1)
    unique,first,inverse=np.unique(canon,axis=0,return_index=True,return_inverse=True)
    membership=[set() for _ in first]
    for i,owner in zip(inverse,owners):membership[i].add(owner)
    output=mapped[first]
    assert np.array_equal(np.take_along_axis(output,(np.argmin(output,axis=1)[:,None]+np.arange(3))%3,axis=1)[inverse],canon)
    assert all(owner in membership[i] for i,owner in zip(inverse,owners))
    assert np.array_equal(u[iv],v)
    return u,output,[tuple(sorted(x)) for x in membership],{'original_vertices':len(v),'unique_vertices':len(u),'original_triangles':len(f),'unique_triangles':len(output),'duplicate_triangle_instances':len(f)-len(output),'shared_triangles':sum(len(x)>1 for x in membership),'exact_oriented_surface_set_preserved':True,'source_memberships_preserved':True}

def export_bound(path,v,f,membership):
    scene=trimesh.Scene();groups=defaultdict(list)
    for i,owners in enumerate(membership):groups[owners].append(i)
    for owners,ix in sorted(groups.items()):
        # Only geometry required for each exact ownership set; no new coordinates.
        subset=f[ix];ids,inv=np.unique(subset,return_inverse=True)
        mesh=trimesh.Trimesh(vertices=v[ids],faces=inv.reshape(-1,3),process=False)
        mesh.metadata['source_component_ids']=list(owners)
        scene.add_geometry(mesh,node_name=' + '.join(owners),geom_name=' + '.join(owners))
    path.write_bytes(scene.export(file_type='glb'))
    reread=trimesh.load(path,force='scene',process=False)
    # Independent GLB round trip: exact Float32 surface set.
    def triangles(sc):
        result=[]
        for n in sc.graph.nodes_geometry:
            t,g=sc.graph[n];m=sc.geometry[g];x=trimesh.transform_points(m.vertices,t).astype(np.float32)[m.faces]
            for tri in x:
                points=[tuple(p) for p in tri];start=min(range(3),key=lambda i:points[i]);result.append(tuple(points[start:]+points[:start]))
        return set(result)
    assert triangles(scene)==triangles(reread)
    return {'path':path.name,'sha256':digest(path.read_bytes()),'bytes':path.stat().st_size,'mesh_groups':len(groups),'exact_float32_surface_roundtrip':True}

def run(atlas,archives,out):
    out.mkdir(parents=True,exist_ok=True);bundles=load_bundles(atlas);report={'scope':'Automatic static reference binding; no generated geometry, inferred motion, or scientific certification.','source_archive_sha256':digest(Path(atlas).read_bytes()),'cases':{}}
    for path in archives:
        with zipfile.ZipFile(path) as z:r=json.loads(z.read('results.json'))
        components=r['scientific_library']['blueprint']['components'];b,found,missing=select_bundle(components,bundles)
        row={'source_archive_sha256':digest(Path(path).read_bytes()),'source_pdf_sha256':r['source_sha256'],'component_count':sum(c.get('kind')=='physical' for c in components),'matched':{},'unresolved':missing}
        if b:
            row.update(bundle=b['id'],bundle_sha256=b['sha256'],source=b['source'],license=b['license'],attribution=b['attribution'])
            row['matched']={k:{n:b['entries'][i][n] for n in ('name','concept_id','representation_id','sha256')} for k,i in found.items()}
            v,f,owners,metrics=shared_surface(b,found);row.update(metrics=metrics)
            name=Path(path).stem
            row['export']=export_bound(out/(name+'-reference.glb'),v,f,owners)
            (out/(name+'-memberships.json')).write_text(json.dumps({'groups':{k:sum(k in x for x in owners) for k in found},'triangle_membership':[list(x) for x in owners]},separators=(',',':')))
        report['cases'][Path(path).stem]=row
    (out/'reference-binding-report.json').write_text(json.dumps(report,indent=2));return report

if __name__=='__main__':
    r=run(sys.argv[1],sys.argv[3:],Path(sys.argv[2]));print(json.dumps({k:{'matches':len(v['matched']),'unresolved':len(v['unresolved']),'metrics':v.get('metrics')} for k,v in r['cases'].items()},indent=2))
