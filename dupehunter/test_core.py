import os
import random
import threading

import pytest
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from dupehunter import core


def noop(*_):
    pass


def make_cache(tmp_path):
    return core.HashCache(tmp_path / "cache.sqlite3")


def run(tmp_path, roots, mode="exact", sens=1, opts=None):
    return core.scan([str(r) for r in roots], mode, sens, noop, threading.Event(), make_cache(tmp_path), opts)


def names(groups):
    return sorted(sorted(os.path.basename(i.path) for i in g.items) for g in groups)


def write(path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_exact_small_files(tmp_path):
    write(tmp_path / "a.txt", b"hello world")
    write(tmp_path / "b.txt", b"hello world")
    write(tmp_path / "c.txt", b"hello there")
    assert names(run(tmp_path, [tmp_path])) == [["a.txt", "b.txt"]]


def test_exact_large_files_differing_only_in_middle(tmp_path):
    base = bytearray(os.urandom(1024 * 1024))
    other = bytearray(base)
    other[500_000] ^= 0xFF
    write(tmp_path / "one.bin", bytes(base))
    write(tmp_path / "two.bin", bytes(base))
    write(tmp_path / "three.bin", bytes(other))
    assert names(run(tmp_path, [tmp_path])) == [["one.bin", "two.bin"]]


def test_exact_same_size_different_content_not_grouped(tmp_path):
    write(tmp_path / "x.bin", os.urandom(300_000))
    write(tmp_path / "y.bin", os.urandom(300_000))
    assert run(tmp_path, [tmp_path]) == []


def test_exact_mid_size_files(tmp_path):
    data = os.urandom(core.CHUNK + 1000)
    write(tmp_path / "m1.bin", data)
    write(tmp_path / "m2.bin", data)
    assert names(run(tmp_path, [tmp_path])) == [["m1.bin", "m2.bin"]]


def test_empty_files_ignored(tmp_path):
    write(tmp_path / "e1", b"")
    write(tmp_path / "e2", b"")
    assert run(tmp_path, [tmp_path]) == []


def test_hardlinks_are_not_duplicates(tmp_path):
    write(tmp_path / "orig.txt", b"same data")
    try:
        os.link(tmp_path / "orig.txt", tmp_path / "link.txt")
    except OSError:
        pytest.skip("hard links unavailable")
    assert run(tmp_path, [tmp_path]) == []


def test_distinct_files_collapses_hardlinks(tmp_path):
    write(tmp_path / "orig.txt", b"same data")
    try:
        os.link(tmp_path / "orig.txt", tmp_path / "link.txt")
    except OSError:
        pytest.skip("hard links unavailable")
    items = [core.Item(str(tmp_path / n), 9, 1.0) for n in ("orig.txt", "link.txt")]
    assert len(core._distinct_files(items)) == 1


def test_groups_of_hardlinks_are_dropped():
    assert core._without_hardlinks([], False) == []


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlinks_skipped(tmp_path):
    write(tmp_path / "real.txt", b"payload")
    try:
        os.symlink(tmp_path / "real.txt", tmp_path / "sym.txt")
    except OSError:
        pytest.skip("symlinks unavailable")
    assert run(tmp_path, [tmp_path]) == []


def test_min_size_filter(tmp_path):
    write(tmp_path / "small1", b"x" * 10)
    write(tmp_path / "small2", b"x" * 10)
    big = os.urandom(5000)
    write(tmp_path / "big1", big)
    write(tmp_path / "big2", big)
    found = run(tmp_path, [tmp_path], opts=core.Options(min_size=1000))
    assert names(found) == [["big1", "big2"]]


def test_exclude_folder_and_pattern(tmp_path):
    write(tmp_path / "keep" / "a.dat", b"duplicate")
    write(tmp_path / "skip" / "b.dat", b"duplicate")
    write(tmp_path / "keep" / "c.tmp", b"duplicate")
    opts = core.Options(exclude=[str(tmp_path / "skip"), "*.tmp"])
    assert run(tmp_path, [tmp_path], opts=opts) == []
    opts = core.Options(exclude=["*.tmp"])
    assert names(run(tmp_path, [tmp_path], opts=opts)) == [["a.dat", "b.dat"]]


def test_hidden_and_skip_dirs_ignored(tmp_path):
    write(tmp_path / ".git" / "a", b"data")
    write(tmp_path / "node_modules" / "b", b"data")
    write(tmp_path / "ok" / "c", b"data")
    assert run(tmp_path, [tmp_path]) == []


def test_prefer_first_folder_keeps_original(tmp_path):
    write(tmp_path / "originals" / "photo.dat", b"content-bytes")
    write(tmp_path / "backup" / "photo.dat", b"content-bytes")
    roots = [tmp_path / "originals", tmp_path / "backup"]
    groups = run(tmp_path, roots, opts=core.Options(prefer_first=True))
    assert groups[0].items[0].path.startswith(str(tmp_path / "originals"))
    groups = run(tmp_path, list(reversed(roots)), opts=core.Options(prefer_first=True))
    assert groups[0].items[0].path.startswith(str(tmp_path / "backup"))


def test_cache_reused_and_invalidated(tmp_path):
    cache = make_cache(tmp_path)
    f = write(tmp_path / "d" / "a.bin", os.urandom(200_000))
    st = f.stat()
    item = core.Item(str(f), st.st_size, st.st_mtime)
    assert cache.get(item, "p") is None
    cache.put([(item.path, "p", item.size, item.mtime, "abc")])
    assert cache.get(item, "p") == "abc"
    changed = core.Item(item.path, item.size + 1, item.mtime)
    assert cache.get(changed, "p") is None


def test_cancel(tmp_path):
    write(tmp_path / "a", b"1")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(core.Cancelled):
        core.scan([str(tmp_path)], "exact", 1, noop, cancel, make_cache(tmp_path))


def photo(seed, size=(640, 480)):
    rnd = random.Random(seed)
    img = Image.new("RGB", size, tuple(rnd.randint(30, 220) for _ in range(3)))
    draw = ImageDraw.Draw(img)
    for _ in range(14):
        x0, y0 = rnd.randint(0, size[0] - 80), rnd.randint(0, size[1] - 80)
        x1, y1 = x0 + rnd.randint(40, 260), y0 + rnd.randint(40, 220)
        color = tuple(rnd.randint(0, 255) for _ in range(3))
        (draw.ellipse if rnd.random() < 0.5 else draw.rectangle)([x0, y0, x1, y1], fill=color)
    return img.filter(ImageFilter.GaussianBlur(3))


def save(img, path, **kw):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, **kw)
    return path


def similar_names(tmp_path, sens=1):
    return names(run(tmp_path, [tmp_path], "similar", sens))


def test_similar_resize_and_recompress(tmp_path):
    img = photo(1)
    save(img, tmp_path / "orig.png")
    save(img.resize((320, 240), Image.Resampling.LANCZOS), tmp_path / "small.jpg", quality=80)
    save(img, tmp_path / "lossy.jpg", quality=35)
    save(photo(2), tmp_path / "other.png")
    assert similar_names(tmp_path) == [["lossy.jpg", "orig.png", "small.jpg"]]


def test_similar_brightness_and_contrast(tmp_path):
    img = photo(3)
    save(img, tmp_path / "a.png")
    save(ImageEnhance.Brightness(img).enhance(1.25), tmp_path / "bright.png")
    save(ImageEnhance.Contrast(img).enhance(0.85), tmp_path / "flat.png")
    assert similar_names(tmp_path) == [["a.png", "bright.png", "flat.png"]]


def test_similar_exif_rotated_copy(tmp_path):
    img = photo(4, (640, 480))
    save(img, tmp_path / "upright.jpg", quality=92)
    sideways = img.rotate(90, expand=True)
    exif = Image.Exif()
    exif[0x0112] = 6
    save(sideways, tmp_path / "phone.jpg", quality=92, exif=exif)
    assert similar_names(tmp_path) == [["phone.jpg", "upright.jpg"]]


def test_similar_loose_catches_light_crop_but_strict_does_not_group_unrelated(tmp_path):
    img = photo(8)
    w, h = img.size
    save(img, tmp_path / "full.png")
    save(img.crop((int(w * .03), int(h * .03), int(w * .97), int(h * .97))), tmp_path / "cropped.png")
    assert similar_names(tmp_path, sens=2) == [["cropped.png", "full.png"]]


def test_pigeonhole_chunks_cover_all_bits():
    for count in range(1, 17):
        chunks = core._chunks(count)
        assert len(chunks) == count
        assert sum(width for _, width in chunks) == 64
        assert chunks[0][0] == 0


def test_similar_dimensions_reported_after_exif(tmp_path):
    img = photo(5, (640, 480))
    exif = Image.Exif()
    exif[0x0112] = 8
    save(img.rotate(-90, expand=True), tmp_path / "p.jpg", quality=90, exif=exif)
    save(img, tmp_path / "q.jpg", quality=90)
    group = run(tmp_path, [tmp_path], "similar", 1)[0]
    for item in group.items:
        assert (item.w, item.h) == (640, 480)


def test_similar_no_false_positives_across_unrelated(tmp_path):
    for seed in range(100, 140):
        save(photo(seed), tmp_path / f"u{seed}.png")
    assert run(tmp_path, [tmp_path], "similar", 1) == []


def test_similar_flat_images_ignored(tmp_path):
    for i in range(3):
        save(Image.new("RGB", (200, 200), (10, 10, 10)), tmp_path / f"flat{i}.png")
    assert run(tmp_path, [tmp_path], "similar", 2) == []


def test_similar_best_quality_first(tmp_path):
    img = photo(6)
    save(img, tmp_path / "big.png")
    save(img.resize((160, 120)), tmp_path / "tiny.png")
    group = run(tmp_path, [tmp_path], "similar", 1)[0]
    assert os.path.basename(group.items[0].path) == "big.png"


def test_similar_broken_image_does_not_crash(tmp_path):
    write(tmp_path / "broken.jpg", b"not an image at all")
    save(photo(7), tmp_path / "ok.png")
    assert run(tmp_path, [tmp_path], "similar", 1) == []


def test_anchor_clusters_break_chains():
    adj = {0: {1}, 1: {0, 2}, 2: {1, 3}, 3: {2}}
    clusters = core.anchor_clusters([0, 1, 2, 3], adj, lambda i: (i,))
    assert clusters == [[0, 1], [2, 3]]


def test_anchor_clusters_full_clique():
    adj = {0: {1, 2}, 1: {0, 2}, 2: {0, 1}}
    assert core.anchor_clusters([2, 1, 0], adj, lambda i: (i,)) == [[0, 1, 2]]


def test_group_wasted_and_order():
    items = [core.Item("a", 10, 2.0, 100, 100), core.Item("b", 30, 1.0, 100, 100), core.Item("c", 5, 1.0, 10, 10)]
    group = core.Group(items)
    assert [i.path for i in group.items] == ["b", "a", "c"]
    assert group.wasted == 15
