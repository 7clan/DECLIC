"""Draw an illustrative isometric preview from the compiler's PDF inputs."""
import argparse
from pathlib import Path
from xml.sax.saxutils import escape

from app.kumo_lessons import find_beam, read_pages


def preview(beam, page):
    x0, x1, y = 120, 728, 250
    point = x0 + (x1 - x0) * beam.position / beam.length
    parts = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 850 470" role="img" aria-labelledby="title desc">
<title id="title">Simply supported beam lesson</title>
<desc id="desc">Illustrative beam with a point load, distributed load and support reactions.</desc>
<defs><marker id="load" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#c2410c"/></marker>
<marker id="udl" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#7c3aed"/></marker>
<marker id="reaction" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0 L6 3 L0 6 Z" fill="#047857"/></marker></defs>
<rect width="850" height="470" rx="16" fill="#f8fafc"/>
<g font-family="system-ui, sans-serif" fill="#172554">
<text x="32" y="40" font-size="23" font-weight="700">Kumo PDF lesson · Beam equilibrium</text>''']

    def label(x, yy, text, color="#172554", anchor="middle", size=16):
        parts.append(f'<text x="{x:g}" y="{yy:g}" text-anchor="{anchor}" font-size="{size}" fill="{color}">{escape(text)}</text>')

    def arrow(x, start, end, color, marker, width):
        parts.append(f'<path d="M{x:g} {start} V{end}" stroke="{color}" stroke-width="{width}" marker-end="url(#{marker})" fill="none"/>')

    label(32, 65, f"Source page {page} · Illustrative geometry", anchor="start", size=14)
    if beam.udl:
        for i in range(1, 13):
            x = x0 + (x1 - x0) * i / 13
            if abs(x - point) > 22:
                arrow(x, 188, 241, "#7c3aed", "udl", 2.5)
        label(530, 174, f"q = {beam.udl:g} kN/m", "#7c3aed")
    if beam.load:
        arrow(point, 129, 239, "#c2410c", "load", 4)
        label(point, 115, f"P = {beam.load:g} kN", "#c2410c")
    parts.append(f'<path d="M{x0} {y} l18 -13 H{x1+18} l-18 13 Z" fill="#93c5fd" stroke="#1e40af"/>')
    parts.append(f'<path d="M{x0} {y} H{x1} v16 H{x0} Z" fill="#3b82f6" stroke="#1e40af"/>')
    parts.append(f'<path d="M{x1} {y} l18 -13 v16 l-18 13 Z" fill="#2563eb" stroke="#1e40af"/>')
    for x in (x0, x1):
        parts.append(f'<path d="M{x} 268 l-15 24 h30 Z" fill="#cbd5e1" stroke="#475569" stroke-width="2"/>')
        parts.append(f'<path d="M{x-22} 295 h44" stroke="#475569" stroke-width="2"/>')
    arrow(x0, 365, 304, "#047857", "reaction", 3)
    arrow(x1, 365, 304, "#047857", "reaction", 3)
    label(x0, 387, f"RA = {beam.ra:g} kN", "#047857")
    label(x1, 387, f"RB = {beam.rb:g} kN", "#047857")
    parts.append(f'<path d="M{x0} 408 V420 M{x0} 414 H{x1} M{x1} 408 V420" stroke="#64748b" fill="none"/>')
    label((x0 + x1) / 2, 436, f"L = {beam.length:g} m · a = {beam.position:g} m")
    label(425, 458, "Arrow sizes and cross-section are illustrative.", size=12)
    return "\n".join(parts) + "\n</g></svg>\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--page", type=int)
    args = parser.parse_args()
    page, beam, _ = find_beam(read_pages(args.pdf.read_bytes()),
                             None if args.page is None else args.page - 1)
    args.out.write_text(preview(beam, page + 1), encoding="utf-8")


if __name__ == "__main__":
    main()
