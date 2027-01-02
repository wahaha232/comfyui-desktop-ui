import os
from pathlib import Path

from PySide6.QtCore import Signal, QUrl
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget

    HAS_MULTIMEDIA = True
except ImportError:
    HAS_MULTIMEDIA = False

from core.workflow_runner import WorkflowRunner
from ui.widgets import CollapsibleCard, ImageDropBox, LabeledSlider
from ui.workers import FunctionWorker, GenerateWorker

FPS = 24
SIZES = [
    ("橫式 1280×704（原生，最清楚）", 1280, 704),
    ("直式 704×1280（原生，最清楚）", 704, 1280),
    ("橫式 832×480（較快）", 832, 480),
    ("直式 480×832（較快）", 480, 832),
]
# 欄位：(ComfyUI 模型資料夾, 顯示名稱, 預設檔名, 自動挑選時檔名要包含的字)
MODELS = {
    "unet": ("diffusion_models", "影片模型", "wan2.2_ti2v_5B_fp16.safetensors", "ti2v"),
    "clip": ("text_encoders", "文字編碼器", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "umt5"),
    "vae": ("vae", "VAE", "wan2.2_vae.safetensors", "wan2.2"),
}


class VideoTab(QWidget):
    message = Signal(str)
    busy_changed = Signal(bool)
    progress_signal = Signal(int, int, str)

    workflow_name = "video_wan22"
    tab_key = "video"

    def __init__(self, client_getter, workflows_dir, settings, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        self.settings = settings
        self.results = []
        self._worker = None
        self._interrupted = False
        self._player = None
        self._available = {}
        self._build()
        self._restore_state()

    def _build(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        left_widget = QWidget()
        left_widget.setFixedWidth(340)
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(QLabel("起始圖片（可不放；放了就是圖生影片）"))
        self.drop_box = ImageDropBox(compact=True)
        left.addWidget(self.drop_box)
        clear_button = QPushButton("不使用圖片")
        clear_button.clicked.connect(self._clear_image)
        left.addWidget(clear_button)
        left.addWidget(QLabel("尺寸"))
        self.size_combo = QComboBox()
        for text, width, height in SIZES:
            self.size_combo.addItem(text, (width, height))
        left.addWidget(self.size_combo)
        self.seconds_slider = LabeledSlider("長度", 1, 5, 1, 3, suffix=" 秒")
        left.addWidget(self.seconds_slider)

        card = CollapsibleCard("進階", expanded=False)
        self.steps_slider = LabeledSlider("步數", 4, 40, 1, 20)
        self.cfg_slider = LabeledSlider("CFG", 1, 10, 0.5, 5, decimals=1)
        card.content_layout.addWidget(self.steps_slider)
        card.content_layout.addWidget(self.cfg_slider)
        card.content_layout.addWidget(QLabel("種子（-1 = 隨機）"))
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(-1, 2**31 - 1)
        self.seed_spin.setValue(-1)
        card.content_layout.addWidget(self.seed_spin)
        self.model_combos = {}
        for key, (_folder, label, default, _hint) in MODELS.items():
            card.content_layout.addWidget(QLabel(label))
            combo = QComboBox()
            combo.addItem(default)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            card.content_layout.addWidget(combo)
            self.model_combos[key] = combo
        left.addWidget(card)
        left.addStretch(1)

        right = QVBoxLayout()
        right.addWidget(QLabel("提示詞（中文或英文都可以）"))
        self.positive = QPlainTextEdit()
        self.positive.setPlaceholderText("描述畫面、動作和鏡頭，例如：一隻橘貓在雨中的霓虹街道慢慢走向鏡頭")
        self.positive.setMaximumHeight(130)
        right.addWidget(self.positive)
        right.addWidget(QLabel("反向提示詞（留空就用內建預設）"))
        self.negative = QPlainTextEdit()
        self.negative.setMaximumHeight(60)
        right.addWidget(self.negative)

        actions = QHBoxLayout()
        self.generate_button = QPushButton("生成影片")
        self.generate_button.clicked.connect(self.generate)
        self.interrupt_button = QPushButton("中斷")
        self.interrupt_button.setEnabled(False)
        self.interrupt_button.clicked.connect(self.interrupt)
        self.open_button = QPushButton("用播放器開啟")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(lambda: self._open(self.results[-1]))
        self.folder_button = QPushButton("開啟資料夾")
        self.folder_button.setEnabled(False)
        self.folder_button.clicked.connect(lambda: self._open(Path(self.results[-1]).parent))
        for button in (
            self.generate_button,
            self.interrupt_button,
            self.open_button,
            self.folder_button,
        ):
            actions.addWidget(button)
        actions.addStretch(1)
        right.addLayout(actions)

        self.result_label = QLabel("完成的影片會在這裡播放")
        right.addWidget(self.result_label)
        if HAS_MULTIMEDIA:
            self.video_widget = QVideoWidget()
            right.addWidget(self.video_widget, 1)
        else:
            right.addStretch(1)

        layout.addWidget(left_widget, 0)
        layout.addLayout(right, 1)

    def _clear_image(self):
        self.drop_box.clear()

    def _open(self, path):
        try:
            os.startfile(str(path))
        except OSError as exc:
            self.message.emit(f"無法開啟：{exc}")

    def reload_models(self):
        client = self.client_getter()

        def task():
            return {key: client._get(f"/models/{spec[0]}") for key, spec in MODELS.items()}

        worker = FunctionWorker(task, self)
        worker.result.connect(self._models_loaded)
        worker.error.connect(lambda text: self.message.emit(f"讀取影片模型失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _models_loaded(self, available):
        self._available = available
        for key, names in available.items():
            _folder, _label, default, hint = MODELS[key]
            combo = self.model_combos[key]
            current = combo.currentText()
            if current not in names:
                matches = [name for name in names if hint in name.lower()]
                current = matches[0] if matches else default
            combo.clear()
            combo.addItems(names if current in names else [current, *names])
            combo.setCurrentText(current)

    def _missing_models(self):
        return [
            f"{MODELS[key][1]}：models\\{MODELS[key][0]}\\{combo.currentText()}"
            for key, combo in self.model_combos.items()
            if key in self._available and combo.currentText() not in self._available[key]
        ]

    def _values(self):
        width, height = self.size_combo.currentData()
        values = {
            "positive": self.positive.toPlainText().strip(),
            "negative": self.negative.toPlainText().strip() or None,
            "input_image": self.drop_box.path() or "",
            "width": width,
            "height": height,
            "length": int(self.seconds_slider.value()) * FPS + 1,
            "steps": int(self.steps_slider.value()),
            "cfg": float(self.cfg_slider.value()),
            "seed": self.seed_spin.value(),
        }
        values.update({key: combo.currentText() for key, combo in self.model_combos.items()})
        return values

    def generate(self):
        if self._worker is not None:
            return
        values = self._values()
        if not values["positive"]:
            self.message.emit("請先輸入提示詞")
            return
        missing = self._missing_models()
        if missing:
            self.message.emit("無法生成，ComfyUI 找不到這些模型：\n" + "\n".join(missing))
            return
        self.save_state()
        self._interrupted = False
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        worker = GenerateWorker(runner, self.workflow_name, values, parent=self)
        worker.progress.connect(self.progress_signal)
        worker.notice.connect(self.message)
        worker.finished_ok.connect(self._done)
        worker.failed.connect(self._failed)
        worker.finished.connect(self._finished)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        self.result_label.setText("生成中，影片需要較長時間…")
        worker.start()

    def interrupt(self):
        if self._worker is not None:
            self._interrupted = True
            self.message.emit("正在中斷…")
            self._worker.request_interrupt()

    def running_jobs(self):
        if self._worker is None:
            return []
        return [{"label": "影片生成", "cancel": self.interrupt, "worker": self._worker}]

    def _done(self, paths):
        if not paths:
            self._failed("生成失敗：ComfyUI 沒有輸出影片")
            return
        self.results.extend(paths)
        self.open_button.setEnabled(True)
        self.folder_button.setEnabled(True)
        self.result_label.setText(paths[-1])
        self.message.emit(f"影片完成：{Path(paths[-1]).name}")
        self._play(paths[-1])

    def _failed(self, text):
        self.result_label.setText("已中斷" if self._interrupted else "沒有完成")
        self.message.emit(text)

    def _finished(self):
        self._worker = None
        self._set_busy(False)

    def _set_busy(self, busy):
        self.generate_button.setEnabled(not busy)
        self.interrupt_button.setEnabled(busy)
        self.busy_changed.emit(busy)

    def _play(self, path):
        if not HAS_MULTIMEDIA:
            return
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoOutput(self.video_widget)
            self._player.setLoops(QMediaPlayer.Infinite)
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
        self.positive.setPlainText(str(state.get("positive") or ""))
        self.negative.setPlainText(str(state.get("negative") or ""))
        sizes = [(width, height) for _text, width, height in SIZES]
        saved = (state.get("width"), state.get("height"))
        self.size_combo.setCurrentIndex(sizes.index(saved) if saved in sizes else 0)
        try:
            length = int(state.get("length") or 73)
        except (TypeError, ValueError):
            length = 73
        self.seconds_slider.set_value(max(1, (length - 1) // FPS))
        self.steps_slider.set_value(state.get("steps") or 20)
        self.cfg_slider.set_value(state.get("cfg") or 5)
        self.seed_spin.setValue(int(state.get("seed", -1)))
        for key, combo in self.model_combos.items():
            if state.get(key):
                combo.setItemText(0, str(state[key]))
        image = str(state.get("input_image") or "")
        if image and Path(image).exists():
            self.drop_box.set_image(image)

    def save_state(self):
        self.settings.set_tab(self.tab_key, self._values())
        try:
            self.settings.save()
        except OSError as exc:
            self.message.emit(f"無法儲存設定：{exc}")
