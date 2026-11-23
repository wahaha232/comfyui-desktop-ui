import json
from pathlib import Path

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
from PySide6.QtGui import QImage

from core.workflow_runner import WorkflowRunner
from ui.generate_tab import GenerateTab
from ui.widgets import ImageDropBox, LabeledSlider
from ui.workers import FunctionWorker


class Img2ImgTab(GenerateTab):
    workflow_name = "img2img"
    tab_key = "img2img"
    default_preset = "沿用原圖"

    def _build_extra_top(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.drop_box = ImageDropBox()
        self.drop_box.image_changed.connect(self._input_changed)
        self.reverse_button = QPushButton("反推目前輸入圖")
        self.reverse_button.setToolTip("用 WD14 標籤模型反推這張圖，結果填入正向提示詞")
        self.reverse_button.clicked.connect(self._reverse_input)
        layout.addWidget(self.drop_box)
        layout.addWidget(self.reverse_button)
        return box

    def _reverse_input(self):
        path = self.drop_box.path()
        if not path:
            self.message.emit("請先選擇輸入圖片")
            return
        tagger = self.settings.get_tab("tagger") or {}
        values = {
            "image": path,
            "model": tagger.get("model") or "wd-v1-4-moat-tagger-v2",
            "threshold": tagger.get("threshold", 0.35),
            "character_threshold": tagger.get("character_threshold", 0.85),
            "exclude_tags": tagger.get("exclude_tags") or "",
        }
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)

        def task():
            return runner.run_text("tagger_wd14", values)

        worker = FunctionWorker(task, self)
        worker.result.connect(self._reverse_done)
        worker.error.connect(lambda text: self.message.emit(f"反推失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda: self.reverse_button.setEnabled(True))
        self.reverse_button.setEnabled(False)
        worker.start()

    def _reverse_done(self, text):
        if text:
            self.positive.setPlainText(text)
            self.message.emit("已把反推結果填入正向提示詞")
        else:
            self.message.emit("沒有得到標籤，請確認圖片或門檻")

    def _build_extra_sliders(self):
        self.denoise_slider = LabeledSlider("重繪幅度", 0.05, 1.0, 0.05, 0.55, decimals=2)
        hint = QLabel("越低越接近原圖")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        self._extra_sliders.addWidget(self.denoise_slider)
        self._extra_sliders.addWidget(hint)

    def _preset_names(self):
        return ["沿用原圖", "512×768", "768×512", "832×1216", "自訂"]

    def _size_selected(self, name):
        super()._size_selected(name)
        if name == "沿用原圖":
            width, height = self._original_size()
            self.size_hint.setText(f"沿用原圖 {width}×{height}（換算為 8 的倍數）")

    def _original_size(self):
        path = self.drop_box.path()
        if path:
            image = QImage(path)
            if not image.isNull():
                return (
                    max(64, int(round(image.width() / 8.0)) * 8),
                    max(64, int(round(image.height() / 8.0)) * 8),
                )
        return 512, 768

    def _current_size(self):
        if self._selected_size_name() == "沿用原圖":
            return self._original_size()
        return super()._current_size()

    def _input_changed(self, path):
        if self._selected_size_name() == "沿用原圖":
            self._size_selected("沿用原圖")

    def set_input_image(self, path):
        self.drop_box.set_image(path)

    def _collect_extra(self, values):
        values["input_image"] = self.drop_box.path()
        values["denoise"] = float(self.denoise_slider.value())

    def _input_sidecar_adult(self):
        path = self.drop_box.path()
        if not path:
            return None
        sidecar = Path(path).with_suffix(".json")
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or "adult" not in data:
            return None
        return bool(data.get("adult"))

    def _output_adult(self, mode):
        source_adult = self._input_sidecar_adult()
        return bool(mode) or bool(source_adult)

    def _sidecar_meta(self):
        return {
            "source_image": self.drop_box.path(),
            "source_adult": self._input_sidecar_adult(),
        }

    def generate(self):
        if not self.drop_box.path():
            self.message.emit("請先選擇輸入圖片")
            return
        super().generate()

    def _default_state(self):
        state = super()._default_state()
        state.update({"size": "沿用原圖", "denoise": 0.55})
        return state

    def _apply_custom_state(self, state):
        super()._apply_custom_state(state)
        self.denoise_slider.set_value(state.get("denoise", 0.55))
        input_image = str(state.get("input_image") or "")
        if input_image:
            if Path(input_image).exists():
                self.drop_box.set_image(input_image)

    def save_state(self):
        super().save_state()
