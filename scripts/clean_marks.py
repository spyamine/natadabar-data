#!/usr/bin/env python3
"""Remove transcription marks that are not part of the books (OpenITI/OCR markup, HTML, note calls whose notes are absent).

    python3 scripts/clean_marks.py            # dry run: what would change, and every safety check
    python3 scripts/clean_marks.py --write    # also package new revisions in dist/, update work/dbs and the catalog

Works on the built databases, so entry ids, sections and ayah indexes stay as they are (apps store entry ids). Arabic
letters are never touched: each changed field must keep exactly the same letters, or the book is refused.
A changed book gets a new file name (-v2...), so apps holding the older catalog keep working. Uploading is separate.
"""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import DBS, DIST, RELEASE_TAG, ROOT, lead_of

# Ihyaa's reader shows the Wasit's "& heading &" in bold; its importer (ihyaa/web/tools/build_shelf_db.py) cleans the
# original edition itself with keep_ampersand=True. The shared book, read by the other apps, has no "&".
QUOTE = re.compile(r"[<>]")
REVERSED = re.compile(r"\s*(?:\?\s*<|>\s*\?)\s*")

RULES = [(re.compile(p), r) for p, r in [
    (r"!?\[[^\][]*\]\((?:\.{0,2}/|https?://)[^)]*\)", " "),             # markdown images and links
    (r"!?\[\]\([^)]*\)", " "),
    (r"</?(?:span|a|div|p|br|b|i|sup|sub|font)\b[^<>]*>", " "),        # HTML left by the source
    (r"<?https?://[^\s<>)]+>?", " "),
    (r"\btit&gt;", " "), (r"&lt;", "<"), (r"&gt;", ">"), (r"&nbsp;", " "), (r"&quot;", '"'), (r"&amp;", "&"),
    (r"\bPAGE NO\b[ -]*|\bCHECK\b", " "),
    (r"@[A-Z]{3}\d*@?", " "),                                          # OpenITI tags: @HAD04
    (r"\s?\(\s?¬\s?\d+\s?\)|\s?¬\s?\d*", ""),                          # note calls (¬1): the notes are not in the text
    (r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad]", ""),    # invisible formatting characters
    (r"~~", " "), (r"(?<=[\u0621-\u0652])\s?~\s?(?=[\u0621-\u064a])", ""), (r"~", " "),
    (r"\\?\*!", ""),                                                   # Taj al-Arus: marks derived forms
    (r"[?/]\s*<\s*([^<>]*?)\s*>\s*[?/]", r"«\1»"), (r"<\s*([^<>]+?)\s*>", r"«\1»"), (r"<\s*>", " "),
    (r"(?<=\d)\s*\\\s*(?=\d)", " : "),                                 # sura \ ayah
    (r"\\", " "),
    (r"#+", " "), (r"\|+", " "), (r"\^", " "), (r"\$", " "),
    (r"(?<!\S)\+(?!\S)", " "), (r"(?<!\S)=(?!\S)|={3,}", " "),
    (r"\s*(?:[%*]\s*)*%(?:\s*[%*])*\s*", " * "),                       # verse halves: one asterisk, as in print
]]
AMP = re.compile(r"\s*&\s*")
SPACES = re.compile(r"[ \t]{2,}")
LETTERS = re.compile(r"[^\u0621-\u063A\u0641-\u064A\u0671-\u06D3]+")
FIELDS = ("headword", "text_clean", "text_vocalized", "text_tashkil")


# Nearly every paragraph has none of these characters: one quick look spares it all the rules.
SUSPECT = re.compile(r"[]#|^$\\~%<>@¬&+=\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad]|\*!|http|CHECK|PAGE")
MARKUP = re.compile(r"</?[a-z][^<>]*>|\]\([^)]*\)")  # a link's address may hold Arabic letters


def clean_marks(text, keep_ampersand=False):
    if not SUSPECT.search(text):
        return text
    out = text
    first = QUOTE.search(re.sub(r"</?[a-z][^<>]*>|&[lg]t;", "", text))
    if "?" in text and first and first[0] == ">":  # the Mustasfa closes with "? <": which side is which is unknowable
        out = REVERSED.sub(" ", out)
    for rx, repl in RULES:
        out = rx.sub(repl, out)
    if not keep_ampersand:
        out = AMP.sub(" ", out)
    return text if out == text else SPACES.sub(" ", out).strip() or "* * *"  # a line of "=====" was a separator


def letters(text):
    return LETTERS.sub("", text)


def clean_db(path, slug, write=True):
    """Clean one database in place (or only check it). Returns entries changed, titles changed, characters."""
    conn = sqlite3.connect(path if write else f"file:{path}?mode=ro", uri=not write)
    have = [r[1] for r in conn.execute("PRAGMA table_info(entries)")]
    fields = [f for f in FIELDS if f in have]
    changed, bad = [], []
    for eid, *old in conn.execute(f"SELECT id,{','.join(fields)} FROM entries").fetchall():
        new = [clean_marks(v) if v else v for v in old]
        if new == old:
            continue
        for f, a, b in zip(fields, old, new):
            if a and a != b and letters(MARKUP.sub("", a)) != letters(b):
                bad.append(f"{slug} entry {eid} {f}: letters changed")
        row = dict(zip(fields, new))
        if not letters(row["text_vocalized"]) and letters(old[fields.index("text_vocalized")]):
            bad.append(f"{slug} entry {eid}: emptied")
        row["headword"] = row.get("headword") or None
        changed.append([row[f] for f in fields] + [lead_of(row["text_clean"]), eid])
    titles = [(clean_marks(t), i, t) for i, t in conn.execute("SELECT id,title FROM sections")]
    titles = [(n, i) for n, i, t in titles if n != t and letters(n) == letters(t)]
    if bad:
        raise ValueError("\n".join(bad[:12]) + f"\n{slug}: {len(bad)} refused")
    if write and (changed or titles):
        conn.executemany(f"UPDATE entries SET {','.join(f + '=?' for f in fields)},lead=? WHERE id=?", changed)
        conn.executemany("UPDATE sections SET title=? WHERE id=?", titles)
        conn.execute("INSERT INTO entry_fts(entry_fts) VALUES('rebuild')")
        conn.commit()
        conn.execute("VACUUM")
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError(f"{slug}: integrity")
    chars = conn.execute("SELECT COALESCE(SUM(LENGTH(text_clean)),0) FROM entries").fetchone()[0]
    conn.close()
    return len(changed), len(titles), chars


def next_name(name):
    m = re.fullmatch(r"(.+?)(?:-v(\d+))?\.db\.deflate", name)
    return f"{m[1]}-v{int(m[2] or 1) + 1}.db.deflate"


def job(args):
    """Clean a copy of one packaged book. Returns (slug, machine, counts, new metadata, copy, package) or None."""
    slug, machine, name, tmp, write = args
    try:  # look first: compressing is the slow part, and most books need nothing
        n, t, _ = clean_db((DIST if machine else DBS) / f"{name.split('.')[0] if machine else slug}.db", slug, False)
    except ValueError as e:
        return slug, machine, (-1, 0), str(e), None, None
    if not write or not (n or t):
        return (slug, machine, (n, t), {}, None, None) if n or t else None
    db = Path(tmp) / f"{name}.db"
    db.write_bytes(zlib.decompress((DIST / name).read_bytes(), -15))
    n, t, chars = clean_db(db, slug)
    raw = db.read_bytes()
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = comp.compress(raw) + comp.flush()
    file = next_name(name)
    pack = Path(tmp) / file
    pack.write_bytes(data)
    meta = {"db_bytes": len(raw), "deflate_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "sha256_db": hashlib.sha256(raw).hexdigest(),
            "download_url": f"https://github.com/spyamine/natadabar-data/releases/download/{RELEASE_TAG}/{file}"}
    if not machine:
        meta.update(file=file, chars=chars)
    return slug, machine, (n, t), meta, db, pack


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    manifest = json.loads((ROOT / "catalog/manifest.json").read_text())
    tashkil = json.loads((ROOT / "catalog/tashkil.json").read_text())
    jobs = [(s, False, m["file"]) for s, m in manifest.items()]
    jobs += [(s, True, m["download_url"].rsplit("/", 1)[1]) for s, m in tashkil.items()]
    jobs.sort(key=lambda j: -(DIST / j[2]).stat().st_size)
    with tempfile.TemporaryDirectory(dir=ROOT / "work") as tmp:
        with ProcessPoolExecutor(args.workers) as pool:
            done = [r for r in pool.map(job, [(*j, tmp, args.write) for j in jobs]) if r]
        for slug, machine, (n, t), meta, *_ in sorted(done, key=lambda r: -r[2][0]):
            print(meta if n < 0 else f"{slug}{' (tashkil)' if machine else ''}: {n} entries, {t} titles")
        print(len(done), "databases to clean")
        if {r[0] for r in done if r[1]} - {r[0] for r in done if not r[1]}:
            sys.exit("A vocalized edition changed but not its source")
        if any(r[2][0] < 0 for r in done):
            sys.exit("Nothing written: some books were refused")
        if not args.write:
            return
        for slug, machine, _, meta, db, pack in done:
            shutil.move(pack, DIST / pack.name)
            (tashkil if machine else manifest)[slug].update(meta)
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
