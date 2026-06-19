import sys
from PySide6.QtCore import QCoreApplication, QThread, Signal
import yt_dlp

class FormatFetcher(QThread):
    finished = Signal(list, dict)
    error = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        print("Thread started")
        try:
            ydl_opts = {
                'quiet': False,
                'no_warnings': False,
                'noplaylist': True,
                'socket_timeout': 10
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                print("Calling extract_info...")
                info = ydl.extract_info(self.url, download=False)
                print("extract_info done")
                self.finished.emit([], info)
        except Exception as e:
            print("Thread error:", e)
            self.error.emit(str(e))

app = QCoreApplication(sys.argv)
fetcher = FormatFetcher("https://www.youtube.com/watch?v=1mZhwXMI8vc&list=RDMM&index=3")
fetcher.finished.connect(lambda a, b: (print("Finished Signal"), app.quit()))
fetcher.error.connect(lambda e: (print("Error Signal:", e), app.quit()))
fetcher.start()
sys.exit(app.exec())
