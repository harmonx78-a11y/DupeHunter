from __future__ import annotations

import os
import sys
import threading
import time
from functools import partial
from pathlib import Path

from PySide6.QtCore import (QLocale, QObject, QRectF, QRunnable, QSettings, QSize, Qt, QThread, QThreadPool, QTimer,
                            Signal)
from PySide6.QtGui import (QColor, QIcon, QFont, QFontMetrics, QImage, QImageReader, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)
from send2trash import send2trash

from . import core, i18n, osutil, report
from .i18n import count, human_size, plural, tr
from .widgets import (ACCENT, AF, DANGER, MUTED, OK, QSS, WARN, AButton, Aurora, CountLabel, FadeStack,
                      ProgressRing, Segmented, Switch, Toast, Tween, fade_in, mixc)

TW, TH, COLS, PAGE = 176, 118, 4, 20


class ScanWorker(QThread):
    progress = Signal(str, int, int)
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, roots, mode, sens, opts=None):
        super().__init__()
        self.roots, self.mode, self.sens, self.opts = roots, mode, sens, opts
        self.cancel = threading.Event()
        self._last = 0.0

    def _p(self, stage, d, t):
        now = time.monotonic()
        if now - self._last > 0.05 or (t and d >= t):
            self._last = now
            self.progress.emit(stage, d, t)

    def run(self):
        try:
            self.done.emit(core.scan(self.roots, self.mode, self.sens, self._p, self.cancel, opts=self.opts))
        except core.Cancelled:
            pass
        except Exception as e:
            self.failed.emit(str(e))


class DeleteWorker(QThread):
    done = Signal(list, list)

    def __init__(self, paths):
        super().__init__()
        self.paths = paths

    def run(self):
        ok, bad = [], []
        for p in self.paths:
            try:
                send2trash(p)
                ok.append(p)
            except Exception:
                bad.append(p)
        try:
            log = Path.home() / ".dupehunter" / "deleted.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                f.writelines(f"{stamp}\t{p}\n" for p in ok)
        except OSError:
            pass
        self.done.emit(ok, bad)


class _ThumbTask(QRunnable):
    def __init__(self, loader, path):
        super().__init__()
        self.loader, self.path = loader, path

    def run(self):
        r = QImageReader(self.path)
        r.setAutoTransform(True)
        sz = r.size()
        if sz.isValid() and sz.width() > 0:
            sz.scale(TW * 2, TH * 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            r.setScaledSize(sz)
        self.loader.ready.emit(self.path, r.read())


class ThumbLoader(QObject):
    ready = Signal(str, QImage)

    def __init__(self):
        super().__init__()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(4)
        self.cbs: dict = {}
        self.ready.connect(self._on)

    def request(self, path, cb):
        self.cbs.setdefault(path, []).append(cb)
        self.pool.start(_ThumbTask(self, path))

    def _on(self, path, img):
        for cb in self.cbs.pop(path, []):
            try:
                cb(img)
            except RuntimeError:
                pass


THUMBS = ThumbLoader()


def rounded_cover(img: QImage, w: int, h: int, radius=10) -> QPixmap:
    s = 2
    img = img.scaled(w * s, h * s, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    img = img.copy((img.width() - w * s) // 2, (img.height() - h * s) // 2, w * s, h * s)
    pm = QPixmap(w * s, h * s)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w * s, h * s), radius * s, radius * s)
    p.setClipPath(path)
    p.drawImage(0, 0, img)
    p.end()
    pm.setDevicePixelRatio(s)
    return pm


class FileTile(QFrame):
    clicked = Signal()

    def __init__(self, item: core.Item, marked: bool):
        super().__init__()
        self.item, self.marked, self.mix, self.warn, self._dbl = item, marked, 1.0 if marked else 0.0, 0.0, False
        self.setFixedWidth(TW + 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(6)
        ext = os.path.splitext(item.path)[1].lstrip(".").upper()[:5]
        self.thumb = QLabel(ext)
        self.thumb.setFixedSize(TW, TH)
        self.thumb.setAlignment(AF.AlignCenter)
        self.thumb.setStyleSheet(f"background:rgba(0,0,0,0.28);border-radius:10px;color:{MUTED};font-size:22px;font-weight:700")
        self._pm = None
        self.name = QLabel()
        nf = QFont(self.font())
        nf.setPixelSize(13)
        nf.setBold(True)
        self.name.setFont(nf)
        self.name.setText(QFontMetrics(nf).elidedText(os.path.basename(item.path), Qt.TextElideMode.ElideMiddle, TW))
        self.meta = QLabel()
        self.meta.setObjectName("muted")
        mf = QFont(self.font())
        mf.setPixelSize(12)
        self.meta.setFont(mf)
        self.chip = QLabel()
        cf = QFont(self.font())
        cf.setPixelSize(11)
        cf.setBold(True)
        cf.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        self.chip.setFont(cf)
        lay.addWidget(self.thumb)
        lay.addWidget(self.name)
        lay.addWidget(self.meta)
        lay.addWidget(self.chip, 0, AF.AlignLeft)
        self.setToolTip(item.path)
        self._mt = Tween(self, self.mix, self._sm, 260)
        self._wt = Tween(self, 0, self._sw, 150)
        self._sm(self.mix)
        self.retranslate()
        if os.path.splitext(item.path)[1].lower() in core.IMG_EXT:
            THUMBS.request(item.path, self._set_img)

    def _set_img(self, img: QImage):
        if not img.isNull():
            self.thumb.setText("")
            self._pm = rounded_cover(img, TW, TH)
            self._dim()

    def _dim(self):

        if self._pm is None:
            return
        pm = QPixmap(self._pm.size())
        pm.fill(Qt.GlobalColor.transparent)
        pm.setDevicePixelRatio(self._pm.devicePixelRatio())
        q = QPainter(pm)
        q.setOpacity(1 - 0.55 * self.mix)
        q.drawPixmap(0, 0, self._pm)
        q.end()
        self.thumb.setPixmap(pm)

    def _sm(self, v):
        self.mix = v
        self._dim()
        self.update()

    def _sw(self, v):
        self.warn = v
        self.update()

    def retranslate(self):
        it = self.item
        date = time.strftime("%Y-%m-%d", time.localtime(it.mtime))
        dims = f"{it.w}×{it.h} · " if it.w else ""
        self.meta.setText(f"{dims}{human_size(it.size)}\n{date}")
        self._chip()
        self.setToolTip(f"{it.path}\n{tr('open')}")

    def _chip(self):
        col, txt = (DANGER, tr("delete")) if self.marked else (OK, tr("keep"))
        c = QColor(col)
        self.chip.setText(txt)
        self.chip.setStyleSheet(
            f"color:{col};background:rgba({c.red()},{c.green()},{c.blue()},0.14);border-radius:7px;padding:3px 9px")

    def set_marked(self, m: bool):
        self.marked = m
        self._mt.to(1.0 if m else 0.0)
        self._chip()

    def deny(self):
        self._wt.to(1)
        t = QTimer(self)
        t.setSingleShot(True)
        t.timeout.connect(lambda: self._wt.to(0))
        t.start(220)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        bg = mixc(QColor(255, 255, 255, 12), QColor(255, 255, 255, 34), self.mix)
        bd = mixc(QColor(255, 255, 255, 26), QColor(255, 255, 255, 190), self.mix)
        bd = mixc(bd, QColor(255, 255, 255, 255), self.warn)
        p.setBrush(bg)
        p.setPen(QPen(bd, 1.5))
        p.drawRoundedRect(r, 14, 14)

    def mouseReleaseEvent(self, e):
        if self._dbl:
            self._dbl = False
        elif e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def mouseDoubleClickEvent(self, e):
        self._dbl = True
        osutil.open_path(self.item.path)

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        actions = {
            menu.addAction(tr("m_open")): lambda: osutil.open_path(self.item.path),
            menu.addAction(tr("m_show")): lambda: osutil.reveal(self.item.path),
            menu.addAction(tr("m_copy")): lambda: QApplication.clipboard().setText(self.item.path),
        }
        chosen = menu.exec(e.globalPos())
        if chosen in actions:
            actions[chosen]()


class GroupCard(QFrame):
    def __init__(self, num: int, group: core.Group, page: "ResultsPage"):
        super().__init__()
        self.setObjectName("card")
        self.num, self.group, self.page = num, group, page
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 18)
        v.setSpacing(12)
        head = QHBoxLayout()
        self.title = QLabel()
        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        self.title.setFont(f)
        self.info = QLabel()
        self.info.setObjectName("muted")
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.info)
        v.addLayout(head)
        host = QWidget()
        self.grid = QGridLayout(host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self.grid.setAlignment(AF.AlignLeft | AF.AlignTop)
        v.addWidget(host)
        self.build()

    def build(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, it in enumerate(self.group.items):
            t = FileTile(it, it.path in self.page.marked)
            t.clicked.connect(partial(self.page.toggle, self, t))
            self.grid.addWidget(t, i // COLS, i % COLS)
        self.retranslate()

    def tiles(self):
        return [self.grid.itemAt(i).widget() for i in range(self.grid.count())]

    def sync(self):
        for t in self.tiles():
            m = t.item.path in self.page.marked
            if m != t.marked:
                t.set_marked(m)

    def retranslate(self):
        n = len(self.group.items)
        self.title.setText(tr("group", self.num))
        self.info.setText(tr("ginfo", n, plural(n, "w_file"), human_size(self.group.wasted)))
        for t in self.tiles():
            t.retranslate()

    def collapse(self):
        h = self.height()
        self.setMaximumHeight(h)
        eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(eff)
        self._ct = Tween(self, h, lambda v: (self.setMaximumHeight(int(v)), eff.setOpacity(v / max(h, 1))), 380)
        self._ct.finished.connect(self._gone)
        self._ct.to(4)

    def _gone(self):
        self.setGraphicsEffect(None)
        self.hide()
        self.deleteLater()


class ResultsPage(QWidget):
    new_scan = Signal()

    def __init__(self, toast: Toast):
        super().__init__()
        self.toast = toast
        self.groups: list[core.Group] = []
        self.pending: list[core.Group] = []
        self.cards: list[GroupCard] = []
        self.marked: set[str] = set()
        self.size_of: dict[str, int] = {}
        self.counter = 0
        self._dw = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(14)
        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("h2")
        self.sub = QLabel()
        self.sub.setObjectName("sub")
        col.addWidget(self.title)
        col.addWidget(self.sub)
        head.addLayout(col)
        head.addStretch(1)
        self.btn_export = AButton(kind="ghost")
        self.btn_export.clicked.connect(self.export_csv)
        self.btn_new = AButton(kind="ghost")
        self.btn_new.clicked.connect(self.new_scan)
        head.addWidget(self.btn_export, 0, AF.AlignTop)
        head.addWidget(self.btn_new, 0, AF.AlignTop)
        v.addLayout(head)

        self.body = QStackedWidget()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.viewport().setAutoFillBackground(False)
        host = QWidget()
        self.vl = QVBoxLayout(host)
        self.vl.setContentsMargins(0, 0, 8, 0)
        self.vl.setSpacing(14)
        self.more = AButton(kind="ghost")
        self.more.clicked.connect(self._more)
        self.vl.addWidget(self.more, 0, AF.AlignHCenter)
        self.vl.addStretch(1)
        self.scroll.setWidget(host)
        host.setAutoFillBackground(False)
        self.scroll.viewport().setAutoFillBackground(False)
        self.empty = QWidget()
        ev = QVBoxLayout(self.empty)
        ev.addStretch(1)
        self.e1, self.e2 = QLabel(), QLabel()
        self.e1.setObjectName("h2")
        self.e2.setObjectName("sub")
        for w in (self.e1, self.e2):
            w.setAlignment(AF.AlignCenter)
            ev.addWidget(w)
        ev.addStretch(2)
        self.body.addWidget(self.scroll)
        self.body.addWidget(self.empty)
        v.addWidget(self.body, 1)

        bar = QFrame()
        bar.setObjectName("card")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(18, 10, 12, 10)
        self.lbl_sel = QLabel()
        self.lbl_sel.setObjectName("muted")
        self.n_files = CountLabel(lambda n: count(n, "w_file"))
        self.n_size = CountLabel(human_size)
        for w in (self.n_files, self.n_size):
            f = QFont(w.font())
            f.setPixelSize(16)
            f.setBold(True)
            w.setFont(f)
        self.btn_auto, self.btn_none = AButton(kind="ghost"), AButton(kind="ghost")
        self.btn_del = AButton(kind="danger")
        self.btn_auto.clicked.connect(self.auto_select)
        self.btn_none.clicked.connect(self.clear_selection)
        self.btn_del.clicked.connect(self.request_delete)
        bl.addWidget(self.lbl_sel)
        bl.addSpacing(8)
        bl.addWidget(self.n_files)
        bl.addWidget(QLabel("·"))
        bl.addWidget(self.n_size)
        bl.addStretch(1)
        bl.addWidget(self.btn_auto)
        bl.addWidget(self.btn_none)
        bl.addWidget(self.btn_del)
        v.addWidget(bar)
        self.retranslate()


    def load(self, groups: list[core.Group]):
        for c in self.cards:
            c.deleteLater()
        self.cards, self.groups, self.pending, self.counter = [], groups, list(groups), 0
        self.size_of = {it.path: it.size for g in groups for it in g.items}
        self.marked = {it.path for g in groups for it in g.items[1:]}
        self.body.setCurrentIndex(0 if groups else 1)
        self._header()
        self._more()
        self.update_summary(animate=False)
        self.scroll.verticalScrollBar().setValue(0)

    def _more(self):
        chunk, self.pending = self.pending[:PAGE], self.pending[PAGE:]
        for i, g in enumerate(chunk):
            self.counter += 1
            c = GroupCard(self.counter, g, self)
            self.vl.insertWidget(self.vl.count() - 2, c)
            self.cards.append(c)
            fade_in(c, i * 70)
        self.more.setVisible(bool(self.pending))
        self.more.setText(tr("more", len(self.pending)))

    def _header(self):
        n = len(self.groups)
        self.title.setText(tr("found", n, plural(n, "w_group")))
        self.sub.setText(tr("reclaim", human_size(sum(g.wasted for g in self.groups))))

    def update_summary(self, animate=True):
        self.n_files.set_value(len(self.marked), animate)
        self.n_size.set_value(sum(self.size_of[p] for p in self.marked), animate)
        self.btn_del.setEnabled(bool(self.marked))


    def toggle(self, card: GroupCard, tile: FileTile):
        p, g = tile.item.path, card.group
        if p in self.marked:
            self.marked.discard(p)
            tile.set_marked(False)
        else:
            if sum(it.path in self.marked for it in g.items) >= len(g.items) - 1:
                tile.deny()
                self.toast.show_msg(tr("cannot"), 1800)
                return
            self.marked.add(p)
            tile.set_marked(True)
        self.update_summary()

    def auto_select(self):
        self.marked = {it.path for g in self.groups for it in g.items[1:]}
        self._sync()

    def clear_selection(self):
        self.marked.clear()
        self._sync()

    def _sync(self):
        for c in self.cards:
            c.sync()
        self.update_summary()


    def request_delete(self):
        if not self.marked:
            return
        n, size = len(self.marked), sum(self.size_of[p] for p in self.marked)
        box = QMessageBox(self.window())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("ctitle"))
        box.setText(tr("ctext", count(n, "w_file"), human_size(size)))
        yes = box.addButton(tr("trash"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            return
        self.btn_del.setEnabled(False)
        self._dw = DeleteWorker(sorted(self.marked))
        self._dw.done.connect(self._deleted)
        self._dw.start()

    def _deleted(self, ok: list, bad: list):
        gone = set(ok)
        freed = sum(self.size_of.get(p, 0) for p in gone)
        for g in self.groups:
            g.items = [it for it in g.items if it.path not in gone]
        self.marked -= gone
        self.groups = [g for g in self.groups if len(g.items) >= 2]
        self.pending = [g for g in self.pending if len(g.items) >= 2]
        alive = []
        for c in self.cards:
            if len(c.group.items) < 2:
                c.collapse()
            else:
                c.build()
                alive.append(c)
        self.cards = alive
        self._header()
        self.more.setVisible(bool(self.pending))
        self.update_summary()
        msg = tr("done", count(len(ok), "w_file"), human_size(freed))
        if bad:
            msg += "\n" + tr("failed", len(bad))
        self.toast.show_msg(msg, 3600)
        if not self.groups:
            QTimer.singleShot(450, lambda: self.body.setCurrentIndex(1))
        elif not self.cards and self.pending:
            self._more()

    def export_csv(self):
        if not self.groups:
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window(), tr("export"), str(Path.home() / "dupehunter-report.csv"), "CSV (*.csv)")
        if not path:
            return
        try:
            report.write_csv(path, self.groups, self.marked)
            self.toast.show_msg(tr("exported"), 2400)
        except OSError:
            self.toast.show_msg(tr("export_fail"), 3000)

    def retranslate(self):
        self.btn_export.setText(tr("export"))
        self.btn_new.setText(tr("new"))
        self.lbl_sel.setText(tr("selected"))
        self.btn_auto.setText(tr("auto"))
        self.btn_none.setText(tr("none"))
        self.btn_del.setText(tr("trash"))
        self.e1.setText(tr("empty"))
        self.e2.setText(tr("empty_s"))
        self.more.setText(tr("more", len(self.pending)))
        self._header()
        self.n_files.refresh()
        self.n_size.refresh()
        for c in self.cards:
            c.retranslate()


class DropZone(QFrame):
    def __init__(self):
        super().__init__()
        self.glow = 0.0
        self._g = Tween(self, 0, self._sg, 220)

    def _sg(self, v):
        self.glow = v
        self.update()

    def set_glow(self, on):
        self._g.to(1 if on else 0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(mixc(QColor(255, 255, 255, 10), QColor(255, 255, 255, 28), self.glow))
        pen = QPen(mixc(QColor(255, 255, 255, 46), QColor(ACCENT), self.glow), 1.6)
        pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(r, 20, 20)


class HomePage(QWidget):
    start = Signal(list, str, int, object)

    SIZES = (0, 100 * 1024, 1024 ** 2, 10 * 1024 ** 2)

    def __init__(self, settings: QSettings):
        super().__init__()
        self.settings, self.folders, self.mode = settings, [], 0
        self.skips: list[str] = [p for p in str(settings.value("skips", "")).split("|") if p]
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none}")
        scroll.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setAutoFillBackground(False)
        scroll.setWidget(inner)
        scroll.viewport().setAutoFillBackground(False)
        inner.setAutoFillBackground(False)
        shell.addWidget(scroll)
        outer = QVBoxLayout(inner)
        outer.addStretch(1)
        mid = QHBoxLayout()
        outer.addLayout(mid)
        outer.addStretch(1)
        col = QWidget()
        col.setMaximumWidth(780)
        v = QVBoxLayout(col)
        v.setSpacing(16)
        mid.addStretch(1)
        mid.addWidget(col, 100)
        mid.addStretch(1)

        h1 = QLabel('Dupe<span style="color:%s">Hunter</span>' % ACCENT)
        h1.setObjectName("h1")
        h1.setAlignment(AF.AlignCenter)
        self.tag = QLabel()
        self.tag.setObjectName("sub")
        self.tag.setAlignment(AF.AlignCenter)
        v.addWidget(h1)
        v.addWidget(self.tag)
        v.addSpacing(10)

        self.zone = DropZone()
        zl = QVBoxLayout(self.zone)
        zl.setContentsMargins(20, 22, 20, 20)
        zl.setSpacing(10)
        self.hint = QLabel()
        self.hint.setObjectName("sub")
        self.hint.setAlignment(AF.AlignCenter)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        self.btn_add = AButton(kind="ghost")
        self.btn_add.clicked.connect(self.pick)
        zl.addWidget(self.hint)
        zl.addLayout(self.rows)
        zl.addWidget(self.btn_add, 0, AF.AlignHCenter)
        v.addWidget(self.zone)

        self.seg_mode = Segmented(["", ""])
        self.seg_mode.changed.connect(self._mode)
        self.mode_desc = QLabel()
        self.mode_desc.setObjectName("muted")
        self.mode_desc.setAlignment(AF.AlignCenter)
        v.addWidget(self.seg_mode)
        v.addWidget(self.mode_desc)

        srow = QHBoxLayout()
        self.sens_lbl = QLabel()
        self.sens_lbl.setObjectName("muted")
        self.seg_sens = Segmented(["", "", ""])
        self.seg_sens.set_index(1, False)
        srow.addStretch(1)
        srow.addWidget(self.sens_lbl)
        srow.addSpacing(10)
        srow.addWidget(self.seg_sens)
        srow.addStretch(1)
        self.sens_box = QWidget()
        self.sens_box.setLayout(srow)
        self.seg_sens.setEnabled(False)
        self.seg_sens.op = 0.35
        v.addWidget(self.sens_box)

        self.btn_opts = AButton(kind="ghost")
        self.btn_opts.setMinimumHeight(38)
        self.btn_opts.clicked.connect(self._toggle_opts)
        v.addWidget(self.btn_opts, 0, AF.AlignHCenter)

        self.opts_box = QFrame()
        self.opts_box.setObjectName("card")
        ol = QVBoxLayout(self.opts_box)
        ol.setContentsMargins(18, 16, 18, 16)
        ol.setSpacing(12)
        self.size_lbl = QLabel()
        self.size_lbl.setObjectName("muted")
        self.seg_size = Segmented(["", "", "", ""])
        self.seg_size.set_index(min(3, int(settings.value("min_size", 0))), False)
        ol.addWidget(self.size_lbl)
        ol.addWidget(self.seg_size)
        self.skip_lbl = QLabel()
        self.skip_lbl.setObjectName("muted")
        ol.addWidget(self.skip_lbl)
        self.skip_rows = QVBoxLayout()
        self.skip_rows.setSpacing(6)
        ol.addLayout(self.skip_rows)
        skip_line = QHBoxLayout()
        self.skip_edit = QLineEdit()
        self.skip_edit.returnPressed.connect(self._add_pattern)
        self.btn_skip = AButton(kind="ghost")
        self.btn_skip.setMinimumHeight(40)
        self.btn_skip.clicked.connect(self._skip_folder)
        skip_line.addWidget(self.skip_edit, 1)
        skip_line.addWidget(self.btn_skip)
        ol.addLayout(skip_line)
        prefer_row = QHBoxLayout()
        self.prefer_lbl = QLabel()
        self.sw_prefer = Switch(str(settings.value("prefer", "0")) == "1")
        prefer_row.addWidget(self.prefer_lbl)
        prefer_row.addStretch(1)
        prefer_row.addWidget(self.sw_prefer)
        ol.addLayout(prefer_row)
        self.opts_box.setVisible(False)
        v.addWidget(self.opts_box)

        self.btn_start = AButton(kind="primary")
        self.btn_start.setMinimumHeight(54)
        self.btn_start.clicked.connect(self._go)
        v.addSpacing(6)
        v.addWidget(self.btn_start)
        for p in str(settings.value("folders", "")).split("|"):
            if p and os.path.isdir(p):
                self.folders.append(p)
        self._rebuild()
        self._rebuild_skips()
        self.retranslate()

    def options(self) -> core.Options:
        return core.Options(min_size=self.SIZES[self.seg_size.idx], exclude=list(self.skips),
                            prefer_first=self.sw_prefer.on)

    def _go(self):
        self.settings.setValue("min_size", self.seg_size.idx)
        self.settings.setValue("prefer", "1" if self.sw_prefer.on else "0")
        self.start.emit(self.folders, ("exact", "similar")[self.mode], self.seg_sens.idx, self.options())

    def _toggle_opts(self):
        show = not self.opts_box.isVisible()
        self.opts_box.setVisible(show)
        if show:
            fade_in(self.opts_box, 0, 300)
        self.btn_opts.setText(tr("opts") + ("  ▴" if show else "  ▾"))

    def _mode(self, i):
        self.mode = i
        self.seg_sens.setEnabled(i == 1)
        self.mode_desc.setText(tr("mode_similar_d" if i else "mode_exact_d"))

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, tr("pick"), self.folders[-1] if self.folders else str(Path.home()))
        if d:
            self.add_folders([d])

    def add_folders(self, paths):
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p) and p not in self.folders:
                self.folders.append(p)
        self._rebuild()

    def remove(self, p):
        self.folders.remove(p)
        self._rebuild()

    def _skip_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("pick"), self.folders[-1] if self.folders else str(Path.home()))
        if d:
            self._add_skip(os.path.normpath(d))

    def _add_pattern(self):
        text = self.skip_edit.text().strip()
        self.skip_edit.clear()
        if text:
            self._add_skip(text)

    def _add_skip(self, value: str):
        if value not in self.skips:
            self.skips.append(value)
            self._rebuild_skips()

    def _remove_skip(self, value: str):
        self.skips.remove(value)
        self._rebuild_skips()

    def _fill_rows(self, layout: QVBoxLayout, values: list[str], on_remove, elide: int):
        while layout.count():
            w = layout.takeAt(0).widget()
            if w:
                w.deleteLater()
        for p in values:
            row = QFrame()
            row.setObjectName("card")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 6, 6, 6)
            lbl = QLabel(QFontMetrics(self.font()).elidedText(p, Qt.TextElideMode.ElideMiddle, elide))
            lbl.setToolTip(p)
            x = AButton("✕", "ghost")
            x.setFixedSize(36, 36)
            x.setMinimumHeight(36)
            x.clicked.connect(partial(on_remove, p))
            rl.addWidget(lbl, 1)
            rl.addWidget(x)
            layout.addWidget(row)
            fade_in(row, 0, 260)

    def _rebuild(self):
        self._fill_rows(self.rows, self.folders, self.remove, 560)
        self.hint.setVisible(not self.folders)
        self.btn_start.setEnabled(bool(self.folders))
        self.settings.setValue("folders", "|".join(self.folders))

    def _rebuild_skips(self):
        self._fill_rows(self.skip_rows, self.skips, self._remove_skip, 520)
        self.settings.setValue("skips", "|".join(self.skips))

    def retranslate(self):
        self.tag.setText(tr("tag"))
        self.hint.setText(tr("drop"))
        self.btn_add.setText("+  " + tr("add"))
        self.seg_mode.set_labels([tr("mode_exact"), tr("mode_similar")])
        self.seg_mode.set_index(self.mode, False)
        self.mode_desc.setText(tr("mode_similar_d" if self.mode else "mode_exact_d"))
        self.sens_lbl.setText(tr("sens"))
        self.seg_sens.set_labels([tr("sens0"), tr("sens1"), tr("sens2")])
        self.btn_start.setText(tr("start"))
        self.btn_opts.setText(tr("opts") + ("  ▴" if self.opts_box.isVisible() else "  ▾"))
        self.size_lbl.setText(tr("min_size"))
        self.seg_size.set_labels([tr("size0"), tr("size1"), tr("size2"), tr("size3")])
        self.skip_lbl.setText(tr("skip"))
        self.skip_edit.setPlaceholderText(tr("skip_ph"))
        self.btn_skip.setText("+  " + tr("skip_add"))
        self.prefer_lbl.setText(tr("prefer"))


class ScanPage(QWidget):
    cancel = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.addStretch(1)
        self.ring = ProgressRing()
        self.stage = QLabel()
        self.stage.setObjectName("h2")
        self.counter = QLabel()
        self.counter.setObjectName("sub")
        self.btn = AButton(kind="ghost")
        self.btn.clicked.connect(self.cancel)
        for w in (self.stage, self.counter):
            w.setAlignment(AF.AlignCenter)
        v.addWidget(self.ring, 0, AF.AlignHCenter)
        v.addSpacing(10)
        v.addWidget(self.stage)
        v.addWidget(self.counter)
        v.addSpacing(14)
        v.addWidget(self.btn, 0, AF.AlignHCenter)
        v.addStretch(2)
        self._stage = "collect"
        self.retranslate()

    def reset(self):
        self._stage = "collect"
        self.ring.set_progress(None)
        self.counter.setText("")
        self.retranslate()

    def update_progress(self, stage, d, t):
        self._stage = stage
        self.stage.setText(tr("st_" + stage))
        self.ring.set_progress(d / t if t else None)
        self.counter.setText(f"{d:,} / {t:,}".replace(",", " ") if t else (f"{d:,}".replace(",", " ") if d else ""))

    def retranslate(self):
        self.stage.setText(tr("st_" + self._stage))
        self.btn.setText(tr("cancel"))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("HarmonX", "DupeHunter")
        default = "ru" if QLocale.system().name().startswith("ru") else "en"
        i18n.set_lang(str(self.settings.value("lang", default)))
        self.setWindowTitle("DupeHunter")
        self.resize(1160, 780)
        self.setMinimumSize(1000, 660)
        self.setAcceptDrops(True)
        self.worker: ScanWorker | None = None
        self._old: list[QThread] = []

        self.root = Aurora()
        self.setCentralWidget(self.root)
        lay = QVBoxLayout(self.root)
        lay.setContentsMargins(30, 18, 30, 22)
        top = QHBoxLayout()
        logo = QLabel('Dupe<span style="color:%s">Hunter</span>' % ACCENT)
        logo.setObjectName("logo")
        self.lang = Segmented(["RU", "EN"])
        self.lang.setFixedWidth(120)
        self.lang.set_index(0 if i18n.lang() == "ru" else 1, False)
        self.lang.changed.connect(self._lang)
        top.addWidget(logo)
        top.addStretch(1)
        top.addWidget(self.lang)
        lay.addLayout(top)

        self.toast = Toast(self.root)
        self.stack = FadeStack()
        self.home, self.scan, self.results = HomePage(self.settings), ScanPage(), ResultsPage(self.toast)
        for p in (self.home, self.scan, self.results):
            self.stack.addWidget(p)
        lay.addWidget(self.stack, 1)
        self.home.start.connect(self.start_scan)
        self.scan.cancel.connect(self.cancel_scan)
        self.results.new_scan.connect(lambda: self.goto(0))

    def goto(self, i):
        self.root.set_running(i != 2)
        self.stack.go(i)

    def _lang(self, i):
        i18n.set_lang(("ru", "en")[i])
        self.settings.setValue("lang", i18n.lang())
        for p in (self.home, self.scan, self.results):
            p.retranslate()


    def start_scan(self, roots, mode, sens, opts):
        w = ScanWorker(list(roots), mode, sens, opts)
        self.worker = w
        w.progress.connect(lambda s, d, t, w=w: w is self.worker and self.scan.update_progress(s, d, t))
        w.done.connect(lambda g, w=w: w is self.worker and self._scan_done(g))
        w.failed.connect(lambda m, w=w: w is self.worker and self._scan_failed(m))
        self.scan.reset()
        self.goto(1)
        w.start()

    def cancel_scan(self):
        if self.worker:
            self.worker.cancel.set()
            self._old.append(self.worker)
            self.worker = None
        self.goto(0)

    def _scan_done(self, groups):
        self.worker = None
        self.results.load(groups)
        self.goto(2)

    def _scan_failed(self, msg):
        self.worker = None
        self.goto(0)
        self.toast.show_msg(tr("err", msg), 4500)


    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and self.stack.currentIndex() == 0:
            e.acceptProposedAction()
            self.home.zone.set_glow(True)

    def dragLeaveEvent(self, e):
        self.home.zone.set_glow(False)

    def dropEvent(self, e):
        self.home.zone.set_glow(False)
        self.home.add_folders([u.toLocalFile() for u in e.mimeData().urls()])

    def closeEvent(self, e):
        for w in [self.worker, *self._old]:
            if w:
                getattr(w, "cancel", threading.Event()).set()
                w.wait(3000)
        super().closeEvent(e)


def asset(name: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / "assets" / name)


def main() -> int:
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(asset("icon.png")))
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setApplicationName("DupeHunter")
    win = MainWindow()
    win.show()
    return app.exec()
