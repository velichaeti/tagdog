# Tagdog: PDF Accessibility Remediation

**Sniffs out PDF/UA failures and fixes them.**

Tagdog turns Claude into a PDF accessibility remediator. Give it a PDF and
it finds every machine-checkable PDF/UA failure, tags the document from
scratch if it has no tags, makes the judgment calls a trained remediator would
make, repairs the file, and checks it again until it passes, all on your own
machine.

Most tools stop at a report or guess blindly. Tagdog splits the work:
scripts do the precise, mechanical repairs, and Claude does what needs eyes
and judgment. It looks at each figure before writing alt text, decides whether
an image is decorative or carries meaning, fixes heading levels from the
document's real hierarchy, and recognises running headers and page numbers.

## What's inside

| Skill | Use it when you… |
|---|---|
| **pdf-ua-remediation** | have a PDF to audit, tag or fix ("make this PDF accessible", "tag this PDF", "get this to pass PAC") |
| **accessibility-report-triage** | have a PAC 2024, veraPDF or Acrobat report and want to know what it means and what to fix first |
| **accessible-authoring** | want to export accessible PDFs from Word, PowerPoint, InDesign, LaTeX or Google Docs, or need a checklist for authors |

## Auto-tagging that doesn't guess

Untagged PDFs are the hardest case, and one-click auto-taggers are known for
getting reading order, headings and tables wrong. Tagdog splits the job:

1. **It reads the layout precisely.** Every text run, image and graphic, with
   position, font size and weight. It detects columns (including pages that
   mix one- and two-column sections), paragraphs, headings, lists, tables,
   captions and repeated headers and footers, and drafts a full structure in
   reading order.
2. **Claude reviews the draft visually.** Each page is rendered with numbered,
   colour-coded boxes. Claude checks the reading order, heading levels, tables
   and artifacts against what it sees, writes alt text after looking at each
   figure, and corrects the draft.
3. **It applies the structure exactly.** Every piece of content ends up either
   tagged or marked as an artifact. Links are wrapped with their text, and
   the tool refuses a structure that uses the same content twice or doesn't
   match the file.

Already-tagged files whose tags are beyond repair can be re-tagged the same
way.

## What it fixes

**Automatically:** document title and its display, language, PDF/UA
identifier and XMP metadata, MarkInfo, tab order, link descriptions, table
header scope, Headers/IDs for complex tables, bookmarks from headings, note
IDs, dangling structure references, untagged lines and boxes, attachment and
layer metadata.

**With Claude's judgment, recorded in a reviewable fix plan:** alt text for
figures and formulas, exhibits and charts wrongly hidden as artifacts,
untagged images, decorative images, running headers, footers and page
numbers, heading levels, orphaned content, custom tag mapping.

**Checks and reports:** text colour contrast against WCAG (with the exact
colours to change), fonts that aren't embedded, text without Unicode mapping,
irregular tables. Problems that belong in the source file come with steps for
Word, PowerPoint, InDesign and LaTeX.

Every finding is mapped to its Matterhorn Protocol checkpoint, the same
grouping PAC 2024 and veraPDF use, so results line up across tools.

## How to use it

Attach a PDF and ask Claude to make it accessible, or ask whether it passes
PDF/UA. Claude audits it, shows you what it found, writes alt text and other
decisions into a plan, applies the fixes to a copy, and re-audits. You get the
fixed PDF, a before-and-after count, every alt text it wrote for your
approval, and the list of human checks that remain (reading order, contrast).

Finish with a run through PAC 2024 or veraPDF. Tagdog covers the
machine-checkable rules; no tool can certify full accessibility alone.

## Install

- **Claude (web, desktop, mobile) and Cowork:** add Tagdog from the Claude
  plugin directory.
- **Claude Code:** add it from the directory, or load a local copy with
  `claude --plugin-dir ./tagdog`.

## Requirements

Python 3.9+ and the open-source `tagdog` package, which holds the auditing,
auto-tagging and repair engine. Claude installs the pinned version with
`pip install tagdog==1.1.0` the first time it's needed. The package's source
is in the `python/` folder of this plugin's repository.

## Data and privacy

Tagdog sends nothing anywhere. The only network access is the one-time
download of the `tagdog` package (and its dependencies pikepdf, pypdfium2
and Pillow) from the Python Package Index when it's first installed. The
engine itself reads your PDF and writes new files on the same machine and
makes no network connections. Claude views
rendered figures inside your conversation to write alt text, the same as any
image you share with Claude. Your original file is never modified.

Remediated PDFs keep their original Producer and Creator. Tagdog adds no
tool name, watermark or AI marker to the file or its metadata.

## Limits

Scanned PDFs need OCR before they can be tagged. Fonts that aren't embedded
can't be repaired here. Form fields and MathML are best handled in Acrobat
or the source. Text inside form XObjects is tagged one form at a time.
Contrast over images and gradients is an estimate and borderline cases need
a look by eye.

## Development

The engine and its tests live in the `python/` folder of the repository:

```bash
cd python
pip install -e ".[test]"
python tests/run_tests.py
```

The tests build PDFs with known defects (no binary fixtures in the repo):
broken tags, untagged two-column pages with lists, tables and running
headers, complex tables and low-contrast text. They audit, auto-tag and fix
them, and verify that the output passes, keeps its original producer and
carries no tool traces.

## Licence

MIT. See [LICENSE](LICENSE).
