#!/usr/bin/env python3
"""Contents and spacing of the published books.

    python3 scripts/book_contents.py            # dry run: counts, samples and every safety check
    python3 scripts/book_contents.py --write    # also package new revisions in dist/, update work/dbs and the catalog

Contents are a layer: the table `contents` (n, parent, depth, title, entry_id) lists a book's divisions, each opening at
an entry. Sections and entries keep their ids, because apps store them; apps that do not know the table ignore it.
- al-Ghazali: the outlines made for Ihyaa (ihyaa/web/tools/outlines, read from its data/shelf.db). Titles in [square
  brackets] are ours, not the book's. Mihakk al-Nazar also takes Ihyaa's text, typed instead of scanned; its sections and
  entries have new ids (10001+, 100001+), so an old quotation never opens another paragraph.
- hadith: the abwab, whose titles open the entries of the source.
- tafsir: surah, then the ayah each passage opens with (tafsir_contents.py), which also rebuilds `ayah_index`.
Spacing: no letter changes (checked for each field), except the leaf marks and stray nuns that Ihyaa also removes (CUTS).
Uploading is separate.
"""
import argparse
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import clean_marks
import tafsir_contents
from common import DBS, DIST, RELEASE_TAG, ROOT, lead_of, normalize

IHYAA = Path.home() / "Developer/ihyaa/web"
sys.path.insert(0, str(IHYAA / "tools"))
import shelf_clean  # noqa: E402  (one set of spacing rules for both libraries)

GHAZALI = "0505ghazali_"
REPLACED = GHAZALI + "mihakknazar"
FIELDS = ("text_clean", "text_vocalized", "text_tashkil")
SCHEMA = """CREATE TABLE contents (n INTEGER PRIMARY KEY, parent INTEGER, depth INTEGER NOT NULL, title TEXT NOT NULL,
    entry_id INTEGER NOT NULL);
CREATE INDEX idx_contents_entry ON contents(entry_id);"""

LATIN = re.compile(r"(?<=\S)\s+(?=[,;?](?:\s|$))")


def space(slug, text):
    if slug.startswith(GHAZALI):
        return LATIN.sub("", shelf_clean.tidy(slug[len(GHAZALI):], text))
    out = LATIN.sub("", shelf_clean.space(text))
    return out if out else text


# ---- Hadith: the titles that open the entries ----

ISNAD = r"(?:و?حدثنا|و?حدثني|و?أخبرنا|و?أخبرني|أنبأنا|أنا|نا|ثنا|و?عن|و?قال|سمعت|قرأت|قرئ|وبه|أخبرناه|حدثناه|و?روي)\b"
WORDS = r"(?:باب|أبواب|كتاب|ومن كتاب|من كتاب|فصل|ذكر|جماع|تفريع)\b"
NUMBER = re.compile(r"^\W*(?:\d+\s*-\s*|\d+\s*\)\s*-?\s*)?")
SUNAN = {"sunan_abi_dawud", "sunan_al_tirmidhi", "sunan_ibn_majah", "sunan_al_nasai", "sunan_al_darimi"}
CHAIN = r"و?(?:حدثنا|حدثني|أخبرنا|أخبرني|أخبرناه|حدثناه)\b"  # an isnad has begun ("عن" and "قال" also occur in titles)
END = re.compile(r"\s*[(\[]?\s*\d+|\.(?:\s|$)|\s(?:قال (?:الله|تعالى|سبحانه|العلماء)\b|" + CHAIN + ")")


def polish(title, limit=140):
    title = re.sub(r"^\W+|[\s.،؛:\"«(\[-]+$", "", title)
    title = re.sub(r"^بابباب", "باب", title)
    if title.count(")") < title.count("("):
        title += ")"
    if len(title) > limit:
        title = title[:limit].rsplit(" ", 1)[0] + "…"
    return title


def up_to_end(text, skip=6):
    m = END.search(text, skip)
    title = polish(text[:m.start()] if m else text)
    return "" if re.fullmatch(WORDS + r"(?: في)?(?:\s*\d+)?", title) else title  # "فصل 38": a number is no title


def heads(slug, text):
    """The divisions an entry opens: [(level, title)], level 1 under the kitab."""
    if slug == "0656ibncabdqawimundhiri_targhibwatarhib":
        return [(1, polish(m[1])) for m in re.finditer(r"(?:^|\s)\d{1,2} ((?:الترغيب|الترهيب|فصل في|باب) .{4,260}?)(?= \d{1,4} و?عن\b| قال الحافظ)", text)]
    if slug == "0510ibnmascudbaghawi_masabihsunna":
        return [(1, polish(m[1])) for m in re.finditer(r"(?:^|\s)\[?\d+ - (باب [^\d\]]{3,120}?)\]? من (?:الصحاح|الحسان)", text)]
    body = NUMBER.sub("", text)
    if slug in SUNAN:
        if re.match(r"\W*\d", text):
            return []
        m = re.match(r"(\D{3,300}?)\s*\d+\s+(?=" + ISNAD + ")", body)
        if m and not re.match(ISNAD, m[1]):
            title = m[1]
        elif re.match(WORDS, body):
            title = up_to_end(body)
        else:
            return []
        title = up_to_end(title)
        inner = re.search(r"(?<=\s)باب\b.*", title) if re.match(r"(?:و?من )?(?:كتاب|أبواب|تفريع|الدعوات|الذبائح|في باب)", title) else None
        return [(1, polish(inner[0] if inner else title))]
    if slug == "al_mustadrak_hakim":
        m = re.match(r"(\D{6,160}?)\s*\d+ - ", body)
        if re.match(r"\W*\d+ - ", text) and m and not re.match(ISNAD, m[1]) and not re.search(r"(?:حدثنا|أخبرنا|حدثني|ثنا|صحيح الإسناد|يخرجاه)", m[1]):
            return [(1, polish(m[1]))]
        return [(1, up_to_end(body))] if re.match(WORDS, body) else []
    if not re.match(WORDS, body):
        return []
    if slug == "sahih_ibn_khuzayma":
        m = re.match(r"(جماع .{4,260}?)\s*(?:\(\s*\d+\s*\)\s*-?\s*)?((?<!\S)باب\b.*)", body)
        if m:
            return [(1, up_to_end(m[1])), (2, up_to_end(m[2]))]
        return [(1 if body.startswith("جماع") else 2, up_to_end(body))]
    if slug == "sahih_ibn_hibban":
        m = re.match(r"((?:باب|فصل|كتاب)\b.{2,120}?)\s+(ذكر\b.*)", body)
        if m:
            return [(1, up_to_end(m[1])), (2, up_to_end(m[2]))]
        return [(2 if body.startswith("ذكر") else 1, up_to_end(body))]
    inner = re.match(r"كتاب .{2,60}?\s(باب\b.*)", body)
    return [(1, up_to_end(inner[1] if inner else body))]


HADITH = SUNAN | {"al_mustadrak_hakim", "sahih_ibn_hibban", "sahih_ibn_khuzayma", "sharh_al_sunna_baghawi", "riyad_al_salihin",
                  "0656ibncabdqawimundhiri_targhibwatarhib", "0510ibnmascudbaghawi_masabihsunna"}


KITAB = re.compile(r"\W*(?:\d+ - )?(كتاب [^\d(]{3,60}?)\s*(?=\d|\(|باب\b|حدثنا|أخبرنا)")


def hadith_contents(slug, conn):
    """Read by id, the order of the book: the source files whole kitabs under its introduction, out of their place."""
    rows, last_kitab, last = [], None, None
    for title, eid, text in conn.execute(
            "SELECT s.title, e.id, e.text_vocalized FROM entries e JOIN sections s ON s.id=e.section_id ORDER BY e.id"):
        kitab = re.sub(r"^\d+ - ", "", title.split(" — ")[0]).strip()
        found = heads(slug, text)
        if slug == "riyad_al_salihin" and kitab.startswith("باب"):
            kitab = last_kitab  # its first babs stand before any kitab: the import has no title for them
        if kitab == "المقدمة" and rows:
            named = KITAB.match(text)
            kitab = polish(named[1]) if named else last_kitab
        if kitab != last_kitab:
            rows.append((0, kitab, eid))
            last_kitab, last = kitab, None
        for level, t in found:
            level = min(level, rows[-1][0] + 1)
            if len(re.sub(r"\W", "", t)) < 4 or normalize(t) in (normalize(kitab), last):
                continue
            rows.append((level, t, eid))
            last = normalize(t)
    return rows


# ---- al-Ghazali, from Ihyaa ----

def shelf():
    return sqlite3.connect(f"file:{IHYAA / 'data/shelf.db'}?mode=ro", uri=True)


def ghazali_contents(slug, conn):
    s = shelf()
    book = s.execute("SELECT id FROM shelf_books WHERE slug=?", (slug[len(GHAZALI):],)).fetchone()[0]
    if slug == REPLACED:
        offset = 0
    else:
        theirs = s.execute("SELECT id,text_vocalized FROM shelf_entries WHERE book_id=? ORDER BY id", (book,)).fetchall()
        ours = conn.execute("SELECT id,text_vocalized FROM entries ORDER BY id").fetchall()
        offset = theirs[0][0] - ours[0][0]
        for (a, x), (b, y) in zip(theirs, ours, strict=True):
            if a - offset != b or shelf_clean.letters(normalize(x)) != shelf_clean.letters(normalize(y)):
                raise ValueError(f"{slug}: entry {b} is not Ihyaa's {a}")
    return [(d, t, e - offset) for d, t, e in s.execute(
        "SELECT depth,title,entry_id FROM shelf_outline WHERE book_id=? AND kind='head' ORDER BY n", (book,))]


def replace_text(conn):
    """Mihakk al-Nazar: Ihyaa's sections and entries in place of the scanned ones."""
    s = shelf()
    book, ref = s.execute("SELECT id,source_ref FROM shelf_books WHERE slug='mihakknazar'").fetchone()
    conn.execute("DELETE FROM entries")
    conn.execute("DELETE FROM sections")
    conn.executemany("INSERT INTO sections(id,book_id,ordinal,kind,title,first_entry_id,entry_count) VALUES (?,1,?,?,?,?,?)",
                     s.execute("SELECT id,ordinal,kind,title,first_entry_id,entry_count FROM shelf_sections WHERE book_id=? ORDER BY ordinal", (book,)))
    conn.executemany("INSERT INTO entries(id,book_id,section_id,seq,part,page,lead,text_clean,text_vocalized) VALUES (?,1,?,?,?,?,?,?,?)",
                     [(i, sec, seq, part, page, lead_of(normalize(t)), normalize(t), t) for i, sec, seq, part, page, t in s.execute(
                         "SELECT id,section_id,seq,part,page,text_vocalized FROM shelf_entries WHERE book_id=? ORDER BY id", (book,))])
    conn.execute("UPDATE books SET source_ref=?", (ref,))


# ---- One book ----

def check(slug, rows, conn):
    order = {e: i for i, (e,) in enumerate(conn.execute("SELECT e.id FROM entries e JOIN sections s ON s.id=e.section_id ORDER BY s.ordinal,e.seq"))}
    depth = -1
    for d, title, eid in rows:
        if d > depth + 1 or not title or eid not in order:
            raise ValueError(f"{slug}: contents: {d} {title} @ {eid}")
        depth = d


TAFSIR = {b["id"] for b in json.loads((ROOT / "catalog/library.json").read_text())["books"] if b["group"] == "tafsir"}
MIN_INDEX = 1500  # ayat; a book on fewer would mostly answer "nothing on this ayah"


def content_of(conn, name):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone():
        return []
    return conn.execute(f"SELECT * FROM {name} ORDER BY 1,2").fetchall()


def edit(path, slug):
    """Rewrites the copy of a book at `path`. Returns its counts, or None if nothing changed."""
    conn = sqlite3.connect(path)
    have = [r[1] for r in conn.execute("PRAGMA table_info(entries)")]
    fields = [f for f in FIELDS if f in have]
    if slug == REPLACED:
        replace_text(conn)
    changed = []
    for eid, *old in conn.execute(f"SELECT id,{','.join(fields)} FROM entries").fetchall():
        new = [space(slug, v) if v else v for v in old]
        for f, a, b in zip(fields, old, new):
            cut = shelf_clean.cut(slug[len(GHAZALI):], a) if a and slug.startswith(GHAZALI) else a
            if a and clean_marks.letters(cut) != clean_marks.letters(b):
                raise ValueError(f"{slug} entry {eid} {f}: letters changed")
        if len(fields) == 3 and new[2] and len(old[1].split()) == len(old[2].split()) and len(new[1].split()) != len(new[2].split()):
            raise ValueError(f"{slug} entry {eid}: the vocalized text no longer matches word for word")
        if new != old:
            changed.append((*new, lead_of(new[0]), eid))
    conn.executemany(f"UPDATE entries SET {','.join(f + '=?' for f in fields)},lead=? WHERE id=?", changed)
    titles = [(shelf_clean.space(t), i) for i, t in conn.execute("SELECT id,title FROM sections") if shelf_clean.space(t) not in ("", t)]
    conn.executemany("UPDATE sections SET title=? WHERE id=?", titles)
    rows = ghazali_contents(slug, conn) if slug.startswith(GHAZALI) else hadith_contents(slug, conn) if slug in HADITH \
        else tafsir_contents.contents(slug, conn) if slug in TAFSIR else []
    ayat = tafsir_contents.index(slug, conn) if slug in TAFSIR else {}
    ayat = [(*k, *v) for k, v in sorted(ayat.items())] if len(ayat) >= MIN_INDEX else []
    before = content_of(conn, "contents"), content_of(conn, "ayah_index")
    conn.execute("DROP TABLE IF EXISTS contents")
    if rows:
        check(slug, rows, conn)
        conn.executescript(SCHEMA)
        above = []
        for n, (d, title, eid) in enumerate(rows, 1):
            del above[d:]
            conn.execute("INSERT INTO contents VALUES (?,?,?,?,?)", (n, above[-1] if above else None, d, title, eid))
            above.append(n)
    if slug in TAFSIR:
        conn.execute("DROP TABLE IF EXISTS ayah_index")
        if ayat:
            conn.execute("CREATE TABLE ayah_index (surah INTEGER, ayah INTEGER, first_entry_id INTEGER, last_entry_id INTEGER, "
                         "PRIMARY KEY (surah, ayah))")
            conn.executemany("INSERT INTO ayah_index VALUES (?,?,?,?)", ayat)
    if not (changed or titles or before != (content_of(conn, "contents"), content_of(conn, "ayah_index"))):
        conn.close()
        return None
    conn.execute("INSERT INTO entry_fts(entry_fts) VALUES('rebuild')")
    conn.commit()
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("VACUUM")
    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError(f"{slug}: integrity")
    out = {"changed": len(changed), "titles": len(titles), "contents": len(rows), "ayat": len(ayat)}
    for key, table in (("sections", "sections"), ("entries", "entries")):
        out[key] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    out["chars"] = conn.execute("SELECT COALESCE(SUM(LENGTH(text_clean)),0) FROM entries").fetchone()[0]
    conn.close()
    return out


def job(args):
    slug, machine, name, tmp, write = args
    db = Path(tmp) / f"{name}.db"
    db.write_bytes(clean_marks.zlib.decompress((DIST / name).read_bytes(), -15))
    try:
        n = edit(db, slug)
    except ValueError as e:
        return slug, machine, str(e), None, None, None
    if n is None or not write:
        return slug, machine, n, None, db if n else None, None
    raw = db.read_bytes()
    comp = clean_marks.zlib.compressobj(9, clean_marks.zlib.DEFLATED, -15)
    data = comp.compress(raw) + comp.flush()
    file = clean_marks.next_name(name)
    pack = Path(tmp) / file
    pack.write_bytes(data)
    sha = lambda b: clean_marks.hashlib.sha256(b).hexdigest()  # noqa: E731
    meta = {"db_bytes": len(raw), "deflate_bytes": len(data), "sha256": sha(data), "sha256_db": sha(raw),
            "download_url": f"https://github.com/spyamine/natadabar-data/releases/download/{RELEASE_TAG}/{file}"}
    if not machine:
        meta.update(file=file, **{k: n[k] for k in ("chars", "sections", "entries")})
        meta["ayah_index"] = {"ayahs_covered": n["ayat"]} if n["ayat"] else None
    return slug, machine, n, meta, db, pack


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", help="books whose id contains this (dry run)")
    ap.add_argument("--keep", type=Path, help="dry run: leave the edited databases in this folder")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    if args.write and args.only:
        sys.exit("--write takes every book")
    manifest = json.loads((ROOT / "catalog/manifest.json").read_text())
    tashkil = json.loads((ROOT / "catalog/tashkil.json").read_text())
    jobs = [(s, False, m["file"]) for s, m in manifest.items()]
    jobs += [(s, True, m["download_url"].rsplit("/", 1)[1]) for s, m in tashkil.items()]
    jobs = [j for j in jobs if not args.only or re.search(args.only, j[0])]
    jobs.sort(key=lambda j: -(DIST / j[2]).stat().st_size)
    with tempfile.TemporaryDirectory(dir=ROOT / "work") as tmp:
        with ProcessPoolExecutor(args.workers) as pool:
            done = list(pool.map(job, [(*j, tmp, args.write) for j in jobs]))
        refused = [r for r in done if isinstance(r[2], str)]
        for slug, machine, n, *_ in sorted(done, key=lambda r: r[0]):
            print(f"{slug}{' (tashkil)' if machine else ''}: {n}")
        print(len(done), "databases,", sum(r[2] is None for r in done), "unchanged,", len(refused), "refused")
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for slug, machine, n, _, db, _ in done:
                if db and not machine:
                    shutil.copy(db, args.keep / f"{slug}.db")
        if refused:
            sys.exit("Nothing written: some books were refused")
        if not args.write:
            return
        for slug, machine, n, meta, db, pack in done:
            if n is None:
                continue
            shutil.move(pack, DIST / pack.name)
            record = (tashkil if machine else manifest)[slug]
            record.update(meta)
            if not record.get("ayah_index", True):
                del record["ayah_index"]
            if not machine:
                shutil.move(db, DBS / f"{slug}.db")
        for slug, m in tashkil.items():
            m["source_sha256"] = manifest[slug]["sha256_db"]
    text = json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True)
    (DIST / "manifest.json").write_text(text)
    (ROOT / "catalog/manifest.json").write_text(text)
    (ROOT / "catalog/tashkil.json").write_text(json.dumps(tashkil, ensure_ascii=False, indent=2) + "\n")
    subprocess.run([sys.executable, str(ROOT / "scripts/export_app_catalog.py")], check=True)


if __name__ == "__main__":
    main()
