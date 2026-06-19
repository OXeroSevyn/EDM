#!/bin/bash
# Fail on error
set -e

echo "=== EDM macOS DMG Builder ==="

# Navigate to the root directory
cd "$(dirname "$0")/.."

# Create a build environment
echo "Creating python virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "Installing required Python packages..."
pip install --upgrade pip
pip install PySide6 yt-dlp requests pyinstaller dmgbuild

# Download macOS ffmpeg binary if it doesn't exist
if [ ! -f "ffmpeg" ]; then
    echo "Downloading macOS ffmpeg static binary..."
    curl -L "https://evermeet.cx/ffmpeg/getrelease/zip" -o ffmpeg.zip
    echo "Extracting ffmpeg..."
    unzip -o ffmpeg.zip ffmpeg
    chmod +x ffmpeg
    rm ffmpeg.zip
    echo "macOS ffmpeg downloaded and extracted successfully."
else
    echo "macOS ffmpeg binary already exists."
fi

# Clean previous builds
echo "Cleaning old builds..."
rm -rf build dist

# Run PyInstaller
echo "Building EDM.app with PyInstaller..."
pyinstaller mac/edm_mac.spec

# Create DMG directory
echo "Creating DMG package..."
mkdir -p mac_out

# Use dmgbuild to package EDM.app
dmgbuild -s mac/dmg_settings.py "EDM Downloader" mac_out/EDM.dmg

echo "=== Build Complete! ==="
echo "DMG is available at: mac_out/EDM.dmg"
