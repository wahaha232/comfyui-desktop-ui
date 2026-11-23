import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.facefusion_runner import FaceFusionError, FaceFusionRunner
from core.sidecar import write_sidecar
from ui.widgets import ImagePreview, SafeImageDropBox

WARNING = "僅限本人或已取得同意者的臉"


class FaceImageWorker(QThread):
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
    prefix = "faceswap_img"

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.runner = FaceFusionRunner()
        self._worker = None
        self._result = None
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

        left.addWidget(QLabel("來源臉"))
        self.source_box = SafeImageDropBox()
        self.source_box.rejected.connect(self._rejected)
        left.addWidget(self.source_box)
        left.addWidget(QLabel("目標圖（要被換臉的圖）"))
        self.target_box = SafeImageDropBox()
        self.target_box.rejected.connect(self._rejected)
        self.target_box.image_changed.connect(self._target_changed)
        left.addWidget(self.target_box)

        face_row = QHBoxLayout()
        face_row.addWidget(QLabel("臉部編號（-1 = 全部）"))
        self.face_spin = QSpinBox()
        self.face_spin.setRange(-1, 9)
        self.face_spin.setValue(0)
        self.face_spin.setToolTip("0 = 第一張臉（依左上到右下排序），-1 = 全部")
        face_row.addWidget(self.face_spin)
        face_row.addStretch(1)
        left.addLayout(face_row)

        self.enhance_check = QCheckBox("修臉（Face enhancer）")
        self.enhance_check.setChecked(True)
        left.addWidget(self.enhance_check)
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
        origin_col.addWidget(QLabel("原圖"))
        self.original_preview = ImagePreview()
        origin_col.addWidget(self.original_preview)
        result_col = QVBoxLayout()
        result_col.addWidget(QLabel("結果"))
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

    def set_target_image(self, path):
        self.target_box.set_image(path)

    def set_source_image(self, path):
        self.source_box.set_image(path)

    def _target_changed(self, path):
        self.original_preview.set_image(path)

    def _rejected(self, _path):
        self.message.emit("成人模式產生的圖不能用於換臉")

    def _out_dir(self):
        return Path(self.settings.values.get("output_dir") or "") / "faceswap"

    def _next_output(self):
        out_dir = self._out_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        for index in range(1, 10000):
            path = out_dir / f"{self.prefix}_{index:05d}_.png"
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
        output = self._next_output()
        worker = FaceImageWorker(
            self.runner,
            source,
            target,
            output,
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
        write_sidecar(
            path,
            {
                "workflow": "faceswap_image",
                "adult": False,
                "source_image": self.source_box.path(),
                "target_image": self.target_box.path(),
                "face_index": self.face_spin.value(),
                "enhance": self.enhance_check.isChecked(),
                "images": [str(path)],
            },
        )
        self.message.emit(f"換臉完成：{Path(path).name}")

    def _failed(self, text):
        self.message.emit(text)

    def _finished(self, worker):
        if worker is self._worker:
            self._worker = None
            self._set_busy(False)

    def _set_busy(self, busy):
        self.start_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def has_active_task(self):
        return self._worker is not None

    def interrupt_and_wait(self, timeout_ms=15000):
        worker = self._worker
        if worker is None:
            return True
        worker.cancel()
        return worker.wait(int(timeout_ms))

    def _open_folder(self):
        folder = self._out_dir()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))

    def _send_img2img(self):
        if self._result:
            self.send_to_img2img.emit(self._result)

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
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
                "source_image": self.source_box.path() or "",
                "target_image": self.target_box.path() or "",
                "face_index": self.face_spin.value(),
                "enhance": self.enhance_check.isChecked(),
            },
        )
        try:
            self.settings.save()
        except OSError:
            pass
