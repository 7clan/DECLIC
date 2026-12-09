import tempfile,unittest,json,struct,io
import trimesh
from pathlib import Path
import numpy as np
from app.external_reference import ExternalDiscovery,export_static,commons_rows,safe_url,license_allowed,validate_external_finish
from app.external_static_lesson import prepare
class ExternalReferenceTests(unittest.TestCase):
    def test_url_and_license(self):
        self.assertTrue(safe_url("https://upload.wikimedia.org/wikipedia/commons/model.stl"))
        for url in ("http://upload.wikimedia.org/x","https://upload.wikimedia.org.evil.test/x","https://127.0.0.1/x","https://user@upload.wikimedia.org/x"):
            self.assertFalse(safe_url(url))
        self.assertTrue(license_allowed("https://creativecommons.org/licenses/by/4.0/"))
        self.assertFalse(license_allowed("https://creativecommons.org/licenses/by-nc/4.0/"))
    def test_group_no_cross_source_assembly(self):
        d=ExternalDiscovery();d.seen={"a":{"source":"BodyParts3D"},"b":{"source":"Wikimedia Commons"}}
        with self.assertRaises(ValueError):d.inspect(["a","b"])
        with self.assertRaises(ValueError):d.inspect(["unknown"])
    def test_finish_contract(self):
        mid="external:example";inspected={mid:[{}]}
        with self.assertRaisesRegex(ValueError,"load_external"):validate_external_finish("construct",mid,inspected,{})
        with self.assertRaisesRegex(ValueError,"Finish reuse"):validate_external_finish("unresolved",mid,inspected,{mid:{}})
        validate_external_finish("construct",None,inspected,{})
        validate_external_finish("reuse",mid,inspected,{mid:{}})
        validate_external_finish("unresolved",None,{},{})

    def test_repeated_source_mesh_preserves_all_memberships(self):
        v=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[1.,1.,0.]])
        f=np.array([[0,1,2],[1,3,2]])
        row={"name":"fixture","source":"fixture","source_url":"https://commons.wikimedia.org/?curid=1","attribution":"Fixture","license":"https://creativecommons.org/licenses/by/4.0/"}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            a=dict(row,id="assembly",surface_ranges=[["shared",0,1],["distinct",1,1]])
            b=dict(row,id="part",surface_ranges=[["shared",0,1]])
            inv=export_static("external:fixture",p,[(a,v,f,{}),(b,v[:3],f[:1],{})],{})
            self.assertEqual(inv["retrieval"]["surface_ownership"],{"source_triangle_instances":3,"unique_source_mesh_triangles":2,"redundant_source_mesh_triangle_instances":1,"source_meshes_preserved":True})
            t=json.loads((p/"track.json").read_text());self.assertEqual(t["surface_ranges"]["external_1"],[["shared",0,1]])
            scene=trimesh.load(p/"model.glb",force="scene",process=False)
            self.assertEqual(sum(len(g.faces) for g in scene.geometry.values()),3)
            self.assertFalse(t["appearance"]["source_materials_verified"])

    def test_static_contract(self):
        row={"id":"fixture","name":"Test component","source":"fixture","source_url":"https://commons.wikimedia.org/?curid=1","attribution":"Fixture","license":"https://creativecommons.org/licenses/by/4.0/"}
        v=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        f=np.array([[0,1,2]])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);inv=export_static("external:fixture",p/"asset",[(row,v,f,{"fixture":"test"})],{})
            self.assertTrue(inv["external_static"]);self.assertEqual(inv["bodies"],["external_0"])
            raw=(p/"asset/model.glb").read_bytes()
            size=struct.unpack_from("<I",raw,12)[0];doc=json.loads(raw[20:20+size])
            roots=[doc["nodes"][i] for i in doc["scenes"][doc.get("scene",0)]["nodes"]]
            self.assertEqual([x["name"] for x in roots],["external_0"])
            self.assertTrue(all("mesh" in x and not x.get("children") for x in roots))
            imported=trimesh.load(io.BytesIO(raw),file_type="glb",force="scene",process=False)
            np.testing.assert_allclose(imported.bounds,[[-.5,-.5,0],[.5,.5,0]],atol=1e-7)
            prepare(p/"asset",p/"motion",p/"library")
            track=json.loads((p/"library/focused/track.json").read_text())
            self.assertEqual(len(track["phases"]),1);self.assertEqual(set(track["meshes"]),set(track["phases"][0]["world_transforms"]))
            self.assertFalse(json.loads((p/"library/catalogue.json").read_text())[0]["animated"])
            (p/"asset/model.glb").write_bytes(b"tampered")
            with self.assertRaises(ValueError):prepare(p/"asset",p/"motion2",p/"library2")
if __name__=="__main__":unittest.main()
