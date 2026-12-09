# Adobe InDesign

InDesign can export well-tagged PDFs if the document is set up for it. Menu
names are for recent InDesign versions.

## Set up the document

| Task | Where |
|---|---|
| Map styles to tags | Paragraph Styles → edit a style → **Export Tagging** → PDF Tag: H1, H2, P, Artifact… Do this for every style, including captions and footnotes. |
| Reading order | **Window → Articles**. Drag frames into the panel in reading order. In the panel menu, tick **Use for Reading Order in Tagged PDF**. |
| Alt text | Select image → **Object → Object Export Options → Alt Text**. Use a custom text, or pull from XMP metadata. |
| Decorative objects | Object Export Options → **Tagged PDF** tab → Apply Tag: **Artifact**. |
| Anchored images | Anchor images in the text flow where they belong, so they land in the right place in the tag order. |
| Tables | Header rows: select row → **Table → Convert Rows → To Header**. |
| Running heads, folios | Put them on the parent (master) page; parent page items export as artifacts. |
| Title | **File → File Info → Document Title**. |
| Language | Paragraph style → Advanced Character Formats → **Language** (set the base style; others inherit). |
| Hyperlinks | Window → Interactive → Hyperlinks; give each link meaningful text. |

## Export

**File → Export → Adobe PDF (Print)** or **(Interactive)**:

- General: ✓ **Create Tagged PDF**; ✓ Bookmarks; ✓ Hyperlinks (Print: under "Include")
- Interactive: also ✓ **Use Structure for Tab Order**
- Advanced: **Display Title: Document Title**; **Language** set to the document language

## After export

InDesign doesn't add the PDF/UA identifier and leaves some gaps (table header
scope, link descriptions, notes). Run the PDF through the `pdf-ua-remediation`
skill or PAC 2024; most of what's left is fixable automatically.
