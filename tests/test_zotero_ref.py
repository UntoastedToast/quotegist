"""Tests for zotero_ref.py. Run all with tests/run.py."""

import contextlib
import io
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from zotero_ref import api_url, bibtex_key, citation_parts, citekey, main, parse_bib

BIB = (
    '<div class="csl-bib-body"><div class="csl-entry">Doe, Jane. 2020. “Title”. In <i>Book</i>.'
    '</div><span class="Z3988" title="x"></span></div>'
)


def test_parse_bib():
    assert parse_bib(BIB) == (
        "Doe, Jane. 2020. “Title”. In <i>Book</i>.",
        "Doe, Jane. 2020. “Title”. In *Book*.",
    )


def test_markdown_entities():
    entry = 'A&nbsp;&amp; B. <i>Besucher*innen</i> <span style="x">&lt;i&gt;</span>.'
    raw, markdown = parse_bib(f'<div class="csl-entry">{entry}</div>')
    assert raw == entry
    assert markdown == "A\xa0& B. *Besucher\\*innen* &lt;i>.", markdown


def test_citation_parts():
    assert citation_parts("(Doe 2020)") == ("Doe", "2020")
    assert citation_parts("(Doe and Example 2020)") == ("Doe and Example", "2020")
    assert citation_parts("(Doe et al. 2020)") == ("Doe et al.", "2020")


def test_citation_markup():
    assert citation_parts("(<i>The Book</i> 2012)") == ("The Book", "2012")
    assert citation_parts("(Doe &amp; Co, o.&nbsp;J.)") == ("Doe & Co", "o. J.")
    assert citation_parts("(“Web API 1.1”, o.\xa0J.)") == ("“Web API 1.1”", "o. J.")
    assert citation_parts("(“Web API,” n.d.)") == ("“Web API,”", "n.d.")
    assert citation_parts("(Doe [1923] 2020)") == ("Doe", "2020")
    assert citation_parts("(Doe [1923?] 2020)") == ("Doe", "2020")
    assert citation_parts("(<i>The Book</i> [1923]\xa02020)") == ("The Book", "2020")
    for bad in ("", "(Doe)", "Doe 2020"):
        try:
            citation_parts(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_render_error():
    for bad in ('<div class="csl-entry">Error rendering item</div>', "", "<div></div>"):
        try:
            parse_bib(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_bibtex_key():
    assert bibtex_key("@incollection{Doe2020_ABCD1234,\n title={a, b}") == "Doe2020_ABCD1234"
    assert bibtex_key("No item found with key: ABCD1234") is None


def test_group_path():
    url = api_url("ABCD1234", "groups/9", "de-DE")
    assert "/api/groups/9/items/ABCD1234?" in url and "locale=de-DE" in url


def test_citekey():
    missing = mock.patch("subprocess.run", side_effect=FileNotFoundError("zotero-cli"))
    with missing, contextlib.redirect_stderr(io.StringIO()):
        assert citekey({"citationKey": None}, "ABCD1234", "users/0") is None
    assert citekey({"citationKey": "eigen2020"}, "ABCD1234", "users/0") == "eigen2020"
    reply = json.dumps({"ok": True, "data": {"bibtex": "@book{Doe2020,\n"}})
    done = subprocess.CompletedProcess([], 0, reply, "")
    with mock.patch("subprocess.run", return_value=done) as run:
        assert citekey({"citationKey": ""}, "ABCD1234", "groups/9") == "Doe2020"
    env = run.call_args.kwargs["env"]
    assert (env["ZOTERO_LIBRARY_TYPE"], env["ZOTERO_LIBRARY_ID"]) == ("group", "9")
    failures = (
        {"side_effect": FileNotFoundError("zotero-cli")},
        {"side_effect": subprocess.TimeoutExpired("zotero-cli", 1)},
        {"return_value": subprocess.CompletedProcess([], 1, "not JSON", "")},
        {"return_value": subprocess.CompletedProcess([], 1, '{"ok": false}', "")},
    )
    for failure in failures:
        with mock.patch("subprocess.run", **failure), contextlib.redirect_stderr(io.StringIO()):
            assert citekey({}, "ABCD1234", "users/0") is None, failure


def test_main():
    item = {"bib": BIB, "citation": "(Doe 2020)", "data": {"citationKey": "m"}}
    out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    with mock.patch("zotero_ref.fetch_item", return_value=item), contextlib.redirect_stdout(out):
        assert main(["ABCD1234"]) == 0
    out.flush()
    result = json.loads(out.buffer.getvalue())
    assert list(result) == ["bib_html", "bib_markdown", "citation", "citekey", "author", "year"]
    assert (result["citekey"], result["author"], result["year"]) == ("m", "Doe", "2020")
    out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    reprint = {**item, "citation": "(Doe [1923] 2020)"}
    with mock.patch("zotero_ref.fetch_item", return_value=reprint), contextlib.redirect_stdout(out):
        assert main(["ABCD1234"]) == 0
    out.flush()
    result = json.loads(out.buffer.getvalue())
    assert (result["citation"], result["author"]) == ("(Doe [1923] 2020)", "Doe")
    not_found = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
    failures = (
        {"side_effect": not_found},
        {"side_effect": urllib.error.URLError("refused")},
        {"return_value": {"bib": "", "citation": "", "data": {}}},
        {"return_value": {}},
        {"return_value": {**item, "data": None}},
        {"return_value": {**item, "data": []}},
    )
    for failure in failures:
        err = io.StringIO()
        with mock.patch("zotero_ref.fetch_item", **failure), contextlib.redirect_stderr(err):
            assert main(["ABCD1234"]) == 2, failure
        assert "ABCD1234" in err.getvalue()
    for argv in (["-x"], ["ABCD1234?a"], ["ABCD1234", "--library", "users/0/../1"]):
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                main(argv)
            except SystemExit as e:
                assert e.code == 2
                continue
        raise AssertionError(argv)
