import os,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
from app.reference_archive import write_reference_bundle

class ReferenceArchiveTest(unittest.TestCase):
    def test_epoch_timestamp_preserves_every_byte_and_original_mtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            out=root/"output";out.mkdir()
            license_path=root/"LICENSE"
            license_path.write_bytes(b"original license\n")
            expected={"LICENSE":license_path.read_bytes(),"source-pose-track.json":b'{"phases":[]}',"reference-motion-report.json":b'{}',"reference-rest.glb":b'glTF\x00\xff'}
            for name,data in expected.items():
                p=license_path if name=="LICENSE" else out/name
                p.write_bytes(data);os.utime(p,(0,0))
            original=license_path.stat().st_mtime_ns
            write_reference_bundle(out,license_path)
            with ZipFile(out/"source.zip") as z:
                self.assertEqual(set(z.namelist()),set(expected))
                for name,data in expected.items():
                    self.assertEqual(z.read(name),data)
                    self.assertEqual(z.getinfo(name).date_time[:3],(1980,1,1))
            self.assertEqual(license_path.stat().st_mtime_ns,original)
            self.assertEqual(license_path.read_bytes(),expected["LICENSE"])
if __name__=="__main__":unittest.main()
