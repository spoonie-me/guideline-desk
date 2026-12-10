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


def words(text):
    return [p["text"] for p in index.passages("d", text)]


class NothingThatMattersIsLost(unittest.TestCase):
    def test_footer_lines_with_negation_or_dose_stay(self):
        text = "".join(f"[[page {n}]]\nCase {n} of this condition is\nnot recommended.\n" for n in range(1, 7))
        self.assertEqual(sum("not recommended." in w for w in words(text)), 6)
        doses = "".join(f"[[page {n}]]\nThe invented plan {n} uses\n{n} mg daily\n" for n in range(1, 7))
        self.assertEqual(" ".join(words(doses)).count("mg daily"), 6)

    def test_short_words_are_not_taken_for_page_numbers(self):
        self.assertIn("is ill", words("Do not send the baby home if the baby is\nill")[0])
        self.assertIn("iv", words("Give the invented medicine\niv\nafter the birth.")[0])
        self.assertNotIn("42", " ".join(words("A full sentence stands here.\n\n42")))

    def test_verdicts_stay_with_their_recommendation(self):
        for verdict in ("Not recommended", "(Not recommended)"):
            found = words(f"The invented medicine Zed is described here.\n\n{verdict}\n\n"
                          "Another medicine is offered to all people.")
            self.assertIn(verdict, found[0])
        self.assertEqual(index.passages("d", "Not recommended\n\nZed is offered to all people.")[0]["heading"], "")

    def test_dose_cell_is_not_a_heading(self):
        found = index.passages("d", "10 mg every 6 hours\n\nAn unrelated sentence stands here.")
        self.assertEqual(found[0]["heading"], "")

    def test_lead_in_keeps_its_list(self):
        found = words("Do not give:\n\n• the invented medicine Zed to people in group A\n\n"
                      "• the invented medicine Qux to anyone.")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("Do not give:"))

    def test_sentence_across_pages_is_joined(self):
        found = index.passages("d", "[[page 1]]\nStaff should not under any circumstances\n[[page 2]]\n"
                                    "give the invented medicine Zed.")
        self.assertEqual((len(found), found[0]["page"], found[0]["end_page"]), (1, 1, 2))

    def test_cut_off_text_is_flagged(self):
        self.assertTrue(index.passages("d", "give the invented medicine Zed during labour.")[0]["fragment"])
        self.assertFalse(index.passages("d", "Give the invented medicine Zed during labour.")[0]["fragment"])

    def test_old_heading_is_not_carried_far(self):
        text = "[[page 1]]\nPeople with a test condition\n\nFirst sentence here now.\n[[page 9]]\nA much later sentence here."
        self.assertEqual(index.passages("d", text)[-1]["heading"], "")

    def test_microgram_and_gram_are_not_merged(self):
        items = index.passages("a", "Give 100 µg of Zed.") + index.passages("b", "Give 100 g of Zed.")
        self.assertEqual(len(index.Index(items, {}).search("Zed")), 2)

    def test_a_line_starting_with_source_inside_a_sentence_stays(self):
        self.assertIn("do not give Zed", words("Find the\nsource of infection and do not give Zed before that.")[0])

    def test_hyphens_survive_pdf_extraction(self):
        line = '<line xMin="72" xMax="200" yMin="{0}" yMax="{1}"><word>{2}</word></line>'
        page = ('<html xmlns="http://www.w3.org/1999/xhtml"><body><doc><page><flow><block>'
                + line.format(0, 10, "every 4-") + line.format(12, 22, "6 hours.")
                + line.format(40, 50, "A new paragraph starts here.") + "</block></flow></page></doc></body></html>")
        text = fetch.layout_to_text(page)
        self.assertEqual([p["text"] for p in index.passages("d", text)], ["every 4-6 hours.", "A new paragraph starts here."])


def page(*blocks):
    """blocks of lines; a line is (y, [(x0, x1, word)])."""
    xml = '<doc><page height="842">'
    for block in blocks:
        xml += "<block>"
        for y, words in block:
            xml += f'<line xMin="{words[0][0]}" xMax="{words[-1][1]}" yMin="{y}" yMax="{y + 12}">'
            xml += "".join(f'<word xMin="{a}" xMax="{b}">{w}</word>' for a, b, w in words) + "</line>"
        xml += "</block>"
    return xml + "</page></doc>"


class TablesFromPositions(unittest.TestCase):
    def test_a_side_column_is_not_dropped_into_the_sentence(self):
        cells = [[(y, [(449, 509, "Recommended")])] for y in (99, 138, 164)]
        row = [(319, [(160, 400, "Massage is not recommended"), (410, 440, "as"), (449, 465, "Not"),
                      (468, 524, "recommended")]),
               (331, [(177, 429, "to prevent bleeding.")])]
        found = [p["text"] for p in index.passages("d", fetch.layout_to_text(page(*cells, row)))]
        self.assertTrue(any("not recommended as to prevent bleeding. Not recommended" in t for t in found), found)

    def test_sideways_header_footnote_letter_and_page_number_go(self):
        self.assertEqual(fetch.layout_to_text(page([(805, [(28, 34, "6")])], [(647, [(71, 73, "a")])])), "")


class JoiningHasALimit(unittest.TestCase):
    def test_table_like_text_does_not_join_without_end(self):
        found = index.passages("d", "\n\n".join(f"row {n} value alpha beta" for n in range(400)))
        self.assertTrue(all(len(p["text"].split()) <= index.MAX_JOINED for p in found))
        self.assertTrue(all(p["fragment"] for p in found))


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

    def test_a_photo_licence_or_a_late_page_does_not_count(self):
        notice = "Licence: CC BY-NC-SA 3.0 IGO"
        for text in (f"[[page 40]]\n{notice}", "[[page 1]]\nCover photo CC BY-NC-SA 3.0 IGO",
                     f"[[page 1]]\nAll rights reserved.\n{notice}"):
            self.assertFalse(fetch.licence_printed(text, "CC BY-NC-SA 3.0 IGO"))

    def test_licence_must_be_printed_in_the_document(self):
        self.assertTrue(fetch.licence_printed("[[page 2]]\nLicence: CC BY-NC-SA\n3.0 IGO", "CC BY-NC-SA 3.0 IGO"))
        self.assertFalse(fetch.licence_printed("[[page 2]]\nAll rights reserved.", "CC BY-NC-SA 3.0 IGO"))

    def test_sources_are_complete_and_allowed(self):
        sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
        self.assertEqual(len({s["id"] for s in sources}), 10)
        for source in sources:
            fetch.check_url(source["pdf_url"])
            self.assertIn(source["licence"], fetch.LICENCES)


class SubItems(unittest.TestCase):
    def test_list_opening_stays_with_its_items_across_a_table_side_column(self):
        text = ("7. Only one of the following should be used, as set out below:\n\nRecommended\n\nUpdated\n\n"
                "Postpartum interventions to prevent bleeding\n\n7.1 Drug A is recommended for all births.\n")
        got = [u["text"] for u in index.units(text)]
        self.assertEqual(len(got), 1)
        self.assertIn("Only one of the following", got[0])
        self.assertIn("Postpartum interventions to prevent bleeding 7.1 Drug A", got[0])


class SubItemsAfterALabel(unittest.TestCase):
    def test_label_kept_as_its_own_block_does_not_separate_them(self):
        text = ("7. Only one of the following should be used, as set out below:\n\nRecommended\n\n"
                "Postpartum interventions to prevent postpartum haemorrhage\n\n7.1 Drug A is recommended for all births.\n")
        got = [u["text"] for u in index.units(text)]
        self.assertEqual(len(got), 1)
        self.assertIn("Only one of the following", got[0])
        self.assertIn("haemorrhage 7.1 Drug A", got[0])


class Demo(unittest.TestCase):
    def test_demo_document_says_it_is_invented(self):
        meta = json.loads((ROOT / "demo/corpus/example-guideline/meta.json").read_text(encoding="utf-8"))
        self.assertIn("INVENTED", meta["title"])


if __name__ == "__main__":
    unittest.main()
