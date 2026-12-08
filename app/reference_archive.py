"""Create a reference bundle without modifying immutable source files."""
from pathlib import Path
from zipfile import ZipFile

def write_reference_bundle(out, license_path):
    out=Path(out)
    # ZIP's DOS timestamp field cannot represent dates before 1980. Publisher
    # archives may deliberately normalize their mtimes to the Unix epoch.
    # Clamp ZIP metadata only; preserve every source byte and on-disk mtime.
    with ZipFile(out/"source.zip","w",strict_timestamps=False) as z:
        for name in ("source-pose-track.json","reference-motion-report.json","reference-rest.glb"):
            z.write(out/name,name)
        z.write(license_path,"LICENSE")
