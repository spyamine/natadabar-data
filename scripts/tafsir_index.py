"""Ayah index for verse-ordered tafsir books.

islamweb tafsir pages link every quoted verse with explicit surah/ayah data (scraped into verse_references,
in document order). A passage's *head* is the first quote on a page that keeps the walk moving forward in the
current surah; passages run from one head to the next. The result, `ayah_index(surah, ayah, first_entry_id,
last_entry_id)`, answers "which pages explain this ayah" for all 6,236 ayahs the book covers.
"""
import json
import re
from pathlib import Path

from common import ROOT, normalize

SURAHS = json.loads((ROOT / "data" / "surahs.json").read_text())
AYAHS = {s["n"]: s["ayahs"] for s in SURAHS}
MAX_JUMP = 40        # a head may move at most this many ayahs ahead of the previous head
NEXT_SURAH_MAX = 8   # ...or open a later surah at one of its first ayahs

_ALIASES = {1: ["فاتحه الكتاب", "ام القران", "الحمد", "ام الكتاب"], 17: ["الاسراء", "بني اسرائيل"], 9: ["براءه", "التوبه"],
            32: ["الم السجده"], 68: ["ن", "القلم"], 83: ["التطفيف"], 98: ["لم يكن"], 111: ["تبت", "المسد"],
            40: ["غافر", "المومن", "الطول"], 41: ["فصلت", "حم السجده"], 47: ["محمد", "القتال"], 76: ["الانسان", "الدهر"], 114: ["الناس"]}


def _name_table():
    table = {}
    for s in SURAHS:
        names = [normalize(s["name_ar"])] + _ALIASES.get(s["n"], [])
        for n in names:
            table[n.replace("ة", "ه")] = s["n"]
    return table


NAMES = _name_table()


def surah_hint(title: str):
    """Surah number named in a section title such as 'تفسير سورة آل عمران', else None."""
    words = re.sub(r"[^\w\s]", " ", normalize(title)).split()
    for i, w in enumerate(words):
        if w == "سوره":
            rest = words[i + 1:i + 4]
            for k in range(len(rest), 0, -1):  # longest name first
                n = NAMES.get(" ".join(rest[:k]))
                if n:
                    return n
    return None


def _text(page):
    return page[4] if len(page) > 4 else ""


EARLY_TOC_SHARE = 0.25  # of a book's surah sections; al-Biqa'i has about 0.6, every other book under 0.05


def _early_toc(pages):
    """Does this book's table of contents open surahs before the previous one is finished? Seen when many sections
    start with the previous surah's last ayah and no mention of their own opening ayahs."""
    sections = early = 0
    for i, page in enumerate(pages):
        surah = surah_hint(page[1]) if page[2] else None
        if not surah or surah < 2:
            continue
        sections += 1
        early += any((surah - 1, AYAHS[surah - 1]) in p[3] and not any(s == surah and a <= 3 for s, a in p[3])
                     for p in pages[i:i + 2])
    return sections > 0 and early / sections >= EARLY_TOC_SHARE


def _early_copies(pages):
    """Positions of pages that such a book serves once too early: the same text returns two pages later, in order."""
    if not _early_toc(pages):
        return set()
    return {i for i in range(len(pages) - 2) if _text(pages[i]) and _text(pages[i]) == _text(pages[i + 2])}


def _opens_surah(page):
    return bool(re.match(r"\W*سور[هة]\b", _text(page)))


def _quotes_ahead(pages, pos, surah, head, ayah):
    """Is `ayah` only quoted in a surah's introduction, because the next pages go on with ayah 2?"""
    return head == 1 and ayah > 2 and any((surah, head + 1) in p[3] for p in pages[pos + 1:pos + 4])


def _is_tail(page, surah, head):
    """Does a page filed under the next surah still explain `surah`? Some tables of contents open a surah a page
    or two early, so its first pages carry the previous surah's last ayahs."""
    if not surah or _opens_surah(page) or any(s == surah + 1 and a <= 3 for s, a in page[3]):
        return False
    return any(s == surah and a >= min(head, AYAHS[surah] - 1) for s, a in page[3])


def tail_pages(pages):
    """Entry ids the table of contents files under a surah although they still explain the one before."""
    return _walk(pages)[2]


def build_index(pages, conn):
    """pages: [(entry_id, section_title, section_first_page_flag, [(surah, ayah), ...], text)] in book order;
    text is optional and only used to recognise repeated pages and surah openings.
    Writes ayah_index into conn; returns stats."""
    conn.execute("CREATE TABLE IF NOT EXISTS ayah_index (surah INTEGER, ayah INTEGER, first_entry_id INTEGER, "
                 "last_entry_id INTEGER, PRIMARY KEY (surah, ayah))")
    heads, rejected, _, copies, intros = _walk(pages)
    last_entry = pages[-1][0] if pages else 0
    # collapse to passages: consecutive heads with the same (surah, ayah) were already merged above
    passages = []
    for i, (s, a, first) in enumerate(heads):
        nxt_first = heads[i + 1][2] if i + 1 < len(heads) else last_entry + 1
        last = max(first, nxt_first - 1)
        while last > first and last in copies:
            last -= 1
        passages.append((s, a, first, last))
    rows = {}
    by_surah = {}
    for p in passages:
        by_surah.setdefault(p[0], []).append(p)
    for s, ps in by_surah.items():
        ps.sort(key=lambda p: (p[1], p[2]))
        for i, (_, a, first, last) in enumerate(ps):
            start = 1 if i == 0 else a
            end = ps[i + 1][1] - 1 if i + 1 < len(ps) else AYAHS[s]
            for ayah in range(start, max(start, end) + 1):
                if ayah <= AYAHS[s]:
                    rows[(s, ayah)] = (first, last)
    for s, intro in intros.items():
        # The introduction came too early and never again: ayah 1 is the next page that quotes it, else the introduction.
        start = rows[(s, 1)][0]
        near = [p for p in pages if start <= p[0] <= start + 3]
        if near and (s, 1) not in near[0][3]:
            page = next((p[0] for p in near if (s, 1) in p[3]), intro)
            rows[(s, 1)] = (page, page)
    conn.executemany("INSERT OR REPLACE INTO ayah_index VALUES (?,?,?,?)", [(s, a, f, l) for (s, a), (f, l) in rows.items()])
    covered = len(rows)
    surahs = len(by_surah)
    return {"passages": len(passages), "ayahs_covered": covered, "surahs_covered": surahs, "pages_without_head": rejected}


def _walk(pages):
    """Returns (heads, pages without a head, entry ids filed one surah late, entry ids of early copies,
    {surah: introduction that appears only too early})."""
    surah, head = 0, 0
    tails = set()
    pending = None  # (surah, position) announced by a section but not reached yet
    early_toc = _early_toc(pages)
    copies = _early_copies(pages)
    intros = {}
    heads = []  # (surah, ayah, first_entry_id)
    rejected = 0
    # Books whose sections name their surah settle the surah from the TOC; others (volumes, topics) follow the quotes.
    hinted = any(surah_hint(title) for _, title, first, *_ in pages if first)
    for pos, page in enumerate(pages):
        entry_id, title, section_start, refs = page[:4]
        if section_start:
            hint = surah_hint(title)
            if hint and hint >= surah:
                pending = (hint, pos)
        unfinished = early_toc and pending and pending[0] == surah + 1 and pos + 1 < len(pages)
        if unfinished and _opens_surah(page) and _is_tail(pages[pos + 1], surah, head):
            copies.add(pos)  # the next surah's introduction, served before this surah's last ayah
        if pos in copies:
            continue
        tail = early_toc and bool(pending) and pending[0] == surah + 1 and _is_tail(page, surah, head)
        tail = tail and pos - pending[1] < 2  # such books are exactly two pages early
        if tail:
            tails.add(entry_id)
        if pending and not tail:
            early = pages[pending[1]]
            if early_toc and entry_id != early[0] and _opens_surah(early) and not _opens_surah(page):
                intros[pending[0]] = early[0]
            surah, head = pending[0], 1
            pending = None
            if not heads or heads[-1][:2] != (surah, 1):
                heads.append((surah, 1, entry_id))
        for i, (s, a) in enumerate(refs):
            if s == surah and head <= a <= head + MAX_JUMP and not (
                    early_toc and not tail and _quotes_ahead(pages, pos, surah, head, a)):
                if a != head or not heads:
                    heads.append((surah, a, entry_id))
                head = a
                break
            # A new surah opens at its first ayahs: always trusted without hints; with hints only for the next
            # surah, as the first quote on the page (a section may cover several short surahs).
            opens = (s == surah + 1 and a <= 3 and i == 0) if hinted else (surah < s <= surah + 1 and a <= NEXT_SURAH_MAX and i == 0)
            if opens and not tail and (surah >= 1 or not hinted):
                surah, head = s, a
                heads.append((surah, a, entry_id))
                break
        else:
            rejected += 1 if refs else 0
    return heads, rejected, tails, {pages[i][0] for i in copies}, intros
