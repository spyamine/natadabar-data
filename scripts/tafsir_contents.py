"""Contents of the tafsirs: surah, then the ayah each passage opens with, then the author's own headings in long passages.

The heads are found over the whole book at once. Ayat are numbered 1 to 6,236 in the order of the Mushaf; each entry
proposes the ayat that open it, and the heaviest non-decreasing chain through the book is kept. A verse quoted far ahead
is dropped because it would cost all the passages after it, where a walk from page to page would follow it.

`verse_references` says which ayat an entry quotes, sorted by surah and without positions: an ayah's place is found by its
consonants, which the Mushaf's spelling and the books' share. A title says where a passage starts, never where it ends.

Entries are read by id, the order of the book: the source files some surahs under its introduction, out of their place.
"""
import bisect
import json
import re

from common import ROOT, normalize
from tafsir_index import AYAHS, surah_hint

QURAN = json.loads((ROOT / "data/quran.json").read_text())
NAMES = {s["n"]: s["name_ar"] for s in json.loads((ROOT / "data/surahs.json").read_text())}
# Neither index nor contents by ayah: arranged by subject or by chain.
BY_SUBJECT = {"ahkam_al_quran_tahawi", "ahkam_al_quran_bayhaqi", "tafsir_ibn_wahb"}
# Prose that leads to the ayah instead of opening with it: the ayat it quotes count even when they come late.
LATE = {"nazm_al_durar_biqai"}
GROUP_FROM, GROUP = 40, 20   # a surah with more passages than this is divided by twenty ayat
LONG = 4                     # entries in a passage from which its own headings are listed

BASE, _n = {}, 0
for _s in range(1, 115):
    BASE[_s] = _n            # the surah's opening; its ayat follow
    _n += AYAHS[_s] + 1
SIZE = _n
_STARTS = [BASE[s] for s in range(1, 115)]

_OTHER = re.compile("[^بتثجحخدذرزسشصضطظعغفقكلمنه]")
_PAUSE = re.compile("[\u06d6-\u06dc\u06de\u06e9]")


def consonants(text):
    return _OTHER.sub("", text.replace("ة", "ه"))


def _words(ayah):
    out = [consonants(w) for w in ayah.split()]
    return [w for w in out if w]


WORDS = {(s, a): _words(t) for s, ayat in enumerate(QURAN, 1) for a, t in enumerate(ayat, 1)}
SOLID = {k: "".join(w) for k, w in WORDS.items()}


def opening(ref, body):
    """(weight, offset) of an ayah in the consonants of an entry's beginning; weight 0 when it does not open it."""
    solid = SOLID[ref]
    if len(solid) < 4:
        at = body[:30].find(solid)
        return (1.5, at) if at >= 0 else (0, 0)
    at = body.find(solid[:12])
    if at >= 0 and len(solid) >= 6:
        return (3 - at / 100, at) if at <= 40 else (1 - at / 400, at) if at <= 200 else (0, 0)
    head = ""
    for w in WORDS[ref]:     # its first words, then the author's comment
        head += w
        if len(head) >= 6:
            break
    at = body[:45].find(head)
    if at >= 0:
        return 2 - at / 100, at
    words = WORDS[ref]       # a later part of the ayah
    for n in range(1, len(words)):
        part = "".join(words[n:n + 4])[:12]
        if len(part) >= 8:
            at = body[:45].find(part)
            if at >= 0:
                return 1.2 - at / 100, at
    return 0, 0


def place(position):
    s = bisect.bisect_right(_STARTS, position)
    return s, position - BASE[s]


def titled(text):
    """The surah whose title opens an entry."""
    m = re.match(r"\W*(?:تفسير |ومن |من )?(سور[ةه] [^.:؛\d]{2,30})", text)
    return surah_hint(m[1]) if m else None


def candidates(slug, text, refs, surah):
    """{position: weight} of the ayat, or the surah, an entry may open."""
    out = {}
    if titled(text):
        out[BASE[titled(text)]] = 4
    numbered = re.match(r"\W*آ\. ?\((\d+)\)", text)
    if numbered and surah and 1 <= int(numbered[1]) <= AYAHS[surah]:
        out[BASE[surah] + int(numbered[1])] = 5
        return out
    body = consonants(text[:900])
    for ref in refs:
        if ref not in SOLID:
            continue
        weight, _ = opening(ref, body)
        if not weight and slug in LATE and ref[0] == surah:
            weight = 0.5
        if weight:
            out[BASE[ref[0]] + ref[1]] = weight
    return out


def chain(rows):
    """rows: [(entry, {position: weight})] in order. The heaviest non-decreasing chain, one position per entry."""
    best = [(0.0, -1)] * (SIZE + 1)      # Fenwick tree of prefix maxima
    nodes = []

    def upto(i):
        top, i = (0.0, -1), i + 1
        while i:
            top = max(top, best[i])
            i -= i & -i
        return top

    for entry, offered in rows:
        new = []
        for position, weight in offered.items():
            total, previous = upto(position)
            new.append((position, (total + weight, len(nodes))))
            nodes.append((previous, position, entry))
        for position, value in new:
            i = position + 1
            while i <= SIZE:
                best[i] = max(best[i], value)
                i += i & -i
    at, out = upto(SIZE - 1)[1], []
    while at >= 0:
        at, position, entry = nodes[at]
        out.append((position, entry))
    return out[::-1]


def read(conn):
    refs = {}
    for e, s, a in conn.execute("SELECT DISTINCT entry_id,surah,ayah FROM verse_references"):
        refs.setdefault(e, []).append((s, a))
    entries = conn.execute("SELECT e.id,s.id,s.title,e.text_vocalized FROM entries e JOIN sections s ON s.id=e.section_id "
                           "ORDER BY e.id").fetchall()
    return entries, refs


def find_heads(slug, entries, refs):
    rows, seen, surah = [], set(), None
    for eid, section, title, text in entries:
        first = section not in seen
        seen.add(section)
        if first:
            surah = surah_hint(title) or surah
        if titled(text) and titled(text) == (surah or 0) + 1:
            surah = titled(text)     # the section goes on into the next surah
        offered = candidates(slug, text, refs.get(eid, ()), surah)
        if first and surah_hint(title):
            offered[BASE[surah_hint(title)]] = 6
        rows.append((eid, offered))
    return [(*place(p), e) for p, e in chain(rows)]


_ORDINAL = r"(?:ال(?:أول|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر|حادي|واحد)|\d)"
HEADING = re.compile(
    r"\W*(?:(?:ال)?(?:مسألة|مبحث|مطلب|تنبيه|فائدة|فرع|باب)\b|فصل\b(?! لربك)|الفصل\b|(?:مسائل|تنبيهات|فوائد|خاتمة)\b"
    r"|ال(?:بحث|مقام|نوع|قسم|كتاب|مقدمة|شبهة|حجة|صفة|أصل|قول|وجه|باب) " + _ORDINAL +
    r"|ذكر (?:ال)?(?:اختلاف|خلاف|وجوه)\b|ذكر (?:ما|من)\b|تأويل قول)")


def heading(text, limit=80):
    if not HEADING.match(text):
        return None
    line = re.sub(r"\s+", " ", text[:limit * 3]).strip(" .:؛،-*")
    verse = re.match(r"تأويل قول[^(]{0,30}\([^)]{4,70}\)", line)
    if verse:
        return verse[0]
    stop = re.search(r"[.؛؟]\s", line[12:limit])
    line = line[:12 + stop.start()] if stop else line
    if len(line) > limit:
        line = line[:limit].rsplit(" ", 1)[0].strip(" .:؛،-") + "…"
    if line.count("(") > line.count(")"):
        line += ")"
    return line


def quote(surah, ayah, words=6):
    text = _PAUSE.sub("", QURAN[surah - 1][ayah - 1]).split()
    return f"{NAMES[surah]} {ayah} ﴿{' '.join(text[:words])}{'…' if len(text) > words else ''}﴾"


def contents(slug, conn, heads=None):
    """[(depth, title, entry_id)]; `heads` [(surah, ayah, entry_id)] when a book states them itself."""
    entries, refs = read(conn)
    order = {e[0]: i for i, e in enumerate(entries)}
    by_subject = slug in BY_SUBJECT
    heads = heads or ([] if by_subject else find_heads(slug, entries, refs))
    openings, passages = {}, {}
    for s, a, e in heads:
        openings.setdefault(s, e)
        if a:
            passages.setdefault(s, {}).setdefault(a, e)
    tops = [(order[e], f"سورة {NAMES[s]}", s) for s, e in openings.items()]
    first = order[openings[min(openings)]] if openings else len(entries)   # the front matter ends there
    seen = set()
    for i, (_, section, title, _) in enumerate(entries):
        if section not in seen and (by_subject or i < first) and not (surah_hint(title) and not by_subject):
            tops.append((i, title, None))
        seen.add(section)
    tops.sort(key=lambda t: (t[0], t[2] or 0))
    if tops and tops[0][0] > 0:
        tops.insert(0, (0, entries[0][2], None))
    rows = []
    for n, (start, title, s) in enumerate(tops):
        end = tops[n + 1][0] if n + 1 < len(tops) else len(entries)
        rows.append((0, title, entries[start][0]))
        marks = [(order[e], a) for a, e in passages.get(s, {}).items()]
        grouped = len(marks) > GROUP_FROM
        group = None
        stops = [i for i, _ in marks] + [end]
        if stops[0] - start >= LONG:   # before the first ayah
            rows += [(1, h, entries[i][0]) for i in range(start + 1, stops[0]) if (h := heading(entries[i][3]))]
        for k, (i, a) in enumerate(marks):
            if grouped and (a - 1) // GROUP != group:
                group = (a - 1) // GROUP
                rows.append((1, f"{NAMES[s]}: الآيات {group * GROUP + 1}–{min((group + 1) * GROUP, AYAHS[s])}", entries[i][0]))
            depth = 2 if grouped else 1
            rows.append((depth, quote(s, a), entries[i][0]))
            if stops[k + 1] - i >= LONG:
                rows += [(depth + 1, h, entries[j][0]) for j in range(i + 1, stops[k + 1]) if (h := heading(entries[j][3]))]
    return rows if any(d for d, _, _ in rows) else []   # nothing finer than the sections


def index(slug, conn):
    """{(surah, ayah): (first entry, last entry)}: an ayah between two heads belongs to the passage before it."""
    if slug in BY_SUBJECT:
        return {}
    entries, refs = read(conn)
    order = {e[0]: i for i, e in enumerate(entries)}
    marks = []
    for s, a, e in find_heads(slug, entries, refs):
        a = a or 1
        if not marks or marks[-1][:2] != (s, a):
            marks.append((s, a, order[e]))
    out = {}
    for k, (s, a, i) in enumerate(marks):
        nxt = marks[k + 1] if k + 1 < len(marks) else None
        last = max(i, nxt[2] - 1) if nxt else len(entries) - 1
        until = nxt[1] - 1 if nxt and nxt[0] == s else AYAHS[s]
        for ayah in range(a, max(a, until) + 1):
            out[(s, ayah)] = (entries[i][0], entries[last][0])
    return out
