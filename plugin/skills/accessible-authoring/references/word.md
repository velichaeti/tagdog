# Microsoft Word and PowerPoint

Menu names below are for current Microsoft 365 builds. If a menu differs,
look for the setting by what it does.

## Word: before exporting

| Task | Where |
|---|---|
| Headings | Home → Styles → Heading 1 / 2 / 3. Modify the style's look instead of formatting by hand. |
| Lists | Home → Bullets / Numbering (not typed "1." with tabs). |
| Alt text | Right-click the image → **View Alt Text**. Tick **Mark as decorative** for ornaments. Charts and SmartArt need alt text too. |
| Table headers | Click in the table → **Table Design** → tick **Header Row**; **Layout** → **Repeat Header Rows**. |
| Images in line | Right-click → Wrap Text → **In Line with Text**. Floating images and text boxes often export out of order or untagged. |
| Title | File → Info → Properties → **Title**. |
| Language | Review → Language → **Set Proofing Language** (select all first for the body; mark any other-language passages separately). |
| Headers/footers | Insert → Header / Footer / Page Number. These export as artifacts. |
| Built-in check | Review → **Check Accessibility**. Fix every error before exporting. |

## Word on Windows: export

**File → Save As (or Export → Create PDF/XPS) → PDF → Options…**

- ✓ **Document structure tags for accessibility** (essential; without it the PDF is untagged)
- ✓ **Create bookmarks using: Headings**
- ✓ **Document properties**
- ☐ **Bitmap text when fonts may not be embedded** (bitmapped text can't be read)
- PDF/A (ISO 19005-1) is optional; it doesn't make a file PDF/UA.

If Adobe Acrobat is installed, the **Acrobat** ribbon tab (PDFMaker) works too:
Acrobat → Preferences → tick **Enable Accessibility and Reflow with tagged
Adobe PDF** and **Create Bookmarks**.

**Avoid** File → Print → "Microsoft Print to PDF" or any virtual printer: they
produce untagged PDFs.

## Word on Mac: export

**File → Save As → File Format: PDF → "Best for electronic distribution and
accessibility"**. This produces a tagged PDF, but Word sends the document to a
Microsoft online service to create it. For confidential documents, check your
organisation's policy first. "Best for printing" and File → Print → Save as PDF
produce untagged files.

## Common Word export problems

| Symptom in the checker | Cause in Word | Fix |
|---|---|---|
| Content not tagged on every page | Exported without structure tags, or printed to PDF | Re-export with the option above |
| Figure without alt | Missing alt text, or a chart/SmartArt without it | Add alt text in Word |
| Exhibits as artifacts | Image marked decorative, or anchored oddly | Untick decorative; set In Line with Text |
| Heading skipped | Heading 3 used straight after Heading 1 | Fix the style levels |
| Table without header | Header Row not ticked | Table Design → Header Row |
| Font not embedded | Font licence forbids embedding | Switch to an embeddable font |
| Reading order wrong | Text boxes, floating shapes, multi-column made with tables | Keep content inline; use real columns (Layout → Columns) |

## PowerPoint

- Give **every slide a unique title** (use the layout's title placeholder; it can be hidden off-slide if the design has no visible title).
- **Reading order**: Review → Check Accessibility → **Reading Order** pane (or Home → Arrange → Selection Pane, which lists objects in *reverse* reading order).
- Alt text on images, charts, SmartArt; mark decorative shapes as decorative.
- Export: File → Save As → PDF → **Options…** → ✓ **Document structure tags for accessibility**.
