import json
import random
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIntValidator
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.sidecar import write_sidecar
from core.translator import Translator
from core.workflow_runner import WorkflowRunner
from ui.widgets import ImagePreview, LabeledSlider, ThumbStrip
from ui.workers import FunctionWorker, GenerateWorker

FALLBACK_OBJECT_INFO = {
    "sampler_name": ["euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde", "ddim"],
    "scheduler": ["normal", "karras", "exponential", "sgm_uniform", "simple"],
}


def lora_fits(lora, is_xl):
    name = str((lora or {}).get("name") if isinstance(lora, dict) else lora or "").lower()
    if "sdxl" in name or "pony" in name or "illustrious" in name:
        return is_xl
    if "sd15" in name or "sd_15" in name:
        return not is_xl
    return True


class GenerateTab(QWidget):
    progress_signal = Signal(int, int, str)
    busy_changed = Signal(bool)
    message = Signal(str)
    send_to_img2img = Signal(str)
    send_to_face = Signal(str)
    send_to_caption = Signal(str)

    workflow_name = "txt2img"
    tab_key = "txt2img"
    default_preset = "512?768"
    auto_upscale_supported = False
    supports_styles = False

    def __init__(self, client_getter, workflows_dir, settings, adult_getter, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        self.settings = settings
        self.adult_getter = adult_getter
        self.results = []
        self._adult_by_path = {}
        self._worker = None
        self._remaining = 0
        self._interrupted = False
        self._last_seed = None
        self._upscale_workers = set()
        self.translator = Translator()
        self._style_queue = []
        self._style_active = False
        self._style_total = 0
        self._style_done = 0
        self._build()
        self._restore_state()
        QTimer.singleShot(0, self.reload_models)
        QTimer.singleShot(50, self.reload_object_info)

    def _build(self):
        main = QHBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left_scroll.setWidget(left_widget)
        left_scroll.setMinimumWidth(360)

        left.addLayout(self._preset_row())
        left.addLayout(self._model_row())
        left.addWidget(self._build_extra_top())
        left.addWidget(QLabel("正向提示詞"))
        self.positive = QPlainTextEdit()
        self.positive.setPlaceholderText("描述想要生成的內容")
        self.positive.setFixedHeight(84)
        left.addWidget(self.positive)
        left.addWidget(QLabel("反向提示詞"))
        self.negative = QPlainTextEdit()
        self.negative.setPlaceholderText("不想出現的內容")
        self.negative.setFixedHeight(60)
        left.addWidget(self.negative)

        sampler_row = QHBoxLayout()
        self.sampler_combo = QComboBox()
        self.scheduler_combo = QComboBox()
        sampler_row.addWidget(self._labeled("取樣器", self.sampler_combo))
        sampler_row.addWidget(self._labeled("排程器", self.scheduler_combo))
        left.addLayout(sampler_row)

        sliders = QHBoxLayout()
        self.steps_slider = LabeledSlider("步數", 1, 60, 1, 25, decimals=0)
        self.cfg_slider = LabeledSlider("CFG", 1, 15, 0.5, 7, decimals=1)
        sliders.addWidget(self.steps_slider)
        sliders.addWidget(self.cfg_slider)
        left.addLayout(sliders)

        self._extra_sliders = QVBoxLayout()
        left.addLayout(self._extra_sliders)
        self._build_extra_sliders()

        left.addWidget(self._size_group())
        left.addLayout(self._seed_row())
        left.addLayout(self._count_row())
        if self.auto_upscale_supported:
            auto_row = QHBoxLayout()
            self.auto_upscale_check = QCheckBox("生成後自動放大")
            self.auto_upscale_check.setChecked(False)
            self.auto_upscale_combo = QComboBox()
            for ratio in (1.5, 2.0, 4.0):
                self.auto_upscale_combo.addItem(f"{ratio:g} 倍", ratio)
            self.auto_upscale_combo.setCurrentIndex(1)
            auto_row.addWidget(self.auto_upscale_check)
            auto_row.addWidget(self.auto_upscale_combo)
            auto_row.addStretch(1)
            left.addLayout(auto_row)

        self.loras_layout = QVBoxLayout()
        left.addLayout(self.loras_layout)
        self.lora_button = QPushButton(qta.icon("mdi6.plus"), "加入 LoRA")
        self.lora_button.clicked.connect(lambda: self._add_lora_row())
        left.addWidget(self.lora_button)
        self._lora_rows = []
        self._lora_names = []
        left.addStretch(1)

        buttons = QHBoxLayout()
        self.generate_button = QPushButton(qta.icon("mdi6.play"), "產生")
        self.generate_button.setDefault(True)
        self.generate_button.clicked.connect(self.generate)
        self.styles_button = QPushButton(qta.icon("mdi6.palette-swatch"), "全模型批次")
        self.styles_button.setToolTip("用所有 checkpoint 各產一張（與 TG /styles 相同）")
        self.styles_button.clicked.connect(self.generate_styles)
        self.styles_button.setVisible(self.supports_styles)
        self.interrupt_button = QPushButton(qta.icon("mdi6.stop"), "中止")
        self.interrupt_button.setEnabled(False)
        self.interrupt_button.clicked.connect(self.interrupt)
        buttons.addWidget(self.generate_button, 2)
        buttons.addWidget(self.styles_button, 1)
        buttons.addWidget(self.interrupt_button, 1)
        left.addLayout(buttons)

        right = QVBoxLayout()
        self.preview = ImagePreview()
        self.thumbs = ThumbStrip()
        self.thumbs.selected_path.connect(self._show_path)
        right.addWidget(self.preview, 1)
        right.addWidget(self.thumbs)
        right.addLayout(self._result_buttons())

        main.addWidget(left_scroll, 5)
        main.addLayout(right, 7)

    def _labeled(self, text, widget):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(text))
        layout.addWidget(widget)
        return box

    def _fill_lora_combo(self, combo, preferred=None):
        current = preferred if preferred is not None else combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._lora_names)
        index = combo.findText(current)
        if index < 0 and self._lora_names:
            index = 0
        combo.setCurrentIndex(max(0, index))
        combo.blockSignals(False)

    def _add_lora_row(self, state=None):
        state = state or {}
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        enabled = QCheckBox()
        enabled.setChecked(bool(state.get("enabled", True)))
        combo = QComboBox()
        combo.setMinimumWidth(150)
        self._fill_lora_combo(combo)
        name = str(state.get("name") or "")
        if name:
            index = combo.findText(name)
            if index >= 0:
                combo.setCurrentIndex(index)
        strength = QSlider(Qt.Horizontal)
        strength.setRange(-200, 200)
        strength.setValue(int(round(float(state.get("strength_model", 1.0)) * 100)))
        value_label = QLabel("%.2f" % (strength.value() / 100.0))
        value_label.setMinimumWidth(44)
        strength.valueChanged.connect(
            lambda value, label=value_label: label.setText("%.2f" % (value / 100.0))
        )
        remove = QPushButton("×")
        remove.setFixedWidth(26)
        row.addWidget(enabled)
        row.addWidget(combo, 1)
        row.addWidget(strength, 1)
        row.addWidget(value_label)
        row.addWidget(remove)
        self.loras_layout.addWidget(row_widget)
        entry = {
            "widget": row_widget,
            "enabled": enabled,
            "combo": combo,
            "strength": strength,
            "label": value_label,
            "name": name,
        }
        remove.clicked.connect(lambda _checked=False, item=entry: self._remove_lora_row(item))
        self._lora_rows.append(entry)
        return entry

    def _remove_lora_row(self, entry):
        if entry in self._lora_rows:
            self._lora_rows.remove(entry)
            entry["widget"].setParent(None)
            entry["widget"].deleteLater()

    def _clear_lora_rows(self):
        for entry in list(self._lora_rows):
            entry["widget"].setParent(None)
            entry["widget"].deleteLater()
        self._lora_rows = []

    def _lora_values(self):
        values = []
        for entry in self._lora_rows:
            name = entry["combo"].currentText().strip()
            if not name:
                continue
            weight = entry["strength"].value() / 100.0
            values.append(
                {
                    "name": name,
                    "strength_model": weight,
                    "strength_clip": weight,
                    "enabled": entry["enabled"].isChecked(),
                }
            )
        return values

    def _preset_row(self):
        row = QHBoxLayout()
        row.addWidget(QLabel("預設組"))
        self.preset_combo = QComboBox()
        self.preset_combo.setEditable(False)
        self.preset_combo.activated.connect(self._load_preset)
        row.addWidget(self.preset_combo, 1)
        save = QPushButton("儲存")
        save.setToolTip("把目前參數存成預設組")
        save.clicked.connect(self._save_preset)
        delete = QPushButton("刪除")
        delete.clicked.connect(self._delete_preset)
        row.addWidget(save)
        row.addWidget(delete)
        self._reload_presets()
        return row

    def _preset_store(self):
        presets = self.settings.values.get("presets")
        if not isinstance(presets, dict):
            presets = {}
            self.settings.values["presets"] = presets
        return presets

    def _tab_presets(self):
        store = self._preset_store()
        bucket = store.get(self.tab_key)
        if not isinstance(bucket, dict):
            bucket = {}
            store[self.tab_key] = bucket
        return bucket

    def _reload_presets(self, keep=None):
        if not hasattr(self, "preset_combo"):
            return
        bucket = self._tab_presets()
        current = keep if keep is not None else self.preset_combo.currentText()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItems(sorted(bucket.keys()))
        index = self.preset_combo.findText(current)
        if index >= 0:
            self.preset_combo.setCurrentIndex(index)
        self.preset_combo.blockSignals(False)

    def _preset_values(self):
        values = self._values()
        values["size"] = self._selected_size_name()
        values["count"] = self.count_spin.value()
        return values

    def _save_preset(self):
        name, ok = QInputDialog.getText(self, "儲存預設組", "名稱：", text=self.preset_combo.currentText())
        name = (name or "").strip()
        if not ok or not name:
            return
        bucket = self._tab_presets()
        bucket[name] = self._preset_values()
        try:
            self.settings.save()
        except OSError:
            pass
        self._reload_presets(keep=name)
        self.message.emit(f"已儲存預設組：{name}")

    def _delete_preset(self):
        name = self.preset_combo.currentText()
        if not name:
            self.message.emit("請先選擇預設組")
            return
        bucket = self._tab_presets()
        if name not in bucket:
            return
        del bucket[name]
        try:
            self.settings.save()
        except OSError:
            pass
        self._reload_presets(keep="")
        self.message.emit(f"已刪除預設組：{name}")

    def _load_preset(self, _index=None):
        name = self.preset_combo.currentText()
        bucket = self._tab_presets()
        state = bucket.get(name)
        if not isinstance(state, dict):
            return
        self._apply_state(dict(state))
        self._apply_pending_model()
        input_image = str(state.get("input_image") or "")
        if input_image and hasattr(self, "set_input_image"):
            from pathlib import Path

            if Path(input_image).exists():
                self.set_input_image(input_image)
        self.message.emit(f"已套用預設組：{name}")

    def _model_row(self):
        row = QHBoxLayout()
        self.model_combo = QComboBox()
        self.refresh_button = QPushButton(qta.icon("mdi6.refresh"), "")
        self.refresh_button.setToolTip("重新整理模型清單")
        self.refresh_button.setFixedWidth(36)
        self.refresh_button.clicked.connect(self.reload_models)
        row.addWidget(QLabel("模型"))
        row.addWidget(self.model_combo, 1)
        row.addWidget(self.refresh_button)
        return row

    def _build_extra_top(self):
        return QWidget()

    def _build_extra_sliders(self):
        pass

    def _preset_names(self):
        return ["512×768", "768×512", "832×1216", "自訂"]

    def _size_group(self):
        group = QGroupBox("尺寸")
        layout = QVBoxLayout(group)
        row = QHBoxLayout()
        self.size_group = QButtonGroup(self)
        self.size_group.setExclusive(True)
        self._preset_sizes = {
            "512×768": (512, 768),
            "768×512": (768, 512),
            "832×1216": (832, 1216),
        }
        for name in self._preset_names():
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, n=name: self._size_selected(n))
            self.size_group.addButton(btn)
            row.addWidget(btn)
        layout.addLayout(row)
        self.size_spin_widget = QWidget()
        spin_row = QHBoxLayout(self.size_spin_widget)
        spin_row.setContentsMargins(0, 0, 0, 0)
        self.width_spin = QSpinBox()
        self.height_spin = QSpinBox()
        for spin in (self.width_spin, self.height_spin):
            spin.setRange(64, 4096)
            spin.setSingleStep(8)
            spin.setValue(512)
        self.width_spin.valueChanged.connect(lambda v: self._snap_spin(self.width_spin, v))
        self.height_spin.valueChanged.connect(lambda v: self._snap_spin(self.height_spin, v))
        spin_row.addWidget(QLabel("寬"))
        spin_row.addWidget(self.width_spin)
        spin_row.addWidget(QLabel("高"))
        spin_row.addWidget(self.height_spin)
        spin_row.addStretch(1)
        self.size_spin_widget.setVisible(False)
        layout.addWidget(self.size_spin_widget)
        self.size_hint = QLabel("")
        layout.addWidget(self.size_hint)
        return group

    def _snap_spin(self, spin, value):
        snapped = max(64, int(round(value / 8.0)) * 8)
        if snapped != value:
            spin.setValue(snapped)

    def _seed_row(self):
        row = QHBoxLayout()
        self.seed_edit = QLineEdit("-1")
        self.seed_edit.setValidator(QIntValidator(-1, 2**31 - 1, self))
        self.seed_edit.setToolTip("-1 = 隨機")
        dice = QPushButton(qta.icon("mdi6.dice-5"), "隨機")
        dice.setToolTip("設回 -1（隨機）")
        dice.clicked.connect(lambda: self.seed_edit.setText("-1"))
        reuse = QPushButton(qta.icon("mdi6.history"), "沿用上一張")
        reuse.clicked.connect(self._reuse_seed)
        row.addWidget(QLabel("種子"))
        row.addWidget(self.seed_edit, 1)
        row.addWidget(dice)
        row.addWidget(reuse)
        return row

    def _count_row(self):
        row = QHBoxLayout()
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 8)
        self.count_spin.setValue(1)
        row.addWidget(QLabel("張數"))
        row.addWidget(self.count_spin)
        row.addStretch(1)
        return row

    def _result_buttons(self):
        row = QHBoxLayout()
        open_button = QPushButton(qta.icon("mdi6.folder-open"), "開啟資料夾")
        open_button.clicked.connect(self._open_folder)
        self.to_img2img_button = QPushButton("送到圖生圖")
        self.to_img2img_button.clicked.connect(self._send_img2img)
        self.to_face_button = QPushButton("送到換臉")
        self.to_face_button.clicked.connect(self._send_face)
        to_caption = QPushButton("反推")
        to_caption.clicked.connect(self._send_caption)
        self.upscale_button = QPushButton("放大")
        menu = QMenu(self)
        for ratio in (1.5, 2.0, 4.0):
            action = menu.addAction(f"{ratio:g} 倍")
            action.triggered.connect(
                lambda _checked=False, value=ratio: self._upscale_current(value)
            )
        self.upscale_button.setMenu(menu)
        row.addWidget(open_button)
        row.addWidget(self.to_img2img_button)
        row.addWidget(self.to_face_button)
        row.addWidget(to_caption)
        row.addWidget(self.upscale_button)
        return row

    def _reuse_seed(self):
        if self._last_seed is None:
            self.message.emit("還沒有上一張的種子")
            return
        self.seed_edit.setText(str(self._last_seed))

    def reload_models(self):
        def task():
            client = self.client_getter()
            adult = bool(self.adult_getter())
            return (
                client.list_models("checkpoints", adult),
                client.list_models("loras", adult),
            )

        worker = FunctionWorker(task, self)
        worker.result.connect(self._models_loaded)
        worker.error.connect(lambda text: self.message.emit(f"讀取模型失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _models_loaded(self, payload):
        if isinstance(payload, tuple):
            names, loras = payload
        else:
            names, loras = payload, []
        self._lora_names = list(loras or [])
        for row in self._lora_rows:
            self._fill_lora_combo(row["combo"], row.get("name"))
        current = self.model_combo.currentText()
        self.model_combo.clear()
        self.model_combo.addItems(list(names or []))
        if current:
            index = self.model_combo.findText(current)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)
        self._apply_pending_model()
        if not names:
            self.message.emit("模型清單是空的，請確認 ComfyUI 的 models\\checkpoints")

    def reload_object_info(self):
        def task():
            client = self.client_getter()
            info = client._get("/object_info/KSampler", timeout=30)
            node = (info or {}).get("KSampler") or {}
            required = (node.get("input") or {}).get("required") or {}
            result = {}
            for key in ("sampler_name", "scheduler"):
                spec = required.get(key) or []
                options = spec[0] if spec and isinstance(spec[0], list) else None
                result[key] = options or FALLBACK_OBJECT_INFO[key]
            return result

        worker = FunctionWorker(task, self)
        worker.result.connect(self._object_info_loaded)
        worker.error.connect(lambda text: self.message.emit(f"讀取取樣器失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _object_info_loaded(self, data):
        for key, combo, fallback in (
            ("sampler_name", self.sampler_combo, "euler"),
            ("scheduler", self.scheduler_combo, "normal"),
        ):
            current = combo.currentText() or fallback
            combo.clear()
            combo.addItems(list(data.get(key) or FALLBACK_OBJECT_INFO[key]))
            index = combo.findText(current)
            combo.setCurrentIndex(index if index >= 0 else 0)

    def _size_selected(self, name):
        custom = name == "自訂"
        self.size_spin_widget.setVisible(custom)
        if name in self._preset_sizes:
            width, height = self._preset_sizes[name]
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
        self.size_hint.setText("")
        self._update_original_button()
        self._original_size_requested(name)

    def _original_size_requested(self, name):
        pass

    def _update_original_button(self):
        pass

    def _current_size(self):
        if self.size_spin_widget.isVisible():
            return self.width_spin.value(), self.height_spin.value()
        name = self._selected_size_name()
        return self._preset_sizes.get(name, (512, 768))

    def _selected_size_name(self):
        button = self.size_group.checkedButton()
        return button.text() if button else self.default_preset

    def _values(self):
        try:
            steps = int(self.steps_slider.value())
        except (TypeError, ValueError):
            steps = 25
        seed_text = self.seed_edit.text().strip()
        if seed_text in ("", "-"):
            seed = -1
        else:
            try:
                seed = int(seed_text)
            except ValueError:
                seed = -1
        width, height = self._current_size()
        values = {
            "ckpt": self.model_combo.currentText(),
            "positive": self.positive.toPlainText(),
            "negative": self.negative.toPlainText(),
            "sampler_name": self.sampler_combo.currentText(),
            "scheduler": self.scheduler_combo.currentText(),
            "steps": steps,
            "cfg": float(self.cfg_slider.value()),
            "seed": seed,
            "width": width,
            "height": height,
        }
        values["loras"] = self._lora_values()
        self._collect_extra(values)
        values["loras"] = self._lora_values()
        return values

    def _collect_extra(self, values):
        pass

    def _output_adult(self, mode):
        return bool(mode)

    def _sidecar_meta(self):
        return {}

    def has_active_task(self):
        return self._worker is not None

    def interrupt_and_wait(self, timeout_ms=10000):
        worker = self._worker
        if worker is None:
            return True
        self.interrupt()
        return worker.wait(int(timeout_ms))

    def _all_checkpoints(self):
        names = self.client_getter()._get("/models/checkpoints")
        seen = set()
        result = []
        for name in names or []:
            base = str(name).rsplit("/", 1)[-1]
            key = base.lower()
            if key in seen:
                continue
            seen.add(key)
            result.append(name)
        return result

    @staticmethod
    def _style_jobs(base, models, seed):
        jobs = []
        for ckpt in models:
            is_xl = ("xl" in ckpt.lower()) or ("pony" in ckpt.lower())
            values = dict(base)
            values["ckpt"] = ckpt
            values["seed"] = seed
            if is_xl:
                values["width"], values["height"] = 832, 1216
            else:
                values["width"], values["height"] = 512, 768
            values["loras"] = [
                lora for lora in (base.get("loras") or []) if lora_fits(lora, is_xl)
            ]
            jobs.append(values)
        return jobs

    def generate_styles(self):
        if not self.supports_styles:
            return
        if self._worker is not None:
            self.message.emit("正在產生中，請先等待或中止")
            return
        base = self._values()
        if base["width"] % 8 or base["height"] % 8:
            self.message.emit("寬高必須是 8 的倍數")
            return
        if not base["positive"].strip():
            self.message.emit("請提供提示詞")
            return
        try:
            models = self._all_checkpoints()
        except Exception as exc:
            self.message.emit(f"讀取模型失敗：{exc}")
            return
        if not models:
            self.message.emit("ComfyUI 沒有可用的 checkpoint")
            return
        seed = base["seed"]
        if seed in (None, -1):
            seed = random.randint(0, 2**32 - 1)
        jobs = self._style_jobs(base, models, seed)
        self.settings.set_tab(self.tab_key, base)
        try:
            self.settings.save()
        except OSError:
            pass
        self._style_queue = jobs
        self._style_active = True
        self._style_total = len(jobs)
        self._style_done = 0
        self._remaining = len(jobs)
        self._interrupted = False
        self.results = []
        self.thumbs.clear()
        self._adult_by_path = {}
        self.preview.clear_image()
        self.message.emit(f"全模型批次：{len(jobs)} 個模型，seed {seed}")
        self._start_next()

    def generate(self):
        if self._worker is not None:
            self.message.emit("正在產生中，請先等待或中止")
            return
        self._style_queue = []
        self._style_active = False
        values = self._values()
        if values["width"] % 8 or values["height"] % 8:
            self.message.emit("寬、高必須是 8 的倍數")
            return
        if not values["ckpt"]:
            self.message.emit("請先選擇模型")
            return
        if not values["positive"].strip():
            self.message.emit("請輸入正向提示詞")
            return
        self.settings.set_tab(self.tab_key, values)
        try:
            self.settings.save()
        except OSError:
            pass
        self._remaining = self.count_spin.value()
        self._interrupted = False
        self.results = []
        self.thumbs.clear()
        self._adult_by_path = {}
        self.preview.clear_image()
        self._start_next()

    def _start_next(self):
        if self._style_queue:
            values = self._style_queue.pop(0)
        else:
            values = self._values()
        if values["width"] % 8 or values["height"] % 8:
            self.message.emit("寬高必須是 8 的倍數")
            self._finish_batch()
            return
        adult = bool(self.adult_getter())
        output_adult = bool(self._output_adult(adult))
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        worker = GenerateWorker(
            runner,
            self.workflow_name,
            values,
            adult_mode=output_adult,
            parent=self,
            extra_sidecar=self._sidecar_meta(),
            settings=self.settings,
            translator=self.translator,
        )
        worker.progress.connect(self.progress_signal)
        worker.preview.connect(self.preview.set_image)
        worker.notice.connect(self.message.emit)
        worker.finished_ok.connect(self._run_ok)
        worker.failed.connect(self._run_failed)
        worker.finished.connect(lambda w=worker: self._worker_finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._current_adult = output_adult
        self._set_busy(True)
        worker.start()

    def _run_ok(self, paths):
        self._last_seed = self._worker.current_seed() if self._worker else None
        for path in paths:
            self.results.append(path)
            self._adult_by_path[path] = getattr(self, "_current_adult", False)
            self.thumbs.add_image(path)
        if paths:
            self.preview.set_image(paths[-1])
        if self._style_active and paths:
            self._style_done += 1
            self.message.emit(f"[{self._style_done}/{self._style_total}] 完成：{Path(paths[-1]).name}")
        if (
            not self._style_active
            and getattr(self, "auto_upscale_check", None) is not None
            and self.auto_upscale_check.isChecked()
        ):
            ratio = float(self.auto_upscale_combo.currentData() or 2.0)
            for path in paths:
                self._upscale_path(path, ratio)
        self._remaining -= 1
        if self._remaining > 0 and not self._interrupted:
            self._worker = None
            self._start_next()

    def _run_failed(self, text):
        self._remaining = 1
        self._style_queue.clear()
        self.message.emit(text)

    def _worker_finished(self, worker=None):
        if worker is not None and self._worker is not worker:
            return
        self._worker = None
        self._finish_batch()

    def _finish_batch(self):
        if self._style_active:
            self.message.emit(f"全模型批次完成：{self._style_done}/{self._style_total} 張")
        self._style_active = False
        self._style_queue = []
        self._set_busy(False)

    def _set_busy(self, busy):
        self.generate_button.setEnabled(not busy)
        if hasattr(self, "styles_button"):
            self.styles_button.setEnabled(not busy)
        self.interrupt_button.setEnabled(busy)
        self.busy_changed.emit(busy)

    def interrupt(self):
        if self._worker is None:
            return
        self._interrupted = True
        self._remaining = 0
        self._style_queue = []
        self.message.emit("正在中斷…")
        self._worker.request_interrupt()

    def _show_path(self, path):
        self.preview.set_image(path)
        adult = self._adult_by_path.get(path)
        if adult is None:
            adult = self._sidecar_adult(path)
            self._adult_by_path[path] = adult
        self.to_face_button.setVisible(not adult)

    @staticmethod
    def _sidecar_adult(path):
        sidecar = Path(path).with_suffix(".json")
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return bool(data.get("adult"))

    def _current_path(self):
        item = self.thumbs.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _upscale_current(self, ratio):
        path = self._current_path()
        if not path:
            self.message.emit("請先選一張結果")
            return
        self._upscale_path(path, ratio)

    def _upscale_path(self, path, ratio):
        source = path
        adult = bool(self._adult_by_path.get(path, self._output_adult(bool(self.adult_getter()))))
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)

        def task():
            outputs = runner.run(
                "upscale",
                {"image": source, "scale_by": float(ratio) / 4.0},
                adult_mode=False,
            )
            return outputs[0] if outputs else ""

        worker = FunctionWorker(task, self)
        worker.result.connect(
            lambda out, src=source, r=ratio, ad=adult: self._upscale_done(out, src, r, ad)
        )
        worker.error.connect(lambda text: self.message.emit(f"放大失敗：{text}"))
        worker.finished.connect(lambda w=worker: self._upscale_workers.discard(w))
        worker.finished.connect(worker.deleteLater)
        self._upscale_workers.add(worker)
        self.message.emit(f"放大 {ratio:g} 倍中…")
        worker.start()

    def _upscale_done(self, path, source, ratio, adult):
        if not path:
            self.message.emit("放大失敗：沒有輸出")
            return
        write_sidecar(
            path,
            {
                "workflow": "upscale",
                "adult": adult,
                "params": {"image": source, "scale_by": float(ratio) / 4.0, "ratio": ratio},
                "images": [str(path)],
            },
        )
        self.results.append(path)
        self._adult_by_path[path] = adult
        self.thumbs.add_image(path)
        self.preview.set_image(path)
        self.message.emit(f"已放大 {ratio:g} 倍：{Path(path).name}")

    def _open_folder(self):
        path = self._current_path()
        folder = Path(path).parent if path else Path(str(self.settings.get("output_dir", ".")))
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _send_img2img(self):
        path = self._current_path()
        if path:
            self.send_to_img2img.emit(path)

    def _send_face(self):
        path = self._current_path()
        if not path:
            return
        if self._sidecar_adult(path):
            self.message.emit("成人模式產生的圖片不能送到換臉")
            return
        self.send_to_face.emit(path)

    def _send_caption(self):
        path = self._current_path()
        if path:
            self.send_to_caption.emit(path)

    def _restore_state(self):
        saved = self.settings.get_tab(self.tab_key)
        if not saved:
            default = self._default_state()
            self._apply_state(default)
            return
        self._apply_state(saved)

    def _default_state(self):
        return {
            "steps": 25,
            "cfg": 7,
            "seed": -1,
            "count": 1,
            "sampler_name": "euler",
            "scheduler": "normal",
            "width": 512,
            "height": 768,
            "size": self.default_preset,
        }

    def _apply_state(self, state):
        self._clear_lora_rows()
        for lora in state.get("loras") or []:
            if isinstance(lora, dict):
                self._add_lora_row(lora)
        self.positive.setPlainText(str(state.get("positive", "")))
        self.negative.setPlainText(str(state.get("negative", "")))
        self.steps_slider.set_value(state.get("steps", 25))
        self.cfg_slider.set_value(state.get("cfg", 7))
        self.seed_edit.setText(str(state.get("seed", -1)))
        self.count_spin.setValue(int(state.get("count", 1) or 1))
        self._apply_custom_state(state)
        width = int(state.get("width", 512) or 512)
        height = int(state.get("height", 768) or 768)
        self.width_spin.setValue(width)
        self.height_spin.setValue(height)
        size = str(state.get("size") or "")
        for button in self.size_group.buttons():
            if button.text() == size:
                button.setChecked(True)
                self._size_selected(size)
                break
        else:
            first = self.size_group.buttons()[0]
            first.setChecked(True)
            self._size_selected(first.text())
        model = str(state.get("ckpt") or "")
        if model:
            self._pending_model = model

    def _apply_custom_state(self, state):
        sampler = str(state.get("sampler_name") or "euler")
        scheduler = str(state.get("scheduler") or "normal")
        self.sampler_combo.addItem(sampler)
        self.scheduler_combo.addItem(scheduler)

    def _apply_pending_model(self):
        model = getattr(self, "_pending_model", None)
        if not model:
            return
        index = self.model_combo.findText(model)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)

    def save_state(self):
        values = self._values()
        values["size"] = self._selected_size_name()
        values["count"] = self.count_spin.value()
        self.settings.set_tab(self.tab_key, values)
        try:
            self.settings.save()
        except OSError:
            pass
