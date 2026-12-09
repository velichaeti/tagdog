# Writing alt text

Always look at the rendered figure before writing. Read the caption and the
surrounding text (`nearby_text` in the audit inventory) so the alt text adds
what the page doesn't already say.

## The test

> If the image disappeared, what would a reader need to know to lose nothing?

Write that, in plain sentences. Purpose beats appearance.

## Rules

1. **Don't start with "Image of", "Picture of" or "Graphic of".** Screen
   readers already announce "graphic". Start with the content.
2. **Length follows need.** One sentence for a photo or icon; two or three for
   a chart. If a figure needs more than about 150 words (a dense table image,
   a process diagram), write a short alt that names it and points to where the
   detail lives ("Flowchart of the admission process; steps described in
   Section 2.3"), and tell the user the long description should go in the text.
3. **Charts: give the takeaway and the key numbers.** "Line chart: enrolment
   rose from 420 in 2022 to 610 in 2026, with the steepest growth in 2024."
   Include axis meaning and units when they matter.
4. **Don't repeat the caption.** If the caption says "Exhibit 2: Market share
   by region", the alt adds the data, not the title again.
5. **Text in images: reproduce it.** A slide screenshot or a scanned quote
   needs its words in the alt text.
6. **Logos:** the organisation's name ("Indian School of Business logo" → just
   "Indian School of Business"). If the logo repeats on every page as
   decoration, make it an artifact instead.
7. **Decorative means no information.** Dividers, background textures,
   ornamental borders, stock imagery that only sets a mood → artifact. When
   in doubt, it's informative.
8. **People in photos:** describe what's relevant to the document (role,
   action), not appearance. Name someone only if the document does.
9. **Equations (Formula):** write them in words or linear notation:
   "x equals negative b plus or minus the square root of b squared minus
   4 a c, all over 2 a".
10. **Match the document's language.** Alt text for a Hindi document is in
    Hindi.
11. **Never invent data.** If a chart's values aren't readable, describe the
    trend and say exact figures are in the source; flag it to the user.

## Weak → strong

| Weak | Strong |
|---|---|
| image1.png | Bar chart: 68% of respondents preferred blended learning, 22% online only, 10% in person. |
| Graph | Revenue grew each quarter of FY26, from ₹12 cr in Q1 to ₹19 cr in Q4. |
| Photo of people | Students presenting a case analysis to a faculty panel. |
| Exhibit 4 | Exhibit 4: organisation chart — the CEO oversees three divisions (Retail, Wholesale, Exports), each led by a vice president. |

## Show your work

In the final report, list every alt text you wrote with its page number so the
author can approve or correct it. Alt text is a judgment call; the author
knows the intent better than anyone.
