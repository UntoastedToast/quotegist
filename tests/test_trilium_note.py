"""Tests for trilium_note.py. Run all with tests/run.py."""

import contextlib
import http.client
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
from unittest import mock

import trilium_note
from trilium_note import Failure, build_payload, main, own_labels, render

TOKEN = "synthetic-token-123"


@contextlib.contextmanager
def environment(url="http://127.0.0.1:9/etapi", token=TOKEN):
    """Synthetic URL and token file: a test never reads the real token."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "token")
        with open(path, "w", encoding="utf-8") as f:
            f.write(token + "\n")
        env = {"TRILIUM_ETAPI_URL": url, "TRILIUM_ETAPI_TOKEN_FILE": path}
        with mock.patch.dict(os.environ, env):
            yield tmp


def run_main(argv):
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as e:
            code = e.code
    out.flush()
    return code, out.buffer.getvalue().decode(), err.getvalue()


def markdown_file(tmp, text="# x\n"):
    path = os.path.join(tmp, "note.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def test_render():
    link = "zotero://open-pdf/library/items/X?page=2"
    result = render(f"| a | b |\n|---|---|\n| 1 | 2 |\n\n[PDF]({link})\n")
    assert "<table>" in result and f'href="{link}"' in result, result
    hostile = render("<script>x()</script>\n\na <img src=y onerror=z> b ![alt](https://e.invalid/p)")
    assert "<script" not in hostile and "&lt;script&gt;" in hostile, hostile
    assert "<img" not in hostile and 'href="https://e.invalid/p"' in hostile, hostile


def test_own_labels():
    note = {
        "noteId": "N1",
        "attributes": [
            {"noteId": "P1", "type": "label", "name": "geerbt", "value": "x"},
            {"noteId": "N1", "type": "label", "name": "excerpt", "value": ""},
            {"noteId": "N1", "type": "relation", "name": "template", "value": "T1"},
        ],
    }
    assert own_labels(note) == {"excerpt": ""}


def test_dry_run_payload():
    with environment():
        payload = build_payload("P1", "Doe (2020): Title", "# x", ["zoteroKey=ABCD1234"])
    assert payload["type"] == "text"
    assert payload["labels"] == [("zoteroKey", "ABCD1234")]
    assert TOKEN not in json.dumps(payload)
    assert build_payload("P1", "T", "x", ["excerpt=", "a=b=c"])["labels"] == [
        ("excerpt", ""),
        ("a", "b=c"),
    ]
    for bad in ("excerpt", "=x", "a b=c", "#a=c"):
        try:
            build_payload("P1", "T", "x", [bad])
        except Failure:
            continue
        raise AssertionError(bad)


def test_unreachable():
    with environment():
        command = [sys.executable, "-I", trilium_note.__file__, "check"]
        done = subprocess.run(command, check=False, capture_output=True, text=True, timeout=30)
    assert done.returncode == 2, done
    assert "Traceback" not in done.stderr and TOKEN not in done.stderr
    assert len(done.stderr.splitlines()) == 1, done.stderr


def test_token_errors():
    with environment(token=""):
        code, _, err = run_main(["check"])
    assert code == 2 and "token" in err.lower(), err
    with environment(token="") as tmp:
        args = ["--parent", "P1", "--title", "T", "--markdown", markdown_file(tmp)]
        code, _, err = run_main(["create", *args, "--write"])
    # Nothing was sent, so nothing can exist.
    assert code == 2 and "may exist" not in err, err
    # http.client quotes an invalid header value in its exception text.
    with environment(token=f"{TOKEN}\nsecond"):
        code, _, err = run_main(["check"])
    assert code == 2 and TOKEN not in err and len(err.splitlines()) == 1, err


@contextlib.contextmanager
def server(statuses):
    """Local fake ETAPI: statuses maps a path to (status, headers, body)."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append((self.command, self.path, self.headers["Content-Type"], data.decode()))
            status, headers, body = statuses.get(self.path, (404, {}, None))
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            if body is not None:
                self.wfile.write(json.dumps(body).encode())

        do_POST = do_PUT = do_GET

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True).start()
    try:
        with environment(f"http://127.0.0.1:{httpd.server_port}/etapi") as tmp:
            yield seen, tmp
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_no_redirect():
    routes = {"/etapi/app-info": (302, {"Location": "/b"}, None), "/b": (200, {}, {})}
    # A proxy from the environment would receive the token.
    with server(routes) as (seen, _), mock.patch.dict(os.environ, {"http_proxy": "http://x:9"}):
        code, _, err = run_main(["check"])
    assert code == 2 and "302" in err, err
    assert [s[1] for s in seen] == ["/etapi/app-info"], seen


def test_check_status():
    with server({"/etapi/app-info": (200, {}, {})}):
        assert run_main(["check"])[0] == 0
    with server({"/etapi/app-info": (401, {}, None)}):
        code, _, err = run_main(["check"])
    assert code == 2 and "401" in err, err


def test_search():
    own = {"noteId": "N1", "type": "label", "name": "excerpt", "value": ""}
    hit = {"noteId": "N1", "title": "Title", "parentNoteIds": ["P1", "gone"], "attributes": [own]}
    routes = {
        "/etapi/notes?search=a+%26+b&limit=5": (200, {}, {"results": [hit, hit]}),
        "/etapi/notes/P1": (200, {}, {"noteId": "P1", "title": "Parent"}),
    }
    with server(routes) as (seen, _):
        code, out, err = run_main(["search", "a & b", "--limit", "5"])
    assert code == 0, err
    parents = [{"noteId": "P1", "title": "Parent"}, {"noteId": "gone", "title": None}]
    expected = {"noteId": "N1", "title": "Title", "parents": parents, "labels": {"excerpt": ""}}
    assert json.loads(out) == [expected, expected]
    assert len(seen) == 3 and {s[0] for s in seen} == {"GET"}, seen


def test_dry_run_sends_nothing():
    def only_reads(method, *args):
        assert method == "GET", "write in dry run"
        return 200, {"title": "Parent", "type": "text"}

    offline = mock.patch("trilium_note.request", side_effect=only_reads)
    with environment() as tmp, offline:
        path = markdown_file(tmp)
        args = ["--parent", "P1", "--title", "T", "--markdown", path, "--label", "excerpt="]
        code, out, err = run_main(["create", *args])
        assert code == 0, err
        assert json.loads(out) == {
            "dry_run": True,
            "parentNoteId": "P1",
            "title": "T",
            "parentTitle": "Parent",
            "labels": [["excerpt", ""]],
            "content_chars": 11,
        }
        code, out, err = run_main(["update", "--note", "N1", "--markdown", path])
        assert code == 0, err
        assert json.loads(out) == {"dry_run": True, "noteId": "N1", "content_chars": 11}


def test_create_write():
    routes = {
        "/etapi/create-note": (201, {}, {"note": {"noteId": "NEW1"}}),
        "/etapi/attributes": (201, {}, {}),
    }
    with server(routes) as (seen, tmp):
        args = ["--parent", "P1", "--title", "T", "--markdown", markdown_file(tmp)]
        code, out, err = run_main(["create", *args, "--label", "excerpt=", "--write"])
        base = os.environ["TRILIUM_ETAPI_URL"].removesuffix("/etapi")
    assert code == 0, err
    assert json.loads(out) == {"noteId": "NEW1", "url": f"{base}/#root/NEW1"}
    assert [s[:2] for s in seen] == [("POST", "/etapi/create-note"), ("POST", "/etapi/attributes")]
    note = {"parentNoteId": "P1", "title": "T", "type": "text", "content": "<h1>x</h1>\n"}
    assert json.loads(seen[0][3]) == note
    label = {"noteId": "NEW1", "type": "label", "name": "excerpt", "value": ""}
    assert json.loads(seen[1][3]) == label


def test_label_failure_names_the_note():
    routes = {"/etapi/create-note": (201, {}, {"note": {"noteId": "NEW1"}})}
    with server(routes) as (_, tmp):
        args = ["--parent", "P1", "--title", "T", "--markdown", markdown_file(tmp)]
        code, _, err = run_main(["create", *args, "--label", "excerpt=", "--write"])
    assert code == 2 and "NEW1" in err and "excerpt" in err, err
    assert "do not run create again" in err and len(err.splitlines()) == 1, err


def test_unclear_create_forbids_retry():
    replies = ((201, {}), (201, None), (201, {"note": None}), (201, {"note": {"noteId": None}}))
    for status, body in (*replies, (200, {}), (500, None), (400, None)):
        with server({"/etapi/create-note": (status, {}, body)}) as (seen, tmp):
            args = ["--parent", "P1", "--title", "T", "--markdown", markdown_file(tmp)]
            code, out, err = run_main(["create", *args, "--label", "excerpt=", "--write"])
        assert code == 2 and not out and len(seen) == 1, (status, body, err)
        # A 4xx is a clean rejection: nothing was written.
        assert ("do not run create again" in err) == (status != 400), (status, body, err)


def test_update_write():
    def note(note_id, kind="text", owner=None):
        label = {"noteId": owner or note_id, "type": "label", "name": "excerpt", "value": ""}
        return (200, {}, {"noteId": note_id, "type": kind, "attributes": [label]})

    routes = {
        "/etapi/notes/N1": note("N1"),
        "/etapi/notes/N1/revision": (204, {}, None),
        "/etapi/notes/N1/content": (204, {}, None),
        "/etapi/notes/IMG": note("IMG", "image"),
        "/etapi/notes/OLD": (200, {}, {"noteId": "OLD", "type": "text", "attributes": []}),
        "/etapi/notes/CHILD": note("CHILD", owner="P1"),
        "/etapi/notes/NOREV": note("NOREV"),
        "/etapi/notes/NOREV/revision": (500, {}, None),
        "/etapi/notes/NOREV/content": (204, {}, None),
    }
    with server(routes) as (seen, tmp):
        path = markdown_file(tmp)
        code, _, err = run_main(["update", "--note", "N1", "--markdown", path, "--write"])
        assert code == 0, err
        assert [s[:2] for s in seen] == [
            ("GET", "/etapi/notes/N1"),
            ("POST", "/etapi/notes/N1/revision"),
            ("PUT", "/etapi/notes/N1/content"),
        ], seen
        assert json.loads(seen[1][3]) == {"description": "quotegist"}
        assert seen[2][2:] == ("text/plain", "<h1>x</h1>\n")
        for note_id in ("IMG", "OLD", "CHILD", "missing", "NOREV"):
            seen.clear()
            code, _, err = run_main(["update", "--note", note_id, "--markdown", path, "--write"])
            assert code == 2 and "PUT" not in [s[0] for s in seen], (note_id, err, seen)
            assert len(seen) == (2 if note_id == "NOREV" else 1), (note_id, seen)


def test_bad_input():
    with environment() as tmp:
        good = markdown_file(tmp)
        for argv in (
            ["update", "--note", "../x", "--markdown", good],
            ["create", "--parent", "a/b", "--title", "T", "--markdown", good],
        ):
            assert run_main(argv)[0] == 2, argv
        for path in (os.path.join(tmp, "missing.md"), markdown_file(tmp, " \n")):
            code, _, err = run_main(["update", "--note", "N1", "--markdown", path, "--write"])
            assert code == 2 and len(err.splitlines()) == 1, err
