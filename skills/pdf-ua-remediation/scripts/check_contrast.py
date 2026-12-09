#!/usr/bin/env python3
"""Check text colour contrast against WCAG 2.x (1.4.3 Contrast, Minimum).

    python check_contrast.py input.pdf [--pages 1-5] [--json out.json]

For every run of text, reads its fill colour from the PDF, samples the
rendered background behind it, and computes the WCAG contrast ratio.
Normal text needs 4.5:1; large text (18 pt, or 14 pt bold) needs 3:1.
Invisible text (OCR layers) is skipped. Results are estimates: gradients,
images behind text and anti-aliasing can shift a ratio slightly, so treat
borderline results (within ~0.3) as "check by eye".

Needs pypdfium2 and Pillow. Runs locally; nothing is uploaded.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
from collections import Counter


def luminance(rgb):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hexc(rgb):
    return "#%02X%02X%02X" % tuple(int(v) for v in rgb)


def parse_pages(spec, n):
    if not spec:
        return list(range(1, n + 1))
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [p for p in out if 1 <= p <= n]


def check(path, pages=None, dpi=144, max_per_page=12):
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    doc = pdfium.PdfDocument(path)
    findings = []
    checked = 0
    for pno in parse_pages(pages, len(doc)):
        page = doc[pno - 1]
        H = page.get_height()
        img = page.render(scale=dpi / 72).to_pil().convert("RGB")
        px = img.load()
        s = dpi / 72
        tp = page.get_textpage()
        n = tp.count_chars()
        runs = []
        cur = None
        r_, g_, b_, a_ = (ctypes.c_uint() for _ in range(4))
        for i in range(n):
            ch = raw.FPDFText_GetUnicode(tp.raw, i)
            if ch in (0, 0xFFFE) or chr(ch).isspace():
                if ch in (10, 13):
                    cur = None
                elif cur is not None and not cur["text"].endswith(" "):
                    cur["text"] += " "
                continue
            obj = raw.FPDFText_GetTextObject(tp.raw, i)
            if obj and raw.FPDFTextObj_GetTextRenderMode(obj) == 3:   # invisible
                continue
            if not raw.FPDFText_GetFillColor(tp.raw, i, r_, g_, b_, a_) or a_.value == 0:
                continue
            color = (r_.value, g_.value, b_.value)
            l, b, r, t = tp.get_charbox(i)
            ox, oy = ctypes.c_double(), ctypes.c_double()
            raw.FPDFText_GetCharOrigin(tp.raw, i, ox, oy)
            base = oy.value
            size = raw.FPDFText_GetFontSize(tp.raw, i)
            weight = raw.FPDFText_GetFontWeight(tp.raw, i)
            if cur and cur["color"] == color and abs(cur["base"] - base) < 1.5 and l - cur["box"][2] < size:
                cur["box"] = [min(cur["box"][0], l), min(cur["box"][1], b), max(cur["box"][2], r), max(cur["box"][3], t)]
                cur["text"] += chr(ch)
            else:
                cur = {"color": color, "box": [l, b, r, t], "text": chr(ch), "size": size, "weight": weight,
                       "base": base}
                runs.append(cur)
        page_hits = []
        for run in runs:
            if len(run["text"].strip()) < 2:
                continue
            l, b, r, t = run["box"]
            x0, x1 = max(0, int(l * s) - 2), min(img.width - 1, int(r * s) + 2)
            y0, y1 = max(0, int((H - t) * s) - 2), min(img.height - 1, int((H - b) * s) + 2)
            if x1 <= x0 or y1 <= y0:
                continue
            bg = Counter()
            sums = {}
            fg = run["color"]
            step = max(1, (x1 - x0) // 60)
            for yy in (y0, y1):
                for xx in range(x0, x1 + 1, step):
                    p = px[xx, yy]
                    if sum(abs(p[k] - fg[k]) for k in range(3)) > 60:
                        key = (p[0] // 8, p[1] // 8, p[2] // 8)
                        bg[key] += 1
                        acc = sums.setdefault(key, [0, 0, 0])
                        for k in range(3):
                            acc[k] += p[k]
            for xx in (x0, x1):
                for yy in range(y0, y1 + 1, max(1, (y1 - y0) // 10)):
                    p = px[xx, yy]
                    if sum(abs(p[k] - fg[k]) for k in range(3)) > 60:
                        key = (p[0] // 8, p[1] // 8, p[2] // 8)
                        bg[key] += 1
                        acc = sums.setdefault(key, [0, 0, 0])
                        for k in range(3):
                            acc[k] += p[k]
            checked += 1
            if not bg:
                continue
            key, cnt = bg.most_common(1)[0]
            back = tuple(round(v / cnt) for v in sums[key])
            cr = ratio(fg, back)
            large = run["size"] >= 18 or (run["size"] >= 14 and run["weight"] >= 700)
            need = 3.0 if large else 4.5
            if cr < need:
                page_hits.append({"page": pno, "text": run["text"].strip()[:60], "ratio": round(cr, 2),
                                  "needed": need, "text_color": hexc(fg), "background": hexc(back),
                                  "size": round(run["size"], 1), "bbox": [round(v, 1) for v in run["box"]]})
        page_hits.sort(key=lambda h: h["ratio"])
        findings += page_hits[:max_per_page]
    return findings, checked


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--pages", help="e.g. 1-5,8")
    ap.add_argument("--json")
    a = ap.parse_args()
    try:
        hits, checked = check(a.pdf, a.pages)
    except ImportError:
        sys.exit("Needs pypdfium2 and Pillow: pip install pypdfium2 pillow")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(hits, fh, indent=2, ensure_ascii=False)
    print(f"Checked {checked} text runs.")
    if not hits:
        print("No contrast failures found.")
        return
    print(f"{len(hits)} run(s) below the WCAG minimum:\n")
    print("| Page | Text | Ratio | Needs | Text colour | Background |")
    print("|---|---|---|---|---|---|")
    for h in hits:
        print(f"| {h['page']} | {h['text']} | {h['ratio']}:1 | {h['needed']}:1 | {h['text_color']} | {h['background']} |")


if __name__ == "__main__":
    main()
