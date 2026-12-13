import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
ASSETS = ROOT / "assets"
SEP = ";" if sys.platform == "win32" else ":"
EXCLUDED = (
    "tkinter",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtCharts", "PySide6.QtBluetooth",
)


def pyinstaller(*args: str) -> None:
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", *args], cwd=ROOT, check=True)


def icon_args() -> list[str]:
    if sys.platform == "win32":
        return ["--icon", str(ASSETS / "icon.ico")]
    if sys.platform == "darwin":
        return ["--icon", str(ASSETS / "icon.png")]
    return []


def excludes() -> list[str]:
    return [arg for module in EXCLUDED for arg in ("--exclude-module", module)]


def build_folder_app() -> Path:
    pyinstaller(
        "--windowed",
        "--name", "DupeHunter",
        *icon_args(),
        *excludes(),
        "--add-data", f"{ASSETS}{SEP}assets",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "app"),
        "--specpath", str(BUILD),
        str(ROOT / "run.py"),
    )
    return DIST / "DupeHunter"


def build_windows(app_dir: Path) -> None:
    payload = BUILD / "payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in app_dir.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(app_dir))
    pyinstaller(
        "--windowed", "--onefile",
        "--name", "DupeHunter-Setup",
        *icon_args(),
        *excludes(),
        "--paths", str(ROOT),
        "--add-data", f"{payload}{SEP}.",
        "--add-data", f"{ASSETS}{SEP}assets",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "setup"),
        "--specpath", str(BUILD),
        str(ROOT / "installer" / "installer.py"),
    )
    pyinstaller(
        "--windowed", "--onefile",
        "--name", "DupeHunter-portable",
        *icon_args(),
        *excludes(),
        "--add-data", f"{ASSETS}{SEP}assets",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "portable"),
        "--specpath", str(BUILD),
        str(ROOT / "run.py"),
    )
    print(f"\nInstaller: {DIST / 'DupeHunter-Setup.exe'}\nPortable:  {DIST / 'DupeHunter-portable.exe'}")


def build_linux(app_dir: Path) -> None:
    archive = DIST / "DupeHunter-linux-x64.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(app_dir, arcname="DupeHunter")
    print(f"\nArchive: {archive}")


def build_macos() -> None:
    bundle = DIST / "DupeHunter.app"
    archive = DIST / "DupeHunter-macos.zip"
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(bundle), str(archive)], check=True)
    print(f"\nArchive: {archive}")


def main() -> None:
    shutil.rmtree(BUILD, ignore_errors=True)
    shutil.rmtree(DIST, ignore_errors=True)
    BUILD.mkdir()
    app_dir = build_folder_app()
    if sys.platform == "win32":
        build_windows(app_dir)
    elif sys.platform == "darwin":
        build_macos()
    else:
        build_linux(app_dir)


if __name__ == "__main__":
    main()
