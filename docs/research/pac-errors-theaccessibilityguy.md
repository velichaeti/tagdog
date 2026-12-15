# PAC and Acrobat checker errors: what theaccessibilityguy.com documents, compared with Tagdog

*Compiled 15 December 2026 from 36 articles at <https://theaccessibilityguy.com/resources/> and its PDF accessibility blog (<https://theaccessibilityguy.com/pdf-accessibility/>). The articles are summarised here, not copied. Code references are to the Tagdog source as of commit d8649b6. PAC can't run on Linux, so the PAC behaviour described here comes from the articles, not from our own runs.*


Source: 36 articles. About 8 of them have no checker content: the WCAG checklist page is only a sales stub, and the ADA, EAA, decision-tree and PAC-overview articles are general. Every Tagdog status below was checked against the code in `/home/user/tagdog/python/src/tagdog/`. "Not in code" means grep found no handling at all.

## 1. Checker messages

Status key: **D+F** = detected and fixed, **D** = detected only, **N** = not detected.

| # | Message as quoted | Checker | Cause (per article) | Expert's fix | Tagdog | Where | PAC vs veraPDF / notes |
|---|---|---|---|---|---|---|---|
| 1 | "font not embedded" | PAC 2021 | Fonts not embedded | Acrobat › Print Production › Preflight › wrench › **"Embed Missing Fonts"** | **D** (fix class `source`) | `FONT-EMBED` audit.py:380-386; core.py:594-607 | Matterhorn 31, so both checkers flag it. The Tagdog hint (audit.py:386) only says "re-export". It should also name the Preflight fixup. |
| 2 | "Document Language Metadata Primary Sub Tag is Unknown" | PAC 2024 | `/Lang` holds a language name ("Irish") or a non-standard code | Properties › Advanced › Language = ISO 639-1 code (`ga`) | **N**: only checks that `/Lang` is present | `DOC-LANG` audit.py:67-71; fix.py:896-899 writes any string unvalidated | PAC checks the subtag against the registry. Matterhorn 11 / veraPDF essentially check presence only (unverified). |
| 3 | "Link Annotation Not Nested Inside a Link Structure Element" | PAC 2024 | Acrobat auto-tag left the link OBJR outside `<Link>` | New tag "Link"; drag the OBJR (and the link text) into it | **D+F** via plan `retag` when the OBJR sits under another element. **D** (manual) when the annotation isn't in the tree at all. | `LINK-PARENT` audit.py:335-338 → `retag` fix.py:866-876; `ANNOT-UNTAGGED` audit.py:355-359 has no fixer; autotag builds correct Links (autotag.py:398-416) | Matterhorn 28, both checkers. Caveat: `retag` changes the whole parent (e.g. a `<P>` with other text becomes `<Link>`). A wrap operation is needed (see 2.l). |
| 4 | "Missing alternative descriptions for annotations" | PAC 2024 | Link annotation (TOC entry or endnote ref, in a `<Reference>` tag) has no `/Contents` | (a) Reference→Link, then Alt on the Link tag; or (b) Preflight › **"Create content entry for link annotations"** | **D+F** for Link annotations. **N** for other subtypes (Text, FileAttachment, etc.). | `ANNOT-CONTENTS` audit.py:351-354 (Link only); `fix_links_and_annots` fix.py:749-785 | Matches method (b). The last-resort Contents is just "Link" (fix.py:779), which is weak. |
| 5 | "Path Object Not Tagged" / "Path objects not tagged" | PAC 2024 | Untagged vector paths (rules, shapes, **legend bullets**) | Content panel › select paths › Create Artifact (Page) | **D+F**, but only applied when asked | `CONTENT-UNTAGGED-PATH` audit.py:127-130 is labelled `auto`, yet `artifact_paths` (fix.py:397-435) runs only with `--artifact-paths` or a plan flag (fix.py:985-986). autotag turns unlisted paths into artifacts. | Same in both checkers (Matterhorn 01). Blanket artifacting hides vector charts (see 2.d). |
| 6 | "table header cell has no associated subcells" / "Table Header Cell Has No Associated Sub Cells" | PAC 2024 | TH has no Scope, or PAC can't resolve any data cells for it | Table Editor › Table Cell Properties › Scope = Column for the top row, Row for the left column | **D+F** when Scope is missing | `TABLE-SCOPE` audit.py:280-286; `infer_scope` fix.py:545-577; `link_headers` fix.py:620-653 | PAC computes header association itself; this isn't a veraPDF UA-1 rule. **Gap:** a TH whose Scope points at no cells isn't detected, and the inference can create one: any TH outside row 0 and column 0 gets Column (fix.py:573), even in the last row. A header-only table has the same problem. |
| 7 | "text objects not tagged" | PAC 2024 | Word charts/graphics exported as untagged text plus paths | Reading Order tool: draw a box › Figure › alt listing the data points; Find › Unmarked Content › Tag; artifact text left inside the figure. Source fix: replace the graphic with a picture. | **D**; the fix covers headers/footers only | `CONTENT-UNTAGGED-TEXT` audit.py:120-126; `artifact_text` fix.py:334-388. `add_figure` takes image XObjects only (fix.py:106-115, 242-246). A region Figure exists only in autotag (autotag.py:75-84, needs `--replace`). | Matterhorn 01, both checkers. |
| 8 | "Figure element on a single page with no bounding box" | PAC 2024, PAC 2026 | Figure has no Layout `BBox` | PAC 2026: Properties › Edit Attribute Objects › Layout dict › New Item `BBox` (Array of 4 numbers, case-sensitive). PAC 2024: delete the tag › artifact it in the Content panel › re-tag as Figure with the Reading Order tool (which writes BBox) › add alt. | **N** in audit and fix. autotag writes it; `add_figure` doesn't. | autotag.py:417-424 adds `BBox` + `Placement`; `new_elem` fix.py:230-234 sets no `/A`. `Model.image_bbox` core.py:537-556 could supply the value. | **PAC-specific** (ISO 32000 Layout attribute, not a Matterhorn failure condition; veraPDF UA-1 doesn't flag it, unverified). checker-messages.md:23 calls it an "Optional" warning; PAC 2026 reports it as an **error**. |
| 9 | "Possible inappropriate use of a structure element" (PAC 2026); "a possible inappropriate use of a figure element" (PAC 2021) | PAC 2021/2026 | Figure's Layout `Placement` is wrong (`/Start`) or missing | Edit Attribute Objects › Layout › `Placement` = `Block` (a PDF Name; `Inline` if the figure sits inside a paragraph). Changing Start→Inline didn't clear it in PAC 2021; Block did. | **N** in audit and fix. autotag always writes Block. | autotag.py:420; nothing in audit.py or fix.py | PAC heuristic or quality check, **not PDF/UA**. checker-messages.md:19 maps this message only to nesting errors (TABLE-*, LIST-*). |
| 10 | "Tab Order – Failed" (Acrobat); PAC 2024 "Operable" focus-order error | Acrobat, PAC 2024 | Page with annotations lacks `/Tabs /S` | Acrobat: right-click › Fix | **D+F** | `PAGE-TABS` audit.py:159-162; fix.py:762-764; autotag.py:469-471 | Matterhorn 28, both checkers. |
| 11 | "Invalid CID to GID map entry in Type 2 CID font" | PAC 2024 | Type 2 CIDFont `CIDToGIDMap` missing or invalid | Preflight (Acrobat Pro DC 2015 profile) › **"Convert TrueType fonts to CID fonts"** | **N** (no CIDToGIDMap handling in the code) | – | PDF/UA-1 §7.21.3.2, so veraPDF flags it too. If the entry is missing, writing `/Identity` is the spec default, so rendering doesn't change. That makes it a safe auto-fix. |
| 12 | "invalid use of an LBody structure element" (PAC 2024); "Lbl and LBody – Failed" (Acrobat) | PAC 2024, Acrobat | `LBody` directly under `L`, with no `LI` | Change LBody → LI; nested `L` goes inside `LBody` | **D+F**, partly | `LIST-CHILD` audit.py:299-305 → `retag` fix.py:866-876. Retag leaves an LI with no LBody, which then raises `LIST-ITEM-CHILD` (audit.py:306-310). An LBody elsewhere (not under L or LI) isn't checked. `L` directly in `L` is accepted (audit.py:302), but the expert nests it in LBody. | PAC enforces ISO 32000 parent/child rules. |
| 13 | "standard structure type RT, Ruby, and RB is remapped to span" | PAC 2024 (WCAG tab) | Word export role-maps standard types | Tags › Edit Role Map › delete the mappings | **D+F** | `ROLEMAP-STANDARD` audit.py:187-190; `fix_rolemap` fix.py:837-839 (always runs, fix.py:990) | Same as the expert's fix. |
| 14 | "Summary – Failed" ("summary failed") | Acrobat only | Table has no Summary | Reading Order tool › right-click table › Edit Table Summary | **N** (no Summary support anywhere) | – | **Acrobat-only.** Not in PDF/UA or Matterhorn, and PAC doesn't flag it. checker-messages.md:74 maps "Summary" to `TABLE-*`, but no such finding exists. |
| 15 | "Tagged Annotations Failed"; "Tagged Form Fields Failed" | Acrobat | Link or widget has no OBJR in the tag tree | Tags › Options › Find › **Unmarked Annotations** › Tag Element | **D** (manual) | `ANNOT-UNTAGGED` audit.py:342-359; no fixer. autotag tags all annotations (autotag.py:434-448) but appends them at the end of `<Document>`. | Matterhorn 28, both checkers. |
| 16 | "Widget annotation not nested inside a Form structure element" | PAC 2021 | Widget OBJR missing, or under a non-Form parent | Add a parent `<Form>` tag | Untagged case: **D** (`ANNOT-UNTAGGED`). Wrong parent: **N**, because `LINK-PARENT` only checks the Link subtype (audit.py:335). | autotag creates one `<Form>` per widget (autotag.py:440) | Matterhorn 28, both checkers. |
| 17 | "OCCD Optional Content Configuration Dictionary contains AS key" | PAC 2021 | `/AS` in `/OCProperties` `/D` or `/Configs` | Preflight › "Discard hidden layer content and flatten visible layers" | **N**: only `/Name` is checked | `OC-NAME` audit.py:94-100; `fix_catalog_misc` fix.py:808-816 | Matterhorn 20-003, both checkers. Deleting `/AS` is enough; flattening isn't needed. |
| 18 | "missing PDF/UA identifier" | PAC 2024 | No `pdfuaid:part` | – | **D+F** | `DOC-UAID` audit.py:75-79; fix.py:936-938 | Both checkers. |
| 19 | PAC 2024 **Quality** tab (no exact messages quoted): title validity, language attribute correctness, headings and bookmarks, "link elements in table of contents", alt text validity, formal correctness of lists/tables | PAC 2024 | Best practices, not hard rules | – | Partial | Title: presence only (audit.py:80-82), and fix.py:921-923 even falls back to the **file name** as the title. Lang: presence only. Bookmarks: only for >20 pages (audit.py:364-366). Alt: file-name regex (audit.py:31-33, 203-205). TOC links: no check. | PAC-only quality checks. |
| 20 | Heading nested inside a heading (H2 inside H2); the article quotes no checker message | Acrobat "Appropriate nesting" is likely | Copy/paste or auto-tag errors | Drag the inner H2 out in the Tags panel; delete duplicates | **N**: only level order is checked | audit.py:207-226. checker-messages.md:76 maps "Appropriate nesting" to `HEAD-*`, which doesn't catch this. | – |

## 2. Best practices the skill docs miss or contradict

**a. Screenshots of tables: contradicts the skill docs.**
- Article: never rely on alt text for an image of a table. Recreate it as a live-text table, using OCR or retyping (WCAG 1.3.1 / 1.4.5).
- Tagdog: alt-text-guide.md:17-21 tells you to write a short alt for "a dense table image" and point elsewhere.
- Change: a table image is a `source` or recreate finding. Alt text is only a stopgap, and the report must say the table must be rebuilt. Add the rule to alt-text-guide.md and to SKILL.md step 3.

**b. Charts in STEM or assessment material: contradicts the skill docs.**
- Article: state the chart type, axis ranges and units, and the labelled values per bar, slice or point. Make no comparisons and draw no trend or correlation. Avoid colour unless the question uses it. For shapes, count sides instead of naming the shape. For flowcharts, list the boxes in order. Use a longer description or a table for complex charts.
- The general decorative article allows either the takeaway or every data point.
- Tagdog: alt-text-guide.md:22-24 says "give the takeaway"; the examples (lines 50-52) state trends.
- Change: add a "teaching/assessment material" exception with the per-chart-type templates (line, bar, pie, scatter, diagram, flowchart) and the 8-point checklist.

**c. Decorative or meaningful.**
- Article: use three questions. Does the image add information the text lacks? Would a sighted reader learn something? Would removing it change understanding? If any answer is yes, write alt. Also:
  - Icons used consistently to signal something get alt that names their meaning.
  - Repeated logos, handshake stock photos, gradients, textures, and layout arrows or dividers are decorative.
  - "Describe it to a friend on the phone": give the main point, not every detail.
- Tagdog: alt-text-guide.md rules 6-7 cover logos and decoration, but not icons or the 3-question test.
- Change: add both.

**d. Vector charts in already-tagged files.**
- Article: Word charts arrive as untagged text plus paths (legend bullets are paths). Tag the whole graphic as one Figure with alt, and artifact the text nested inside it.
- Tagdog: SKILL.md:150-151 says untagged lines and boxes are "almost always decoration" and recommends `artifact_paths: true`. That would hide a chart. `add_figure` handles only image XObjects (fix.py:242-246).
- Change:
  1. New plan op `figure_region: [{page, region:[x0,y0,x1,y1], alt}]` in fix.py. It wraps every content operator in the region into one Figure MCID, drops any old MCIDs there, and writes Layout BBox and Placement.
  2. SKILL: render pages that have both `CONTENT-UNTAGGED-PATH` and `CONTENT-UNTAGGED-TEXT` before artifacting.

**e. Figure attributes for PAC.**
- Articles: PAC 2024/2026 want a Layout `BBox` on single-page Figures and a correct `Placement` (`Block`, or `Inline` inside a P).
- Tagdog: only autotag writes them (autotag.py:417-424). `add_figure`/`new_elem` (fix.py:230-234, 253-313) don't, so Tagdog's own fixes trigger the PAC 2026 error.
- Change:
  1. `new_elem` writes `/A <</O/Layout /BBox [...] /Placement /Block>>` for Figure and Formula, using the ImageUse bbox that `add_figure` already scans (fix.py:272).
  2. New audit warnings `FIG-BBOX` and `FIG-PLACEMENT`, labelled "PAC-only", auto-fixed from `Model.image_bbox` (core.py:537-556). Placement is Block unless the parent is P, Span or Link.
  3. Fix checker-messages.md:19 and :23.

**f. Form tooltips and radio buttons.**
- Article:
  - Tooltip (TU) is the field's accessible name.
  - Be direct ("Last name", not "Please enter…") and expand abbreviations ("Enter Merced College ID number" instead of "MC ID").
  - Give context ("Enter date of birth", not "Date").
  - Tell look-alike fields apart ("Student signature" vs "Certified professional's signature").
  - Don't restate a clear label word for word.
  - Radio buttons: one tooltip for the whole group (the question), meaningful export values per option, each widget under its own `<Form>` tag in the right place in the tree. Test with JAWS.
- Tagdog:
  - The code never reads `/TU`.
  - autotag fills Form `/Alt` only from `/Contents` (autotag.py:443-444), and widgets rarely have `/Contents`.
  - autotag appends every `<Form>`/`<Annot>` (and links over no text) at the **end of `<Document>`** (autotag.py:441-445), far from their labels.
  - SKILL.md:272 says "Form fields … need Acrobat".
- Change:
  1. Audit `FORM-TU` (field with no TU and Form with no Alt; error, Matterhorn 28).
  2. Audit `FORM-PARENT` (widget OBJR under a non-Form element).
  3. Plan op `tooltip: {field_name: text}` that sets TU on the field.
  4. In autotag, insert each `<Form>` after the element whose content is nearest above or left of the widget rect, reusing the overlap logic at autotag.py:255-270.
  5. Add a tooltip-writing section to the skill.

**g. Hyperlinks spanning two lines.**
- Article: one hyperlink should have one annotation and one OBJR under one `<Link>`. Duplicate OBJRs from Acrobat should be removed and the link recreated (Invisible Rectangle).
- Tagdog:
  - autotag groups all units under one annotation into one Link per node (autotag.py:398-416).
  - Edge case: if the wrapped lines belong to different nodes, each node gets its own Link with an OBJR to the **same** annotation, and `StructParent` is overwritten (autotag.py:412).
  - The audit doesn't detect an annotation referenced by two OBJRs.
- Change:
  1. In autotag, key `link_elems` globally per annotation.
  2. Audit `ANNOT-MULTI-OBJR`.
  3. Optional info finding: adjacent Link annotations with the same URI.

**h. TOC leader dots.**
- Article: draw a box around the dots with Fix Reading Order, then Change Tag to Artifact (Page). Screen readers otherwise read "dot dot dot".
- Tagdog: no leader handling (no match in layout.py), and structure-rules.md has no TOC section.
- Change:
  1. layout.py: split runs that match `(\.\s?){4,}` or a run of `…` into their own units and draft them as `artifacts`.
  2. For tagged files: plan `actual_text` on each TOCI's Reference/Link with the leaders removed.
  3. structure-rules.md: TOC › TOCI › Link (PAC Quality checks for "link elements in TOC").
  4. Add an audit info finding for a TOCI with no Link.

**i. Multiple languages.**
- Article: set the document language, then set `Lang` on every tag in another language, using ISO 639-1 (`es`, `es-MX`, `de`, `fr`, `zh-CN`). Acrobat has no batch tool for this. Check with a screen reader.
- Tagdog: the autotag map supports per-element `lang` (autotag.py:361-362; autotag-map.md:54), but the fix plan has no element-Lang op (fix-plan-schema.md:10-24). No Lang value is validated anywhere.
- Change:
  1. Plan op `lang_of: {ref: "es-MX"}`.
  2. Audit `LANG-INVALID` checking the catalog `/Lang` and every element `/Lang` against a bundled ISO 639-1/639-2 list.
  3. Fixer maps names to codes ("Irish"→`ga`, "English"→`en`) and refuses an invalid `--lang`.
  4. Heuristic info finding: a paragraph in a script that doesn't match `/Lang`.

**j. Notes and references.**
- Article: an endnote or TOC reference that is a live link must have its OBJR inside `<Link>` (Reference→Link) with a description.
- Tagdog: structure-rules.md:56 says the mark is "typically a Reference or Link", without the condition.
- Change: add "if it carries a link annotation, the OBJR must be in `<Link>` (nest Link inside Reference if needed)". Generate better Contents for internal links ("Go to note 3" / "Go to page 12") from `/Dest` instead of "Link to another part of this document" or "Link" (fix.py:776-779).

**k. Table Summary (Acrobat).**
- Tagdog: not supported.
- Change:
  1. Plan op `table_summary: {table_ref: text}` that writes the PDF 1.7 Table attribute `/Summary` via `set_attr(el, "/Table", "/Summary", String)` (fix.py:733-746).
  2. Audit info finding `TABLE-SUMMARY` (Acrobat-only, PAC/veraPDF don't require it). Summaries are one sentence on purpose ("Overview of services and costs").
  3. Fix checker-messages.md:74.

**l. Heading nesting and generic tree edits.**
- Article: an H2 inside an H2 breaks the hierarchy; move it out.
- Tagdog: not detected, and there's no plan op to move or wrap an element. The helpers already exist: `insert_child` and `remove_child` (fix.py:192-209).
- Change:
  1. Audit `HEAD-NESTED`: a heading with heading or block descendants.
  2. Plan ops `move: {ref: {parent, after}}` and `wrap: [{refs:[...], type}]`.
- These two ops also fix #3 (wrap OBJR+text in a Link), #12 (wrap a stray LBody in an LI instead of retagging) and #16 (wrap a widget in a Form).

**m. Lists.**
- Article: nested `L` goes inside `LBody`.
- Tagdog: structure-rules.md:42-43 agrees, but the audit accepts `L` directly under `L` (audit.py:302).
- Change: add a warning for `L` directly in `L`, and for `LI`/`LBody` outside a list.

**n. OCCD `/AS`.**
- Change: audit check `OC-AS` plus an auto-fix in `fix_catalog_misc` (fix.py:808-816) that deletes `/AS` from `/D` and `/Configs`. This avoids the expert's flatten, which destroys layer content.

**o. Font fixes without the source file.**
- Articles: Acrobat Preflight "Embed Missing Fonts" and "Convert TrueType fonts to CID fonts" (Acrobat Pro DC 2015 profile) fix these in the PDF itself.
- Tagdog: SKILL.md:81-82 and :276, and audit.py:386, say only "re-export".
- Change: name both fixups as the manual alternative. Add audit `FONT-CIDTOGID` plus an auto-fix to `/Identity` when the entry is missing.

**p. Output of Acrobat's auto-tag API.**
- Article: the API emits `Aside` tags (move them to after the paragraph where the sidebar ends), Figures without alt, and tables without header cells.
- Tagdog: `Aside` isn't in `STANDARD_TYPES` (core.py:24-31), so the audit raises `ROLEMAP-MISSING`. The rolemap op handles it.
- Change: in SKILL.md step 2/3, add "Acrobat auto-tag output: rolemap `Aside`→`Div`, check its placement, and expect FIG-ALT and TABLE-NOHEADER".

**q. Path findings fix class.**
- `CONTENT-UNTAGGED-PATH` is labelled `auto` (audit.py:129), but the fixer only acts with a flag (fix.py:985).
- Change: either make it `plan`, or have the fixer apply it by default except on pages the plan excludes. Excluding pages also protects vector charts (see d).

## 3. Legal and regulatory: a useful Tagdog feature

**ADA Title II (DOJ rule):**
- Standard: WCAG 2.1 AA.
- Deadlines (DOJ Interim Final Rule of Apr 20 2026, as the article reports): **Apr 26 2027** for populations of 50k or more; **Apr 26 2028** for populations under 50k and all special districts.
- Exceptions:
  1. **Preexisting conventional electronic documents** (PDF, Word, PPT, spreadsheet) available before the compliance date. This doesn't apply if the public currently uses the document to apply for, access or take part in a service (e.g. application forms).
  2. **Archived content**, only if all four hold: created before the date (or reproduces physical media from before it); kept only for reference, research or recordkeeping; in a clearly labelled archive area; unchanged since archiving.
  3. Individualized documents behind secure, password-protected accounts.
  4. Third-party content.
- Editing on or after the date re-triggers the requirement.
- An accommodation request always overrides an exemption.
- Decision tree: still needed? (no → delete unless retention is required) → live/used by the public? (yes → remediate) → posted before the date? (no → remediate) → edited since? (yes → remediate) → optional formal archive with the 4-part test. Outcomes: Delete / Archive-Exempt / Remediate.

**EAA:**
- Covers PDFs tied to in-scope services: e-commerce, banking, e-communications, transport, AV media, self-service terminals, ebooks. Examples are manuals, bank statements, invoices and ebooks.
- Technical reference: EN 301 549 (WCAG 2.1 AA, extended to non-web documents) plus PDF/UA.
- It has applied since 28 Jun 2025. That date comes from general knowledge, not the article.

**Current Tagdog:** no triage or legal features. cli.py has only audit, fix, layout, autotag, inspect, render and contrast. The code never reads AcroForm, CreationDate or ModDate. Findings carry Matterhorn numbers, not WCAG success criteria (only `"WCAG"` for bookmarks and contrast, audit.py:365, 394).

**Suggested features:**

1. **`tagdog triage <folder> [--inventory urls.csv] [--deadline 2027-04-26|2028-04-26]`**
   - Signals it reads from each PDF:
     - Info/XMP CreationDate and ModDate.
     - **AcroForm field count**: a fillable form is probably "live", so remediate.
     - Tagged or not, scanned or not, page count.
     - `audit()` error counts and the auto-fixable share, giving an effort estimate.
   - Optional CSV columns the user supplies: URL, first-posted date, last-edited date, in-archive-area, still-needed, retention-required, secure-account, third-party.
   - Applies the decision tree and writes a table of bucket, reason and "questions only a human can answer".
   - Must state that a PDF's internal dates are not the web posting date. Never mark a file exempt without the user-supplied facts. Always print the accommodation-request caveat.
   - Fits SKILL.md "Batches" (lines 253-258).
2. **Map findings to WCAG 2.1 success criteria** (a `wcag` field in `Findings.add`, audit.py:40-44). For example: FIG-ALT→1.1.1; structure, table and list findings→1.3.1; DOC-TITLE→2.4.2; DOC-LANG→3.1.1; element Lang→3.1.2; PAGE-TABS→2.4.3; ANNOT/FORM-TU→4.1.2; contrast→1.4.3. Add a report line: "WCAG 2.1 AA (Title II / EN 301 549 cl. 10) machine-checkable criteria failing: …".
3. **EAA hint in triage:** flag document types (invoice, statement, manual, ebook) as "likely in EAA scope if tied to a covered service". Information only.
