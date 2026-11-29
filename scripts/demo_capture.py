"""Real-time recording helpers; no playback-rate alteration or simulated responses."""
import json,time,subprocess,os
from pathlib import Path
def start_capture(path):
    start=time.monotonic()
    proc=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","warning","-y","-thread_queue_size","1024","-f","x11grab","-framerate","25","-video_size","1920x1080","-i",os.environ["DISPLAY"],"-thread_queue_size","1024","-f","pulse","-i","declic.monitor","-c:v","libx264","-preset","ultrafast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-movflags","+faststart",str(path)],stdin=subprocess.PIPE)
    return proc,start
def stop_capture(capture,path):
    proc,start=capture
    elapsed=time.monotonic()-start
    proc.communicate(b"q\n",timeout=30)
    if proc.returncode:raise RuntimeError("Recorder failed")
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(path)]))
    seconds=float(info["format"]["duration"])
    if abs(seconds-elapsed)>max(3,elapsed*.06):raise AssertionError(f"Recording timing mismatch: {seconds:.2f} vs {elapsed:.2f} seconds")
    if not {"audio","video"}<={s["codec_type"] for s in info["streams"]}:raise AssertionError("Missing track")
    Path(str(path)+".timing.json").write_text(json.dumps({"elapsed_seconds":elapsed,"recorded_seconds":seconds,"speed_ratio":seconds/elapsed,"tracks":info["streams"]},indent=2))
def hold(page,selector=None,ms=6500):
    if selector:
        locator=page.locator(selector).first
        locator.scroll_into_view_if_needed()
        extent=page.evaluate("""sel=>{const e=document.querySelector(sel),b=e.getBoundingClientRect();return {top:b.top+scrollY,height:b.height,viewport:innerHeight,max:document.documentElement.scrollHeight-innerHeight}}""",selector)
        if extent["height"]>extent["viewport"]*.85:
            # Show large result lists from top to bottom, not just an arbitrary middle slice.
            top=max(0,extent["top"]-90)
            bottom=min(extent["max"],max(top,extent["top"]+extent["height"]-extent["viewport"]+70))
            pos=top
            while True:
                page.evaluate("y=>window.scrollTo(0,y)",pos)
                page.wait_for_timeout(max(ms,6500))
                if pos>=bottom:break
                pos=min(bottom,pos+extent["viewport"]*.70)
            return
        page.evaluate("(sel)=>document.querySelector(sel)?.scrollIntoView({block:'center',behavior:'instant'})",selector)
    page.wait_for_timeout(ms)
def board_visible(page,selector):
    page.evaluate("(sel)=>document.querySelector(sel).scrollIntoView({block:'center',behavior:'instant'})",selector)
    box=page.locator(selector).bounding_box()
    if not box:raise AssertionError("Board not rendered")
    viewport=page.evaluate("({w:innerWidth,h:innerHeight})")
    assert box["x"]>=-1 and box["y"]>=-1 and box["x"]+box["width"]<=viewport["w"]+1 and box["y"]+box["height"]<=viewport["h"]+1,(selector,box,viewport)
def watch_lesson(page,out,timeout=180):
    # No interaction with the conversation or scrolling while the animation plays.
    board_visible(page,"#studio-svg")
    deadline=time.monotonic()+timeout
    trace=[];last=None
    while time.monotonic()<deadline:
        sample=page.evaluate("""()=>{const e=document.querySelector('#studio-svg'),b=e.getBoundingClientRect();return {audio:e.dataset.audio,step:document.querySelector('#studio-count').textContent,title:document.querySelector('#studio-title').textContent,playing:!document.querySelector('#studio-play').textContent.includes('Play'),visible:b.top>=-1&&b.left>=-1&&b.right<=innerWidth+1&&b.bottom<=innerHeight+1}}""")
        if not sample["visible"]:raise AssertionError("Whiteboard left viewport during narration")
        if (sample["step"],sample["audio"])!=last:trace.append(sample);last=(sample["step"],sample["audio"])
        if not sample["playing"] and any(x["audio"]=="playing" for x in trace):break
        page.wait_for_timeout(200)
    else:raise AssertionError("Narration not completed")
    steps={x["step"] for x in trace if x["audio"]=="playing"}
    total=int(trace[-1]["step"].split("/")[-1])
    assert len(steps)==total,(steps,total,trace)
    Path(out).write_text(json.dumps(trace,indent=2))
    page.wait_for_timeout(6500)
