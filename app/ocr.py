"""Bounded offline OCR for image-only PDF pages. No cloud upload."""
import os
import shutil
import subprocess
import math
import time
import fitz
from functools import lru_cache
import unicodedata

def corrupt_text(text):
    # Invalid PDF text mappings often contain large numbers of control codes.
    # Never classify non-Latin writing systems as corrupted just by their script.
    if not text:return False
    bad=sum(unicodedata.category(c)=='Cc' and c not in '\n\r\t' for c in text)
    replacement=text.count('\ufffd')
    return (bad>=8 and bad/len(text)>.02) or (replacement>=8 and replacement/len(text)>.05)

@lru_cache(maxsize=4)
def installed_ocr_languages(executable):
    try:
        p=subprocess.run([executable,'--list-langs'],capture_output=True,text=True,timeout=3,check=False)
        return frozenset(p.stdout.splitlines()[1:]) if p.returncode==0 else frozenset()
    except (OSError,subprocess.TimeoutExpired):return frozenset()

def ocr_language(executable):
    configured=os.getenv('DECLIC_OCR_LANG')
    if configured:return configured
    available=installed_ocr_languages(executable)
    return '+'.join(x for x in ('ara','eng','fra') if x in available) or 'fra+eng'

def recognize_page(page, executable, deadline):
    """Retry difficult pages at lower resolution within the original time budget."""
    area=max(1,page.rect.width*page.rect.height)
    scale=min(2.8,math.sqrt(6_000_000/area),3500/max(1,page.rect.width,page.rect.height))
    lang=ocr_language(executable)
    env={**os.environ,"OMP_THREAD_LIMIT":os.getenv("OMP_THREAD_LIMIT","1")}
    status="ocr_failed"
    for factor,cap in ((1.,7.),(.72,8.)):
        remaining=deadline-time.monotonic()
        if remaining<=.1:break
        try:
            pix=page.get_pixmap(matrix=fitz.Matrix(scale*factor,scale*factor),colorspace=fitz.csGRAY,alpha=False)
            result=subprocess.run([executable,"stdin","stdout","-l",lang,"--psm","3"],input=pix.tobytes("png"),capture_output=True,timeout=max(.1,min(cap,deadline-time.monotonic())),check=False,env=env)
            if result.returncode==0:
                recovered=result.stdout.decode("utf-8",errors="replace")[:20000]
                if recovered.strip() and not corrupt_text(recovered):return recovered,"ocr"
                status="empty"
        except (OSError,subprocess.TimeoutExpired,ValueError,RuntimeError):
            status="ocr_failed"
    return "",status

def extract_pages(data, max_ocr=12, deadline_seconds=35):
    pages=[]; meta=[]
    executable=shutil.which("tesseract")
    deadline=time.monotonic()+deadline_seconds
    attempted=0
    with fitz.open(stream=data,filetype="pdf") as pdf:
        for i,p in enumerate(pdf):
            native=p.get_text()[:20000]
            # A page number/header can coexist with a full scanned image.
            damaged=corrupt_text(native)
            mixed=not damaged and bool(native.strip()) and len(native.strip())<100 and bool(p.get_images(full=True))
            if native.strip() and not mixed and not damaged:
                pages.append((i,native));meta.append((i,"native"));continue
            status="empty";text="" if damaged else native
            if not executable:status="ocr_unavailable"
            elif attempted>=max_ocr or time.monotonic()>=deadline:status="ocr_deferred"
            else:
                attempted+=1
                recovered,status=recognize_page(p,executable,deadline)
                if recovered:
                    text=(native+"\n"+recovered)[:20000] if mixed else recovered
                    status="mixed_ocr" if mixed else "ocr"
            pages.append((i,text));meta.append((i,status))
    return pages,meta
