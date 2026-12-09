---
name: accessibility-report-triage
description: Explain and prioritise PDF accessibility checker results. Use when someone pastes or screenshots a report from PAC 2024 (PDF Accessibility Checker), veraPDF, Adobe Acrobat's Accessibility Checker, CommonLook, axesPDF or a similar tool and asks what the errors mean, which matter, why a PDF fails, or how to fix the failures.
---

# Accessibility report triage

Someone has a checker report and wants to know what it means and what to do.
Turn a wall of failures into a short, ordered fix list.

## Steps

1. **Identify the tool** from the wording (see `references/checker-messages.md`):
   PAC 2024 groups by "PDF/UA" and "WCAG" with checkpoint names; veraPDF
   cites ISO 14289-1 clauses like "7.1 Test 3"; Acrobat lists rule names like
   "Figures alternate text – Failed".
2. **Group by root cause, not by message.** Hundreds of PAC failures often come
   from two or three causes. 300 × "Content is neither marked as Artifact nor
   tagged" on every page is usually one cause: untagged headers/footers or a
   lost-tag export.
3. **Classify each cause** with the same fix classes as the remediation skill:
   - **Fix in PDF automatically**: metadata, title display, language,
     PDF/UA identifier, tab order, link descriptions, TH scope, note IDs.
   - **Fix in PDF with judgment**: alt text, decorative images, headings,
     headers/footers as artifacts, orphaned content.
   - **Auto-tag**: untagged document, or tags so broken that rebuilding beats
     repairing (body text untagged, reading order scrambled throughout).
   - **Fix in source**: fonts not embedded, Unicode mapping, scanned pages
     (need OCR).
   - **Human check**: colour contrast, reading order, alt text quality.
4. **Order the list**: blockers first (untagged file, encryption), then causes
   with the most failures, then the rest. Within that, put auto-fixable items
   early; they're quick wins.
5. **Be specific.** For each cause give: what it means in one plain sentence,
   why it matters to a screen-reader user, how to fix it (exact menu path or
   plan action), and how many failures it clears.
6. **Offer the next step.** If the user has the PDF, offer to fix it with the
   `pdf-ua-remediation` skill. If the cause is in the source, offer the
   `accessible-authoring` skill for that authoring tool.

## Output shape

Start with a one-line verdict ("Three causes account for all 412 failures;
two are quick fixes."), then a table:

| # | Cause | Failures cleared | Fix | Effort |
|---|---|---|---|---|

Then short notes per cause, then the human checks the tool reported but can't
decide (PAC's "manual checks", Acrobat's "Needs manual check").

## Watch for

- **False confidence.** Passing PAC isn't the same as being accessible; the
  human checks still apply. Say so once, briefly.
- **PAC vs. Acrobat disagreements.** Acrobat's checker is lenient and doesn't
  test full PDF/UA. When the user's Acrobat check passes and PAC fails, trust
  PAC for PDF/UA.
- **Warnings that are really decisions.** PAC 2024 warnings such as "Possibly
  inappropriate use of a Span element" or a figure "without a bounding box"
  are worth a look but don't fail PDF/UA on their own. Label them as optional.
- **Screenshots.** Read every visible line; if the report is cut off, say which
  sections you couldn't see and ask for the rest or the exported report.
