# Stray characters in the books

First pass: 23 December 2026. Tool: `scripts/clean_marks.py` (dry run by default, `--write` packages new revisions).

## Done
- 85 of the 143 books cleaned, plus the vocalized editions of 7 of them (92 files, new names `-v2`; the old files stay on the release).
- Removed: `|`, `#`, `~~`, `$`, `^`, `&`, lone `+` and `=`, `(¬1)` note calls, `@HAD04` tags, `CHECK`, HTML, image links,
  `*!` (Taj al-Arus), invisible characters. Converted: `%` between verse halves to `*`; `[74 \ 31]` to `[74 : 31]`; `? < … > ?` to `«…»`.
- Every changed field keeps the same Arabic letters; entry ids and sections are unchanged.
- `build_openiti.py` applies the same rules to new builds.
- Bundled in the apps: `\32` in Asbab al-Nuzul (entry 186), invisible characters in Muyassar (2 entries) and Jalalayn (3).
- No stray marks were found in the main Ihya text, Bukhari, Muslim or the bundled Lisan.
- al-Wasit: headings were wrapped in `&`. The shared book has none; Ihyaa's library importer still reads them from the
  original edition to show headings in bold.

## Contents and spacing, 24 December 2026 (`scripts/book_contents.py`)
- 37 books have a `contents` table (25 al-Ghazali, 12 hadith; 27,300 divisions). None for Bulugh al-Maram and Musnad Ahmad (the source
  has no abwab titles); al-Adab al-Mufrad and al-Arbaun already have a section per bab.
- Spaces before punctuation and inside brackets removed in 140 books. Letters unchanged, except stray nuns (Bidayat al-Hidaya)
  and manuscript leaf marks (Shifa al-Ghalil).
- Mihakk al-Nazar: the scanned text is replaced by Ihyaa's typed one, with new ids (sections 10001+, entries 100001+).
- To publish, in this order: upload the new `dist/*.deflate` and `manifest.json` to `library-v1`, check the URLs, then push `catalog/`.

## Contents of the tafsirs, 24 December 2026 (`scripts/tafsir_contents.py`, run by `book_contents.py`)
- 36 of the 38 tafsir and ahkam books: surah, twenty ayat, the ayah a passage opens with, then the author's own headings in long passages.
  None for Ahkam al-Quran (al-Bayhaqi) and Tafsir Ibn Wahb: nothing finer than their sections.
- `ayah_index` rebuilt in the same pass: on Ibn Ashur, the passage opens with the ayah asked for in 94% of cases (50% before); al-Razi 94%
  (70%). New for al-Manar, Zahrat al-Tafasir, Ibn Abi Hatim and al-Jassas.
- Entry ids are the order of the book. The source files some surahs and kitabs under its introduction (al-Bahr al-Muhit, al-Jassas,
  Abu Dawud, al-Nasai, al-Mustadrak): contents follow the ids, so they are back in their place. Sections were not changed.

## To do (needs the printed text or a decision)
Counts are occurrences in `text_vocalized`.

| Book | What remains | Note |
|---|---|---|
| al-Zahir fi maani (Ibn al-Anbari) | about 7,400 bare numbers such as `(3)` | mostly note calls; check they are not real numbers before removing |
| al-Sihah (al-Jawhari) | about 6,500 bare numbers such as `(3)` | same |
| Taj al-Arus | about 1,600 empty `( )` or `[ ]` | the root letters are missing in the source |
| Minhaj al-Abidin | OCR: misread words, `ݣ` (5), wrong letters inside verses | needs a better edition; verses are affected |
| Diwan al-Adab (al-Farabi) | typing noise in Latin letters (`d: sprji`) in about 5 entries | restore from print |
| Qamus Arabi-Farsi | `=…-` around headwords | a structure of the source; could become real headwords |
| Tafsir Ibn Atiyya, al-Kashshaf | long dotted lines (235 and 134) | some mark omitted text |
| al-Mustasfa | verse quotes had reversed marks, removed | quotes could be restored |
| al-Durr al-Masun, Zilal, Nazm al-Mustazab, al-Nihaya | isolated `÷`, `•`, `·` | 1, 1, 11 and 1 |

Foreign words in Tafsir al-Manar and Zilal are the authors' own: keep them.

Also: `scripts/verify.py` reports 25 tafsir books with "entry too long", unrelated to the marks. The unfinished tashkil
runs (Mihakk, Maarij al-Quds, Tahafut, Fadaih, Iqtisad, Mizan) may have to restart: their source text changed.
