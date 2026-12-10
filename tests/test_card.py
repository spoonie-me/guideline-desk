import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import card  # noqa: E402

META = {"title": "T <x>", "year": 2025, "licence": "L", "source_url": "https://example.org/a"}


def quote(text, role="ANSWERS", key="a"):
    return ({"id": key, "text": text, "fragment": False}, META, role, "PDF page 1")


class Card(unittest.TestCase):
    def test_text_is_escaped_and_demo_is_stated(self):
        page = card.render("QUOTES FOUND", "<script>x</script>", [quote("a <b> c")], "")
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
        page = card.render("QUOTES FOUND", "q", [(passage, {**meta, "note": "Older guidance"}, role, where)], "")
        self.assertIn("Older guidance", page)

    def test_flowchart_says_demo_and_credits_who(self):
        page = (ROOT / "flowchart/pph-prevention.html").read_text(encoding="utf-8")
        for words in ("DEMO", "not endorsed by WHO", "CC BY-NC-SA 3.0 IGO"):
            self.assertIn(words, page)


if __name__ == "__main__":
    unittest.main()
