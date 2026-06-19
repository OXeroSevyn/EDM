import os
import sys
import time
import zipfile
import threading
import subprocess
import traceback
from urllib.parse import unquote, urlparse
import requests
import yt_dlp
from PySide6.QtCore import Qt, Signal, QObject, QThread, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QProgressBar, QListWidget,
    QListWidgetItem, QFileDialog, QFrame, QDialog, QComboBox, QTextEdit,
    QCheckBox, QSpinBox, QStackedWidget
)
from PySide6.QtGui import QFont, QFontMetrics, QColor

# Premium Modern Light/Dark Styling
THEME_DARK = {
    "bg": "#12131a",
    "card_bg": "#1a1b23",
    "text": "#f8fafc",
    "text_muted": "#94a3b8",
    "border": "rgba(255, 255, 255, 0.05)",
    "input_bg": "#1a1b23",
    "input_border": "rgba(255, 255, 255, 0.08)",
    "accent_gradient_start": "#2563eb",
    "accent_gradient_end": "#1d4ed8",
    "accent_hover_start": "#3b82f6",
    "accent_hover_end": "#2563eb",
}

THEME_LIGHT = {
    "bg": "#f1f5f9",
    "card_bg": "#ffffff",
    "text": "#0f172a",
    "text_muted": "#64748b",
    "border": "rgba(15, 23, 42, 0.08)",
    "input_bg": "#ffffff",
    "input_border": "rgba(15, 23, 42, 0.12)",
    "accent_gradient_start": "#3b82f6",
    "accent_gradient_end": "#2563eb",
    "accent_hover_start": "#60a5fa",
    "accent_hover_end": "#3b82f6",
}

active_theme = THEME_DARK

def get_style_sheet():
    t = active_theme
    return f"""
        QMainWindow, QDialog, QWidget#mainContainer {{
            background-color: {t['bg']};
        }}
        QLabel {{
            color: {t['text']};
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
        }}
        QLineEdit {{
            background-color: {t['input_bg']};
            border: 1px solid {t['input_border']};
            border-radius: 10px;
            padding: 12px 18px;
            color: {t['text']};
            font-size: 14px;
        }}
        QLineEdit:focus {{
            border: 1px solid #3b82f6;
        }}
        QPushButton {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent_gradient_start']}, stop:1 {t['accent_gradient_end']});
            color: #ffffff;
            border: none;
            border-radius: 10px;
            padding: 10px 20px;
            font-weight: bold;
            font-size: 13px;
        }}
        QPushButton:hover {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent_hover_start']}, stop:1 {t['accent_hover_end']});
        }}
        QPushButton#btnAction {{
            background: transparent;
            border: none;
            color: {t['text_muted']};
            font-size: 16px;
        }}
        QPushButton#btnAction:hover {{
            color: {t['text']};
        }}
        QPushButton#btnSettings {{
            background-color: {t['card_bg']};
            border: 1px solid {t['input_border']};
            border-radius: 8px;
            color: {t['text']};
            padding: 6px 12px;
        }}
        QPushButton#btnSettings:hover {{
            background-color: {t['bg']};
        }}
        QFrame#inputCardFrame {{
            background-color: {t['card_bg']};
            border-radius: 12px;
            border: 1px solid {t['border']};
        }}
        QFrame#settingsCardFrame {{
            background-color: {t['card_bg']};
            border-radius: 12px;
            border: 1px solid {t['border']};
        }}
        QListWidget {{
            background-color: transparent;
            border: none;
            outline: 0;
        }}
        QComboBox, QSpinBox {{
            background-color: {t['input_bg']};
            border: 1px solid {t['input_border']};
            border-radius: 8px;
            padding: 8px;
            color: {t['text']};
        }}
        QTextEdit {{
            background-color: {t['input_bg']};
            border: 1px solid {t['border']};
            border-radius: 8px;
            color: {t['text_muted']};
            font-family: monospace;
            font-size: 11px;
        }}
        QCheckBox {{
            color: {t['text']};
        }}
    """

def get_ffmpeg_dir():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

class DownloadSignals(QObject):
    progress = Signal(str, int, float, str, int, float)
    finished = Signal(str, str)
    error = Signal(str, str)
    log = Signal(str, str)

class ClipboardWatcher(QThread):
    url_copied = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = True
        self.last_text = ""

    def run(self):
        while self.running:
            try:
                time.sleep(1.0)
                clipboard = QApplication.clipboard()
                text = clipboard.text().strip()
                if text != self.last_text and (text.startswith("http://") or text.startswith("https://")):
                    if "wahttp" not in text and len(text) < 1000:
                        self.last_text = text
                        self.url_copied.emit(text)
            except Exception:
                pass

class FormatFetcher(QThread):
    finished = Signal(list, dict)
    error = Signal(str)
    log = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        self.log.emit("FormatFetcher thread started.")
        try:
            self.log.emit("Configuring yt-dlp options...")
            # Configure noplaylist option and a connection timeout
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'noplaylist': True,
                'socket_timeout': 10
            }
            self.log.emit("Initializing YoutubeDL...")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                self.log.emit("Extracting info from URL (this may take a few seconds)...")
                info = ydl.extract_info(self.url, download=False)
                self.log.emit("Extraction complete. Processing formats...")
                formats = info.get('formats', [])
                
                clean_formats = []
                seen_resolutions = set()
                ffmpeg_name = "ffmpeg" if sys.platform != "win32" else "ffmpeg.exe"
                ffmpeg_available = os.path.exists(os.path.join(get_ffmpeg_dir(), ffmpeg_name))
                
                for f in formats:
                    fid = f.get('format_id')
                    height = f.get('height') or 0
                    ext = f.get('ext', 'mp4')
                    acodec = f.get('acodec', 'none')
                    vcodec = f.get('vcodec', 'none')
                    size_bytes = f.get('filesize') or f.get('filesize_approx') or 0
                    size_str = self.format_size(size_bytes) if size_bytes > 0 else "Unknown size"

                    if ffmpeg_available:
                        if vcodec != 'none' and height >= 360:
                            resolution_label = f"{height}p"
                            if resolution_label not in seen_resolutions:
                                seen_resolutions.add(resolution_label)
                                clean_formats.append({
                                    'id': f"{fid}+bestaudio/best",
                                    'display': f"{resolution_label} HD (mp4/mkv) - Video + Audio [{size_str}]",
                                    'ext': 'mp4',
                                    'height': height
                                })
                    else:
                        if acodec != 'none' and vcodec != 'none':
                            resolution_label = f"{height}p" if height > 0 else "Pre-merged"
                            if resolution_label not in seen_resolutions:
                                seen_resolutions.add(resolution_label)
                                clean_formats.append({
                                    'id': fid,
                                    'display': f"{resolution_label} ({ext}) - Pre-merged [{size_str}]",
                                    'ext': ext,
                                    'height': height
                                })
                
                clean_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
                clean_formats.insert(0, {
                    'id': 'bestvideo+bestaudio/best',
                    'display': 'Auto Best Quality (Maximum Available Resolution)',
                    'ext': 'mp4',
                    'height': 99999
                })
                clean_formats.append({
                    'id': 'bestaudio/best',
                    'display': 'Audio Only (High Quality m4a/mp3)',
                    'ext': 'm4a',
                    'height': -1
                })
                self.finished.emit(clean_formats, info)
        except Exception as e:
            self.error.emit(str(e))

    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

class QualityDialog(QDialog):
    def __init__(self, formats, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Video Quality")
        self.resize(500, 220)
        self.setStyleSheet(get_style_sheet())
        
        self.selected_format_id = None
        self.selected_format_ext = "mp4"
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        lbl_title = QLabel(f"Choose Quality for:\n{title[:60]}...")
        lbl_title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        lbl_title.setWordWrap(True)
        layout.addWidget(lbl_title)
        
        self.combo = QComboBox()
        for fmt in formats:
            self.combo.addItem(fmt['display'], fmt)
        layout.addWidget(self.combo)
        
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        
        btn_ok = QPushButton("Download")
        btn_ok.clicked.connect(self.accept_selection)
        
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

    def accept_selection(self):
        data = self.combo.currentData()
        if data:
            self.selected_format_id = data['id']
            self.selected_format_ext = data['ext']
        self.accept()

class CompletionDialog(QDialog):
    def __init__(self, file_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Download Completed")
        self.resize(450, 180)
        self.setStyleSheet(get_style_sheet())
        self.file_path = file_path
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        lbl_msg = QLabel("File downloaded successfully!")
        lbl_msg.setFont(QFont("Segoe UI", 12, QFont.Bold))
        lbl_msg.setStyleSheet("color: #10b981;")
        
        lbl_path = QLabel(os.path.basename(file_path))
        lbl_path.setFont(QFont("Segoe UI", 10))
        lbl_path.setWordWrap(True)
        
        layout.addWidget(lbl_msg)
        layout.addWidget(lbl_path)
        
        btn_layout = QHBoxLayout()
        self.btn_play = QPushButton("Play / Open")
        self.btn_play.clicked.connect(self.play_file)
        
        self.btn_folder = QPushButton("Open Folder")
        self.btn_folder.clicked.connect(self.open_folder)
        
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)
        
        btn_layout.addWidget(self.btn_play)
        btn_layout.addWidget(self.btn_folder)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def play_file(self):
        try:
            if sys.platform == "win32":
                os.startfile(self.file_path)
            elif sys.platform == "darwin":
                subprocess.run(['open', self.file_path])
            else:
                subprocess.run(['xdg-open', self.file_path])
            self.accept()
        except Exception:
            pass

    def open_folder(self):
        try:
            if sys.platform == "win32":
                subprocess.run(['explorer', '/select,', os.path.normpath(self.file_path)])
            elif sys.platform == "darwin":
                subprocess.run(['open', '-R', self.file_path])
            else:
                subprocess.run(['xdg-open', os.path.dirname(self.file_path)])
            self.accept()
        except Exception:
            pass

class DownloadWorker(QThread):
    def __init__(self, download_id, url, save_dir, format_id=None, ext=None, num_threads=8, speed_limit_kb=0):
        super().__init__()
        self.download_id = download_id
        self.url = url
        self.save_dir = save_dir
        self.format_id = format_id
        self.ext = ext
        self.num_threads = num_threads
        self.speed_limit_kb = speed_limit_kb
        self.signals = DownloadSignals()
        self.is_cancelled = False
        self.is_paused = False

    def run(self):
        self.signals.log.emit(self.download_id, f"Initializing download for: {self.url}")
        if "youtube.com" in self.url or "youtu.be" in self.url:
            self.download_youtube()
        else:
            self.download_generic()

    def download_youtube(self):
        try:
            import yt_dlp
            self.signals.log.emit(self.download_id, "[YouTube] Fetching download fragments...")
            
            def ytdl_hook(d):
                while self.is_paused:
                    if self.is_cancelled:
                        raise Exception("Download cancelled by user")
                    time.sleep(0.5)
                    
                if self.is_cancelled:
                    raise Exception("Download cancelled by user")
                    
                if d['status'] == 'downloading':
                    total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    downloaded = d.get('downloaded_bytes', 0)
                    pct = int((downloaded / total) * 100) if total > 0 else 0
                    speed_bps = d.get('speed') or 0
                    speed_mbps = speed_bps / (1024 * 1024)
                    
                    self.signals.progress.emit(self.download_id, pct, speed_mbps, "Downloading", downloaded, total)
                elif d['status'] == 'finished':
                    self.signals.progress.emit(self.download_id, 99, 0, "Merging streams...", 0, 0)

            fmt = self.format_id if self.format_id else 'best'
            ydl_opts = {
                'outtmpl': os.path.join(self.save_dir, '%(title)s.%(ext)s'),
                'progress_hooks': [ytdl_hook],
                'format': fmt,
                'ffmpeg_location': get_ffmpeg_dir(),
                'quiet': True,
                'no_warnings': True,
                'noplaylist': True
            }
            if self.speed_limit_kb > 0:
                ydl_opts['ratelimit'] = self.speed_limit_kb * 1024

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=True)
                filename = ydl.prepare_filename(info)
            
            if os.path.exists(filename) and os.path.getsize(filename) > 0:
                self.signals.log.emit(self.download_id, f"[YouTube] Saved file size: {self.format_size(os.path.getsize(filename))}")
                self.signals.progress.emit(self.download_id, 100, 0, "Completed", os.path.getsize(filename), os.path.getsize(filename))
                self.signals.finished.emit(self.download_id, filename)
            else:
                raise Exception("Saved file is empty or corrupt.")
        except Exception as e:
            self.signals.error.emit(self.download_id, str(e))

    def download_generic(self):
        try:
            self.signals.log.emit(self.download_id, "[HTTP] Requesting headers...")
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            }
            response = requests.get(self.url, headers=headers, stream=True, timeout=20)
            if response.status_code >= 400:
                raise Exception(f"Server error: {response.status_code}")

            total_size = int(response.headers.get('content-length', 0))
            accept_ranges = response.headers.get('accept-ranges', '').lower() == 'bytes'
            
            parsed_url = urlparse(self.url)
            file_name = os.path.basename(unquote(parsed_url.path))
            if not file_name or "." not in file_name:
                content_type = response.headers.get('content-type', '')
                ext = ".bin"
                if "image/jpeg" in content_type: ext = ".jpg"
                elif "image/png" in content_type: ext = ".png"
                elif "image/gif" in content_type: ext = ".gif"
                elif "audio/mpeg" in content_type: ext = ".mp3"
                elif "video/mp4" in content_type: ext = ".mp4"
                elif "application/pdf" in content_type: ext = ".pdf"
                file_name = f"download_{int(time.time())}{ext}"

            save_path = os.path.join(self.save_dir, file_name)

            if total_size <= 0 or not accept_ranges or self.num_threads <= 1:
                self.single_thread_download(response, save_path, total_size)
            else:
                self.multi_thread_download(save_path, total_size)

        except Exception as e:
            self.signals.error.emit(self.download_id, str(e))

    def single_thread_download(self, response, save_path, total_size):
        start_time = time.time()
        last_time = start_time
        downloaded = 0
        chunk_size = 1024 * 64
        
        with open(save_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=chunk_size):
                while self.is_paused:
                    if self.is_cancelled: return
                    time.sleep(0.5)
                if self.is_cancelled: return
                
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    
                    if self.speed_limit_kb > 0:
                        expected_time = downloaded / (self.speed_limit_kb * 1024)
                        elapsed = time.time() - start_time
                        if elapsed < expected_time:
                            time.sleep(expected_time - elapsed)

                    now = time.time()
                    if now - last_time >= 0.3:
                        elapsed = now - start_time
                        speed = (downloaded / (1024 * 1024)) / elapsed if elapsed > 0 else 0
                        pct = int((downloaded / total_size) * 100) if total_size > 0 else 0
                        self.signals.progress.emit(self.download_id, pct, speed, "Downloading", downloaded, total_size)
                        last_time = now

        self.signals.progress.emit(self.download_id, 100, 0, "Completed", total_size, total_size)
        self.signals.finished.emit(self.download_id, save_path)

    def multi_thread_download(self, save_path, total_size):
        part_size = total_size // self.num_threads
        threads = []
        parts_downloaded = [0] * self.num_threads
        lock = threading.Lock()
        
        with open(save_path, 'wb') as f:
            f.truncate(total_size)

        start_time = time.time()
        last_progress_time = start_time
        downloaded_before = 0

        def download_part(part_index, start, end):
            try:
                headers = {
                    'Range': f'bytes={start}-{end}',
                    'User-Agent': 'Mozilla/5.0'
                }
                res = requests.get(self.url, headers=headers, stream=True, timeout=20)
                current_pos = start
                for chunk in res.iter_content(chunk_size=32768):
                    while self.is_paused:
                        if self.is_cancelled: return
                        time.sleep(0.5)
                    if self.is_cancelled: return

                    if chunk:
                        with lock:
                            with open(save_path, 'r+b') as f:
                                f.seek(current_pos)
                                f.write(chunk)
                        current_pos += len(chunk)
                        parts_downloaded[part_index] += len(chunk)
                        
                        if self.speed_limit_kb > 0:
                            time.sleep(0.005)
            except Exception:
                pass

        for i in range(self.num_threads):
            start = i * part_size
            end = total_size - 1 if i == self.num_threads - 1 else (start + part_size - 1)
            t = threading.Thread(target=download_part, args=(i, start, end))
            threads.append(t)
            t.start()

        while any(t.is_alive() for t in threads):
            if self.is_cancelled: return
            time.sleep(0.3)
            
            total_current = sum(parts_downloaded)
            pct = int((total_current / total_size) * 100)
            now = time.time()
            interval = now - last_progress_time
            if interval >= 0.5:
                speed = ((total_current - downloaded_before) / (1024 * 1024)) / interval
                downloaded_before = total_current
                last_progress_time = now
                self.signals.progress.emit(self.download_id, pct, speed, "Downloading", total_current, total_size)

        self.signals.progress.emit(self.download_id, 100, 0, "Completed", total_size, total_size)
        self.signals.finished.emit(self.download_id, save_path)

    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

class DownloadListItem(QFrame):
    pause_clicked = Signal(str)
    cancel_clicked = Signal(str)
    retry_clicked = Signal(str)
    folder_clicked = Signal(str)
    delete_clicked = Signal(str)

    def __init__(self, download_id, file_name, ext="", parent=None):
        super().__init__(parent)
        self.download_id = download_id
        self.raw_file_name = file_name
        self.ext = ext.lower().replace('.', '')
        self.update_styles()
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(8)
        
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        
        self.lbl_icon = QLabel()
        self.lbl_icon.setFixedSize(28, 28)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setStyleSheet("""
            QLabel {
                background-color: rgba(59, 130, 246, 0.15);
                color: #3b82f6;
                border-radius: 6px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        
        if self.ext in ['mp4', 'mkv', 'avi', 'mov']: self.lbl_icon.setText("▶")
        elif self.ext in ['mp3', 'm4a', 'wav', 'flac']: self.lbl_icon.setText("🎵")
        elif self.ext in ['zip', 'rar', 'tar', 'gz']: self.lbl_icon.setText("📦")
        elif self.ext in ['pdf', 'txt', 'doc', 'docx']: self.lbl_icon.setText("📄")
        else: self.lbl_icon.setText("📄")
            
        row1.addWidget(self.lbl_icon)
        
        self.lbl_name = QLabel()
        self.lbl_name.setFont(QFont("Segoe UI", 11, QFont.Bold))
        row1.addWidget(self.lbl_name, 1)
        
        self.lbl_pct = QLabel("0%")
        self.lbl_pct.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.lbl_pct.setStyleSheet("color: #f59e0b;")
        row1.addWidget(self.lbl_pct)
        
        row1.addSpacing(10)
        
        self.btn_pause = QPushButton("‖")
        self.btn_pause.setObjectName("btnAction")
        self.btn_pause.setFixedSize(24, 24)
        self.btn_pause.clicked.connect(lambda: self.pause_clicked.emit(self.download_id))
        row1.addWidget(self.btn_pause)
        
        self.btn_folder = QPushButton("📁")
        self.btn_folder.setObjectName("btnAction")
        self.btn_folder.setFixedSize(24, 24)
        self.btn_folder.setVisible(False)
        self.btn_folder.clicked.connect(lambda: self.folder_clicked.emit(self.download_id))
        row1.addWidget(self.btn_folder)
        
        self.btn_retry = QPushButton("↻")
        self.btn_retry.setObjectName("btnAction")
        self.btn_retry.setFixedSize(24, 24)
        self.btn_retry.setVisible(False)
        self.btn_retry.clicked.connect(lambda: self.retry_clicked.emit(self.download_id))
        row1.addWidget(self.btn_retry)
        
        self.btn_delete = QPushButton("🗑")
        self.btn_delete.setObjectName("btnAction")
        self.btn_delete.setFixedSize(24, 24)
        self.btn_delete.setToolTip("Delete file & remove")
        self.btn_delete.clicked.connect(lambda: self.delete_clicked.emit(self.download_id))
        row1.addWidget(self.btn_delete)

        self.btn_cancel = QPushButton("✕")
        self.btn_cancel.setObjectName("btnAction")
        self.btn_cancel.setFixedSize(24, 24)
        self.btn_cancel.clicked.connect(lambda: self.cancel_clicked.emit(self.download_id))
        row1.addWidget(self.btn_cancel)
        
        main_layout.addLayout(row1)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        main_layout.addWidget(self.progress_bar)
        
        self.row3 = QHBoxLayout()
        self.lbl_size_pill = QLabel("⬇ 0 KB")
        self.lbl_time_pill = QLabel("00:00:00")
        self.lbl_speed_pill = QLabel("📶 0.0 Mb/s")
        
        self.row3.addWidget(self.lbl_size_pill)
        self.row3.addWidget(self.lbl_time_pill)
        self.row3.addStretch()
        self.row3.addWidget(self.lbl_speed_pill)
        main_layout.addLayout(self.row3)
        self.elide_filename()

    def update_styles(self):
        t = active_theme
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {t['card_bg']};
                border-radius: 12px;
                border: 1px solid {t['border']};
            }}
            QLabel {{
                border: none;
                background: transparent;
                color: {t['text']};
            }}
            QPushButton#btnAction {{
                background: transparent;
                border: none;
                color: {t['text_muted']};
                font-size: 16px;
                font-weight: bold;
            }}
            QPushButton#btnAction:hover {{
                color: {t['text']};
            }}
            QProgressBar {{
                border: none;
                background-color: {t['bg']};
                height: 4px;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background-color: #10b981;
                border-radius: 2px;
            }}
            QLabel#lblPill {{
                border: 1px solid {t['border']};
                border-radius: 12px;
                padding: 3px 10px;
                color: {t['text_muted']};
                font-size: 11px;
            }}
        """)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.elide_filename()

    def elide_filename(self):
        available_width = self.width() - 220
        if available_width > 50:
            metrics = QFontMetrics(self.lbl_name.font())
            elided = metrics.elidedText(self.raw_file_name, Qt.ElideRight, available_width)
            self.lbl_name.setText(elided)
        else:
            self.lbl_name.setText(self.raw_file_name)

class SettingsWidget(QWidget):
    back_clicked = Signal()
    theme_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(24, 24, 24, 24)
        self.layout.setSpacing(20)

        self.header = QHBoxLayout()
        self.lbl_title = QLabel("Settings")
        self.lbl_title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        self.btn_back = QPushButton("← Back")
        self.btn_back.clicked.connect(lambda: self.back_clicked.emit())
        self.header.addWidget(self.lbl_title)
        self.header.addStretch()
        self.header.addWidget(self.btn_back)
        self.layout.addLayout(self.header)

        self.card = QFrame()
        self.card.setObjectName("settingsCardFrame")
        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setSpacing(15)

        theme_layout = QHBoxLayout()
        theme_label = QLabel("Application Theme Mode:")
        self.combo_theme = QComboBox()
        self.combo_theme.addItems(["Dark Mode", "Light Mode"])
        self.combo_theme.currentIndexChanged.connect(self.change_theme)
        theme_layout.addWidget(theme_label)
        theme_layout.addStretch()
        theme_layout.addWidget(self.combo_theme)
        self.card_layout.addLayout(theme_layout)

        clip_layout = QHBoxLayout()
        clip_label = QLabel("Watch System Clipboard for Links:")
        self.chk_clip = QCheckBox()
        self.chk_clip.setChecked(True)
        clip_layout.addWidget(clip_label)
        clip_layout.addStretch()
        clip_layout.addWidget(self.chk_clip)
        self.card_layout.addLayout(clip_layout)

        thread_layout = QHBoxLayout()
        thread_label = QLabel("Concurrent Thread Count:")
        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(8)
        thread_layout.addWidget(thread_label)
        thread_layout.addStretch()
        thread_layout.addWidget(self.spin_threads)
        self.card_layout.addLayout(thread_layout)

        speed_layout = QHBoxLayout()
        speed_label = QLabel("Download Speed Limit (KB/s, 0 for max):")
        self.spin_speed = QSpinBox()
        self.spin_speed.setRange(0, 100000)
        self.spin_speed.setValue(0)
        speed_layout.addWidget(speed_label)
        speed_layout.addStretch()
        speed_layout.addWidget(self.spin_speed)
        self.card_layout.addLayout(speed_layout)

        folder_layout = QVBoxLayout()
        folder_label = QLabel("Default Downloads Directory:")
        folder_sub_layout = QHBoxLayout()
        self.txt_folder = QLineEdit(os.path.expanduser("~/Downloads"))
        self.btn_folder_browse = QPushButton("Browse")
        self.btn_folder_browse.clicked.connect(self.browse_folder)
        folder_sub_layout.addWidget(self.txt_folder, 4)
        folder_sub_layout.addWidget(self.btn_folder_browse, 1)
        folder_layout.addWidget(folder_label)
        folder_layout.addLayout(folder_sub_layout)
        self.card_layout.addLayout(folder_layout)

        self.layout.addWidget(self.card)
        self.layout.addStretch()

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose Default Directory", self.txt_folder.text())
        if folder:
            self.txt_folder.setText(folder)

    def change_theme(self, index):
        global active_theme
        if index == 0:
            active_theme = THEME_DARK
        else:
            active_theme = THEME_LIGHT
        self.theme_changed.emit()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Extreme Download Manager (EDM)")
        self.resize(850, 650)
        self.workers = {}
        
        self.clip_watcher = ClipboardWatcher()
        self.clip_watcher.url_copied.connect(self.handle_clipboard_url)
        self.clip_watcher.start()

        self.init_ui()
        self.check_ffmpeg()

    def init_ui(self):
        self.setStyleSheet(get_style_sheet())
        
        self.stack = QStackedWidget(self)
        self.setCentralWidget(self.stack)

        self.home_widget = QWidget()
        home_layout = QVBoxLayout(self.home_widget)
        home_layout.setContentsMargins(24, 24, 24, 24)
        home_layout.setSpacing(16)

        top_row = QHBoxLayout()
        title_label = QLabel("Extreme Download Manager")
        title_label.setFont(QFont("Segoe UI", 18, QFont.Bold))
        
        self.btn_settings = QPushButton("⚙ Settings")
        self.btn_settings.setObjectName("btnSettings")
        self.btn_settings.clicked.connect(self.show_settings)
        
        top_row.addWidget(title_label)
        top_row.addStretch()
        top_row.addWidget(self.btn_settings)
        home_layout.addLayout(top_row)

        input_card = QFrame()
        input_card.setObjectName("inputCardFrame")
        card_layout = QHBoxLayout(input_card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        
        self.txt_url = QLineEdit()
        self.txt_url.setPlaceholderText("Paste URL here (HTTP link, image, audio, or YouTube video)...")
        
        self.btn_download = QPushButton("Start Download")
        self.btn_download.setObjectName("btnStartDownload")
        self.btn_download.clicked.connect(self.start_download)
        
        card_layout.addWidget(self.txt_url, 4)
        card_layout.addWidget(self.btn_download, 1)
        home_layout.addWidget(input_card)

        queue_label = QLabel("Active Downloads Queue")
        queue_label.setFont(QFont("Segoe UI", 12, QFont.Bold))
        home_layout.addWidget(queue_label)

        self.list_queue = QListWidget()
        self.list_queue.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_queue.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list_queue.setStyleSheet("""
            QListWidget::item {
                background: transparent;
                border: none;
                margin-bottom: 8px;
            }
            QListWidget::item:selected {
                background: transparent;
                border: none;
            }
        """)
        home_layout.addWidget(self.list_queue)

        log_label = QLabel("Activity Logs")
        log_label.setFont(QFont("Segoe UI", 11, QFont.Bold))
        home_layout.addWidget(log_label)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFixedHeight(100)
        self.log_box.append("System ready.")
        home_layout.addWidget(self.log_box)

        self.settings_widget = SettingsWidget()
        self.settings_widget.back_clicked.connect(self.show_home)
        self.settings_widget.theme_changed.connect(self.apply_theme)

        self.stack.addWidget(self.home_widget)
        self.stack.addWidget(self.settings_widget)

    def apply_theme(self):
        self.setStyleSheet(get_style_sheet())
        for download_id in self.workers:
            widget = self.workers[download_id]['widget']
            widget.update_styles()

    def show_settings(self):
        self.stack.setCurrentIndex(1)

    def show_home(self):
        self.stack.setCurrentIndex(0)

    def log(self, text):
        self.log_box.append(text)

    def check_ffmpeg(self):
        ffmpeg_exe = os.path.join(get_ffmpeg_dir(), "ffmpeg.exe")
        if os.path.exists(ffmpeg_exe):
            self.log("Embedded high-definition helper is active.")
        else:
            self.log("Warning: FFmpeg binary not found in system paths. Merged downloads may be limited.")

    def handle_clipboard_url(self, url):
        if self.settings_widget.chk_clip.isChecked() and self.stack.currentIndex() == 0:
            self.txt_url.setText(url)
            self.log(f"Clipboard link detected: {url}")

    def start_download(self):
        url = self.txt_url.text().strip()
        if not url:
            return
            
        save_dir = self.settings_widget.txt_folder.text().strip()
        if not save_dir or not os.path.exists(save_dir):
            save_dir = QFileDialog.getExistingDirectory(self, "Select Destination Folder", os.path.expanduser("~/Downloads"))
            if not save_dir:
                return
            
        if "youtube.com" in url or "youtu.be" in url:
            self.btn_download.setEnabled(False)
            self.btn_download.setText("Fetching HD Qualities...")
            self.log(f"Resolving YouTube formats for: {url}")
            
            self.fetcher = FormatFetcher(url)
            self.fetcher.log.connect(self.log)
            self.fetcher.finished.connect(lambda fmts, info: self.prompt_quality(url, save_dir, fmts, info))
            self.fetcher.error.connect(self.handle_fetch_error)
            self.fetcher.start()
        else:
            parsed = urlparse(url)
            name = os.path.basename(unquote(parsed.path)) or "download_file"
            self.log(f"Adding network file: {name}")
            self.trigger_download(url, save_dir, name, None, None)

    def handle_fetch_error(self, err_msg):
        self.btn_download.setEnabled(True)
        self.btn_download.setText("Start Download")
        self.log(f"Error resolving YouTube link: {err_msg}")

    def prompt_quality(self, url, save_dir, formats, info):
        self.btn_download.setEnabled(True)
        self.btn_download.setText("Start Download")
        
        if not formats:
            self.log("No specific format choices returned. Triggering best default stream.")
            self.trigger_download(url, save_dir, info.get('title', 'YouTube Video'), 'best', 'mp4')
            return
            
        dialog = QualityDialog(formats, info.get('title', 'YouTube Video'), self)
        if dialog.exec() == QDialog.Accepted:
            selected_fmt = dialog.selected_format_id
            selected_ext = dialog.selected_format_ext
            self.log(f"Selected format [{selected_fmt}] for download.")
            self.trigger_download(url, save_dir, info.get('title', 'YouTube Video'), selected_fmt, selected_ext)

    def trigger_download(self, url, save_dir, name, format_id, ext):
        download_id = str(time.time_ns())
        
        parsed = urlparse(url)
        path = parsed.path
        _, parsed_ext = os.path.splitext(path)
        if not parsed_ext and ext:
            parsed_ext = ext
            
        list_item = QListWidgetItem(self.list_queue)
        item_widget = DownloadListItem(download_id, name, parsed_ext)
        item_widget.pause_clicked.connect(self.toggle_pause)
        item_widget.cancel_clicked.connect(self.cancel_download)
        item_widget.retry_clicked.connect(self.retry_download)
        item_widget.folder_clicked.connect(self.open_completed_folder)
        item_widget.delete_clicked.connect(self.delete_download)
        
        item_widget.setFixedHeight(95)
        list_item.setSizeHint(item_widget.size())
        
        self.list_queue.addItem(list_item)
        self.list_queue.setItemWidget(list_item, item_widget)
        
        threads = self.settings_widget.spin_threads.value()
        speed_lim = self.settings_widget.spin_speed.value()

        worker = DownloadWorker(download_id, url, save_dir, format_id=format_id, ext=ext, num_threads=threads, speed_limit_kb=speed_lim)
        worker.signals.progress.connect(self.update_progress)
        worker.signals.finished.connect(self.download_finished)
        worker.signals.error.connect(self.download_error)
        worker.signals.log.connect(self.handle_worker_log)
        
        self.workers[download_id] = {
            'worker': worker,
            'widget': item_widget,
            'item': list_item,
            'url': url,
            'save_dir': save_dir,
            'format_id': format_id,
            'ext': ext,
            'name': name,
            'file_path': None
        }
        worker.start()
        self.txt_url.clear()

    def toggle_pause(self, download_id):
        if download_id in self.workers:
            data = self.workers[download_id]
            worker = data['worker']
            widget = data['widget']
            if worker.is_paused:
                worker.is_paused = False
                widget.btn_pause.setText("‖")
                self.log(f"Resumed: {data['name']}")
            else:
                worker.is_paused = True
                widget.btn_pause.setText("▶")
                self.log(f"Paused: {data['name']}")

    def cancel_download(self, download_id):
        if download_id in self.workers:
            data = self.workers[download_id]
            worker = data['worker']
            widget = data['widget']
            worker.is_cancelled = True
            worker.terminate()
            widget.lbl_pct.setText("0%")
            widget.lbl_pct.setStyleSheet("color: #ef4444;")
            widget.btn_pause.setEnabled(False)
            widget.btn_cancel.setEnabled(False)
            self.log(f"Cancelled: {data['name']}")

    def retry_download(self, download_id):
        if download_id in self.workers:
            data = self.workers[download_id]
            widget = data['widget']
            widget.btn_retry.setVisible(False)
            widget.btn_pause.setVisible(True)
            widget.btn_pause.setEnabled(True)
            widget.btn_cancel.setEnabled(True)
            widget.lbl_pct.setText("0%")
            widget.lbl_pct.setStyleSheet("color: #f59e0b;")
            
            threads = self.settings_widget.spin_threads.value()
            speed_lim = self.settings_widget.spin_speed.value()

            worker = DownloadWorker(download_id, data['url'], data['save_dir'], format_id=data['format_id'], ext=data['ext'], num_threads=threads, speed_limit_kb=speed_lim)
            worker.signals.progress.connect(self.update_progress)
            worker.signals.finished.connect(self.download_finished)
            worker.signals.error.connect(self.download_error)
            worker.signals.log.connect(self.handle_worker_log)
            self.workers[download_id]['worker'] = worker
            worker.start()

    def delete_download(self, download_id):
        if download_id in self.workers:
            data = self.workers[download_id]
            worker = data['worker']
            file_path = data['file_path']
            if worker.isRunning():
                worker.is_cancelled = True
                worker.terminate()
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                    self.log(f"Deleted file from storage: {file_path}")
                except Exception as e:
                    self.log(f"Could not delete storage file: {e}")
            row = self.list_queue.row(data['item'])
            self.list_queue.takeItem(row)
            del self.workers[download_id]
            self.log(f"Removed item from queue: {data['name']}")

    def open_completed_folder(self, download_id):
        if download_id in self.workers:
            file_path = self.workers[download_id]['file_path']
            if file_path and os.path.exists(file_path):
                if sys.platform == "win32":
                    subprocess.run(['explorer', '/select,', os.path.normpath(file_path)])
                elif sys.platform == "darwin":
                    subprocess.run(['open', '-R', file_path])
                else:
                    subprocess.run(['xdg-open', os.path.dirname(file_path)])

    def handle_worker_log(self, download_id, log_text):
        self.log(log_text)

    def update_progress(self, download_id, percentage, speed, status_text, downloaded_bytes, total_bytes):
        if download_id in self.workers:
            widget = self.workers[download_id]['widget']
            widget.progress_bar.setValue(percentage)
            widget.lbl_pct.setText(f"{percentage}%")
            
            eta_str = "00:00:00"
            if speed > 0 and total_bytes > 0:
                remaining_bytes = total_bytes - downloaded_bytes
                remaining_seconds = int((remaining_bytes / (1024 * 1024)) / speed) if speed > 0 else 0
                eta_str = time.strftime('%H:%M:%S', time.gmtime(remaining_seconds))
                
            size_formatted = widget.lbl_size_pill.text()
            if total_bytes > 0:
                size_formatted = f"⬇ {self.format_bytes_size(total_bytes)}"
            elif downloaded_bytes > 0:
                size_formatted = f"⬇ {self.format_bytes_size(downloaded_bytes)}"
                
            widget.lbl_size_pill.setText(size_formatted)
            widget.lbl_time_pill.setText(eta_str)
            widget.lbl_speed_pill.setText(f"📶 {speed:.1f} MB/s")

    def format_bytes_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def download_finished(self, download_id, file_path):
        if download_id in self.workers:
            data = self.workers[download_id]
            self.workers[download_id]['file_path'] = file_path
            
            widget = data['widget']
            widget.progress_bar.setValue(100)
            widget.lbl_pct.setText("100%")
            widget.lbl_pct.setStyleSheet("color: #10b981;")
            widget.btn_pause.setVisible(False)
            widget.btn_cancel.setVisible(False)
            widget.btn_folder.setVisible(True)
            
            base_name = os.path.basename(file_path)
            widget.raw_file_name = base_name
            widget.elide_filename()
            self.log(f"Finished: {base_name} saved successfully.")
            
            comp_dialog = CompletionDialog(file_path, self)
            comp_dialog.exec()

    def download_error(self, download_id, error_message):
        if download_id in self.workers:
            data = self.workers[download_id]
            widget = data['widget']
            widget.lbl_pct.setText("Err")
            widget.lbl_pct.setStyleSheet("color: #ef4444;")
            widget.btn_pause.setVisible(False)
            widget.btn_cancel.setVisible(False)
            widget.btn_retry.setVisible(True)
            self.log(f"Download failed: {error_message}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
