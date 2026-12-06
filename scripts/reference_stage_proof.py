"""Archive-only audit of construction-stage losses and actual recorded frames.
This is not a model quality score. Exact sources and original recordings retained.
"""
import json,sys,zipfile,hashlib,subprocess,io
from pathlib import Path
from PIL import Image,ImageDraw
out=Path("reference-stage-proof");out.mkdir(exist_ok=True)
cases=[("Historical grey","15821305768"),("B6 Run 3","15982736435"),("B6 previous","16000303096"),("B6 latest","16010898210")]
def relationships(obj):
    cs=obj.get("components",[])
    if not isinstance(cs,list):return None
    ids={c.get("id") for c in cs if isinstance(c,dict)}
    links=[(c["id"],t) for c in cs if isinstance(c,dict) and "id" in c and isinstance(c.get("connects_to"),list) for t in c["connects_to"] if isinstance(t,str)]
    return {"component_count":len(ids),"valid_directed_links":len({(a,b) for a,b in links if b in ids and a!=b}),"unresolved_directed_links":len({(a,b) for a,b in links if b not in ids or a==b})}
def parsed(raw):
    try:return json.loads(raw)
    except (ValueError,TypeError):return None
report={};sheet=Image.new("RGB",(1020,4*244),"white");draw=ImageDraw.Draw(sheet)
for index,(label,aid) in enumerate(cases):
    with zipfile.ZipFile(Path(sys.argv[1])/(aid+".zip")) as z:
        raw=z.read(next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="results.json"));d=json.loads(raw)
        lib=d.get("scientific_library",{});stages=[]
        for x in lib.get("stage_attempts",[]):
            replies=[]
            for v in x.get("raw_responses",[]):
                q=parsed(v);replies.append({"chars":len(v),"sha256":hashlib.sha256(v.encode()).hexdigest(),"blueprint_relationships":relationships(q) if isinstance(q,dict) and "components" in q else None,"json_parseable":q is not None})
            stages.append({"stage":x.get("stage"),"status":x.get("status"),"errors":x.get("errors"),"replies":replies})
        video=next((n for n in z.namelist() if n.endswith("structural-lesson-trimmed.mp4")),None) or next(n for n in z.namelist() if n.endswith(".mp4"))
        p=out/(aid+".mp4");p.write_bytes(z.read(video))
    duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(p)]))
    frames=[]
    draw.text((12,index*244+6),label+" | artifact "+aid,fill="black")
    for j,fraction in enumerate((.15,.5,.85)):
        png=subprocess.check_output(["ffmpeg","-v","error","-ss",str(duration*fraction),"-i",str(p),"-frames:v","1","-f","image2pipe","-vcodec","png","-"])
        im=Image.open(io.BytesIO(png)).convert("RGB");im.thumbnail((330,210));sheet.paste(im,(j*340,index*244+24));frames.append({"time_seconds":duration*fraction,"sha256":hashlib.sha256(png).hexdigest()})
    report[aid]={"label":label,"source_sha256":d.get("source_sha256"),"stage_attempts":stages,"accepted_blueprint":relationships(lib.get("blueprint",{})),"recording_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"frames":frames}
assert len({r["source_sha256"] for r in report.values()})==1 and all(r["source_sha256"] for r in report.values())
sheet.save(out/"actual-reference-frames.jpg",quality=93)
(out/"stage-report.json").write_text(json.dumps({"cases":report,"scientific_certification":False,"note":"Stage losses and actual recording frames; no automated visual quality claim."},indent=2))
