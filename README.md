# DupeHunter

Find duplicate files and visually similar photos, then clean them up safely.
Everything you remove goes to the Trash, so nothing is lost for good.

<p align="center">
  <img width="49%" alt="Home screen" src="https://github.com/user-attachments/assets/511ca7b0-34d3-4fd1-ac59-3b4383b391f2" />
  <img width="49%" alt="Results" src="https://github.com/user-attachments/assets/b0856bdb-c945-4b8f-86f3-abddfe98db50" />
</p>

## Features

- **Exact copies** in three stages: file size, then a BLAKE2 hash of the first and last 64 KB, then a full hash
  only for files that still match. Most files are ruled out without being read in full.
- **Similar photos**: the same picture resized, recompressed, brightened or lightly cropped.
  Uses two perceptual hashes (DCT pHash and gradient dHash) that must both agree, applies EXIF rotation,
  and groups around the best copy so chains of loosely related photos don't merge into one group.
  Three sensitivity levels: Strict, Balanced, Loose.
- **Filters**: minimum file size, skip folders, skip by name pattern (for example `*.tmp`).
- **Keep files from the first folder**: add your originals first and the app always keeps those.
- **Safe deletion**: files are moved to the Trash (restorable). Each group always keeps at least one file.
  Deletions are logged to `~/.dupehunter/deleted.log`.
- **Smart auto-select**: keeps the best version (highest resolution, then largest size, then oldest).
- **Export CSV** report of every group with keep/delete decision.
- Right-click a file: open, show in folder, copy path. Double-click opens it.
- Hashes are cached in a local SQLite database, so repeat scans are fast.
- Symlinks are skipped and hardlinks to the same file are counted once.
- Drag and drop folders. Interface in English and Russian.
- Windows, Linux and macOS.

## Download

Get the latest build from the [Releases](../../releases) page:

| System | File |
| --- | --- |
| Windows (installer, no admin rights needed) | `DupeHunter-Setup.exe` |
| Windows (single portable file) | `DupeHunter-portable.exe` |
| Linux | `DupeHunter-linux-x64.tar.gz` (unpack and run `DupeHunter/DupeHunter`) |
| macOS | `DupeHunter-macos.zip` |

### First launch

The builds are not code-signed, so your system may warn you the first time.

- **Windows**: SmartScreen shows "Windows protected your PC". Click **More info**, then **Run anyway**.
- **macOS**: right-click the app and choose **Open**. On recent macOS versions this may not be enough:
  open **System Settings → Privacy & Security** and click **Open Anyway** next to the DupeHunter message.
- **Linux**: if the window does not open, install the Qt helper libraries:
  `sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libxkbcommon-x11-0`

### Verify your download

Every release page shows a SHA-256 digest next to each file, and `SHA256SUMS.txt` is attached as well.
To check a file, compute its hash and compare it with the published one:

```bash
# Linux (run in the folder with both files)
sha256sum -c SHA256SUMS.txt --ignore-missing

# macOS
shasum -a 256 DupeHunter-macos.zip
```

```powershell
# Windows (PowerShell)
Get-FileHash .\DupeHunter-Setup.exe -Algorithm SHA256
```

## Run from source

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python run.py
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests cover the scan engine (including files that differ only in the middle, hardlinks, filters, cache),
the similar-photo matching (resize, recompression, brightness, EXIF rotation, false positives), the CSV report,
translations and a headless UI smoke test. They run on Windows, Linux and macOS in CI.

## Build

```bash
python build.py
```

On Windows this produces `dist/DupeHunter-Setup.exe` and `dist/DupeHunter-portable.exe`,
on Linux a `.tar.gz`, on macOS a `.zip` with the app bundle.
Pushing a tag such as `v1.1.0` builds all platforms on GitHub Actions and publishes a release with checksums.

## Project structure

```
dupehunter/   application code (UI, scan engine, report, translations)
installer/    custom graphical installer and uninstaller (Windows)
assets/       icons
tests/        automated tests
build.py      builds the app and installers with PyInstaller
run.py        entry point
```

## Privacy

DupeHunter works fully offline. It only reads the folders you add and sends nothing anywhere.

## License

MIT
