"""Search, create and update Trilium notes over ETAPI. Writes only with --write."""

import argparse
import http.client
import http.server
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from markdown_it import MarkdownIt

BASE_URL = "http://127.0.0.1:37840/etapi"
TOKEN_FILE = "~/.config/trilium-etapi-token"
TIMEOUT = 30
NO_RERUN = "do not run create again"


class Failure(Exception):
    """One line for stderr. Never carries the token."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # urllib would forward the Authorization header to the redirect target.
    def redirect_request(self, *args):
        return None


def base_url():
    return (os.environ.get("TRILIUM_ETAPI_URL") or BASE_URL).rstrip("/")


def read_token():
    path = os.path.expanduser(os.environ.get("TRILIUM_ETAPI_TOKEN_FILE") or TOKEN_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            token = f.read().strip()
    except (OSError, UnicodeError):
        token = ""
    if not token:
        raise Failure(f"token file {path} is missing, empty or unreadable")
    return token


def request(method, path, body=None, ctype="application/json") -> tuple:
    """(status, parsed JSON or None). Transport errors raise Failure; 3xx is just a status."""
    headers = {"Authorization": read_token()}
    data = None
    if body is not None:
        headers["Content-Type"] = ctype
        data = (json.dumps(body) if ctype == "application/json" else body).encode()
    # No proxy: Trilium is local and the token must not leave the machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        req = urllib.request.Request(base_url() + path, data, headers, method=method)
        try:
            with opener.open(req, timeout=TIMEOUT) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as e:
            return e.code, None
    except (OSError, ValueError, http.client.HTTPException) as e:
        # Only the type: exception text can contain the token.
        hint = "is Trilium running? check TRILIUM_ETAPI_URL and the token file"
        if method != "GET":
            hint += "; the write may have happened, check in Trilium before repeating it"
        raise Failure(f"{method} {path.split('?')[0]}: {type(e).__name__}: {hint}") from None
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def expect(wanted, method, path, body=None, ctype="application/json"):
    status, result = request(method, path, body, ctype)
    if status != wanted:
        raise status_failure(method, path, status)
    return result


def status_failure(method, path, status):
    hint = ": token invalid" if status == 401 else ""
    return Failure(f"{method} {path.split('?')[0]}: HTTP {status}{hint}")


def render(md: str) -> str:
    # The text comes from PDFs: no raw HTML, and no images that would load from remote hosts.
    parser = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")
    return parser.render(md)


def own_labels(note: dict) -> dict:
    """Labels set on the note itself; inherited ones carry the ancestor's noteId."""
    return {
        a["name"]: a["value"]
        for a in note["attributes"]
        if a["type"] == "label" and a["noteId"] == note["noteId"]
    }


def build_payload(parent: str, title: str, md: str, labels: list) -> dict:
    pairs = []
    for label in labels:
        name, separator, value = label.partition("=")
        if not separator or not re.fullmatch(r"[\w:]+", name):
            raise Failure(f"label must be name=value, got {label!r}")
        pairs.append((name, value))
    return {
        "parentNoteId": parent,
        "title": title,
        "type": "text",
        "content": render(md),
        "labels": pairs,
    }


def read_markdown(path):
    try:
        with open(path, encoding="utf-8") as f:
            md = f.read()
    except (OSError, UnicodeError) as e:
        raise Failure(f"cannot read {path}: {type(e).__name__}") from None
    if not md.strip():
        raise Failure(f"{path} is empty")
    return md


def check(args):
    expect(200, "GET", "/app-info")


def search(args):
    query = urllib.parse.urlencode({"search": args.query, "limit": args.limit})
    found = expect(200, "GET", f"/notes?{query}")["results"]
    titles = {}

    def title(note_id):
        if note_id not in titles:
            status, note = request("GET", f"/notes/{urllib.parse.quote(note_id, safe='')}")
            titles[note_id] = note["title"] if status == 200 else None
        return titles[note_id]

    return [
        {
            "noteId": n["noteId"],
            "title": n["title"],
            "parents": [{"noteId": p, "title": title(p)} for p in n["parentNoteIds"]],
            "labels": own_labels(n),
        }
        for n in found
    ]


def create_note(payload) -> str:
    """noteId of the new note. Unless Trilium clearly rejected it, a failure forbids a rerun."""
    maybe = f"the note may exist, {NO_RERUN}: check in Trilium, then add its labels or delete it"
    read_token()  # fails here, before anything could have been written
    try:
        status, result = request("POST", "/create-note", payload)
    except Failure as e:
        raise Failure(f"{e}; {maybe}") from None
    if 300 <= status < 500:
        raise status_failure("POST", "/create-note", status)
    try:
        note_id = result["note"]["noteId"]
    except (KeyError, TypeError):
        note_id = None
    if status != 201 or not isinstance(note_id, str) or not note_id:
        raise Failure(f"POST /create-note: HTTP {status} without a usable reply; {maybe}")
    return note_id


def create(args):
    payload = build_payload(args.parent, args.title, read_markdown(args.markdown), args.label)
    labels = payload.pop("labels")
    if not args.write:
        # The last look before writing: the parent must exist, and its title shows which it is.
        parent = expect(200, "GET", f"/notes/{args.parent}")["title"]
        size = len(payload.pop("content"))
        del payload["type"]
        return {"dry_run": True, **payload, "parentTitle": parent, "labels": labels, "content_chars": size}
    note_id = create_note(payload)
    url = f"{base_url().removesuffix('/etapi')}/#root/{note_id}"
    for done, (name, value) in enumerate(labels):
        label = {"noteId": note_id, "type": "label", "name": name, "value": value}
        try:
            expect(201, "POST", "/attributes", label)
        except Failure as e:
            missing = ", ".join(n for n, _ in labels[done:])
            raise Failure(
                f"note {note_id} was created ({url}) but labels are missing: {missing}; "
                f"{NO_RERUN}: add them in Trilium or delete the note; {e}"
            ) from None
    return {"noteId": note_id, "url": url}


def update(args):
    content = render(read_markdown(args.markdown))
    if not args.write:
        return {"dry_run": True, "noteId": args.note, "content_chars": len(content)}
    # HTML over a file, image or code note would destroy it.
    note = expect(200, "GET", f"/notes/{args.note}")
    if note["type"] != "text":
        raise Failure(f"note {args.note} has type {note['type']!r}, only text notes are updated")
    # Notes without the label are the user's own writing.
    if "excerpt" not in own_labels(note):
        raise Failure(f"note {args.note} has no #excerpt label of its own, not updated")
    # Trilium's automatic revision can be skipped (recent one, young note, #disableVersioning).
    expect(204, "POST", f"/notes/{args.note}/revision", {"description": "quotegist"})
    expect(204, "PUT", f"/notes/{args.note}/content", content, "text/plain")
    return {"noteId": args.note, "url": f"{base_url().removesuffix('/etapi')}/#root/{args.note}"}


def matching(pattern: str):
    """argparse type: the whole value must match; it ends up in a URL path."""

    def check(value):
        if not re.fullmatch(pattern, value):
            raise argparse.ArgumentTypeError(f"invalid value {value!r}")
        return value

    return check


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    note_id = matching("[A-Za-z0-9_]+")

    def command(function):
        sub = commands.add_parser(function.__name__)
        sub.set_defaults(run=function)
        return sub

    command(check)
    sub = command(search)
    sub.add_argument("query")
    sub.add_argument("--limit", type=int, default=20)
    sub = command(create)
    sub.add_argument("--parent", required=True, type=note_id)
    sub.add_argument("--title", required=True)
    sub.add_argument("--label", action="append", default=[], metavar="NAME=VALUE")
    other = command(update)
    other.add_argument("--note", required=True, type=note_id)
    for writer in (sub, other):
        writer.add_argument("--markdown", required=True, metavar="FILE")
        writer.add_argument("--write", action="store_true", help="without it: dry run")
    args = parser.parse_args(argv)
    try:
        result = args.run(args)
    except Failure as e:
        print(e, file=sys.stderr)
        return 2
    except (KeyError, TypeError) as e:
        print(f"unexpected ETAPI response: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if result is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        json.dump(result, sys.stdout, ensure_ascii=False)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
