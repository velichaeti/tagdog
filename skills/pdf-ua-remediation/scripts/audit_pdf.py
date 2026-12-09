#!/usr/bin/env python3
"""Tagdog audit: check a PDF against the machine-checkable PDF/UA-1 rules.

Usage:
    python audit_pdf.py input.pdf [--json out.json] [--md out.md]

Writes a JSON report (findings + inventory of figures, headings, tables and
links for Claude to review) and a readable Markdown summary. Exit code is 0
when no errors are found, 1 when errors remain, 2 when the file can't be read.

Checkpoint numbers refer to the Matterhorn Protocol 1.1 condition groups.
Everything runs locally; nothing is uploaded.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pikepdf
from pikepdf import Dictionary, Name

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdfua_core import (  # noqa: E402
    STANDARD_TYPES, Model, attr, font_embedded, font_maps_to_unicode, heading_level,
    pdf_str, read_xmp, ref_of,
)

SUSPICIOUS_ALT = re.compile(
    r"^(image|img|picture|pic|figure|graphic|photo|untitled|logo)?[\s_\-]*\d*"
    r"(\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|svg))?$", re.I)


class Findings:
    def __init__(self):
        self.items = []

    def add(self, fid, severity, checkpoint, title, detail, fix, page=None, ref=None, hint=None):
        self.items.append({
            "id": fid, "severity": severity, "checkpoint": checkpoint, "title": title,
            "detail": detail, "fix": fix, "page": page, "ref": ref, "hint": hint,
        })


def audit(path: str, contrast: bool = False) -> dict:
    pdf = pikepdf.open(path)
    f = Findings()
    m = Model(pdf)
    root = pdf.Root
    n_pages = len(pdf.pages)

    # ---------------- Document-level -------------------------------------
    if m.struct_root is None:
        f.add("DOC-UNTAGGED", "error", "01", "Document has no structure tree",
              "The PDF is untagged. Screen readers get no headings, reading order or alt text.",
              "plan", hint="Auto-tag it (layout.py, then autotag.py), or re-export from the source with "
                           "tagging on if the source is available.")
    mark = root.get("/MarkInfo", Dictionary())
    if m.struct_root is not None and not bool(mark.get("/Marked", False)):
        f.add("DOC-MARKED", "error", "01", "MarkInfo /Marked is not true",
              "The catalog doesn't declare the file as tagged.", "auto")
    if bool(mark.get("/Suspects", False)):
        f.add("DOC-SUSPECTS", "warning", "01", "MarkInfo /Suspects is true",
              "The producer flagged its own tagging as unreliable. Review the tags, then clear the flag.", "auto")
    lang = pdf_str(root.get("/Lang", "")).strip()
    if not lang:
        f.add("DOC-LANG", "error", "11", "Document language is not set",
              "Catalog /Lang is missing, so screen readers guess the pronunciation.", "auto",
              hint="Pass --lang with a BCP 47 tag such as en-US or en-IN.")
    xmp = read_xmp(pdf)
    if not xmp["present"]:
        f.add("DOC-XMP", "error", "06", "No XMP metadata stream", "PDF/UA requires XMP metadata.", "auto")
    if not xmp["uaid"]:
        f.add("DOC-UAID", "error", "06", "PDF/UA identifier missing",
              "XMP has no pdfuaid:part, so checkers won't treat the file as PDF/UA.",
              "auto" if m.struct_root is not None else "source",
              hint=None if m.struct_root is not None else "Added only once the file is tagged.")
    if not xmp["title"].strip():
        f.add("DOC-TITLE", "error", "06", "Document title missing",
              "XMP dc:title is empty.", "auto", hint="Pass --title, or let the fixer use the first H1.")
    vp = root.get("/ViewerPreferences", Dictionary())
    if not bool(vp.get("/DisplayDocTitle", False)):
        f.add("DOC-DISPLAYTITLE", "error", "07", "DisplayDocTitle is not true",
              "Viewers show the file name instead of the title.", "auto")
    if pdf.is_encrypted:
        perms = pdf.allow
        if not getattr(perms, "accessibility", True):
            f.add("DOC-ENCRYPT", "error", "26", "Encryption blocks assistive technology",
                  "The permissions deny content extraction for accessibility.", "manual",
                  hint="Re-save without security, or allow 'content copying for accessibility'.")

    # OC configs need names
    ocp = root.get("/OCProperties")
    if ocp is not None:
        configs = [ocp.get("/D")] + list(ocp.get("/Configs", []))
        if any(c is not None and "/Name" not in c for c in configs):
            f.add("OC-NAME", "error", "20", "Optional content configuration without a name",
                  "Every optional content configuration needs /Name.", "auto")

    # Embedded file specs need /F and /UF
    names = root.get("/Names", Dictionary())
    ef = names.get("/EmbeddedFiles")
    if ef is not None:
        arr = list(ef.get("/Names", []))
        for i in range(1, len(arr), 2):
            spec = arr[i]
            if isinstance(spec, Dictionary) and ("/F" not in spec or "/UF" not in spec):
                f.add("FILESPEC-UF", "error", "21", "Embedded file spec missing /F or /UF",
                      "Embedded files need both file-name keys.", "auto", ref=ref_of(spec))

    # ---------------- Content -------------------------------------------
    owner = m.mcid_owner() if m.struct_root is not None else {}
    referenced = set(owner.keys())
    for scan in m.scans:
        p = scan.page
        u = scan.untagged
        if m.struct_root is not None:
            if u["text"]:
                sample = "; ".join(f'"{s}"' for s in scan.untagged_text_samples[:3])
                f.add("CONTENT-UNTAGGED-TEXT", "error", "01", "Text outside the structure tree",
                      f"{u['text']} text operation(s) are neither tagged nor marked as artifacts. {sample}",
                      "plan", page=p,
                      hint="Running headers/footers/page numbers → artifact (re-export or Acrobat). "
                           "Real content → tag it in the source and re-export.")
            if u["path"]:
                f.add("CONTENT-UNTAGGED-PATH", "error", "01", "Vector graphics outside the structure tree",
                      f"{u['path']} path painting operation(s) (lines, boxes, rules) are untagged.",
                      "auto", page=p, hint="The fixer marks these as artifacts with --artifact-paths.")
            if u["shading"]:
                f.add("CONTENT-UNTAGGED-SHADING", "error", "01", "Shading outside the structure tree",
                      f"{u['shading']} shading operation(s) are untagged.", "manual", page=p)
        for img in scan.images:
            if img.state == "untagged" and m.struct_root is not None:
                f.add("CONTENT-UNTAGGED-IMAGE", "error", "01", "Image outside the structure tree",
                      f"Image {img.name} (Do #{img.do_index}) at bbox {img.bbox} is untagged.",
                      "plan", page=p, ref=f"p{p}:do{img.do_index}",
                      hint="Informative → add_figure with alt text. Decorative → artifact_images.")
            elif img.state == "artifact" and not img.in_form and img.do_index >= 0:
                f.add("CONTENT-ARTIFACT-IMAGE", "info", "13", "Image marked as artifact",
                      f"Image {img.name} (Do #{img.do_index}) at bbox {img.bbox} is hidden from screen readers. "
                      "Fine if it's decorative; a defect if it carries meaning (charts, exhibits, diagrams).",
                      "plan", page=p, ref=f"p{p}:do{img.do_index}",
                      hint="If it carries meaning, use add_figure to tag it with alt text.")
        if m.struct_root is not None:
            content_mcids = set(scan.mcids)
            orphans = sorted(mc for mc in content_mcids if (p, mc) not in referenced)
            if orphans:
                f.add("MCR-ORPHAN", "error", "01", "Tagged content not in the structure tree",
                      f"MCIDs {orphans[:20]} are marked in the content but no element points to them, "
                      "so screen readers skip them.", "plan", page=p,
                      hint="Attach with add_element, or mark as artifact if decorative.")
            dupes = [mc for mc, c in Counter(scan.mcids).items() if c > 1]
            if dupes:
                f.add("MCR-DUPLICATE", "error", "01", "Duplicate MCIDs on a page",
                      f"MCIDs {dupes[:20]} occur more than once.", "manual", page=p)
        # Tab order
        page_obj = pdf.pages[p - 1].obj
        if "/Annots" in page_obj and len(page_obj.Annots) and page_obj.get("/Tabs") != Name.S:
            f.add("PAGE-TABS", "error", "28", "Tab order doesn't follow structure",
                  "Pages with annotations need /Tabs /S.", "auto", page=p)

    # ---------------- Structure tree ------------------------------------
    if m.struct_root is not None:
        for (pg, mc), el in owner.items():
            if pg and mc not in set(m.scans[pg - 1].mcids):
                f.add("MCR-DANGLING", "error", "01", "Element points at missing content",
                      f"<{el.s}> references MCID {mc} on page {pg}, which isn't in the page content.",
                      "auto", page=pg, ref=el.id)
            if pg is None:
                f.add("MCR-NOPAGE", "error", "01", "Element content has no page",
                      f"<{el.s}> has MCID {mc} but no /Pg on it or its ancestors.", "manual", ref=el.id)

        # Role mapping
        bad_roles = Counter()
        for el in m.elems:
            if el.std == "?circular":
                f.add("ROLEMAP-CIRCULAR", "error", "02", "Circular role mapping",
                      f"Type {el.s} maps back to itself.", "plan", ref=el.id)
            elif el.std not in STANDARD_TYPES:
                bad_roles[el.s] += 1
        for s, n in bad_roles.items():
            f.add("ROLEMAP-MISSING", "error", "02", "Non-standard tag without role mapping",
                  f"<{s}> is used {n} time(s) but isn't mapped to a standard type.", "plan",
                  hint='Add "rolemap": {"%s": "<standard type>"} to the fix plan.' % s)
        for k, v in m.rolemap.items():
            if k in STANDARD_TYPES:
                f.add("ROLEMAP-STANDARD", "error", "02", "Standard type is remapped",
                      f"RoleMap remaps standard type {k} to {v}.", "auto")

        # Figures and formulas
        for el in m.elems:
            if el.std in ("Figure", "Formula"):
                alt = el.get("/Alt")
                at = el.get("/ActualText")
                alt_s = pdf_str(alt).strip() if alt is not None else ""
                if not alt_s and (at is None or not pdf_str(at).strip()):
                    f.add("FIG-ALT", "error", "13" if el.std == "Figure" else "17",
                          f"{el.std} without alternative text",
                          f"<{el.s}> on page {el.page} has no /Alt.", "plan", page=el.page, ref=el.id,
                          hint="Render it with render_region.py, then write alt text into the plan.")
                elif alt_s and SUSPICIOUS_ALT.match(alt_s):
                    f.add("FIG-ALT-WEAK", "warning", "13", "Alt text looks like a file name",
                          f'<{el.s}> on page {el.page} has alt "{alt_s}".', "plan", page=el.page, ref=el.id)

        # Headings
        levels = [(el, heading_level(el.std)) for el in m.elems if el.std == "H" or heading_level(el.std)]
        numbered = [(el, lv) for el, lv in levels if lv]
        plain = [el for el, lv in levels if not lv]
        if numbered and plain:
            f.add("HEAD-MIXED", "error", "14", "Mixes <H> with numbered headings",
                  f"{len(plain)} <H> and {len(numbered)} <Hn> tags. Use one scheme.", "plan",
                  ref=plain[0].id)
        if numbered:
            if numbered[0][1] != 1:
                f.add("HEAD-FIRST", "error", "14", "First heading isn't H1",
                      f"The first heading is H{numbered[0][1]}.", "plan", page=numbered[0][0].page,
                      ref=numbered[0][0].id)
            prev = None
            for el, lv in numbered:
                if prev is not None and lv > prev + 1:
                    f.add("HEAD-SKIP", "error", "14", "Heading level skipped",
                          f"H{prev} is followed by H{lv} ({m.text_of(el, 60)!r}).", "plan",
                          page=el.page, ref=el.id)
                prev = lv

        # Tables
        for el in m.elems:
            if el.std == "Table":
                cells = []

                def rows(e):
                    for c in e.children:
                        if c.std == "TR":
                            yield c
                        elif c.std in ("THead", "TBody", "TFoot"):
                            yield from rows(c)

                rws = list(rows(el))
                for r in rws:
                    cells.extend(r.children)
                ths = [c for c in cells if c.std == "TH"]
                uses_headers = any(attr(c.obj, "/Table", "/Headers") is not None for c in cells)
                if not rws:
                    f.add("TABLE-NOROWS", "error", "09", "Table has no rows",
                          "A <Table> must contain <TR> (directly or in THead/TBody/TFoot).",
                          "manual", page=el.page, ref=el.id)
                elif not ths:
                    f.add("TABLE-NOHEADER", "warning", "15", "Table has no header cells",
                          "Data tables need <TH>. If it's a layout table, it shouldn't be a <Table>.",
                          "plan", page=el.page, ref=el.id)
                # Complex tables: spans or several header rows need Headers/IDs
                spans = any((attr(c.obj, "/Table", "/RowSpan") or 1) != 1 or (attr(c.obj, "/Table", "/ColSpan") or 1) != 1
                            for c in cells)
                hdr_rows = sum(1 for r in rws if r.children and all(c.std == "TH" for c in r.children))
                if (spans or hdr_rows > 1) and not uses_headers:
                    f.add("TABLE-COMPLEX", "warning", "15", "Complex table without Headers/IDs",
                          "Merged cells or several header rows: Scope alone is ambiguous here.", "auto",
                          page=el.page, ref=el.id, hint="The fixer links each data cell to its headers.")
                widths = set()
                occupied = set()
                for ri, r in enumerate(rws):
                    col = 0
                    for c in r.children:
                        while (ri, col) in occupied:
                            col += 1
                        rs = int(attr(c.obj, "/Table", "/RowSpan") or 1)
                        cs = int(attr(c.obj, "/Table", "/ColSpan") or 1)
                        for dr in range(rs):
                            for dc in range(cs):
                                occupied.add((ri + dr, col + dc))
                        col += cs
                    widths.add(max([cc for (rr, cc) in occupied if rr == ri], default=-1) + 1)
                if len(widths) > 1:
                    f.add("TABLE-IRREGULAR", "warning", "15", "Rows have different numbers of columns",
                          f"Row widths vary: {sorted(widths)}. Missing cells or spans confuse screen readers.",
                          "manual", page=el.page, ref=el.id,
                          hint="Add empty cells or the right RowSpan/ColSpan (Acrobat Table Editor or source).")
                if not uses_headers:
                    missing = [c for c in ths if attr(c.obj, "/Table", "/Scope") is None]
                    if missing:
                        f.add("TABLE-SCOPE", "error", "15", "Header cells without Scope",
                              f"{len(missing)} <TH> in this table have no Scope attribute.", "auto",
                              page=el.page, ref=el.id,
                              hint="The fixer infers Column/Row; override in the plan with set_scope.")
                for c in cells:
                    if c.std not in ("TH", "TD"):
                        f.add("TABLE-CHILD", "error", "09", "Row contains a non-cell element",
                              f"<TR> contains <{c.s}>.", "plan", page=c.page, ref=c.id)
            if el.std in ("TH", "TD") and (el.parent is None or el.parent.std != "TR"):
                f.add("TABLE-CELL-PARENT", "error", "09", "Cell outside a row",
                      f"<{el.s}> is not inside <TR>.", "manual", page=el.page, ref=el.id)
            if el.std == "TR" and (el.parent is None or el.parent.std not in ("Table", "THead", "TBody", "TFoot")):
                f.add("TABLE-ROW-PARENT", "error", "09", "Row outside a table",
                      f"<{el.s}> is not inside a table.", "manual", page=el.page, ref=el.id)

        # Lists
        for el in m.elems:
            if el.std == "L":
                for c in el.children:
                    if c.std not in ("LI", "L", "Caption"):
                        f.add("LIST-CHILD", "error", "09", "List contains a non-item",
                              f"<L> contains <{c.s}>.", "plan", page=c.page, ref=c.id,
                              hint="Retag as LI, or move it out of the list.")
            if el.std == "LI":
                for c in el.children:
                    if c.std not in ("Lbl", "LBody"):
                        f.add("LIST-ITEM-CHILD", "warning", "09", "List item content not in Lbl/LBody",
                              f"<LI> contains <{c.s}>.", "plan", page=c.page, ref=c.id)

        # Notes
        ids = Counter()
        for el in m.elems:
            if el.std == "Note":
                nid = pdf_str(el.get("/ID", "")).strip()
                if not nid:
                    f.add("NOTE-ID", "error", "19", "Note without ID",
                          f"<{el.s}> on page {el.page} has no /ID.", "auto", page=el.page, ref=el.id)
                else:
                    ids[nid] += 1
        for nid, c in ids.items():
            if c > 1:
                f.add("NOTE-ID-DUP", "error", "19", "Duplicate note IDs",
                      f"ID {nid!r} is used {c} times.", "auto")

        # Links and annotations
        tagged_annots = set()
        for el in m.elems:
            for pg, a in el.objrs:
                try:
                    tagged_annots.add(a.objgen)
                except Exception:
                    pass
                if isinstance(a, Dictionary) and a.get("/Subtype") == Name.Link and el.std != "Link":
                    f.add("LINK-PARENT", "error", "28", "Link annotation not inside <Link>",
                          f"A link annotation is referenced from <{el.s}>.", "plan", page=pg, ref=el.id,
                          hint="Retag the element as Link.")
            if el.std == "Link" and not el.objrs:
                f.add("LINK-NOOBJR", "error", "28", "<Link> without a link annotation",
                      f"<{el.s}> ({m.text_of(el, 60)!r}) has no OBJR.", "manual", page=el.page, ref=el.id)
        for i, page in enumerate(pdf.pages):
            for a in page.obj.get("/Annots", []):
                if not isinstance(a, Dictionary):
                    continue
                sub = a.get("/Subtype")
                flags = int(a.get("/F", 0))
                if sub == Name.Popup or (flags & 2):
                    continue
                in_tree = a.is_indirect and a.objgen in tagged_annots
                if sub == Name.Link:
                    if not pdf_str(a.get("/Contents", "")).strip():
                        f.add("ANNOT-CONTENTS", "error", "28", "Link annotation without description",
                              "The link annotation has no /Contents.", "auto", page=i + 1, ref=ref_of(a))
                if sub not in (Name.Popup,) and not in_tree and sub != Name.PrinterMark:
                    f.add("ANNOT-UNTAGGED", "error", "28", f"{str(sub)[1:]} annotation not in the structure tree",
                          "Annotations must be referenced from the structure tree (OBJR).",
                          "manual", page=i + 1, ref=ref_of(a),
                          hint="Re-export with links tagged, or use Acrobat's 'Find > Untagged annotations'.")

    # ---------------- Bookmarks (WCAG 2.4.5; Acrobat checks this) ----------
    with pdf.open_outline() as ol:
        has_outline = len(ol.root) > 0
    if n_pages > 20 and not has_outline:
        f.add("DOC-BOOKMARKS", "warning", "WCAG", "Long document without bookmarks",
              f"{n_pages} pages and no bookmarks.", "auto", hint="The fixer builds them from the headings.")

    # ---------------- Fonts ---------------------------------------------
    seen_fonts = set()
    for scan in m.scans:
        for fkey, (fname, font) in scan.used_fonts.items():
            if fkey in seen_fonts:
                continue
            seen_fonts.add(fkey)
            if not font_maps_to_unicode(font):
                f.add("CHAR-UNICODE", "error", "10", "Text can't be mapped to Unicode",
                      f"{pdf_str(font.get('/BaseFont', fname)).lstrip('/')} (page {scan.page}) has no ToUnicode map, "
                      "so screen readers may read gibberish.", "source", page=scan.page,
                      hint="Re-export from the source; avoid symbol fonts for real text.")
            if font_embedded(font):
                continue
            pg = scan.page
            base = pdf_str(font.get("/BaseFont", fname))
            f.add("FONT-EMBED", "error", "31", "Font not embedded",
                  f"{base.lstrip('/')} (first seen on page {pg}) isn't embedded.", "source", page=pg,
                  hint="Re-export with 'embed all fonts' (Word: Options > Save > Embed fonts).")

    # ---------------- Colour contrast (WCAG 1.4.3, optional) -------------
    if contrast:
        try:
            from check_contrast import check
            hits, _ = check(path)
            for h in hits:
                f.add("CONTRAST-LOW", "warning", "WCAG", "Text contrast below WCAG minimum",
                      f'"{h["text"]}" is {h["ratio"]}:1 ({h["text_color"]} on {h["background"]}); needs {h["needed"]}:1.',
                      "source", page=h["page"],
                      hint="Darken the text or lighten the background in the source (style colours).")
        except ImportError:
            f.add("CONTRAST-SKIPPED", "info", "WCAG", "Contrast not checked",
                  "Install pypdfium2 and Pillow to check colour contrast.", "manual")

    # ---------------- Inventory for Claude -------------------------------
    inventory = {"figures": [], "headings": [], "tables": [], "links": [], "untagged_images": []}
    if m.struct_root is not None:
        for el in m.elems:
            if el.std in ("Figure", "Formula"):
                cap = ""
                if el.parent is not None:
                    for sib in el.parent.children:
                        if sib.std == "Caption":
                            cap = m.text_of(sib, 160)
                inventory["figures"].append({
                    "ref": el.id, "type": el.std, "page": el.page, "bbox": m.image_bbox(el),
                    "alt": pdf_str(el.get("/Alt", "")), "caption": cap,
                    "nearby_text": nearby(m, el)})
            lv = heading_level(el.std)
            if lv or el.std == "H":
                inventory["headings"].append({"ref": el.id, "level": lv, "tag": el.s, "page": el.page,
                                              "text": m.text_of(el, 120)})
            if el.std == "Table":
                inventory["tables"].append({"ref": el.id, "page": el.page, "text": m.text_of(el, 160)})
            if el.std == "Link":
                inventory["links"].append({"ref": el.id, "page": el.page, "text": m.text_of(el, 100)})
    for scan in m.scans:
        for img in scan.images:
            if img.state != "tagged" and not img.in_form and img.do_index >= 0:
                inventory["untagged_images"].append({
                    "ref": f"p{img.page}:do{img.do_index}", "page": img.page, "do_index": img.do_index,
                    "state": img.state, "bbox": img.bbox})

    counts = Counter(x["severity"] for x in f.items)
    summary = {
        "file": str(path), "pages": n_pages, "tagged": m.struct_root is not None,
        "elements": len(m.elems), "errors": counts.get("error", 0),
        "warnings": counts.get("warning", 0), "info": counts.get("info", 0),
        "auto_fixable": sum(1 for x in f.items if x["fix"] == "auto" and x["severity"] != "info"),
        "needs_judgment": sum(1 for x in f.items if x["fix"] == "plan" and x["severity"] != "info"),
        "needs_source_or_manual": sum(1 for x in f.items if x["fix"] in ("source", "manual")),
        "producer": pdf_str(pdf.docinfo.get("/Producer", "")) if pdf.docinfo is not None else "",
    }
    pdf.close()
    return {"summary": summary, "findings": f.items, "inventory": inventory}


def nearby(m: Model, el, limit=200) -> str:
    """Text of the elements just before and after, to give alt text context."""
    # Climb out of wrappers (e.g. a <P> holding only the figure) for context.
    while el.parent is not None and len(el.parent.children) == 1 and el.parent.parent is not None:
        el = el.parent
    if el.parent is None:
        return ""
    sibs = el.parent.children
    try:
        i = sibs.index(el)
    except ValueError:
        return ""
    before = m.text_of(sibs[i - 1], limit) if i > 0 else ""
    after = m.text_of(sibs[i + 1], limit) if i + 1 < len(sibs) else ""
    return f"before: {before!r} | after: {after!r}"


SEV_ICON = {"error": "🔴", "warning": "🟡", "info": "🔵"}
FIX_LABEL = {"auto": "Auto-fix", "plan": "Needs judgment", "source": "Fix in source", "manual": "Manual"}


def to_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [f"# PDF/UA audit: {Path(s['file']).name}", "",
             f"**Pages:** {s['pages']} · **Tagged:** {'yes' if s['tagged'] else 'no'} · "
             f"**Structure elements:** {s['elements']}", "",
             f"| Errors | Warnings | Auto-fixable | Needs judgment | Source / manual |",
             f"|---|---|---|---|---|",
             f"| {s['errors']} | {s['warnings']} | {s['auto_fixable']} | {s['needs_judgment']} | "
             f"{s['needs_source_or_manual']} |", ""]
    if not report["findings"]:
        lines.append("No machine-checkable PDF/UA failures found. Run PAC for the final check, "
                     "then do the human checks (reading order, alt text quality).")
        return "\n".join(lines)
    groups: dict = {}
    for x in report["findings"]:
        groups.setdefault((x["severity"], x["id"], x["title"], x["fix"], x["checkpoint"]), []).append(x)
    order = {"error": 0, "warning": 1, "info": 2}
    lines.append("| | Checkpoint | Issue | Count | Pages | Fix |")
    lines.append("|---|---|---|---|---|---|")
    for key in sorted(groups, key=lambda k: (order[k[0]], k[4], k[1])):
        sev, fid, title, fix, cp = key
        items = groups[key]
        pages = sorted({x["page"] for x in items if x["page"]})
        pg = ", ".join(map(str, pages[:12])) + ("…" if len(pages) > 12 else "")
        lines.append(f"| {SEV_ICON[sev]} | {cp} | {title} (`{fid}`) | {len(items)} | {pg or '–'} | {FIX_LABEL[fix]} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--json", help="write the full report here")
    ap.add_argument("--md", help="write the Markdown summary here")
    ap.add_argument("--contrast", action="store_true", help="also check text colour contrast (WCAG 1.4.3)")
    args = ap.parse_args()
    try:
        report = audit(args.pdf, args.contrast)
    except pikepdf.PasswordError:
        print("The PDF is password-protected. Ask for an unlocked copy.", file=sys.stderr)
        sys.exit(2)
    except Exception as e:  # noqa: BLE001
        print(f"Couldn't read the PDF: {e}", file=sys.stderr)
        sys.exit(2)
    md = to_markdown(report)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.md:
        Path(args.md).write_text(md, encoding="utf-8")
    print(md)
    sys.exit(1 if report["summary"]["errors"] else 0)


if __name__ == "__main__":
    main()
