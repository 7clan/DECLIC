"""Local photo transcription; students must correct OCR before submitting."""
import io,os,shutil,subprocess
from PIL import Image,ImageOps,UnidentifiedImageError
from fastapi import HTTPException,Depends,UploadFile,File

def transcribe(data):
    if len(data)>5_000_000:raise ValueError("Image exceeds 5 MB")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>12_000_000:raise ValueError("Unsupported image or dimensions")
            im=ImageOps.exif_transpose(im).convert("L");im.thumbnail((2400,2400))
            out=io.BytesIO();im.save(out,format="PNG")
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:raise ValueError("Invalid image") from exc
    exe=shutil.which("tesseract")
    if not exe:raise RuntimeError("Install local Tesseract OCR")
    try:r=subprocess.run([exe,"stdin","stdout","-l",os.getenv("DECLIC_OCR_LANG","fra+eng"),"--psm","6"],input=out.getvalue(),capture_output=True,timeout=12)
    except subprocess.TimeoutExpired as exc:raise RuntimeError("OCR timed out") from exc
    if r.returncode:raise RuntimeError("OCR unavailable")
    text=r.stdout.decode("utf-8",errors="replace").strip()[:3000]
    return {"text":text,"notice":"Review transcription before submitting. Handwriting and mathematical symbols may be misread; no automatic grade."}

def install(app,user_from_token):
    @app.post("/api/formative/transcribe")
    def read_photo(file:UploadFile=File(...),user=Depends(user_from_token)):
        try:return transcribe(file.file.read(5_000_001))
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        except RuntimeError as exc:raise HTTPException(503,str(exc)) from None
