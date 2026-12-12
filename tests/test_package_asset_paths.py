import tempfile,unittest,os
from pathlib import Path
from app.package_asset_paths import prepare_package,verify_package

class PackageAssetPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent=Path(self.tmp.name)
        self.root=self.parent/"source";self.root.mkdir()
        (self.root/"LICENSE").write_text("test license")
        self.entry=self.root/"scene.xml";self.entry.write_text('<mujoco><include file="parts/assets.xml"/></mujoco>')
        (self.root/"parts").mkdir()
        (self.root/"geometry").mkdir()
        (self.root/"geometry"/"component.obj").write_text("test asset")
        self.asset=self.root/"parts"/"assets.xml"
        self.stage=self.parent/"prepared"
    def xml(self,path,tag="mesh",attribute="file"):
        self.asset.write_text(f'<mujocoinclude><asset><{tag} {attribute}="{path}"/></asset></mujocoinclude>')
    def test_internal_parent_reference(self):
        self.xml("../geometry/component.obj")
        original=self.asset.read_bytes()
        prepared,receipt=prepare_package(self.root,self.entry,self.stage)
        self.assertEqual(self.asset.read_bytes(),original)
        self.assertEqual(prepared,self.stage/"scene.xml")
        self.assertIn('file="geometry/component.obj"',(self.stage/"parts"/"assets.xml").read_text())
        self.assertTrue(receipt["normalized"])
        self.assertEqual(len(receipt["rewrites"]),1)
        self.assertEqual(receipt["rewrites"][0]["resolved"],"geometry/component.obj")
        self.assertEqual(verify_package(self.stage),({},[]))
    def test_relative_destination_returns_absolute_entry(self):
        self.xml("../geometry/component.obj")
        relative=Path(os.path.relpath(self.stage))
        p,r=prepare_package(self.root,self.entry,relative)
        self.assertTrue(p.is_absolute())
        self.assertEqual(p,self.stage/"scene.xml")
        self.assertTrue(r["normalized"])
    def test_simple_reference_unchanged(self):
        self.xml("geometry/component.obj")
        p,r=prepare_package(self.root,self.entry,self.stage)
        self.assertEqual(p,self.entry);self.assertFalse(r["normalized"]);self.assertFalse(self.stage.exists())
    def test_escape_and_external(self):
        (self.parent/"outside.obj").write_text("private test sentinel")
        for path in ("../../outside.obj","../outside.obj","/etc/passwd","https://example.org/a.obj","C:/a.obj","..\\outside.obj"):
            with self.subTest(path=path):
                self.xml(path)
                with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
        self.assertFalse(self.stage.exists())
    def test_symlink_rejected(self):
        (self.root/"geometry"/"link.obj").symlink_to(self.parent/"outside.obj")
        self.xml("../geometry/link.obj")
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_parent_include_rejected(self):
        self.asset.write_text('<mujocoinclude><include file="../scene.xml"/></mujocoinclude>')
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_ambiguous_or_missing_rejected(self):
        self.xml("../geometry/missing.obj")
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_compiler_dirs_fail_closed(self):
        self.xml("../geometry/component.obj")
        self.entry.write_text('<mujoco><compiler meshdir="geometry"/><include file="parts/assets.xml"/></mujoco>')
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_cubemap_external_paths_rejected(self):
        self.xml("/etc/passwd","texture","fileright")
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_dtd_and_plugin_rejected(self):
        for xml in ('<!DOCTYPE model [<!ENTITY x SYSTEM "file:///etc/passwd">]><mujoco/>','<mujoco><extension><plugin plugin="external"/></extension></mujoco>'):
            self.asset.write_text(xml)
            with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.stage)
    def test_source_cannot_be_destination(self):
        self.xml("../geometry/component.obj")
        with self.assertRaises(ValueError):prepare_package(self.root,self.entry,self.root/"copy")
