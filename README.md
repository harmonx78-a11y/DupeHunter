# DupeHunter

Find duplicate files and visually similar photos, then clean them up safely.
Everything you remove goes to the Trash, so nothing is lost for good.

![Home screen](screenshot-home.png)
![Results](screenshot-results.png)

## Features

- **Exact copies**: finds files with identical content, any file type.
  Files are compared by size, then a quick partial hash, then a full BLAKE2 hash, so scans stay fast.
- **Similar photos**: finds the same picture resized, recompressed or cropped (perceptual dHash).
  Three sensitivity levels: Strict, Balanced, Loose.
- **Safe deletion**: files are moved to the Trash (restorable). Each group always keeps at least one file.
  Deletions are logged to `~/.dupehunter/deleted.log`.
- **Smart auto-select**: keeps the best version (highest resolution, then largest size, then oldest) and marks the rest.
- **Fast rescans**: hashes are cached in a local SQLite database, so repeat scans are quick.
- Drag and drop folders, thumbnail previews, double-click to open a file.
- Interface in **English** and **Russian** (switch in the top-right corner).

## Download

Get the latest `DupeHunter-Setup.exe` from the [Releases](../../releases) page and run it.
No admin rights needed: it installs for the current user, creates shortcuts and registers an uninstaller
in Windows "Installed apps".

## Run from source

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python run.py
```

## Build the installer

```bash
pip install pyinstaller
python build.py
```

The result is a single file: `dist/DupeHunter-Setup.exe`.

## Project structure

```
dupehunter/   application code (UI, scanning engine, translations)
installer/    custom graphical installer / uninstaller
assets/       icons
build.py      builds the app and the installer with PyInstaller
run.py        entry point
```

## Privacy

DupeHunter works fully offline. It only reads the folders you add and sends nothing anywhere.

## License

Add your license here (for example MIT).
