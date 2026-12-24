"""Heads and titles of the tafsirs' contents, on small books."""
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tafsir_contents as T  # noqa: E402


def book(sections):
    """sections: [(title, [(text, [(surah, ayah)])])]"""
    conn = sqlite3.connect(":memory:")
    conn.executescript("CREATE TABLE sections(id INTEGER PRIMARY KEY, ordinal, title);"
                       "CREATE TABLE entries(id INTEGER PRIMARY KEY, section_id, seq, text_vocalized);"
                       "CREATE TABLE verse_references(entry_id, surah, ayah);")
    n = 0
    for i, (title, entries) in enumerate(sections, 1):
        conn.execute("INSERT INTO sections VALUES (?,?,?)", (i, i, title))
        for seq, (text, refs) in enumerate(entries, 1):
            n += 1
            conn.execute("INSERT INTO entries VALUES (?,?,?,?)", (n, i, seq, text))
            conn.executemany("INSERT INTO verse_references VALUES (?,?,?)", [(n, *r) for r in refs])
    return conn


KURSI = "الله لا إله إلا هو الحي القيوم لا تأخذه سنة ولا نوم"
BAQARA = ("سورة البقرة", [
    ("سورة البقرة مدنية", []),
    ("ذلك الكتاب لا ريب فيه هدى للمتقين الإشارة إلى الكتاب", [(2, 2)]),
    # opens with 2:3 and quotes 2:255 further on
    ("الذين يؤمنون بالغيب ويقيمون الصلاة صفة للمتقين، وسيأتي " + KURSI, [(2, 3), (2, 255)]),
    ("والذين يؤمنون بما أنزل إليك وما أنزل من قبلك عطف", [(2, 4)]),
    ("المسألة الأولى: في الإيمان. وفيه كلام", []), ("كلام آخر", []), ("المسألة الثانية: في اليقين", []),
    ("أولئك على هدى من ربهم وأولئك هم المفلحون خبر", [(2, 5)])])


class Heads(unittest.TestCase):
    def test_a_verse_quoted_ahead_is_not_a_head(self):
        got = T.index("x", book([BAQARA]))
        self.assertEqual(got[(2, 1)], (1, 1))
        self.assertEqual(got[(2, 3)], (3, 3))
        self.assertEqual(got[(2, 4)], (4, 7))
        self.assertEqual(got[(2, 255)], (8, 8))   # belongs to the last passage, not to entry 3

    def test_the_first_words_then_a_comment(self):
        w, _ = T.opening((2, 275), T.consonants("الذين يأكلون الربا أي يأخذونه فيعم سائر أنواع الانتفاع"))
        self.assertGreater(w, 1)

    def test_an_ayah_that_is_not_quoted_does_not_open(self):
        self.assertEqual(T.opening((2, 275), T.consonants("قال الإمام رحمه الله في هذا الموضع كلاما طويلا"))[0], 0)

    def test_numbered_entries_and_a_surah_named_otherwise(self):
        conn = book([("تفسير سورة الزمر", [("آ. (75) قوله: حافين", []), ("سورة الطول آ. (1) قوله: حم", []), ("آ. (2) قوله: تنزيل", [])])])
        got = T.index("x", conn)
        self.assertEqual((got[(39, 75)], got[(40, 1)], got[(40, 2)]), ((1, 1), (2, 2), (3, 3)))

    def test_a_surah_filed_under_the_introduction_keeps_its_place(self):
        conn = book([("المقدمة", [("خطبة الكتاب", [])]), BAQARA])
        conn.execute("INSERT INTO entries VALUES (20, 1, 2, 'سورة آل عمران مدنية')")   # section 1, but last in the book
        tops = [(t, e) for d, t, e in T.contents("x", conn) if d == 0]
        self.assertEqual(tops, [("المقدمة", 1), ("سورة البقرة", 2), ("سورة آل عمران", 20)])


class Titles(unittest.TestCase):
    def test_rows(self):
        rows = T.contents("x", book([BAQARA]))
        self.assertEqual(rows[0], (0, "سورة البقرة", 1))
        self.assertEqual([(d, e) for d, _, e in rows[1:]], [(1, 2), (1, 3), (1, 4), (2, 5), (2, 7), (1, 8)])
        self.assertTrue(rows[1][1].startswith("البقرة 2 ﴿"))
        self.assertEqual(rows[4][1], "المسألة الأولى: في الإيمان")

    def test_prose_is_not_a_heading(self):
        for text in ("ذكر سبحانه وتعالى حال المؤمنين", "فصل لربك وانحر", "كتاب أنزل إليك", "أصل هذا اللفظ"):
            self.assertIsNone(T.heading(text), text)

    def test_every_ayah_has_words(self):
        self.assertEqual(len(T.SOLID), 6236)
        self.assertTrue(all(T.SOLID.values()))


if __name__ == "__main__":
    unittest.main()
