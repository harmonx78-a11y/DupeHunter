from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QPushButton, QStackedWidget, QWidget

BG, ACCENT, ACCENT2 = "#09090b", "#e4e4e7", "#a1a1aa"
DANGER, OK, WARN, TEXT, MUTED = "#f4f4f5", "#a1a1aa", "#d4d4d8", "#e4e4e7", "#8a8a93"
AF = Qt.AlignmentFlag

QSS = f"""
* {{ font-family: "Segoe UI","SF Pro Text","Inter","Ubuntu","Noto Sans",sans-serif; color:{TEXT}; font-size:14px; }}
QMainWindow, QDialog, QMessageBox {{ background:#111113; }}
QLabel {{ background:transparent; }}
#h1 {{ font-size:46px; font-weight:700; }}
#h2 {{ font-size:26px; font-weight:700; }}
#logo {{ font-size:17px; font-weight:700; }}
#sub {{ color:{MUTED}; font-size:15px; }}
#muted {{ color:{MUTED}; font-size:13px; }}
#card {{ background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.08); border-radius:18px; }}
#x {{ background:transparent; border:none; color:{MUTED}; font-size:15px; padding:4px 8px; border-radius:8px; }}
#x:hover {{ background:rgba(255,255,255,0.12); color:{TEXT}; }}
#toast {{ background:rgba(24,24,27,0.96); border:1px solid rgba(255,255,255,0.12); border-radius:14px; padding:12px 22px; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:2px; }}
QScrollBar::handle:vertical {{ background:rgba(255,255,255,0.18); border-radius:3px; min-height:40px; }}
QScrollBar::handle:vertical:hover {{ background:rgba(255,255,255,0.32); }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QLineEdit {{ background:rgba(255,255,255,0.06); border:1px solid rgba(255,255,255,0.12); border-radius:12px;
    padding:9px 14px; selection-background-color:#52525b; }}
QLineEdit:focus {{ border:1px solid rgba(255,255,255,0.38); }}
QMenu {{ background:#18181b; border:1px solid #2e2e33; border-radius:10px; padding:6px; }}
QMenu::item {{ padding:8px 22px; border-radius:6px; }}
QMenu::item:selected {{ background:rgba(255,255,255,0.1); }}
QToolTip {{ background:#18181b; color:{TEXT}; border:1px solid #2e2e33; padding:6px; border-radius:6px; }}
QMessageBox QLabel {{ font-size:14px; }}
QMessageBox QPushButton {{ background:rgba(255,255,255,0.08); border:1px solid rgba(255,255,255,0.14);
    border-radius:10px; padding:8px 20px; min-width:90px; }}
QMessageBox QPushButton:hover {{ background:rgba(255,255,255,0.16); }}
"""


def mixc(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(*(int(a.getRgb()[i] + (b.getRgb()[i] - a.getRgb()[i]) * t) for i in range(4)))


class Tween(QVariantAnimation):

    def __init__(self, parent, value, setter, ms=250, curve=QEasingCurve.Type.OutCubic):
        super().__init__(parent)
        self.v = float(value)
        self._set = setter
        self.setDuration(ms)
        self.setEasingCurve(curve)
        self.valueChanged.connect(self._tick)

    def _tick(self, v):
        self.v = float(v)
        self._set(self.v)

    def to(self, end, ms=None):
        self.stop()
        if ms:
            self.setDuration(ms)
        self.setStartValue(self.v)
        self.setEndValue(float(end))
        self.start()

    def jump(self, v):
        self.stop()
        self.v = float(v)
        self._set(self.v)


def fade_in(widget: QWidget, delay=0, ms=420):
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(0)
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    timer = QTimer(widget)
    timer.setSingleShot(True)
    timer.timeout.connect(anim.start)
    timer.start(max(0, int(delay)))


class FadeStack(QStackedWidget):
    def go(self, idx: int) -> None:
        if idx == self.currentIndex():
            return
        self.setCurrentIndex(idx)
        fade_in(self.currentWidget(), 0, 380)


class AButton(QPushButton):

    def __init__(self, text="", kind="primary", parent=None):
        super().__init__(text, parent)
        self.kind, self.hv, self.pr = kind, 0.0, 0.0
        self._h = Tween(self, 0, self._sh, 180)
        self._p = Tween(self, 0, self._sp, 110)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(44)
        f = self.font()
        f.setBold(True)
        f.setPixelSize(14)
        self.setFont(f)

    def _sh(self, v):
        self.hv = v
        self.update()

    def _sp(self, v):
        self.pr = v
        self.update()

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 52, 44)

    def enterEvent(self, e):
        self._h.to(1)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._h.to(0)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self._p.to(1)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._p.to(0)
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        c, s = r.center(), 1 - 0.035 * self.pr
        p.translate(c)
        p.scale(s, s)
        p.translate(-c)
        p.setOpacity(1.0 if self.isEnabled() else 0.38)
        path = QPainterPath()
        path.addRoundedRect(r, 13, 13)
        if self.kind == "ghost":
            p.fillPath(path, QColor(255, 255, 255, int(14 + 26 * self.hv)))
            p.setPen(QPen(QColor(255, 255, 255, int(34 + 50 * self.hv)), 1))
            p.drawPath(path)
        else:
            a, b = ACCENT, ACCENT2
            g = QLinearGradient(r.topLeft(), r.topRight())
            k = 100 + int(14 * self.hv)
            g.setColorAt(0, QColor(a).lighter(k))
            g.setColorAt(1, QColor(b).lighter(k))
            if self.hv > 0.01 and self.isEnabled():
                glow = QColor(a)
                glow.setAlpha(int(60 * self.hv))
                p.fillPath(path, glow)
            p.fillPath(path, g)
        p.setPen(QColor("#0a0a0a") if self.kind != "ghost" else QColor(TEXT))
        p.setFont(self.font())
        p.drawText(r, AF.AlignCenter, self.text())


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

    def set_on(self, on: bool):
        self.on = on
        self._t.jump(1.0 if on else 0.0)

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


class Segmented(QWidget):

    changed = Signal(int)

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self.labels, self.idx, self.pos = list(labels), 0, 0.0
        self._t = Tween(self, 0, self._sp, 300, QEasingCurve.Type.OutBack)
        self.op = 1.0
        self._en = Tween(self, 1, self._so, 260)
        self.setFixedHeight(42)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        f = self.font()
        f.setBold(True)
        f.setPixelSize(13)
        self.setFont(f)

    def _sp(self, v):
        self.pos = v
        self.update()

    def _so(self, v):
        self.op = v
        self.update()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.EnabledChange:
            self._en.to(1.0 if self.isEnabled() else 0.35)
        super().changeEvent(e)

    def set_labels(self, labels):
        self.labels = list(labels)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        w = max(self.fontMetrics().horizontalAdvance(t) for t in self.labels) + 40
        return QSize(w * len(self.labels) + 8, 42)

    def set_index(self, i, animate=True):
        self.idx = i
        self._t.to(i) if animate else self._t.jump(i)

    def mousePressEvent(self, e):
        if not self.isEnabled():
            return
        n = len(self.labels)
        i = min(n - 1, max(0, int((e.position().x() - 4) / max(1, (self.width() - 8) / n))))
        if i != self.idx:
            self.set_index(i)
            self.changed.emit(i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.op)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        track = QPainterPath()
        track.addRoundedRect(r, 14, 14)
        p.fillPath(track, QColor(255, 255, 255, 14))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.drawPath(track)
        n = len(self.labels)
        sw = (r.width() - 6) / n
        pill = QRectF(r.left() + 3 + self.pos * sw, r.top() + 3, sw, r.height() - 6)
        g = QLinearGradient(pill.topLeft(), pill.topRight())
        g.setColorAt(0, QColor(ACCENT))
        g.setColorAt(1, QColor(ACCENT2).darker(115))
        pp = QPainterPath()
        pp.addRoundedRect(pill, 11, 11)
        p.fillPath(pp, g)
        p.setFont(self.font())
        for i, t in enumerate(self.labels):
            near = max(0.0, 1 - abs(self.pos - i))
            p.setPen(mixc(QColor(MUTED), QColor("#0a0a0a"), near))
            p.drawText(QRectF(r.left() + 3 + i * sw, r.top(), sw, r.height()), AF.AlignCenter, t)


class ProgressRing(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.val, self.indet, self.angle = 0.0, True, 0.0
        self._v = Tween(self, 0, self._sv, 350)
        self._spin = QVariantAnimation(self)
        self._spin.setStartValue(0.0)
        self._spin.setEndValue(360.0)
        self._spin.setDuration(1300)
        self._spin.setLoopCount(-1)
        self._spin.setEasingCurve(QEasingCurve.Type.Linear)
        self._spin.valueChanged.connect(self._sa)
        self.setMinimumSize(220, 220)

    def _sv(self, v):
        self.val = v
        self.update()

    def _sa(self, v):
        self.angle = v
        if self.indet:
            self.update()

    def set_progress(self, frac):
        if frac is None:
            self.indet = True
        else:
            if self.indet:
                self._v.jump(0)
            self.indet = False
            self._v.to(max(0.0, min(1.0, frac)))
        self.update()

    def showEvent(self, e):
        self._spin.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._spin.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 28
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        w = 13
        r = r.adjusted(w, w, -w, -w)
        p.setPen(QPen(QColor(255, 255, 255, 20), w))
        p.drawEllipse(r)
        g = QConicalGradient(r.center(), 90 - (self.angle if self.indet else 0))
        g.setColorAt(0, QColor(ACCENT))
        g.setColorAt(0.5, QColor(ACCENT2))
        g.setColorAt(1, QColor(ACCENT))
        pen = QPen(QBrush(g), w)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        if self.indet:
            p.drawArc(r, int((90 - self.angle) * 16), -110 * 16)
        else:
            p.drawArc(r, 90 * 16, int(-360 * 16 * max(self.val, 0.004)))
            f = self.font()
            f.setPixelSize(34)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(TEXT))
            p.drawText(r, AF.AlignCenter, f"{int(self.val * 100)}%")


class CountLabel(QLabel):

    def __init__(self, fmt=str, parent=None):
        super().__init__(parent)
        self.fmt = fmt
        self._t = Tween(self, 0, self._s, 650)
        self._s(0)

    def _s(self, v):
        self.setText(self.fmt(int(round(v))))

    def set_value(self, n, animate=True):
        self._t.to(n) if animate else self._t.jump(n)

    def refresh(self):
        self._s(self._t.v)


class Aurora(QWidget):

    BLOBS = (("#ffffff", 0.0, 0.23, 0.31, 0.62), ("#9ca3af", 2.1, 0.29, 0.21, 0.50), ("#52525b", 4.0, 0.17, 0.25, 0.42))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def set_running(self, on: bool):
        self._timer.start() if on else self._timer.stop()

    def _step(self):
        self.t += 0.033
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BG))
        w, h = self.width(), self.height()
        big = max(w, h)
        for col, ph, sx, sy, rf in self.BLOBS:
            cx = w * (0.5 + 0.40 * math.sin(self.t * sx + ph))
            cy = h * (0.5 + 0.40 * math.cos(self.t * sy + ph * 1.3))
            g = QRadialGradient(cx, cy, big * rf)
            c = QColor(col)
            c.setAlpha(22)
            g.setColorAt(0, c)
            c.setAlpha(0)
            g.setColorAt(1, c)
            p.fillRect(self.rect(), QBrush(g))


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.eff = QGraphicsOpacityEffect(self)
        self.eff.setOpacity(0)
        self.setGraphicsEffect(self.eff)
        self.anim = QPropertyAnimation(self.eff, b"opacity", self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.finished.connect(self._done)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self._fade(0.0, 350))
        self.hide()

    def _fade(self, to, ms):
        self.anim.stop()
        self.anim.setDuration(ms)
        self.anim.setStartValue(self.eff.opacity())
        self.anim.setEndValue(to)
        self.anim.start()

    def _done(self):
        if self.eff.opacity() < 0.01:
            self.hide()

    def show_msg(self, text, ms=3000):
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 96)
        self.raise_()
        self.show()
        self._fade(1.0, 260)
        self.timer.start(ms)
