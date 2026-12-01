"""Extract only exact archived lesson inputs, not previous MP4s."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile
source=Path(sys.argv[1]);out=Path(sys.argv[2])
digest=hashlib.sha256(source.read_bytes()).hexdigest()
assert digest=="5257151a7985a615b2cee4320ba9bda309f6c083551e169e3ec74a318367606d"
manifest={"source_run":46563312098,"source_artifact":15447750564,"source_archive_sha256":digest,
          "new_generation_calls":0,"mode":"renderer_only_archived_lessons","variants":{}}
expected={"original":"3b18bf71f187bd59a8ef5690805a83506cd09189acdc1be6c93178c6507dac63","refined":"4f241d357832eb9a04d63308cfcd070743ead541daf5a2a8284854ad2eb28c2e"}
with ZipFile(source) as z:
    r=json.loads(z.read("report.json"))
    assert r["source_sha256"]=="1eba7319adb7919ebca1ca0fe4c4c170835a560d9523c4325079a972cb1baab8"
    manifest["archived_model"]=r["model"];manifest["source_pdf_sha256"]=r["source_sha256"]
    for name,sha in expected.items():
        lesson=z.read(name+"/lesson.json")
        assert hashlib.sha256(lesson).hexdigest()==sha
        folder=out/name;folder.mkdir(parents=True,exist_ok=True)
        (folder/"lesson.json").write_bytes(lesson)
        (folder/"lesson.sha256").write_text(sha)
        manifest["variants"][name]={"lesson_sha256":sha,"historical_physics":json.loads(z.read(name+"/endpoint-consistency.json"))["sampled"],"historical_selection":"physical-candidate-3"}
(out/"replay-manifest.json").write_text(json.dumps(manifest,indent=2))
