#!/usr/bin/env python3
"""Print a PDF's structure tree as an outline, with each element's text.

    python inspect_structure.py input.pdf [--page N] [--depth D] [--max-lines 400]

Use it to check reading order, heading levels, list and table nesting, and to
find the ref (e.g. "19 0") of an element before writing it into a fix plan.
"""
import argparse
import sys
from pathlib import Path

import pikepdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdfua_core import Model, pdf_str  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--page", type=int, help="only elements on this page (1-based)")
    ap.add_argument("--depth", type=int, default=99)
    ap.add_argument("--max-lines", type=int, default=400)
    a = ap.parse_args()
    pdf = pikepdf.open(a.pdf)
    m = Model(pdf)
    if m.struct_root is None:
        print("No structure tree: the PDF is untagged.")
        return
    lines = []

    def on_page(el):
        if a.page is None:
            return True
        if el.page == a.page or any(pg == a.page for pg, _ in el.mcids):
            return True
        return any(on_page(c) for c in el.children)

    def rec(el):
        if el.depth > a.depth or not on_page(el):
            return
        tag = el.s if el.s == el.std else f"{el.s}→{el.std}"
        extra = []
        alt = el.get("/Alt")
        if alt is not None:
            extra.append(f'alt="{pdf_str(alt)[:80]}"')
        if el.objrs:
            extra.append(f"annots={len(el.objrs)}")
        own = " ".join(m.scans[pg - 1].mcid_text.get(mc, "") for pg, mc in el.mcids if pg)
        own = own.strip()
        text = f' "{own[:90]}"' if own else ""
        bbox = m.image_bbox(el) if el.std in ("Figure", "Formula") else None
        b = f" bbox={bbox}" if bbox else ""
        lines.append(f"{'  ' * el.depth}<{tag}> [{el.id}] p{el.page or '?'}{b}{text} {' '.join(extra)}".rstrip())
        for c in el.children:
            rec(c)

    for t in m.top:
        rec(t)
    for line in lines[: a.max_lines]:
        print(line)
    if len(lines) > a.max_lines:
        print(f"... {len(lines) - a.max_lines} more lines (use --page to narrow)")


if __name__ == "__main__":
    main()
