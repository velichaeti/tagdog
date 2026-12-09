---
name: accessible-authoring
description: Prevent PDF accessibility failures at the source. Use when someone asks how to create or export an accessible PDF (PDF/UA, tagged PDF, Section 508, WCAG) from Word, PowerPoint, InDesign, LaTeX or Google Docs, wants author guidelines or a team checklist for accessible documents, or needs to re-export a file because the PDF lost its tags, fonts or structure.
---

# Accessible authoring

Most PDF accessibility failures are cheaper to prevent in the source than to
repair in the PDF. This skill gives authors the habits and export settings
that produce a clean, tagged PDF on the first try.

## How to answer

1. **Find the authoring tool and platform** (Word on Windows vs. Mac matters).
   If unknown, ask in one line, or cover Word on Windows first since it's most
   common.
2. **Give the author habits first**, then the export settings, then a quick
   verification step. Keep it to what they need for their tool.
3. Pull exact steps from `references/<tool>.md`. Menu names drift between
   versions; if the user's screen differs, describe the setting's purpose so
   they can find it.
4. **End with verification**: run the PDF through PAC 2024 or veraPDF, or
   through the `pdf-ua-remediation` skill here, and fix what's left.
5. For a **team checklist or guide**, produce a document the user can share
   (one page of author rules plus the export steps for their tool).

## Author habits (every tool)

- **Use real styles**: Heading 1/2/3 for headings, list styles for lists. Never
  fake a heading with bold or size, or a list with typed "1." and tabs.
- **Heading order**: one H1 (the title), then H2, H3 without skipping.
- **Alt text** on every meaningful image, chart and diagram; mark decorative
  images as decorative. See the alt-text guide in `pdf-ua-remediation`.
- **Tables**: real tables, not tabs or text boxes. Mark the header row
  ("Repeat as header row"). No merged cells where you can avoid them; no
  tables for layout.
- **Text boxes and floating shapes** break reading order. Keep content inline.
- **Links**: meaningful text ("ISB case catalogue", not "click here").
- **Headers, footers, page numbers** in the real header/footer area, so they
  export as artifacts.
- **Document title** in file properties, and the **language** set.
- **Colour**: don't rely on colour alone; keep contrast at least 4.5:1 for
  body text.
- **Fonts**: standard, embeddable fonts; no symbol fonts for real text.
- **Run the tool's own checker** (Word: Review → Check Accessibility) before
  exporting.

## Tool references

- `references/word.md`: Microsoft Word (Windows and Mac) and PowerPoint
- `references/indesign.md`: Adobe InDesign
- `references/other-tools.md`: LaTeX, Google Docs, and print-to-PDF pitfalls
