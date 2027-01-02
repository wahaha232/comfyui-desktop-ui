import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.facefusion_runner import FaceFusionError, FaceFusionRunner
from core.sidecar import is_adult, write_sidecar
from core.workflow_runner import WorkflowRunner
from ui.widgets import ImageDropBox, ImagePreview, LabeledSlider
from ui.workers import friendly_error

WARNING = "僅限本人或已取得同意者的臉"


class ComfyFaceWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, runner, values, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.values = dict(values)
        client = getattr(self.runner, "client", None)
        self._task = client.new_task() if client is not None and hasattr(client, "new_task") else None

    def cancel(self):
        if self._task is not None:
            with self._task._lock:
                self._task.cancel_requested = True
        try:
            self.runner.client.interrupt(task=self._task)
        except Exception:
            pass

    def run(self):
        try:
            outputs = self.runner.run("faceswap_onnx", self.values, task=self._task)
        except Exception as exc:
            self.failed.emit(friendly_error(exc))
            return
        if not outputs:
            self.failed.emit("ComfyUI 沒有回傳圖片（請確認 FaceSwapONNX 節點已載入）")
            return
        self.ok.emit(outputs[0])


class FaceFusionImageWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, runner, source, target, output, face_index, enhance, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.source = source
        self.target = target
        self.output = output
        self.face_index = face_index
        self.enhance = enhance

    def cancel(self):
        self.runner.cancel()

    def run(self):
        try:
            path = self.runner.swap(
                self.source,
                self.target,
                self.output,
                face_index=self.face_index,
                enhance=self.enhance,
            )
        except FaceFusionError as exc:
            self.failed.emit(str(exc))
            return
        self.ok.emit(path)


class FaceSwapImageTab(QWidget):
    message = Signal(str)
    send_to_img2img = Signal(str)

    tab_key = "faceswap_image"

    def __init__(self, settings, client_getter, workflows_dir, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        ffmpeg = str(settings.get("ffmpeg") or r"G:\FaceResearch\bin\ffmpeg\bin\ffmpeg.exe")
        ffprobe = str(settings.get("ffprobe") or Path(ffmpeg).with_name("ffprobe.exe"))
        self.facefusion = FaceFusionRunner(
            ps1_path=str(settings.get("facefusion_ps1") or r"G:\FaceResearch\run-facefusion.ps1"),
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
        )
        self._worker = None
        self._result = None
        self._adult = False
        self._build()
        self._restore_state()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        warning = QLabel(WARNING)
        warning.setAlignment(Qt.AlignCenter)
        warning.setStyleSheet("background:#5a1f1f;color:#ffd7d7;padding:6px;border-radius:4px;")
        layout.addWidget(warning)

        body = QHBoxLayout()
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left_scroll.setWidget(left_widget)
        left_scroll.setMinimumWidth(320)

        engine_row = QHBoxLayout()
        engine_row.addWidget(QLabel("引擎"))
        self.engine_combo = QComboBox()
        self.engine_combo.addItem("ComfyUI FaceSwapONNX（與 TG 相同）", "comfy")
        self.engine_combo.addItem("FaceFusion（含內容檢查）", "facefusion")
        self.engine_combo.currentIndexChanged.connect(self._engine_changed)
        engine_row.addWidget(self.engine_combo, 1)
        left.addLayout(engine_row)

        source_row = QHBoxLayout()
        source_row.addWidget(QLabel("來源臉"))
        source_row.addStretch(1)
        self.source_clear = QPushButton("清除")
        self.source_clear.setToolTip("清除來源臉")
        self.source_clear.clicked.connect(self._clear_source)
        source_row.addWidget(self.source_clear)
        left.addLayout(source_row)
        self.source_box = ImageDropBox()
        left.addWidget(self.source_box)

        target_row = QHBoxLayout()
        target_row.addWidget(QLabel("目標圖（要被換臉的圖）"))
        target_row.addStretch(1)
        self.target_clear = QPushButton("清除")
        self.target_clear.setToolTip("清除目標圖")
        self.target_clear.clicked.connect(self._clear_target)
        target_row.addWidget(self.target_clear)
        left.addLayout(target_row)
        self.target_box = ImageDropBox()
        self.target_box.image_changed.connect(self._target_changed)
        left.addWidget(self.target_box)

        self.blend_slider = LabeledSlider("融合強度", 0, 1, 0.05, 0.85, decimals=2)
        left.addWidget(self.blend_slider)

        self.face_widget = QWidget()
        face_row = QHBoxLayout(self.face_widget)
        face_row.setContentsMargins(0, 0, 0, 0)
        face_row.addWidget(QLabel("臉部編號（-1 = 全部）"))
        self.face_spin = QSpinBox()
        self.face_spin.setRange(-1, 9)
        self.face_spin.setValue(0)
        self.face_spin.setToolTip("0 = 第一張臉（依左上到右下排序），-1 = 全部")
        face_row.addWidget(self.face_spin)
        face_row.addStretch(1)
        left.addWidget(self.face_widget)

        self.enhance_check = QCheckBox("修臉（Face enhancer）")
        self.enhance_check.setChecked(True)
        left.addWidget(self.enhance_check)

        self.engine_info = QLabel()
        self.engine_info.setWordWrap(True)
        self.engine_info.setStyleSheet("color:#9bd4ff;")
        left.addWidget(self.engine_info)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFormat("待機")
        self.progress.setVisible(False)
        left.addWidget(self.progress)
        left.addStretch(1)

        row = QHBoxLayout()
        self.start_button = QPushButton("開始換臉")
        self.start_button.clicked.connect(self.start)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        row.addWidget(self.start_button, 2)
        row.addWidget(self.cancel_button, 1)
        left.addLayout(row)

        right = QVBoxLayout()
        compare = QHBoxLayout()
        origin_col = QVBoxLayout()
        origin_header = QHBoxLayout()
        origin_header.addWidget(QLabel("原圖"))
        origin_header.addStretch(1)
        self.origin_clear = QPushButton("清除")
        self.origin_clear.setToolTip("清除原圖")
        self.origin_clear.clicked.connect(self._clear_original)
        origin_header.addWidget(self.origin_clear)
        origin_col.addLayout(origin_header)
        self.original_preview = ImagePreview()
        origin_col.addWidget(self.original_preview)
        result_col = QVBoxLayout()
        result_header = QHBoxLayout()
        result_header.addWidget(QLabel("結果"))
        result_header.addStretch(1)
        self.result_clear = QPushButton("清除")
        self.result_clear.setToolTip("清除結果")
        self.result_clear.clicked.connect(self._clear_result)
        result_header.addWidget(self.result_clear)
        result_col.addLayout(result_header)
        self.result_preview = ImagePreview()
        result_col.addWidget(self.result_preview)
        compare.addLayout(origin_col, 1)
        compare.addLayout(result_col, 1)
        right.addLayout(compare, 1)
        buttons = QHBoxLayout()
        open_button = QPushButton("開啟資料夾")
        open_button.clicked.connect(self._open_folder)
        self.to_img_button = QPushButton("送到圖生圖")
        self.to_img_button.setEnabled(False)
        self.to_img_button.clicked.connect(self._send_img2img)
        buttons.addWidget(open_button)
        buttons.addWidget(self.to_img_button)
        buttons.addStretch(1)
        right.addLayout(buttons)

        body.addWidget(left_scroll, 5)
        body.addLayout(right, 7)
        layout.addLayout(body, 1)
        self._engine_changed()

    def _engine(self):
        return self.engine_combo.currentData() or "comfy"

    def _engine_changed(self):
        comfy = self._engine() == "comfy"
        self.blend_slider.setVisible(comfy)
        self.face_widget.setVisible(not comfy)
        self.enhance_check.setVisible(not comfy)
        self.engine_info.setText(
            "ComfyUI：與 TG /faceswap 相同，允許成人模式產圖，沒有 FaceFusion 內容檢查。"
            if comfy
            else "FaceFusion：可指定臉部與修臉；NSFW 圖可能被內容檢查擋下。"
        )

    def set_target_image(self, path):
        self.target_box.set_image(path)

    def set_source_image(self, path):
        self.source_box.set_image(path)

    def _target_changed(self, path):
        if path:
            self.original_preview.set_image(path)
        else:
            self.original_preview.clear_image()

    def _clear_source(self):
        self.source_box.clear()

    def _clear_target(self):
        self.target_box.clear()

    def _clear_original(self):
        self._clear_target()

    def _clear_result(self):
        self._result = None
        self.result_preview.clear_image()
        self.to_img_button.setEnabled(False)
        self.progress.setVisible(False)

    def _out_dir(self):
        return Path(self.settings.values.get("output_dir") or "") / "faceswap"

    def _next_output(self, target):
        out_dir = self._out_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(target).suffix or ".png"
        for index in range(1, 10000):
            path = out_dir / f"faceswap_img_{index:05d}{suffix}"
            if not path.exists():
                return path
        raise FaceFusionError("輸出檔名已滿")

    def start(self):
        if self._worker is not None:
            self.message.emit("正在換臉中，請先等待或按取消")
            return
        source = self.source_box.path()
        target = self.target_box.path()
        if not source or not target:
            self.message.emit("請先選擇來源臉與目標圖")
            return
        self._adult = is_adult(source) or is_adult(target)
        if self._engine() == "comfy":
            values = {
                "target_image": target,
                "source_face": source,
                "blend": self.blend_slider.value(),
            }
            runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
            worker = ComfyFaceWorker(runner, values, self)
        else:
            worker = FaceFusionImageWorker(
                self.facefusion,
                source,
                target,
                self._next_output(target),
                self.face_spin.value(),
                self.enhance_check.isChecked(),
                self,
            )
        worker.ok.connect(self._done)
        worker.failed.connect(self._failed)
        worker.finished.connect(lambda w=worker: self._finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.progress.setFormat("換臉中…")
        self.message.emit("開始換臉…")
        worker.start()

    def cancel(self):
        if self._worker is not None:
            self.message.emit("正在取消…")
            self._worker.cancel()

    def _done(self, path):
        self._result = path
        self.result_preview.set_image(path)
        self.to_img_button.setEnabled(True)
        engine = self._engine()
        meta = {
            "workflow": "faceswap_comfy" if engine == "comfy" else "faceswap_image",
            "adult": bool(self._adult),
            "engine": engine,
            "source_image": self.source_box.path(),
            "target_image": self.target_box.path(),
            "images": [str(path)],
        }
        if engine == "comfy":
            meta["blend"] = self.blend_slider.value()
        else:
            meta["face_index"] = self.face_spin.value()
            meta["enhance"] = self.enhance_check.isChecked()
        write_sidecar(path, meta)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.progress.setFormat("完成")
        self.message.emit(f"換臉完成：{Path(path).name}")

    def _failed(self, text):
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("失敗")
        self.message.emit(f"換臉失敗：{text}")

    def _finished(self, worker):
        if worker is self._worker:
            self._worker = None
            self._set_busy(False)

    def _set_busy(self, busy):
        self.start_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        self.source_clear.setEnabled(not busy)
        self.target_clear.setEnabled(not busy)
        self.origin_clear.setEnabled(not busy)
        self.result_clear.setEnabled(not busy)

    def has_active_task(self):
        return self._worker is not None

    def interrupt_and_wait(self, timeout_ms=15000):
        worker = self._worker
        if worker is None:
            return True
        worker.cancel()
        return worker.wait(int(timeout_ms))

    def _open_folder(self):
        if self._result and Path(self._result).exists():
            folder = Path(self._result).parent
        else:
            folder = Path(self.settings.values.get("output_dir") or "")
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))

    def _send_img2img(self):
        if self._result:
            self.send_to_img2img.emit(self._result)

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
        engine = str(state.get("engine") or "comfy")
        index = self.engine_combo.findData(engine)
        if index >= 0:
            self.engine_combo.setCurrentIndex(index)
        self.blend_slider.set_value(float(state.get("blend", 0.85) or 0.85))
        self.face_spin.setValue(int(state.get("face_index", 0) or 0))
        self.enhance_check.setChecked(bool(state.get("enhance", True)))
        source = str(state.get("source_image") or "")
        target = str(state.get("target_image") or "")
        if source and Path(source).exists():
            self.source_box.set_image(source)
        if target and Path(target).exists():
            self.target_box.set_image(target)

    def save_state(self):
        self.settings.set_tab(
            self.tab_key,
            {
                "engine": self._engine(),
                "source_image": self.source_box.path() or "",
                "target_image": self.target_box.path() or "",
                "blend": self.blend_slider.value(),
                "face_index": self.face_spin.value(),
                "enhance": self.enhance_check.isChecked(),
            },
        )
        try:
            self.settings.save()
        except OSError:
            pass
