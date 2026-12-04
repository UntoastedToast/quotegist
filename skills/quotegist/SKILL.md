---
name: quotegist
description: Use when the user wants a scholarly text (paper, journal article, book chapter, thesis, report) summarized or excerpted for studying, a seminar session or citing in their own writing, in any wording or language, e.g. summarize, excerpt, what is this about, main argument, reading for the session, reading notes, or when given a DOI, a Zotero item key or a paper PDF to summarize, or when a Trilium Notes entry about a paper is wanted. Not for /focus or FOCUS summaries, code, diffs, emails, chats, news articles, reviewing the user's own manuscript, multi-source literature research, or Zotero tasks without a summary.
---

# quotegist

## Overview

Turn a scholarly text from Zotero, or a PDF, into an excerpt the user can cite from. It has verbatim quotes with
checked page numbers, the Chicago author-date reference from Zotero, and a note in Trilium.

There are two modes. Both use the same header and the same citation rules (`references/templates.md`):

- **Short** is the default for every request that does not ask for more, a plain "summarize" included. It has a
  thesis, key points, method, an AI assessment and one sentence. The user wants to know before a session what the text
  is about and what it claims, not a second copy of the text. Key points are the steps of the argument a discussion
  needs, usually 3 to 7. Count them by the argument, not by pages or sections: a 40-page review rarely makes more
  central claims than a 5-page essay. Never pad a short text; in a long one, merge related points and leave the rest to
  the detailed excerpt.
- **Detailed** is for requests that ask for it in any language (detailed, section by section), and for a yes to the offer at the end of a short excerpt. It follows the sections of the original.

How to read and write, in both modes:

- Go through the text section by section and miss no central claim. The short mode selects from that reading.
- Keep the specifics: numbers, sample sizes, cases, names, dates and the author's own terms.
- Let quotes carry the point. Embed them in your sentence instead of restating them next to it.
- Leave out filler and meta talk ("In this text the author argues …", "In what follows …", closing remarks).

Use only Zotero and the user's own files as sources. Do not search the web or download the paper from a publisher,
doi.org, Unpaywall or anywhere else, even when the PDF is missing. The user decides how a file gets into Zotero, and a
copy from elsewhere may not be the edition they cite.

## Setup

Shell variables do not survive between tool calls in most agents. Work these out once per run and write the literal
values into every later command:

- `SKILL_DIR`: the folder that holds this SKILL.md.
- `PY`: the Python next to zotero-cli, which has PyMuPDF:
  `echo "$(dirname "$(readlink -f "$(command -v zotero-cli)")")/python"`
- `WORK`: a fresh `mktemp -d` for this run. Never reuse a directory from another run: parallel runs would overwrite
  each other's files.

Call the scripts as `PY -I SKILL_DIR/scripts/NAME.py …`. If a script or zotero-cli fails and the reason is unclear, run
`python3 -I SKILL_DIR/scripts/check_setup.py` first. Each line reads `ok` or `MISSING` with a hint (Zotero local API,
citation style, PyMuPDF, Trilium token).

## 1. Find the item

- If an item was already named in this conversation, that is the one meant. Zotero's selection in its window cannot be
  read.
- An item key (8 characters, e.g. `ABCD2345`): use it.
- A DOI: a plain search finds nothing, so use the advanced search (`x` is a placeholder query):
  `zotero-cli --json search --mode advanced --conditions '[{"field":"DOI","operation":"is","value":"10.1234/xyz"}]' x`
- Otherwise: `zotero-cli --json search "Surname keyword"`. Items in group libraries need `--all-libraries`.
- If there are several hits, ask which one. If nothing is found, say so and ask. Never add an item to Zotero.
- If the user gives a PDF file, search Zotero for its title. If it is not in Zotero, follow "PDF without Zotero" in
  `references/fallbacks.md`.

`zotero-cli --json get metadata KEY` gives `data.library` and `data.data` with `itemType`, `title`, `shortTitle`,
`pages` and `collections`. `data.library.type` `user` means `--library users/0` for the scripts, and `group` means
`groups/ID` with ID = `data.library.id`. For zotero-cli calls on a group item, prefix them with
`ZOTERO_LIBRARY_TYPE=group ZOTERO_LIBRARY_ID=ID`. For a whole book (`itemType: book`) without a named chapter, ask
which chapters.

If Zotero cannot be reached, say so. Go on only if the user gives a PDF file.

## 2. Get the PDF

`zotero-cli --json path KEY` returns Markdown in `data.text`. Each attachment has a heading ``## `ATTKEY` (type)`` and
a line ``- Local path: `…` ``. If the line ends in `(missing on disk)`, Zotero knows the file but it is not on this
computer. With several PDFs, take the one for the requested text, and ask if that is unclear.

If the file is missing:

1. Write one message that lists every missing paper of this request (author, year, title). Ask the user to
   double-click the attachment in Zotero: opening it makes Zotero download the file.
2. Select the item for them with `xdg-open "zotero://select/library/items/KEY"` (macOS: `open`; group:
   `zotero://select/groups/ID/items/KEY`). `zotero-cli open` does not help: it never downloads and fails without the
   file.
3. In the same turn, run the command from section 3 (Read) with `--wait 180` added, with a tool timeout of at least 200
   seconds (Claude Code: Bash timeout 200000, or run it in the background). The script waits
   until the file is there and has stopped growing. With several missing files, run one such call per file.
4. Exit 3 means the file is still missing or still growing. Stop and tell the user. When they say it is done,
   run the same command with `--wait 180` again.

While the user may still fetch the PDF, do not switch to another source.

The PDF cannot come if the attachment is a `linked_file` (`zotero-cli --json get metadata ATTKEY` → `linkMode`) with a
path from another computer, if it is a group attachment without a file, or if the user declines. Then ask before you
use the Zotero full text or the abstract instead, and follow `references/fallbacks.md`.

## 3. Read

`PY -I SKILL_DIR/scripts/fetch_text.py "LOCAL_PATH" --zotero-pages "41–56" --out WORK`

Pass `--zotero-pages` with the item's `pages` field when it has one. It prints `page_count`, `offset`, `conflict` and
`no_text_pages`, and writes two files into `WORK`: `text.txt` with a marker `=== PDF n | printed x` before each page,
which you read in parts, and `text.json` for the check in step 5.

- The citation carries the number printed on the page. If a page you want to cite has `printed: null`, look at its
  page image (`references/fallbacks.md`; the extracted text also holds footnote marks, years and download stamps). If the
  image shows a page number in the header or footer, and it lies between the printed numbers of the pages around it,
  enter it as that page's `printed` in `text.json` and tell the user. Otherwise cite `PDF p. n`, with n = `index`. Never
  work out a number from the Zotero page range, from neighbouring pages or by counting: pages can be missing from a PDF.
- If `conflict` is set, the page headers and Zotero's page range disagree, and every `printed` is null. Tell the user,
  and proceed as above.
- Books: `zotero-cli outline KEY` lists the chapters. Its `(p. N)` values are PDF indexes, so pass them as
  `--first N --last M` and read only the requested chapters.
- `no_text_pages` are pages without a text layer, such as scans or image pages. Never quote from them; paraphrase as
  `(cf. Doe 2020, PDF p. n)`. How to look at them: `references/fallbacks.md`.

## 4. Write

Get the reference first:

`PY -I SKILL_DIR/scripts/zotero_ref.py KEY --locale en-US > WORK/ref.json`

Use `--locale de-DE` for German requests and `en-US` otherwise. Add `--library groups/ID` for group items. The output
has `bib_markdown` (the entry in Chicago Manual of Style 18th edition, author-date, rendered by Zotero), `author`,
`year` and `citekey`. Exit 2 means Zotero could not build a reference for this item, usually because of missing
metadata. Tell the user which item it is.

Then fill the template for the mode from `references/templates.md`. These rules hold in both modes:

- The reference line is `bib_markdown`, verbatim. Never compose or restyle a reference: the user cites with exactly this
  entry.
- An in-text citation is `(author year, page)`, with `author` and `year` verbatim from `zotero_ref.py`:
  `(Doe 2020, 120)`, `(Doe et al. 2020, 120–121)`, `(Doe n.d., PDF p. 3)`. Ranges use an en dash.
- A quote is verbatim, in the original language and in quotation marks. The citation follows it, then the link:
  `“…” (Doe 2020, 120) [PDF](zotero://open-pdf/library/items/ATTKEY?page=2)`. The link stays outside the parentheses.
- Words the author quotes from someone else are marked: `(Rancière, quoted in Doe 2020, 120)`, with the words for "quoted in" in the note's language.
  Quotation marks inside a quote become single ones (‘…’).
- Quotation marks are only for checked quotes, single terms included. Verify them or drop the marks. Work titles are
  the exception.
- A paraphrase has no quotation marks and `cf.` (or its equivalent in the note's language) in the citation:
  `(cf. Doe 2020, 120)`.
- A translation only comes in addition to the original quote and is marked `[AI transl.]` (in the note's language).
- The page is the printed page. If it cannot be determined, write `PDF p. n`. Never estimate a page.
- Your own judgement goes only into the block `Assessment (AI)`.
- Answer in the language of the request. Quotes stay in the original language.
- Inside a quote, use `[…]` for omissions, `[sic]`, and changed letters that touch the word, as in `[d]ie`. Add nothing
  else in square brackets: the check looks for any other bracketed text in the PDF and rejects the quote. Notes such as
  `emphasis in original` go after the citation, outside the quote.

## 5. Verify every quote

Write every quote of the excerpt to `WORK/quotes.json` as `[{"quote": "…", "page": "120"}]`. `page` is the page you
cited: `"120"`, `"120–121"` or `"PDF p. 3"`. Copy each quote exactly as it stands in the note, `[…]`
included (one exception below: skipped footnote or header text). Then run:

`PY -I SKILL_DIR/scripts/verify_quotes.py WORK/text.json WORK/quotes.json --attachment ATTKEY`

Add `--library groups/ID` for group items. For each quote the output has `found`, `cite_page`, `claimed_ok` and `link`.

- Exit 0: all quotes were found on the cited pages.
- Exit 1, with JSON still printed:
  - `found: true, claimed_ok: false`: your page was wrong. Use `cite_page`. If it is null, the words stand in several
    places, listed in `candidates`: look up which passage you mean.
  - `found: false`: the wording differs from the PDF. Look up the passage in the page text and correct the quote, or
    delete it. Words that were not found never stay in quotation marks.
- Exit 2: an input file is malformed.

Run it again until it exits 0. The note takes `cite_page` and `link` from that last run, never from your own reading.

The check splits a quote only at `[…]`, `[...]` and `[]`. Each part must be in the PDF in this order. A correct quote
can still come back as not found:

- A footnote mark glued to a word (`Teilhabe12`), a running head or footnote text sits inside it in the PDF text. Put `[…]` at
  that spot in `quotes.json`, even though the note shows no omission, so the script still checks order and pages. Look at
  the page image to confirm that only such matter was skipped.
- It contains a bracketed note or insertion, such as `[emphasis in original]` or `[not]`. Move it out of the quote.

The label `pagesChecked` gets one of these values (`references/templates.md` maps them to the source stage):
`yes` (all quotes verified, all on printed pages), `pdf-pages` (verified, one or more cited as `PDF p. n`),
`no-fulltext`, `no-abstract`.

## 6. File in Trilium

1. Run `PY -I SKILL_DIR/scripts/trilium_note.py check`. Exit 0 prints nothing. Exit 2 means Trilium is closed or the token is missing. Then
   write the excerpt to `Surname (Year) - Short title.md` in the current working directory, tell the user the path, and
   stop here. Never write into Trilium's database file. Below, `trilium_note.py` is short for
   `PY -I SKILL_DIR/scripts/trilium_note.py`.
2. Look for earlier notes on this paper:
   - `trilium_note.py search '#zoteroKey=KEY'`
   - `trilium_note.py search 'note.title *=* "Surname"'` with the first author's surname only, keeping hits whose
     title shares words with the paper's title.

   Each hit has `noteId`, `title`, `parents` (with titles) and the note's own `labels`.
   - A hit whose `labels` contain `excerpt`, spelled exactly like that in lower case, and `zoteroKey` = KEY was made by
     this skill. If its `excerpt` value is the current mode, ask whether to replace it, add a new note beside it
     (default), or cancel. Replace only after an explicit yes. In detailed mode, a `short` hit is not a duplicate: it is
     the parent from point 4.
   - Every other hit is the user's own older note, which is never changed. Ask: add a new note beside it (default) or
     cancel. Trilium's search ignores case, so a label search can also hit unrelated notes labelled `#Excerpt`. The
     exact spelling in `labels` decides.
3. Decide where the note goes:
   - into a note the user named;
   - otherwise under the course: compare the item's Zotero collection names (`zotero-cli --json get collections` maps
     the keys to names) with Trilium course notes of a similar title. If the request names a session, search the
     session's title and take the hit whose `parents` include that course.
   - If there are several candidates or none, ask, and list each candidate's title and parent. Never create course or
     session notes yourself.
4. The title is `author (year): Short title`, with `author` and `year` verbatim from `zotero_ref.py` (so
   `Doe et al. (2020): …`) and the Zotero
   `shortTitle` (or else the title up to its first colon or full stop). Append nothing to it.
   In detailed mode, if the paper already has a short note (`excerpt=short`), the detailed excerpt becomes its child,
   titled `Detailed` (in the note's language). Otherwise the detailed excerpt is the paper note itself, with the title above and
   the full header.
5. Write the excerpt without its `#` title line to `WORK/note.md`. Run `create` once without `--write` (a dry run
   that shows `parentTitle`, title and labels: check that the parent is the intended note), then again with `--write` added:

   ```sh
   PY -I SKILL_DIR/scripts/trilium_note.py create --parent PARENT_ID --title "Doe (2020): Room for Participation" \
     --markdown WORK/note.md --label "zoteroKey=KEY" --label "citekey=CITEKEY" --label "excerpt=short" \
     --label "pagesChecked=yes"
   ```

   - These four labels, with exactly these names. `excerpt` is `short` or `detailed`. `citekey` comes from
     `zotero_ref.py`. If it is null, leave the label out and say so; never build a citekey yourself.
   - The output has `noteId` and `url`. Give the user the url.
   - If `create` reports that the note may exist, never run `create` again. Tell the user to check Trilium.
   - To replace this skill's own note after a yes, run
     `trilium_note.py update --note NOTE_ID --markdown WORK/note.md --write`. It saves a revision first and refuses
     notes without their own `excerpt` label. Such a refusal is intended. It replaces only the content: if a label
     value changed (for example `pagesChecked`), tell the user to adjust it in Trilium.

End the chat answer with the excerpt, the Trilium url, after a short excerpt the offer of the detailed one, and, if the
quotes were checked against a PDF from Zotero and highlights were not already asked for, the offer of highlights (`references/templates.md`).

## 7. Back to Zotero

Write a note, tags or highlights into Zotero only when the user asks for it explicitly, or says yes to the offer of
highlights. Then read
`references/zotero-write.md` and follow it. Do not rely on a memory note or another skill for this: in other agents and
on other computers they do not exist.

## Common mistakes

Each of these happened in test runs without this skill:

| What happened | Do instead |
| --- | --- |
| Reference written by hand in a footnote style ("In: … (ed.)") | `bib_markdown` from `zotero_ref.py`, verbatim |
| Citations as "(p. 120)" | `(Doe 2020, 120)` |
| No `zotero://` links at all | select link in the header, `link` from `verify_quotes.py` after each quote |
| Quotes never checked against the PDF | `verify_quotes.py` until it exits 0 |
| Links typed by hand after a pattern; short quoted terms missing in `quotes.json` | copy `link` and `cite_page` from the last run; list every quoted term |
| Only `iconClass` planned as a label | `zoteroKey`, `citekey`, `excerpt`, `pagesChecked` |
| PDF missing: went on with the Zotero full text without asking, with page numbers read off running heads | ask the user to open the PDF and wait; full text only after a yes, and without pages |
| Searched doi.org, the publisher and Unpaywall for a copy of the paper | Zotero and the user's files only |
| "Summarize" answered with a long section-by-section summary | short template; key points follow the argument, not the sections |
| Planned to create a new session note derived from a schedule note | ask; never create course or session notes |
| Title "Doe (2020): Title – Excerpt" | `Doe (2020): Title`, nothing appended |
| Parallel runs shared one scratch directory and overwrote each other's files | a fresh `mktemp -d` per run |

## Red flags

Stop and go back to the step if you catch yourself thinking:

- "The PDF is missing, the full text will do for now."
- "The running head in the full text says 121, so that is the page."
- "I'll just get the PDF from the publisher, doi.org or Unpaywall."
- "The quote is almost right, that is close enough."
- "The session note does not exist yet, I'll create it."
- "A longer summary is more helpful than the short template."
- "The text is long, so the short excerpt needs more key points."
