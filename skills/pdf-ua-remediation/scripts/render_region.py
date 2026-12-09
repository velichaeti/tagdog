#!/usr/bin/env python3
"""Render a page, or one region of it, to PNG so Claude can look at a figure.

    python render_region.py input.pdf PAGE out.png [--bbox x0 y0 x1 y1] [--dpi 110]

PAGE is 1-based. --bbox takes PDF coordinates (points, origin bottom-left),
exactly as the audit and inspect_structure.py report them. Uses pypdfium2 if
installed, otherwise pdftoppm (poppler).
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def render_full(pdf, page, dpi, out):
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        pg = doc[page - 1]
        img = pg.render(scale=dpi / 72).to_pil()
        return img, pg.get_height()
    except ImportError:
        pass
    if not shutil.which("pdftoppm"):
        sys.exit("Need pypdfium2 (pip install pypdfium2) or poppler's pdftoppm to render.")
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "p"
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-png",
                        "-singlefile", pdf, str(base)], check=True)
        img = Image.open(str(base) + ".png")
        img.load()
    import pikepdf
    with pikepdf.open(pdf) as p:
        mb = [float(x) for x in p.pages[page - 1].mediabox]
    return img, mb[3] - mb[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("page", type=int)
    ap.add_argument("out")
    ap.add_argument("--bbox", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--pad", type=float, default=12, help="points of context around the bbox")
    a = ap.parse_args()
    img, page_h = render_full(a.pdf, a.page, a.dpi, a.out)
    if a.bbox:
        s = a.dpi / 72
        x0, y0, x1, y1 = a.bbox
        left = max(0, int((x0 - a.pad) * s))
        right = min(img.width, int((x1 + a.pad) * s))
        top = max(0, int((page_h - y1 - a.pad) * s))
        bottom = min(img.height, int((page_h - y0 + a.pad) * s))
        img = img.crop((left, top, right, bottom))
    img.save(a.out)
    print(f"Wrote {a.out} ({img.width}x{img.height})")


if __name__ == "__main__":
    main()
