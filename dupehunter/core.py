from __future__ import annotations

import fnmatch
import hashlib
import math
import os
import sqlite3
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from operator import mul
from pathlib import Path
from typing import Callable

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
SKIP_DIRS = {"node_modules", "__pycache__", "$RECYCLE.BIN", "System Volume Information"}
CHUNK = 64 * 1024
MAX_DIST = (3, 6, 10)
MAX_DDIST = (5, 10, 16)
HASH_KIND = "h2"

Progress = Callable[[str, int, int], None]


class Cancelled(Exception):
    pass


@dataclass
class Options:
    min_size: int = 0
    exclude: list[str] = field(default_factory=list)
    prefer_first: bool = False


@dataclass
class Item:
    path: str
    size: int
    mtime: float
    w: int = 0
    h: int = 0
    rank: int = 0


def quality_key(i: Item, prefer_first: bool = False) -> tuple:
    base = (-(i.w * i.h), -i.size, i.mtime, len(i.path))
    return (i.rank, *base) if prefer_first else base


@dataclass
class Group:
    items: list[Item]
    prefer_first: bool = False

    def __post_init__(self) -> None:
        self.items.sort(key=lambda i: quality_key(i, self.prefer_first))

    @property
    def wasted(self) -> int:
        return sum(i.size for i in self.items[1:])


class HashCache:

    def __init__(self, path: str | Path | None = None):
        path = path or Path.home() / ".dupehunter" / "cache.sqlite3"
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(str(path), check_same_thread=False)
        except (OSError, sqlite3.Error):
            self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS c(path TEXT, kind TEXT, size INT, mtime REAL, val TEXT,"
            " PRIMARY KEY(path, kind))"
        )

    def get(self, it: Item, kind: str) -> str | None:
        with self.lock:
            r = self.db.execute(
                "SELECT size, mtime, val FROM c WHERE path=? AND kind=?", (it.path, kind)
            ).fetchone()
        return r[2] if r and r[0] == it.size and r[1] == it.mtime else None

    def put(self, rows: list[tuple]) -> None:
        if rows:
            with self.lock:
                self.db.executemany("INSERT OR REPLACE INTO c VALUES(?,?,?,?,?)", rows)
                self.db.commit()


class _Filter:
    def __init__(self, exclude: list[str]):
        self.dirs: list[str] = []
        self.patterns: list[str] = []
        for entry in exclude:
            entry = entry.strip()
            if not entry:
                continue
            if os.path.isdir(entry):
                self.dirs.append(os.path.normcase(os.path.abspath(entry)))
            else:
                self.patterns.append(entry)

    def skip_dir(self, path: str, name: str) -> bool:
        norm = os.path.normcase(os.path.abspath(path))
        for d in self.dirs:
            if norm == d or norm.startswith(d + os.sep):
                return True
        return any(fnmatch.fnmatch(name, p) for p in self.patterns)

    def skip_file(self, name: str) -> bool:
        return any(fnmatch.fnmatch(name, p) for p in self.patterns)


def _walk(roots: list[str], images_only: bool, cancel: threading.Event, progress: Progress,
          opts: Options | None = None) -> list[Item]:
    opts = opts or Options()
    flt = _Filter(opts.exclude)
    out: list[Item] = []
    seen: set = set()
    stack = [(os.path.abspath(r), rank) for rank, r in reversed(list(enumerate(roots)))]
    while stack:
        if cancel.is_set():
            raise Cancelled
        folder, rank = stack.pop()
        if flt.skip_dir(folder, os.path.basename(folder)):
            continue
        try:
            it = os.scandir(folder)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if not e.name.startswith(".") and e.name not in SKIP_DIRS:
                            stack.append((e.path, rank))
                        continue
                    if not e.is_file(follow_symlinks=False):
                        continue
                    if flt.skip_file(e.name):
                        continue
                    if images_only and os.path.splitext(e.name)[1].lower() not in IMG_EXT:
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if st.st_size == 0 or st.st_size < opts.min_size:
                    continue
                key = (st.st_dev, st.st_ino) if st.st_ino else e.path
                if key in seen:
                    continue
                seen.add(key)
                out.append(Item(e.path, st.st_size, st.st_mtime, rank=rank))
                if len(out) % 250 == 0:
                    progress("collect", len(out), 0)
    progress("collect", len(out), 0)
    return out


def _partial(it: Item) -> str:
    h = hashlib.blake2b(digest_size=16)
    with open(it.path, "rb") as f:
        h.update(f.read(CHUNK))
        if it.size > CHUNK:
            f.seek(max(CHUNK, it.size - CHUNK))
            h.update(f.read(CHUNK))
    return h.hexdigest()


def _full(it: Item) -> str:
    h = hashlib.blake2b(digest_size=16)
    buf = bytearray(1 << 20)
    with open(it.path, "rb") as f:
        while n := f.readinto(buf):
            h.update(memoryview(buf)[:n])
    return h.hexdigest()


_COS = [[math.cos((2 * x + 1) * u * math.pi / 64) for x in range(32)] for u in range(8)]


def _phash(px: bytes) -> int:
    rows = [px[y * 32:(y + 1) * 32] for y in range(32)]
    tmp = [[sum(map(mul, row, c)) for c in _COS] for row in rows]
    cols = list(zip(*tmp))
    coef = [sum(map(mul, cols[u], _COS[v])) for v in range(8) for u in range(8)]
    median = sorted(coef[1:])[31]
    bits = 0
    for c in coef:
        bits = (bits << 1) | (c > median)
    return bits


def _dhash(px: bytes) -> int:
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return bits


def _image_hash(it: Item) -> str:
    from PIL import Image, ImageOps

    with Image.open(it.path) as im:
        w, h = im.size
        try:
            orientation = im.getexif().get(0x0112, 1)
        except Exception:
            orientation = 1
        if orientation in (5, 6, 7, 8):
            w, h = h, w
        im.draft("L", (256, 256))
        im = ImageOps.exif_transpose(im)
        gray = im.convert("L")
        wide = gray.resize((9, 8), Image.Resampling.BOX).tobytes()
        square = gray.resize((32, 32), Image.Resampling.LANCZOS).tobytes()
    return f"{_phash(square):016x}{_dhash(wide):016x},{w},{h}"


def _hashed(items, kind, fn, cache: HashCache, stage, progress: Progress, cancel) -> dict[str, str]:
    out: dict[str, str] = {}
    todo = []
    for it in items:
        v = cache.get(it, kind)
        if v is not None:
            out[it.path] = v
        else:
            todo.append(it)
    total, done = len(items), len(out)
    progress(stage, done, total)
    if not todo:
        return out
    rows = []
    ex = ThreadPoolExecutor(min(8, (os.cpu_count() or 2) * 2))
    try:
        futs = {ex.submit(fn, it): it for it in todo}
        for f in as_completed(futs):
            if cancel.is_set():
                raise Cancelled
            it = futs[f]
            done += 1
            try:
                v = f.result()
            except Exception:
                v = None
            if v is not None:
                out[it.path] = v
                rows.append((it.path, kind, it.size, it.mtime, v))
            progress(stage, done, total)
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    cache.put(rows)
    return out


def _distinct_files(items: list[Item]) -> list[Item]:
    seen: set = set()
    out = []
    for it in items:
        try:
            st = os.stat(it.path)
        except OSError:
            continue
        key = (st.st_dev, st.st_ino) if st.st_ino else it.path
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out


def _without_hardlinks(groups: list[Group], prefer_first: bool) -> list[Group]:
    result = []
    for g in groups:
        items = _distinct_files(g.items)
        if len(items) > 1:
            result.append(Group(items, prefer_first))
    return result


def find_exact(items, cache, cancel, progress, prefer_first: bool = False) -> list[Group]:
    by_size = defaultdict(list)
    for it in items:
        by_size[it.size].append(it)
    cand = [i for g in by_size.values() if len(g) > 1 for i in g]
    if not cand:
        return []
    ph = _hashed(cand, "p", _partial, cache, "partial", progress, cancel)
    buckets = defaultdict(list)
    for it in cand:
        if it.path in ph:
            buckets[(it.size, ph[it.path])].append(it)
    groups, need = [], []
    for (size, _), g in buckets.items():
        if len(g) < 2:
            continue
        if size <= 2 * CHUNK:
            groups.append(Group(g, prefer_first))
        else:
            need.extend(g)
    if need:
        fh = _hashed(need, "f", _full, cache, "full", progress, cancel)
        buckets = defaultdict(list)
        for it in need:
            if it.path in fh:
                buckets[(it.size, fh[it.path])].append(it)
        groups += [Group(g, prefer_first) for g in buckets.values() if len(g) > 1]
    groups = _without_hardlinks(groups, prefer_first)
    groups.sort(key=lambda g: -g.wasted)
    return groups


def anchor_clusters(members: list[int], adj: dict[int, set[int]], order: Callable[[int], tuple]) -> list[list[int]]:
    ranked = sorted(members, key=order)
    assigned: set[int] = set()
    clusters = []
    for anchor in ranked:
        if anchor in assigned:
            continue
        assigned.add(anchor)
        cluster = [anchor]
        for m in ranked:
            if m not in assigned and m in adj[anchor]:
                assigned.add(m)
                cluster.append(m)
        if len(cluster) > 1:
            clusters.append(cluster)
    return clusters


def _chunks(count: int) -> list[tuple[int, int]]:
    edges = [round(i * 64 / count) for i in range(count + 1)]
    return [(edges[i], edges[i + 1] - edges[i]) for i in range(count)]


def find_similar(items, sens, cache, cancel, progress, prefer_first: bool = False) -> list[Group]:
    res = _hashed(items, HASH_KIND, _image_hash, cache, "hash", progress, cancel)
    ents: list[tuple[Item, int, int]] = []
    for it in items:
        v = res.get(it.path)
        if not v:
            continue
        digest, w, h = v.split(",")
        p, d = int(digest[:16], 16), int(digest[16:], 16)
        if d == 0:
            continue
        it.w, it.h = int(w), int(h)
        ents.append((it, p, d))
    progress("compare", 0, 0)
    pmax, dmax = MAX_DIST[sens], MAX_DDIST[sens]
    phashes = [p for _, p, _ in ents]
    dhashes = [d for _, _, d in ents]
    adj: dict[int, set[int]] = defaultdict(set)
    for shift, width in _chunks(pmax + 1):
        if cancel.is_set():
            raise Cancelled
        mask = (1 << width) - 1
        buckets = defaultdict(list)
        for i, p in enumerate(phashes):
            buckets[(p >> shift) & mask].append(i)
        for idx in buckets.values():
            for a in range(len(idx)):
                ia = idx[a]
                for b in range(a + 1, len(idx)):
                    ib = idx[b]
                    if ib in adj[ia]:
                        continue
                    if ((phashes[ia] ^ phashes[ib]).bit_count() <= pmax
                            and (dhashes[ia] ^ dhashes[ib]).bit_count() <= dmax):
                        adj[ia].add(ib)
                        adj[ib].add(ia)
    seen: set[int] = set()
    groups: list[Group] = []

    def order(i: int) -> tuple:
        return quality_key(ents[i][0], prefer_first)

    for start in list(adj):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            n = stack.pop()
            comp.append(n)
            for m in adj[n]:
                if m not in seen:
                    seen.add(m)
                    stack.append(m)
        for cluster in anchor_clusters(comp, adj, order):
            groups.append(Group([ents[i][0] for i in cluster], prefer_first))
    groups = _without_hardlinks(groups, prefer_first)
    groups.sort(key=lambda g: -g.wasted)
    return groups


def scan(roots, mode: str, sens: int, progress: Progress, cancel: threading.Event,
         cache: HashCache | None = None, opts: Options | None = None) -> list[Group]:
    opts = opts or Options()
    cache = cache or HashCache()
    items = _walk(roots, mode == "similar", cancel, progress, opts)
    if mode == "similar":
        return find_similar(items, sens, cache, cancel, progress, opts.prefer_first)
    return find_exact(items, cache, cancel, progress, opts.prefer_first)
