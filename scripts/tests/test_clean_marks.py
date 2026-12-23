"""Marks removed from the books, and what must survive."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clean_marks import clean_marks, next_name  # noqa: E402

CASES = [
    ("وفى الحديث@HAD04 : «من فوق»", "وفى الحديث : «من فوق»"),
    ("مشورا (¬3) وقال", "مشورا وقال"),
    ("الآية [ 74 \\ 31 ] ، وقوله", "الآية [ 74 : 31 ] ، وقوله"),
    ("الآية \\ 20. فنسخ", "الآية 20. فنسخ"),
    ("قال : | % هم ضربوا قراقر % | مقدمة تولت % وهي", "قال : * هم ضربوا قراقر * مقدمة تولت * وهي"),
    ("منصبا % % شطري", "منصبا * شطري"),
    ("مطاوع *!كافه \\*!كيفا", "مطاوع كافه كيفا"),
    ("قوله : ? < لا جلب > ? قيل", "قوله : «لا جلب» قيل"),
    ("وقرئ / < بورقكم > / ، ويقال", "وقرئ «بورقكم» ، ويقال"),
    ("المعلومة ![image filename](./0505G.pdf_page_1.png) هي", "المعلومة هي"),
    ("فصل الاختلاف والوهم </span> قوله", "فصل الاختلاف والوهم قوله"),
    ("جام~ع ممتهنة. ~~القول", "جامع ممتهنة. القول"),
    ("=الحرى- ### || ج حرار", "=الحرى- ج حرار"),
    ("له كثوة # بمعنى", "له كثوة بمعنى"),
    ("كريم. * * * وبعد", "كريم. * * * وبعد"),
    ("> ? فليصمه البقرة 185 ? < وقوله", "فليصمه البقرة 185 وقوله"),
    ("=======", "* * *"),
    ("نص سليم  بمسافتين (3) [كذا]", "نص سليم  بمسافتين (3) [كذا]"),
]


class CleanMarks(unittest.TestCase):
    def test_cases(self):
        for raw, want in CASES:
            with self.subTest(raw):
                self.assertEqual(clean_marks(raw), want)
                self.assertEqual(clean_marks(want), want)

    def test_wasit_headings_kept(self):
        self.assertEqual(clean_marks("جزء & الباب الثاني & وفيه"), "جزء الباب الثاني وفيه")
        self.assertEqual(clean_marks("جزء & الباب الثاني & وفيه", True), "جزء & الباب الثاني & وفيه")

    def test_revision_names(self):
        self.assertEqual(next_name("a.db.deflate"), "a-v2.db.deflate")
        self.assertEqual(next_name("a-tashkil-v1.db.deflate"), "a-tashkil-v2.db.deflate")


if __name__ == "__main__":
    unittest.main()
