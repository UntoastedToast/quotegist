# Rare cases

## Zotero full text (no PDF)

`zotero-cli --json get fulltext KEY`: quotes are possible, page numbers are not. Cite without a page: `(Doe 2020)`.
The full-text index has no page breaks, and running heads in it are not page numbers.

Check the wording only. Wrap the full text as one page and give every quote `"page": "PDF p. 1"`:

```sh
zotero-cli --json get fulltext KEY | PY -I -c 'import json,sys; t=json.load(sys.stdin)["data"]["text"]; json.dump({"pages":[{"index":1,"printed":None,"text":t}]},sys.stdout)' > WORK/text.json
PY -I SKILL_DIR/scripts/verify_quotes.py WORK/text.json WORK/quotes.json
```

Use only `found` from that run. The note cites without a page and without a link. Name the stage in the header
(`pagesChecked=no-fulltext`).

## Abstract only

`abstractNote` in the metadata: no quotes at all, only paraphrase (`pagesChecked=no-abstract`).

## PDF without Zotero

Read the file as in step 3. Take the reference from the PDF's title page or metadata
(`PY -I -c 'import pymupdf,sys; print(pymupdf.open(sys.argv[1]).metadata)' FILE`) and mark it as unchecked in the
header. Run `verify_quotes.py` without `--attachment`: there are no links. Set no `zoteroKey` or `citekey` label.

## Pages without a text layer

Look at them: `zotero-cli --json read KEY --start-page N --end-page M --format image --out WORK` writes PNG files to
open (N and M are PDF indexes, at most 10 pages per call). No script can check a quote from such a page. Paraphrase it
as `(cf. Doe 2020, PDF p. n)`, tell the user that quotes from these pages could not be checked, and offer OCR if
they need quotes from there. Pages that are only blank or plates (check the image) hold no missing text: say that in the
header instead.
