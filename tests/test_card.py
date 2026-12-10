import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import card  # noqa: E402

EN = "Oxytocin (10 IU) is not recommended after 1 minute."
META = {"title": "T <x>", "year": 2025, "licence": "L", "source_url": "https://example.org/a"}


def quote(text, role="ANSWERS", key="a"):
    return ({"id": key, "text": text, "fragment": False}, META, role, "PDF page 1")


class French(unittest.TestCase):
    def test_good_translation_passes(self):
        self.assertEqual(card.french_problem(EN, "L'ocytocine (10 UI) n'est pas recommandée après 1 minute."), "")

    def test_changed_dose_unit_or_lost_not_is_refused(self):
        for french in ("L'ocytocine (100 UI) n'est pas recommandée après 1 minute.",
                       "L'ocytocine (10 mg) n'est pas recommandée après 1 minute.",
                       "L'ocytocine (10 UI) est recommandée après 1 minute."):
            self.assertTrue(card.french_problem(EN, french), french)

    def test_refused_translation_is_not_shown(self):
        page = card.render("QUOTES FOUND", "q", [quote(EN)], {"a": "Texte faux avec 99 UI."}, "")
        self.assertIn("French left out", page)
        self.assertNotIn("Texte faux", page)


class Card(unittest.TestCase):
    def test_text_is_escaped_and_demo_is_stated(self):
        page = card.render("QUOTES FOUND", "<script>x</script>", [quote("a <b> c")], {}, "")
        self.assertNotIn("<script>", page)
        self.assertIn("a &lt;b&gt; c", page)
        self.assertIn("DEMO. Not checked by a clinician", page)

    def test_verdict_only_when_the_tags_agree(self):
        yes, no = quote("X (Recommended)")[0], quote("Y (Not recommended)")[0]
        self.assertEqual(card.verdict([yes]), "Recommended")
        self.assertEqual(card.verdict([yes, no]), "")
        self.assertEqual(card.verdict([yes, {"text": "Z. Not recommended"}]), "")
        self.assertEqual(card.verdict([{"text": "No tag here."}]), "")

    def test_document_warning_is_on_the_card(self):
        passage, meta, role, where = quote("X.")
        page = card.render("QUOTES FOUND", "q", [(passage, {**meta, "note": "Older guidance"}, role, where)], {}, "")
        self.assertIn("Older guidance", page)

    def test_flowchart_says_demo_and_credits_who(self):
        page = (ROOT / "flowchart/pph-prevention.html").read_text(encoding="utf-8")
        for words in ("DEMO", "not endorsed by WHO", "CC BY-NC-SA 3.0 IGO"):
            self.assertIn(words, page)


if __name__ == "__main__":
    unittest.main()
