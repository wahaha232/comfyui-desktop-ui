import json
import time
from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage

from core.workflow_runner import WorkflowRunner
from ui.generate_tab import GenerateTab
from ui.widgets import ImageDropBox, ImagePreview, LabeledSlider, MaskCanvas
from ui.workers import FunctionWorker


class Img2ImgTab(GenerateTab):
    tab_key = "img2img"
    default_preset = "沿用原圖"

    def _build_extra_top(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.drop_box = ImageDropBox(compact=True)
        self.drop_box.image_changed.connect(self._input_changed)
        self.reverse_button = QPushButton("反推目前輸入圖")
        self.reverse_button.setToolTip("用 WD14 標籤模型反推這張圖，結果填入正向提示詞")
        self.reverse_button.clicked.connect(self._reverse_input)
        layout.addWidget(self.drop_box)
        layout.addWidget(self.reverse_button)
        self.inpaint_check = QCheckBox("局部重繪（先畫遮罩）")
        self.inpaint_check.setToolTip("打開後在圖上畫遮罩，生成時只重繪白色區域")
        self.inpaint_check.toggled.connect(self._inpaint_toggled)
        layout.addWidget(self.inpaint_check)

        self.inpaint_tools = QWidget()
        tools = QVBoxLayout(self.inpaint_tools)
        tools.setContentsMargins(0, 0, 0, 0)
        self.brush_slider = LabeledSlider("筆刷大小", 5, 200, 1, 60, decimals=0)
        self.brush_slider.valueChanged.connect(self._brush_changed)
        tools.addWidget(self.brush_slider)
        tool_row = QHBoxLayout()
        self.eraser_button = QPushButton("橡皮擦")
        self.eraser_button.setCheckable(True)
        self.eraser_button.toggled.connect(self._eraser_toggled)
        clear_button = QPushButton("清除")
        clear_button.clicked.connect(lambda: self.mask_canvas.clear_mask())
        invert_button = QPushButton("反轉")
        invert_button.clicked.connect(lambda: self.mask_canvas.invert_mask())
        tool_row.addWidget(self.eraser_button)
        tool_row.addWidget(clear_button)
        tool_row.addWidget(invert_button)
        tool_row.addStretch(1)
        tools.addLayout(tool_row)
        self.mask_canvas = MaskCanvas()
        self.mask_canvas.setMinimumHeight(300)
        tools.addWidget(self.mask_canvas)
        self.inpaint_tools.setVisible(False)
        layout.addWidget(self.inpaint_tools)
        return box

    def _inpaint_toggled(self, checked):
        self.inpaint_tools.setVisible(checked)
        if checked:
            path = self.drop_box.path()
            if path:
                self.mask_canvas.set_image(path)
            self.message.emit("局部重繪：在圖上畫要重繪的地方（白色＝重繪）")
        self.mask_canvas.set_eraser(self.eraser_button.isChecked())
        self.mask_canvas.set_brush_size(self.brush_slider.value())

    def _brush_changed(self, value):
        self.mask_canvas.set_brush_size(value)

    def _eraser_toggled(self, checked):
        self.mask_canvas.set_eraser(checked)

    @property
    def workflow_name(self):
        if getattr(self, "inpaint_check", None) is not None and self.inpaint_check.isChecked():
            return "inpaint"
        return "img2img"

    def generate(self):
        if not self.drop_box.path():
            self.message.emit("請先選擇輸入圖片")
            return
        if self.inpaint_check.isChecked() and not self.mask_canvas.has_mask():
            self.message.emit("請先在圖上畫遮罩")
            return
        if not self.positive.toPlainText().strip():
            default = str(self.settings.get("img2img_default_prompt") or "").strip()
            if default:
                self.positive.setPlainText(default)
                self.message.emit(f"未提供提示詞，使用預設提示詞：{default}")
        super().generate()

    def _mask_path(self):
        out_dir = Path(self.settings.values.get("output_dir") or "") / ".masks"
        stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"
        return out_dir / f"mask_{stamp}.png"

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
        return ["沿用原圖", "2:3", "3:2", "1:1", "自訂"]

    def _build_preview_top(self):
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.compare_group = QButtonGroup(self)
        self.compare_group.setExclusive(True)
        self.compare_buttons = {}
        for name in ("結果", "對照"):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setMinimumHeight(26)
            button.clicked.connect(lambda _=False, n=name: self._compare_selected(n))
            self.compare_group.addButton(button)
            self.compare_buttons[name] = button
            row.addWidget(button)
        self.compare_buttons["結果"].setChecked(True)
        row.addStretch(1)
        return box

    def _after_build(self):
        self.compare_page = QWidget()
        layout = QHBoxLayout(self.compare_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.compare_input = ImagePreview(placeholder="原圖")
        self.compare_result = ImagePreview(placeholder="結果")
        layout.addWidget(self.compare_input, 1)
        layout.addWidget(self.compare_result, 1)
        self.view_stack.addWidget(self.compare_page)

    def _compare_selected(self, name):
        if name == "對照":
            self.view_stack.setCurrentWidget(self.compare_page)
            path = self.drop_box.path()
            if path:
                self.compare_input.set_image(path)
            current = self._current_path()
            if current:
                self.compare_result.set_image(current)
        else:
            self.view_stack.setCurrentWidget(self.preview_pane)

    def _on_path_shown(self, path):
        if hasattr(self, "compare_result"):
            self.compare_result.set_image(path)
            if self.compare_buttons["對照"].isChecked():
                input_path = self.drop_box.path()
                if input_path:
                    self.compare_input.set_image(input_path)

    def _size_selected(self, name):
        super()._size_selected(name)
        if name == "沿用原圖":
            width, height = self._original_size()
            self.size_hint.setText(f"沿用原圖 {width}×{height}（換算為 8 的倍數）")
        elif name in ("2:3", "3:2", "1:1"):
            path = self.drop_box.path()
            if path:
                image = QImage(path)
                if not image.isNull():
                    width, height = self._current_size()
                    source_ratio = image.width() / max(1, image.height())
                    target_ratio = width / max(1, height)
                    if abs(source_ratio - target_ratio) > 0.01:
                        self.size_hint.setText(
                            f"{width}×{height}（會裁切成 {name}）"
                        )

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
        if getattr(self, "mask_canvas", None) is not None and self.inpaint_check.isChecked():
            self.mask_canvas.set_image(path)
        if hasattr(self, "compare_input"):
            self.compare_input.set_image(path)
        if self._selected_size_name() == "沿用原圖":
            self._size_selected("沿用原圖")

    def set_input_image(self, path):
        self.drop_box.set_image(path)

    def _collect_extra(self, values):
        values["input_image"] = self.drop_box.path()
        values["denoise"] = float(self.denoise_slider.value())
        if self.inpaint_check.isChecked():
            mask_file = self._mask_path()
            size = self.mask_canvas.image_size()
            target = size
            if not size.isEmpty():
                width = max(8, int(size.width()) // 8 * 8)
                height = max(8, int(size.height()) // 8 * 8)
                target = QSize(width, height)
                values["width"] = width
                values["height"] = height
                if target != size:
                    scaled = QImage(values["input_image"])
                    if not scaled.isNull():
                        scaled_file = Path(mask_file).with_name(f"{Path(mask_file).stem}_input.png")
                        scaled_file.parent.mkdir(parents=True, exist_ok=True)
                        if scaled.scaled(target, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).save(str(scaled_file), "PNG"):
                            values["input_image"] = str(scaled_file)
            mask_path = self.mask_canvas.export_mask(mask_file, size=target)
            if mask_path:
                values["mask_image"] = mask_path
                values["denoise"] = 1.0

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

