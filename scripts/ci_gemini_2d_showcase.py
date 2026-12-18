import json, os, time, urllib.request, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path("artifacts")
OUT.mkdir(exist_ok=True)
QUESTION = (
    "Create an engaging 2D animated cutaway lesson showing how a four-stroke "
    "internal-combustion engine works. Draw a cylinder, piston, connecting rod, "
    "crankshaft, intake and exhaust valves. Use four clear scenes: intake, "
    "compression, power and exhaust. Animate piston travel and valve states; "
    "use arrows to show the air-fuel mixture entering and exhaust leaving. "
    "Label each part briefly and explain what changes in each stroke. "
    "Keep the mechanism physically coherent and make the diagram the focus."
)

for _ in range(90):
    try:
        urllib.request.urlopen(BASE + "/api/health", timeout=2)
        break
    except Exception:
        time.sleep(1)
else:
    raise RuntimeError("DÉCLIC server did not become healthy")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
    context = browser.new_context(
        viewport={"width": 1600, "height": 1000},
        record_video_dir=str(OUT),
        record_video_size={"width": 1600, "height": 1000},
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="networkidle")
    page.locator("#demo-login").click()
    page.locator('[data-view="studio"]').click()
    advanced = page.locator("#studio-advanced")
    if advanced.get_attribute("open") is None:
        page.locator("#studio-advanced > summary").click()
    mode = page.locator("#studio-ai-mode")
    mode.select_option("cloud")
    page.locator("#studio-consent").check()
    page.locator("#studio-generative").check()
    page.locator("#studio-presentation").select_option("2d")
    page.locator("#studio-question").fill(QUESTION)

    with page.expect_response(
        lambda r: r.url.endswith("/api/studio") and r.request.method == "POST",
        timeout=240000,
    ) as response_info:
        page.locator("#studio-send").click()

    response = response_info.value
    if response.status != 200:
        raise RuntimeError(f"Studio API returned HTTP {response.status}")
    payload = response.json()
    (OUT / "lesson.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    assert payload.get("mode") == "live_ai", payload.get("notice")
    assert payload.get("provider") == "gemini", payload.get("provider")
    assert payload.get("visual_mode") == "generated", payload.get("visual_mode")
    assert 2 <= len(payload.get("steps", [])) <= 5, "Expected 2–5 generated scenes"
    assert all(step.get("objects") for step in payload["steps"]), "A scene had no 2D drawing objects"

    page.wait_for_function(
        "() => document.querySelectorAll('#studio-svg [data-generated]').length > 0",
        timeout=30000,
    )
    page.locator("#studio-svg").scroll_into_view_if_needed()
    page.wait_for_timeout(35000)
    page.screenshot(path=str(OUT / "2d-engine-lesson.png"), full_page=True)
    if errors:
        raise RuntimeError("Browser errors: " + " | ".join(errors))
    context.close()
    browser.close()

videos = list(OUT.glob("*.webm"))
if not videos:
    raise RuntimeError("Playwright did not produce a browser recording")
subprocess.run(
    ["ffmpeg", "-y", "-i", str(videos[0]), "-c:v", "libx264", "-pix_fmt", "yuv420p",
     "-movflags", "+faststart", "artifacts/DECLIC-2D-four-stroke-engine.mp4"],
    check=True,
)
print("PASS: Gemini generated the 2D lesson; MP4 and JSON evidence saved.")
