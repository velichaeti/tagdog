# Tagdog roadmap: from "passes our tests" to "passes veraPDF and PAC"

*Gap analysis of 15 December 2026, measured against veraPDF 1.30.4. Reproduce
with `bench/setup.sh && python bench/bench.py corpus` (see `bench/README.md`).*

## 1. Where Tagdog stands today

Tagdog's own test outputs **pass veraPDF PDF/UA-1 and the veraPDF WCAG 2.2
machine profile.** The engine is robust too. It never crashed on the 297-file
conformance corpus, and it crashed only twice on 216 real-world PDFs (6 more
were corrupt and refused cleanly). It also made no file worse: none of the 141
files that passed veraPDF failed after `tagdog fix`.

The weakness is coverage. The audit checks about half of what veraPDF checks,
so the audit can report "0 errors" on a file veraPDF fails. One bug was also
found: `tagdog fix` downgrades valid PDF/UA-2 files (below).

### veraPDF PDF/UA-1 corpus (labelled pass/fail file pairs)

| Metric | Result |
|---|---|
| Failing files where `tagdog audit` reports an error (detection) | **70 / 156 (44%)** |
| Passing files where `tagdog audit` still reports errors (false positives) | 22 / 141 (18 are `DOC-LANG`, see §3.1) |
| Failing files that pass veraPDF after `tagdog fix --lang en-US`, with no plan | 40 / 156 (25%) |
| Passing files that fail after the fix (regressions) | **0** (but see the PDF/UA-2 bug below) |

Detection by area: tables, notes, embedded files, security, tab order and links
are mostly covered. **Fonts (0 of 25 files detected), annotations other than
links (0 of 19), XObjects (0 of 2), version identification (1 of 5) and the
parent/child structure rules (28 of 60)** are the main gaps.

### Real-world sample (216 PDFs from the pdf.js test suite, judged by veraPDF)

| Path | Files | Pass veraPDF UA-1 | Tagdog says clean but veraPDF fails |
|---|---|---|---|
| Untagged → `layout` → `autotag` with the unreviewed draft → `fix` | 176 | **74 (43%)** with no human or Claude review | **54** |
| Already tagged → `fix` | 34 | 4 (12%) | 1 |

These were pathological test files (pdf.js collects edge cases), so they are a
stress test rather than a quality score. The "false confidence" column is the
number that matters. The misses there are:

- **Fonts in form-field and annotation appearance streams**: 7.21.4.1-1 (not
  embedded) in 20 files, 7.21.7-1 (no Unicode mapping) in 19. The audit only
  scans page content streams.
- **Widget fields without TU** (7.18.1-3), in 16 files.
- **Non-link annotations without Contents** (7.18.1-2), in 8 files.
- **Font metrics, CIDSet, CIDToGIDMap and encoding rules** (7.21.3–7.21.8).

On tagged files the leading failures are annotations outside `<Annot>`
(7.18.1-1, 15 of 34). The audit already reports this as `ANNOT-UNTAGGED`, but
the fixer doesn't repair it. Next are untagged content (7.1-3, 10 files) and
missing Contents (7.18.1-2, 13 files).

### PDF/UA-2 corpus (138 files)

Detection is 38/84 (45%). There's also a **bug**: `tagdog fix` breaks all 54
files that were valid PDF/UA-2. `fix_metadata` (`fix.py:936`) rewrites any
`pdfuaid:part` other than `1` to `1`, which turns a UA-2 file into an invalid
UA-1 claim on a PDF 2.0 file. Fix: leave `part` alone when it's `2` (and the
file is PDF 2.0). Then either skip UA-1-only repairs or apply UA-2 rules.

### What can't be measured here

**PAC 2024/2026 runs only on Windows** and its site is unreachable from the
build container. veraPDF and PAC both implement the Matterhorn Protocol's
machine-checkable conditions, so veraPDF parity gets most of the way. PAC adds
WCAG checks (contrast, for example) and "quality checks" that go beyond the
standards. A release checklist should include a PAC run on a sample.

### What PAC flags that veraPDF doesn't (from expert remediation articles)

`docs/research/pac-errors-theaccessibilityguy.md` maps 20 PAC and Acrobat
checker messages to Tagdog's code. Its findings, checked against the code:

- **PAC 2026 reports "Figure element on a single page with no bounding box"
  as an error**, and "Possible inappropriate use of a structure element" when
  a Figure lacks Layout `Placement`.
  - `autotag` writes both (`autotag.py:420`), but `fix` doesn't (`new_elem`,
    `fix.py:230`).
  - Result: all 4 Figures in Tagdog's own passing test outputs lack `BBox`, and
    5 of 10 in real tagged files after fixing. veraPDF passes these files, but
    PAC 2026 would fail them.
  - Fix: write `/A << /O /Layout /BBox [...] /Placement /Block >>` for every
    Figure, Formula and Table that `fix` creates or finds without one.
    `Model.image_bbox` already gives the box.
- **PAC validates the language subtag** ("Primary Sub Tag is Unknown"), not
  just that a language is present.
- **Other PAC errors Tagdog misses:**
  - Type 2 CIDFonts without `CIDToGIDMap` (auto-fix: `/Identity`).
  - An `AS` key in optional-content configurations (auto-fix: delete it).
  - Widgets under a non-`Form` parent.
  - Headings nested inside headings.
  - A TH whose Scope reaches no cells. `infer_scope` can create this at
    `fix.py:573`.
- **PAC 2024 "Quality" tab:**
  - Title validity: Tagdog falls back to the file name (`fix.py:921`), which
    PAC may flag.
  - Links in the table of contents.
  - Alt-text plausibility.
- **Acrobat only:** "Table Summary – Failed". Not a PDF/UA rule, but
  procurement reviewers run Acrobat's checker. Add an optional
  `table_summary` plan entry.
- **Skill guidance to correct:**
  - Never give a picture of a table short alt text; rebuild it as a real table.
  - For charts in technical and STEM documents, list labels and values
    without interpreting them.
  - Blanket `artifact_paths` hides vector charts.
  - `checker-messages.md` wrongly calls the bounding-box message optional.

## 2. What the mandates require

The laws cite **WCAG**. **PDF/UA** is the technical standard for meeting WCAG
in PDF, and some regimes name it directly. Tagdog should report against both.

| Jurisdiction | Instrument | Technical standard | Status / dates |
|---|---|---|---|
| US federal | Section 508 (Revised Standards, 36 CFR 1194) | WCAG 2.0 A/AA for documents (E205.4); authoring tools must export PDF/UA-1 (504.2.2) | In force |
| US state & local government | ADA Title II rule (28 CFR 35 subpart H) | WCAG 2.1 AA | Interim final rule of 20 Apr 2026 moved compliance to **26 Apr 2027** (≥50k population) and **26 Apr 2028** (smaller) |
| US recipients of HHS funds | Section 504 rule (45 CFR 84) | WCAG 2.1 AA | Extended by one year, to **11 May 2027** for recipients with 15+ employees |
| EU | European Accessibility Act + Web Accessibility Directive | EN 301 549 v3.2.1 (WCAG 2.1 AA; clause 10 covers non-web documents) | EAA applies since 28 Jun 2025. EN 301 549 **v4.1.1 (WCAG 2.2)** was published Sep 2026 and awaits citation in the Official Journal |
| India | RPwD Act 2016; GIGW 3.0; IS 17802 (Part 1, based on EN 301 549) | WCAG 2.1 AA; **IS 17802-1 Amendment 2 (May 2024) asks for PDF/UA (ISO 14289)** for documents | In force for government websites and ICT procurement |
| UK, Canada, Australia | PSBAR 2018; CAN/ASC-EN 301 549:2024; AS EN 301 549 | WCAG 2.1/2.2 AA via EN 301 549 | In force (check local guidance) |

What this means for the product:

1. **PDF/UA-1 + WCAG 2.1 AA is the common floor across every regime above.**
   Make it the default target and say so in reports.
2. **WCAG 2.2 is coming** (EN 301 549 v4.1.1, UK). The extra 2.2 criteria are
   mostly about interaction, so a document tool adds little beyond focus and
   target-size notes for forms.
3. **PDF/UA-2 (ISO 14289-2:2024, PDF 2.0)** is published, and veraPDF validates
   it. No regime above requires it yet. Treat it as an output option, not the
   default.
4. **Nothing can certify conformance automatically.** About 28 of the
   Matterhorn Protocol's 136 failure conditions need a person (alt-text
   accuracy, reading order, meaningful sequence, colour as the only carrier of
   meaning). "Fool-proof" therefore means three things: never report a pass
   that veraPDF or PAC would fail, repair everything machine-repairable, and
   hand the remaining human checks to a reviewer as a short, explicit list.

## 3. Roadmap

Each phase has an exit criterion measured with `bench/`.

### Phase 0: Stop false passes (do first)

- **Fix the PDF/UA-2 downgrade bug** (`fix.py:936`, see §1).
- **Write the Figure `BBox` and `Placement`** in `fix` and check for them in
  `audit`. Without them, PAC 2026 fails files that veraPDF passes.
- **`tagdog verify`**: run veraPDF (`-f ua1`, plus the WCAG-2-2-Machine
  profile) when Java is available. Map each veraPDF rule to the matching tagdog
  finding and Matterhorn checkpoint, and merge the results into the audit
  report.
  - The skill's step 6 should use veraPDF as the final gate when it's
    available. When it isn't, the report should say "tagdog audit only".
- **CI**: add a GitHub Actions job running `run_tests.py` and `bench.py corpus`
  (Java is preinstalled on the runners). Fail the build on any regression, any
  crash, or a drop in detection or repair.
- **Exit:** a CI badge showing corpus detection and repair rates, and zero
  "false confidence" files in the real-world sample.

### Phase 1: Audit parity with veraPDF PDF/UA-1 (106 rules)

Restructure `audit.py` into a rule registry. Give each check the veraPDF rule
ID (`7.21.6-2`), the Matterhorn checkpoint and the WCAG success criterion, and
pin each rule to its pass and fail files in the corpus. Concrete gaps, in order
of real-world impact:

1. **Scan every content stream that renders.** Today that's pages and their
   form XObjects. Add annotation appearance streams (`/AP /N`), Type 3 glyph
   procedures, patterns and soft masks. Most of the font misses come from
   appearance streams (`audit.py` font loop, `core.scan_page`).
2. **Fonts (7.21.x, 17 rules):**
   - CIDSystemInfo / Encoding consistency.
   - CIDToGIDMap on Type 2 CIDFonts.
   - Embedded and standard CMaps, WMode.
   - CharSet and CIDSet completeness.
   - Width agreement between the dictionary and the font program (needs
     `fontTools`).
   - TrueType symbolic/non-symbolic encoding rules.
   - ToUnicode values (no 0, U+FEFF or U+FFFE).
   - `.notdef` use.
3. **Annotations (7.18.x):**
   - Contents on every non-widget annotation.
   - TU on every form field.
   - Annot, Form and Link nesting.
   - TrapNet ban, PrinterMark as artifact.
   - Media clip CT/Alt.
   - FileAttachment filespecs (`F`/`UF` non-empty, also outside the
     `EmbeddedFiles` name tree and in its `/Kids`).
4. **Structure parent/child rules (7.2-3 to 7.2-43):** Table / THead / TBody
   / TFoot / TR / TH / TD, L / LI / Lbl / LBody, TOC / TOCI, and Caption
   position. Generate these from one table of allowed parents and children,
   the same table veraPDF uses.
5. **Language (7.2-29, 7.2-21 to 34):**
   - Validate every `Lang` (catalog, structure elements, marked-content
     property lists) as BCP 47.
   - Treat "every text node has a language through an element" as satisfying
     the requirement.
   - Policy decision: the 18 `DOC-LANG` false positives come from files that
     set the language on elements rather than the catalog. The corpus marks
     these as passing, but readers and PAC expect a catalog `Lang`. Recommend
     downgrading to a *warning* with the auto-fix kept.
6. **Version identification (5-x):** check the `pdfuaid` namespace URI and
   prefix and the `part`, `amd` and `corr` values, not only that `part` is
   present.
7. **Artifacts and nesting (7.1-1, 7.1-2):** no tagged content inside an
   Artifact, and no Artifact inside tagged content.
8. **Headings (7.4.4-1 to 3):** at most one `H` per node, and no mixing of
   strongly and weakly structured headings.
9. **XObjects (7.20):** reference XObjects, and tagging of form XObject
   content.
10. **Optional content (7.10-2):** no `AS` key in OC configurations.

**Exit:** corpus detection **156/156**, false positives explained or zero.

### Phase 2: Repair everything machine-repairable

Raise "repaired without a plan" from 25% to everything that doesn't need
judgment:

- **Annotations:**
  - Wrap each untagged annotation in `<Annot>` / `<Form>` / `<Link>` with an
    OBJR, placed in reading order by position. The audit already detects this
    as `ANNOT-UNTAGGED`.
  - Write Contents for every annotation type, not only links
    (`fix.fix_links_and_annots`).
  - Mark PrinterMark annotations as artifacts and remove TrapNet.
- **Form fields:**
  - Set TU from the field's nearby label. This is a judgment entry in the plan
    for Claude, with the field name as a fallback.
  - Regenerate appearance streams with an embedded font.
  - Keep tab order in structure order.
- **Structure normaliser** (a pass after `fix` and `autotag`):
  - Wrap stray TR / LI / TOCI in their containers, and move cells into rows.
  - Pad irregular rows with empty TD or set ColSpan (7.2-42/43), split Lbl
    from LBody, and move Captions to the first position.
  - Add `ListNumbering` to L elements (required by PDF/UA-2 and checked by PAC).
- **Language:** normalise invalid tags (`en_us` → `en-US`). Detect foreign
  passages and tag them with `Lang` on their element (Claude confirms).
- **Metadata:** rewrite the `pdfuaid` block with the correct namespace and
  prefix, and remove the `AS` key from OC configurations.
- **Fonts, the repairs that need no re-export** (using `fontTools`):
  - Build missing ToUnicode CMaps from glyph names (Adobe Glyph List), the
    font's cmap table or the standard encodings.
  - Fix TrueType Encoding entries, add `CIDToGIDMap /Identity`, drop
    inaccurate CIDSet/CharSet, and correct the `/Widths` from the font program.
  - Replace the standard-14 fonts used in widget appearances with embedded,
    metrically compatible free fonts (the URW base35 or Liberation families).
  - Keep `FONT-EMBED` as a source fix only for body text in fonts that aren't
    embedded.
- **Tagged files with gaps:** let auto-tagging tag *only the untagged
  content* and merge it into the existing tree, instead of choosing between
  patching and `--replace`. Untagged content (7.1-3) is the second most common
  failure on tagged files.

**Exit:** the corpus repair rate reaches every file outside the judgment-only
classes (alt text, math, XFA, unembedded fonts), and the real-world tagged
group passes at more than 80%.

### Phase 3: Auto-tagging quality (what PAC and human reviewers notice)

- **Scanned PDFs:** run optional local OCR (OCRmyPDF + Tesseract, including
  Indic language packs for GIGW) before `layout`. Government archives are full
  of scans, and today they're out of scope.
- **Layout detection:** add an optional local model (`tagdog[ml]`, ONNX) for
  regions, plus a table-structure model for spans and multi-row headers. Keep
  the current heuristics as the fallback and keep everything offline.
- **Reading order:** XY-cut with column and sidebar detection. Add a check that
  flags pages where the reading order and the visual order diverge, for review.
- **Headings:** take levels from numbering ("2.3.1"), the table of contents and
  bookmarks when present, not only font size.
- **Figures:** group vector charts automatically as one Figure. Add long
  descriptions or a linked data table for complex charts (WCAG 1.1.1).
- **Math:** tag Formula with Alt. Under PDF/UA-2, add MathML associated files.
- **TOC, Index, notes and footnote references:** detect them and tag them
  properly.
- **A golden set:** about 50 real documents (reports, forms, slides, Indic
  scripts, RTL) with hand-checked tag trees, scored on reading order, heading
  and table accuracy, not just validator passes.

### Phase 4: Standards breadth and reporting

- **Conformance report** (HTML/JSON) mapping every check to PDF/UA, Matterhorn
  and WCAG 2.1/2.2 success criteria. Mark each item *machine-verified*,
  *repaired*, *needs human check* or *not applicable*. Export it as an
  ACR/VPAT-style appendix for procurement under Section 508, EN 301 549 and
  IS 17802.
- **PDF/UA-2 / WTPDF output mode:**
  - PDF 2.0 header and `pdfuaid:rev=2024`.
  - A single `Document` root in the PDF 2.0 namespace.
  - Structure destinations for links and bookmarks.
  - `ListNumbering`.
  - Validate with `-f ua2` / `wt1a`.
- **PAC parity extras:**
  - Contrast on by default for final reports.
  - PAC-style quality checks: empty tags, figures containing text, tables used
    for layout, suspicious alt text, very long alt text.
- **PDF/A-2a/3a + UA together**, for archives that require both.
- **`tagdog triage <folder>`** for large ADA Title II backlogs. It sorts each
  PDF into *remediate*, *archive (exception may apply)* or *delete
  candidate*, with a reason and an effort estimate.
  - Inputs: audit errors, tagged or scanned state, fillable forms, page count,
    and a user-supplied CSV of posting dates and archive locations.
  - Title II's preexisting-document and archived-content exceptions depend on
    facts the PDF doesn't hold, such as when it was posted and whether it's
    still in use. So the tool must never claim an exemption without the user's
    facts. Editing a document, or a request for an accessible version, removes
    the exemption.

### Phase 5: Engineering hygiene

- Fix the two crashes found:
  - `layout`: a non-scalar operand in a content stream (TypeError).
  - `autotag`: an XMP update on malformed metadata.
- Move tests to pytest, add fuzzing on the pdf.js corpus, and add coverage
  reporting.
- Keep one version source (`__version__`) and generate `plugin.json` and the
  pinned `pip install` line from it. Stop committing `python/dist/`; publish
  from CI.
- Benchmark speed and memory on documents of 500+ pages.

## 4. Suggested order

| # | Work | Why first |
|---|---|---|
| 1 | Phase 0 (`verify` + CI benchmark) | Ends false passes immediately and makes every later change measurable |
| 2 | Appearance-stream scanning, annotation and form fixes | Largest real-world failure class, and mostly mechanical |
| 3 | Structure normaliser + parent/child audit rules | 41 veraPDF rules, one table-driven implementation |
| 4 | Font audit + fontTools repairs | 25 corpus files, ~35% of real-world failures |
| 5 | Language, metadata, OC, XObject rules | Small, closes the corpus |
| 6 | OCR, layout model, golden set | Quality beyond validators |
| 7 | Conformance report, PDF/UA-2 | Procurement and future-proofing |

## Sources

- veraPDF 1.30.4, validation profiles and corpus: <https://github.com/veraPDF>
- DOJ Title II extension: <https://www.consumerfinancialserviceslawmonitor.com/2026/04/doj-extends-title-ii-ada-web-accessibility-rule-compliance-deadlines-for-state-and-local-governments/>, <https://titleii.org/web-accessibility-rule>
- HHS Section 504 extension: <https://www.federalregister.gov/documents/2026/05/11/2026-09266/extension-of-compliance-dates-for-nondiscrimination-on-the-basis-of-disability-accessibility-of-web>, <https://www.hhs.gov/press-room/hhs-extends-mobile-and-web-accessibility-deadline.html>
- EN 301 549 v4.1.1: <https://www.deque.com/blog/en-301-549-v4-1-1-is-final-what-changed-what-it-means-and-what-you-should-do/>, <https://www.dwt.com/insights/2026/09/european-accessibility-act-ict-standards-update>
- GIGW 3.0 and IS 17802: <https://guidelines.india.gov.in/accessibility-guidelines-and-attributes/>, <https://services.bis.gov.in/tmp/WCLITD42426171_16072024_1.pdf>
- PAC: <https://pac.pdf-accessibility.org/en/resources/quickstart-guide/whats-new-in-pac-2024>, <https://pac.pdf-accessibility.org/en/resources/pac-2024-quality-checks>
- PDF/UA-2: <https://pdfa.org/iso-14289-2-pdfua-2/>, <https://www.iso.org/standard/82278.html>
