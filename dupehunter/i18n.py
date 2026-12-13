from __future__ import annotations

_lang = "en"

S = {
    "ru": {
        "tag": "Находит дубликаты и похожие фото.\nУдаляет безопасно — только в корзину.",
        "drop": "Перетащите папки сюда",
        "add": "Добавить папку",
        "mode_exact": "Точные копии",
        "mode_similar": "Похожие фото",
        "mode_exact_d": "Файлы с одинаковым содержимым. Любые типы.",
        "mode_similar_d": "Одно фото в другом размере, качестве или с небольшой обрезкой.",
        "opts": "Фильтры",
        "min_size": "Минимальный размер файла",
        "size0": "Любой",
        "size1": "100 КБ",
        "size2": "1 МБ",
        "size3": "10 МБ",
        "skip": "Пропускать",
        "skip_add": "Папку",
        "skip_ph": "Или маску, например *.tmp",
        "prefer": "Оставлять файлы из первой папки",
        "export": "Экспорт CSV",
        "exported": "Отчёт сохранён",
        "export_fail": "Не удалось сохранить отчёт",
        "m_open": "Открыть",
        "m_show": "Показать в папке",
        "m_copy": "Скопировать путь",
        "sens": "Чувствительность",
        "sens0": "Строго",
        "sens1": "Средне",
        "sens2": "Мягко",
        "start": "Начать поиск",
        "cancel": "Отмена",
        "st_collect": "Ищу файлы…",
        "st_partial": "Быстрая проверка…",
        "st_full": "Полная проверка…",
        "st_hash": "Анализирую фото…",
        "st_compare": "Ищу похожие…",
        "found": "Найдено: {0} {1}",
        "reclaim": "Можно освободить {0}",
        "selected": "Выбрано",
        "keep": "ОСТАВИТЬ",
        "delete": "УДАЛИТЬ",
        "auto": "Выбрать автоматически",
        "none": "Снять выбор",
        "trash": "В корзину",
        "new": "Новый поиск",
        "more": "Показать ещё ({0})",
        "group": "Группа {0}",
        "ginfo": "{0} {1} · освободится {2}",
        "ctitle": "Переместить в корзину?",
        "ctext": "Будет перемещено: {0} ({1}).\nИх можно восстановить из корзины.",
        "done": "Готово: {0}, освобождено {1}",
        "failed": "Не удалось удалить: {0}",
        "empty": "Ничего не найдено",
        "empty_s": "Дубликатов в выбранных папках нет.",
        "cannot": "Нужно оставить хотя бы один файл",
        "pick": "Выберите папку",
        "open": "Двойной клик — открыть файл",
        "w_file": "файл|файла|файлов",
        "w_group": "группа|группы|групп",
        "err": "Ошибка сканирования: {0}",
    },
    "en": {
        "tag": "Finds duplicates and similar photos.\nDeletes safely — to the Trash only.",
        "drop": "Drop folders here",
        "add": "Add folder",
        "mode_exact": "Exact copies",
        "mode_similar": "Similar photos",
        "mode_exact_d": "Files with identical content. Any type.",
        "mode_similar_d": "The same photo resized, recompressed or lightly cropped.",
        "opts": "Filters",
        "min_size": "Minimum file size",
        "size0": "Any",
        "size1": "100 KB",
        "size2": "1 MB",
        "size3": "10 MB",
        "skip": "Skip",
        "skip_add": "Folder",
        "skip_ph": "Or a pattern, e.g. *.tmp",
        "prefer": "Keep files from the first folder",
        "export": "Export CSV",
        "exported": "Report saved",
        "export_fail": "Could not save the report",
        "m_open": "Open",
        "m_show": "Show in folder",
        "m_copy": "Copy path",
        "sens": "Sensitivity",
        "sens0": "Strict",
        "sens1": "Balanced",
        "sens2": "Loose",
        "start": "Start scan",
        "cancel": "Cancel",
        "st_collect": "Looking for files…",
        "st_partial": "Quick check…",
        "st_full": "Full check…",
        "st_hash": "Analyzing photos…",
        "st_compare": "Finding similar…",
        "found": "Found: {0} {1}",
        "reclaim": "You can free up {0}",
        "selected": "Selected",
        "keep": "KEEP",
        "delete": "DELETE",
        "auto": "Auto-select",
        "none": "Clear selection",
        "trash": "Move to Trash",
        "new": "New scan",
        "more": "Show more ({0})",
        "group": "Group {0}",
        "ginfo": "{0} {1} · frees {2}",
        "ctitle": "Move to Trash?",
        "ctext": "{0} ({1}) will be moved to the Trash.\nYou can restore them from there.",
        "done": "Done: {0}, freed {1}",
        "failed": "Could not delete: {0}",
        "empty": "Nothing found",
        "empty_s": "No duplicates in the selected folders.",
        "cannot": "Keep at least one file in each group",
        "pick": "Choose a folder",
        "open": "Double-click to open the file",
        "w_file": "file|files",
        "w_group": "group|groups",
        "err": "Scan error: {0}",
    },
}


def set_lang(lang: str) -> None:
    global _lang
    _lang = lang if lang in S else "en"


def lang() -> str:
    return _lang


def tr(key: str, *args) -> str:
    s = S[_lang][key]
    return s.format(*args) if args else s


def plural(n: int, key: str) -> str:
    forms = tr(key).split("|")
    if _lang == "ru":
        if n % 10 == 1 and n % 100 != 11:
            return forms[0]
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return forms[1]
        return forms[2]
    return forms[0] if n == 1 else forms[1]


def count(n: int, key: str) -> str:
    return f"{n} {plural(n, key)}"


def human_size(n: float) -> str:
    units = ("Б", "КБ", "МБ", "ГБ", "ТБ") if _lang == "ru" else ("B", "KB", "MB", "GB", "TB")
    x, i = float(n), 0
    while x >= 1024 and i < 4:
        x /= 1024
        i += 1
    s = f"{int(x)} {units[i]}" if i == 0 else f"{x:.1f} {units[i]}"
    return s.replace(".", ",") if _lang == "ru" else s
