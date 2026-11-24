from pathlib import Path

from PySide6.QtCore import Signal, QThread
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.workflow_runner import WorkflowRunner
from ui.widgets import CollapsibleCard, ImageDropBox, LabeledSlider
from ui.workers import FunctionWorker, friendly_error

WORKFLOW = "tagger_wd14"
DEFAULT_MODELS = [
    "wd-eva02-large-tagger-v3",
    "wd-vit-tagger-v3",
    "wd-swinv2-tagger-v3",
    "wd-convnext-tagger-v3",
    "wd-v1-4-moat-tagger-v2",
    "wd-v1-4-convnextv2-tagger-v2",
    "wd-v1-4-convnext-tagger-v2",
    "wd-v1-4-convnext-tagger",
    "wd-v1-4-vit-tagger-v2",
    "wd-v1-4-swinv2-tagger-v2",
    "wd-v1-4-vit-tagger",
]
DEFAULTS = {"model": "wd-v1-4-moat-tagger-v2", "threshold": 0.35, "character_threshold": 0.85}


class TaggerWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, runner, values, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.values = values

    def interrupt(self):
        try:
            self.runner.client.interrupt()
        except Exception:
            pass

    def run(self):
        try:
            text = self.runner.run_text(WORKFLOW, self.values)
        except Exception as exc:
            self.failed.emit(friendly_error(exc))
            return
        self.ok.emit(text)


class TaggerTab(QWidget):
    message = Signal(str)
    send_to_txt2img = Signal(str, bool)
    send_to_img2img = Signal(str, str)

    tab_key = "tagger"

    def __init__(self, client_getter, workflows_dir, settings, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        self.settings = settings
        self._worker = None
        self._build()
        self._restore_state()
        self.reload_models()

    def _build(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        left.addWidget(QLabel("輸入圖片"))
        self.drop_box = ImageDropBox()
        self.drop_box.image_changed.connect(lambda _p: self._save_state())
        left.addWidget(self.drop_box)

        params = CollapsibleCard("參數", expanded=True)
        box, self.model_combo = self._labeled_combo("模型")
        params.content_layout.addWidget(box)
        self.threshold_slider = LabeledSlider(
            "門檻", 0.05, 0.95, 0.05, DEFAULTS["threshold"], decimals=2
        )
        self.character_slider = LabeledSlider(
            "角色門檻", 0.05, 0.95, 0.05, DEFAULTS["character_threshold"], decimals=2
        )
        params.content_layout.addWidget(self.threshold_slider)
        params.content_layout.addWidget(self.character_slider)
        params.content_layout.addWidget(QLabel("排除標籤（逗號分隔）"))
        self.exclude_edit = QLineEdit()
        self.exclude_edit.setPlaceholderText("例如：watermark, text")
        params.content_layout.addWidget(self.exclude_edit)
        left.addWidget(params)
        left.addStretch(1)

        right = QVBoxLayout()
        actions = QHBoxLayout()
        self.run_button = QPushButton("反推")
        self.run_button.clicked.connect(self.generate)
        self.interrupt_button = QPushButton("中斷")
        self.interrupt_button.setEnabled(False)
        self.interrupt_button.clicked.connect(self.interrupt)
        actions.addWidget(self.run_button)
        actions.addWidget(self.interrupt_button)
        actions.addStretch(1)
        right.addLayout(actions)

        result_card = CollapsibleCard("標籤結果（可編輯）", expanded=True)
        self.result_edit = QPlainTextEdit()
        self.result_edit.setPlaceholderText("反推結果會出現在這裡")
        result_card.content_layout.addWidget(self.result_edit, 1)
        row = QHBoxLayout()
        copy_button = QPushButton("複製")
        copy_button.clicked.connect(self._copy)
        self.to_txt_button = QPushButton("送到文生圖")
        self.to_txt_button.clicked.connect(self._choose_txt_mode)
        self.to_img_button = QPushButton("送到圖生圖")
        self.to_img_button.clicked.connect(self._send_img2img)
        row.addWidget(copy_button)
        row.addWidget(self.to_txt_button)
        row.addWidget(self.to_img_button)
        row.addStretch(1)
        result_card.content_layout.addLayout(row)
        right.addWidget(result_card, 1)

        layout.addWidget(left_widget, 0)
        layout.addLayout(right, 1)
        left_widget.setFixedWidth(320)

    @staticmethod
    def _labeled_combo(text):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(text))
        combo = QComboBox()
        layout.addWidget(combo)
        return box, combo

    def reload_models(self):
        def task():
            info = self.client_getter()._get("/object_info/WD14Tagger%7Cpysssss", timeout=30)
            node = (info or {}).get("WD14Tagger|pysssss") or {}
            spec = ((node.get("input") or {}).get("required") or {}).get("model") or []
            options = spec[0] if spec and isinstance(spec[0], list) else None
            return options or DEFAULT_MODELS

        worker = FunctionWorker(task, self)
        worker.result.connect(self._models_loaded)
        worker.error.connect(lambda _text: None)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _models_loaded(self, names):
        current = self.model_combo.currentText() or DEFAULTS["model"]
        self.model_combo.clear()
        self.model_combo.addItems(list(names or DEFAULT_MODELS))
        index = self.model_combo.findText(current)
        if index < 0:
            index = self.model_combo.findText(DEFAULTS["model"])
        self.model_combo.setCurrentIndex(max(0, index))

    def _values(self):
        return {
            "image": self.drop_box.path(),
            "model": self.model_combo.currentText() or DEFAULTS["model"],
            "threshold": float(self.threshold_slider.value()),
            "character_threshold": float(self.character_slider.value()),
            "exclude_tags": self.exclude_edit.text().strip(),
        }

    def set_image(self, path):
        self.drop_box.set_image(path)

    def caption_image(self, path):
        self.drop_box.set_image(path)
        self.generate()

    def generate(self):
        if self._worker is not None:
            self.message.emit("正在反推中，請先等待或按中斷")
            return
        values = self._values()
        if not values["image"]:
            self.message.emit("請先選擇圖片")
            return
        self._save_state()
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        worker = TaggerWorker(runner, values, self)
        worker.ok.connect(self._done)
        worker.failed.connect(self._failed)
        worker.finished.connect(lambda w=worker: self._finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        worker.start()

    def interrupt(self):
        if self._worker is not None:
            self.message.emit("正在中斷…")
            self._worker.interrupt()

    def _done(self, text):
        self.result_edit.setPlainText(text)
        if text:
            self.message.emit("反推完成")
        else:
            self.message.emit("沒有得到標籤，請確認圖片或門檻")

    def _failed(self, text):
        self.message.emit(text)

    def _finished(self, worker):
        if worker is self._worker:
            self._worker = None
            self._set_busy(False)

    def _set_busy(self, busy):
        self.run_button.setEnabled(not busy)
        self.interrupt_button.setEnabled(busy)

    def _copy(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有可複製的標籤")
            return
        QGuiApplication.clipboard().setText(text)
        self.message.emit("已複製標籤")

    def _choose_txt_mode(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有標籤可以送出")
            return
        menu = QMenu(self)
        overwrite = menu.addAction("覆蓋正向提示詞")
        append = menu.addAction("附加到正向提示詞")
        chosen = menu.exec(self.to_txt_button.mapToGlobal(self.to_txt_button.rect().bottomLeft()))
        if chosen is overwrite:
            self.send_to_txt2img.emit(text, False)
        elif chosen is append:
            self.send_to_txt2img.emit(text, True)

    def _send_img2img(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有標籤可以送出")
            return
        self.send_to_img2img.emit(text, self.drop_box.path() or "")

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
        self.model_combo.addItem(str(state.get("model") or DEFAULTS["model"]))
        self.threshold_slider.set_value(state.get("threshold", DEFAULTS["threshold"]))
        self.character_slider.set_value(
            state.get("character_threshold", DEFAULTS["character_threshold"])
        )
        self.exclude_edit.setText(str(state.get("exclude_tags") or ""))
        path = str(state.get("image") or "")
        if path and Path(path).exists():
            self.drop_box.set_image(path)

    def _save_state(self):
        values = self._values()
        values["model"] = self.model_combo.currentText() or DEFAULTS["model"]
        self.settings.set_tab(self.tab_key, values)
        try:
            self.settings.save()
        except OSError:
            pass

    def save_state(self):
        self._save_state()
