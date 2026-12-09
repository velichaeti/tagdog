# Finding catalog

Every finding the audit can report. **Checkpoint** is the Matterhorn Protocol
1.1 condition group, which is how PAC 2024 and veraPDF organise their results
too, so you can match findings across tools.

| ID | Checkpoint | Fix class | What it means | What to do |
|---|---|---|---|---|
| DOC-UNTAGGED | 01 Real content tagged | plan | No structure tree at all | Auto-tag (tagdog layout → tagdog autotag), or re-export from source with tags |
| DOC-MARKED | 01 | auto | `/MarkInfo /Marked` missing or false | Fixer sets it |
| DOC-SUSPECTS | 01 | auto (warning) | Producer flagged its own tags as suspect | Review the outline, fixer clears the flag |
| CONTENT-UNTAGGED-TEXT | 01 | plan / source | Text neither tagged nor an artifact | Headers/footers/page numbers → `artifact_text`; body text → re-export |
| CONTENT-UNTAGGED-IMAGE | 01 | plan | Image outside the tree | Meaningful → `add_figure`; decorative → `artifact_images` |
| CONTENT-UNTAGGED-PATH | 01 | auto | Lines, boxes, fills outside the tree | `artifact_paths: true` |
| CONTENT-UNTAGGED-SHADING | 01 | manual | Gradient/shading outside the tree | Acrobat: mark as background artifact |
| CONTENT-ARTIFACT-IMAGE | 13 | plan (info) | Image hidden from screen readers as artifact | Render it; if it carries meaning → `add_figure` |
| MCR-DANGLING | 01 | auto | Element points at content that doesn't exist | Fixer removes the reference (and empty elements it leaves) |
| MCR-ORPHAN | 01 | plan | Content marked with an MCID that no element uses | `attach_mcid` with a suitable type |
| MCR-DUPLICATE | 01 | manual | Same MCID used twice on a page | Acrobat or re-export |
| MCR-NOPAGE | 01 | manual | Element content has no page reference | Acrobat or re-export |
| ROLEMAP-MISSING | 02 Role mapping | plan | Custom tag not mapped to a standard type | `rolemap` |
| ROLEMAP-CIRCULAR | 02 | plan | Role map loops | `rolemap` to break the loop |
| ROLEMAP-STANDARD | 02 | auto | A standard type is remapped | Fixer removes that mapping |
| DOC-XMP | 06 Metadata | auto | No XMP metadata | Fixer creates it |
| DOC-UAID | 06 | auto | No `pdfuaid:part` | Fixer adds it (tagged files only) |
| DOC-TITLE | 06 | auto | No `dc:title` | `title` in plan; fallback first H1, then file name |
| DOC-DISPLAYTITLE | 07 Dictionary | auto | Viewer shows file name instead of title | Fixer sets DisplayDocTitle |
| CHAR-UNICODE | 10 Character mappings | source | Font used for text has no Unicode mapping | Re-export from source; avoid symbol fonts for real text |
| LIST-CHILD | 09 Appropriate tags | plan | `L` contains something other than LI | `retag` to LI, or report |
| LIST-ITEM-CHILD | 09 | plan (warning) | `LI` content not in Lbl/LBody | `retag`, or accept |
| TABLE-NOROWS / TABLE-CHILD / TABLE-CELL-PARENT / TABLE-ROW-PARENT | 09 | manual / plan | Broken table nesting | `retag` if one element is mislabelled; else Acrobat Table Editor |
| DOC-LANG | 11 Natural language | auto | No document language | `lang` in plan |
| FIG-ALT | 13 Graphics / 17 Math | plan | Figure or Formula without alt | Render, write `alt` |
| FIG-ALT-WEAK | 13 | plan (warning) | Alt looks like a file name | Rewrite `alt` |
| HEAD-FIRST | 14 Headings | plan | First numbered heading isn't H1 | `retag` |
| HEAD-SKIP | 14 | plan | Heading levels skipped going down | `retag` |
| HEAD-MIXED | 14 | plan | Both H and H1–H6 used | `retag` the H elements |
| TABLE-SCOPE | 15 Tables | auto | TH without Scope (no Headers/IDs) | Fixer infers; `set_scope` to override |
| TABLE-COMPLEX | 15 | auto (warning) | Merged cells or several header rows without Headers/IDs | Fixer links data cells to headers |
| TABLE-IRREGULAR | 15 | manual (warning) | Rows have different numbers of columns | Add empty cells or spans; in auto-tag maps, fix the rows |
| TABLE-NOHEADER | 15 | plan (warning) | Table has no TH | `retag` header cells to TH, or report a layout table |
| NOTE-ID / NOTE-ID-DUP | 19 Notes | auto | Note without a unique ID | Fixer assigns `note-N` |
| OC-NAME | 20 Optional content | auto | Layer configuration without a name | Fixer names it |
| FILESPEC-UF | 21 Embedded files | auto | Attachment missing /F or /UF | Fixer fills both |
| DOC-ENCRYPT | 26 Security | manual | Encryption blocks assistive tech | Re-save allowing accessibility |
| PAGE-TABS | 28 Annotations | auto | Page with annotations lacks `/Tabs /S` | Fixer sets it |
| ANNOT-CONTENTS | 28 | auto | Link annotation without description | Fixer uses the link text, else the URL |
| ANNOT-UNTAGGED | 28 | manual | Annotation not in the structure tree | Re-export with links tagged, or Acrobat |
| LINK-PARENT | 28 | plan | Link annotation inside a non-Link element | `retag` that element to Link |
| LINK-NOOBJR | 28 | manual | `Link` element without its annotation | Acrobat, or retag to Span if it isn't a link |
| DOC-BOOKMARKS | WCAG 2.4.5 | auto (warning) | Over 20 pages and no bookmarks | Fixer builds them from headings |
| CONTRAST-LOW | WCAG 1.4.3 | source (warning) | Text below 4.5:1 (3:1 for large text); only with `--contrast` | Change the colour in the source styles |
| FONT-EMBED | 31 Fonts | source | Font used for text isn't embedded | Re-export with fonts embedded |

## Not checked automatically

These need a person (PAC lists them as "human checks"): reading order,
alt text accuracy, whether artifacts are really decorative, colour as the
only carrier of meaning, contrast over images and gradients, meaningful link text, correct table header semantics, and that
headings reflect the real document hierarchy. Cover them in your report.
