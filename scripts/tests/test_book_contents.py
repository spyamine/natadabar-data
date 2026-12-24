import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import book_contents as b  # noqa: E402


class Heads(unittest.TestCase):
    def one(self, slug, text, *expected):
        self.assertEqual(b.heads(slug, text), list(expected))

    def test_sunan(self):
        self.one("sunan_abi_dawud", "باب النهي عن التلقين 908 حدثنا عبد الوهاب", (1, "باب النهي عن التلقين"))
        self.one("sunan_al_nasai", "غسل اليدين 84 أخبرنا محمد", (1, "غسل اليدين"))
        self.one("sunan_al_darimi", "ومن كتاب الحدود باب رفع القلم عن ثلاثة 2296 حدثنا عفان", (1, "باب رفع القلم عن ثلاثة"))
        self.one("sunan_abi_dawud", "2670 حدثنا سعيد بن منصور باب")
        self.one("sunan_abi_dawud", "حدثنا مسدد عن يحيى 12 حدثنا")

    def test_levels(self):
        self.one("sahih_ibn_hibban", "باب العفو ذكر الإخبار عما يجب على المرء 5691 - أخبرنا الحسن", (1, "باب العفو"), (2, "ذكر الإخبار عما يجب على المرء"))
        self.one("sahih_ibn_khuzayma", "جماع أبواب الأحداث ( 26 ) باب ذكر وجوب الوضوء . 17 - حدثنا", (1, "جماع أبواب الأحداث"), (2, "باب ذكر وجوب الوضوء"))

    def test_other_layouts(self):
        self.one("al_mustadrak_hakim", "222 - أبواب الغسل من الجنابة 557 - حدثنا أبو العباس", (1, "أبواب الغسل من الجنابة"))
        self.one("al_mustadrak_hakim", "4519 - أخبرني عبد الله بن الحسين 12 - حدثنا")
        self.one("0656ibncabdqawimundhiri_targhibwatarhib", "رواه مسلم 11 الترهيب من الربا 2837 عن أبي هريرة", (1, "الترهيب من الربا"))
        self.one("0510ibnmascudbaghawi_masabihsunna", "[1 - باب] من الصحاح: 191 - عن أبي مالك")
        self.one("sahih_ibn_hibban", "فصل 38 - أخبرنا", (1, ""))


class Contents(unittest.TestCase):
    def test_kitab_then_bab_without_repeats(self):
        c = sqlite3.connect(":memory:")
        c.executescript("CREATE TABLE sections(id,ordinal,title); CREATE TABLE entries(id,section_id,seq,text_vocalized);")
        c.executemany("INSERT INTO sections VALUES (?,?,?)", [(1, 1, "كتاب الصلاة — باب أ …"), (2, 2, "كتاب الصلاة — باب ب"), (3, 3, "كتاب الزكاة")])
        c.executemany("INSERT INTO entries VALUES (?,?,?,?)", [(1, 1, 1, "باب المواقيت 1 حدثنا"), (2, 2, 1, "باب الأذان 2 حدثنا"),
                                                              (3, 2, 2, "باب الأذان 3 حدثنا"), (4, 3, 1, "4 حدثنا")])
        self.assertEqual(b.hadith_contents("sunan_abi_dawud", c),
                         [(0, "كتاب الصلاة", 1), (1, "باب المواقيت", 1), (1, "باب الأذان", 2), (0, "كتاب الزكاة", 4)])


class Spacing(unittest.TestCase):
    def test_only_spaces_move(self):
        for slug in ("al_mustadrak_hakim", "0505ghazali_munqidh"):
            self.assertEqual(b.space(slug, "قال : نعم ، ثم ( سكت ) . انتهى"), "قال: نعم، ثم (سكت). انتهى")
        self.assertEqual(b.space("x", "صدر البيت ... عجزه"), "صدر البيت ... عجزه")
        self.assertEqual(b.space("x", "شي ء"), "شيء")

    def test_stray_nun_with_or_without_vowel(self):
        self.assertEqual(b.space("0505ghazali_bidayathidaya", "الآيات؛ نَ فاحفظها"), "الآيات؛ فاحفظها")


if __name__ == "__main__":
    unittest.main()
