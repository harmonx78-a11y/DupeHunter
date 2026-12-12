import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
SEP = ";" if sys.platform == "win32" else ":"


def pyinstaller(*args: str) -> None:
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", *args], cwd=ROOT, check=True)


def main() -> None:
    shutil.rmtree(BUILD, ignore_errors=True)
    shutil.rmtree(DIST, ignore_errors=True)
    BUILD.mkdir()
    icon = ROOT / "assets" / "icon.ico"
    assets = ROOT / "assets"

    pyinstaller(
        "--windowed",
        "--name", "DupeHunter",
        "--icon", str(icon),
        "--add-data", f"{assets}{SEP}assets",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "app"),
        "--specpath", str(BUILD),
        str(ROOT / "run.py"),
    )

    app_dir = DIST / "DupeHunter"
    payload = BUILD / "payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in app_dir.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(app_dir))

    pyinstaller(
        "--windowed",
        "--onefile",
        "--name", "DupeHunter-Setup",
        "--icon", str(icon),
        "--paths", str(ROOT),
        "--add-data", f"{payload}{SEP}.",
        "--add-data", f"{assets}{SEP}assets",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "setup"),
        "--specpath", str(BUILD),
        str(ROOT / "installer" / "installer.py"),
    )
    print(f"\nInstaller ready: {DIST / 'DupeHunter-Setup.exe'}")


if __name__ == "__main__":
    main()
