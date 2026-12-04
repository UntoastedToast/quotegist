"""Tests for verify_quotes.py. Run all with tests/run.py."""

import contextlib
import io
import json
import os

from verify_quotes import check, highlights, main

KEY = "ABCD1234"


def data(*pages):
    """TEXT_JSON as a dict from (index, printed, text) triples."""
    return {"pages": [{"index": i, "printed": p, "text": t} for i, p, t in pages]}


SAMPLE = data(
    (1, "119", "119 Author\nA preface of no concern.\n"),
    (2, "120", "The thesis: culture for all! And then the\nculture police. The au-\n"),
    (3, "121", "tonomy of art has no end. Art is free.\n"),
)


def run(quote, page="120", pages=SAMPLE["pages"], library="users/0"):
    return check(pages, [{"quote": quote, "page": page}], KEY, library)[0]


def test_exact_match(tmp):
    r = run("culture for all! And then the culture police.")
    assert r["found"] and r["claimed_ok"]
    assert r["cite_page"] == "120" and r["pdf_index"] == [2]
    assert r["link"] == f"zotero://open-pdf/library/items/{KEY}?page=2", r["link"]


def test_cross_page_and_hyphen(tmp):
    r = run("The autonomy of art has no end", "120–121")
    assert r["cite_page"] == "120–121" and r["pdf_index"] == [2, 3], r
    assert r["claimed_ok"] and r["link"].endswith("?page=2")
    assert run("The autonomy of art", "120-121")["claimed_ok"]
    r = run("au-\ntonomy […] end", "120–121")
    assert r["pdf_index"] == [2, 3] and r["cite_page"] == "120–121", r


def test_ellipsis_segments(tmp):
    assert run("culture for all! […] culture police")["found"]
    assert run("culture for all [...] culture police")["found"]
    assert not run("culture for all … culture police")["found"]
    assert not run("culture police […] culture for all")["found"]


def test_editorial_brackets(tmp):
    assert run("[a]rt [sic] is free", "121")["claimed_ok"]
    assert run("Ar[t] is fr[ee]", "121")["claimed_ok"]


def found(quote, text):
    return run(quote, "1", data((1, "1", text))["pages"])["found"]


def expect(text, present=(), absent=()):
    wrong = [q for q in present if not found(q, text)] + [q for q in absent if found(q, text)]
    assert not wrong, (text, wrong)


def test_insertion_brackets_do_not_omit(tmp):
    expect("Art is by no means free.", absent=["Art [sic] free"])
    expect("Art is dead. Nobody is free.", absent=["Art [sic] is free"])
    expect("Art is free.", ["Art [sic] is free", "Art [!] is free [sic]."])
    expect("It is able.", absent=["It is [un]able"])
    expect("It is unable.", ["It is [un]able"])
    expect("He saw light.", absent=["He saw [n]ight"])
    expect("He saw night.", ["He saw [n]ight"])
    expect("Art is truly free.", absent=["Art … free", "Art ... free"])
    for gap in ("[…]", "[...]", "[ … ]", "[]"):
        expect("Art is truly free.", [f"Art {gap} free"])


def test_numbers_keep_their_marks(tmp):
    expect("It is 1,5 percent.", ["1,5 percent"], ["15 percent", "5 percent"])
    expect("There came 10.000 people.", ["10.000 people"], ["000 people", "10000 people"])
    expect("It is -5 degrees.", ["-5 degrees", "\u22125 degrees", "is -5"], ["5 degrees", "is 5"])
    expect("At 12:30 sharp.", ["12:30 sharp"], ["30 sharp", "1230 sharp"])
    expect("In 3/4 time.", ["3/4 time"], ["4 time", "34 time", "3.4 time"])
    expect("It is 1,5 percent.", absent=["1:5 percent", "1.5 percent", "1/5 percent"])
    expect("After 5-10 years.", ["5–10 years", "5 - 10 years"], ["10 years", "510 years"])


def test_inline_hyphen_joins_a_word(tmp):
    expect("The non-art is free.", ["non-art is free"], ["art is free", "The non"])
    expect("The COVID-19 wave.", ["COVID-19 wave"], ["19 wave", "The COVID"])
    expect("The 19-minute walk.", ["19-minute walk"], ["minute walk"])
    expect("The non-\nart is free.", ["non-art is free", "nonart"], ["art is"])


def test_empty_quote_is_not_found(tmp):
    for quote in ("", "[…]", "...", "“!”", "[culture for all]"):
        r = run(quote)
        assert not r["found"] and not r["claimed_ok"], quote
        assert (r["pdf_index"], r["cite_page"], r["link"]) == ([], None, None), quote


def test_whole_words_only(tmp):
    pages = data((1, "5", "The freedom was freely costly, Art3 too. It stays free-\n"),
                 (2, "6", "ly open."))["pages"]
    for quote in ("The free", "dom was", "was free", "It stays free", "ly open",
                  "costly […] ly", "free […] costly"):
        assert not run(quote, "5", pages)["found"], quote
    for quote in ("The free,[sic] was", "was,[sic]ely"):  # punctuation does not cut a word
        assert not run(quote, "5", pages)["found"], quote
    assert run("costly, Art", "5", pages)["found"]  # footnote number glued to a word
    assert run("It stays freely open", "5–6", pages)["claimed_ok"]


def test_page_span_is_tight(tmp):
    pages = data((1, "1", "The matter rests."), (2, "2", "Nothing. The matter"),
                 (3, "3", "is clear."))["pages"]
    r = run("The matter […] is clear", "2–3", pages)
    assert r["pdf_index"] == [2, 3] and r["claimed_ok"], r


def test_repeated_quote_follows_claim(tmp):
    pages = data((1, "1", "All flows."), (2, "2", "All flows."))["pages"]
    assert run("All flows", "2", pages)["link"].endswith("?page=2")
    r = run("All flows", "9", pages)
    assert r["cite_page"] is None and r["candidates"] and not r["claimed_ok"]


def test_only_neighbouring_pages(tmp):
    pages = data((1, "1", "The start"), (3, "3", "of the end"))["pages"]
    assert not run("The start of the end", "1–3", pages)["found"]
    pages = data((1, "1", "The start"), (2, "2", "lies"), (3, "3", "ahead"))["pages"]
    assert not run("start […] ahead", "1–3", pages)["found"]


def test_wrong_claim(tmp):
    r = run("culture for all", "119")
    assert r["found"] and r["claimed_ok"] is False and r["cite_page"] == "120"
    assert cli(tmp, SAMPLE, [{"quote": "culture for all", "page": "119"}])[0] == 1
    assert cli(tmp, SAMPLE, [{"quote": "culture for all", "page": "120"}])[0] == 0


def test_edge_insertions_must_be_in_source(tmp):
    expect("It is a reason.", ["It is [a]"], ["It is [no]"])
    expect("All are free.", absent=["[Art is never] free"])
    expect("Art is free.", ["[Art] is free", "Art is free [sic!]"])
    expect(
        "Art was never free.",
        ["Art […] [never] free"],
        ["Art […] [is dead] free", "Art [[sic]] free", "Art [[dead]] free"],
    )
    expect("Art is free.", ["Art [[sic]] is free"], ["Art [i. e. all] is free"])
    expect("It rose by 3 percent.", absent=["[It fell by] percent"])
    expect("Culture for all.", absent=["[Culture for all]", "[Culture] […] [all]", "[[Culture]]"])


def test_leading_decimals_and_signs(tmp):
    for minus in ("-", "\u2212"):
        expect(f"Here r = {minus}.35 holds.", ["r = -.35 holds"], ["r = .35", "35 holds"])
    expect("Here r = .35 holds.", ["r = .35 holds"], ["r = -.35", "35 holds"])
    expect("With p = .05 significant.", ["p = .05 significant"], ["05 significant"])


def test_spaced_thousands(tmp):
    for space in (" ", "\u202f", "\xa0"):
        expect(f"There came 1{space}500 people.", ["1 500 people"], ["500 people"])
    expect("There came 1 500 000 people.", ["1 500 000 people"], ["000 people"])


def test_line_end_hyphen_keeps_digits_apart(tmp):
    expect("After 5-\n10 years.", ["5-10 years"], ["510 years", "10 years"])
    pages = data((1, "1", "After 5-\n"), (2, "2", "10 years."))["pages"]
    assert not run("510 years", "1–2", pages)["found"]
    assert not run("10 years", "2", pages)["found"]
    assert run("After 5-10 years", "1–2", pages)["claimed_ok"]
    pages = data((1, "1", "The 19-\n"), (2, "2", "minute walk."))["pages"]
    assert not run("minute walk", "2", pages)["found"]
    assert run("The 19-minute walk", "1–2", pages)["claimed_ok"]
    expect("The 19-\nminute walk.", ["19-minute walk"], ["minute walk"])


def test_range_claim_for_single_page(tmp):
    r = run("culture for all", "120–121")
    assert r["found"] and r["cite_page"] == "120" and not r["claimed_ok"], r


def test_several_places_and_missing_page(tmp):
    pages = data((1, "3", "Agency first."), (2, "4", "Agency again, at the end the"))["pages"]
    r = run("Agency", "16", pages)
    assert r["found"] and r["cite_page"] is None and r["link"] is None, r
    assert r["candidates"] == ["3", "4"]
    assert run("Agency", "4", pages)["claimed_ok"]
    gap = data((1, "650", "At the end the"), (2, "652", "freedom."))["pages"]
    assert not run("the freedom", "650–652", gap)["found"]


def test_pdf_page_fallback(tmp):
    pages = data((3, None, "Without a number, but"), (4, "40", "with a sequel."))["pages"]
    r = run("Without a number", "PDF p. 3", pages)
    assert r["cite_page"] == "PDF p. 3" and r["claimed_ok"]
    r = run("but with a sequel", "PDF p. 3–4", pages)
    assert r["cite_page"] == "PDF p. 3–4" and r["claimed_ok"], r
    assert not run("but with a sequel", "40", pages)["claimed_ok"]


def test_not_found(tmp):
    r = run("This sentence was freely invented.")
    assert r["found"] is False and r["claimed_ok"] is False and r["link"] is None
    code, out = cli(tmp, SAMPLE, [{"quote": "freely invented", "page": "120"}])
    assert code == 1 and json.loads(out)[0]["found"] is False


def test_group_link(tmp):
    r = run("culture for all", library="groups/123")
    assert r["link"].startswith("zotero://open-pdf/groups/123/items/")


def test_bad_input(tmp):
    good = [{"quote": "culture", "page": "120"}]
    for text, quotes in (
        ({}, good),
        (SAMPLE, {}),
        (SAMPLE, ["culture"]),
        (SAMPLE, [{"quote": "culture"}]),
        (SAMPLE, [{"quote": "culture", "page": 120}]),
    ):
        assert cli(tmp, text, quotes) == (2, ""), quotes
    assert cli(tmp, SAMPLE, good, "--library", "users/../x")[0] == 2
    assert cli(tmp, SAMPLE, good, "--attachment", "A?page=9")[0] == 2


def cli(tmp, text, quotes, *extra):
    """Run main on temporary files, return (exit code, stdout)."""
    paths = [os.path.join(tmp, name) for name in ("text.json", "quotes.json")]
    for path, value in zip(paths, (text, quotes)):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(value, f)
    out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = main([*paths, "--attachment", KEY, *extra])
        except SystemExit as e:
            code = e.code
    out.flush()
    return code, out.buffer.getvalue().decode()


def test_gaps_and_insertions_are_checked(tmp):
    page = data((1, "1", "After 5, 10 years art was free."))["pages"]
    assert not run("510 years", "1", page)["found"]
    assert run("5, 10 years", "1", page)["found"]
    assert not run("art [not] free", "1", page)["found"]
    assert not run("art was [not] free", "1", page)["found"]
    assert run("art [sic] free", "1", data((1, "1", "art free"))["pages"])["found"]


def plan(quotes, pages):
    """highlights() for quotes given as (quote, page) pairs that must all pass the check."""
    results = check(pages, [{"quote": q, "page": p} for q, p in quotes], KEY, "users/0")
    assert all(r["claimed_ok"] for r in results), results
    return highlights(pages, results)


def test_highlights_raw_wording_per_part_and_page(tmp):
    pages = data(
        (4, "40", "Header 40\nThe museum lets go of de-\ncisions, says Doe. Then all of the many\n"),
        (5, "41", "visitors can finally take over the house.\n"),
    )["pages"]
    quote = "[t]he museum [sic] lets go of decisions […] all of the many visitors can finally take over"
    lines, left_out = plan([(quote, "40–41")], pages)
    assert [(h["page"], h["text"]) for h in lines] == [
        (4, "The museum lets go of decisions, says Doe"),
        (4, "Then all of the many"),
        (5, "visitors can finally take over the house"),
    ], lines
    assert lines[0] == {"page": 4, "text": "The museum lets go of decisions, says Doe",
                        "color": "#a28ae5", "tags": ["quotegist"]}
    assert left_out == []


def test_highlights_raw_text_of_other_length(tmp):
    pages = data((1, "1", "Die Straße ist ﬁnal geschlos\xadsen, sagt sie.\n"))["pages"]
    lines, _ = plan([("Straße ist final geschlossen", "1")], pages)
    assert [h["text"] for h in lines] == ["Straße ist final geschlossen, sagt sie"], lines


def test_highlights_word_split_by_page_break(tmp):
    lines, _ = plan([("The autonomy of art has no end", "120–121")], SAMPLE["pages"])
    assert [(h["page"], h["text"]) for h in lines] == [(2, "The au"), (3, "tonomy of art has no end")], lines


def test_highlights_leave_out_short_and_earlier_words(tmp):
    pages = data((1, "1", "Art is truly free. Nobody doubts that at all. Art is truly free.\n"))["pages"]
    lines, left_out = plan([("doubts that at all […] Art is truly free", "1"), ("free", "1")], pages)
    assert [h["text"] for h in lines] == ["Nobody doubts that at all"], lines
    assert left_out == ["PDF p. 1, same words earlier on the page: Art is truly free"], left_out


def test_highlights_quote_split_at_footnote_mark(tmp):
    pages = data((1, "1", "Sie fordern Teilhabe12 für alle Menschen.\n"))["pages"]
    lines, left_out = plan([("Sie fordern Teilhabe […] für alle Menschen", "1")], pages)
    assert [h["text"] for h in lines] == ["Sie fordern Teilhabe12 für alle Menschen"], lines
    assert left_out == []


def test_highlights_once_per_passage(tmp):
    pages = data((1, "1", "The museum lets go of decisions when it opens.\n"))["pages"]
    quote = "The museum lets go of decisions"
    lines, _ = plan([(quote, "1"), ("museum lets go of decisions", "1"), (quote, "1")], pages)
    assert [h["text"] for h in lines] == [quote + " when it opens"], lines


def test_highlights_file(tmp):
    out = os.path.join(tmp, "highlights.jsonl")
    good = [{"quote": "culture for all! And then the culture police", "page": "120"}]
    assert cli(tmp, SAMPLE, good, "--highlights", out)[0] == 0
    with open(out, encoding="utf-8") as f:
        assert [json.loads(line) for line in f] == [{
            "page": 2, "text": "culture for all! And then the culture police",
            "color": "#a28ae5", "tags": ["quotegist"],
        }]
    assert cli(tmp, SAMPLE, [{"quote": "culture for all", "page": "119"}], "--highlights", out)[0] == 1
    with open(out, encoding="utf-8") as f:
        assert f.read() == ""


def test_highlights_need_attachment(tmp):
    out = os.path.join(tmp, "highlights.jsonl")
    cli(tmp, SAMPLE, [])
    paths = [os.path.join(tmp, name) for name in ("text.json", "quotes.json")]
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            code = main([*paths, "--highlights", out])
        except SystemExit as e:
            code = e.code
    assert code == 2 and not os.path.exists(out)


def test_highlights_line_end_hyphen_between_digits(tmp):
    pages = data((1, "1", "It lasted from 1914-\n1918 without end.\n"))["pages"]
    lines, _ = plan([("lasted from 1914-1918 without end", "1")], pages)
    assert [h["text"] for h in lines] == ["lasted from 1914-1918 without end"], lines


def test_highlights_leave_out_text_that_lost_a_mark(tmp):
    for text, quote in (
        ("\u22125 degrees in the shade.\n", "\u22125 degrees in the shade"),
        (".5 per cent of all voters.\n", ".5 per cent of all voters"),
        ("We all met at the Cafe\u0301.\n", "We all met at the Caf\u00e9"),
    ):
        lines, left_out = plan([(quote, "1")], data((1, "1", text))["pages"])
        assert lines == [] and len(left_out) == 1 and "text differs" in left_out[0], (lines, left_out)


def test_highlights_merge_overlapping_quotes(tmp):
    pages = data((1, "1", "The museum lets go of decisions when it opens.\n"))["pages"]
    lines, _ = plan([("go of decisions when it opens", "1"), ("The museum lets go of decisions", "1")], pages)
    assert [h["text"] for h in lines] == ["The museum lets go of decisions when it opens"], lines


def test_highlights_whole_sentence(tmp):
    text = ("One thing ends here.\u00ab11 Furthermore, e.g. the area of Smith et al. (2020), z. B. im 19. "
            "Jahrhundert, plays a role in memory. Another follows.\n")
    lines, _ = plan([("the area of Smith et al", "1")], data((1, "1", text))["pages"])
    assert [h["text"] for h in lines] == [
        "Furthermore, e.g. the area of Smith et al. (2020), z. B. im 19. Jahrhundert, plays a role in memory"
    ], lines


def test_highlights_do_not_widen_without_a_sentence_end(tmp):
    pages = data((1, "1", "Running head " + "word " * 120 + "the quoted words stand here " + "more " * 120 + "end.\n"))["pages"]
    lines, _ = plan([("the quoted words stand here", "1")], pages)
    assert [h["text"] for h in lines] == ["the quoted words stand here"], lines


def test_highlights_sentence_after_numbers(tmp):
    text = "It was seen in 2018.\n3.5 | Ethics Finding out does not tell us how, even 24/7. This is a shift.\n"
    lines, left_out = plan([("does not tell us how", "1")], data((1, "1", text))["pages"])
    assert [h["text"] for h in lines] == ["3.5 | Ethics Finding out does not tell us how, even 24/7"], (lines, left_out)
