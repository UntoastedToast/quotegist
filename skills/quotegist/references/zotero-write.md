# Writing to Zotero

Only when the user explicitly asked for a note, tags or highlights in Zotero, or said yes to the offer of highlights.
Every write needs a key that Zotero grants in a dialog, so prepare everything first and send all writes in one shell
call. For a group item, put `ZOTERO_LIBRARY_TYPE=group ZOTERO_LIBRARY_ID=ID` before every `zotero-cli` call below.

1. Prepare the inputs in WORK: the note as Markdown (zotero:// links work) and the tag names.
2. Highlights, only for quotes checked against the PDF from Zotero: never after the full-text or abstract fallback, and
   never for a PDF without Zotero.
   - Run the command of SKILL.md section 5 again with `--highlights WORK/highlights.jsonl` added. It must exit 0. If it
     does not, fix the quotes as that section says, and the excerpt and the Trilium note with them.
   - The file has one highlight per sentence the quotes touch: each part of a quote, split at `[…]` and at page
     breaks, is widened to its sentence, and overlapping ones become one. Each is in the PDF's own wording, purple,
     tagged `quotegist`, and has no comment: zotero-cli recognises a highlight it already wrote by its page and the
     start of its comment, or of its text without one. So running the same quotes again adds no duplicates. Different
     quotes can still add an overlapping highlight, or be skipped if their text starts like an existing one. Do not
     add comments.
   - Quotes under four words get no highlight.
   - Each `not highlighted` line on stderr names a place that is left out and why. Tell the user.
   - If the file is empty, tell the user and stop here for highlights.
   - Check without a key:
     `zotero-cli --json annotations batch --attachment-key ATTKEY --file WORK/highlights.jsonl --dry-run --on-existing skip`.
     Result `index` n belongs to line n of the file.
   - A result fails if it is not `ok`, if its `page_found` differs from its `page`, or if the letters and digits of its
     `matched_text` differ from those of its line's `text` (ignoring case, spaces and punctuation). Results marked
     `skipped` are already in Zotero and pass. Rewrite `highlights.jsonl` once so that it keeps only the passing lines
     (deleting one by one shifts the line numbers), and tell the user which quotes failed. If every result is `skipped`,
     there is nothing to write: open no dialog for highlights.
3. Warn the user before you start: a Zotero dialog is about to appear, and they have 5 minutes to switch to Zotero and
   answer it. "Allow" covers exactly one write: one note, one tag change, or up to 50 new highlights. "Always Allow" is
   needed for more, and that grant stays in Zotero until they remove it there.
4. Run everything in one call. Leave out the lines you do not need:

```sh
(
  umask 077; tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
  zotero-mcp authorize-local --print --no-save --timeout 300 > "$tmp" || exit
  export $(grep -E '^ZOTERO_[A-Z_]+=' "$tmp")
  zotero-cli --json notes create --item-key KEY --title "TITLE" --text - < WORK/zotero-note.md
  zotero-cli --json edit KEY --add-tags "TAG"
  zotero-cli --json annotations batch --attachment-key ATTKEY --file WORK/highlights.jsonl --on-existing skip
)
```

The file holds the key: never print, read or copy it. The subshell deletes it on exit. Exit 3 means the user denied
and nothing changed. Exit 4 means Zotero is rate-limiting dialogs, so wait a minute. Report each write's result, for
highlights how many were written and how many were already there. If "Allow" was chosen, only the first write went
through: ask before running the rest. With more than 50 new highlights that means only the first 50. After a new grant,
the same batch command writes the rest and skips those already there.
