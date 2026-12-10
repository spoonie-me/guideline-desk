import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import index  # noqa: E402


class Lists(unittest.TestCase):
    def test_every_item_keeps_the_words_that_open_the_list(self):
        text = ("9. The following are not recommended for prevention:\n\n9.1 Ergometrine by injection.\n\n"
                "9.2 Carboprost by injection.\n\n9.3 Another drug by injection.\n")
        found = [p["text"] for p in index.passages("d", text)]
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("9. The following are not recommended"))

    def test_a_short_numbered_recommendation_is_not_a_heading(self):
        text = "9.2 Injectable prostaglandins such as carboprost. (Strong recommendation)\n"
        self.assertEqual(len(index.passages("d", text)), 1)


if __name__ == "__main__":
    unittest.main()
