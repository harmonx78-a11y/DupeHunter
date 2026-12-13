import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    from dupehunter.widgets import QSS

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(QSS)
    return app


def test_window_builds_and_options_roundtrip(qapp, tmp_path):
    from PySide6.QtCore import QSettings

    from dupehunter import app as ui

    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    window = ui.MainWindow()
    window.show()
    home = window.home
    home.add_folders([str(tmp_path)])
    home.seg_size.set_index(2, False)
    home.sw_prefer.set_on(True)
    home._add_skip("*.tmp")
    opts = home.options()
    assert opts.min_size == 1024 ** 2
    assert opts.prefer_first is True
    assert opts.exclude == ["*.tmp"]
    assert home.btn_start.isEnabled()
    window.close()


def test_end_to_end_scan_in_ui(qapp, tmp_path):
    import time

    from PySide6.QtCore import QSettings

    from dupehunter import app as ui

    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "cfg"))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.bin").write_bytes(b"x" * 5000)
    (tmp_path / "data" / "b.bin").write_bytes(b"x" * 5000)
    window = ui.MainWindow()
    window.show()
    window.home.folders = [str(tmp_path / "data")]
    window.home._go()
    deadline = time.time() + 20
    while window.stack.currentIndex() != 2 and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    assert window.stack.currentIndex() == 2
    assert len(window.results.groups) == 1
    assert len(window.results.marked) == 1
    window.close()
