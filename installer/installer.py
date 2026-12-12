from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from dupehunter import __version__
from dupehunter.widgets import ACCENT, ACCENT2, AF, MUTED, QSS, TEXT, AButton, FadeStack, Tween, mixc

if sys.platform == "win32":
    import winreg

APP = "DupeHunter"
PUBLISHER = "HarmonX"
EXE = "DupeHunter.exe"
UNINSTALLER = "Uninstall.exe"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\DupeHunter"
ROOT = Path(__file__).resolve().parent.parent
FROZEN = getattr(sys, "frozen", False)
BASE = Path(getattr(sys, "_MEIPASS", ROOT))

STRINGS = {
    "en": {
        "tagline": "Find duplicate files and similar photos. Clean up safely.",
        "w_title": "Welcome to DupeHunter",
        "w_text": "Find exact duplicates and visually similar photos, then clean them up safely. "
                  "Everything you remove goes to the Trash.",
        "install": "Install",
        "customize": "Customize",
        "o_title": "Installation options",
        "o_text": "Choose where DupeHunter is installed and how you want to launch it.",
        "folder": "Install location",
        "browse": "Browse",
        "need": "Requires about {0}",
        "desk": "Desktop shortcut",
        "menu": "Start menu shortcut",
        "back": "Back",
        "p_title": "Installing",
        "u_run": "Removing",
        "copying": "Copying files…",
        "shortcuts": "Creating shortcuts…",
        "finishing": "Finishing up…",
        "removing": "Removing files…",
        "d_title": "All set",
        "d_text": "DupeHunter has been installed.",
        "launch": "Launch DupeHunter",
        "finish": "Finish",
        "e_title": "Something went wrong",
        "retry": "Try again",
        "close": "Close",
        "u_title": "Remove DupeHunter?",
        "u_text": "This removes the app and its shortcuts. Your own files are not touched.",
        "uninstall": "Uninstall",
        "cancel": "Cancel",
        "ud_text": "DupeHunter has been removed.",
        "s_install": ["Welcome", "Options", "Install", "Done"],
        "s_remove": ["Confirm", "Remove", "Done"],
        "pick": "Choose a folder",
    },
    "ru": {
        "tagline": "Поиск дубликатов и похожих фото. Безопасная очистка.",
        "w_title": "Добро пожаловать в DupeHunter",
        "w_text": "Находит точные дубликаты и похожие фото и безопасно их удаляет. "
                  "Всё, что вы удаляете, попадает в корзину.",
        "install": "Установить",
        "customize": "Настроить",
        "o_title": "Параметры установки",
        "o_text": "Выберите папку установки и способ запуска DupeHunter.",
        "folder": "Папка установки",
        "browse": "Обзор",
        "need": "Потребуется около {0}",
        "desk": "Ярлык на рабочем столе",
        "menu": "Ярлык в меню «Пуск»",
        "back": "Назад",
        "p_title": "Установка",
        "u_run": "Удаление",
        "copying": "Копирование файлов…",
        "shortcuts": "Создание ярлыков…",
        "finishing": "Завершение…",
        "removing": "Удаление файлов…",
        "d_title": "Готово",
        "d_text": "DupeHunter установлен.",
        "launch": "Запустить DupeHunter",
        "finish": "Завершить",
        "e_title": "Что-то пошло не так",
        "retry": "Повторить",
        "close": "Закрыть",
        "u_title": "Удалить DupeHunter?",
        "u_text": "Будут удалены программа и её ярлыки. Ваши файлы не затрагиваются.",
        "uninstall": "Удалить",
        "cancel": "Отмена",
        "ud_text": "DupeHunter удалён.",
        "s_install": ["Приветствие", "Параметры", "Установка", "Готово"],
        "s_remove": ["Подтверждение", "Удаление", "Готово"],
        "pick": "Выберите папку",
    },
}

LANG = "ru" if QLocale.system().name().startswith("ru") else "en"


def t(key: str, *args):
    s = STRINGS[LANG][key]
    return s.format(*args) if args and isinstance(s, str) else s


def human_size(n: float) -> str:
    units = ("Б", "КБ", "МБ", "ГБ") if LANG == "ru" else ("B", "KB", "MB", "GB")
    x, i = float(n), 0
    while x >= 1024 and i < 3:
        x /= 1024
        i += 1
    return f"{int(x)} {units[i]}" if i == 0 else f"{x:.0f} {units[i]}"


def payload_path() -> Path:
    return BASE / "payload.zip" if FROZEN else ROOT / "build" / "payload.zip"


def default_dir() -> Path:
    root = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(root) / "Programs" / APP


def quote(p) -> str:
    return str(p).replace("'", "''")


def run_powershell(script: str) -> None:
    if sys.platform != "win32":
        return
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True,
        check=False,
    )


def create_shortcut(folder: str, exe: Path) -> None:
    run_powershell(
        f"$d=[Environment]::GetFolderPath('{folder}');"
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '{APP}.lnk'));"
        f"$s.TargetPath='{quote(exe)}';$s.WorkingDirectory='{quote(exe.parent)}';"
        f"$s.IconLocation='{quote(exe)},0';$s.Save()"
    )


def remove_shortcuts() -> None:
    run_powershell(
        "foreach($k in 'Desktop','Programs'){"
        f"$p=Join-Path ([Environment]::GetFolderPath($k)) '{APP}.lnk';"
        "if(Test-Path $p){Remove-Item $p -Force}}"
    )


def register_app(target: Path, size_kb: int) -> None:
    if sys.platform != "win32":
        return
    uninstall_cmd = f'"{target / UNINSTALLER}" --uninstall'
    values = {
        "DisplayName": APP,
        "DisplayVersion": __version__,
        "Publisher": PUBLISHER,
        "InstallLocation": str(target),
        "DisplayIcon": str(target / EXE),
        "UninstallString": uninstall_cmd,
        "QuietUninstallString": uninstall_cmd,
    }
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name, value in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", size_kb)):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)


def unregister_app() -> None:
    if sys.platform == "win32":
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_KEY)
        except OSError:
            pass


def detached(args: list[str], cwd: str | None = None) -> None:
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    subprocess.Popen(args, cwd=cwd, creationflags=flags, close_fds=True)


class InstallTask(QThread):
    progress = Signal(float, str)
    done = Signal()
    failed = Signal(str)

    def __init__(self, target: Path, desktop: bool, menu: bool):
        super().__init__()
        self.target, self.desktop, self.menu = target, desktop, menu

    def run(self):
        try:
            self._install()
            self.done.emit()
        except Exception as e:
            self.failed.emit(str(e))

    def _install(self):
        self.progress.emit(0.0, t("copying"))
        self.target.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(payload_path()) as z:
            infos = z.infolist()
            total = sum(i.file_size for i in infos) or 1
            copied, step = 0, 0
            for info in infos:
                z.extract(info, self.target)
                copied += info.file_size
                step += 1
                if step % 8 == 0:
                    self.progress.emit(0.9 * copied / total, t("copying"))
        if FROZEN:
            shutil.copy2(sys.executable, self.target / UNINSTALLER)
        self.progress.emit(0.93, t("shortcuts"))
        exe = self.target / EXE
        if self.desktop:
            create_shortcut("Desktop", exe)
        if self.menu:
            create_shortcut("Programs", exe)
        self.progress.emit(0.97, t("finishing"))
        size_kb = sum(f.stat().st_size for f in self.target.rglob("*") if f.is_file()) // 1024
        register_app(self.target, size_kb)
        self.progress.emit(1.0, t("finishing"))


class UninstallTask(QThread):
    progress = Signal(float, str)
    done = Signal()
    failed = Signal(str)

    def __init__(self, target: Path):
        super().__init__()
        self.target = target

    def run(self):
        try:
            self.progress.emit(0.05, t("shortcuts"))
            remove_shortcuts()
            unregister_app()
            files = [Path(r) / f for r, _, fs in os.walk(self.target) for f in fs]
            total = len(files) or 1
            for i, f in enumerate(files, 1):
                try:
                    f.unlink()
                except OSError:
                    pass
                if i % 8 == 0:
                    self.progress.emit(0.1 + 0.85 * i / total, t("removing"))
            for r, dirs, _ in os.walk(self.target, topdown=False):
                for d in dirs:
                    try:
                        os.rmdir(os.path.join(r, d))
                    except OSError:
                        pass
            self.progress.emit(1.0, t("removing"))
            self.done.emit()
        except Exception as e:
            self.failed.emit(str(e))


class Switch(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked=True):
        super().__init__()
        self.on, self.k = checked, 1.0 if checked else 0.0
        self._t = Tween(self, self.k, self._s, 220)
        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _s(self, v):
        self.k = v
        self.update()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.on = not self.on
            self._t.to(1.0 if self.on else 0.0)
            self.toggled.emit(self.on)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(mixc(QColor(255, 255, 255, 36), QColor(228, 228, 231, 255), self.k))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.left() + 3 + (r.width() - d - 6) * self.k
        p.setBrush(mixc(QColor(228, 228, 231), QColor(12, 12, 14), self.k))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class Bar(QWidget):
    def __init__(self):
        super().__init__()
        self.v = 0.0
        self._t = Tween(self, 0, self._s, 320)
        self.setFixedHeight(12)

    def _s(self, v):
        self.v = v
        self.update()

    def set_value(self, frac: float):
        self._t.to(max(0.0, min(1.0, frac)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        w = max(r.height(), r.width() * self.v)
        fill = QRectF(r.left(), r.top(), w, r.height())
        g = QLinearGradient(fill.topLeft(), fill.topRight())
        g.setColorAt(0, QColor(ACCENT2))
        g.setColorAt(1, QColor("#ffffff"))
        p.setBrush(g)
        p.drawRoundedRect(fill, r.height() / 2, r.height() / 2)


class Check(QWidget):
    def __init__(self):
        super().__init__()
        self.k = 0.0
        self._t = Tween(self, 0, self._s, 900)
        self.setFixedSize(92, 92)

    def _s(self, v):
        self.k = v
        self.update()

    def start(self):
        self._t.jump(0)
        self._t.to(1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(6, 6, 80, 80)
        ring = min(1.0, self.k * 1.8)
        pen = QPen(QColor(255, 255, 255, 235), 4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90 * 16, int(-360 * 16 * ring))
        q = max(0.0, (self.k - 0.45) / 0.55)
        a, b, c = QPointF(27, 47), QPointF(41, 61), QPointF(66, 33)
        pen.setWidth(6)
        p.setPen(pen)
        if q > 0:
            s1 = min(1.0, q / 0.4)
            p.drawLine(a, a + (b - a) * s1)
        if q > 0.4:
            s2 = min(1.0, (q - 0.4) / 0.6)
            p.drawLine(b, b + (c - b) * s2)


class Steps(QWidget):
    def __init__(self, labels):
        super().__init__()
        self.labels, self.cur = list(labels), 0.0
        self._t = Tween(self, 0, self._s, 380)
        self.setFixedHeight(len(self.labels) * 42 + 8)

    def _s(self, v):
        self.cur = v
        self.update()

    def go(self, i: int):
        self._t.to(i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = self.font()
        f.setPixelSize(14)
        for i, label in enumerate(self.labels):
            y = 20 + i * 42
            now = max(0.0, 1 - abs(self.cur - i))
            done = max(0.0, min(1.0, self.cur - i))
            lit = max(now, done)
            if i < len(self.labels) - 1:
                fill = max(0.0, min(1.0, self.cur - i))
                p.setPen(QPen(QColor(255, 255, 255, int(24 + 100 * fill)), 2))
                p.drawLine(QPointF(9, y + 11), QPointF(9, y + 31))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, int(40 + 215 * lit)))
            p.drawEllipse(QPointF(9, y), 5, 5)
            if now > 0:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, int(70 * now)), 1.5))
                p.drawEllipse(QPointF(9, y), 9, 9)
            f.setBold(now > 0.5)
            p.setFont(f)
            p.setPen(mixc(QColor(MUTED), QColor(TEXT), lit))
            p.drawText(QRectF(32, y - 12, 200, 24), AF.AlignVCenter | AF.AlignLeft, label)


EXTRA_QSS = f"""
QLineEdit {{ background:rgba(255,255,255,0.06); border:1px solid rgba(255,255,255,0.12); border-radius:12px;
    padding:11px 14px; selection-background-color:#52525b; }}
QLineEdit:focus {{ border:1px solid rgba(255,255,255,0.38); }}
#row {{ background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); border-radius:14px; }}
#name {{ font-size:24px; font-weight:700; }}
#err {{ color:#d4d4d8; font-size:13px; }}
"""


def make_page(title_style="h2"):
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(10)
    h = QLabel()
    h.setObjectName(title_style)
    h.setWordWrap(True)
    s = QLabel()
    s.setObjectName("sub")
    s.setWordWrap(True)
    s.setAlignment(AF.AlignTop | AF.AlignLeft)
    v.addWidget(h)
    v.addWidget(s)
    return w, v, h, s


def button_row(*items, left=None):
    row = QHBoxLayout()
    row.setSpacing(10)
    if left is not None:
        row.addWidget(left)
    row.addStretch(1)
    for b in items:
        row.addWidget(b)
    return row


class Window(QWidget):
    W, H, SIDE = 800, 520, 272

    def __init__(self, uninstall: bool, target: Path):
        super().__init__()
        self.uninstall, self.target, self.task, self.busy = uninstall, target, None, False
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowMinimizeButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.W, self.H)
        self.setWindowTitle(f"{APP} " + (t("uninstall") if uninstall else t("install")))
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._side())
        root.addWidget(self._main(), 1)
        self._start_page()

    def _side(self) -> QWidget:
        side = QWidget()
        side.setFixedWidth(self.SIDE)
        v = QVBoxLayout(side)
        v.setContentsMargins(36, 42, 24, 36)
        icon = QLabel()
        pm = QPixmap(str(BASE / "assets" / "icon.png")).scaled(
            128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(2)
        icon.setPixmap(pm)
        icon.setFixedSize(64, 64)
        name = QLabel(APP)
        name.setObjectName("name")
        ver = QLabel(f"v{__version__}")
        ver.setObjectName("muted")
        self.steps = Steps(t("s_remove") if self.uninstall else t("s_install"))
        tag = QLabel(t("tagline"))
        tag.setObjectName("muted")
        tag.setWordWrap(True)
        v.addWidget(icon)
        v.addSpacing(10)
        v.addWidget(name)
        v.addWidget(ver)
        v.addSpacing(30)
        v.addWidget(self.steps)
        v.addStretch(1)
        v.addWidget(tag)
        return side

    def _main(self) -> QWidget:
        main = QWidget()
        v = QVBoxLayout(main)
        v.setContentsMargins(44, 16, 34, 32)
        bar = QHBoxLayout()
        bar.addStretch(1)
        mini, close = QPushButton("–"), QPushButton("✕")
        for b in (mini, close):
            b.setObjectName("x")
            b.setFixedSize(34, 30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bar.addWidget(b)
        mini.clicked.connect(self.showMinimized)
        close.clicked.connect(self.close)
        v.addLayout(bar)
        self.stack = FadeStack()
        v.addWidget(self.stack, 1)
        self._build_pages()
        return main

    def _build_pages(self):
        w, v, h, s = make_page()
        h.setText(t("w_title"))
        s.setText(t("w_text"))
        h.setStyleSheet("font-size:30px")
        self.b_custom, self.b_install = AButton(t("customize"), "ghost"), AButton(t("install"))
        v.addStretch(1)
        v.addLayout(button_row(self.b_install, left=self.b_custom))
        self.stack.addWidget(w)

        w, v, h, s = make_page()
        h.setText(t("o_title"))
        s.setText(t("o_text"))
        v.addSpacing(8)
        cap = QLabel(t("folder"))
        cap.setObjectName("muted")
        v.addWidget(cap)
        path_row = QHBoxLayout()
        self.path = QLineEdit(str(self.target))
        self.b_browse = AButton(t("browse"), "ghost")
        path_row.addWidget(self.path, 1)
        path_row.addWidget(self.b_browse)
        v.addLayout(path_row)
        self.need = QLabel()
        self.need.setObjectName("muted")
        v.addWidget(self.need)
        v.addSpacing(6)
        self.sw_desk, self.sw_menu = Switch(True), Switch(True)
        v.addWidget(self._row(t("desk"), self.sw_desk))
        v.addWidget(self._row(t("menu"), self.sw_menu))
        v.addStretch(1)
        self.b_back, self.b_go = AButton(t("back"), "ghost"), AButton(t("install"))
        v.addLayout(button_row(self.b_go, left=self.b_back))
        self.stack.addWidget(w)

        w, v, h, s = make_page()
        self.p_title, self.p_text = h, s
        v.addStretch(1)
        self.bar = Bar()
        v.addWidget(self.bar)
        meta = QHBoxLayout()
        self.status, self.percent = QLabel(), QLabel("0%")
        self.status.setObjectName("muted")
        self.percent.setObjectName("muted")
        meta.addWidget(self.status)
        meta.addStretch(1)
        meta.addWidget(self.percent)
        v.addLayout(meta)
        v.addStretch(1)
        self.stack.addWidget(w)

        w, v, h, s = make_page()
        self.d_title, self.d_text = h, s
        self.check = Check()
        v.insertWidget(0, self.check)
        self.launch_row = self._row(t("launch"), Switch(True))
        self.sw_launch = self.launch_row.findChild(Switch)
        v.addSpacing(8)
        v.addWidget(self.launch_row)
        v.addStretch(1)
        self.b_finish = AButton(t("finish"))
        v.addLayout(button_row(self.b_finish))
        self.stack.addWidget(w)

        w, v, h, s = make_page()
        h.setText(t("e_title"))
        s.setObjectName("err")
        self.err = s
        v.addStretch(1)
        self.b_close, self.b_retry = AButton(t("close"), "ghost"), AButton(t("retry"))
        v.addLayout(button_row(self.b_retry, left=self.b_close))
        self.stack.addWidget(w)

        w, v, h, s = make_page()
        h.setText(t("u_title"))
        s.setText(t("u_text"))
        h.setStyleSheet("font-size:30px")
        v.addStretch(1)
        self.b_cancel, self.b_remove = AButton(t("cancel"), "ghost"), AButton(t("uninstall"))
        v.addLayout(button_row(self.b_remove, left=self.b_cancel))
        self.stack.addWidget(w)

        self.b_custom.clicked.connect(lambda: self.goto(1, 1))
        self.b_back.clicked.connect(lambda: self.goto(0, 0))
        self.b_browse.clicked.connect(self.browse)
        self.b_install.clicked.connect(self.begin_install)
        self.b_go.clicked.connect(self.begin_install)
        self.b_retry.clicked.connect(self.begin_install if not self.uninstall else self.begin_uninstall)
        self.b_close.clicked.connect(self.close)
        self.b_finish.clicked.connect(self.finish)
        self.b_cancel.clicked.connect(self.close)
        self.b_remove.clicked.connect(self.begin_uninstall)
        self.need.setText(t("need", human_size(self._payload_size())))

    def _row(self, text: str, switch: Switch) -> QFrame:
        f = QFrame()
        f.setObjectName("row")
        lay = QHBoxLayout(f)
        lay.setContentsMargins(16, 10, 14, 10)
        lay.addWidget(QLabel(text))
        lay.addStretch(1)
        lay.addWidget(switch)
        return f

    def _payload_size(self) -> int:
        try:
            with zipfile.ZipFile(payload_path()) as z:
                return sum(i.file_size for i in z.infolist())
        except (OSError, zipfile.BadZipFile):
            return 0

    def _start_page(self):
        if self.uninstall:
            self.stack.setCurrentIndex(5)
        else:
            self.stack.setCurrentIndex(0)

    def goto(self, page: int, step: int):
        self.stack.go(page)
        self.steps.go(step)

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, t("pick"), str(Path(self.path.text()).parent))
        if d:
            p = Path(d)
            self.path.setText(str(p if p.name.lower() == APP.lower() else p / APP))

    def _run(self, task, running_title: str, step: int):
        self.busy = True
        self.task = task
        self.p_title.setText(running_title)
        self.p_text.setText("")
        self.status.setText("")
        self.percent.setText("0%")
        self.bar.v = 0.0
        self.bar._t.jump(0)
        task.progress.connect(self.on_progress)
        task.done.connect(self.on_done)
        task.failed.connect(self.on_failed)
        self.goto(2, step)
        task.start()

    def begin_install(self):
        text = self.path.text().strip()
        if not text:
            return
        self.target = Path(text)
        self._run(InstallTask(self.target, self.sw_desk.on, self.sw_menu.on), t("p_title"), 2)

    def begin_uninstall(self):
        self._run(UninstallTask(self.target), t("u_run"), 1)

    def on_progress(self, frac: float, text: str):
        self.bar.set_value(frac)
        self.status.setText(text)
        self.percent.setText(f"{int(frac * 100)}%")

    def on_done(self):
        self.busy = False
        self.d_title.setText(t("d_title"))
        self.d_text.setText(t("ud_text") if self.uninstall else t("d_text"))
        self.launch_row.setVisible(not self.uninstall)
        self.goto(3, 2 if self.uninstall else 3)
        self.check.start()

    def on_failed(self, message: str):
        self.busy = False
        self.err.setText(message)
        self.stack.go(4)

    def finish(self):
        if self.uninstall:
            detached(["cmd", "/c", f'ping 127.0.0.1 -n 3 >nul & rmdir /s /q "{self.target}"'])
        elif self.sw_launch.on:
            exe = self.target / EXE
            if exe.exists():
                detached([str(exe)], cwd=str(self.target))
        self.close()

    def closeEvent(self, e):
        if self.busy:
            e.ignore()
        else:
            super().closeEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and (e.position().y() < 64 or e.position().x() < self.SIDE):
            handle = self.windowHandle()
            if handle:
                handle.startSystemMove()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 20, 20)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor("#0b0b0d"))
        glow = QRadialGradient(self.W - 60, 0, 420)
        glow.setColorAt(0, QColor(255, 255, 255, 16))
        glow.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), glow)
        g = QLinearGradient(0, 0, 0, self.H)
        g.setColorAt(0, QColor("#18181b"))
        g.setColorAt(1, QColor("#0f0f11"))
        p.fillRect(QRectF(0, 0, self.SIDE, self.H), g)
        p.fillRect(QRectF(self.SIDE, 0, 1, self.H), QColor(255, 255, 255, 16))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 36), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


def main() -> int:
    uninstall = "--uninstall" in sys.argv or (FROZEN and Path(sys.executable).name.lower() == UNINSTALLER.lower())
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS + EXTRA_QSS)
    app.setWindowIcon(QIcon(str(BASE / "assets" / "icon.png")))
    if uninstall:
        target = Path(sys.executable).parent if FROZEN else Path(sys.argv[sys.argv.index("--dir") + 1])
    else:
        target = default_dir()
    win = Window(uninstall, target)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
