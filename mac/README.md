# EDM macOS DMG Builder

This folder contains the build configuration and scripts to compile EDM and package it as a macOS DMG installer.

## Method 1: Automatic Build via GitHub Actions (Recommended)
We have added a GitHub Actions workflow in `.github/workflows/build-mac.yml`.
When you push this repository to GitHub (on `main` or `master` branches), it will automatically:
1. Spin up a macOS runner.
2. Install Python, PySide6, yt-dlp, and PyInstaller.
3. Download macOS ffmpeg binary.
4. Package the application as `EDM.app` and wrap it in a `EDM.dmg` file.
5. Provide the DMG as a downloadable workflow artifact.

---

## Method 2: Build Locally on a Mac
If you have access to a macOS machine, you can build the DMG manually by running the build script:

1. Open the Terminal on macOS.
2. Navigate to the project root directory.
3. Run the build script:
   ```bash
   chmod +x mac/build_mac.sh
   ./mac/build_mac.sh
   ```
4. Once completed, your DMG installer will be saved at `mac_out/EDM.dmg`.

---

## Files Structure
- [build_mac.sh](file:///c:/Subham/aiappsnew/EDM/mac/build_mac.sh): Setup python, downloads macOS ffmpeg, runs PyInstaller, and bundles everything.
- [edm_mac.spec](file:///c:/Subham/aiappsnew/EDM/mac/edm_mac.spec): PyInstaller configuration spec file for Mac.
- [dmg_settings.py](file:///c:/Subham/aiappsnew/EDM/mac/dmg_settings.py): Configuration file for `dmgbuild` layout customization.
