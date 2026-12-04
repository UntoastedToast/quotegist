"""Tests for fetch_text.py. Run all with tests/run.py."""

import contextlib
import io
import json
import os
from unittest import mock

import pymupdf
from fetch_text import POLL, candidates, fetch, header_offset, main, wait_for

# Long enough for the 20-character limit, no digits that could pose as page numbers.
BODY = "Synthetic body text without digits at the edge."


def make_pdf(path, pages):
    """Write a PDF; each page is a list of lines, an empty list gives a blank page."""
    doc = pymupdf.open()
    # TextWriter: insert_text would turn an en dash into a middle dot.
    font = pymupdf.Font("helv")
    for lines in pages:
        page = doc.new_page()
        writer = pymupdf.TextWriter(page.rect)
        for n, line in enumerate(lines):
            writer.append((72, 72 + 20 * n), line, font=font)
        if lines:
            writer.write_text(page)
    doc.save(path)
    doc.close()
    return path


def headed(count=12):
    """Pages with a header "{index+118} Author" from page 2 on."""
    return [
        ([f"{i + 118} Author"] if i > 1 else []) + [BODY, BODY, BODY]
        for i in range(1, count + 1)
    ]


def test_offset_from_headers(tmp):
    r = fetch(make_pdf(os.path.join(tmp, "h.pdf"), headed()), None, None, None)
    assert r["offset"] == 118, r["offset"]
    assert r["offset_source"] == "header"
    assert r["pages"][1]["printed"] == "120"
    # Nothing vouches for the unnumbered first page: a page could be missing after it.
    assert r["pages"][0]["printed"] is None


def test_metadata_agrees(tmp):
    r = fetch(make_pdf(os.path.join(tmp, "a.pdf"), headed()), None, None, "119–130")
    assert (r["offset"], r["offset_source"], r["conflict"]) == (118, "header+metadata", None)
    assert r["pages"][0]["printed"] == "119"


def test_metadata_conflict(tmp):
    r = fetch(make_pdf(os.path.join(tmp, "c.pdf"), headed()), None, None, "1-12")
    assert r["offset"] is None and r["offset_source"] is None
    assert r["conflict"]
    assert all(p["printed"] is None for p in r["pages"])


def test_metadata_alone_is_not_enough(tmp):
    path = make_pdf(os.path.join(tmp, "m.pdf"), [[BODY]] * 12)
    r = fetch(path, None, None, "119-130")
    assert r["offset"] is None and r["conflict"] is None


def test_year_not_offset(tmp):
    pages = [[BODY], [BODY, BODY, "Press 2016"], [BODY]]
    r = fetch(make_pdf(os.path.join(tmp, "y.pdf"), pages), None, None, None)
    assert r["offset"] is None
    assert all(p["printed"] is None for p in r["pages"])


def test_range_restricts_voting(tmp):
    front = [["ii", BODY], [BODY], ["iv", BODY], [BODY], ["vi", BODY], [BODY]]
    main_part = [[f"{i - 6} Author", BODY, BODY] for i in range(7, 21)]
    r = fetch(make_pdf(os.path.join(tmp, "r.pdf"), front + main_part), 7, 20, None)
    assert r["offset"] == -6, r["offset"]
    assert len(r["pages"]) == 14 and r["pages"][0]["index"] == 7
    assert r["pages"][0]["printed"] == "1"


def test_no_text_page(tmp):
    pages = headed()
    pages[2] = []
    r = fetch(make_pdf(os.path.join(tmp, "n.pdf"), pages), None, None, None)
    assert r["offset"] == 118
    assert r["no_text_pages"] == [3]
    assert r["pages"][2]["printed"] is None


def test_contradicting_page(tmp):
    pages = headed()
    pages[4] = ["7 Author", BODY, BODY, BODY]
    pages[5] = ["124 Author", BODY, BODY, "Press 2016"]
    r = fetch(make_pdf(os.path.join(tmp, "w.pdf"), pages), None, None, None)
    assert r["pages"][4]["printed"] is None
    assert r["pages"][5]["printed"] == "124"


def test_decorated_numbers(tmp):
    forms = ("- {} -", "– {} –", "[{}]", "| {} |")
    for form in forms:
        assert candidates(form.format(309) + "\n" + BODY) == {309}, form
    pages = [[forms[i % 4].format(i + 118), BODY, BODY] for i in range(1, 13)]
    pages[5] = ["[309]", BODY, BODY]
    r = fetch(make_pdf(os.path.join(tmp, "d.pdf"), pages), None, None, None)
    assert "–" in r["pages"][0]["text"]
    assert r["offset"] == 118, r["offset"]
    assert r["pages"][1]["printed"] == "120"
    assert r["pages"][5]["printed"] is None


def test_unnumbered_plate(tmp):
    pages = headed()
    pages[9] = [BODY]  # plate: the numbering after it is one behind
    pages[10] = ["128 Author", BODY]
    pages[11] = ["129 Author", BODY]
    r = fetch(make_pdf(os.path.join(tmp, "p.pdf"), pages), None, None, None)
    assert r["offset"] == 118
    assert r["pages"][9]["printed"] is None, r["pages"][9]["printed"]
    assert r["pages"][8]["printed"] == "127"


def test_running_footer_below_number(tmp):
    footer = ["JOURNAL", "Downloaded from example.org"]
    pages = [[BODY, f"{i + 650}", "AUTHOR ET AL.", *footer] for i in range(1, 9)]
    # The title page hides its number higher up, and page 651 is missing from this extract.
    pages[0] = [BODY, "650", BODY, "Journal 2026;1:650-692", "example.org/journal"]
    r = fetch(make_pdf(os.path.join(tmp, "f.pdf"), pages), None, None, None)
    rest = [str(i + 650) for i in range(2, 9)]
    assert [p["printed"] for p in r["pages"]] == [None, *rest]
    r = fetch(os.path.join(tmp, "f.pdf"), None, None, "650-692")
    assert [p["printed"] for p in r["pages"]] == ["650", *rest]


def test_other_edition_range(tmp):
    pages = headed()
    pages[0] = [BODY, "1", BODY, BODY, BODY]  # a footnote mark on its own line
    path = make_pdf(os.path.join(tmp, "e.pdf"), pages)
    assert fetch(path, None, None, "1-30")["pages"][0]["printed"] is None


def test_wait_partial(tmp):
    full = make_pdf(os.path.join(tmp, "full.pdf"), headed())
    with open(full, "rb") as f:
        data = f.read()
    part = os.path.join(tmp, "part.pdf")
    cut = len(data) * 2 // 5
    with open(part, "wb") as f:
        f.write(data[:cut])
    rest = [data[cut:]]

    def grow(_seconds):
        if rest:
            with open(part, "ab") as f:
                f.write(rest.pop())

    with mock.patch("time.sleep", side_effect=grow):
        assert wait_for(part, 5)
        assert os.path.getsize(part) == len(data)
    assert wait_for(full, 0)

    # A file that never stops growing is not ready when the time is up.
    clock = [0]

    def keep_growing(seconds):
        clock[0] += seconds
        with open(part, "ab") as f:
            f.write(b"x")

    with mock.patch("time.sleep", side_effect=keep_growing), mock.patch(
        "time.monotonic", side_effect=lambda: clock[0]
    ):
        assert not wait_for(part, 5)
        assert clock[0] <= 5 + POLL


def test_mupdf_error(tmp):
    path = make_pdf(os.path.join(tmp, "f.pdf"), [[BODY]])
    error = pymupdf.mupdf.FzErrorFormat("synthetic")
    with mock.patch.object(pymupdf.Page, "get_text", side_effect=error):
        assert exit_code([path]) == 2


def test_vote_thresholds(tmp):
    def found(*groups):
        offsets = [offset for offset, n in groups for _ in range(n)]
        return {i: set() if o is None else {i + o} for i, o in enumerate(offsets, 1)}

    assert header_offset(found((5, 3), (None, 6))) == 5
    assert header_offset(found((5, 2))) is None  # fewer than 3 votes
    assert header_offset(found((5, 3), (None, 7))) is None  # under a third of the pages
    assert header_offset(found((5, 6), (9, 3))) == 5
    assert header_offset(found((5, 5), (9, 3))) is None  # not twice the runner-up


def test_metadata_ignored(tmp):
    path = make_pdf(os.path.join(tmp, "i.pdf"), headed())
    # Range length differs from the page count, or only part of the PDF is read.
    for args in ((None, None, "1-5"), (1, None, "1-12"), (None, 12, "1-12")):
        r = fetch(path, *args)
        assert (r["offset"], r["offset_source"], r["conflict"]) == (118, "header", None), args


def test_wait_missing(tmp):
    assert exit_code([os.path.join(tmp, "missing.pdf"), "--wait", "0", "--out", tmp]) == 3


def test_bad_input(tmp):
    junk = os.path.join(tmp, "junk.pdf")
    empty = os.path.join(tmp, "empty.pdf")
    with open(junk, "w", encoding="utf-8") as f:
        f.write("no PDF, only text\n")
    open(empty, "w").close()
    out = ["--out", tmp]
    assert exit_code([junk, *out]) == 2
    assert exit_code([empty, *out]) == 3  # an empty file is a download not yet there
    good = make_pdf(os.path.join(tmp, "g.pdf"), [[BODY]] * 3)
    assert exit_code([good, "--first", "4", *out]) == 1
    assert exit_code([good, "--first", "3", "--last", "2", *out]) == 1


def test_main_writes_both_files(tmp):
    pdf = make_pdf(os.path.join(tmp, "h.pdf"), headed())
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main([pdf, "--out", tmp]) == 0
    assert json.loads(out.getvalue())["offset"] == 118
    with open(os.path.join(tmp, "text.json"), encoding="utf-8") as f:
        assert len(json.load(f)["pages"]) == 12
    with open(os.path.join(tmp, "text.txt"), encoding="utf-8") as f:
        assert "=== PDF 2 | printed 120\n" in f.read()


def exit_code(argv):
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            return main(argv)
        except SystemExit as e:
            return e.code if isinstance(e.code, int) else 1
