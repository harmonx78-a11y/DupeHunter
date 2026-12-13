from __future__ import annotations

import csv
import time
from typing import Iterable

from .core import Group

HEADER = ("group", "action", "path", "size_bytes", "modified", "width", "height")


def write_csv(path: str, groups: Iterable[Group], marked: set[str]) -> int:
    rows = 0
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        for number, group in enumerate(groups, 1):
            for item in group.items:
                writer.writerow((
                    number,
                    "delete" if item.path in marked else "keep",
                    item.path,
                    item.size,
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(item.mtime)),
                    item.w or "",
                    item.h or "",
                ))
                rows += 1
    return rows
