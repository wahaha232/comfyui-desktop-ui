from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

THEME_LABELS = {
    "dark": "深色",
    "light": "淺色",
}


class SettingsTab(QWidget):
    saved = Signal()
    theme_changed = Signal(str)
    comfy_url_changed = Signal(str)

    def __init__(self, settings, base_dir, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.base_dir = Path(base_dir)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.url_edit = QLineEdit(str(settings.get("comfy_url", "")))
        form.addRow("ComfyUI 網址", self.url_edit)

        out_row = QHBoxLayout()
        self.output_edit = QLineEdit(str(settings.get("output_dir", "")))
        browse = QPushButton("瀏覽")
        browse.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, 1)
        out_row.addWidget(browse)
        form.addRow("輸出資料夾", out_row)

        self.theme_combo = QComboBox()
        self._theme_keys = ["dark", "light"]
        for key in self._theme_keys:
            self.theme_combo.addItem(THEME_LABELS[key], key)
        current = str(settings.get("theme", "dark"))
        if current in self._theme_keys:
            self.theme_combo.setCurrentIndex(self._theme_keys.index(current))
        form.addRow("外觀主題", self.theme_combo)

        self.translate_check = QCheckBox("自動翻譯中文提示詞（需網路）")
        self.translate_check.setChecked(bool(settings.get("auto_translate", False)))
        translate_hint = QLabel(
            "開啟後，含中文的提示詞會送到外部翻譯服務（MyMemory / Google）再生成。"
        )
        translate_hint.setWordWrap(True)
        translate_box = QVBoxLayout()
        translate_box.addWidget(self.translate_check)
        translate_box.addWidget(translate_hint)
        form.addRow("翻譯", translate_box)

        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.save_button = QPushButton("儲存")
        self.save_button.clicked.connect(self.save)
        log_button = QPushButton("開啟 log 資料夾")
        log_button.clicked.connect(self._open_logs)
        buttons.addWidget(self.save_button)
        buttons.addWidget(log_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        layout.addStretch(1)

        self.theme_combo.currentIndexChanged.connect(self._theme_selected)

    def _browse_output(self):
        path = QFileDialog.getExistingDirectory(
            self, "選擇輸出資料夾", self.output_edit.text() or str(self.base_dir)
        )
        if path:
            self.output_edit.setText(path)

    def _open_logs(self):
        logs = self.base_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs)))

    def _theme_selected(self, index):
        key = self.theme_combo.itemData(index) or "dark"
        self.settings.set("theme", key)
        self.settings.save()
        self.theme_changed.emit(key)

    def save(self):
        old_url = str(self.settings.get("comfy_url", ""))
        url = self.url_edit.text().strip() or old_url
        if url != self.url_edit.text().strip():
            self.url_edit.setText(url)
        self.settings.set("comfy_url", url)
        self.settings.set("output_dir", self.output_edit.text().strip())
        self.settings.set("auto_translate", self.translate_check.isChecked())
        self.settings.save()
        if url != old_url:
            self.comfy_url_changed.emit(url)
        self.hint.setText("已儲存到 config.local.json")
        self.saved.emit()
