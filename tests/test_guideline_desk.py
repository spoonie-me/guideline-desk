import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import fetch  # noqa: E402
import index  # noqa: E402
import mcp_stdio  # noqa: E402
import server  # noqa: E402

META = {"title": "Test Guideline", "year": 2025, "licence": "CC BY 4.0", "source_url": "https://example.org/a"}
TEXT = """[[page 1]]
1. Bleeding after birth

Treatment

Give the invented medicine Zed, 7 units, only after the placenta is out.

Do not give the invented medicine Qux to anyone with a test condition.

[[page 2]]
Source: reproduced from another publisher, bleeding treatment table.

Fig. 2 Bleeding treatment flow chart for all patients

See [a link](https://evil.example) and <b>bold</b> about bleeding treatment @here.
"""


def unescape(markdown):
    return html.unescape(re.sub(r"\\(.)", r"\1", markdown)).replace("​", "")


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.add("test-doc", TEXT, META)
        old, server.ROOT = server.ROOT, self.root
        server._cache.clear()
        self.addCleanup(setattr, server, "ROOT", old)

    def add(self, name, text, meta):
        folder = self.root / "corpus" / name
        folder.mkdir(parents=True)
        (folder / "doc.txt").write_text(text, encoding="utf-8")
        (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    def ask(self, question, picks):
        out = server.answer_with_quotes(question, picks)
        return out, Path(out["report_saved_to"]).read_text(encoding="utf-8")

    def first(self, question, word):
        found = server.find_passages(question)["passages"]
        return next(p["id"] for p in found if word in p["text"])


class Splitting(Base):
    def test_same_text_gives_same_ids(self):
        self.assertEqual([p["id"] for p in index.passages("d", TEXT)], [p["id"] for p in index.passages("d", TEXT)])

    def test_every_passage_is_verbatim_in_the_source(self):
        flat = " ".join(TEXT.split())
        for passage in index.passages("d", TEXT):
            self.assertIn(passage["text"], flat)

    def test_heading_and_page_are_kept(self):
        passage = index.passages("d", TEXT)[0]
        self.assertEqual((passage["page"], passage["heading"]), (1, "1. Bleeding after birth > Treatment"))

    def test_credited_blocks_and_captions_are_left_out(self):
        joined = " ".join(p["text"] for p in index.passages("d", TEXT))
        self.assertNotIn("reproduced", joined)
        self.assertNotIn("flow chart", joined)

    def test_hyphen_at_line_end_is_kept_not_guessed(self):
        found = index.passages("d", "Care in the post-\npartum period is described here.")
        self.assertEqual(found[0]["text"], "Care in the post-partum period is described here.")

    def test_windows_line_endings(self):
        self.assertEqual(len(index.passages("d", TEXT.replace("\n", "\r\n"))), len(index.passages("d", TEXT)))

    def test_running_headers_are_dropped(self):
        text = "".join(f"[[page {n}]]\nBig Invented Guideline {n}\n\nParagraph number {n} says something.\n"
                       for n in range(1, 9))
        self.assertNotIn("Big Invented", " ".join(p["text"] + p["heading"] for p in index.passages("d", text)))

    def test_long_paragraph_is_split_and_marked_without_losing_words(self):
        text = " ".join(f"Sentence {n} has exactly six words." for n in range(120))
        found = index.passages("d", text)
        self.assertGreater(len(found), 1)
        self.assertTrue(found[0]["part"].startswith("1 of "))
        self.assertEqual(" ".join(p["text"] for p in found), text)

    def test_identical_text_shown_once_newest_first(self):
        items = index.passages("old", TEXT) + index.passages("new", TEXT)
        found = index.Index(items, {"old": 2017, "new": 2025}).search("invented medicine Zed")
        self.assertEqual((found[0]["doc"], found[0]["also_in"]), ("new", ["old"]))

    def test_different_numbers_are_not_merged(self):
        items = index.passages("a", "Give Zed 7 units to the person.") + index.passages("b", "Give Zed 70 units to the person.")
        self.assertEqual(len(index.Index(items, {}).search("Zed units")), 2)


class Answers(Base):
    def test_quote_is_word_for_word_with_source_and_licence(self):
        key = self.first("medicine Zed", "Zed")
        out, report = self.ask("medicine Zed", [{"id": key, "role": "ANSWERS"}])
        self.assertEqual(out["result"], "QUOTES FOUND")
        for wanted in ("Give the invented medicine Zed, 7 units, only after the placenta is out.",
                       "Test Guideline, 2025", "PDF page 1", "CC BY 4.0", "Not clinical advice"):
            self.assertIn(wanted, unescape(report))

    def test_empty_picks_say_not_found(self):
        out, report = self.ask("medicine Zed", [])
        self.assertEqual(out["result"], "NOT FOUND")
        self.assertEqual(out["quotes"], [])
        self.assertNotIn("7 units", report)

    def test_dose_question_with_no_passage_gives_no_number(self):
        out, report = self.ask("dose of unknownium", [])
        self.assertEqual(out["result"], "NOT FOUND")
        self.assertIn("nothing matched", report)

    def test_unknown_id_is_bad_pick_and_not_replaced(self):
        out, report = self.ask("medicine Zed", [{"id": "test-doc-p9-00000000", "role": "ANSWERS"}])
        self.assertEqual((out["result"], out["quotes"]), ("NOT FOUND", []))
        self.assertIn("BAD PICK", report)

    def test_id_from_another_question_is_rejected(self):
        self.add("other", "[[page 1]]\nKeep the newborn warm with a blanket.", META)
        key = self.first("newborn blanket", "blanket")
        out, _ = self.ask("medicine Zed", [{"id": key, "role": "ANSWERS"}])
        self.assertEqual(out["bad_picks"], [key])

    def test_related_only_is_not_called_an_answer(self):
        key = self.first("medicine Zed", "Zed")
        out, _ = self.ask("medicine Zed", [{"id": key, "role": "related"}])
        self.assertTrue(out["result"].startswith("NO DIRECT ANSWER"))

    def test_wrong_role_is_an_error(self):
        with self.assertRaises(ValueError):
            server.answer_with_quotes("medicine Zed", [{"id": "x", "role": "BEST"}])

    def test_more_than_five_picks_is_an_error(self):
        text = "\n\n".join(f"Bleeding treatment statement number {n} here." for n in range(8))
        self.add("many", text, META)
        picks = [{"id": p["id"], "role": "ANSWERS"} for p in server.find_passages("bleeding treatment")["passages"][:6]]
        with self.assertRaises(ValueError):
            server.answer_with_quotes("bleeding treatment", picks)

    def test_markup_in_source_cannot_make_links_or_html(self):
        key = self.first("bleeding bold link", "evil")
        _, report = self.ask("bleeding bold link", [{"id": key, "role": "ANSWERS"}])
        self.assertNotIn("](https://", report)
        self.assertNotIn("<b>", report)

    def test_patient_details_are_not_stored(self):
        for question in ("Zed for Mrs Cohen", "Zed, born on 3 May", "Zed 12/03/1991", "Zed id 123456789"):
            _, report = self.ask(question, [])
            self.assertNotIn(question, unescape(report))
            self.assertIn("not stored", report)

    def test_ordinary_numbers_are_not_treated_as_private(self):
        _, report = self.ask("Zed at 37 weeks, 500 ml loss", [])
        self.assertIn("500 ml", unescape(report))

    def test_empty_and_huge_questions_are_refused(self):
        for question in ("  ", "z" * 501):
            with self.assertRaises(ValueError):
                server.find_passages(question)


class Files(Base):
    def test_document_without_licence_is_refused(self):
        self.add("bare", "Some words in a file here.", {"title": "x", "year": 2020, "source_url": "https://e.org"})
        with self.assertRaisesRegex(ValueError, "licence"):
            server.list_documents()

    def test_symlink_out_of_the_folder_is_refused(self):
        outside = tempfile.NamedTemporaryFile("w", delete=False)
        outside.write("secret words that must not be read")
        outside.close()
        self.addCleanup(Path(outside.name).unlink)
        folder = self.root / "corpus" / "linked"
        folder.mkdir()
        (folder / "meta.json").write_text(json.dumps(META))
        try:
            (folder / "doc.txt").symlink_to(outside.name)
        except OSError:
            self.skipTest("links are not allowed here")
        with self.assertRaisesRegex(ValueError, "outside"):
            server.list_documents()

    def test_too_large_document_is_refused(self):
        self.add("big", "word " * 1_700_000, META)
        with self.assertRaisesRegex(ValueError, "larger"):
            server.list_documents()

    def test_missing_corpus_says_what_to_do(self):
        server.ROOT = self.root / "nowhere"
        with self.assertRaisesRegex(ValueError, "fetch.py"):
            server.list_documents()

    def test_changed_file_is_read_again(self):
        server.find_passages("Zed")
        (self.root / "corpus" / "test-doc" / "doc.txt").write_text("Only the word Wib is described here now.")
        self.assertEqual(server.find_passages("Zed")["passages"], [])


class Protocol(Base):
    def test_schema_error_shows_the_right_shape(self):
        reply = mcp_stdio.handle({"id": 1, "method": "tools/call", "params": {
            "name": "answer_with_quotes", "arguments": {"question": "q", "picks": ["abc"]}}}, "g", server.TOOLS)
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("role", reply["result"]["content"][0]["text"])

    def test_three_tools(self):
        reply = mcp_stdio.handle({"id": 1, "method": "tools/list"}, "g", server.TOOLS)
        self.assertEqual([t["name"] for t in reply["result"]["tools"]],
                         ["list_documents", "find_passages", "answer_with_quotes"])


class Fetching(unittest.TestCase):
    def test_only_listed_hosts_over_https(self):
        for url in ("http://iris.who.int/x", "https://iris.who.int.evil.example/x", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                fetch.check_url(url)

    def test_licence_must_be_printed_in_the_document(self):
        self.assertTrue(fetch.licence_printed("[[page 2]]\nLicence: CC BY-NC-SA\n3.0 IGO", "CC BY-NC-SA 3.0 IGO"))
        self.assertFalse(fetch.licence_printed("[[page 2]]\nAll rights reserved.", "CC BY-NC-SA 3.0 IGO"))

    def test_sources_are_complete_and_allowed(self):
        sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual(len({s["id"] for s in sources}), 11)
        for source in sources:
            fetch.check_url(source["pdf_url"])
            self.assertIn(source["licence"], fetch.LICENCES)


class Demo(unittest.TestCase):
    def test_demo_document_says_it_is_invented(self):
        meta = json.loads((ROOT / "demo/corpus/example-guideline/meta.json").read_text(encoding="utf-8"))
        self.assertIn("INVENTED", meta["title"])


if __name__ == "__main__":
    unittest.main()
