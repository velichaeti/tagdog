#!/usr/bin/env python3
"""Build test PDFs with known PDF/UA defects (no binary fixtures in the repo).

    python tests/make_fixtures.py OUTDIR

Writes OUTDIR/broken.pdf and OUTDIR/untagged.pdf.
Needs reportlab and pikepdf (pip install reportlab pikepdf).
"""
import io
import os
import struct
import sys
import zlib

import pikepdf
from pikepdf import Array, Dictionary, Name, String
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


def png_bytes(w=40, h=30, rgb=(40, 90, 200)):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def font_name():
    import reportlab
    vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf")
    pdfmetrics.registerFont(TTFont("Vera", vera))
    return "Vera"


def draw(path):
    fn = font_name()
    c = canvas.Canvas(path, pagesize=(612, 792))
    img1 = ImageReader(io.BytesIO(png_bytes(rgb=(40, 90, 200))))
    img2 = ImageReader(io.BytesIO(png_bytes(rgb=(200, 60, 40))))
    img3 = ImageReader(io.BytesIO(png_bytes(rgb=(30, 160, 80))))
    # Page 1 -- units in order
    c.setFont(fn, 20); c.drawString(72, 720, "Annual Report")             # T0 H1
    c.setFont(fn, 11); c.drawString(72, 690, "Revenue grew 12 percent.")  # T1 P
    c.setFont(fn, 14); c.drawString(72, 660, "Details")                   # T2 H3 (skip)
    c.drawImage(img1, 72, 560, 120, 90)                                     # I0 Figure no alt
    c.drawImage(img2, 220, 560, 120, 90)                                    # I1 untagged
    c.line(72, 540, 540, 540)                                               # path untagged
    c.setFont(fn, 11)
    c.drawString(72, 510, "Region"); c.drawString(200, 510, "Sales")     # T3 T4 TH
    c.drawString(72, 490, "North"); c.drawString(200, 490, "120")        # T5 T6 TD
    c.drawString(72, 460, "Visit our site")                                # T7 Link
    c.linkURL("https://example.org/report", (72, 455, 160, 472), relative=0)
    c.setFont(fn, 9); c.drawString(300, 40, "Page 1")                      # T8 untagged footer
    c.showPage()
    # Page 2 -- an exhibit hidden as an artifact
    c.setFont(fn, 14); c.drawString(72, 720, "Exhibit 1")                  # T0 H2
    c.drawImage(img3, 72, 520, 240, 180)                                    # I0 wrapped as Artifact
    c.setFont(fn, 9); c.drawString(300, 40, "Page 2")                      # T1 untagged footer
    c.showPage()
    c.save()


def tag(path, out):
    pdf = pikepdf.open(path)
    # Remove anything reportlab set that the fixture should lack
    if "/Lang" in pdf.Root:
        del pdf.Root["/Lang"]
    if "/Title" in pdf.docinfo:
        del pdf.docinfo["/Title"]

    plans = {
        0: {"text": ["H1", "P", "H3", "TH", "TH", "TD", "TD", "Link", None], "img": ["Figure", None]},
        1: {"text": ["H2", None], "img": ["ARTIFACT"]},
    }
    doc = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.Document, K=Array()))
    sroot = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot, K=Array([doc])))
    doc.P = sroot
    parent_nums = Array()

    def elem(stype, parent, page, k):
        e = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name(f"/{stype}"), P=parent, Pg=page.obj, K=k))
        parent.K.append(e)
        return e

    for pno, page in enumerate(pdf.pages):
        ins = list(pikepdf.parse_content_stream(page))
        out_ins = []
        plan = plans[pno]
        ti = ii = 0
        mcid = 0
        mcid_elems = []
        table = tr = None
        i = 0
        pending_text = None
        while i < len(ins):
            op = str(ins[i].operator)
            if op == "BT":
                j = i
                while str(ins[j].operator) != "ET":
                    j += 1
                block = ins[i:j + 1]
                has_text = any(str(x.operator) in ("Tj", "TJ") for x in block)
                if has_text:
                    t = plan["text"][ti]; ti += 1
                    if t is None:
                        out_ins.extend(block)
                    else:
                        out_ins.append(pikepdf.ContentStreamInstruction([Name(f"/{t}"), Dictionary(MCID=mcid)], pikepdf.Operator("BDC")))
                        out_ins.extend(block)
                        out_ins.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("EMC")))
                        if t in ("TH", "TD"):
                            if table is None:
                                table = elem("Table", doc, page, Array())
                            if t == "TH" and tr is None or (t == "TD" and (tr is None or str(tr.K[0].S) == "/TH")):
                                tr = elem("TR", table, page, Array())
                            e = elem(t, tr, page, mcid)
                        elif t == "Link":
                            e = elem("Link", doc, page, Array([mcid]))
                            link_elem = e
                        else:
                            e = elem(t, doc, page, mcid)
                        mcid_elems.append(e)
                        mcid += 1
                else:
                    out_ins.extend(block)
                i = j + 1
                continue
            if op == "Do":
                t = plan["img"][ii]; ii += 1
                if t is None:
                    out_ins.append(ins[i])
                elif t == "ARTIFACT":
                    out_ins.append(pikepdf.ContentStreamInstruction([Name.Artifact], pikepdf.Operator("BMC")))
                    out_ins.append(ins[i])
                    out_ins.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("EMC")))
                else:
                    out_ins.append(pikepdf.ContentStreamInstruction([Name(f"/{t}"), Dictionary(MCID=mcid)], pikepdf.Operator("BDC")))
                    out_ins.append(ins[i])
                    out_ins.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("EMC")))
                    mcid_elems.append(elem(t, doc, page, mcid))
                    mcid += 1
                i += 1
                continue
            out_ins.append(ins[i])
            i += 1
        page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out_ins))
        page.obj.StructParents = pno
        parent_nums.extend([pno, Array(mcid_elems)])
        if pno == 0:
            # dangling MCR: paragraph pointing at MCID 99
            elem("P", doc, page, 99)
            # link annotation -> OBJR in the Link element, no /Contents
            annot = page.obj.Annots[0]
            annot.StructParent = 100
            link_elem.K.append(Dictionary(Type=Name.OBJR, Obj=annot, Pg=page.obj))
            parent_nums.extend([100, link_elem])
    sroot.ParentTree = pdf.make_indirect(Dictionary(Nums=parent_nums))
    sroot.ParentTreeNextKey = 101
    pdf.Root.StructTreeRoot = sroot
    pdf.save(out)


def draw_columns(path):
    """Two pages: full-width title, two text columns, a bulleted list, a table,
    running header and footer. Untagged."""
    import reportlab
    fd = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    pdfmetrics.registerFont(TTFont("Vera", os.path.join(fd, "Vera.ttf")))
    pdfmetrics.registerFont(TTFont("VeraBd", os.path.join(fd, "VeraBd.ttf")))
    words = ("growth margin pricing channel supply demand retail region strategy costs "
             "brand loyalty logistics revenue quarter market").split()
    c = canvas.Canvas(path, pagesize=(612, 792))

    def lines(x, y, n, seed):
        for i in range(n):
            t = " ".join(words[(seed + i * 3 + k) % len(words)] for k in range(5))
            c.drawString(x, y - i * 14, t.capitalize() if i == 0 else t)
        return y - n * 14

    for pno in (1, 2):
        c.setFont("Vera", 9)
        c.drawString(72, 760, "Quarterly Review")
        c.drawString(290, 30, f"Page {pno}")
        if pno == 1:
            c.setFont("VeraBd", 22)
            c.drawString(72, 712, "Quarterly Review 2026")
            c.setFont("VeraBd", 14)
            c.drawString(72, 670, "Overview")
            c.setFont("Vera", 11)
            lines(72, 650, 12, 1)
            y = lines(72, 470, 10, 7)
            c.setFont("VeraBd", 14)
            c.drawString(322, 670, "Outlook")
            c.setFont("Vera", 11)
            y = lines(322, 650, 10, 4)
            for i, item in enumerate(["Expand the northern channel", "Reduce logistics costs"]):
                c.drawString(330, y - 20 - i * 16, "\u2022")
                c.drawString(344, y - 20 - i * 16, item)
        else:
            c.setFont("VeraBd", 14)
            c.drawString(72, 700, "Results by region")
            c.setFont("Vera", 11)
            rows = [("Region", "Revenue", "Margin"), ("North", "120", "8%"), ("South", "95", "11%")]
            for r, row in enumerate(rows):
                for ci, v in enumerate(row):
                    c.setFont("VeraBd" if r == 0 else "Vera", 11)
                    c.drawString(72 + ci * 140, 670 - r * 18, v)
            c.setFont("Vera", 11)
            lines(72, 590, 4, 2)
        c.showPage()
    c.save()


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(outdir, exist_ok=True)
    raw = os.path.join(outdir, "untagged.pdf")
    draw(raw)
    tag(raw, os.path.join(outdir, "broken.pdf"))
    draw_columns(os.path.join(outdir, "columns.pdf"))
    print(f"Wrote {raw} and {os.path.join(outdir, 'broken.pdf')}")


if __name__ == "__main__":
    main()
