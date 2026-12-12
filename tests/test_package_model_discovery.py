import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from app.package_model_discovery import Discovery,lookup,mm
from scripts.package_model_load import verify_package
class PackageDiscoveryTests(unittest.TestCase):
    def test_registry_identity_no_network(self):
        with patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            d=Discovery();hits=d.search("Franka Emika Panda")["curated_models"]
            self.assertTrue(hits);self.assertEqual(hits[0]["model"],"franka_emika_panda")
            row=d.inspect(hits[0]["id"]);self.assertTrue(row["archive_sha256"]);self.assertEqual(row["revision"],mm.commit())
    def test_unknown_model(self):
        with self.assertRaises(ValueError):lookup("../secret")
    def test_xml_comments_allowed_dtd_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/"LICENSE").write_text("example license");x=p/"model.xml"
            x.write_text("<mujoco><!-- comment --><worldbody/></mujoco>");verify_package(p)
            x.write_text('<!DOCTYPE mujoco [<!ENTITY x SYSTEM "file:///secret">]><mujoco/>')
            with self.assertRaises(ValueError):verify_package(p)
    def test_plugin_and_external_path_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/"LICENSE").write_text("example license");x=p/"model.xml"
            for text in ['<mujoco><extension/></mujoco>','<mujoco><include file="../bad.xml"/></mujoco>']:
                x.write_text(text)
                with self.assertRaises(ValueError):verify_package(p)
if __name__=="__main__":unittest.main()
