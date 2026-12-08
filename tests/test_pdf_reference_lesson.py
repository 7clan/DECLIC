import unittest,tempfile,os
from unittest.mock import patch
from pathlib import Path
import json
from app.pdf_reference_lesson import source_pages,private_root,asset,resumable
class PDFLessonTests(unittest.TestCase):
    def test_selected_and_relevant_pages(self):
        rows=[{"page":i,"content":"shoulder elbow mechanics" if i==8 else "intro text"} for i in range(12)]
        pages=source_pages(rows,"explain shoulder elbow",10)
        self.assertLessEqual(len(pages),6)
        self.assertTrue({1,2,9,11}<={x["page"] for x in pages})
    def test_no_text(self):
        with self.assertRaises(ValueError):source_pages([{"page":0,"content":" "}],"question")
    def test_private_assets(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"DECLIC_PDF_REFERENCE_DIR":root}):
            self.assertNotEqual(private_root("one"),private_root("two"))
            with self.assertRaises(ValueError):asset("one","../escape","track")
            with self.assertRaises(ValueError):asset("one","a"*32,"track")
    def test_only_matching_incomplete_lesson_can_resume(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);folder=root/("a"*32);lib=folder/"library"/"focused";lib.mkdir(parents=True)
            req={"document_id":"a","question":"q","document_sha256":"abc","pages":[],"model":None}
            (folder/"request.json").write_text(json.dumps(req))
            (folder/"result.json").write_text(json.dumps({"status":"partial"}))
            self.assertIsNone(resumable(root,req))
            for n in ("model.glb","track.json"):(lib/n).write_bytes(b"example")
            self.assertEqual(resumable(root,req),folder)
            self.assertIsNone(resumable(root,dict(req,question="different")))
            (folder/"result.json").write_text(json.dumps({"status":"generated"}))
            self.assertIsNone(resumable(root,req))
if __name__=="__main__":unittest.main()
