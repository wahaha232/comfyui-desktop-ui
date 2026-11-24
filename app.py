import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from core.settings import Settings
from ui.main_window import MainWindow
from ui.theme import apply_theme


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("ComfyUI 桌面版")
    settings = Settings()
    apply_theme(app, str(settings.get("theme", "dark")))
    window = MainWindow(app, settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
