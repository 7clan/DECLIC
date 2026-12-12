"""Retrospective negative reviews of exact rendered artifacts, no new inference.
The reviewer inspected sampled playback, original source and generated builders.
Only failures are recorded here; incomplete review dimensions remain unreviewed.
"""
import json,sys
from pathlib import Path
from zipfile import ZipFile
from scripts.ai_declic_acceptance import assess,evidence,digest
from scripts.ai_declic_archive import member

REVIEWED={
  "16593138539":("3fb2bc38dc4c038f56d7ec64eae89157c1fdad731cf817ea8098cdc3485b4197","3d0812d116aa64d0e363303ec31cd81937807c5198af9c0186708cdbc0b2c1c4","RC discharge","The physical capacitor plate translates with voltage; resistor is disconnected and external return path and switch are absent. Energy sphere becomes imperceptible."),
  "16592748950":("96045977a322cfee7719b33ccef87010d3302f9ae2d0712685347dfe1ed162bd","a08a194dd18f2d95d251286ee124e09c9932f8b3c826174d1755ca69c3c0d95a","Thin lens","Long horizontal cylinders replace upright object and inverted image arrows. Lens plane is not perpendicular to optical axis."),
  "16592816740":("923c9f8183273a4c9161f4084746cf1dceed0ebb753d37b5f85f4973e5723819","388884fa57a58ca031728cf07558e71b42c53b75bda186d9c65879eea515510d","Rack and pinion","Rack tooth widths are nearly invisible because physical widths are passed as normalized fractions; satisfactory gear contact has not been established."),
  "16591797851":("24adb077ba8a0d3e456a0b9580d804f52e06c5ce194e6bf0176450f598aef77b","3c7f68a5d5e8c6ed7fbc214fcaa4b01eb52d3261a6c6194d1eda6a84551b532a","Reversible reaction","The quantities are placed inside a well-mixed vessel despite being described as separate indicators. The composition display is misleading."),
}

def main():
    artifact,path=sys.argv[1:3]
    candidate,video,subject,finding=REVIEWED[artifact]
    out=Path("acceptance-audit")/artifact
    root=out/"scalar-revision";studio=out/"revised-studio-proof"
    files=[
        "scalar-revision/source.pdf","scalar-revision/revised-response.json",
        "scalar-revision/revision-report.json","scalar-revision/causality/report.json",
        "scalar-revision/causality/phase-receipts.json","scalar-revision/causality/contact-sheet.png",
        "scalar-revision/before-contact-sheet.png","revised-studio-proof/results.json",
        "revised-studio-proof/independent-numerical-review.json",
        "revised-studio-proof/structural-lesson-trimmed.mp4"
    ]
    with ZipFile(path) as z:
        for relative in files:
            p=out/relative;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(member(z,relative))
    assert digest(root/"revised-response.json")==candidate
    assert digest(studio/"structural-lesson-trimmed.mp4")==video
    review={"reviewer":"Independent assistant retrospective review, 2026-12-12",
            "independent_of_author":True,"evidence_sha256":evidence(root,studio),
            "criteria":{"geometry":{"status":"fail","finding":finding,"evidence":["video","candidate","source","contact_sheet"]}}}
    report=assess(root,studio,review)
    report.update(artifact_id=artifact,subject=subject)
    (out/"acceptance-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    assert report["status"]=="failed" and not report["accepted"]
    assert report["review_status"]["geometry"]=="fail"
if __name__=="__main__":main()
