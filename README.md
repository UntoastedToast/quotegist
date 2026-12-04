# quotegist

<!-- markdownlint-disable MD033 -- <ins> and <details> are meant for GitHub -->

An agent skill that turns a text in [Zotero](https://www.zotero.org), or a PDF, into an excerpt you can cite from, and files it in [Trilium Notes](https://github.com/TriliumNext/Trilium).

This is part of a short excerpt. The quotes are checked against the article, an open-access paper from media and
surveillance studies.

> ## Mann and Ferenbok (2013): New Media and the Power Politics of Sousveillance in a Surveillance-Dominated World
>
> Mann, Steve, and Joseph Ferenbok. 2013. “New Media and the Power Politics of Sousveillance in a
> Surveillance-Dominated World.” *Surveillance & Society* 11 (1/2): 18–34. <https://doi.org/10.24908/ss.v11i1/2.4456>.
>
> **Thesis.** Watching from below is becoming a political force: “We argue that the time for sousveillance as a social
> tool for political action is reaching a critical mass” (Mann and Ferenbok 2013, 18) <ins>PDF</ins>
>
> **Key point: who holds the gaze.** “With surveillance, the subject of the gaze is at a disadvantage and is often
> unaware of when (s)he is being watched, and thus the distribution of power is asymmetric” (Mann and Ferenbok 2013,
> 19) <ins>PDF</ins>

The note is written in the language you ask in, quotes stay in the original. `18` and `19` are the numbers printed on
the pages, and in a real note `PDF` opens that passage in Zotero.

## Install

For Claude Code:

```sh
claude plugin marketplace add UntoastedToast/quotegist
claude plugin install quotegist@quotegist
```

Update with `claude plugin update quotegist@quotegist`, or enable auto-update under `/plugin` → Marketplaces.

<details>
<summary>Codex and OpenCode (untested)</summary>

```sh
# Codex
codex plugin marketplace add UntoastedToast/quotegist
codex plugin add quotegist@quotegist
codex plugin marketplace upgrade quotegist     # update

# OpenCode
pnpm dlx skills add UntoastedToast/quotegist -g -a opencode --skill quotegist
pnpm dlx skills update                         # update
```

</details>

## Use

```text
Summarize the Mann and Ferenbok article for session 05
Detailed excerpt of 10.1234/xyz, file it under my seminar note
Summarize the Mann and Ferenbok article with highlights in Zotero
```

You get the short excerpt by default: thesis, key points, method, an AI assessment and one sentence. Ask for a
detailed one to go through the text section by section.

## What happens

1. **Zotero** provides the metadata, the Chicago author-date reference (18th edition) and the PDF. If the PDF is not on
   your computer yet, you are asked to open it in Zotero, and the run continues. Nothing is written to Zotero unless you
   ask, for example for highlights: the sentences with the checked quotes are then marked in the PDF in purple, with the tag `quotegist`.
2. **Every verbatim quote is checked** against the text of the PDF. Citations carry the printed page number. Only where
   a page shows none do they say `PDF p. n`.
3. **Trilium Notes** receives the note under the parent you name. Without a name, the skill looks for a matching course or
   session note and asks if that is unclear. Your own notes are never changed.

The only sources are your library and your files. The skill does not search the web for a paper.

## Requirements

| | |
| --- | --- |
| Zotero | local API enabled (Settings → Advanced → allow other applications to communicate with Zotero); tested with Zotero 10 |
| zotero-cli | `uv tool install 'zotero-mcp-server[pdf]'` |
| Citation style | `chicago-author-date` installed in Zotero |
| Trilium Notes | desktop app, ETAPI token in `~/.config/trilium-etapi-token` (mode 600) |

Another token file or address: `TRILIUM_ETAPI_TOKEN_FILE`, `TRILIUM_ETAPI_URL` (default
`http://127.0.0.1:37840/etapi`).

## Limits

- The finished note is not compared with the checked quotes a second time. Follow the link before you cite.
- Pages without a text layer, such as scans or plates, are never quoted verbatim.
- If Trilium Notes cannot be reached, you get a Markdown file instead.
- The scripts talk only to Zotero and Trilium Notes on your computer (or the address you set). The text of the paper is
  processed by the language model of your agent.

## Development

In a clone of the repository:

```sh
# setup check, read-only; lines start with ok or MISSING
python3 -I skills/quotegist/scripts/check_setup.py

# tests
"$(dirname "$(readlink -f "$(command -v zotero-cli)")")/python" -I -B tests/run.py
```

Notes in Trilium Notes get the labels `zoteroKey`, `citekey`, `excerpt` and `pagesChecked`.

## License

[MIT](LICENSE). The article quoted in the example above keeps its own license (Creative Commons BY-NC-ND).
