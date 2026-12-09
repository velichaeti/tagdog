# Fix plan schema

The plan is a JSON object. Every key is optional. Refs are the `ref` values
from `audit_pdf.py` or `inspect_structure.py` **for the same input file**:

- Element ref: `"19 0"` (indirect object) or a path like `"r/0/3"`.
- Image ref: `"p2:do0"` — page 2 (1-based), first image drawn on that page
  (0-based), as listed in `inventory.untagged_images`.

| Key | Type | What it does |
|---|---|---|
| `lang` | string | Catalog `/Lang`, BCP 47 (`en-US`, `en-IN`, `fr-FR`). Same as `--lang`. |
| `title` | string | XMP `dc:title` and Info `/Title`. Same as `--title`. |
| `alt` | `{ref: text}` | Sets `/Alt` on a Figure, Formula or other element. |
| `actual_text` | `{ref: text}` | Sets `/ActualText` (for text drawn as graphics, ligature fixes, drop caps). |
| `retag` | `{ref: type}` | Changes an element's structure type, e.g. `"H3"` → `"H2"`, `"P"` → `"Caption"`, `"Span"` → `"Link"`. Must be a standard type. |
| `set_scope` | `{TH ref: "Column" \| "Row" \| "Both"}` | Overrides the inferred Scope of a table header cell. |
| `rolemap` | `{custom: standard}` | Maps non-standard tags, e.g. `{"Heading 1": "H1", "Body Text": "P"}`. |
| `add_figure` | list of objects | Tags an untagged image, or one wrongly hidden as an artifact, as a new Figure. |
| `artifact_images` | list of image refs | Marks untagged decorative images as artifacts. |
| `artifact_text` | list of rules | Marks untagged text blocks as artifacts (headers, footers, page numbers). |
| `artifact_paths` | bool | Marks all untagged vector graphics (lines, boxes, fills) as artifacts. Same as `--artifact-paths`. |
| `decorative` | list of element refs | Turns a tagged Figure into an artifact and removes the element. |
| `attach_mcid` | list of objects | Attaches orphaned marked content to a new element. |

## `add_figure` items

```json
{"image": "p2:do0", "alt": "Exhibit 3: line chart of …", "type": "Figure",
 "parent": "12 0", "after": "15 0"}
```

- `image` and `alt` are required (alt may be omitted only for `"type": "Formula"` with ActualText added later).
- `parent` / `after` are optional. Without them the new element goes right
  after the tagged content that precedes the image on the page, which is
  usually correct. Check the result with `inspect_structure.py`.

## `artifact_text` rules

```json
{"page": "all", "match": "^Page \\d+ of \\d+$"}
{"page": [1, 2, 3], "match": "^ISB Case Centre$"}
{"page": 5}
```

- `page`: `"all"`, a page number, or a list of page numbers (1-based).
- `match`: a Python regex tested against the block's decoded text. Without it,
  **every** untagged text block on those pages becomes an artifact, so only
  omit it when you've confirmed all untagged text there is decoration.
- Only untagged blocks are touched; tagged text is never changed.

## `attach_mcid` items

```json
{"page": 3, "mcid": 14, "type": "P", "parent": "40 0", "after": "41 0", "alt": null}
```

`page`, `mcid` and `type` are required.

## Order of operations in the fixer

Content changes run first (add_figure, artifact_images, artifact_text,
artifact_paths, decorative, attach_mcid), then structure changes (rolemap,
alt, actual_text, retag), then automatic clean-up (dangling references, table
scope, note IDs, links, tab order), then metadata. You don't need to order the
plan yourself.
