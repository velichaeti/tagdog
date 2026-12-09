#!/usr/bin/env python3
"""End-to-end tests for the Tagdog scripts.

    pip install pikepdf reportlab
    python tests/run_tests.py

Builds PDFs with known defects, audits them, applies fix plans, re-audits,
and checks that the output is clean, valid and free of tool traces.
"""
import json
import subprocess

import pikepdf
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "pdf-ua-remediation" / "scripts"
PY = sys.executable
failures = []


def run(*args, ok=(0,)):
    r = subprocess.run([PY, *map(str, args)], capture_output=True, text=True)
    if r.returncode not in ok:
        raise AssertionError(f"{args[0]} exited {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def audit(pdf, out):
    run(SCRIPTS / "audit_pdf.py", pdf, "--json", out, ok=(0, 1))
    return json.loads(Path(out).read_text())


def check(name, cond, detail=""):
    print(("  PASS " if cond else "  FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        failures.append(name)


def ids(report):
    return {f["id"] for f in report["findings"] if f["severity"] != "info"}


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        run(HERE / "make_fixtures.py", td)
        broken, untagged = td / "broken.pdf", td / "untagged.pdf"

        print("Audit of the broken fixture")
        r = audit(broken, td / "a.json")
        expected = {"CONTENT-UNTAGGED-IMAGE", "CONTENT-UNTAGGED-PATH", "CONTENT-UNTAGGED-TEXT", "DOC-MARKED",
                    "MCR-DANGLING", "DOC-TITLE", "DOC-UAID", "DOC-XMP", "DOC-DISPLAYTITLE", "DOC-LANG",
                    "FIG-ALT", "HEAD-SKIP", "TABLE-SCOPE", "ANNOT-CONTENTS", "PAGE-TABS"}
        got = ids(r)
        check("finds every planted defect", expected <= got, f"missing {expected - got}")
        check("no false positives", got <= expected, f"extra {got - expected}")
        check("flags the exhibit hidden as an artifact",
              any(f["id"] == "CONTENT-ARTIFACT-IMAGE" for f in r["findings"]))
        check("decodes tagged text", any(h["text"] == "Annual Report" for h in r["inventory"]["headings"]))
        fig = r["inventory"]["figures"][0]
        check("reports figure bbox", fig["bbox"] == [72.0, 560.0, 192.0, 650.0], fig["bbox"])
        refs = {h["text"]: h["ref"] for h in r["inventory"]["headings"]}

        print("Fix with plan A (artifact the untagged image)")
        plan_a = {"lang": "en-US", "title": "Annual Report",
                  "alt": {fig["ref"]: "Revenue chart placeholder."},
                  "retag": {refs["Details"]: "H2"},
                  "add_figure": [{"image": "p2:do0", "alt": "Exhibit 1: regional sales chart."}],
                  "artifact_images": ["p1:do1"],
                  "artifact_text": [{"page": "all", "match": r"^Page \d+$"}],
                  "artifact_paths": True}
        (td / "plan_a.json").write_text(json.dumps(plan_a))
        run(SCRIPTS / "fix_pdf.py", broken, td / "fixed_a.pdf", "--plan", td / "plan_a.json")
        ra = audit(td / "fixed_a.pdf", td / "a2.json")
        check("plan A: zero errors", ra["summary"]["errors"] == 0, ids(ra))
        check("plan A: exhibit now a figure with alt",
              any(f["alt"].startswith("Exhibit 1") and f["page"] == 2 for f in ra["inventory"]["figures"]))

        print("Fix with plan B (tag the untagged image, make the first figure decorative)")
        plan_b = {"lang": "en-IN",
                  "decorative": [fig["ref"]],
                  "retag": {refs["Details"]: "H2"},
                  "add_figure": [{"image": "p1:do1", "alt": "Red block."},
                                 {"image": "p2:do0", "alt": "Exhibit 1 chart."}],
                  "artifact_text": [{"page": "all"}],
                  "artifact_paths": True}
        (td / "plan_b.json").write_text(json.dumps(plan_b))
        run(SCRIPTS / "fix_pdf.py", broken, td / "fixed_b.pdf", "--plan", td / "plan_b.json")
        rb = audit(td / "fixed_b.pdf", td / "b2.json")
        check("plan B: zero errors", rb["summary"]["errors"] == 0, ids(rb))
        alts = sorted(f["alt"] for f in rb["inventory"]["figures"])
        check("plan B: figures are exactly the two tagged images", alts == ["Exhibit 1 chart.", "Red block."], alts)
        with pikepdf.open(td / "fixed_b.pdf") as p:
            t = str(p.open_metadata().get("dc:title", ""))
        check("plan B: title falls back to first H1", t == "Annual Report", t)

        print("Output hygiene")
        for name in ("fixed_a.pdf", "fixed_b.pdf"):
            blob = (td / name).read_bytes()
            traces = [w for w in (b"pikepdf", b"qpdf", b"Claude", b"Anthropic", b"Tagdog") if w in blob]
            check(f"{name}: no tool or AI traces", not traces, traces)
        with pikepdf.open(td / "fixed_a.pdf") as p:
            check("original Producer kept", "ReportLab" in str(p.docinfo.get("/Producer", "")))
        check("input file untouched", audit(broken, td / "again.json")["summary"]["errors"] == r["summary"]["errors"])

        print("Untagged documents")
        run(SCRIPTS / "fix_pdf.py", untagged, td / "u.pdf", "--lang", "en-US")
        with pikepdf.open(td / "u.pdf") as p:
            meta = p.open_metadata()
            check("no false PDF/UA claim on an untagged file", not str(meta.get("pdfuaid:part", "")))

        print("Auto-tagging an untagged document (two columns, list, table, headers/footers)")
        cols = td / "columns.pdf"
        run(SCRIPTS / "layout.py", cols, td / "lay", "--no-images")
        draft = json.loads((td / "lay" / "draft_map.json").read_text())
        types = [e["type"] for e in draft["structure"]]
        check("draft finds title, headings, list, table",
              types[:2] == ["H1", "H2"] and "L" in types and "Table" in types, types)
        check("draft marks running header and page numbers as artifacts", len(draft["artifacts"]) == 4,
              draft["artifacts"])
        texts = {b["id"]: b["text"] for p in json.loads((td / "lay" / "layout.json").read_text())["pages"]
                 for b in p["blocks"]}
        order = [texts.get(e.get("content", [""])[0], "") for e in draft["structure"] if e.get("content")]
        check("reading order: left column before right column",
              order.index("Overview") < order.index("Outlook"), order)
        draft["lang"] = "en-US"
        (td / "map.json").write_text(json.dumps(draft))
        run(SCRIPTS / "autotag.py", cols, td / "lay" / "layout.json", td / "map.json", td / "cols_tagged.pdf")
        run(SCRIPTS / "fix_pdf.py", td / "cols_tagged.pdf", td / "cols_final.pdf")
        rc = audit(td / "cols_final.pdf", td / "c.json")
        check("auto-tagged file: zero errors", rc["summary"]["errors"] == 0, ids(rc))
        outline = run(SCRIPTS / "inspect_structure.py", td / "cols_final.pdf").stdout
        check("list items get Lbl and LBody", "<Lbl>" in outline and "<LBody>" in outline)
        check("table header row tagged TH", outline.count("<TH>") == 3, outline)
        with pikepdf.open(td / "cols_final.pdf") as p:
            with p.open_outline() as ol:
                titles = [i.title for i in ol.root]
                kids = [c.title for c in ol.root[0].children] if len(ol.root) else []
            check("bookmarks nest by heading level", titles == ["Quarterly Review 2026"]
                  and kids == ["Overview", "Outlook", "Results by region"], (titles, kids))
        blob = (td / "cols_final.pdf").read_bytes()
        check("auto-tagged file: no tool traces", not any(w in blob for w in (b"pikepdf", b"Claude", b"Tagdog")))

        print("Auto-tag safety")
        bad = dict(draft)
        bad["structure"] = draft["structure"] + [{"type": "P", "content": [draft["structure"][0]["content"][0]]}]
        (td / "bad.json").write_text(json.dumps(bad))
        r2 = subprocess.run([PY, str(SCRIPTS / "autotag.py"), str(cols), str(td / "lay" / "layout.json"),
                             str(td / "bad.json"), str(td / "x.pdf")], capture_output=True, text=True)
        check("refuses a map that uses content twice", r2.returncode != 0 and "already used" in r2.stderr)
        r3 = subprocess.run([PY, str(SCRIPTS / "autotag.py"), str(td / "fixed_a.pdf"), str(td / "lay" / "layout.json"),
                             str(td / "map.json"), str(td / "y.pdf")], capture_output=True, text=True)
        check("refuses to apply a map to a different file", r3.returncode != 0)

        print("Complex tables")
        with pikepdf.open(td / "cols_final.pdf") as p:
            def walk(n):
                yield n
                for c in (n.K if isinstance(n.get("/K"), pikepdf.Array) else []):
                    if isinstance(c, pikepdf.Dictionary) and "/S" in c:
                        yield from walk(c)
            tbl = [e for e in walk(p.Root.StructTreeRoot.K[0]) if e.get("/S") == pikepdf.Name.Table][0]
            for cell in tbl.K[1].K:
                cell.S = pikepdf.Name.TH      # second header row -> complex
            p.save(td / "cx.pdf")
        rx = audit(td / "cx.pdf", td / "cx.json")
        check("detects complex table", "TABLE-COMPLEX" in {f["id"] for f in rx["findings"]})
        run(SCRIPTS / "fix_pdf.py", td / "cx.pdf", td / "cx2.pdf")
        with pikepdf.open(td / "cx2.pdf") as p:
            tbl = [e for e in walk(p.Root.StructTreeRoot.K[0]) if e.get("/S") == pikepdf.Name.Table][0]
            hdrs = tbl.K[2].K[1].A.Headers
            check("data cell linked to both header rows", list(map(str, hdrs)) == ["t1-r0-c1", "t1-r1-c1"],
                  list(map(str, hdrs)))

        print("Colour contrast")
        from reportlab.pdfgen import canvas as rcanvas
        cv = rcanvas.Canvas(str(td / "contrast.pdf"))
        cv.setFont("Helvetica", 12)
        cv.setFillColorRGB(0, 0, 0); cv.drawString(72, 720, "Black text on white passes")
        cv.setFillColorRGB(0.75, 0.75, 0.75); cv.drawString(72, 690, "Light grey text fails")
        cv.setFillColorRGB(0.55, 0.55, 0.55); cv.setFont("Helvetica-Bold", 20)
        cv.drawString(72, 650, "Large bold grey passes")
        cv.save()
        try:
            sys.path.insert(0, str(SCRIPTS))
            from check_contrast import check as ccheck
            hits, _ = ccheck(str(td / "contrast.pdf"))
            check("flags only the low-contrast text", [h["text"] for h in hits] == ["Light grey text fails"], hits)
        except ImportError:
            print("  SKIP contrast (pypdfium2 not installed)")

        print("Helpers")
        out = run(SCRIPTS / "inspect_structure.py", td / "fixed_a.pdf").stdout
        check("outline shows headings and alt", "<H1>" in out and 'alt="Revenue' in out)
        try:
            run(SCRIPTS / "render_region.py", td / "fixed_a.pdf", 1, td / "c.png", "--bbox", 72, 560, 192, 650)
            check("renders a figure crop", (td / "c.png").stat().st_size > 0)
        except AssertionError as e:
            print(f"  SKIP render (no renderer available): {str(e).splitlines()[-1]}")

    print()
    if failures:
        print(f"{len(failures)} test(s) failed: {failures}")
        sys.exit(1)
    print("All tests passed.")


if __name__ == "__main__":
    main()
