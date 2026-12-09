# Auto-tag map format

`tagdog layout` writes `draft_map.json` in this format; you correct it and pass it
to `tagdog autotag`. The map must stay paired with the `layout.json` from the same
run on the same file.

```json
{
  "lang": "en-IN",
  "structure": [ ...elements in reading order... ],
  "artifacts": [ ...references to decorative content... ]
}
```

`title`, `todo` and `body_size` in the draft are informational; they're
ignored when applying.

## References: pointing at content

| Form | Means | Example |
|---|---|---|
| `pN.bK` | Block K on page N (a paragraph, heading, list item or table) | `"p1.b3"` |
| `pN.bK.lL` | Line L of that block | `"p2.b5.l0"` |
| `pN.bK.lL.rR` | Run R of that line (runs are split at wide gaps; table cells) | `"p2.b5.l1.r2"` |
| `pN.uK` | One unit: a single text-drawing operation, image or graphic | `"p1.u17"` |
| `pN.uA..B` | Units A to B inclusive | `"p3.u40..58"` |
| `{"page": N, "region": [x0, y0, x1, y1]}` | Every unit whose centre is inside the box (PDF points, origin bottom-left). Units already used elsewhere are skipped. | vector chart |

Images are listed as units (`p1.u17`) in `layout.md` with their bbox.

Each unit can be used **once**. `tagdog autotag` stops with an error if two
elements claim the same unit, so mistakes can't slip through silently.
Anything not referenced becomes an artifact; the script lists unreferenced
text so you can confirm none of it is real content.

## Elements

Every element has a `type`, which must be a PDF/UA-1 standard type (`P`,
`H1`–`H6`, `Caption`, `Note`, `BlockQuote`, `Quote`, `Code`, `Figure`,
`Formula`, `Table`, `L`, `Span`, `Sect`, `Div`, `Art`, `Part`, `TOC`, `TOCI`,
`Index`, `Reference`, `BibEntry`, `Form`…). PDF 2.0 types such as `Title`,
`Aside` or `FENote` aren't allowed in PDF/UA-1; use `H1`, `Div` and `Note`.

### Text elements

```json
{"type": "H2", "content": ["p1.b6"]}
{"type": "P", "content": ["p1.b7", "p2.b1"]}
```

A paragraph that continues across a page or column break: list both blocks
in one `P`, as above.

Optional on any element: `"lang": "hi-IN"` for a passage in another language,
`"actual_text": "…"` for text drawn as graphics or with broken encoding.

### Figures

```json
{"type": "Figure", "content": ["p3.u18"], "alt": "Line chart: margin fell from 11% to 8% over four quarters."}
{"type": "Figure", "content": [{"page": 2, "region": [72, 300, 540, 560]}], "alt": "…"}
{"type": "Formula", "content": ["p4.b2"], "alt": "x equals …"}
```

A Figure with an empty `alt` fails the audit; write one, or move the
reference to `artifacts` if the image is decorative. The bounding box is
recorded on the Figure automatically.

### Lists

```json
{"type": "L", "items": [["p2.b8"], ["p2.b9"], ["p2.b10"]]}
```

Each item is a list of references. When the bullet or number is a separate
unit, it becomes `<Lbl>` automatically and the rest becomes `<LBody>`. For
full control, or nested lists:

```json
{"type": "L", "items": [
  {"label": ["p2.u40"], "body": ["p2.u41"],
   "children": [{"type": "L", "items": [["p2.b12"], ["p2.b13"]]}]}
]}
```

### Tables

```json
{"type": "Table", "rows": [
  [{"th": true, "content": ["p3.b2.l0.r0"]}, {"th": true, "content": ["p3.b2.l0.r1"]}],
  [{"th": false, "content": ["p3.b2.l1.r0"]}, {"content": ["p3.b2.l1.r1"]}]
]}
```

Cell options: `"th": true` (header), `"scope": "Column" | "Row" | "Both"`,
`"rowspan": 2`, `"colspan": 3`. An empty cell is `{"content": []}`.

The draft makes one row per line. When a cell's text wraps onto a second
line, the draft shows it as an extra row: merge it by moving that line's run
into the cell above and deleting the extra row. Keep the number of cells per
row consistent (spans count as several).

The fixer adds Scope to header cells, and Headers/IDs when the table has
spans or several header rows.

### Containers

```json
{"type": "Sect", "children": [
  {"type": "H2", "content": ["p4.b0"]},
  {"type": "P", "content": ["p4.b1"]}
]}
```

Optional. Use them for clear document parts (chapters, exhibits sections,
sidebars as `Div` or `Aside`-like `Div`). A flat list under the document is
perfectly valid.

## Links and annotations

You don't map links. `tagdog autotag` finds the text under each link annotation
and wraps it in a `<Link>` inside its paragraph, with the annotation attached.
Links over no text, form fields and comments are attached to the document as
`<Link>`, `<Form>` or `<Annot>` elements.

## Review checklist

- [ ] Overlay numbers follow the order a person reads the page
- [ ] One H1; levels don't skip going down; every heading is really a heading
- [ ] Headers, footers, page numbers, watermarks → `artifacts`
- [ ] Every Figure has alt text written after looking at it
- [ ] Tables: header row marked, wrapped cells merged, spans set
- [ ] Lists grouped correctly
- [ ] `lang` set
- [ ] After applying: read the "text not in the map" list
