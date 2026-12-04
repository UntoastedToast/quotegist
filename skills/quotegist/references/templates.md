# Templates

Both modes start with the same header and follow the citation rules in SKILL.md. The templates are in English: write
headings and labels in the language of the request. `{…}` marks a slot to fill. Every slot is required unless it says
otherwise.

Markdown notes: write a literal asterisk as `\*`, or Markdown turns the text between two asterisks into italics. Use no
HTML and no images: Trilium shows HTML as text and does not render images.

## Header

```markdown
# {Surname (Year): Short title}

- **Reference:** {bib_markdown from zotero_ref.py}
- **Zotero:** [Open item](zotero://select/library/items/{ITEMKEY}) · Citekey: `{citekey}`
- **Mode:** {Short | Detailed} · **Source:** {source stage}
```

The `#` title line is for the chat and the Markdown fallback file. Keep the three header lines as a list: as plain
lines, Markdown joins them into one paragraph.

- Group items link to `zotero://select/groups/{ID}/items/{ITEMKEY}`.
- If `citekey` is null, drop `· Citekey: …`.
- PDF without Zotero: replace the Zotero line with `**File:** {file name}` and append `(unchecked, from the PDF)` to the
  reference.

Source stage, one of:

| Source stage | When |
| --- | --- |
| `PDF, printed pages checked` | `pagesChecked=yes` |
| `PDF, some or all pages by PDF count` | `pagesChecked=pdf-pages` |
| `Zotero full text, no page numbers` | full-text fallback |
| `Abstract only, no quotes` | abstract fallback |

If pages had no text layer, append `; PDF p. {n–m} image only, not quoted`.

## Short

```markdown
{header}

## Thesis

{1–3 sentences: the text's central claim, with its core quote, citation and link.}

## Key points

- **{point in a few words}:** {one or two sentences with the specifics and at least one embedded quote, citation, link}
{usually 3–7 points, one per step of the argument, in the order of the text; fewer is fine, never pad; if more seem
needed, merge related points and leave details to the detailed excerpt; a paraphrase alongside is fine, but every
point has a quote}

## Method and material

{1–3 sentences: what the text examines and how, e.g. cases, data, sources, period, theory.}

## Assessment (AI)

{Your own judgement, 2–4 sentences: contribution, limits, where it connects to the course or the user's topic.}

## In one sentence

{one sentence}
```

The offer of the detailed excerpt belongs in the chat answer after the excerpt, not in the note:
`Shall I add the detailed excerpt?`

In both modes, after quotes checked against a PDF from Zotero, unless highlights were already asked for, also offer:
`Shall I highlight the checked quotes in the PDF in Zotero?`

## Detailed

```markdown
{header}

## Overview

{3–6 sentences: question, thesis with its core quote, line of argument, result.}

## {Section title of the original} (pp. {first–last})

- **{point}:** {specifics, embedded quote, citation, link}
{one heading per section of the original, in its order and with its title; cover every central claim; skip
references, acknowledgements and author notes; with PDF pages write (PDF p. {n–m})}

## Key terms

- **{term}:** “{the author's definition, verbatim}” ({author} {year}, {page}) [PDF]({link})

## Assessment (AI)

{Your own judgement: contribution, limits, how convincing the evidence is.}

## Open questions and connections

- {questions the text leaves open; where it connects to the course or the user's writing; from the text and this
  conversation only, no literature research}
```

## Example (short, synthetic paper)

The paper, its keys and all quotes are invented. The entry follows Zotero's Chicago style for a book chapter, which
leaves out the page range. Item `ABCD2345`, PDF attachment `EFGH6789`, printed pages 41–56 on PDF pages 1–16.

```markdown
# Doe (2020): Room for Participation

- **Reference:** Doe, Jane. 2020. “Room for Participation: Sharing Power in the City Museum.” In *Museums and Their Publics*, edited by John Roe. Sample Press.
- **Zotero:** [Open item](zotero://select/library/items/ABCD2345) · Citekey: `Doe2020_ABCD2345`
- **Mode:** Short · **Source:** PDF, printed pages checked

## Thesis

Participation in the city museum remains a gesture as long as the house gives up no decisions: “participation begins
where the museum lets go of decisions” (Doe 2020, 43) [PDF](zotero://open-pdf/library/items/EFGH6789?page=3).

## Key points

- **Participation without consequences:** Only three of twelve museums let visitors co-decide on content. Elsewhere it
  stayed with comment walls and surveys whose results “vanished into the archive without effect” (Doe 2020, 45)
  [PDF](zotero://open-pdf/library/items/EFGH6789?page=5).
- **Fear of losing control:** Curators justify their reluctance with quality standards. Doe reads this as a question
  of power: “whoever sets the standards also decides who may have a say” (Doe 2020, 47–48)
  [PDF](zotero://open-pdf/library/items/EFGH6789?page=7).
- **Time as the price:** Projects with real co-determination took 14 instead of 6 months on average. Doe does not
  count this as a flaw, since “[s]low procedures are the price of taking people seriously” (Doe 2020, 50)
  [PDF](zotero://open-pdf/library/items/EFGH6789?page=10).
- **Education departments as the place:** The three museums with co-determination had placed the projects in education,
  not in the collection (cf. Doe 2020, 52–53). There “the door to the public […] was open anyway” (Doe 2020, 53)
  [PDF](zotero://open-pdf/library/items/EFGH6789?page=13).

## Method and material

Comparative case study of twelve city museums (2016–2019) with 38 guided interviews and the project files. The frame is
a ladder model that ranks participation by how much decision-making is handed over.

## Assessment (AI)

The chapter offers a clear measure of participation, the handing over of decisions, and backs it with numbers. Visitors
appear only in project files, not in interviews, so the museums' view prevails. Worth discussing: whether slowness is
only a price, or also an excuse.

## In one sentence

Doe shows with twelve city museums that participation only counts once the museum hands over decisions, and that this
rarely happens.
```

The matching `quotes.json` for this example:

```json
[
  {"quote": "participation begins where the museum lets go of decisions", "page": "43"},
  {"quote": "vanished into the archive without effect", "page": "45"},
  {"quote": "whoever sets the standards also decides who may have a say", "page": "47–48"},
  {"quote": "[s]low procedures are the price of taking people seriously", "page": "50"},
  {"quote": "the door to the public […] was open anyway", "page": "53"}
]
```

Then file it with the labels `zoteroKey=ABCD2345`, `citekey=Doe2020_ABCD2345`, `excerpt=short` and
`pagesChecked=yes`.
