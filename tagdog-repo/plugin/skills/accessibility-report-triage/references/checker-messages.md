# Checker messages → causes and fixes

Wording varies slightly between tool versions; match on meaning. The
Matterhorn checkpoint (left column) is the common key across tools. The
remediation finding ID is the `pdf-ua-remediation` audit's name for the same
problem.

## PAC 2024 / Matterhorn Protocol

| Checkpoint | Typical PAC wording | Usual cause | Fix | Audit ID |
|---|---|---|---|---|
| 01 | "Content is neither marked as Artifact nor tagged as real content" | Untagged headers/footers/page numbers, lines and boxes, or a lost-tag export | Artifact decorations; re-export if body text | CONTENT-UNTAGGED-* |
| 01 | "Tagged content present inside an Artifact" / "Artifact inside tagged content" | Exporter nested marked content wrongly | Usually re-export; Acrobat Content panel otherwise | – |
| 01 | "Structure element references missing content" / "Tagged content not referenced" | Dangling or orphaned MCIDs after editing | Auto (dangling) / attach_mcid (orphan) | MCR-DANGLING, MCR-ORPHAN |
| 01 | "Suspects entry has a value of true" | Producer distrusts its tags | Review, then clear | DOC-SUSPECTS |
| 02 | "Non-standard structure type is not mapped" / "Role mapping … circular" | Style names exported as tags | rolemap | ROLEMAP-* |
| 06 | "PDF/UA identifier missing" / "Metadata stream does not contain dc:title" | Exporter didn't claim PDF/UA | Auto | DOC-UAID, DOC-TITLE, DOC-XMP |
| 07 | "DisplayDocTitle entry is not set" / "Document title not displayed" | Viewer preference off | Auto | DOC-DISPLAYTITLE |
| 09 | "Possibly inappropriate use of … structure element" / "… not allowed as child of …" | Wrong nesting (TD outside TR, P inside L) | retag or Acrobat | TABLE-*, LIST-* |
| 10 | "Character code cannot be mapped to Unicode" | Symbol or subset font without ToUnicode | Source fix | CHAR-UNICODE |
| 11 | "Natural language … cannot be determined" | No /Lang on catalog or text | Auto (set lang) | DOC-LANG |
| 13 | "Figure element … has no alternative text" | Missing alt | Write alt | FIG-ALT |
| 13 | "Figure … without bounding box" (warning) | No BBox attribute | Optional | – |
| 14 | "Heading level … skipped" / "first heading is not H1" / "mixes H and Hn" | Style misuse | retag | HEAD-* |
| 15 | "TH … has no Scope" / "Table … irregular" | Missing header semantics; merged cells | Auto scope; Table Editor for irregular | TABLE-SCOPE |
| 17 | "Formula … has no alternative text" | Missing alt on equation | Write alt | FIG-ALT |
| 19 | "Note … has no ID" | Footnotes exported without IDs | Auto | NOTE-ID |
| 20 | "Optional content configuration … has no Name" | Layers without names | Auto | OC-NAME |
| 21 | "File specification … missing F or UF" | Attachment keys | Auto | FILESPEC-UF |
| 26 | "Encrypted … assistive technology" | Security settings | Re-save with accessibility allowed | DOC-ENCRYPT |
| 28 | "Annotation … not nested in Link/Annot/Form" / "Link annotation … no Contents" / "Tabs key" | Links not tagged or undescribed | Auto (Contents, Tabs); re-export for untagged | ANNOT-*, LINK-*, PAGE-TABS |
| 31 | "Font … not embedded" | Export setting | Re-export with fonts embedded | FONT-EMBED |

PAC 2024 also reports a **WCAG** section; its machine checks overlap the
above. Its "manual checks" (contrast, reading order, alt quality) need a person.

## veraPDF (PDF/UA-1 profile)

veraPDF cites ISO 14289-1 clauses. Common ones:

| Clause | Meaning | Matterhorn |
|---|---|---|
| 5 | PDF/UA identifier missing in XMP | 06 |
| 7.1 | Tagging basics: real content tagged, artifacts, Marked, Suspects, title display, dc:title | 01, 06, 07 |
| 7.2 | Natural language | 11 |
| 7.3 | Figures need alt | 13 |
| 7.4 | Headings | 14 |
| 7.5 | Tables | 15 |
| 7.7 | Mathematical expressions | 17 |
| 7.9 | Notes and references | 19 |
| 7.10 | Optional content | 20 |
| 7.11 | Embedded files | 21 |
| 7.16 | Security | 26 |
| 7.18 | Annotations, links, forms, tab order | 28 |
| 7.21 | Fonts: embedding, Unicode mapping | 10, 31 |

## Adobe Acrobat Accessibility Checker

Acrobat's rule names (Full Check). It isn't a full PDF/UA test.

| Rule | Meaning | Equivalent |
|---|---|---|
| Tagged PDF | Document is tagged | DOC-UNTAGGED |
| Primary language | /Lang set | DOC-LANG |
| Title | Title set and displayed | DOC-TITLE, DOC-DISPLAYTITLE |
| Bookmarks | Bookmarks for long documents (21+ pages) | WCAG, not PDF/UA |
| Color contrast | Always "needs manual check" | Human check |
| Tagged content | All content tagged or artifact | CONTENT-UNTAGGED-* |
| Tagged annotations | Annotations in the tree | ANNOT-UNTAGGED |
| Tab order | /Tabs /S | PAGE-TABS |
| Character encoding | Unicode mapping | CHAR-UNICODE |
| Figures alternate text | Figures have alt | FIG-ALT |
| Nested alternate text / Hides annotation / Associated with content | Alt text placed where it hides content or is attached to nothing | Review in Tags panel |
| Rows / TH and TD / Headers / Regularity / Summary | Table structure | TABLE-* |
| List items / Lbl and LBody | List structure | LIST-* |
| Appropriate nesting | Heading nesting | HEAD-* |
| Logical Reading Order | Always "needs manual check" | Human check |

Acrobat fix paths (current Acrobat; menu names shift between versions):
**All tools → Prepare for accessibility** → Check for accessibility /
Automatically tag PDF / Set alternate text / Fix reading order; plus
**File → Document Properties** (Description → Title; Initial View → Show:
Document Title; Advanced → Language). Right-click a failed rule → **Fix** works
for Title, Primary language, Tab order, Tagged PDF (autotag, then review).
