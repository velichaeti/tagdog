---
name: pdf-ua-remediation
description: Audit, auto-tag and fix PDF accessibility (PDF/UA, WCAG, Section 508, EN 301 549) on the user's machine. Use when someone shares a PDF and asks to make it accessible, tag an untagged PDF, pass PAC/PAC 2024 or veraPDF, fix tags, alt text, reading order, headings, tables, bookmarks, colour contrast, artifacts, title or language — or asks whether a PDF is accessible or compliant. Also for batches of PDFs.
---

# PDF/UA remediation

You audit a PDF against the machine-checkable PDF/UA-1 rules, tag it from
scratch when it has no tags (or hopeless ones), make the judgment calls a
person would make (alt text, decorative or meaningful, heading levels, reading
order, headers and footers), apply every fix with the bundled scripts, and
re-audit until the file passes or only source-level problems remain.

The scripts do the mechanical work; **you** supply the judgment. Never guess
where you can look: render the figure, read the outline, then decide.

## Ground rules

- **Work on a copy.** Never modify the user's original. Write outputs next to
  your working copy with a clear suffix, e.g. `report_accessible.pdf`.
- **Everything stays local.** The scripts read and write files only. Don't
  upload the PDF anywhere.
- **No traces.** The fixer keeps the original Producer/Creator and adds no tool
  name. Don't add notes like "remediated by AI" to metadata or content.
- **Don't overclaim.** The audit covers machine-checkable rules. Say "passes the
  automated PDF/UA checks", never "fully compliant", and list the human checks
  that remain (step 7).
- **Refs belong to one file.** Element refs like `19 0` come from the file you
  audited. Always write the plan against the same input you pass to the fixer.

## Setup

The work is done by `tagdog`, an open-source Python package (its source is in
the same repository as this plugin). Install the pinned version once per
environment:

```bash
pip install tagdog==1.1.0   # add --break-system-packages if pip refuses
tagdog --version
```

If installing isn't possible (no Python, no network to the package index),
say so and fall back to the `accessibility-report-triage` and
`accessible-authoring` guidance. Don't try to rebuild the tool by hand.

## Workflow

### 1. Audit

```bash
tagdog audit input.pdf --json audit.json --md audit.md [--contrast]
```

Add `--contrast` to also check text colour contrast (WCAG 1.4.3). It's slower
on long files, so use it once per document, not on every re-audit.

Read `audit.md` for the overview and `audit.json` for detail. Each finding has
a `fix` class:

| fix | Meaning | Who acts |
|---|---|---|
| `auto` | Mechanical; the fixer does it | Fixer, no plan needed |
| `plan` | Needs a decision | You, via the plan file |
| `source` | Can't be repaired reliably in the PDF | Author re-exports |
| `manual` | Needs Acrobat or similar | Report to the user |

`references/finding-catalog.md` explains every finding ID and its fix.

### 2. Triage

- **`DOC-UNTAGGED`** (no structure tree): **auto-tag it** (see "Auto-tagging"
  below), then continue from step 5. If the user has the source file (Word,
  InDesign), mention that re-exporting with tags is also an option, and offer
  the `accessible-authoring` skill.
- **Tags present but hopeless** (body text largely untagged, everything one
  `<P>` or `<Span>`, reading order scrambled across the file): auto-tag with
  `--replace`, which discards the old tags. Tell the user you're replacing
  them and why. If the tags are mostly right, repair them instead (step 3).
- **Scanned PDF** (pages are images, little or no text in the units): it needs
  OCR before anything else. Say so; auto-tagging can't help without text.
- **`FONT-EMBED`**: needs a re-export with fonts embedded. Say so; continue
  with everything else.
- Otherwise, continue. Most real-world files land here.

### 3. Make the judgment calls

Work through `audit.json → inventory` and the `plan`-class findings. Use:

```bash
tagdog inspect input.pdf [--page N]       # outline with text and refs
tagdog render input.pdf PAGE fig.png --bbox x0 y0 x1 y1   # look at a figure
```

**Figures without alt (`FIG-ALT`)**: render each one with its bbox and *look
at it*. Write alt text by the rules in `references/alt-text-guide.md`: purpose
over appearance, include the data or the takeaway for charts, no "image of".
If it's purely decorative, put its ref in `decorative` instead.

**Images outside the tree (`CONTENT-UNTAGGED-IMAGE`) and images hidden as
artifacts (`CONTENT-ARTIFACT-IMAGE`)**: render each. Logos repeated on every
page, rules, background textures → `artifact_images` (or leave as artifact).
Charts, exhibits, diagrams, photos that carry meaning → `add_figure` with alt
text. Exhibits wrongly wrapped as artifacts are a common export bug; fix them.

**Untagged text (`CONTENT-UNTAGGED-TEXT`)**: read the samples. Running
headers, footers and page numbers → `artifact_text` with a regex tight enough
to match only those (e.g. `"^Page \\d+( of \\d+)?$"`, `"^Confidential$"`).
Untagged body text can't be tagged reliably here → source fix.

**Headings (`HEAD-*`)**: read the outline. Fix skipped or wrong levels with
`retag`. Choose levels from the document's real hierarchy, not font size.

**Tables**: the fixer infers TH Scope (first row → Column, first column →
Row). Check each table in the outline; override with `set_scope` where the
inference is wrong. A table with no TH that is really a layout grid should be
reported; a data table needs its header cells retagged TH.

**Orphaned content (`MCR-ORPHAN`)**: attach with `attach_mcid`, choosing the
type from the text (P, H2, Caption…).

**Non-standard tags (`ROLEMAP-MISSING`)**: map each to the closest standard
type in `rolemap`.

**Language**: read a few paragraphs and pick the BCP 47 tag (`en-US`,
`en-GB`, `en-IN`, `hi-IN`…). Ask only if the text is genuinely ambiguous.

**Title**: use the real document title (cover or first H1), not the file
name. The fixer falls back to the first H1, then the file name, and says so.

`references/structure-rules.md` covers headings, lists, tables, links, notes
and reading order in more depth.

### 4. Write the plan

Write `plan.json` per `references/fix-plan-schema.md`. Minimal example:

```json
{
  "lang": "en-US",
  "title": "Annual Report 2026",
  "alt": {"19 0": "Bar chart: revenue rose from ₹4.1 cr in 2024 to ₹4.6 cr in 2026."},
  "retag": {"18 0": "H2"},
  "add_figure": [{"image": "p2:do0", "alt": "Exhibit 1: organisation chart of the four business units."}],
  "artifact_images": ["p1:do1"],
  "artifact_text": [{"page": "all", "match": "^Page \\d+$"}],
  "artifact_paths": true
}
```

Set `artifact_paths: true` when `CONTENT-UNTAGGED-PATH` appears; untagged
lines and boxes are almost always decoration.

### 5. Fix

```bash
tagdog fix input.pdf output.pdf --plan plan.json --log changes.json
```

Read "Not done" in the output. Each item there is either a plan entry that
didn't apply (fix the plan and rerun from the **original input**) or a known
limit to report.

### 6. Re-audit and loop

```bash
tagdog audit output.pdf --json audit2.json --md audit2.md
```

If errors remain that the plan can address, update the plan and rerun step 5
on the original input (refs change between files). Stop when only `source` or
`manual` items remain. Two or three rounds is typical.

### 7. Report

Deliver the fixed PDF and a short report:

1. **Result**: errors before → after, e.g. "41 → 0 automated failures".
2. **What changed**: group the change log into plain sentences (alt text added
   to 6 figures, 2 exhibits restored for screen readers, page numbers marked
   as artifacts…). Show the alt text you wrote so the author can approve it.
3. **What's left**: each `source`/`manual` item with the concrete next step.
4. **Human checks** no tool can do: reading order matches the visual order,
   alt text is accurate, colour isn't the only carrier of meaning, and a
   final run in PAC 2024 or veraPDF. Report contrast results if you ran
   `--contrast`, with the colours to change.

## Auto-tagging

For untagged files, or tagged files whose tags aren't worth repairing.

### A. Draft

```bash
tagdog layout input.pdf lay/ [--replace]
```

This reads every text run, image and graphic with its position, font size and
weight, detects columns, lines, paragraphs, lists, table-like grids, captions,
headings and repeated headers/footers, and writes:

- `lay/draft_map.json`: a complete draft structure in reading order
- `lay/layout.md`: the same as a table per page, with block IDs
- `lay/page-N.png`: each page with colour-coded, numbered boxes
  (number = reading order, label = draft type)

### B. Review: this is where your judgment makes the result reliable

**Look at every `page-N.png`** alongside `layout.md`, and correct the map:

1. **Reading order**: the boxes' numbers should follow how a person reads
   the page. Reorder elements in `structure` to fix it.
2. **Headings**: confirm each heading and its level reflect the document's
   hierarchy. Promote bold lead-ins that are really headings; demote large
   text that isn't (pull quotes, callouts).
3. **Artifacts**: running headers, footers, page numbers, watermarks and
   decorative images go in `artifacts`. Nothing a reader needs goes there.
4. **Figures**: render each with `tagdog render` and write `alt`. Logos
   and ornaments → `artifacts`. Vector charts drawn with lines and shapes:
   use a region reference (see the map reference) so the whole drawing
   becomes one Figure.
5. **Lists**: check items are grouped into the right list and nothing that
   isn't a list was caught.
6. **Tables**: check rows, cells and the header row. Merge cells that wrap
   onto several lines (put both line refs in one cell's `content`). Add
   `rowspan`/`colspan` for merged cells. Turn false positives (aligned text
   that isn't a table) back into paragraphs.
7. **Captions, notes, quotes**: retype blocks as `Caption`, `Note`,
   `BlockQuote` where they are.
8. **Set `lang`** (BCP 47).

`references/autotag-map.md` has the full map format, every reference form,
and worked examples. Save the result as `map.json`.

### C. Apply, then finish with the normal tools

```bash
tagdog autotag input.pdf lay/layout.json map.json tagged.pdf [--replace]
tagdog fix tagged.pdf output.pdf [--plan plan.json]
tagdog audit output.pdf --json audit2.json --md audit2.md
tagdog inspect output.pdf
```

`tagdog autotag` refuses a map that uses the same content twice or that doesn't
match the file, so nothing is silently wrong. It reports any text you didn't
put in the map: that text becomes an artifact, so read the list and make sure
none of it is real content. Every unlisted path, shading and decorative
graphic becomes an artifact automatically.

`tagdog fix` then adds the title, PDF/UA identifier, table scope, link
descriptions and bookmarks. Read the final outline from `tagdog inspect`
top to bottom once: it's what a screen reader will say.

## Batches

For several files: audit them all first and present one table (file, errors,
auto-fixable, needs judgment, source). Fix the easy wins in bulk, reuse
`artifact_text` rules across files from the same template, then work through
the judgment items file by file. Keep each file's plan separate.

## What the fixer adds on its own

- **Bookmarks** from the heading structure when the file has none
  (`--no-bookmarks` to skip). Existing bookmarks are left alone.
- **Headers/IDs** for complex tables (merged cells or several header rows),
  linking every data cell to its column and row headers.

## Limits to state plainly when they apply

- Scanned PDFs need OCR first.
- Within an already-tagged file, untagged body text and reading-order errors
  are fixed by auto-tagging with `--replace`, not by patching.
- Form fields and MathML need Acrobat or the source.
- Text inside Form XObjects is tagged as one unit per form.
- Contrast results are estimates over images and gradients; borderline
  ratios need a look by eye.
- Fonts that aren't embedded or lack Unicode mappings need a re-export.
