"""Shared engine for the Tagdog PDF/UA scripts.

Reads a PDF with pikepdf and builds a model of everything the audit and the
fixer need: the structure tree, the marked content on each page, untagged
content, images with their on-page position, annotations, fonts and metadata.

Nothing here touches the network. Requires: pikepdf (pip install pikepdf).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pikepdf
from pikepdf import Array, Dictionary, Name

# ----------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------

# PDF/UA-1 is built on PDF 1.7, so only the ISO 32000-1 types count as
# standard. PDF 2.0 types (Title, Aside, FENote, Sub, Em, Strong,
# DocumentFragment) must be role-mapped to one of these in a PDF/UA-1 file.
STANDARD_TYPES = {
    "Document", "Part", "Art", "Sect", "Div", "BlockQuote", "Caption", "TOC",
    "TOCI", "Index", "NonStruct", "Private", "P", "H", "H1", "H2", "H3", "H4",
    "H5", "H6", "L", "LI", "Lbl", "LBody", "Table", "TR", "TH", "TD", "THead",
    "TBody", "TFoot", "Span", "Quote", "Note", "Reference", "BibEntry", "Code",
    "Link", "Annot", "Ruby", "RB", "RT", "RP", "Warichu", "WT", "WP", "Figure",
    "Formula", "Form",
}

TEXT_SHOW = {"Tj", "TJ", "'", '"'}
PATH_PAINT = {"S", "s", "f", "F", "f*", "B", "B*", "b", "b*"}
MC_OPEN = {"BMC", "BDC"}
TEXT_POS = {"Td", "TD", "T*", "Tm"}

HEADING_RE = re.compile(r"^H([1-6])$")


def ref_of(obj) -> str | None:
    """'12 0' for an indirect object, None for a direct one."""
    try:
        if obj.is_indirect:
            num, gen = obj.objgen
            return f"{num} {gen}"
    except Exception:
        pass
    return None


def as_list(k):
    if k is None:
        return []
    if isinstance(k, Array):
        return list(k)
    return [k]


def pdf_str(v) -> str:
    if v is None:
        return ""
    try:
        return str(v)
    except Exception:
        return ""


def mat_mul(a, b):
    """Multiply two PDF matrices [a b c d e f]: result = a x b."""
    return [
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    ]


def unit_square_bbox(m):
    pts = [(0, 0), (1, 0), (0, 1), (1, 1)]
    xs = [m[0] * x + m[2] * y + m[4] for x, y in pts]
    ys = [m[1] * x + m[3] * y + m[5] for x, y in pts]
    return [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)]


# ----------------------------------------------------------------------------
# Text decoding (best effort, for showing Claude what an element says)
# ----------------------------------------------------------------------------

_HEX = re.compile(r"<([0-9A-Fa-f]+)>")


def _hex_to_text(h: str) -> str:
    try:
        b = bytes.fromhex(h)
        if len(b) % 2 == 0 and len(b) >= 2:
            return b.decode("utf-16-be", errors="ignore")
        return b.decode("latin-1", errors="ignore")
    except Exception:
        return ""


def parse_tounicode(data: bytes) -> tuple[dict[int, str], int]:
    """Minimal ToUnicode CMap parser: bfchar and bfrange. Returns (map, code_len)."""
    text = data.decode("latin-1", errors="ignore")
    cmap: dict[int, str] = {}
    code_len = 1
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            code_len = max(code_len, len(src) // 2)
            cmap[int(src, 16)] = _hex_to_text(dst)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for line in block.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            arr = re.match(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*)\]", line)
            if arr:
                lo, hi = int(arr.group(1), 16), int(arr.group(2), 16)
                code_len = max(code_len, len(arr.group(1)) // 2)
                dsts = _HEX.findall(arr.group(3))
                for i, d in enumerate(dsts):
                    if lo + i <= hi:
                        cmap[lo + i] = _hex_to_text(d)
                continue
            rng = re.match(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", line)
            if rng:
                lo, hi = int(rng.group(1), 16), int(rng.group(2), 16)
                code_len = max(code_len, len(rng.group(1)) // 2)
                base = rng.group(3)
                start = int(base, 16)
                width = len(base)
                for i in range(min(hi - lo + 1, 65536)):
                    cmap[lo + i] = _hex_to_text(format(start + i, f"0{width}X"))
    return cmap, code_len


class FontDecoder:
    def __init__(self, font):
        self.font = font
        self.cmap: dict[int, str] = {}
        self.code_len = 1
        self.is_type0 = False
        if font is None:
            return
        try:
            self.is_type0 = font.get("/Subtype") == Name.Type0
            tu = font.get("/ToUnicode")
            if tu is not None and isinstance(tu, pikepdf.Stream):
                self.cmap, self.code_len = parse_tounicode(tu.read_bytes())
            if self.is_type0:
                self.code_len = max(self.code_len, 2)
        except Exception:
            pass

    def decode(self, raw: bytes) -> str:
        if self.cmap:
            out = []
            step = self.code_len
            for i in range(0, len(raw) - step + 1, step):
                code = int.from_bytes(raw[i:i + step], "big")
                out.append(self.cmap.get(code, ""))
            return "".join(out)
        if self.is_type0:
            return ""  # no ToUnicode: unreadable without the font program
        return "".join(ch for ch in raw.decode("latin-1", errors="ignore") if ch.isprintable())


# ----------------------------------------------------------------------------
# Content stream scanning
# ----------------------------------------------------------------------------

@dataclass
class ImageUse:
    page: int               # 1-based
    do_index: int           # nth image Do on the page's own content stream (0-based)
    name: str
    state: str              # tagged | artifact | untagged
    mcid: int | None
    bbox: list
    in_form: bool = False


@dataclass
class PageScan:
    page: int
    mcids: list = field(default_factory=list)          # in content order
    mcid_text: dict = field(default_factory=dict)       # mcid -> text
    mcid_has_image: dict = field(default_factory=dict)  # mcid -> bbox of image
    untagged: dict = field(default_factory=lambda: {"text": 0, "image": 0, "path": 0, "form": 0, "shading": 0})
    untagged_text_samples: list = field(default_factory=list)
    used_fonts: dict = field(default_factory=dict)      # key -> (name, font dict)
    images: list = field(default_factory=list)
    mcid_before_do: dict = field(default_factory=dict)  # do_index -> last mcid seen before it


def _state(stack):
    mcid = None
    for entry in stack:
        if entry["artifact"]:
            return "artifact", None
    for entry in reversed(stack):
        if entry["mcid"] is not None:
            mcid = entry["mcid"]
            return "tagged", mcid
    return "untagged", None


def _mc_entry(ins):
    ops = ins.operands
    tag = str(ops[0]) if ops else ""
    mcid = None
    if ins.operator == pikepdf.Operator("BDC") and len(ops) > 1:
        props = ops[1]
        if isinstance(props, Dictionary) and "/MCID" in props:
            try:
                mcid = int(props.MCID)
            except Exception:
                mcid = None
    return {"tag": tag, "mcid": mcid, "artifact": tag == "/Artifact"}


def form_is_decorative(xobj, depth=0) -> bool:
    """True when a Form XObject paints only vector paths (no text, no images)."""
    if depth > 6:
        return False
    try:
        res = xobj.get("/Resources", Dictionary())
        for ins in pikepdf.parse_content_stream(xobj):
            op = str(ins.operator)
            if op in TEXT_SHOW or op == "INLINE IMAGE" or op == "BI":
                return False
            if op == "Do":
                sub = res.get("/XObject", Dictionary()).get(ins.operands[0])
                if sub is None:
                    return False
                if sub.get("/Subtype") == Name.Image:
                    return False
                if not form_is_decorative(sub, depth + 1):
                    return False
        return True
    except Exception:
        return False


def scan_page(pdf: pikepdf.Pdf, page_no: int) -> PageScan:
    page = pdf.pages[page_no - 1]
    scan = PageScan(page=page_no)
    resources = page.obj.get("/Resources", Dictionary())
    decoders: dict = {}
    do_counter = [0]
    last_mcid = [None]

    def get_decoder(res, fname):
        key = (id(res), str(fname))
        if key not in decoders:
            font = res.get("/Font", Dictionary()).get(fname)
            decoders[key] = FontDecoder(font) if font is not None else FontDecoder(None)
        return decoders[key]

    def walk(stream_owner, res, stack, ctm, in_form, depth):
        if depth > 8:
            return
        try:
            instructions = pikepdf.parse_content_stream(stream_owner)
        except Exception:
            return
        gstack = []
        cur_font = None
        local_stack = list(stack)
        for ins in instructions:
            op = str(ins.operator)
            if op in MC_OPEN:
                entry = _mc_entry(ins)
                local_stack.append(entry)
                if entry["mcid"] is not None and not in_form:
                    scan.mcids.append(entry["mcid"])
                    last_mcid[0] = entry["mcid"]
                continue
            if op == "EMC":
                if len(local_stack) > len(stack):
                    local_stack.pop()
                continue
            if op == "q":
                gstack.append(list(ctm))
                continue
            if op == "Q":
                if gstack:
                    ctm = gstack.pop()
                continue
            if op == "cm":
                try:
                    m = [float(x) for x in ins.operands]
                    ctm = mat_mul(m, ctm)
                except Exception:
                    pass
                continue
            if op == "Tf":
                cur_font = get_decoder(res, ins.operands[0])
                continue
            state, mcid = _state(local_stack)
            if op in TEXT_SHOW:
                text = ""
                if cur_font is not None and cur_font.font is not None:
                    fo = cur_font.font
                    fkey = fo.objgen if getattr(fo, "is_indirect", False) else id(fo)
                    scan.used_fonts.setdefault(fkey, (str(fo.get("/BaseFont", "?")), fo))
                if cur_font is not None:
                    parts = []
                    if op == "TJ":
                        for item in ins.operands[0]:
                            if isinstance(item, pikepdf.String):
                                parts.append(cur_font.decode(bytes(item)))
                            else:
                                try:
                                    if float(item) < -200:
                                        parts.append(" ")
                                except Exception:
                                    pass
                    else:
                        s = ins.operands[-1]
                        if isinstance(s, pikepdf.String):
                            parts.append(cur_font.decode(bytes(s)))
                    text = "".join(parts)
                if state == "tagged":
                    prev = scan.mcid_text.get(mcid, "")
                    if prev and not prev.endswith(" ") and op in ("'", '"'):
                        prev += " "
                    scan.mcid_text[mcid] = prev + text
                elif state == "untagged":
                    scan.untagged["text"] += 1
                    if text.strip() and len(scan.untagged_text_samples) < 5:
                        scan.untagged_text_samples.append(text.strip()[:80])
                continue
            if op in TEXT_POS:
                if state == "tagged":
                    prev = scan.mcid_text.get(mcid, "")
                    if prev and not prev.endswith(" "):
                        scan.mcid_text[mcid] = prev + " "
                continue
            if op in PATH_PAINT:
                if state == "untagged":
                    scan.untagged["path"] += 1
                continue
            if op == "sh":
                if state == "untagged":
                    scan.untagged["shading"] += 1
                continue
            if op in ("INLINE IMAGE", "BI"):
                bbox = unit_square_bbox(ctm)
                if state == "untagged":
                    scan.untagged["image"] += 1
                if not in_form:
                    scan.images.append(ImageUse(page_no, -1, "(inline image)", state, mcid, bbox))
                if state == "tagged" and mcid is not None:
                    scan.mcid_has_image[mcid] = bbox
                continue
            if op == "Do":
                name = ins.operands[0]
                xobj = res.get("/XObject", Dictionary()).get(name)
                if xobj is None:
                    continue
                subtype = xobj.get("/Subtype")
                if subtype == Name.Image:
                    bbox = unit_square_bbox(ctm)
                    idx = -1
                    if not in_form:
                        idx = do_counter[0]
                        do_counter[0] += 1
                        scan.mcid_before_do[idx] = last_mcid[0]
                    scan.images.append(ImageUse(page_no, idx, str(name), state, mcid, bbox, in_form))
                    if state == "untagged":
                        scan.untagged["image"] += 1
                    if state == "tagged" and mcid is not None:
                        scan.mcid_has_image[mcid] = bbox
                elif subtype == Name.Form:
                    # Walk into the form with the current marked-content state,
                    # so its text, images and paths are judged in context.
                    fres = xobj.get("/Resources", res)
                    fm = ctm
                    if "/Matrix" in xobj:
                        try:
                            fm = mat_mul([float(x) for x in xobj.Matrix], ctm)
                        except Exception:
                            pass
                    walk(xobj, fres, local_stack, fm, True, depth + 1)
                continue

    walk(page.obj, resources, [], [1, 0, 0, 1, 0, 0], False, 0)
    for k, v in list(scan.mcid_text.items()):
        scan.mcid_text[k] = re.sub(r"\s+", " ", v).strip()
    return scan


# ----------------------------------------------------------------------------
# Structure tree model
# ----------------------------------------------------------------------------

@dataclass
class Elem:
    obj: object
    ref: str | None
    path: str
    s: str            # raw /S
    std: str          # role-mapped standard type
    depth: int
    page: int | None  # 1-based page from /Pg (inherited)
    parent: "Elem | None"
    children: list = field(default_factory=list)
    mcids: list = field(default_factory=list)     # (page, mcid)
    objrs: list = field(default_factory=list)     # (page, annot obj)

    @property
    def id(self) -> str:
        return self.ref or self.path

    def get(self, key, default=None):
        try:
            return self.obj.get(key, default)
        except Exception:
            return default


class Model:
    """Everything the audit and fixer need, built in one pass."""

    def __init__(self, pdf: pikepdf.Pdf):
        self.pdf = pdf
        self.root = pdf.Root
        self.page_index = {p.obj.objgen: i + 1 for i, p in enumerate(pdf.pages)}
        self.scans = [scan_page(pdf, i + 1) for i in range(len(pdf.pages))]
        self.struct_root = self.root.get("/StructTreeRoot")
        self.rolemap = {}
        self.rolemap_problems = []
        self.elems: list[Elem] = []
        self.top: list[Elem] = []
        if self.struct_root is not None:
            rm = self.struct_root.get("/RoleMap", Dictionary())
            for k, v in rm.items():
                self.rolemap[str(k)[1:]] = str(v)[1:] if isinstance(v, Name) else str(v)
            self._walk()

    # -- role mapping ---------------------------------------------------
    def resolve(self, s: str) -> str:
        seen = set()
        cur = s
        while cur not in STANDARD_TYPES and cur in self.rolemap:
            if cur in seen:
                return "?circular"
            seen.add(cur)
            cur = self.rolemap[cur]
        return cur

    # -- walking ---------------------------------------------------------
    def _page_of(self, pg):
        try:
            return self.page_index.get(pg.objgen)
        except Exception:
            return None

    def _walk(self):
        visited = set()

        def visit(node, parent, path, depth, inherited_pg):
            key = node.objgen if node.is_indirect else None
            if key is not None:
                if key in visited:
                    return None
                visited.add(key)
            s = str(node.get("/S", "/?"))[1:]
            pg = self._page_of(node["/Pg"]) if "/Pg" in node else inherited_pg
            el = Elem(node, ref_of(node), path, s, self.resolve(s), depth, pg, parent)
            self.elems.append(el)
            for i, kid in enumerate(as_list(node.get("/K"))):
                if isinstance(kid, int) or (hasattr(kid, "__int__") and not isinstance(kid, Dictionary)):
                    try:
                        el.mcids.append((pg, int(kid)))
                    except Exception:
                        pass
                elif isinstance(kid, Dictionary):
                    t = kid.get("/Type")
                    if t == Name.MCR:
                        kpg = self._page_of(kid["/Pg"]) if "/Pg" in kid else pg
                        if "/Stm" in kid:
                            continue  # content in an XObject stream; not checked
                        el.mcids.append((kpg, int(kid.MCID)))
                    elif t == Name.OBJR:
                        kpg = self._page_of(kid["/Pg"]) if "/Pg" in kid else pg
                        el.objrs.append((kpg, kid.get("/Obj")))
                    elif "/S" in kid:
                        child = visit(kid, el, f"{path}/{i}", depth + 1, pg)
                        if child is not None:
                            el.children.append(child)
            return el

        for i, kid in enumerate(as_list(self.struct_root.get("/K"))):
            if isinstance(kid, Dictionary) and "/S" in kid:
                el = visit(kid, None, f"r/{i}", 0, None)
                if el is not None:
                    self.top.append(el)

    # -- lookups ---------------------------------------------------------
    def find(self, ident: str) -> Elem | None:
        for el in self.elems:
            if el.ref == ident or el.path == ident:
                return el
        return None

    def text_of(self, el: Elem, limit=300) -> str:
        parts = []

        def rec(e):
            at = e.get("/ActualText")
            if at is not None:
                parts.append(pdf_str(at))
                return
            for pg, mcid in e.mcids:
                if pg:
                    t = self.scans[pg - 1].mcid_text.get(mcid)
                    if t:
                        parts.append(t)
            for c in e.children:
                rec(c)

        rec(el)
        return re.sub(r"\s+", " ", " ".join(parts)).strip()[:limit]

    def mcid_owner(self):
        owner = {}
        for el in self.elems:
            for pg, mcid in el.mcids:
                owner[(pg, mcid)] = el
        return owner

    def image_bbox(self, el: Elem):
        boxes = []

        def rec(e):
            for pg, mcid in e.mcids:
                if pg and mcid in self.scans[pg - 1].mcid_has_image:
                    boxes.append(self.scans[pg - 1].mcid_has_image[mcid])
            for c in e.children:
                rec(c)

        rec(el)
        a = attr(el.obj, "/Layout", "/BBox")
        if a is not None:
            try:
                return [round(float(x), 2) for x in a]
            except Exception:
                pass
        if not boxes:
            return None
        return [min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes)]


def attr(node, owner: str, key: str):
    """Read an attribute from /A (dict or array of dicts) for a given /O owner."""
    a = node.get("/A") if hasattr(node, "get") else None
    for d in as_list(a):
        if isinstance(d, Dictionary) and str(d.get("/O", "")) == owner and key in d:
            return d[key]
    return None


def heading_level(std: str):
    m = HEADING_RE.match(std)
    return int(m.group(1)) if m else None


# ----------------------------------------------------------------------------
# Metadata helpers
# ----------------------------------------------------------------------------

def read_xmp(pdf: pikepdf.Pdf) -> dict:
    out = {"present": False, "title": "", "uaid": "", "producer": "", "creator_tool": ""}
    if "/Metadata" not in pdf.Root:
        return out
    out["present"] = True
    try:
        meta = pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False)
        out["title"] = pdf_str(meta.get("dc:title", ""))
        out["uaid"] = pdf_str(meta.get("pdfuaid:part", ""))
        out["producer"] = pdf_str(meta.get("pdf:Producer", ""))
        out["creator_tool"] = pdf_str(meta.get("xmp:CreatorTool", ""))
    except Exception:
        pass
    return out


def font_embedded(font) -> bool:
    sub = font.get("/Subtype")
    if sub == Name.Type3:
        return True
    target = font
    if sub == Name.Type0:
        desc = font.get("/DescendantFonts")
        if not desc:
            return False
        target = desc[0]
    fd = target.get("/FontDescriptor")
    if fd is None:
        return False
    return any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))


STANDARD_ENCODINGS = {"/WinAnsiEncoding", "/MacRomanEncoding", "/StandardEncoding", "/MacExpertEncoding"}


def font_maps_to_unicode(font) -> bool:
    """Best-effort check of Matterhorn 10-001: can text in this font map to Unicode?"""
    if "/ToUnicode" in font:
        return True
    sub = font.get("/Subtype")
    if sub in (Name.Type0, Name.Type3):
        return False
    enc = font.get("/Encoding")
    if enc is None:
        # Simple font with built-in encoding: fine for the standard 14 and most
        # Latin text fonts; symbolic fonts are the usual offenders.
        fd = font.get("/FontDescriptor")
        flags = int(fd.get("/Flags", 0)) if fd is not None else 0
        return not (flags & 4)
    if isinstance(enc, Name):
        return str(enc) in STANDARD_ENCODINGS
    base = enc.get("/BaseEncoding") if isinstance(enc, Dictionary) else None
    # Differences arrays with standard glyph names usually map fine.
    return base is None or str(base) in STANDARD_ENCODINGS
