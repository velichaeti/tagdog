#!/usr/bin/env python3
"""Tagdog auto-tag, step 1: read the page layout and draft a tag map.

    python layout.py input.pdf OUTDIR [--replace] [--dpi 80]

Writes to OUTDIR:
  layout.json     every piece of page content ("units") with position, font
                  size, boldness and text, grouped into lines, runs and blocks
  draft_map.json  a draft structure (headings, paragraphs, lists, tables,
                  figures, captions, artifacts) in reading order, in the exact
                  format autotag.py applies. Review and correct it.
  layout.md       the draft as a readable table, page by page
  page-N.png      each page with numbered, colour-coded block boxes so you can
                  check classification and reading order at a glance

--replace  treat an already tagged file as untagged: ignore its existing
           tags and draft a new structure from scratch (autotag.py must
           get --replace too).

Nothing is uploaded; this only reads the file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pikepdf
from pikepdf import Dictionary, Name

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdfua_core import FontDecoder, MC_OPEN, PATH_PAINT, TEXT_SHOW, mat_mul  # noqa: E402

BULLET_RE = re.compile(r"^\s*([•‣◦⁃∙▪●○■□–—\-\*·]|\(?\d{1,3}[.)]|\(?[a-zA-Z][.)]|\(?[ivxIVX]{1,5}[.)])(\s|$)")
MARKER_ONLY_RE = re.compile(r"^\s*([•‣◦⁃∙▪●○■□–—\-\*·]|\(?\d{1,3}[.)]|\(?[a-zA-Z][.)]|\(?[ivxIVX]{1,5}[.)])\s*$")
CAPTION_RE = re.compile(r"^\s*(figure|fig\.|exhibit|table|chart|graph|diagram|illustration)\s*[\dA-Z]+\b", re.I)
PAGENUM_RE = re.compile(r"^\W*(page\s*)?\d{1,4}(\s*(of|/)\s*\d{1,4})?\W*$", re.I)
BOLD_RE = re.compile(r"bold|black|heavy|semibold|demibold|demi\b|extrabold|ultrabold", re.I)


# ---------------------------------------------------------------------------
# Loading (shared with autotag.py so unit numbering always matches)
# ---------------------------------------------------------------------------

def strip_marked_content(ins):
    """Drop marked-content operators except optional content (/OC)."""
    out, stack = [], []
    for x in ins:
        op = str(x.operator)
        if op in MC_OPEN:
            keep = bool(x.operands) and str(x.operands[0]) == "/OC"
            stack.append(keep)
            if keep:
                out.append(x)
            continue
        if op == "EMC":
            keep = stack.pop() if stack else True
            if keep:
                out.append(x)
            continue
        out.append(x)
    return out


def strip_forms(pdf, res, seen, depth=0):
    if res is None or depth > 8:
        return
    for _, xo in res.get("/XObject", Dictionary()).items():
        try:
            if xo.get("/Subtype") != Name.Form or xo.objgen in seen:
                continue
            seen.add(xo.objgen)
            ins = list(pikepdf.parse_content_stream(xo))
            if any(str(i.operator) in MC_OPEN for i in ins):
                xo.write(pikepdf.unparse_content_stream(strip_marked_content(ins)))
            strip_forms(pdf, xo.get("/Resources"), seen, depth + 1)
        except Exception:
            continue


def prepare(pdf: pikepdf.Pdf, replace: bool):
    """Return the instruction list of every page, with old tags removed when asked
    (or when the file is untagged and carries stray marked content)."""
    tagged = "/StructTreeRoot" in pdf.Root
    pages_ins = []
    seen = set()
    for page in pdf.pages:
        ins = list(pikepdf.parse_content_stream(page))
        if replace or not tagged:
            ins = strip_marked_content(ins)
            strip_forms(pdf, page.obj.get("/Resources"), seen)
        pages_ins.append(ins)
    return pages_ins


def fingerprint(ins) -> str:
    return hashlib.sha1(pikepdf.unparse_content_stream(ins)).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Fonts: widths and boldness
# ---------------------------------------------------------------------------

class FontInfo:
    def __init__(self, font):
        self.font = font
        self.dec = FontDecoder(font)
        self.type0 = font is not None and font.get("/Subtype") == Name.Type0
        self.code_len = 2 if self.type0 else 1
        self.widths = {}
        self.default = 0.5
        name = str(font.get("/BaseFont", "")) if font is not None else ""
        self.bold = bool(BOLD_RE.search(name))
        fd = None
        if font is None:
            return
        try:
            if self.type0:
                desc = font.DescendantFonts[0]
                fd = desc.get("/FontDescriptor")
                self.default = float(desc.get("/DW", 1000)) / 1000
                w = list(desc.get("/W", []))
                i = 0
                while i < len(w):
                    c = int(w[i])
                    if i + 1 < len(w) and isinstance(w[i + 1], pikepdf.Array):
                        for k, v in enumerate(w[i + 1]):
                            self.widths[c + k] = float(v) / 1000
                        i += 2
                    elif i + 2 < len(w):
                        for k in range(int(w[i]), int(w[i + 1]) + 1):
                            self.widths[k] = float(w[i + 2]) / 1000
                        i += 3
                    else:
                        break
            else:
                fd = font.get("/FontDescriptor")
                first = int(font.get("/FirstChar", 0))
                for k, v in enumerate(font.get("/Widths", [])):
                    self.widths[first + k] = float(v) / 1000
                if fd is not None and "/MissingWidth" in fd:
                    self.default = float(fd.MissingWidth) / 1000
                elif "courier" in name.lower():
                    self.default = 0.6
                else:
                    self.default = 0.52
            if fd is not None:
                if float(fd.get("/FontWeight", 400)) >= 600:
                    self.bold = True
                if int(fd.get("/Flags", 0)) & (1 << 18):
                    self.bold = True
        except Exception:
            pass

    def codes(self, raw: bytes):
        step = self.code_len
        for i in range(0, len(raw) - step + 1, step):
            yield int.from_bytes(raw[i:i + step], "big")

    def width(self, code):
        return self.widths.get(code, self.default)


# ---------------------------------------------------------------------------
# Unit extraction: every top-level painting operator on a page
# ---------------------------------------------------------------------------

def _bbox_pts(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)]


def _apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _form_kind(xo, depth=0):
    """(has_text, has_image) for a Form XObject, and its decoded text."""
    if depth > 6:
        return False, False, ""
    has_t = has_i = False
    text = []
    res = xo.get("/Resources", Dictionary())
    cur = None
    try:
        for x in pikepdf.parse_content_stream(xo):
            op = str(x.operator)
            if op == "Tf":
                cur = FontDecoder(res.get("/Font", Dictionary()).get(x.operands[0]))
            elif op in TEXT_SHOW:
                has_t = True
                if cur is not None:
                    if op == "TJ":
                        text += [cur.decode(bytes(s)) for s in x.operands[0] if isinstance(s, pikepdf.String)]
                    elif isinstance(x.operands[-1], pikepdf.String):
                        text.append(cur.decode(bytes(x.operands[-1])))
            elif op in ("INLINE IMAGE", "BI"):
                has_i = True
            elif op == "Do":
                sub = res.get("/XObject", Dictionary()).get(x.operands[0])
                if sub is None:
                    continue
                if sub.get("/Subtype") == Name.Image:
                    has_i = True
                else:
                    t, i, s = _form_kind(sub, depth + 1)
                    has_t |= t
                    has_i |= i
                    text.append(s)
    except Exception:
        pass
    return has_t, has_i, " ".join(t for t in text if t)


def extract_units(pdf, page_no, ins):
    page = pdf.pages[page_no - 1]
    res = page.obj.get("/Resources", Dictionary())
    fonts = {}
    units = []
    ctm = [1, 0, 0, 1, 0, 0]
    gstack = []
    tm = tlm = [1, 0, 0, 1, 0, 0]
    tc = tw = 0.0
    th = 1.0
    tl = 0.0
    ts = 0.0
    fs = 0.0
    font = None
    path_pts = []

    def finfo(name):
        key = str(name)
        if key not in fonts:
            fonts[key] = FontInfo(res.get("/Font", Dictionary()).get(name))
        return fonts[key]

    def show(raw_items, idx):
        nonlocal tm
        if font is None:
            return
        m = mat_mul(tm, ctm)
        start = 0.0
        adv = 0.0
        text = []
        for item in raw_items:
            if isinstance(item, (bytes, bytearray)):
                for code in font.codes(item):
                    w = font.width(code)
                    adv += (w * fs + tc + (tw if (font.code_len == 1 and code == 32) else 0)) * th
                text.append(font.dec.decode(bytes(item)))
            else:
                adv += -float(item) / 1000 * fs * th
                if float(item) < -200:
                    text.append(" ")
        lo, hi = ts - 0.22 * fs, ts + 0.78 * fs
        pts = [_apply(m, start, lo), _apply(m, adv, lo), _apply(m, start, hi), _apply(m, adv, hi)]
        size = abs(fs) * math.hypot(m[2], m[3])
        t = re.sub(r"\s+", " ", "".join(text))
        units.append({"idx": idx, "kind": "text", "bbox": _bbox_pts(pts), "text": t,
                      "size": round(size, 2), "bold": font.bold,
                      "baseline": round(_apply(m, 0, ts)[1], 2)})
        tm = mat_mul([1, 0, 0, 1, adv, 0], tm)

    for idx, x in enumerate(ins):
        op = str(x.operator)
        o = x.operands
        try:
            if op == "q":
                gstack.append(list(ctm))
            elif op == "Q":
                if gstack:
                    ctm = gstack.pop()
            elif op == "cm":
                ctm = mat_mul([float(v) for v in o], ctm)
            elif op == "BT":
                tm = tlm = [1, 0, 0, 1, 0, 0]
            elif op == "Tf":
                font = finfo(o[0])
                fs = float(o[1])
            elif op == "Tc":
                tc = float(o[0])
            elif op == "Tw":
                tw = float(o[0])
            elif op == "Tz":
                th = float(o[0]) / 100
            elif op == "TL":
                tl = float(o[0])
            elif op == "Ts":
                ts = float(o[0])
            elif op == "Td":
                tlm = mat_mul([1, 0, 0, 1, float(o[0]), float(o[1])], tlm)
                tm = tlm
            elif op == "TD":
                tl = -float(o[1])
                tlm = mat_mul([1, 0, 0, 1, float(o[0]), float(o[1])], tlm)
                tm = tlm
            elif op == "Tm":
                tlm = [float(v) for v in o]
                tm = tlm
            elif op == "T*":
                tlm = mat_mul([1, 0, 0, 1, 0, -tl], tlm)
                tm = tlm
            elif op == "Tj":
                show([bytes(o[0])], idx)
            elif op == "TJ":
                show([bytes(i) if isinstance(i, pikepdf.String) else i for i in o[0]], idx)
            elif op == "'":
                tlm = mat_mul([1, 0, 0, 1, 0, -tl], tlm)
                tm = tlm
                show([bytes(o[0])], idx)
            elif op == '"':
                tw, tc = float(o[0]), float(o[1])
                tlm = mat_mul([1, 0, 0, 1, 0, -tl], tlm)
                tm = tlm
                show([bytes(o[2])], idx)
            elif op in ("m", "l"):
                path_pts.append(_apply(ctm, float(o[0]), float(o[1])))
            elif op in ("c", "v", "y"):
                path_pts.append(_apply(ctm, float(o[-2]), float(o[-1])))
            elif op == "re":
                xx, yy, w, h = (float(v) for v in o)
                path_pts += [_apply(ctm, xx, yy), _apply(ctm, xx + w, yy + h)]
            elif op in PATH_PAINT:
                bb = _bbox_pts(path_pts) if path_pts else [0, 0, 0, 0]
                units.append({"idx": idx, "kind": "path", "bbox": bb, "text": ""})
                path_pts = []
            elif op == "n":
                path_pts = []
            elif op == "sh":
                units.append({"idx": idx, "kind": "shading", "bbox": [0, 0, 0, 0], "text": ""})
            elif op in ("INLINE IMAGE", "BI"):
                units.append({"idx": idx, "kind": "image", "bbox": _bbox_pts([_apply(ctm, a, b) for a in (0, 1) for b in (0, 1)]),
                              "text": "", "name": "(inline)"})
            elif op == "Do":
                xo = res.get("/XObject", Dictionary()).get(o[0])
                if xo is None:
                    continue
                if xo.get("/Subtype") == Name.Image:
                    units.append({"idx": idx, "kind": "image", "name": str(o[0]), "text": "",
                                  "bbox": _bbox_pts([_apply(ctm, a, b) for a in (0, 1) for b in (0, 1)])})
                else:
                    fm = ctm
                    if "/Matrix" in xo:
                        fm = mat_mul([float(v) for v in xo.Matrix], ctm)
                    b = [float(v) for v in xo.get("/BBox", [0, 0, 0, 0])]
                    bb = _bbox_pts([_apply(fm, b[0], b[1]), _apply(fm, b[2], b[1]),
                                    _apply(fm, b[0], b[3]), _apply(fm, b[2], b[3])])
                    has_t, has_i, txt = _form_kind(xo)
                    kind = "form_text" if has_t else ("form_image" if has_i else "form_deco")
                    units.append({"idx": idx, "kind": kind, "name": str(o[0]), "bbox": bb,
                                  "text": re.sub(r"\s+", " ", txt).strip()[:400]})
        except Exception:
            continue
    for i, u in enumerate(units):
        u["id"] = f"p{page_no}.u{i}"
    return units


# ---------------------------------------------------------------------------
# Grouping: lines -> runs -> segments (columns) -> blocks
# ---------------------------------------------------------------------------

def _textlike(u):
    return u["kind"] == "text" or u["kind"] == "form_text"


def group_page(units, width, height):
    texts = [u for u in units if _textlike(u) and (u["text"].strip() or u["kind"] == "form_text")]
    for u in texts:
        if u["kind"] == "form_text":
            u.setdefault("size", 10.0)
            u.setdefault("bold", False)
            u.setdefault("baseline", u["bbox"][1])
    # 1. lines: same baseline
    texts.sort(key=lambda u: (-u["baseline"], u["bbox"][0]))
    lines = []
    for u in texts:
        placed = False
        for ln in lines[-6:]:
            ref = ln[0]
            tol = 0.45 * min(ref["size"], u["size"]) if ref["size"] and u["size"] else 2
            if abs(ref["baseline"] - u["baseline"]) <= max(tol, 1.0):
                ln.append(u)
                placed = True
                break
        if not placed:
            lines.append([u])
    for ln in lines:
        ln.sort(key=lambda u: u["bbox"][0])
    # 2. runs: split a line at gaps wider than ~1 em
    line_runs = []
    for ln in lines:
        runs = [[ln[0]]]
        for u in ln[1:]:
            prev = runs[-1][-1]
            em = max(prev["size"], u["size"], 4)
            if u["bbox"][0] - prev["bbox"][2] > 1.0 * em:
                runs.append([u])
            else:
                runs[-1].append(u)
        line_runs.append(runs)
    # 3. column gutters: x positions crossed by no wide run on most lines
    gutters = find_gutters(line_runs, width)
    # 4. segments: runs of a line on one side of each gutter
    segs = []
    for runs in line_runs:
        groups = defaultdict(list)
        for r in runs:
            col = column_of(r[0]["bbox"][0], r[-1]["bbox"][2], r[0]["baseline"], gutters)
            groups[col].append(r)
        for col, rs in groups.items():
            us = [u for r in rs for u in r]
            marker = len(rs) >= 2 and _is_marker(rs[0])
            segs.append({"col": col, "runs": rs, "units": us, "marker": marker,
                         "bbox": _union([u["bbox"] for u in us]),
                         "baseline": max(u["baseline"] for u in us),
                         "size": _mode_size(us), "bold": all(u["bold"] for u in us if u["kind"] == "text"),
                         "text": " ".join(_join_text(r) for r in rs)})
    # 5. table rows: several runs whose starts line up with the rows next to
    # them. Justified text also has wide gaps, but they never line up.
    segs.sort(key=lambda s: (s["col"], -s["baseline"]))
    for i, sg in enumerate(segs):
        sg["table"] = False
        if len(sg["runs"]) < 2 or sg["marker"]:
            continue
        xs = [r[0]["bbox"][0] for r in sg["runs"][1:]]
        for j in (i - 1, i + 1):
            if 0 <= j < len(segs) and segs[j]["col"] == sg["col"] and len(segs[j]["runs"]) >= 2:
                gap = abs(segs[j]["baseline"] - sg["baseline"])
                if gap > 3.2 * max(sg["size"], 1):
                    continue
                other = [r[0]["bbox"][0] for r in segs[j]["runs"][1:]]
                if sum(1 for x in xs if any(abs(x - o) < 4 for o in other)) >= max(1, len(xs) // 2):
                    sg["table"] = True
                    break
    # 6. blocks
    blocks = []
    for s in segs:
        b = blocks[-1] if blocks else None
        if b is not None and _joins(b, s):
            b["segs"].append(s)
            b["bbox"] = _union([b["bbox"], s["bbox"]])
        else:
            blocks.append({"col": s["col"], "segs": [s], "bbox": s["bbox"], "size": s["size"], "bold": s["bold"],
                           "table": s["table"], "marker": s["marker"]})
    return blocks, gutters


def find_gutters(line_runs, width):
    """Find column gutters: x positions that separate wide runs on many lines.

    Returns a list of (x, y_low, y_high): each gutter only applies within the
    vertical band where the columns actually are, so a page can mix full-width
    text with a two-column section."""
    cands = defaultdict(list)
    for runs in line_runs:
        for a, b in zip(runs, runs[1:]):
            left, right = a[-1]["bbox"][2], b[0]["bbox"][0]
            if right - left > 8:
                # Anchor on the right-hand run's left edge: it's aligned even
                # when the left column is ragged.
                cands[round((right - 4) / 4) * 4].append(a[0]["baseline"])
    found = []
    for x, ys in cands.items():
        if len(ys) < 4:
            continue
        lo, hi = min(ys) - 2, max(ys) + 2
        crossing = left_w = right_w = left_n = right_n = 0
        for runs in line_runs:
            y = runs[0][0]["baseline"]
            if not (lo <= y <= hi):
                continue
            for r in runs:
                x0, x1 = r[0]["bbox"][0], r[-1]["bbox"][2]
                if x0 < x - 3 and x1 > x + 3:
                    crossing += 1
                elif x1 <= x + 3:
                    left_w += x1 - x0
                    left_n += 1
                else:
                    right_w += x1 - x0
                    right_n += 1
        if left_n == 0 or right_n == 0:
            continue
        wide = (left_w / left_n) > 0.22 * width and (right_w / right_n) > 0.22 * width
        if wide and crossing <= max(2, 0.15 * len(ys)):
            # Extend the band up and down until a line actually crosses the gutter
            # (columns drift out of step, so many lines have no gap to vote with).
            order = sorted(line_runs, key=lambda rs: -rs[0][0]["baseline"])
            ys_all = [rs[0][0]["baseline"] for rs in order]

            def crosses(rs):
                return any(r[0]["bbox"][0] < x - 3 and r[-1]["bbox"][2] > x + 3 for r in rs)

            inside = [i for i, y in enumerate(ys_all) if lo <= y <= hi]
            top_i, bot_i = min(inside), max(inside)
            while top_i - 1 >= 0 and not crosses(order[top_i - 1]):
                top_i -= 1
            while bot_i + 1 < len(order) and not crosses(order[bot_i + 1]):
                bot_i += 1
            found.append((x, ys_all[bot_i] - 2, ys_all[top_i] + 2))
    found.sort()
    merged = []
    for g in found:
        if merged and abs(g[0] - merged[-1][0]) <= 30:
            m = merged[-1]
            merged[-1] = (m[0], min(m[1], g[1]), max(m[2], g[2]))
        else:
            merged.append(g)
    return merged


def column_of(x0, x1, y, gutters):
    """Column index of a run; -1 if it spans a gutter (full-width text)."""
    col = 0
    for g, lo, hi in gutters:
        if not (lo - 20 <= y <= hi + 20):
            continue
        if x0 < g - 3 and x1 > g + 3:
            return -1
        if x0 >= g - 3:
            col += 1
    return col


def _is_marker(run):
    """A list marker: a bullet or number on its own, set apart from the item text."""
    t = "".join(u["text"] for u in run).strip()
    width = run[-1]["bbox"][2] - run[0]["bbox"][0]
    em = max(run[0].get("size", 10), 4)
    return bool(MARKER_ONLY_RE.match(t)) or (len(t) <= 1 and width < 1.2 * em)


def _union(bbs):
    return [round(min(b[0] for b in bbs), 2), round(min(b[1] for b in bbs), 2),
            round(max(b[2] for b in bbs), 2), round(max(b[3] for b in bbs), 2)]


def _mode_size(us):
    c = Counter()
    for u in us:
        c[round(u.get("size", 0) * 2) / 2] += max(1, len(u["text"]))
    return c.most_common(1)[0][0] if c else 0


def _join_text(run):
    out = ""
    for u in run:
        t = u["text"]
        if out and not out.endswith(" ") and not t.startswith(" "):
            prev = run[run.index(u) - 1]
            if u["bbox"][0] - prev["bbox"][2] > 0.15 * max(u["size"], 1):
                out += " "
        out += t
    return re.sub(r"\s+", " ", out).strip()


def _joins(b, s):
    last = b["segs"][-1]
    if s["col"] != b["col"]:
        return False
    is_table_row = s["table"]
    if s["marker"]:
        return False
    if b["table"] != is_table_row:
        return False
    size = max(last["size"], s["size"], 1)
    gap = last["baseline"] - s["baseline"]
    if is_table_row:
        if gap > 2.6 * size:
            return False
        xs_prev = [r[0]["bbox"][0] for r in last["runs"]]
        xs = [r[0]["bbox"][0] for r in s["runs"]]
        aligned = sum(1 for x in xs if any(abs(x - p) < 8 for p in xs_prev))
        return aligned >= max(1, len(xs) // 2)
    if gap > 1.75 * size or gap <= 0:
        return False
    if abs(s["size"] - last["size"]) > 0.12 * size:
        return False
    if s["bold"] != last["bold"]:
        return False
    if BULLET_RE.match(s["text"]):
        return False
    ox = min(last["bbox"][2], s["bbox"][2]) - max(last["bbox"][0], s["bbox"][0])
    return ox > 0


# ---------------------------------------------------------------------------
# Draft classification
# ---------------------------------------------------------------------------

def build(pdf_path, replace=False):
    pdf = pikepdf.open(pdf_path)
    pages_ins = prepare(pdf, replace)
    pages = []
    all_blocks = []
    for pno, ins in enumerate(pages_ins, start=1):
        page = pdf.pages[pno - 1]
        mb = [float(v) for v in page.mediabox]
        w, h = mb[2] - mb[0], mb[3] - mb[1]
        units = extract_units(pdf, pno, ins)
        blocks, gutters = group_page(units, w, h)
        for i, b in enumerate(blocks):
            b["page"] = pno
            b["text"] = " ".join(s["text"] for s in b["segs"]).strip()
        pages.append({"page": pno, "width": round(w, 2), "height": round(h, 2), "origin": mb[:2],
                      "fingerprint": fingerprint(ins), "units": units, "blocks": blocks, "gutters": gutters})
        all_blocks += blocks
    n_pages = len(pages)

    # body size: the size carrying the most characters
    sizes = Counter()
    for b in all_blocks:
        sizes[b["size"]] += len(b["text"])
    body = sizes.most_common(1)[0][0] if sizes else 10.0

    # running headers / footers / page numbers
    sig_pages = defaultdict(set)
    for b in all_blocks:
        h = pages[b["page"] - 1]["height"]
        y_mid = (b["bbox"][1] + b["bbox"][3]) / 2 - pages[b["page"] - 1]["origin"][1]
        b["edge"] = y_mid > 0.9 * h or y_mid < 0.1 * h
        if b["edge"]:
            sig_pages[re.sub(r"\d+", "#", b["text"].lower()).strip()].add(b["page"])
    for b in all_blocks:
        sig = re.sub(r"\d+", "#", b["text"].lower()).strip()
        repeated = n_pages >= 2 and len(sig_pages.get(sig, ())) >= max(2, math.ceil(0.5 * n_pages))
        b["draft"] = None
        if b["edge"] and (repeated or PAGENUM_RE.match(b["text"])):
            b["draft"] = "Artifact"

    # headings
    heads = []
    for b in all_blocks:
        if b["draft"] or b["table"]:
            continue
        words = len(b["text"].split())
        nlines = len(b["segs"])
        bigger = b["size"] >= body * 1.18
        bold_head = b["bold"] and b["size"] >= body * 0.95 and words <= 14 and not b["text"].rstrip().endswith((".", ":", ";", ","))
        if (bigger or bold_head) and nlines <= 3 and len(b["text"]) <= 220 and not BULLET_RE.match(b["text"]) \
                and not PAGENUM_RE.match(b["text"]):
            heads.append(b)
    rank_sizes = sorted({b["size"] for b in heads if b["size"] >= body * 1.18}, reverse=True)
    for b in heads:
        if b["size"] in rank_sizes:
            b["level"] = rank_sizes.index(b["size"]) + 1
        else:
            b["level"] = len(rank_sizes) + 1
        b["draft"] = "H"

    # lists, captions, tables, paragraphs
    for b in all_blocks:
        if b["draft"]:
            continue
        if b["table"] and len(b["segs"]) >= 2:
            b["draft"] = "Table"
        elif b["table"]:
            b["table"] = False
            b["draft"] = "P"
        elif b.get("marker") or BULLET_RE.match(b["text"]):
            b["draft"] = "LI"
        elif CAPTION_RE.match(b["text"]):
            b["draft"] = "Caption"
        else:
            b["draft"] = "P"

    # images and forms as units
    image_sig = defaultdict(set)
    for p in pages:
        for u in p["units"]:
            if u["kind"] in ("image", "form_image"):
                image_sig[(u.get("name"), tuple(round(v) for v in u["bbox"]))].add(p["page"])

    # number blocks and order them
    for p in pages:
        order_blocks(p)
        for i, b in enumerate(p["blocks"]):
            b["id"] = f"p{p['page']}.b{i}"

    structure, artifacts, todo = [], [], []
    for p in pages:
        area = p["width"] * p["height"]
        items = []  # (sort key, element)
        for b in p["blocks"]:
            items.append((b["order"], "block", b))
        for u in p["units"]:
            if u["kind"] in ("image", "form_image"):
                bb = u["bbox"]
                a = max(0, bb[2] - bb[0]) * max(0, bb[3] - bb[1])
                rep = len(image_sig[(u.get("name"), tuple(round(v) for v in bb))]) >= 2
                if a < 0.004 * area or (rep and n_pages >= 2):
                    artifacts.append(u["id"])
                    continue
                items.append((image_order(p, u), "image", u))
        items.sort(key=lambda t: t[0])
        pending_list = None
        for _, kind, obj in items:
            if kind == "image":
                pending_list = None
                el = {"type": "Figure", "content": [obj["id"]], "alt": "",
                      "bbox": obj["bbox"]}
                structure.append(el)
                todo.append(f"{obj['id']}: write alt text (or move to artifacts if decorative)")
                continue
            b = obj
            d = b["draft"]
            if d == "Artifact":
                artifacts.append(b["id"])
                continue
            if b.get("edge") and d in ("P", "Caption"):
                todo.append(f"{b['id']} sits in the header/footer area (\"{b['text'][:40]}\"): "
                            "move it to artifacts if it's a running header or footer")
            if d == "LI":
                if pending_list is None:
                    pending_list = {"type": "L", "items": []}
                    structure.append(pending_list)
                pending_list["items"].append([b["id"]])
                continue
            pending_list = None
            if d == "H":
                structure.append({"type": "H", "level": b["level"], "content": [b["id"]]})
            elif d == "Table":
                rows = []
                for li, s in enumerate(b["segs"]):
                    rows.append([{"th": li == 0, "content": [f"{b['id']}.l{li}.r{ri}"]} for ri in range(len(s["runs"]))])
                structure.append({"type": "Table", "rows": rows})
                todo.append(f"{b['id']}: check the table's rows, cells and header row")
            else:
                structure.append({"type": d, "content": [b["id"]]})

    # heading levels: H1 first, no skipped levels
    prev = 0
    for el in structure:
        if el.get("type") == "H":
            lv = el.pop("level")
            lv = 1 if prev == 0 else min(lv, prev + 1)
            el["type"] = f"H{min(lv, 6)}"
            prev = lv
    if prev == 0:
        todo.insert(0, "No headings detected: check whether the document has headings styled as plain text")

    for p in pages:
        for b in p["blocks"]:
            b["lines"] = [{"runs": [[u["id"] for u in r] for r in s["runs"]]} for s in b["segs"]]
            b["units"] = [u["id"] for s in b["segs"] for r in s["runs"] for u in r]
            del b["segs"]
    draft = {"version": 1, "lang": None, "title": None, "replace": replace,
             "structure": structure, "artifacts": artifacts,
             "todo": todo, "body_size": body}
    layout = {"version": 1, "file": str(pdf_path), "replace": replace, "body_size": body, "pages": pages}
    pdf.close()
    return layout, draft


def order_blocks(p):
    """Reading order: full-width blocks split the page into bands; inside a band,
    read each column top to bottom, left column first."""
    w = p["width"]
    blocks = p["blocks"]
    if not p["gutters"]:
        blocks.sort(key=lambda b: (-b["bbox"][3], b["bbox"][0]))
    else:
        full = lambda b: b["col"] == -1 or (b["bbox"][2] - b["bbox"][0]) > 0.55 * w  # noqa: E731
        blocks.sort(key=lambda b: -b["bbox"][3])
        ordered, band = [], []
        for b in blocks:
            if full(b):
                ordered += sorted(band, key=lambda x: (x["col"], -x["bbox"][3]))
                band = []
                ordered.append(b)
            else:
                band.append(b)
        ordered += sorted(band, key=lambda x: (x["col"], -x["bbox"][3]))
        blocks[:] = ordered
    for i, b in enumerate(blocks):
        b["order"] = i


def image_order(p, u):
    """Place an image just after the last block that starts above it in its column."""
    col = column_of(u["bbox"][0], u["bbox"][2], (u["bbox"][1] + u["bbox"][3]) / 2, p["gutters"])
    top = u["bbox"][3]
    best = -0.5
    for b in p["blocks"]:
        if b["bbox"][3] >= top - 2 and (b["col"] == col or (b["bbox"][2] - b["bbox"][0]) > 0.55 * p["width"]):
            best = max(best, b["order"] + 0.5)
    return best


# ---------------------------------------------------------------------------
# Readable outputs
# ---------------------------------------------------------------------------

COLORS = {"H": (200, 30, 90), "P": (30, 110, 200), "LI": (120, 60, 200), "Table": (0, 140, 110),
          "Caption": (220, 120, 0), "Artifact": (150, 150, 150), "Figure": (230, 60, 20)}


def draft_type_of(structure, artifacts):
    t = {}
    for a in artifacts:
        t[a.split(".l")[0]] = "Artifact"

    def walk(els):
        for el in els:
            refs = list(el.get("content", []))
            for it in el.get("items", []):
                refs += it
            for row in el.get("rows", []):
                for c in row:
                    refs += c["content"]
            for r in refs:
                t.setdefault(r.split(".l")[0], el["type"])
            walk(el.get("children", []))

    walk(structure)
    return t


def write_md(layout, draft, path):
    types = draft_type_of(draft["structure"], draft["artifacts"])
    out = [f"# Layout draft: {Path(layout['file']).name}", "",
           f"Body text size: {layout['body_size']} pt. Types are the draft's guesses; check them against the page images.", ""]
    for p in layout["pages"]:
        out.append(f"## Page {p['page']}" + (f" (columns split at x = {[g[0] for g in p['gutters']]})" if p["gutters"] else ""))
        out.append("")
        out.append("| Order | Block | Draft | Size | Bold | Text |")
        out.append("|---|---|---|---|---|---|")
        for b in p["blocks"]:
            txt = b["text"][:90].replace("|", "\\|")
            out.append(f"| {b['order']} | {b['id']} | {types.get(b['id'], '?')} | {b['size']} | "
                       f"{'yes' if b['bold'] else ''} | {txt} |")
        imgs = [u for u in p["units"] if u["kind"] in ("image", "form_image")]
        for u in imgs:
            out.append(f"| – | {u['id']} | {types.get(u['id'], '?')} | image | | bbox {u['bbox']} |")
        out.append("")
    if draft["todo"]:
        out.append("## To check")
        out += [f"- {t}" for t in draft["todo"]]
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


def write_overlays(pdf_path, layout, draft, outdir, dpi):
    try:
        import pypdfium2 as pdfium
        from PIL import ImageDraw
    except ImportError:
        return False
    types = draft_type_of(draft["structure"], draft["artifacts"])
    doc = pdfium.PdfDocument(pdf_path)
    s = dpi / 72
    for p in layout["pages"]:
        img = doc[p["page"] - 1].render(scale=s).to_pil().convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        ox, oy = p["origin"]
        H = p["height"]

        def box(bb):
            return [(bb[0] - ox) * s, (H - (bb[3] - oy)) * s, (bb[2] - ox) * s, (H - (bb[1] - oy)) * s]

        for b in p["blocks"]:
            t = types.get(b["id"], "P")
            key = "H" if t.startswith("H") and t[1:].isdigit() else ("LI" if t == "L" else t)
            c = COLORS.get(key, (30, 110, 200))
            r = box(b["bbox"])
            d.rectangle(r, outline=c + (255,), width=2, fill=c + (28,))
            label = f"{b['order']}·{b['id'].split('.')[1]} {t}"
            d.rectangle([r[0], r[1] - 12, r[0] + 7 * len(label), r[1]], fill=c + (230,))
            d.text((r[0] + 2, r[1] - 12), label, fill=(255, 255, 255, 255))
        for u in p["units"]:
            if u["kind"] in ("image", "form_image"):
                t = types.get(u["id"], "?")
                c = COLORS["Figure"] if t == "Figure" else COLORS["Artifact"]
                r = box(u["bbox"])
                d.rectangle(r, outline=c + (255,), width=3)
                label = f"{u['id'].split('.')[1]} {t}"
                d.rectangle([r[0], r[3], r[0] + 7 * len(label), r[3] + 12], fill=c + (230,))
                d.text((r[0] + 2, r[3]), label, fill=(255, 255, 255, 255))
        img.save(Path(outdir) / f"page-{p['page']}.png")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("outdir")
    ap.add_argument("--replace", action="store_true", help="ignore existing tags and draft from scratch")
    ap.add_argument("--dpi", type=int, default=80)
    ap.add_argument("--no-images", action="store_true")
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    with pikepdf.open(a.pdf) as probe:
        if "/StructTreeRoot" in probe.Root and not a.replace:
            sys.exit("This PDF is already tagged. Use the remediation workflow to repair its tags, or pass "
                     "--replace to discard them and auto-tag from scratch.")
    layout, draft = build(a.pdf, a.replace)
    (out / "layout.json").write_text(json.dumps(layout, ensure_ascii=False), encoding="utf-8")
    (out / "draft_map.json").write_text(json.dumps(draft, indent=1, ensure_ascii=False), encoding="utf-8")
    write_md(layout, draft, out / "layout.md")
    imgs = False if a.no_images else write_overlays(a.pdf, layout, draft, out, a.dpi)
    n_blocks = sum(len(p["blocks"]) for p in layout["pages"])
    print(f"{len(layout['pages'])} page(s), {n_blocks} text blocks, body text {layout['body_size']} pt")
    print(f"Wrote {out/'layout.json'}, {out/'draft_map.json'}, {out/'layout.md'}"
          + (", page-N.png overlays" if imgs else " (no overlays: install pypdfium2)"))
    if draft["todo"]:
        print("\nTo check:")
        for t in draft["todo"]:
            print(f"  • {t}")


if __name__ == "__main__":
    main()
