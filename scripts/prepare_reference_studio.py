"""Install only known immutable reference artifacts for the opt-in browser test."""
import hashlib,json,math,struct,sys,zipfile
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def glb_check(b):
    assert len(b)<=32*1024*1024 and len(b)>=20
    magic,version,size=struct.unpack_from('<4sII',b);assert (magic,version,size)==(b'glTF',2,len(b))
    n,kind=struct.unpack_from('<I4s',b,12);assert kind==b'JSON'
    d=json.loads(b[20:20+n])
    assert not d.get('extensionsUsed') and not d.get('extensionsRequired') and not d.get('images')
    assert all('uri' not in x for x in d.get('buffers',[]))
    assert not d.get('animations') and not d.get('skins')
    return d
def run(archive,root,mid,label,source,static=False):
    z=zipfile.ZipFile(archive);root=Path(root);folder=root/mid;folder.mkdir(parents=True,exist_ok=True)
    if static:
        b=z.read('batched-heart-reference.glb');report=json.loads(z.read('reference-binding-report.json'))
        track={'phases':[{'progress':0,'world_transforms':{}}],'meshes':{}}
        row=next(v for k,v in report['cases'].items() if k=='batched-heart')
        license_text=row['attribution']+'\n'+row['license']+'\n'
        scope='Existing anatomical atlas meshes, automatically matched to an archived blueprint. Incomplete anatomy; no simulated cardiac cycle.'
    else:
        b=z.read('reference-rest.glb');report=json.loads(z.read('reference-motion-report.json'));track=json.loads(z.read('source-pose-track.json'))
        assert report['rest_glb_sha256']==sha(b) and len(track['phases'])==81
        assert report['rest_glb_exact_roundtrip']
        license_text=z.read('LICENSE').decode('utf-8')
        scope='Existing licensed reference model. Solver-driven generic actuator exercise; not a PDF reconstruction or verified natural behavior.'
    d=glb_check(b)
    if not static:
        ids=set(track['meshes']);assert ids=={x['name'] for x in d['nodes'] if 'mesh' in x}
        scene=d['scenes'][d.get('scene',0)]
        assert len(scene['nodes'])==len(ids) and all('children' not in d['nodes'][i] for i in scene['nodes'])
        for phase in track['phases']:
            assert set(phase['world_transforms'])==ids
            for m in phase['world_transforms'].values():
                assert len(m)==4 and all(len(r)==4 and all(math.isfinite(v) for v in r) for r in m)
    visual=Path(archive).parent/'visual-transfer'/'visual-scene.json'
    if not static and visual.is_file():
        track['visual_scene']=json.loads(visual.read_text())
        assert len(track['visual_scene']['frames'])==81
    (folder/'model.glb').write_bytes(b)
    raw=json.dumps(track,separators=(',',':'),allow_nan=False).encode();assert len(raw)<=128*1024*1024
    (folder/'track.json').write_bytes(raw);(folder/'LICENSE').write_text(license_text)
    (folder/'source-report.json').write_text(json.dumps(report,indent=2))
    row={'id':mid,'label':label,'source_url':source,'scope':scope,'animated':not static,'model_sha256':sha(b),'track_sha256':sha(raw),'archive_sha256':sha(Path(archive).read_bytes())}
    # Catalogue metadata comes from the model's independent upstream project identity.
    metadata=json.loads(Path(__import__('os').environ['DECLIC_REFERENCE_METADATA']).read_text()) if __import__('os').environ.get('DECLIC_REFERENCE_METADATA') else {}
    row['search_names']=metadata.get('search_names',[])
    existing=json.loads((root/'catalogue.json').read_text()) if (root/'catalogue.json').is_file() else []
    (root/'catalogue.json').write_text(json.dumps([r for r in existing if r['id']!=mid]+[row],indent=2))
if __name__=='__main__':run(*sys.argv[1:6],static=(len(sys.argv)>6 and sys.argv[6]=='static'))
