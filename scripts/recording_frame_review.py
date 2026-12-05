"""Prepare actual frame contact sheet from archived original video, without modifying generation."""
import hashlib,json,subprocess,sys,math
from pathlib import Path
from PIL import Image,ImageDraw
def main(folder):
    candidates=sorted(folder.rglob("structural-lesson.mp4"))
    output=folder/"visual-review-manifest.json"
    if not candidates:
        output.write_text(json.dumps({"status":"no_original_video","visual_review":"unavailable"},indent=2));return
    v=candidates[0]
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(v)]))
    duration=float(probe["format"]["duration"])
    if not math.isfinite(duration) or duration<=0:raise ValueError("Invalid video duration")
    target=folder/"visual-review";target.mkdir(exist_ok=True)
    canvas=Image.new("RGB",(1000,900),"white");d=ImageDraw.Draw(canvas);receipts=[]
    for i,fraction in enumerate((.05,.25,.5,.75,.95)):
        timestamp=min(duration-.05,max(0,duration*fraction))
        out=target/f"video-{i}.png"
        subprocess.run(["ffmpeg","-y","-v","error","-ss",str(timestamp),"-i",str(v),"-frames:v","1",str(out)],check=True)
        im=Image.open(out).convert("RGB");im.thumbnail((500,275))
        x=(i%2)*500;y=(i//2)*300
        d.text((x+8,y+5),f"Video time {timestamp:.2f} s",fill="black");canvas.paste(im,(x,y+22))
        receipts.append({"timestamp_seconds_requested":timestamp,"sha256":hashlib.sha256(out.read_bytes()).hexdigest(),"path":str(out.relative_to(folder))})
    canvas.save(target/"contact-sheet.png")
    output.write_text(json.dumps({"status":"extracted","source_video":str(v.relative_to(folder)),"source_video_sha256":hashlib.sha256(v.read_bytes()).hexdigest(),"frames":receipts,"visual_review":"pending human inspection; timestamps are video time, not physics phase"},indent=2))
if __name__=="__main__":main(Path(sys.argv[1]))
