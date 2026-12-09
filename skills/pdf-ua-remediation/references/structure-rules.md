# Structure rules

What a correct tag tree looks like, for the checks you make by reading the
outline (`inspect_structure.py`).

## Headings

- One `H1` for the document title or each top-level part; then `H2`, `H3`…
  without skipping levels going down (H2 → H4 is a failure; H4 → H2 is fine).
- Don't mix plain `H` with numbered `H1`–`H6`.
- Levels follow meaning, not font size. A big pull-quote is not a heading; a
  small bold "Learning objectives" that starts a section is.
- Case documents: case title `H1`; major sections ("Background", "The
  Dilemma") `H2`; sub-sections `H3`. Exhibits: an `H2` "Exhibits" section with
  each exhibit title as `H3` (or `Caption` inside the figure's container).

## Reading order

The outline order is the reading order. Check that:

- Columns read top-to-bottom, left column first.
- Sidebars and callouts come after the paragraph they relate to, not in the
  middle of a sentence.
- Captions sit next to their figure or table.
- Footnote text is in a `Note` near its reference, not stranded at the end.

Wrong order can't be fixed with this tool's plan. Report the pages and suggest
the Acrobat Order panel or a source fix.

## Tables

- `Table` → (`THead`/`TBody`/`TFoot` →) `TR` → `TH`/`TD`. Nothing else.
- Every data table has header cells; each `TH` has Scope (Column, Row, Both)
  unless the table uses Headers/IDs.
- Layout tables (used only for positioning) shouldn't be `Table` at all.
- Merged cells, multi-level headers and irregular tables usually need
  Headers/IDs; recommend Acrobat's Table Editor or a source fix.
- Empty cells are fine as empty `TD`.

## Lists

- `L` → `LI` → `Lbl` (bullet or number) + `LBody` (content). Nested lists go
  inside the parent `LBody`.
- Paragraphs that only look like a list (manual "1." typed) are fine as `P`
  if fixing them would mean re-tagging content; mention it as a source fix.

## Links

- Each `Link` element contains the link text **and** an OBJR to its link
  annotation. The annotation needs `/Contents` (the fixer adds it).
- Link text should make sense alone; "click here" is a content issue to report.

## Notes and references

- Footnotes/endnotes: `Note` with a unique `ID` (the fixer adds missing IDs).
- The reference mark in the body is typically a `Reference` or `Link`.

## Figures and formulas

- `Figure` needs `/Alt`; `Formula` needs `/Alt` (or ActualText).
- A figure with a caption: `Figure` and `Caption` as siblings, or `Caption`
  inside the figure's parent container.
- Text that is part of a picture stays inside the Figure; real text over an
  image is tagged separately.

## Artifacts

Mark as artifact, never tag: running headers and footers, page numbers,
watermarks, background fills, decorative rules and borders, crop marks,
repeated logos. Anything a reader would miss must be tagged, not artifacted.
