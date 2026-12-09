#!/usr/bin/env python3
"""Tagdog auto-tag, step 2: build a complete tag tree from a tag map.

    python autotag.py input.pdf LAYOUT_DIR/layout.json map.json output.pdf
                      [--replace] [--lang en-US]

Every piece of page content ends up either inside a structure element or
marked as an artifact, so "content neither tagged nor artifact" can't occur.
Link annotations get <Link> elements with their text; widgets get <Form>;
other annotations get <Annot>. Run fix_pdf.py and audit_pdf.py afterwards.

Map format: references/autotag-map.md. The map must come from layout.py run
on the same input (the script checks a fingerprint of every page).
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
from layout import MARKER_ONLY_RE, extract_units, fingerprint, prepare  # noqa: E402
from pdfua_core import MC_OPEN, STANDARD_TYPES  # noqa: E402

OP = pikepdf.Operator
CSI = pikepdf.ContentStreamInstruction
BOUNDARY = {"BT", "ET", "q", "Q", "EMC"} | MC_OPEN
CONTAINERS = {"Document", "Part", "Art", "Sect", "Div", "BlockQuote", "TOC", "TOCI", "Index", "NonStruct"}


class MapError(Exception):
    pass


class Node:
    _n = 0

    def __init__(self, typ, parent=None, spec=None):
        Node._n += 1
        self.id = Node._n
        self.type = typ
        self.parent = parent
        self.children = []      # Node, in order
        self.refs = []          # unit refs owned directly (leaf content)
        self.spec = spec or {}
        self.units = []         # resolved (page, unit index) in order
        self.obj = None

    def add(self, typ, spec=None):
        n = Node(typ, self, spec)
        self.children.append(n)
        return n


# ---------------------------------------------------------------------------
# Reference resolution
# ---------------------------------------------------------------------------

class Resolver:
    def __init__(self, layout):
        self.pages = {p["page"]: p for p in layout["pages"]}
        self.unit_index = {}
        for p in layout["pages"]:
            for i, u in enumerate(p["units"]):
                self.unit_index[u["id"]] = (p["page"], i)
        self.blocks = {b["id"]: b for p in layout["pages"] for b in p["blocks"]}

    def resolve(self, ref):
        """Return a list of (page, unit index)."""
        if isinstance(ref, dict):
            if "region" in ref:
                pg = int(ref["page"])
                x0, y0, x1, y1 = ref["region"]
                out = []
                for i, u in enumerate(self.pages[pg]["units"]):
                    b = u["bbox"]
                    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                    if x0 <= cx <= x1 and y0 <= cy <= y1:
                        out.append((pg, i))
                return out
            raise MapError(f"unknown reference object {ref}")
        ref = str(ref).strip()
        m = re.match(r"^p(\d+)\.u(\d+)\.\.(?:p\d+\.u)?(\d+)$", ref)
        if m:
            pg, a, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return [(pg, i) for i in range(a, b + 1) if f"p{pg}.u{i}" in self.unit_index]
        if ref in self.unit_index:
            return [self.unit_index[ref]]
        m = re.match(r"^(p\d+\.b\d+)(?:\.l(\d+))?(?:\.r(\d+))?$", ref)
        if m and m.group(1) in self.blocks:
            b = self.blocks[m.group(1)]
            if m.group(2) is None:
                ids = b["units"]
            else:
                li = int(m.group(2))
                if li >= len(b["lines"]):
                    raise MapError(f"{ref}: block has {len(b['lines'])} line(s)")
                runs = b["lines"][li]["runs"]
                if m.group(3) is None:
                    ids = [u for r in runs for u in r]
                else:
                    ri = int(m.group(3))
                    if ri >= len(runs):
                        raise MapError(f"{ref}: line has {len(runs)} run(s)")
                    ids = runs[ri]
            return [self.unit_index[i] for i in ids]
        raise MapError(f"unknown reference {ref!r}")


# ---------------------------------------------------------------------------
# Map -> node tree
# ---------------------------------------------------------------------------

def build_tree(spec, res: Resolver):
    root = Node("Document")
    claimed = {}
    errors = []

    def claim(node, refs, soft=False):
        for ref in refs:
            try:
                units = res.resolve(ref)
            except MapError as e:
                errors.append(str(e))
                continue
            for u in units:
                if u in claimed:
                    if soft or isinstance(ref, dict):
                        continue
                    errors.append(f"{ref}: unit p{u[0]}.u{u[1]} is already used by element #{claimed[u].id}")
                    continue
                claimed[u] = node
                node.units.append(u)

    def check_type(t):
        if t not in STANDARD_TYPES:
            errors.append(f"type {t!r} isn't a PDF/UA-1 standard structure type")

    def walk(parent, items):
        for el in items:
            t = el.get("type")
            if not t:
                errors.append(f"element without type: {el}")
                continue
            check_type(t)
            if t == "Table":
                tb = parent.add("Table", el)
                for row in el.get("rows", []):
                    tr = tb.add("TR")
                    for cell in row:
                        ct = cell.get("type") or ("TH" if cell.get("th") else "TD")
                        c = tr.add(ct, cell)
                        claim(c, cell.get("content", []))
                continue
            if t == "L":
                lst = parent.add("L", el)
                for item in el.get("items", []):
                    li = lst.add("LI")
                    if isinstance(item, dict):
                        if item.get("label"):
                            claim(li.add("Lbl"), item["label"])
                        body = li.add("LBody")
                        claim(body, item.get("body", []))
                        if item.get("children"):
                            walk(body, item["children"])
                    else:
                        body = Node("LBody", li)
                        claim(body, item)
                        split_label(li, body, res)
                continue
            node = parent.add(t, el)
            claim(node, el.get("content", []))
            if el.get("children"):
                walk(node, el["children"])

    walk(root, spec.get("structure", []))
    art = Node("Artifact")
    claim(art, spec.get("artifacts", []), soft=True)
    if errors:
        raise MapError("\n".join(errors[:40]))
    return root, claimed


def split_label(li, body, res):
    """Move a leading bullet/number unit into <Lbl> when it's a separate unit."""
    if len(body.units) >= 2:
        pg, i = body.units[0]
        u = res.pages[pg]["units"][i]
        if MARKER_ONLY_RE.match(u["text"]) or (u["kind"] == "text" and len(u["text"].strip()) <= 1):
            lbl = Node("Lbl", li)
            lbl.units = [body.units[0]]
            body.units = body.units[1:]
            li.children = [lbl, body]
            return
    li.children = [body]


# ---------------------------------------------------------------------------
# Applying
# ---------------------------------------------------------------------------

def rect_overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("layout")
    ap.add_argument("map")
    ap.add_argument("output")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--lang")
    a = ap.parse_args()
    if Path(a.input).resolve() == Path(a.output).resolve():
        sys.exit("Refusing to overwrite the input. Give a different output path.")
    layout = json.loads(Path(a.layout).read_text(encoding="utf-8"))
    spec = json.loads(Path(a.map).read_text(encoding="utf-8"))
    replace = a.replace or bool(layout.get("replace"))

    pdf = pikepdf.open(a.input)
    if "/StructTreeRoot" in pdf.Root and not replace:
        sys.exit("The PDF is already tagged. Pass --replace to discard its tags and apply the new map.")
    pages_ins = prepare(pdf, replace)
    for pno, ins in enumerate(pages_ins, start=1):
        if fingerprint(ins) != layout["pages"][pno - 1]["fingerprint"]:
            sys.exit(f"Page {pno} doesn't match layout.json. Run layout.py again on this exact file.")

    res = Resolver(layout)
    try:
        root, claimed = build_tree(spec, res)
    except MapError as e:
        sys.exit("The map has problems; nothing was written:\n" + str(e))

    # Remove old structure entirely (replace mode or stray remains).
    for key in ("/StructTreeRoot",):
        if key in pdf.Root:
            del pdf.Root[key]
    for page in pdf.pages:
        if "/StructParents" in page.obj:
            del page.obj["/StructParents"]
        for an in page.obj.get("/Annots", []):
            if isinstance(an, Dictionary) and "/StructParent" in an:
                del an["/StructParent"]

    # Links: which text units sit under which link annotation
    link_of = {}       # (page, unit) -> annot
    annots_by_page = {}
    for pno, page in enumerate(pdf.pages, start=1):
        lst = [an for an in page.obj.get("/Annots", []) if isinstance(an, Dictionary)]
        annots_by_page[pno] = lst
        units = layout["pages"][pno - 1]["units"]
        for an in lst:
            if an.get("/Subtype") != Name.Link:
                continue
            r = [float(v) for v in an.Rect]
            r = [min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])]
            for i, u in enumerate(units):
                if u["kind"] not in ("text", "form_text"):
                    continue
                b = u["bbox"]
                area = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
                if rect_overlap(b, r) / area >= 0.4 and (pno, i) not in link_of:
                    link_of[(pno, i)] = an

    # Rewrite each page's content with MCIDs and artifacts
    mcid_of = {}       # (page, unit) -> mcid
    page_mcids = {}    # page -> list of (mcid, node, annot)
    coverage = {"tagged_chars": 0, "artifact_chars": 0, "artifact_text": []}
    for pno, ins in enumerate(pages_ins, start=1):
        units = layout["pages"][pno - 1]["units"]
        # Fresh extraction must agree with the layout
        fresh = extract_units(pdf, pno, ins)
        if len(fresh) != len(units):
            sys.exit(f"Page {pno}: content changed since layout.py ran.")
        key_at = {}
        for i, u in enumerate(units):
            node = claimed.get((pno, i))
            if node is not None and node.type != "Artifact":
                an = link_of.get((pno, i))
                key_at[u["idx"]] = ("n", node.id, id(an) if an is not None else None, i)
                coverage["tagged_chars"] += len(u["text"])
            else:
                key_at[u["idx"]] = ("a", None, None, i)
                coverage["artifact_chars"] += len(u["text"])
                if u["text"].strip() and (node is None):
                    coverage["artifact_text"].append(f"{u['id']}: {u['text'][:60]}")
        node_by_id = {}

        def index(n):
            node_by_id[n.id] = n
            for c in n.children:
                index(c)

        index(root)
        out, cur, mc = [], None, 0
        lst = []
        units_in_seq = []

        def close():
            nonlocal cur
            if cur is not None:
                out.append(CSI([], OP("EMC")))
                cur = None

        for idx, x in enumerate(ins):
            op = str(x.operator)
            if op in BOUNDARY:
                close()
                out.append(x)
                continue
            k = key_at.get(idx)
            if k is None:
                out.append(x)
                continue
            group = (k[0], k[1], k[2])
            if cur is None or cur[0] != group:
                close()
                if k[0] == "a":
                    out.append(CSI([Name.Artifact], OP("BMC")))
                    cur = (group, None)
                else:
                    node = node_by_id[k[1]]
                    tag = "Link" if k[2] is not None else (node.type if node.type not in CONTAINERS else "Span")
                    out.append(CSI([Name("/" + tag), Dictionary(MCID=mc)], OP("BDC")))
                    an = link_of.get((pno, k[3]))
                    lst.append((mc, node, an))
                    cur = (group, mc)
                    mc += 1
            if cur[1] is not None:
                mcid_of[(pno, k[3])] = cur[1]
            out.append(x)
        close()
        page = pdf.pages[pno - 1]
        page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
        page_mcids[pno] = lst

    # Build structure elements
    sroot = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot))
    parent_tree = {}
    next_key = len(pdf.pages)
    page_arrays = {pno: [None] * len(page_mcids[pno]) for pno in page_mcids}
    page_obj = {pno: pdf.pages[pno - 1].obj for pno in range(1, len(pdf.pages) + 1)}
    used_annots = set()

    def mk(node, parent_obj):
        d = Dictionary(Type=Name.StructElem, S=Name("/" + node.type), P=parent_obj, K=Array())
        o = pdf.make_indirect(d)
        node.obj = o
        sp = node.spec
        if sp.get("alt"):
            o.Alt = String(sp["alt"])
        if sp.get("actual_text"):
            o.ActualText = String(sp["actual_text"])
        if sp.get("lang"):
            o.Lang = String(sp["lang"])
        attrs = Dictionary()
        if node.type in ("TH", "TD"):
            if sp.get("scope") and node.type == "TH":
                attrs.Scope = Name("/" + sp["scope"])
            if int(sp.get("rowspan", 1)) > 1:
                attrs.RowSpan = int(sp["rowspan"])
            if int(sp.get("colspan", 1)) > 1:
                attrs.ColSpan = int(sp["colspan"])
            if len(attrs):
                attrs.O = Name.Table
                o.A = attrs
        return o

    def kid_for(pno, mcid, elem_page):
        if pno == elem_page:
            return mcid
        return Dictionary(Type=Name.MCR, Pg=page_obj[pno], MCID=mcid)

    def build(node, parent_obj):
        nonlocal next_key
        o = mk(node, parent_obj)
        first_page = None
        bboxes = []
        link_elems = {}
        seen = set()
        for (pno, i) in node.units:
            mc = mcid_of.get((pno, i))
            if mc is None or (pno, mc) in seen:
                continue
            seen.add((pno, mc))
            if first_page is None:
                first_page = pno
                o.Pg = page_obj[pno]
            bboxes.append(res.pages[pno]["units"][i]["bbox"])
            an = page_mcids[pno][mc][2]
            if an is not None:
                key = (pno, an.objgen)
                le = link_elems.get(key)
                if le is None:
                    le = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.Link, P=o, Pg=page_obj[pno], K=Array()))
                    link_elems[key] = le
                    o.K.append(le)
                le.K.append(mc)
                page_arrays[pno][mc] = le
            else:
                o.K.append(kid_for(pno, mc, first_page))
                page_arrays[pno][mc] = o
        for (pno, gen), le in link_elems.items():
            an = next(x for x in annots_by_page[pno] if x.objgen == gen)
            an.StructParent = next_key
            parent_tree[next_key] = le
            next_key += 1
            le.K.append(Dictionary(Type=Name.OBJR, Obj=an, Pg=page_obj[pno]))
            used_annots.add(gen)
        if node.type in ("Figure", "Formula", "Table") and bboxes:
            bb = node.spec.get("bbox") or [min(b[0] for b in bboxes), min(b[1] for b in bboxes),
                                           max(b[2] for b in bboxes), max(b[3] for b in bboxes)]
            layout_attr = Dictionary(O=Name.Layout, BBox=Array([float(v) for v in bb]), Placement=Name.Block)
            if "/A" in o:
                o.A = Array([o.A, layout_attr])
            else:
                o.A = layout_attr
        for c in node.children:
            co = build(c, o)
            if co is not None:
                o.K.append(co)
        if len(o.K) == 0 and node.type not in ("TD", "TH") and node.type != "Document":
            return None  # drop empty elements (e.g. content that resolved to nothing)
        return o

    doc = build(root, sroot)
    # Annotations not attached through link text
    for pno in range(1, len(pdf.pages) + 1):
        for an in annots_by_page[pno]:
            sub = an.get("/Subtype")
            if sub == Name.Popup or int(an.get("/F", 0)) & 2 or an.objgen in used_annots:
                continue
            typ = "Link" if sub == Name.Link else ("Form" if sub == Name.Widget else "Annot")
            el = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name("/" + typ), P=doc, Pg=page_obj[pno],
                                              K=Array([Dictionary(Type=Name.OBJR, Obj=an, Pg=page_obj[pno])])))
            if typ != "Link" and "/Contents" in an:
                el.Alt = String(str(an.Contents))
            doc.K.append(el)
            an.StructParent = next_key
            parent_tree[next_key] = el
            next_key += 1
    sroot.K = Array([doc])
    nums = Array()
    for pno in range(1, len(pdf.pages) + 1):
        page_obj[pno].StructParents = pno - 1
        nums.append(pno - 1)
        nums.append(pdf.make_indirect(Array(page_arrays[pno])))
    for k in sorted(parent_tree):
        nums.append(k)
        nums.append(parent_tree[k])
    sroot.ParentTree = pdf.make_indirect(Dictionary(Nums=nums))
    sroot.ParentTreeNextKey = next_key
    pdf.Root.StructTreeRoot = sroot
    mi = pdf.Root.get("/MarkInfo", Dictionary())
    mi.Marked = True
    if "/Suspects" in mi:
        mi.Suspects = False
    pdf.Root.MarkInfo = mi
    lang = a.lang or spec.get("lang")
    if lang:
        pdf.Root.Lang = String(lang)
    for page in pdf.pages:
        if "/Annots" in page.obj and len(page.obj.Annots):
            page.obj.Tabs = Name.S
    pdf.save(a.output)

    n_el = sum(1 for _ in iter_nodes(root))
    total = coverage["tagged_chars"] + coverage["artifact_chars"]
    pct = 100 * coverage["tagged_chars"] / total if total else 100
    print(f"Saved {a.output}")
    print(f"  {n_el} structure elements, {sum(len(v) for v in page_mcids.values())} tagged content sequences")
    print(f"  {pct:.1f}% of text characters tagged; the rest marked as artifacts")
    unlisted = coverage["artifact_text"]
    if unlisted:
        print(f"\n{len(unlisted)} text unit(s) weren't in the map and became artifacts. "
              "Check none of them is real content:")
        for t in unlisted[:25]:
            print(f"  • {t}")
        if len(unlisted) > 25:
            print(f"  … and {len(unlisted) - 25} more")
    print("\nNext: fix_pdf.py (title, PDF/UA identifier, table scope, link text, bookmarks), then audit_pdf.py.")


def iter_nodes(n):
    yield n
    for c in n.children:
        yield from iter_nodes(c)


if __name__ == "__main__":
    main()
