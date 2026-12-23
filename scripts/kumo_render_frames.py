"""Render explanatory stills from the same geometry used by Kumo Studio.

These are orthographic illustrations of the scene objects, not browser captures.
"""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.kumo_lessons import find_beam, read_pages, right_support_label, beam_steps

PALETTE = {"blue": "#3979c9", "purple": "#8052d5", "orange": "#d96026",
           "green": "#07845b", "muted": "#94a5bb"}
S = 2
W, H = 1120, 650


def font(size, bold=False):
    path = Path("C:/Windows/Fonts") / ("segoeuib.ttf" if bold else "segoeui.ttf")
    try:
        return ImageFont.truetype(str(path), size * S)
    except OSError:
        return ImageFont.load_default(size=size * S)


def render(step, number, total, page):
    im = Image.new("RGB", (W * S, H * S), "#f3f6fb")
    d = ImageDraw.Draw(im)

    def xy(p):
        x, y, z = p
        return ((560 + 96 * (x + .48 * z)) * S,
                (325 + 96 * (-y + .30 * z + .045 * x)) * S)

    def text(x, y, value, size=20, color="#18314f", bold=False, anchor="la"):
        d.text((x*S, y*S), value, fill=color, font=font(size, bold), anchor=anchor)

    def poly(points, fill, outline=None):
        d.polygon([xy(p) for p in points], fill=fill, outline=outline, width=S)

    def line(a, b, color, width):
        d.line([xy(a), xy(b)], fill=color, width=width*S)

    d.rounded_rectangle((24*S, 20*S, 1096*S, 630*S), radius=20*S,
                        fill="#ffffff", outline="#dbe3ee", width=S)
    text(52, 39, f"KUMO  /  STUDIO FRAME {number} OF {total}", 16, "#436589", True)
    text(52, 63, step["title"], 33, "#18314f", True)
    text(1060, 44, f"PDF page {page}", 16, "#56718d", anchor="ra")
    d.line([(52*S, 113*S), (1068*S, 113*S)], fill="#dbe3ee", width=S)

    objects = step["objects3d"]
    for o in objects:
        kind = o["kind"]
        color = PALETTE.get(o["color"], "#60758d")
        if kind == "box":
            x, y, z = o["position"]
            a, b, c = [v/2 for v in o["size"]]
            l, r, lo, hi, back, front = x-a, x+a, y-b, y+b, z-c, z+c
            poly([(l,hi,back),(r,hi,back),(r,hi,front),(l,hi,front)], "#8fbaf2", "#275b9b")
            poly([(l,lo,front),(r,lo,front),(r,hi,front),(l,hi,front)], color, "#275b9b")
            poly([(r,lo,back),(r,lo,front),(r,hi,front),(r,hi,back)], "#255b9f", "#275b9b")
        elif kind == "cone":
            x, y, z = o["position"]
            rad, height = o["radius"], o["height"]
            tip = (x, y+height/2, z)
            ring = [(x+rad*math.cos(i*math.tau/16), y-height/2,
                     z+rad*math.sin(i*math.tau/16)) for i in range(16)]
            for i in sorted(range(16), key=lambda j: ring[j][2]):
                poly([tip, ring[i], ring[(i+1)%16]], "#a9b9cd", "#7c91aa")

    for o in objects:
        if o["kind"] != "arrow":
            continue
        color = PALETTE.get(o["color"], "#60758d")
        a, b = xy(o["from"]), xy(o["to"])
        dx, dy = b[0]-a[0], b[1]-a[1]
        mag = math.hypot(dx, dy)
        if not mag:
            continue
        ux, uy = dx/mag, dy/mag
        head = min(mag*.32, (15 if o.get("label") else 10)*S)
        half = head*.48
        base = (b[0]-ux*head, b[1]-uy*head)
        d.line([a, base], fill=color, width=(5 if o.get("label") else 3)*S)
        d.polygon([b, (base[0]-uy*half,base[1]+ux*half),
                   (base[0]+uy*half,base[1]-ux*half)], fill=color)
        if o.get("label"):
            if o["label"] == "P":
                text(a[0]/S, a[1]/S-24, "P", 20, color, True, "ma")
            else:
                text(a[0]/S, a[1]/S+5, o["label"], 19, color, True, "ma")

    text(810, 143, "●  Point load", 17, PALETTE["orange"], True)
    text(810, 168, "●  Distributed load", 17, PALETTE["purple"], True)
    if number > 1:
        text(810, 193, "●  Reactions", 17, PALETTE["green"], True)
    d.rounded_rectangle((48*S, 555*S, 1072*S, 612*S), radius=10*S, fill="#eaf1fa")
    text(68, 565, step["formula"], 23, "#173b68", True)
    text(68, 593, "Illustrative projection of Studio geometry", 13, "#536c86")
    return im.resize((W, H), Image.Resampling.LANCZOS)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pages = read_pages(args.pdf.read_bytes())
    page, beam, _ = find_beam(pages, args.page-1)
    steps = beam_steps(beam, right_support=right_support_label(pages[page]["text"]))
    args.out.mkdir(parents=True, exist_ok=True)
    frames = [render(step, i+1, len(steps), page+1) for i, step in enumerate(steps)]
    for i, frame in enumerate(frames, 1):
        frame.save(args.out / f"frame-{i}.png", optimize=True)
    frames[0].save(args.out / "lesson.gif", save_all=True, append_images=frames[1:],
                   duration=2600, loop=0, optimize=False)


if __name__ == "__main__":
    main()
