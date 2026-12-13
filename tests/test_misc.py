import csv

from dupehunter import core, i18n, report


def test_translations_have_same_keys():
    assert set(i18n.S["ru"]) == set(i18n.S["en"])


def test_translation_placeholders_match():
    import re
    for key in i18n.S["en"]:
        a = re.findall(r"\{\d*\}", i18n.S["en"][key])
        b = re.findall(r"\{\d*\}", i18n.S["ru"][key])
        assert sorted(a) == sorted(b), key


def test_plural_russian():
    i18n.set_lang("ru")
    try:
        assert [i18n.plural(n, "w_file") for n in (1, 2, 5, 11, 21, 22, 25)] == [
            "файл", "файла", "файлов", "файлов", "файл", "файла", "файлов"]
    finally:
        i18n.set_lang("en")


def test_plural_english():
    i18n.set_lang("en")
    assert i18n.plural(1, "w_file") == "file"
    assert i18n.plural(2, "w_file") == "files"


def test_human_size():
    i18n.set_lang("en")
    assert i18n.human_size(0) == "0 B"
    assert i18n.human_size(1536) == "1.5 KB"


def test_csv_report(tmp_path):
    group = core.Group([core.Item("/a/one.jpg", 100, 0.0, 10, 20), core.Item("/b/two.jpg", 50, 1.0, 10, 20)])
    out = tmp_path / "r.csv"
    assert report.write_csv(str(out), [group], {"/b/two.jpg"}) == 2
    rows = list(csv.reader(open(out, encoding="utf-8-sig")))
    assert rows[0] == list(report.HEADER)
    assert [r[1] for r in rows[1:]] == ["keep", "delete"]
    assert rows[1][5:] == ["10", "20"]
