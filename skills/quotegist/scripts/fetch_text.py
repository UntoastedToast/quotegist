"""Text and printed page number per PDF page. Page numbers are never guessed."""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter

import pymupdf

# MuPDF messages would otherwise end up in the JSON on stdout.
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

MIN_TEXT = 20
POLL = 2
# Dashes, brackets and pipes around a page number, as in "– 309 –" or "[309]".
DECORATION = " -‐‑‒–—―−[]|"


def edge_lines(text):
    """The non-empty lines of a page, without the decoration around page numbers."""
    stripped = (line.strip().strip(DECORATION).strip() for line in text.splitlines())
    return [line for line in stripped if line]


def running_lines(texts):
    """Lines on most pages (journal name, download stamp): they would hide the page number."""
    counts = Counter(line for text in texts for line in set(edge_lines(text)))
    return {line for line, n in counts.items() if n >= 3 and 2 * n > len(texts)}


def candidates(text, running=frozenset()):
    """1-4 digit numbers at the start or end of the first and last two lines that are not running."""
    lines = [line for line in edge_lines(text) if line not in running]
    found = set()
    for line in lines[:2] + lines[-2:]:
        for pattern in (r"^([0-9]{1,4})(?![0-9])", r"(?<![0-9])([0-9]{1,4})$"):
            if match := re.search(pattern, line):
                found.add(int(match[1]))
    return found


def header_offset(found):
    """Offset (printed - index) backed by a clear majority of {index: candidates}, else None."""
    votes = Counter(n - index for index, numbers in found.items() for n in numbers)
    ranked = [*votes.most_common(2), (None, 0), (None, 0)]
    (offset, top), (_, second) = ranked[0], ranked[1]
    if top >= 3 and 3 * top >= len(found) and top >= 2 * second:
        return offset
    return None


def metadata_offset(zotero_pages, page_count):
    """Offset from a Zotero page range, only if the range is exactly as long as the PDF."""
    match = re.fullmatch(r"\s*([0-9]+)\s*[-–]\s*([0-9]+)\s*", zotero_pages or "")
    if match and int(match[2]) - int(match[1]) + 1 == page_count:
        return int(match[1]) - 1
    return None


def first_page(found, offset, text, zotero_pages):
    """Zotero's first page, if PDF page 1 shows it on its own line and the other pages fit the range.

    Without that second check a range of another edition would match a footnote mark such as "1".
    """
    match = re.fullmatch(r"\s*([0-9]{1,4})\s*[-–]\s*([0-9]{1,4})\s*", zotero_pages or "")
    if not match or match[1] not in edge_lines(text):
        return None
    low, high = int(match[1]), int(match[2])
    if offset is not None:
        fits = low <= 1 + offset and max(found) + offset <= high
    else:
        fits = any(low < n <= high for i, numbers in found.items() if i > 1 for n in numbers)
    return match[1] if fits else None


def neighbours_agree(index, found, offset, confirmed):
    """For a page without numbers: do the nearest numbered pages on both sides show the offset?

    At the edges only one side can vouch, and a page may be missing from the PDF right there, so
    that counts only if Zotero's page range confirms the offset.
    """
    before = next((i for i in range(index - 1, min(found) - 1, -1) if found[i]), None)
    after = next((i for i in range(index + 1, max(found) + 1) if found[i]), None)
    sides = [i for i in (before, after) if i is not None]
    return (confirmed or len(sides) == 2) and all(i + offset in found[i] for i in sides)


def fetch(pdf: str, first: int | None, last: int | None, zotero_pages: str | None) -> dict:
    """Read pages first..last (1-based, inclusive). Unreadable PDF: RuntimeError, FzErrorBase."""
    # filetype: without it a text file opens as a document.
    with pymupdf.open(pdf, filetype="pdf") as doc:
        count = doc.page_count
        if doc.needs_pass or count < 1:
            raise RuntimeError("encrypted or without pages")
        start = 1 if first is None else first
        end = count if last is None else last
        if not 1 <= start <= end <= count:
            sys.exit(f"invalid page range {start}..{end}, the PDF has {count} pages")
        # Page labels are ignored on purpose: they can be wrong.
        texts = {i: doc[i - 1].get_text() for i in range(start, end + 1)}

    running = running_lines(list(texts.values()))
    found = {i: candidates(text, running) for i, text in texts.items()}
    offset = header_offset(found)
    source = "header" if offset is not None else None
    conflict = None
    if first is None and last is None and offset is not None:
        expected = metadata_offset(zotero_pages, count)
        if expected == offset:
            source = "header+metadata"
        elif expected is not None:
            conflict = f"header offset {offset} contradicts Zotero pages {zotero_pages} ({expected})"
            offset = source = None

    no_text = [i for i, text in texts.items() if len(text.strip()) < MIN_TEXT]
    pages = []
    for i, text in texts.items():
        printed = None
        if offset is not None and i not in no_text and i + offset >= 1:
            # A page with numbers must show the right one itself.
            ok = i + offset in found[i] if found[i] else neighbours_agree(
                i, found, offset, source == "header+metadata"
            )
            printed = str(i + offset) if ok else None
        # Title pages often carry the number between other footer lines.
        if printed is None and i == 1 and not conflict:
            printed = first_page(found, offset, text, zotero_pages)
        pages.append({"index": i, "printed": printed, "text": text})
    return {
        "pdf": pdf,
        "page_count": count,
        "offset": offset,
        "offset_source": source,
        "conflict": conflict,
        "no_text_pages": no_text,
        "pages": pages,
    }


def wait_for(path: str, seconds: int) -> bool:
    """True once the file is there and its size has held still for one poll."""
    # shortcut: a download stalling for longer than POLL passes; check for %%EOF if that bites.
    deadline = time.monotonic() + seconds
    previous = 0
    while True:
        try:
            size = os.path.getsize(path) if os.path.isfile(path) else 0
        except OSError:
            size = 0
        if size and size == previous:
            return True
        # A file that showed up just before the deadline still gets its second poll.
        if time.monotonic() >= deadline and (previous or not size):
            return False
        previous = size
        time.sleep(POLL)


def write(result: dict, folder: str) -> None:
    """text.json for the scripts, text.txt with a marker before each page for reading."""
    marked = "".join(
        f"=== PDF {p['index']} | printed {p['printed']}\n{p['text']}\n" for p in result["pages"]
    )
    # backslashreplace: a lone surrogate from a broken font stays a valid JSON escape.
    for name, text in (("text.json", json.dumps(result, ensure_ascii=False, indent=1)), ("text.txt", marked)):
        with open(os.path.join(folder, name), "w", encoding="utf-8", errors="backslashreplace") as f:
            f.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("--first", type=int, help="first PDF page, 1-based")
    parser.add_argument("--last", type=int, help="last PDF page, inclusive")
    parser.add_argument("--zotero-pages", help='page range from Zotero, e.g. "119–130"')
    parser.add_argument("--out", required=True, help="folder for text.json and text.txt")
    parser.add_argument("--wait", type=int, default=0, help="seconds to wait for the file")
    args = parser.parse_args(argv)
    if not wait_for(args.pdf, args.wait):
        print(f"file missing or still changing: {args.pdf}", file=sys.stderr)
        return 3
    try:
        result = fetch(args.pdf, args.first, args.last, args.zotero_pages)
    except (OSError, RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase) as e:
        print(f"not a readable PDF: {args.pdf} ({type(e).__name__})", file=sys.stderr)
        return 2
    write(result, args.out)
    summary = ("page_count", "offset", "conflict", "no_text_pages")
    print(json.dumps({k: result[k] for k in summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
