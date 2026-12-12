"""Scanning engine. No GUI imports here."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
SKIP_DIRS = {"node_modules", "__pycache__", "$RECYCLE.BIN", "System Volume Information"}
CHUNK = 64 * 1024
MAX_DIST = (2, 5, 7)  # strict / balanced / loose (bits out of 64)

Progress = Callable[[str, int, int], None]


class Cancelled(Exception):
    pass


@dataclass
class Item:
    path: str
    size: int
    mtime: float
    w: int = 0
    h: int = 0


@dataclass
class Group:
    items: list[Item]

    def __post_init__(self) -> None:
        # best candidate to keep goes first: resolution, size, oldest, shortest path
        self.items.sort(key=lambda i: (-(i.w * i.h), -i.size, i.mtime, len(i.path)))

    @property
    def wasted(self) -> int:
        return sum(i.size for i in self.items[1:])


class HashCache:
    """SQLite cache: a file is re-hashed only if its size or mtime changed."""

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


def _walk(roots: list[str], images_only: bool, cancel: threading.Event, progress: Progress) -> list[Item]:
    out: list[Item] = []
    seen: set = set()
    stack = [os.path.abspath(r) for r in roots]
    while stack:
        if cancel.is_set():
            raise Cancelled
        try:
            it = os.scandir(stack.pop())
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if not e.name.startswith(".") and e.name not in SKIP_DIRS:
                            stack.append(e.path)
                        continue
                    if not e.is_file(follow_symlinks=False):
                        continue
                    if images_only and os.path.splitext(e.name)[1].lower() not in IMG_EXT:
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if st.st_size == 0:
                    continue
                key = (st.st_dev, st.st_ino) if st.st_ino else e.path
                if key in seen:  # hardlink or overlapping folders
                    continue
                seen.add(key)
                out.append(Item(e.path, st.st_size, st.st_mtime))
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


def _dhash(it: Item) -> str:
    from PIL import Image

    with Image.open(it.path) as im:
        w, h = im.size
        im.draft("L", (160, 160))  # fast JPEG downscale on decode
        g = im.convert("L").resize((9, 8), Image.Resampling.BOX)
    px = g.tobytes()
    v = 0
    for r in range(8):
        for c in range(8):
            v = (v << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return f"{v:016x},{w},{h}"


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


def find_exact(items, cache, cancel, progress) -> list[Group]:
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
        if size <= 2 * CHUNK:  # partial hash already covered the whole file
            groups.append(Group(g))
        else:
            need.extend(g)
    if need:
        fh = _hashed(need, "f", _full, cache, "full", progress, cancel)
        buckets = defaultdict(list)
        for it in need:
            if it.path in fh:
                buckets[(it.size, fh[it.path])].append(it)
        groups += [Group(g) for g in buckets.values() if len(g) > 1]
    groups.sort(key=lambda g: -g.wasted)
    return groups


def find_similar(items, max_dist, cache, cancel, progress) -> list[Group]:
    res = _hashed(items, "d", _dhash, cache, "hash", progress, cancel)
    ents: list[tuple[Item, int]] = []
    for it in items:
        v = res.get(it.path)
        if not v:
            continue
        hs, w, h = v.split(",")
        hv = int(hs, 16)
        if hv == 0:  # flat image, hash is meaningless
            continue
        it.w, it.h = int(w), int(h)
        ents.append((it, hv))
    progress("compare", 0, 0)
    hashes = [h for _, h in ents]
    parent = list(range(len(ents)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # pigeonhole: hashes within distance <= 7 share at least one of 8 byte-chunks
    for c in range(8):
        if cancel.is_set():
            raise Cancelled
        buckets = defaultdict(list)
        for i, h in enumerate(hashes):
            buckets[(h >> (8 * c)) & 0xFF].append(i)
        for idx in buckets.values():
            for a in range(len(idx)):
                ia = idx[a]
                for b in range(a + 1, len(idx)):
                    ib = idx[b]
                    ra, rb = find(ia), find(ib)
                    if ra != rb and (hashes[ia] ^ hashes[ib]).bit_count() <= max_dist:
                        parent[ra] = rb
    comps = defaultdict(list)
    for i, (it, _) in enumerate(ents):
        comps[find(i)].append(it)
    groups = [Group(g) for g in comps.values() if len(g) > 1]
    groups.sort(key=lambda g: -g.wasted)
    return groups


def scan(roots, mode: str, sens: int, progress: Progress, cancel: threading.Event,
         cache: HashCache | None = None) -> list[Group]:
    cache = cache or HashCache()
    items = _walk(roots, mode == "similar", cancel, progress)
    if mode == "similar":
        return find_similar(items, MAX_DIST[sens], cache, cancel, progress)
    return find_exact(items, cache, cancel, progress)
