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

from ui.widgets import CollapsibleCard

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
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        connection = CollapsibleCard("連線", expanded=True)
        connection_form = QFormLayout()
        self.url_edit = QLineEdit(str(settings.get("comfy_url", "")))
        connection_form.addRow("ComfyUI 網址", self.url_edit)
        connection.content_layout.addLayout(connection_form)
        layout.addWidget(connection)

        paths = CollapsibleCard("路徑", expanded=True)
        out_row = QHBoxLayout()
        self.output_edit = QLineEdit(str(settings.get("output_dir", "")))
        browse = QPushButton("瀏覽")
        browse.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, 1)
        out_row.addWidget(browse)
        paths.content_layout.addLayout(out_row)
        log_row = QHBoxLayout()
        log_button = QPushButton("開啟 log 資料夾")
        log_button.clicked.connect(self._open_logs)
        log_row.addWidget(log_button)
        log_row.addStretch(1)
        paths.content_layout.addLayout(log_row)
        layout.addWidget(paths)

        appearance = CollapsibleCard("外觀", expanded=True)
        appearance_form = QFormLayout()
        self.theme_combo = QComboBox()
        self._theme_keys = ["dark", "light"]
        for key in self._theme_keys:
            self.theme_combo.addItem(THEME_LABELS[key], key)
        current = str(settings.get("theme", "dark"))
        if current in self._theme_keys:
            self.theme_combo.setCurrentIndex(self._theme_keys.index(current))
        appearance_form.addRow("外觀主題", self.theme_combo)
        appearance.content_layout.addLayout(appearance_form)
        layout.addWidget(appearance)

        tray_card = CollapsibleCard("視窗與通知", expanded=True)
        self.minimize_check = QCheckBox("關閉視窗時縮到系統匣")
        self.minimize_check.setChecked(bool(settings.get("minimize_to_tray", False)))
        self.notify_check = QCheckBox("完成時顯示系統匣通知")
        self.notify_check.setChecked(bool(settings.get("notify_on_done", True)))
        tray_card.content_layout.addWidget(self.minimize_check)
        tray_card.content_layout.addWidget(self.notify_check)
        layout.addWidget(tray_card)

        translate = CollapsibleCard("翻譯", expanded=True)
        self.translate_check = QCheckBox("自動翻譯中文提示詞（需網路）")
        self.translate_check.setChecked(bool(settings.get("auto_translate", False)))
        translate.content_layout.addWidget(self.translate_check)
        translate_hint = QLabel(
            "開啟後，含中文的提示詞會送到外部翻譯服務（MyMemory / Google）再生成。"
        )
        translate_hint.setWordWrap(True)
        translate.content_layout.addWidget(translate_hint)
        layout.addWidget(translate)

        models = CollapsibleCard("模型清單", expanded=False)
        adult_patterns = ", ".join(settings.get("adult_models") or []) or "（未設定）"
        excluded = ", ".join(settings.get("exclude_models") or []) or "（未設定）"
        models.content_layout.addWidget(QLabel(f"成人模型：{adult_patterns}"))
        models.content_layout.addWidget(QLabel(f"排除模型：{excluded}"))
        models_hint = QLabel("要修改清單請編輯 config.json 的 adult_models／exclude_models。")
        models_hint.setWordWrap(True)
        models_hint.setStyleSheet("color: gray; font-size: 11px;")
        models.content_layout.addWidget(models_hint)
        layout.addWidget(models)

        buttons = QHBoxLayout()
        self.save_button = QPushButton("儲存")
        self.save_button.setProperty("primary", True)
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(self.save_button)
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
        self.settings.set("minimize_to_tray", self.minimize_check.isChecked())
        self.settings.set("notify_on_done", self.notify_check.isChecked())
        self.settings.save()
        if url != old_url:
            self.comfy_url_changed.emit(url)
        self.hint.setText("已儲存到 config.local.json")
        self.saved.emit()
