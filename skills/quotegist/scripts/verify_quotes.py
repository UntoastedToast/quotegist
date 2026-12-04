"""Check quotes against the page text of fetch_text.py; build page citation and Zotero link."""

import argparse
import bisect
import itertools
import json
import re
import sys
import unicodedata

BRACKET = re.compile(r"\[([^\[\]]*)\]")
OMISSION = re.compile(r"\[\s*(?:…|\.\.\.)?\s*\]")
DASH = "[-‐‒–—−]"
# Placeholders for marks that change a number; NFKC removes circled digits from any input.
MARKS = (
    (rf"(?<=\d)\s*{DASH}\s*(?=\d)", "③"),  # range
    (r"(?<=\d)\.(?=\d)", "①"),  # point
    (r"(?<=\d),(?=\d)", "⑤"),  # comma
    (r"(?<=\d):(?=\d)", "⑥"),  # time, ratio
    (r"(?<=\d)/(?=\d)", "⑦"),  # fraction
    (r"(?<=\d)['’](?=\d)", "⑧"),  # thousands; PDFs mix both apostrophes
    (r"(?<!\w)\.(?=\d)", "①"),  # decimal without a leading digit
    (r"(?<!\w),(?=\d)", "⑤"),
    (r"(?<=\d) (?=\d{3}(?!\d))", "④"),  # spaced thousands
    (rf"(?<!\w){DASH}(?=[\d①⑤])", "②"),  # minus sign
    # Any other gap between two numbers, so "5, 10" is never "510". NFKC removes fullwidth input.
    (r"(?<=\d)[^\w\xad\0①②③④⑤⑥⑦⑧]+(?=\d)", "ｘ"),
)
# Stands for a hyphen inside a word: no word boundary there, not even between letter and digit.
JOIN = "\0"
# Highlights: shorter quotes are single terms and only clutter; Zotero's purple and the tag mark this skill's.
MIN_WORDS = 4
COLOR = "#a28ae5"
TAG = "quotegist"


def squash(texts):
    """Letters and digits of all texts in one string: (string, start of each text, word bounds)."""
    chars, starts, bounds = [], [], {0}
    gap = joined = False
    texts = list(texts)
    for text, following in zip(texts, [*texts[1:], ""], strict=True):
        starts.append(len(chars))
        text = unicodedata.normalize("NFKC", text).replace(JOIN, " ").rstrip() + "\n"
        # A range may go on overleaf: "5-" here, "10" there.
        if following.lstrip()[:1].isdigit():
            text = re.sub(rf"(?<=\d)\s*{DASH}\s*\Z", "③" + JOIN, text)
        for pattern, mark in MARKS:
            text = re.sub(pattern, mark, text)
        # Soft hyphens and hyphens inside a word or at a line end do not end a word.
        text = re.sub(r"\xad\s*|(?<=\w)[-‐](?:\s*\n\s*|(?=\w))", JOIN, text)
        for char in text:
            for c in char.casefold():
                if c == JOIN:
                    joined = True
                    continue
                if not c.isalnum():
                    gap = True
                    continue
                # A letter next to a digit counts as a bound: footnote numbers stick to words.
                if chars and not joined and (gap or c.isdigit() != chars[-1].isdigit()):
                    bounds.add(len(chars))
                chars.append(c)
                gap = joined = False
    if not joined:
        bounds.add(len(chars))
    return "".join(chars), starts, bounds


def norm(s: str) -> str:
    return squash([s])[0]


def bare(text):
    """The text outside all square brackets, nested ones included."""
    while (shorter := BRACKET.sub(" ", text)) != text:
        text = shorter
    return text


def resolve(part):
    """A quote part without omissions: every bracket except [sic], [!], [?] must be in the source."""

    def editorial(match):
        before, after = part[: match.start()], part[match.end() :]
        # [d]ie is part of the word, even if the letters happen to spell "sic".
        touching = any(c.isalnum() for c in before[-1:] + after[:1])
        return match[1] if touching or norm(match[1]) not in ("", "sic") else ""

    return BRACKET.sub(editorial, part)


def segments(quote):
    """The parts of the quote between marked omissions, normalised."""
    if not norm(bare(quote)):
        return []
    return [n for part in OMISSION.split(quote) if (n := norm(resolve(part)))]


def seek(text, bounds, needle, lo, hi, backwards=False):
    """First (or last) position of the needle as whole words inside text[lo:hi], else -1."""
    while True:
        at = (text.rfind if backwards else text.find)(needle, lo, hi)
        if at < 0 or (at in bounds and at + len(needle) in bounds):
            return at
        if backwards:
            hi = at + len(needle) - 1
        else:
            lo = at + 1


def span(text, bounds, parts, lo, hi):
    """[(start, end)] of each segment in order inside text[lo:hi], as tight as the last end allows."""
    end = lo
    for part in parts:
        at = seek(text, bounds, part, end, hi)
        if at < 0:
            return None
        end = at + len(part)
    places = []
    for part in reversed(parts):
        end = seek(text, bounds, part, lo, end, backwards=True)
        places.append((end, end + len(part)))
    return places[::-1]


def occurrences(pages, squashed, quote):
    """PDF indexes of every place of the quote: single pages first, then page breaks."""
    parts = segments(quote)
    if not parts:
        return
    text, starts, bounds = squashed
    ends = [*starts[1:], len(text)]
    for k, page in enumerate(pages):
        if span(text, bounds, parts, starts[k], ends[k]):
            yield [page["index"]]
    # shortcut: running headers, footnotes and footnote marks stay in the text, so a quote running
    # across them is not found; strip them by layout in fetch_text if that rejects too many.
    for k in range(len(pages) - 1):
        first, second = pages[k]["index"], pages[k + 1]["index"]
        if second != first + 1:
            continue
        # A page can be missing from the PDF: "650–652" is no page break.
        printed = (pages[k]["printed"], pages[k + 1]["printed"])
        if all(p and p.isdigit() for p in printed) and int(printed[1]) != int(printed[0]) + 1:
            continue
        hit = span(text, bounds, parts, starts[k], ends[k + 1])
        if hit and hit[0][0] < ends[k] < hit[-1][1]:
            yield [first, second]


def citation(pages, hit):
    """Printed page or range; if any page of it lacks a printed number, the PDF pages."""
    printed = {p["index"]: p["printed"] for p in pages}
    numbers = [printed[i] for i in hit]
    if all(numbers):
        return "–".join(numbers)
    return "PDF p. " + "–".join(str(i) for i in hit)


def check(pages: list[dict], quotes: list[dict], attachment: str | None, library: str) -> list[dict]:
    prefix = "library" if library == "users/0" else library
    squashed = squash(p["text"] for p in pages)
    results = []
    for item in quotes:
        claim = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", "–", item["page"].strip())
        hits = list(occurrences(pages, squashed, item["quote"]))
        cites = list(dict.fromkeys(citation(pages, h) for h in hits))
        # Of several places the claimed one wins. If none is claimed, picking one would be a guess.
        fallback = hits[0] if len(cites) == 1 else []
        hit = next((h for h in hits if citation(pages, h) == claim), fallback)
        cite = citation(pages, hit) if hit else None
        url = f"zotero://open-pdf/{prefix}/items/{attachment}"
        link = f"{url}?page={hit[0]}" if hit and attachment else None
        result = {
            "quote": item["quote"],
            "found": bool(hits),
            "pdf_index": hit,
            "cite_page": cite,
            "claimed_ok": cite == claim,
            "link": link,
        }
        if hits and not hit:
            result["candidates"] = cites
        results.append(result)
    return results


def raw(text, lo, hi):
    """The stretch of a page's text whose squashed form is squash([text])[0][lo:hi]."""
    # The squashed length of a prefix never shrinks as the prefix grows, so bisect works.
    prefixes = range(len(text) + 1)
    start = bisect.bisect_right(prefixes, lo, key=lambda i: len(norm(text[:i]))) - 1
    end = bisect.bisect_left(prefixes, hi, key=lambda i: len(norm(text[:i])))
    return text[start:end]


def places(pages, squashed, results):
    """(start, end, page row) in the squashed text of every part to highlight, one per page."""
    text, starts, bounds = squashed
    ends = [*starts[1:], len(text)]
    rows = {p["index"]: k for k, p in enumerate(pages)}
    for result in results:
        hit, quote = result["pdf_index"], result["quote"]
        if not hit or len(bare(quote).split()) < MIN_WORDS:
            continue
        first, last = rows[hit[0]], rows[hit[-1]]
        found = span(text, bounds, segments(quote), starts[first], ends[last])
        for (a, b), k in itertools.product(found, range(first, last + 1)):
            lo, hi = max(a, starts[k]), min(b, ends[k])
            if lo < hi:
                yield lo, hi, k


def highlights(pages: list[dict], results: list[dict]) -> tuple[list[dict], list[str]]:
    """Lines for `zotero-cli annotations batch` in the PDF's own wording, and the parts left out."""
    squashed = squash(p["text"] for p in pages)
    text, starts, _ = squashed
    ends = [*starts[1:], len(text)]
    lines, left_out, covered = [], [], 0
    for lo, hi, k in sorted(places(pages, squashed, results), key=lambda p: (p[0], -p[1])):
        if hi <= covered:
            continue
        covered = hi
        words = raw(pages[k]["text"], lo - starts[k], hi - starts[k])
        words = " ".join(re.sub(r"\xad\s*|(?<=\w)[-‐]\s*\n\s*(?=\w)", "", words).split())
        # zotero-cli takes the first match on the page.
        if text.find(text[lo:hi], starts[k], ends[k]) != lo:
            left_out.append(f"PDF p. {pages[k]['index']}: {words}")
            continue
        lines.append({"page": pages[k]["index"], "text": words, "color": COLOR, "tags": [TAG]})
    return lines, left_out


def load(text_json, quotes_json):
    """(pages, quotes) from the two files; a wrong shape raises KeyError, TypeError, ValueError."""
    values = []
    for path in (text_json, quotes_json):
        with open(path, encoding="utf-8") as f:
            values.append(json.load(f))
    pages, quotes = values[0]["pages"], values[1]
    for p in pages:
        if not (
            isinstance(p["index"], int)
            and isinstance(p["text"], str)
            and isinstance(p["printed"], str | None)
        ):
            raise TypeError("page with wrong types")
    if not isinstance(quotes, list) or not all(
        isinstance(q["quote"], str) and isinstance(q["page"], str) for q in quotes
    ):
        raise TypeError('quotes must be [{"quote": str, "page": str}]')
    return pages, quotes


def matching(pattern):
    def convert(value):
        if not re.fullmatch(pattern, value):
            raise argparse.ArgumentTypeError(f"expected {pattern}, got {value!r}")
        return value

    return convert


def write_highlights(path, pages, results):
    lines, left_out = highlights(pages, results)
    with open(path, "w", encoding="utf-8", errors="backslashreplace") as f:
        f.writelines(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
    for part in left_out:
        print(f"not highlighted, same words earlier on the page: {part}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text_json", help="output of fetch_text.py")
    parser.add_argument("quotes_json", help='[{"quote": str, "page": str}]')
    parser.add_argument("--attachment", type=matching(r"[A-Z0-9]{8}"), help="omit: no links")
    parser.add_argument("--library", default="users/0", type=matching(r"users/0|groups/[0-9]+"))
    parser.add_argument("--highlights", help="write JSON Lines for zotero-cli annotations batch")
    args = parser.parse_args(argv)
    if args.highlights and not args.attachment:
        parser.error("--highlights needs --attachment")
    try:
        pages, quotes = load(args.text_json, args.quotes_json)
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"unusable input: {e}", file=sys.stderr)
        return 2
    results = check(pages, quotes, args.attachment, args.library)
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    json.dump(results, sys.stdout, ensure_ascii=False)
    print()
    ok = all(r["claimed_ok"] for r in results)
    # Only a run that passes plans highlights, and a failed one empties an older plan.
    if args.highlights:
        write_highlights(args.highlights, pages, results if ok else [])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
