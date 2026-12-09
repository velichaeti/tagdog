#!/usr/bin/env python3
"""Tagdog fixer: repair PDF/UA failures in place of a copy.

Usage:
    python fix_pdf.py input.pdf output.pdf [--plan plan.json] [--lang en-US]
                      [--title "Document title"] [--artifact-paths]
                      [--no-scope-inference] [--log changes.json]

Two kinds of repair:
  * Safe, mechanical fixes, always applied: MarkInfo, PDF/UA identifier,
    DisplayDocTitle, tab order, link descriptions, note IDs, file-spec keys,
    optional-content names, dangling content references, TH scope inference.
  * Judgment calls, applied only from the plan file Claude writes after looking
    at the document: alt text, heading levels, decorative vs. meaningful
    images, running headers/footers, role mapping. See
    references/fix-plan-schema.md for the plan format.

The output keeps the original Producer and Creator and adds no tool name to
the metadata. The input file is never modified. Nothing is uploaded.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pikepdf
from pikepdf import Array, Dictionary, Name, String

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdfua_core import (  # noqa: E402
    MC_OPEN, PATH_PAINT, STANDARD_TYPES, TEXT_SHOW, FontDecoder, Model, as_list,
    attr, form_is_decorative, heading_level, pdf_str, read_xmp, scan_page,
)

OP = pikepdf.Operator
CSI = pikepdf.ContentStreamInstruction


class Log:
    def __init__(self):
        self.changes = []
        self.skipped = []

    def did(self, what):
        self.changes.append(what)

    def skip(self, what):
        self.skipped.append(what)


# ---------------------------------------------------------------------------
# Content stream helpers
# ---------------------------------------------------------------------------

def read_ins(page):
    return list(pikepdf.parse_content_stream(page))


def write_ins(pdf, page, ins):
    page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(ins))


def bmc_artifact():
    return CSI([Name.Artifact], OP("BMC"))


def emc():
    return CSI([], OP("EMC"))


def bdc(tag, mcid):
    return CSI([Name("/" + tag), Dictionary(MCID=mcid)], OP("BDC"))


def mc_stack_at(ins, idx):
    """Return the open marked-content entries (start index, instruction) at idx."""
    stack = []
    for i in range(idx):
        op = str(ins[i].operator)
        if op in MC_OPEN:
            stack.append((i, ins[i]))
        elif op == "EMC" and stack:
            stack.pop()
    return stack


def matching_emc(ins, start):
    depth = 0
    for i in range(start, len(ins)):
        op = str(ins[i].operator)
        if op in MC_OPEN:
            depth += 1
        elif op == "EMC":
            depth -= 1
            if depth == 0:
                return i
    return None


def is_artifact(instr):
    return instr.operands and str(instr.operands[0]) == "/Artifact"


def image_do_indices(page, ins):
    """Indices in ins of top-level image Do operators, in order."""
    res = page.obj.get("/Resources", Dictionary()).get("/XObject", Dictionary())
    out = []
    for i, x in enumerate(ins):
        if str(x.operator) == "Do":
            xo = res.get(x.operands[0])
            if xo is not None and xo.get("/Subtype") == Name.Image:
                out.append(i)
    return out


def paints(instr, page):
    op = str(instr.operator)
    return op in TEXT_SHOW or op in PATH_PAINT or op in ("Do", "sh", "INLINE IMAGE", "BI")


def page_max_mcid(ins):
    mx = -1
    for x in ins:
        if str(x.operator) == "BDC" and len(x.operands) > 1 and isinstance(x.operands[1], Dictionary):
            if "/MCID" in x.operands[1]:
                mx = max(mx, int(x.operands[1].MCID))
    return mx


# ---------------------------------------------------------------------------
# Structure tree helpers
# ---------------------------------------------------------------------------

class Tree:
    def __init__(self, pdf):
        self.pdf = pdf
        self.sroot = pdf.Root.StructTreeRoot
        self.nums = {}
        pt = self.sroot.get("/ParentTree")
        if pt is not None:
            self._read(pt)

    def _read(self, node, depth=0):
        if depth > 32:
            return
        arr = list(node.get("/Nums", []))
        for i in range(0, len(arr) - 1, 2):
            self.nums[int(arr[i])] = arr[i + 1]
        for kid in node.get("/Kids", []):
            self._read(kid, depth + 1)

    def save(self):
        flat = Array()
        for k in sorted(self.nums):
            flat.append(k)
            flat.append(self.nums[k])
        self.sroot.ParentTree = self.pdf.make_indirect(Dictionary(Nums=flat))
        nxt = (max(self.nums) + 1) if self.nums else 0
        cur = int(self.sroot.get("/ParentTreeNextKey", 0))
        self.sroot.ParentTreeNextKey = max(nxt, cur)

    def page_array(self, page):
        if "/StructParents" not in page.obj:
            key = max([int(self.sroot.get("/ParentTreeNextKey", 0)) - 1] + list(self.nums.keys()) + [-1]) + 1
            page.obj.StructParents = key
            self.nums[key] = self.pdf.make_indirect(Array())
        key = int(page.obj.StructParents)
        arr = self.nums.get(key)
        if not isinstance(arr, Array):
            arr = self.pdf.make_indirect(Array())
            self.nums[key] = arr
        return arr

    def set_mcid(self, page, mcid, elem):
        arr = self.page_array(page)
        while len(arr) <= mcid:
            arr.append(None)
        arr[mcid] = elem if elem is not None else None


def k_list(node):
    k = node.get("/K")
    if k is None:
        node.K = Array()
    elif not isinstance(k, Array):
        node.K = Array([k])
    return node.K


def insert_child(parent, child, after=None):
    kids = k_list(parent)
    child.P = parent
    if after is not None:
        for i, k in enumerate(kids):
            if isinstance(k, Dictionary) and k.is_indirect and k.objgen == after.objgen:
                kids.insert(i + 1, child)
                return
    kids.append(child)


def remove_child(parent, child):
    kids = k_list(parent)
    for i, k in enumerate(list(kids)):
        if isinstance(k, Dictionary) and k.is_indirect and child.is_indirect and k.objgen == child.objgen:
            del kids[i]
            return True
    return False


def placement_for(model: Model, page_no: int, mcid_before):
    """Pick parent and sibling for new content: next to the content that precedes it."""
    owner = model.mcid_owner()
    if mcid_before is not None and (page_no, mcid_before) in owner:
        el = owner[(page_no, mcid_before)]
        # climb out of inline/leaf containers so a figure isn't put inside a paragraph
        while el.parent is not None and el.std in ("Span", "Link", "Lbl", "LBody", "Reference", "Note", "TD", "TH"):
            el = el.parent
        if el.std in ("P", "H", "H1", "H2", "H3", "H4", "H5", "H6", "Figure", "Caption", "Table", "L") and el.parent is not None:
            return el.parent.obj, el.obj
        if el.parent is not None:
            return el.parent.obj, el.obj
        return el.obj, None
    if model.top:
        return model.top[0].obj, None
    return model.struct_root, None


def new_elem(pdf, stype, parent, page, mcid, alt=None):
    e = Dictionary(Type=Name.StructElem, S=Name("/" + stype), P=parent, Pg=page.obj, K=mcid)
    if alt:
        e.Alt = String(alt)
    return pdf.make_indirect(e)


def resolve_target(model, ident):
    el = model.find(str(ident))
    return el


def parse_image_ref(ref):
    m = re.match(r"^p(\d+):do(\d+)$", str(ref).strip())
    if not m:
        raise ValueError(f"bad image ref {ref!r}; expected like p2:do0")
    return int(m.group(1)), int(m.group(2))


# ---------------------------------------------------------------------------
# Content-level repairs (change MCIDs, so run first)
# ---------------------------------------------------------------------------

def add_figure(pdf, tree, item, log):
    page_no, k = parse_image_ref(item["image"])
    alt = (item.get("alt") or "").strip()
    stype = item.get("type", "Figure")
    if not alt and stype == "Figure":
        log.skip(f"add_figure {item['image']}: no alt text given")
        return
    page = pdf.pages[page_no - 1]
    ins = read_ins(page)
    dos = image_do_indices(page, ins)
    if k >= len(dos):
        log.skip(f"add_figure {item['image']}: page has only {len(dos)} image(s)")
        return
    d = dos[k]
    stack = mc_stack_at(ins, d)
    if any(x[1].operands and isinstance(x[1].operands[-1], Dictionary) and "/MCID" in x[1].operands[-1]
           for x in stack):
        log.skip(f"add_figure {item['image']}: already tagged")
        return
    scan = scan_page(pdf, page_no)
    mcid_before = scan.mcid_before_do.get(k)
    mcid = page_max_mcid(ins) + 1
    art = [x for x in stack if is_artifact(x[1])]
    if art:
        s_idx = art[0][0]
        e_idx = matching_emc(ins, s_idx)
        others = [i for i in range(s_idx + 1, e_idx) if i != d and paints(ins[i], page)]
        if not others and e_idx is not None:
            # The artifact wraps only this image: turn the wrapper into the figure tag.
            inner = [i for i in range(s_idx + 1, e_idx) if str(ins[i].operator) in MC_OPEN | {"EMC"}]
            ins[s_idx] = bdc(stype, mcid)
            for i in sorted(inner, reverse=True):
                del ins[i]
            log.did(f"p{page_no}: image Do#{k} un-artifacted and tagged as {stype} (MCID {mcid})")
        else:
            # Close every open sequence from the artifact outwards, tag, then reopen.
            open_from = [x for x in stack if x[0] >= s_idx]
            closers = [emc() for _ in open_from]
            reopen = [x[1] for x in open_from]
            ins[d:d + 1] = closers + [bdc(stype, mcid), ins[d], emc()] + reopen
            log.did(f"p{page_no}: image Do#{k} split out of an artifact and tagged as {stype} (MCID {mcid})")
    else:
        ins[d:d + 1] = [bdc(stype, mcid), ins[d], emc()]
        log.did(f"p{page_no}: untagged image Do#{k} tagged as {stype} (MCID {mcid})")
    write_ins(pdf, page, ins)

    model = Model(pdf)
    if item.get("parent"):
        p_el = resolve_target(model, item["parent"])
        parent = p_el.obj if p_el else None
        after_el = resolve_target(model, item["after"]) if item.get("after") else None
        after = after_el.obj if after_el else None
    else:
        parent, after = placement_for(model, page_no, mcid_before)
    if parent is None:
        parent, after = placement_for(model, page_no, mcid_before)
    elem = new_elem(pdf, stype, parent, page, mcid, alt)
    insert_child(parent, elem, after)
    tree.set_mcid(page, mcid, elem)
    where = f"after {after.objgen[0]} 0" if after is not None else "at end of parent"
    log.did(f"p{page_no}: new <{stype}> {elem.objgen[0]} 0 placed {where}")


def artifact_images(pdf, refs, log):
    for ref in refs:
        page_no, k = parse_image_ref(ref)
        page = pdf.pages[page_no - 1]
        ins = read_ins(page)
        dos = image_do_indices(page, ins)
        if k >= len(dos):
            log.skip(f"artifact_images {ref}: no such image")
            continue
        d = dos[k]
        if mc_stack_at(ins, d):
            log.skip(f"artifact_images {ref}: already inside marked content")
            continue
        ins[d:d + 1] = [bmc_artifact(), ins[d], emc()]
        write_ins(pdf, page, ins)
        log.did(f"p{page_no}: image Do#{k} marked as decorative artifact")


def artifact_text(pdf, rules, log):
    """Wrap untagged BT..ET blocks (headers, footers, page numbers) as artifacts."""
    for rule in rules:
        pages = range(1, len(pdf.pages) + 1) if rule.get("page", "all") == "all" else as_pages(rule["page"])
        rx = re.compile(rule["match"]) if rule.get("match") else None
        for pno in pages:
            page = pdf.pages[pno - 1]
            res = page.obj.get("/Resources", Dictionary())
            ins = read_ins(page)
            out, i, depth, cur = [], 0, 0, None
            changed = 0
            while i < len(ins):
                op = str(ins[i].operator)
                if op in MC_OPEN:
                    depth += 1
                elif op == "EMC":
                    depth = max(0, depth - 1)
                elif op == "Tf":
                    f = res.get("/Font", Dictionary()).get(ins[i].operands[0])
                    cur = FontDecoder(f)
                if op == "BT" and depth == 0:
                    j = i
                    while j < len(ins) and str(ins[j].operator) != "ET":
                        j += 1
                    block = ins[i:j + 1]
                    if any(str(x.operator) in MC_OPEN for x in block):
                        out.extend(block)
                        i = j + 1
                        continue
                    text, dec = [], cur
                    for x in block:
                        o = str(x.operator)
                        if o == "Tf":
                            dec = FontDecoder(res.get("/Font", Dictionary()).get(x.operands[0]))
                        elif o in TEXT_SHOW and dec is not None:
                            if o == "TJ":
                                text += [dec.decode(bytes(s)) for s in x.operands[0] if isinstance(s, pikepdf.String)]
                            elif isinstance(x.operands[-1], pikepdf.String):
                                text.append(dec.decode(bytes(x.operands[-1])))
                    cur = dec
                    t = "".join(text).strip()
                    has_text = any(str(x.operator) in TEXT_SHOW for x in block)
                    if has_text and (rx is None or rx.search(t)):
                        out += [bmc_artifact()] + block + [emc()]
                        changed += 1
                    else:
                        out.extend(block)
                    i = j + 1
                    continue
                out.append(ins[i])
                i += 1
            if changed:
                write_ins(pdf, page, out)
                log.did(f"p{pno}: {changed} untagged text block(s) marked as artifact"
                        + (f" (matching {rule['match']!r})" if rx else ""))


def as_pages(v):
    if isinstance(v, int):
        return [v]
    return [int(x) for x in v]


def artifact_paths(pdf, log):
    """Mark untagged vector graphics (rules, boxes, backgrounds) as artifacts."""
    for pno, page in enumerate(pdf.pages, start=1):
        ins = read_ins(page)
        res = page.obj.get("/Resources", Dictionary()).get("/XObject", Dictionary())
        out, run, depth, n = [], [], 0, 0
        breakers = {"q", "Q", "BT", "ET", "sh", "INLINE IMAGE", "BI"} | MC_OPEN | {"EMC"} | TEXT_SHOW

        def flush():
            nonlocal n
            if run and any(str(x.operator) in PATH_PAINT for x in run):
                out.extend([bmc_artifact()] + run + [emc()])
                n += 1
            else:
                out.extend(run)
            run.clear()

        for x in ins:
            op = str(x.operator)
            if depth == 0 and op == "Do":
                xo = res.get(x.operands[0])
                if xo is not None and xo.get("/Subtype") == Name.Form and form_is_decorative(xo):
                    flush()
                    out.extend([bmc_artifact(), x, emc()])
                    n += 1
                    continue
            if depth == 0 and op not in breakers and op != "Do":
                run.append(x)
                continue
            flush()
            if op in MC_OPEN:
                depth += 1
            elif op == "EMC":
                depth = max(0, depth - 1)
            out.append(x)
        flush()
        if n:
            write_ins(pdf, page, out)
            log.did(f"p{pno}: {n} untagged vector graphic run(s) marked as artifact")


def make_decorative(pdf, tree, refs, log):
    for ref in refs:
        model = Model(pdf)
        el = model.find(str(ref))
        if el is None:
            log.skip(f"decorative {ref}: element not found")
            continue
        targets = []

        def rec(e):
            targets.extend(e.mcids)
            for c in e.children:
                rec(c)

        rec(el)
        by_page = {}
        for pg, mc in targets:
            if pg:
                by_page.setdefault(pg, set()).add(mc)
        for pg, mcs in by_page.items():
            page = pdf.pages[pg - 1]
            ins = read_ins(page)
            for i, x in enumerate(ins):
                if str(x.operator) == "BDC" and len(x.operands) > 1 and isinstance(x.operands[1], Dictionary) \
                        and "/MCID" in x.operands[1] and int(x.operands[1].MCID) in mcs:
                    ins[i] = bmc_artifact()
            write_ins(pdf, page, ins)
            for mc in mcs:
                tree.set_mcid(page, mc, None)
        parent = el.obj.get("/P")
        if parent is not None:
            remove_child(parent, el.obj)
        log.did(f"<{el.s}> {ref} (page {el.page}) made decorative: content marked as artifact, element removed")


def attach_mcids(pdf, tree, items, log):
    for item in items:
        page_no, mcid = int(item["page"]), int(item["mcid"])
        stype = item.get("type", "P")
        model = Model(pdf)
        if (page_no, mcid) in model.mcid_owner():
            log.skip(f"attach_mcid p{page_no} MCID {mcid}: already attached")
            continue
        page = pdf.pages[page_no - 1]
        if item.get("parent"):
            p_el = model.find(str(item["parent"]))
            parent = p_el.obj if p_el else None
            a_el = model.find(str(item["after"])) if item.get("after") else None
            after = a_el.obj if a_el else None
        else:
            prev = [m for m in model.scans[page_no - 1].mcids if m < mcid]
            parent, after = placement_for(model, page_no, max(prev) if prev else None)
        if parent is None:
            log.skip(f"attach_mcid p{page_no} MCID {mcid}: parent not found")
            continue
        elem = new_elem(pdf, stype, parent, page, mcid, item.get("alt"))
        insert_child(parent, elem, after)
        tree.set_mcid(page, mcid, elem)
        log.did(f"p{page_no}: orphan MCID {mcid} attached as <{stype}> {elem.objgen[0]} 0")


# ---------------------------------------------------------------------------
# Structure-level repairs
# ---------------------------------------------------------------------------

def remove_dangling(pdf, tree, log):
    model = Model(pdf)
    present = {s.page: set(s.mcids) for s in model.scans}
    removed = 0
    emptied = []
    for el in model.elems:
        kids = el.obj.get("/K")
        if kids is None:
            continue
        pg_default = el.page
        new = Array()
        dropped = False
        for kid in as_list(kids):
            if isinstance(kid, Dictionary) and kid.get("/Type") == Name.MCR and "/Stm" not in kid:
                pg = model.page_index.get(kid.Pg.objgen) if "/Pg" in kid else pg_default
                if pg and int(kid.MCID) not in present.get(pg, set()):
                    dropped = True
                    continue
            elif not isinstance(kid, Dictionary):
                try:
                    mc = int(kid)
                    if pg_default and mc not in present.get(pg_default, set()):
                        dropped = True
                        continue
                except Exception:
                    pass
            new.append(kid)
        if dropped:
            removed += len(as_list(kids)) - len(new)
            el.obj.K = new
            if len(new) == 0:
                emptied.append(el)
    for el in emptied:
        cur = el
        while cur is not None and cur.parent is not None and len(as_list(cur.obj.get("/K"))) == 0:
            remove_child(cur.parent.obj, cur.obj)
            log.did(f"removed empty <{cur.s}> left behind by dangling references")
            cur = cur.parent
    if removed:
        log.did(f"removed {removed} reference(s) to content that doesn't exist")


def infer_scope(pdf, log, overrides):
    model = Model(pdf)
    n = 0
    for el in model.elems:
        if el.std != "Table":
            continue
        cells = []

        def rows(e, in_head=False):
            for c in e.children:
                if c.std == "TR":
                    yield c, in_head
                elif c.std in ("THead", "TBody", "TFoot"):
                    yield from rows(c, c.std == "THead")

        all_rows = list(rows(el))
        for c in [c for r, _ in all_rows for c in r.children]:
            cells.append(c)
        if any(attr(c.obj, "/Table", "/Headers") is not None for c in cells):
            continue
        for ri, (r, in_head) in enumerate(all_rows):
            for ci, c in enumerate(r.children):
                if c.std != "TH":
                    continue
                want = overrides.get(c.id)
                if want is None:
                    if attr(c.obj, "/Table", "/Scope") is not None:
                        continue
                    want = "Column" if (ri == 0 or in_head) else ("Row" if ci == 0 else "Column")
                set_attr(c.obj, "/Table", "/Scope", Name("/" + want))
                n += 1
    if n:
        log.did(f"set Scope on {n} table header cell(s)")


def table_grid(table_el):
    """Lay a table's cells on a grid, honouring RowSpan/ColSpan.
    Returns rows as lists of (cell Elem, row, col, rowspan, colspan, in_head)."""
    rows = []

    def collect(e, in_head=False):
        for c in e.children:
            if c.std == "TR":
                rows.append((c, in_head))
            elif c.std in ("THead", "TBody", "TFoot"):
                collect(c, c.std == "THead")

    collect(table_el)
    occupied = set()
    placed = []
    for r, (tr, in_head) in enumerate(rows):
        col = 0
        out = []
        for cell in tr.children:
            if cell.std not in ("TH", "TD"):
                continue
            while (r, col) in occupied:
                col += 1
            rs = int(attr(cell.obj, "/Table", "/RowSpan") or 1)
            cs = int(attr(cell.obj, "/Table", "/ColSpan") or 1)
            for dr in range(rs):
                for dc in range(cs):
                    occupied.add((r + dr, col + dc))
            out.append((cell, r, col, rs, cs, in_head))
            col += cs
        placed.append(out)
    return placed


def is_complex(placed):
    spans = any(rs > 1 or cs > 1 for row in placed for (_, _, _, rs, cs, _) in row)
    header_rows = sum(1 for row in placed if row and all(c.std == "TH" for (c, *_ ) in row))
    return spans or header_rows > 1


def link_headers(pdf, log):
    """For complex tables (spans or several header rows), link every data cell to
    its headers with IDs, which is unambiguous where Scope alone isn't."""
    model = Model(pdf)
    n_tables = 0
    for ti, el in enumerate([e for e in model.elems if e.std == "Table"], start=1):
        placed = table_grid(el)
        if not placed or not is_complex(placed):
            continue
        cells = [c for row in placed for c in row]
        if any(attr(c[0].obj, "/Table", "/Headers") is not None for c in cells if c[0].std == "TD"):
            continue
        header_rows = {r for r, row in enumerate(placed) if row and all(c[0].std == "TH" for c in row)}
        ths = [c for c in cells if c[0].std == "TH"]
        for (cell, r, col, rs, cs, _) in ths:
            if not pdf_str(cell.get("/ID", "")):
                cell.obj.ID = String(f"t{ti}-r{r}-c{col}")
        linked = 0
        for (cell, r, col, rs, cs, _) in cells:
            if cell.std != "TD":
                continue
            ids = []
            for (h, hr, hc, hrs, hcs, _) in ths:
                col_overlap = hc < col + cs and col < hc + hcs
                row_overlap = hr < r + rs and r < hr + hrs
                if (hr in header_rows and hr < r and col_overlap) or (row_overlap and hc < col):
                    ids.append(String(pdf_str(h.get("/ID"))))
            if ids:
                set_attr(cell.obj, "/Table", "/Headers", Array(ids))
                linked += 1
        if linked:
            n_tables += 1
    if n_tables:
        log.did(f"linked data cells to their headers (Headers/IDs) in {n_tables} complex table(s)")


def heading_tops(pdf):
    """(page, MCID) -> top y of the text drawn in that marked content."""
    from layout import extract_units
    tops = {}
    for pno, page in enumerate(pdf.pages, start=1):
        try:
            ins = list(pikepdf.parse_content_stream(page))
            units = {u["idx"]: u for u in extract_units(pdf, pno, ins)}
        except Exception:
            continue
        stack = []
        for i, x in enumerate(ins):
            op = str(x.operator)
            if op in MC_OPEN:
                mc = None
                if op == "BDC" and len(x.operands) > 1 and isinstance(x.operands[1], Dictionary) \
                        and "/MCID" in x.operands[1]:
                    mc = int(x.operands[1].MCID)
                stack.append(mc)
            elif op == "EMC":
                if stack:
                    stack.pop()
            elif i in units:
                mc = next((m for m in reversed(stack) if m is not None), None)
                if mc is not None:
                    top = units[i]["bbox"][3]
                    tops[(pno, mc)] = max(tops.get((pno, mc), top), top)
    return tops


def add_bookmarks(pdf, log):
    """Build bookmarks from the heading structure when the file has none."""
    with pdf.open_outline() as outline:
        if len(outline.root):
            return
        model = Model(pdf)
        heads = [(el, heading_level(el.std)) for el in model.elems if heading_level(el.std)]
        if not heads:
            return
        tops = heading_tops(pdf)
        stack = []  # (level, OutlineItem)
        for el, lv in heads:
            title = model.text_of(el, 120) or "Untitled section"
            page = None
            top = None

            def first_mc(e):
                for pg, mc in e.mcids:
                    if pg:
                        return pg, mc
                for c in e.children:
                    r = first_mc(c)
                    if r:
                        return r
                return None

            hit = first_mc(el)
            if hit:
                page = hit[0]
                top = tops.get(hit)
            if page is None:
                continue
            if top is not None:
                item = pikepdf.OutlineItem(title, page - 1, "XYZ", top=top + 6)
            else:
                item = pikepdf.OutlineItem(title, page - 1)
            while stack and stack[-1][0] >= lv:
                stack.pop()
            (stack[-1][1].children if stack else outline.root).append(item)
            stack.append((lv, item))
    n = len(heads)
    log.did(f"created bookmarks from {n} heading(s)")
    root = pdf.Root
    if "/PageMode" not in root:
        root.PageMode = Name.UseOutlines


def set_attr(node, owner, key, value):
    a = node.get("/A")
    for d in as_list(a):
        if isinstance(d, Dictionary) and str(d.get("/O", "")) == owner:
            d[key] = value
            return
    new = Dictionary(O=Name(owner))
    new[key] = value
    if a is None:
        node.A = new
    elif isinstance(a, Array):
        a.append(new)
    else:
        node.A = Array([a, new])


def fix_links_and_annots(pdf, log):
    model = Model(pdf)
    text_for = {}
    for el in model.elems:
        for pg, a in el.objrs:
            try:
                text_for[a.objgen] = model.text_of(el, 200)
            except Exception:
                pass
    n_contents = n_tabs = 0
    for page in pdf.pages:
        annots = page.obj.get("/Annots")
        if annots is not None and len(annots):
            if page.obj.get("/Tabs") != Name.S:
                page.obj.Tabs = Name.S
                n_tabs += 1
            for a in annots:
                if not isinstance(a, Dictionary) or a.get("/Subtype") != Name.Link:
                    continue
                if pdf_str(a.get("/Contents", "")).strip():
                    continue
                desc = text_for.get(a.objgen, "") if a.is_indirect else ""
                if not desc:
                    act = a.get("/A")
                    uri = pdf_str(act.get("/URI", "")) if isinstance(act, Dictionary) else ""
                    if uri:
                        desc = "Link to " + re.sub(r"^https?://(www\.)?", "", uri).rstrip("/")
                    elif isinstance(act, Dictionary) and act.get("/S") == Name.GoTo or "/Dest" in a:
                        desc = "Link to another part of this document"
                    else:
                        desc = "Link"
                a.Contents = String(desc)
                n_contents += 1
    if n_tabs:
        log.did(f"set tab order to follow structure on {n_tabs} page(s)")
    if n_contents:
        log.did(f"added descriptions to {n_contents} link annotation(s)")


def fix_notes(pdf, log):
    model = Model(pdf)
    used = set()
    n = 0
    for el in model.elems:
        if el.std != "Note":
            continue
        nid = pdf_str(el.get("/ID", "")).strip()
        if not nid or nid in used:
            i = len(used) + 1
            while f"note-{i}" in used:
                i += 1
            nid = f"note-{i}"
            el.obj.ID = String(nid)
            n += 1
        used.add(nid)
    if n:
        log.did(f"gave {n} note(s) unique IDs")


def fix_catalog_misc(pdf, log):
    root = pdf.Root
    ocp = root.get("/OCProperties")
    if ocp is not None:
        configs = [ocp.get("/D")] + list(ocp.get("/Configs", []))
        for i, c in enumerate(configs):
            if c is not None and "/Name" not in c:
                c.Name = String("Default" if i == 0 else f"Configuration {i}")
                log.did("named an optional content configuration")
    names = root.get("/Names", Dictionary())
    ef = names.get("/EmbeddedFiles")
    if ef is not None:
        arr = list(ef.get("/Names", []))
        for i in range(1, len(arr), 2):
            spec = arr[i]
            if isinstance(spec, Dictionary):
                fname = pdf_str(spec.get("/UF", spec.get("/F", arr[i - 1])))
                if "/F" not in spec:
                    spec.F = String(fname)
                if "/UF" not in spec:
                    spec.UF = String(fname)
                log.did(f"completed file-name keys for embedded file {fname!r}")


def fix_rolemap(pdf, extra, log):
    sroot = pdf.Root.StructTreeRoot
    rm = sroot.get("/RoleMap")
    if rm is None:
        rm = Dictionary()
    for k in [k for k in rm.keys() if str(k)[1:] in STANDARD_TYPES]:
        del rm[k]
        log.did(f"removed role-mapping of standard type {k}")
    for k, v in (extra or {}).items():
        if v not in STANDARD_TYPES:
            log.skip(f"rolemap {k} -> {v}: target isn't a standard type")
            continue
        rm[Name("/" + k)] = Name("/" + v)
        log.did(f"mapped <{k}> to <{v}>")
    if len(rm):
        sroot.RoleMap = rm


def apply_struct_plan(pdf, plan, log):
    model = Model(pdf)
    for ref, text in (plan.get("alt") or {}).items():
        el = model.find(ref)
        if el is None:
            log.skip(f"alt {ref}: element not found")
            continue
        el.obj.Alt = String(text.strip())
        log.did(f"alt text set on <{el.s}> {ref}")
    for ref, text in (plan.get("actual_text") or {}).items():
        el = model.find(ref)
        if el is None:
            log.skip(f"actual_text {ref}: element not found")
            continue
        el.obj.ActualText = String(text)
        log.did(f"ActualText set on <{el.s}> {ref}")
    for ref, new_type in (plan.get("retag") or {}).items():
        el = model.find(ref)
        if el is None:
            log.skip(f"retag {ref}: element not found")
            continue
        if new_type not in STANDARD_TYPES:
            log.skip(f"retag {ref}: {new_type} isn't a standard type")
            continue
        old = el.s
        el.obj.S = Name("/" + new_type)
        log.did(f"retagged {ref} <{old}> → <{new_type}>")


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

def fix_metadata(pdf, lang, title, src_path, log):
    root = pdf.Root
    tagged = "/StructTreeRoot" in root
    mi = root.get("/MarkInfo")
    if mi is None:
        mi = Dictionary()
        root.MarkInfo = mi
    if tagged and not bool(mi.get("/Marked", False)):
        mi.Marked = True
        log.did("set MarkInfo /Marked true")
    if bool(mi.get("/Suspects", False)):
        mi.Suspects = False
        log.did("cleared MarkInfo /Suspects")
    if lang:
        if pdf_str(root.get("/Lang", "")) != lang:
            root.Lang = String(lang)
            log.did(f"set document language to {lang}")
    elif not pdf_str(root.get("/Lang", "")).strip():
        log.skip("document language not set: pass --lang or put \"lang\" in the plan")
    vp = root.get("/ViewerPreferences")
    if vp is None:
        vp = Dictionary()
        root.ViewerPreferences = vp
    if not bool(vp.get("/DisplayDocTitle", False)):
        vp.DisplayDocTitle = True
        log.did("set DisplayDocTitle true")

    xmp = read_xmp(pdf)
    if not title:
        title = xmp["title"].strip() or (pdf_str(pdf.docinfo.get("/Title", "")).strip() if pdf.docinfo else "")
        if not title and tagged:
            model = Model(pdf)
            for el in model.elems:
                if el.s == "Title" or el.std == "H1":
                    title = model.text_of(el, 150)
                    if title:
                        log.did(f"title taken from the first <{el.s}>: {title!r} (check it)")
                        break
        if not title:
            title = Path(src_path).stem.replace("_", " ").replace("-", " ")
            log.did(f"title taken from the file name: {title!r} (check it)")
    # Keep the original producer: don't let pikepdf stamp itself as editor,
    # and restore (or drop) the XMP toolkit name it writes.
    orig_tk = None
    if "/Metadata" in root:
        m0 = re.search(rb'x:xmptk="([^"]*)"', root.Metadata.read_bytes())
        orig_tk = m0.group(1) if m0 else None
    with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as meta:
        if pdf_str(meta.get("dc:title", "")) != title:
            meta["dc:title"] = title
            log.did("set XMP dc:title")
        if not tagged:
            log.skip("PDF/UA identifier not added: an untagged file can't claim PDF/UA")
        elif pdf_str(meta.get("pdfuaid:part", "")) != "1":
            meta["pdfuaid:part"] = "1"
            log.did("added PDF/UA identifier (pdfuaid:part = 1)")
    raw = root.Metadata.read_bytes()
    if orig_tk is not None:
        raw = re.sub(rb'x:xmptk="[^"]*"', b'x:xmptk="' + orig_tk + b'"', raw)
    else:
        raw = re.sub(rb'\s*x:xmptk="[^"]*"', b"", raw)
    root.Metadata.write(raw)
    if pdf_str(pdf.docinfo.get("/Title", "")) != title:
        pdf.docinfo["/Title"] = String(title)


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--plan", help="JSON fix plan with the judgment calls")
    ap.add_argument("--lang", help="BCP 47 language tag, e.g. en-US")
    ap.add_argument("--title", help="document title")
    ap.add_argument("--artifact-paths", action="store_true",
                    help="mark untagged vector graphics (lines, boxes) as artifacts")
    ap.add_argument("--no-scope-inference", action="store_true")
    ap.add_argument("--no-bookmarks", action="store_true", help="don't create bookmarks from headings")
    ap.add_argument("--log", help="write the change log as JSON here")
    args = ap.parse_args()

    if Path(args.input).resolve() == Path(args.output).resolve():
        sys.exit("Refusing to overwrite the input. Give a different output path.")
    plan = {}
    if args.plan:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    lang = args.lang or plan.get("lang")
    title = args.title or plan.get("title")
    log = Log()

    try:
        pdf = pikepdf.open(args.input)
    except pikepdf.PasswordError:
        sys.exit("The PDF is password-protected. Ask for an unlocked copy.")
    tagged = "/StructTreeRoot" in pdf.Root
    if tagged:
        tree = Tree(pdf)
        for item in plan.get("add_figure", []):
            add_figure(pdf, tree, item, log)
        artifact_images(pdf, plan.get("artifact_images", []), log)
        artifact_text(pdf, plan.get("artifact_text", []), log)
        if args.artifact_paths or plan.get("artifact_paths"):
            artifact_paths(pdf, log)
        make_decorative(pdf, tree, plan.get("decorative", []), log)
        attach_mcids(pdf, tree, plan.get("attach_mcid", []), log)
        tree.save()
        fix_rolemap(pdf, plan.get("rolemap"), log)
        apply_struct_plan(pdf, plan, log)
        remove_dangling(pdf, tree, log)
        if not args.no_scope_inference:
            infer_scope(pdf, log, plan.get("set_scope", {}))
        link_headers(pdf, log)
        fix_notes(pdf, log)
        fix_links_and_annots(pdf, log)
        if not args.no_bookmarks:
            add_bookmarks(pdf, log)
    else:
        log.skip("document is untagged: only metadata was fixed. Re-export from the source with tags.")
        fix_links_and_annots(pdf, log)
    fix_catalog_misc(pdf, log)
    fix_metadata(pdf, lang, title, args.input, log)

    pdf.save(args.output)
    pdf.close()
    result = {"output": args.output, "changes": log.changes, "skipped": log.skipped}
    if args.log:
        Path(args.log).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {args.output}\n")
    print("Changes:")
    for c in log.changes:
        print(f"  ✓ {c}")
    if log.skipped:
        print("\nNot done:")
        for s in log.skipped:
            print(f"  • {s}")


if __name__ == "__main__":
    main()
