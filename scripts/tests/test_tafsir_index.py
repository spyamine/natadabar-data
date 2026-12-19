"""Surah boundaries in build_index, using page data from al-Biqa'i (islamweb bk 214)."""
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tafsir_index import build_index, surah_hint, tail_pages  # noqa: E402


def index(pages):
    conn = sqlite3.connect(":memory:")
    build_index(pages, conn)
    return {(s, a): (f, l) for s, a, f, l in conn.execute("SELECT * FROM ayah_index")}


# The table of contents opens Quraysh, al-Ma'un and al-Kawthar two pages early.
EARLY_TOC = [
    (6214, "سورة الفيل", True, [(105, 3)], "fil 3"),
    (6215, "سورة قريش", True, [(105, 4)], "fil 4"),
    (6216, "سورة قريش", False, [(5, 75), (105, 5)], "fil 5"),
    (6217, "سورة قريش", False, [(106, 2)], "quraysh 2"),   # early copy of 6219
    (6218, "سورة قريش", False, [(106, 1), (106, 3)], "quraysh 1"),
    (6219, "سورة قريش", False, [(106, 2)], "quraysh 2"),
    (6220, "سورة الماعون", True, [(106, 3)], "quraysh 3"),
    (6221, "سورة الماعون", False, [(9, 17), (9, 28), (106, 4)], "quraysh 4"),
    (6222, "سورة الماعون", False, [], "سوره الدين وتسمي ارايت"),
    (6223, "سورة الماعون", False, [(100, 6), (103, 2), (104, 3), (107, 1), (107, 2)], "maun 1"),
    (6224, "سورة الماعون", False, [(107, 2)], "maun 2"),
    (6225, "سورة الماعون", False, [(107, 3)], "maun 3"),
    (6226, "سورة الماعون", False, [(107, 4)], "maun 4"),
    (6227, "سورة الماعون", False, [(107, 5)], "maun 5"),
    (6228, "سورة الكوثر", True, [(107, 6)], "maun 6"),
    (6229, "سورة الكوثر", False, [(8, 3), (107, 7)], "maun 7"),
    (6230, "سورة الكوثر", False, [], "سوره الكوثر"),
    (6231, "سورة الكوثر", False, [(10, 58), (108, 1)], "kawthar 1"),
]


class BoundaryTests(unittest.TestCase):
    def test_early_toc_keeps_last_ayat_with_their_surah(self):
        got = index(EARLY_TOC)
        self.assertEqual(got[(105, 5)], (6216, 6216))
        self.assertEqual(got[(106, 3)], (6220, 6220))
        self.assertEqual(got[(106, 4)], (6221, 6221))
        self.assertEqual(got[(107, 1)], (6222, 6223))
        self.assertEqual(got[(107, 6)], (6228, 6228))
        self.assertEqual(got[(107, 7)], (6229, 6229))
        self.assertEqual(got[(108, 1)], (6230, 6231))

    def test_early_copy_of_a_page_is_ignored(self):
        got = index(EARLY_TOC)
        self.assertEqual(got[(106, 1)], (6218, 6218))
        self.assertEqual(got[(106, 2)], (6219, 6219))

    def test_tail_pages_belong_to_the_previous_chapter(self):
        self.assertEqual(tail_pages(EARLY_TOC), {6215, 6216, 6220, 6221, 6228, 6229})

    def test_intro_quoting_the_finished_surah_is_not_a_tail(self):
        got = index([(1, "سورة الكوثر", True, [(108, 1)], "a"), (2, "سورة الكوثر", False, [(108, 3)], "b"),
                     (3, "سورة الكافرون", True, [(108, 3)], "سوره الكافرون"), (4, "سورة الكافرون", False, [(109, 1)], "d")])
        self.assertEqual(got[(109, 1)], (3, 4))

    def test_inexact_early_intro_does_not_hide_the_last_ayah(self):
        got = index(EARLY_TOC + [(6232, "سورة الكوثر", False, [(108, 2)], "kawthar 2"),
                                 (6233, "سورة الكافرون", True, [(109, 1)], "سوره الكافرون، نسخه"),
                                 (6234, "سورة الكافرون", False, [(108, 3)], "kawthar 3"),
                                 (6235, "سورة الكافرون", False, [], "سوره الكافرون"),
                                 (6236, "سورة الكافرون", False, [(109, 1)], "kafirun 1")])
        self.assertEqual(got[(108, 2)], (6232, 6232))
        self.assertEqual(got[(108, 3)], (6234, 6234))
        self.assertEqual(got[(109, 1)], (6235, 6236))

    def test_intro_quoting_a_later_ayah_does_not_skip_the_first_ones(self):
        pages = [p if p[0] != 6222 else (6222, p[1], p[2], [(107, 5)], p[4]) for p in EARLY_TOC]
        got = index(pages)
        self.assertEqual(got[(107, 2)], (6224, 6224))
        self.assertEqual(got[(107, 5)], (6227, 6227))

    def test_page_opening_the_next_surah_is_not_a_tail(self):
        pages = [p if p[0] != 6223 else (6223, p[1], p[2], [(106, 4), (107, 1)], p[4]) for p in EARLY_TOC if p[0] != 6222]
        self.assertEqual(index(pages)[(107, 1)], (6223, 6223))
        self.assertEqual(index(pages)[(106, 4)][0], 6221)

    def test_introduction_served_only_early_explains_ayah_one(self):
        # al-Hujurat: introduction, then 48:29, then 49:2; the source has no page for 49:1
        pages = EARLY_TOC[:6] + [(6220, "سورة الماعون", True, [], "سوره الدين"),
                                 (6221, "سورة الماعون", False, [(106, 4)], "quraysh 4"),
                                 (6222, "سورة الماعون", False, [(107, 2)], "maun 2")] + EARLY_TOC[11:]
        got = index(pages)
        self.assertEqual(got[(106, 4)], (6221, 6221))
        self.assertEqual(got[(107, 1)], (6220, 6220))
        self.assertEqual(got[(107, 2)], (6222, 6224))

    def test_names_used_by_al_biqai(self):
        for title, n in (('سورة " المائدة', 5), ("سورة آلم السجدة", 32), ("سورة ن", 68), ("سورة التطفيف", 83),
                         ("سورة لم يكن", 98), ("سورة تبت", 111)):
            self.assertEqual(surah_hint(title), n, title)


if __name__ == "__main__":
    unittest.main()
