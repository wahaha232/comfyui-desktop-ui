import os
import sys
import time
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from core.settings import Settings
from ui.main_window import MainWindow
from ui.theme import apply_theme


def _selftest(window, app):
    from PySide6.QtCore import QTimer

    status = Path(os.environ["COMFYUI_DESKTOP_SELFTEST"])
    tab = window.txt2img_tab
    deadline = time.time() + 300

    def report(ok, path=""):
        try:
            status.write_text(json.dumps({"ok": ok, "path": path}), encoding="utf-8")
        except OSError:
            pass
        app.exit(0 if ok else 1)

    def check_done():
        if tab._worker is None and tab.results:
            report(True, tab.results[-1])
            return
        if time.time() > deadline:
            report(False)
            return
        QTimer.singleShot(500, check_done)

    def start():
        if tab.model_combo.count() == 0:
            if time.time() > deadline:
                report(False)
                return
            QTimer.singleShot(500, start)
            return
        tab.positive.setPlainText("a cat")
        tab.negative.setPlainText("lowres")
        tab.steps_slider.set_value(4)
        tab.count_spin.setValue(1)
        tab.generate()
        QTimer.singleShot(1000, check_done)

    QTimer.singleShot(500, start)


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
    if os.environ.get("COMFYUI_DESKTOP_SELFTEST"):
        _selftest(window, app)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
