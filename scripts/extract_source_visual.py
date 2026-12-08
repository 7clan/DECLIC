"""Export actual source scene at archived solver poses, without redrawing subjects."""
import base64,collections,hashlib,json,sys,zipfile
from pathlib import Path
import numpy as np
import mujoco
def arr(a):return np.asarray(a).tolist()
def encode(a,dtype):return base64.b64encode(np.asarray(a,dtype=dtype).tobytes()).decode('ascii')
def main(xml,archive,out):
    z=zipfile.ZipFile(archive);track=json.loads(z.read('source-pose-track.json'));report=json.loads(z.read('reference-motion-report.json'))
    xml=Path(xml);model=mujoco.MjModel.from_xml_path(str(xml));data=mujoco.MjData(model)
    assert mujoco.__version__==report['mujoco_version']
    for name,digest in report['source_files'].items():
        assert hashlib.sha256((xml.parent/name).read_bytes()).hexdigest()==digest,name
    if model.nkey:mujoco.mj_resetDataKeyframe(model,data,0)
    mujoco.mj_forward(model,data)
    option=mujoco.MjvOption();camera=mujoco.MjvCamera();camera.type=mujoco.mjtCamera.mjCAMERA_FREE;camera.azimuth=140;camera.elevation=-20
    selected=[]
    for name,row in track['meshes'].items():
        i=row['geom_index'];idx=row['mesh_index']
        if idx>=0:
            a=int(model.mesh_vertadr[idx]);n=int(model.mesh_vertnum[idx]);v=np.array(model.mesh_vert[a:a+n],dtype=np.float64)
        else:
            v=np.array(row['local_bounds_corners'],dtype=np.float64)
        selected.append((name,i,idx,v))
    focused=[row for row in selected if row[0] in report.get("focus_geoms",[])] or selected
    def envelope():
        return np.concatenate([v@data.geom_xmat[i].reshape(3,3).T+data.geom_xpos[i] for _,i,_,v in focused])
    v=envelope();camera.distance=max(.05,float(np.linalg.norm(v.max(0)-v.min(0)))*2.3)
    if report.get('native_camera'):
        camera.azimuth=report['native_camera']['azimuth'];camera.elevation=report['native_camera']['elevation'];camera.distance=max(.05,float(np.linalg.norm(v.max(0)-v.min(0)))*report['native_camera']['distance_factor'])
    scene=mujoco.MjvScene(model,maxgeom=20000);pert=mujoco.MjvPerturb()
    kinds={int(getattr(mujoco.mjtGeom,'mjGEOM_'+k)):k.lower() for k in ['PLANE','SPHERE','CAPSULE','ELLIPSOID','CYLINDER','BOX','MESH']}
    meshes={};textures={};materials={};unhandled=collections.Counter();records=[];errors=[];counts=[]
    def material(g):
        props=[*arr(g.rgba),float(g.specular),float(g.shininess),float(g.emission),float(g.reflectance),int(g.matid)]
        key=json.dumps(props,separators=(',',':'))
        if key not in materials:
            mid=int(g.matid);tex=-1;repeat=[1,1]
            if mid>=0:
                repeat=arr(model.mat_texrepeat[mid])
                # MuJoCo 3.3.7 RGB and RGBA texture roles, as declared in mjmodel.h.
                for role in (1,8):
                    tid=int(model.mat_texid[mid,role])
                    if tid>=0:tex=tid;break
                if tex>=0 and str(tex) not in textures:
                    w=int(model.tex_width[tex]);h=int(model.tex_height[tex]);c=int(model.tex_nchannel[tex]);a=int(model.tex_adr[tex])
                    textures[str(tex)]={'width':w,'height':h,'channels':c,'type':int(model.tex_type[tex]),'pixels':encode(model.tex_data[a:a+w*h*c],'u1')}
            materials[key]={'id':len(materials),'rgba':props[:4],'specular':props[4],'shininess':props[5],'emission':props[6],'reflectance':props[7],'texture':tex,'repeat':repeat}
        return materials[key]['id']
    def mesh(idx):
        key=str(idx)
        if key in meshes:return
        va=int(model.mesh_vertadr[idx]);vn=int(model.mesh_vertnum[idx]);fa=int(model.mesh_faceadr[idx]);fn=int(model.mesh_facenum[idx])
        na=int(model.mesh_normaladr[idx]);nn=int(model.mesh_normalnum[idx]);ta=int(model.mesh_texcoordadr[idx]);tn=int(model.mesh_texcoordnum[idx])
        v=np.asarray(model.mesh_vert[va:va+vn]);f=np.asarray(model.mesh_face[fa:fa+fn],dtype=np.int32)
        n=np.asarray(model.mesh_normal[na:na+nn]);nf=np.asarray(model.mesh_facenormal[fa:fa+fn],dtype=np.int32)
        tf=np.asarray(model.mesh_facetexcoord[fa:fa+fn],dtype=np.int32)
        uv=np.asarray(model.mesh_texcoord[ta:ta+tn]) if ta>=0 and tn>0 else None
        has_n=nn>0 and nf.min()>=0 and nf.max()<nn
        has_uv=uv is not None and tf.min()>=0 and tf.max()<tn
        cols=[f.reshape(-1)]
        if has_n:cols.append(nf.reshape(-1))
        if has_uv:cols.append(tf.reshape(-1))
        keys,inv=np.unique(np.stack(cols,axis=1),axis=0,return_inverse=True)
        assert np.array_equal(keys[inv,0],f.reshape(-1))
        row={'position':encode(v[keys[:,0]],'<f4'),'index':encode(inv,'<u4'),'vertices':len(keys),'triangles':fn}
        if has_n:row['normal']=encode(n[keys[:,1]],'<f4')
        if has_uv:row['uv']=encode(uv[keys[:,-1]],'<f4')
        meshes[key]=row
    for phase in track['phases']:
        data.qpos[:]=phase['qpos'];data.ctrl[:]=phase['ctrl'];data.time=phase['time']
        if model.nmocap:
            data.mocap_pos[:]=phase['mocap_pos'];data.mocap_quat[:]=phase['mocap_quat']
        if 'geom_sizes' in phase:model.geom_size[:]=phase['geom_sizes']
        mujoco.mj_forward(model,data)
        err=0
        for name,i,idx,v in selected:
            m=np.eye(4);m[:3,:3]=data.geom_xmat[i].reshape(3,3);m[:3,3]=data.geom_xpos[i]
            err=max(err,float(np.max(np.abs(m-np.asarray(phase['world_transforms'][name])))))
        assert err<1e-8,err
        errors.append(err);v=envelope();camera.lookat=(v.min(0)+v.max(0))/2
        if report.get("fixed_camera"):
            camera.lookat=report["fixed_camera"]["lookat"];camera.distance=report["fixed_camera"]["distance"]
        if report.get("focus_geoms"):camera.distance=max(.03,float(np.linalg.norm(v.max(0)-v.min(0)))*report["native_camera"]["distance_factor"])
        mujoco.mjv_updateScene(model,data,option,pert,camera,mujoco.mjtCatBit.mjCAT_ALL,scene)
        assert scene.ngeom<scene.maxgeom
        rows=[];seen=collections.Counter();count=collections.Counter()
        for g in scene.geoms[:scene.ngeom]:
            if g.rgba[3]<=0:continue
            k=kinds.get(int(g.type))
            if k is None:unhandled[str(int(g.type))]+=1;continue
            if k=='mesh' and int(g.dataid)%2:unhandled['convex_hull']+=1;continue
            identity=f'{int(g.objtype)}-{int(g.objid)}-{k}';ordinal=seen[identity];seen[identity]+=1
            mid=material(g);mesh_id=int(g.dataid)//2 if k=='mesh' else -1
            if mesh_id>=0:mesh(mesh_id)
            rows.append([identity+'-'+str(ordinal),k,mesh_id,mid,arr(g.pos),arr(g.mat.reshape(3,3)),arr(g.size)])
            count[k]+=1
        lights=[]
        for l in scene.lights[:scene.nlight]:
            lights.append({'pos':arr(l.pos),'dir':arr(l.dir),'ambient':arr(l.ambient),'diffuse':arr(l.diffuse),'headlight':bool(l.headlight),'castshadow':bool(l.castshadow)})
        cams=scene.camera
        cam={'pos':arr((cams[0].pos+cams[1].pos)/2),'up':arr(cams[0].up),'near':float(cams[0].frustum_near),'far':float(cams[0].frustum_far),'top':float(cams[0].frustum_top),'bottom':float(cams[0].frustum_bottom),'lookat':arr(camera.lookat)}
        records.append({'objects':rows,'lights':lights,'camera':cam});counts.append(dict(count))
    payload={'version':1,'meshes':meshes,'materials':sorted(materials.values(),key=lambda r:r['id']),'textures':textures,'frames':records,'scope':'Source visualization evaluated at archived qpos; Three.js lighting and material approximation.'}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/'visual-scene.json').write_text(json.dumps(payload,separators=(',',':'),allow_nan=False))
    result={'phases':len(records),'max_source_pose_error':max(errors),'source_geometry_counts':counts,'mesh_assets':len(meshes),'material_count':len(materials),'texture_count':len(textures),'unsupported_visual_types':dict(unhandled),'scope':payload['scope']}
    (out/'visual-transfer-report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='source_geometry_counts'}))
if __name__=='__main__':main(*sys.argv[1:])
