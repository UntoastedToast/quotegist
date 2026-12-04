"""Chicago bibliography entry, in-text citation and citekey from the Zotero local API."""

import argparse
import html
import http.client
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "http://127.0.0.1:23119/api"
TIMEOUT = 30


def api_url(key: str, library: str, locale: str) -> str:
    query = urllib.parse.urlencode(
        {
            "format": "json",
            "include": "bib,citation,data",
            "style": "chicago-author-date",
            "locale": locale,
        }
    )
    return f"{API}/{library}/items/{key}?{query}"


def fetch_item(url: str) -> dict:
    # No proxy: Zotero is local.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=TIMEOUT) as response:
        return json.load(response)


def parse_bib(bib: str) -> tuple[str, str]:
    """(content of the csl-entry div, the same as Markdown). Unusable bib: ValueError."""
    entry = re.search(r'<div class="csl-entry">(.*?)</div>', bib, re.DOTALL)
    if "Error rendering" in bib or not entry or not entry[1].strip():
        raise ValueError("no bibliography entry (empty or rendering error)")
    content = entry[1].strip()
    # A literal asterisk (gender star) must not open or close italics.
    markdown = re.sub(r"</?i>", "*", content.replace("*", "\\*"))
    markdown = html.unescape(re.sub(r"<[^>]*>", "", markdown))
    return content, markdown.replace("<", "&lt;")


def citation_parts(c: str) -> tuple[str, str]:
    """(author, year) from "(Author 2020)"; without an author Zotero puts the title there."""
    # A reprint shows its original year in brackets, "[1923]" or "[1923?]": not part of the author.
    pattern = r"\((.+?)(?:\s\[\d{3,4}\??\])?,?\s(\d{3,4}[a-z]?|o\.\s?J\.|n\.d\.)\)"
    match = re.fullmatch(pattern, plain(c))
    if not match:
        raise ValueError(f"unexpected citation: {c!r}")
    return match[1], match[2]


def plain(fragment: str) -> str:
    """HTML fragment as one line of text with ordinary spaces."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def bibtex_key(b: str) -> str | None:
    match = re.search(r"@\w+\{([^,]+),", b)
    return match[1] if match else None


def citekey(data: dict, key: str, library: str) -> str | None:
    if own := (data.get("citationKey") or "").strip():
        return own
    kind, number = library.split("/")
    # Without these zotero-cli searches its default library and finds no group item.
    env = {**os.environ, "ZOTERO_LIBRARY_TYPE": kind.removesuffix("s"), "ZOTERO_LIBRARY_ID": number}
    command = ["zotero-cli", "--json", "get", "bibtex", key]
    try:
        done = subprocess.run(
            command, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT
        )
        found = bibtex_key(json.loads(done.stdout)["data"]["bibtex"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as e:
        print(f"no citekey, zotero-cli failed ({type(e).__name__})", file=sys.stderr)
        return None
    if not found:
        print("no citekey in the zotero-cli BibTeX", file=sys.stderr)
    return found


def matching(pattern: str):
    """argparse type: the whole value must match; it ends up in a URL and a command line."""

    def check(value):
        if not re.fullmatch(pattern, value):
            raise argparse.ArgumentTypeError(f"invalid value {value!r}")
        return value

    return check


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", metavar="ITEM_KEY", type=matching("[A-Z0-9]{8}"))
    parser.add_argument("--locale", choices=("de-DE", "en-US"), default="en-US")
    parser.add_argument(
        "--library",
        type=matching("(users|groups)/[0-9]+"),
        default="users/0",
        help="users/0 or groups/ID",
    )
    args = parser.parse_args(argv)
    try:
        item = fetch_item(api_url(args.key, args.library, args.locale))
        bib_html, bib_markdown = parse_bib(item["bib"])
        author, year = citation_parts(item["citation"])
        data = item["data"]
        if not isinstance(data, dict):
            raise TypeError("item data is not an object")
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        print(f"{args.library}/items/{args.key}: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    result = {
        "bib_html": bib_html,
        "bib_markdown": bib_markdown,
        "citation": plain(item["citation"]),
        "citekey": citekey(data, args.key, args.library),
        "author": author,
        "year": year,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(result, sys.stdout, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
