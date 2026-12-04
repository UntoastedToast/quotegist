# Writing to Zotero

Only when the user explicitly asked for a note, tags or highlights in Zotero. Every write needs a key that Zotero
grants in a dialog, so prepare everything first and send all writes in one shell call.

1. Prepare the inputs in WORK: the note as Markdown (zotero:// links work), the tag names, and the highlights as JSON
   Lines (`{"page": PDF index, "text": "…", "comment": "…"}`). Check the highlights in a separate call without a key:
   `zotero-cli annotations batch --attachment-key ATTKEY --file WORK/highlights.jsonl --dry-run`. Fix what it cannot
   locate.
2. Warn the user before you start: a Zotero dialog is about to appear, and they have 5 minutes to switch to Zotero and
   answer it. "Allow" covers exactly one write. "Always Allow" is needed for more, and that grant stays in Zotero until
   they remove it there.
3. Run everything in one call. Leave out the lines you do not need:

```sh
(
  umask 077; tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
  zotero-mcp authorize-local --print --no-save --timeout 300 > "$tmp" || exit
  export $(grep -E '^ZOTERO_[A-Z_]+=' "$tmp")
  zotero-cli --json notes create --item-key KEY --title "TITLE" --text - < WORK/zotero-note.md
  zotero-cli --json edit KEY --add-tags "TAG"
  zotero-cli --json annotations batch --attachment-key ATTKEY --file WORK/highlights.jsonl
)
```

The file holds the key: never print, read or copy it. The subshell deletes it on exit. Exit 3 means the user denied
and nothing changed. Exit 4 means Zotero is rate-limiting dialogs, so wait a minute. Report each write's result. If
"Allow" was chosen, only the first write went through: ask before running the rest.
