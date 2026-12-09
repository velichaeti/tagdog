# Other tools and pitfalls

## LaTeX

The LaTeX Project's tagging work lets recent LaTeX kernels produce tagged,
PDF/UA-oriented output when the document starts with `\DocumentMetadata{…}`
(language, PDF standard and tagging keys). The exact keys have changed across
releases and not every package supports tagging yet, so:

- Check the current status and key names in the LaTeX tagging project
  documentation for your TeX distribution's year.
- LuaLaTeX generally gives the best results.
- Keep to supported packages; unsupported ones can silently drop tags.
- Formulas need alt text or MathML; check how your kernel version handles them.
- Verify the output with PAC 2024 or the `pdf-ua-remediation` audit.

## Google Docs

Use real heading styles and alt text (right-click image → Alt text). Then
File → Download → PDF. Check the result with the audit: if it comes out
untagged or thinly tagged, download as **.docx** instead and export from Word
with structure tags (see `word.md`).

## Pitfalls in any tool

- **Print to PDF** (any virtual printer, including macOS Print → Save as PDF
  and Microsoft Print to PDF) throws tags away. Always use the app's
  export or Save As PDF with accessibility options.
- **Scanned documents** are pictures of text. They need OCR first, then
  tagging; that's a separate, heavier job. Prefer getting the original file.
- **Combining PDFs** (inserting pages, merging) in some tools drops or
  scrambles tags. Re-check after every merge.
- **Editing the PDF after export** (redaction, flattening, "optimise",
  compression tools) can strip tags. Re-check after any post-processing.
- **Exports from online design tools** are often untagged. Check before
  relying on them.
