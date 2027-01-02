import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QThread, QUrl
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.facefusion_runner import FaceFusionError, FaceFusionRunner
from core.sidecar import write_sidecar
from ui.widgets import ImagePreview, LabeledSlider, SafeImageDropBox, VideoDropBox
from ui.workers import FunctionWorker

WARNING = "僅限本人或已取得同意者的臉"

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget

    HAS_MULTIMEDIA = True
except ImportError:
    HAS_MULTIMEDIA = False


class RangeSlider(QWidget):
    valueChanged = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._maximum = 0.0
        self._start = 0.0
        self._end = 0.0
        self._active = None
        self.setMinimumHeight(26)
        self.setMouseTracking(True)

    def set_range(self, maximum):
        self._maximum = max(0.0, float(maximum))
        self._start = 0.0
        self._end = self._maximum
        self.update()

    def values(self):
        return self._start, self._end

    def set_values(self, start, end):
        start = max(0.0, min(float(start), self._maximum))
        end = max(start, min(float(end), self._maximum))
        self._start, self._end = start, end
        self.update()

    def _value_at(self, x):
        if self._maximum <= 0:
            return 0.0
        ratio = max(0.0, min(1.0, x / max(1, self.width())))
        return ratio * self._maximum

    def _x_at(self, value):
        if self._maximum <= 0:
            return 0
        return int(self.width() * value / self._maximum)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        height = 4
        y = self.height() // 2 - height // 2
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#444"))
        painter.drawRoundedRect(6, y, max(1, self.width() - 12), height, 2, 2)
        x1 = self._x_at(self._start)
        x2 = self._x_at(self._end)
        painter.setBrush(QColor("#4a9eff"))
        painter.drawRoundedRect(x1, y, max(2, x2 - x1), height, 2, 2)
        for x in (x1, x2):
            painter.setBrush(QColor("#d0d0d0"))
            painter.drawEllipse(x - 7, self.height() // 2 - 7, 14, 14)
        painter.end()

    def mousePressEvent(self, event):
        value = self._value_at(event.position().x())
        if abs(value - self._start) <= abs(value - self._end):
            self._active = "start"
        else:
            self._active = "end"
        self._drag_to(value)

    def mouseMoveEvent(self, event):
        if self._active:
            self._drag_to(self._value_at(event.position().x()))

    def mouseReleaseEvent(self, _event):
        self._active = None

    def _drag_to(self, value):
        if self._active == "start":
            self._start = min(value, self._end)
        elif self._active == "end":
            self._end = max(value, self._start)
        self.update()
        self.valueChanged.emit(self._start, self._end)


class FaceVideoWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)
    progress = Signal(int, int, str)

    def __init__(self, runner, source, target, output, face_index, enhance, trim, quality, keep_audio, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.source = source
        self.target = target
        self.output = output
        self.face_index = face_index
        self.enhance = enhance
        self.trim = trim
        self.quality = quality
        self.keep_audio = keep_audio

    def cancel(self):
        self.runner.cancel()

    def run(self):
        try:
            path = self.runner.swap(
                self.source,
                self.target,
                self.output,
                face_index=self.face_index,
                trim=self.trim,
                enhance=self.enhance,
                output_quality=self.quality,
                on_progress=lambda p, r: self.progress.emit(p, r, self.runner.phase),
            )
            if not self.keep_audio:
                self.runner.strip_audio(path)
        except FaceFusionError as exc:
            self.failed.emit(str(exc))
            return
        self.ok.emit(path)


class FaceSwapVideoTab(QWidget):
    message = Signal(str)

    tab_key = "faceswap_video"
    prefix = "faceswap_vid"

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        ffmpeg = str(settings.get("ffmpeg") or r"G:\FaceResearch\bin\ffmpeg\bin\ffmpeg.exe")
        ffprobe = str(settings.get("ffprobe") or Path(ffmpeg).with_name("ffprobe.exe"))
        self.runner = FaceFusionRunner(
            ps1_path=str(settings.get("facefusion_ps1") or r"G:\FaceResearch\run-facefusion.ps1"),
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
        )
        self._worker = None
        self._info = {}
        self._result = None
        self._player = None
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
        left_scroll.setMinimumWidth(340)

        left.addWidget(QLabel("目標影片"))
        self.video_box = VideoDropBox()
        self.video_box.image_changed.connect(self._video_changed)
        left.addWidget(self.video_box)
        self.info_label = QLabel("尚未載入影片")
        left.addWidget(self.info_label)

        self.range_slider = RangeSlider()
        self.range_slider.valueChanged.connect(self._range_changed)
        left.addWidget(self.range_slider)
        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("起點（秒）"))
        self.start_spin = QDoubleSpinBox()
        self.start_spin.setRange(0, 0)
        self.start_spin.setDecimals(2)
        self.start_spin.valueChanged.connect(self._spin_changed)
        time_row.addWidget(self.start_spin)
        time_row.addWidget(QLabel("終點（秒）"))
        self.end_spin = QDoubleSpinBox()
        self.end_spin.setRange(0, 0)
        self.end_spin.setDecimals(2)
        self.end_spin.valueChanged.connect(self._spin_changed)
        time_row.addWidget(self.end_spin)
        left.addLayout(time_row)

        left.addWidget(QLabel("來源臉"))
        self.source_box = SafeImageDropBox()
        self.source_box.rejected.connect(self._rejected)
        left.addWidget(self.source_box)

        face_row = QHBoxLayout()
        face_row.addWidget(QLabel("臉部編號（-1 = 全部）"))
        self.face_spin = QSpinBox()
        self.face_spin.setRange(-1, 9)
        self.face_spin.setValue(-1)
        face_row.addWidget(self.face_spin)
        face_row.addStretch(1)
        left.addLayout(face_row)

        self.enhance_check = QCheckBox("修臉（Face enhancer）")
        self.enhance_check.setChecked(True)
        left.addWidget(self.enhance_check)
        self.audio_check = QCheckBox("保留原音")
        self.audio_check.setChecked(True)
        left.addWidget(self.audio_check)
        self.quality_slider = LabeledSlider("輸出畫質", 0, 100, 1, 80)
        left.addWidget(self.quality_slider)
        left.addStretch(1)

        row = QHBoxLayout()
        self.preview_button = QPushButton("單幀預覽")
        self.preview_button.clicked.connect(self.preview_single)
        self.start_button = QPushButton("開始")
        self.start_button.clicked.connect(self.start)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        row.addWidget(self.preview_button)
        row.addWidget(self.start_button, 2)
        row.addWidget(self.cancel_button, 1)
        left.addLayout(row)

        right = QVBoxLayout()
        self.preview = ImagePreview()
        self.preview.setMinimumHeight(260)
        right.addWidget(self.preview, 1)
        self.video_frame = QFrame()
        video_layout = QVBoxLayout(self.video_frame)
        video_layout.setContentsMargins(0, 0, 0, 0)
        if HAS_MULTIMEDIA:
            self.video_widget = QVideoWidget()
            video_layout.addWidget(self.video_widget)
        else:
            self.video_widget = None
            video_layout.addWidget(QLabel("這個環境沒有 QtMultimedia，完成後請用預設播放器開啟"))
        self.video_frame.hide()
        right.addWidget(self.video_frame, 1)

        progress_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress_label = QLabel("待機")
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.progress_label)
        right.addLayout(progress_row)

        buttons = QHBoxLayout()
        open_button = QPushButton("開啟資料夾")
        open_button.clicked.connect(self._open_folder)
        self.play_button = QPushButton("用預設播放器開啟")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._open_result)
        buttons.addWidget(open_button)
        buttons.addWidget(self.play_button)
        buttons.addStretch(1)
        right.addLayout(buttons)

        body.addWidget(left_scroll, 5)
        body.addLayout(right, 7)
        layout.addLayout(body, 1)

    def _video_changed(self, path):
        try:
            info = self.runner.probe(path)
        except FaceFusionError as exc:
            self.message.emit(str(exc))
            return
        self._info = info
        duration = info.get("duration") or 0
        self.info_label.setText(
            "長度 %.2f 秒　解析度 %d×%d　FPS %.2f"
            % (duration, info.get("width", 0), info.get("height", 0), info.get("fps", 0))
        )
        for spin in (self.start_spin, self.end_spin):
            spin.blockSignals(True)
            spin.setRange(0, duration)
            spin.blockSignals(False)
        self.start_spin.setValue(0)
        self.end_spin.setValue(duration)
        self.range_slider.set_range(duration)

    def _range_changed(self, start, end):
        for spin, value in ((self.start_spin, start), (self.end_spin, end)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def _spin_changed(self, _value=None):
        self.range_slider.set_values(self.start_spin.value(), self.end_spin.value())

    def _rejected(self, _path):
        self.message.emit("成人模式產生的圖不能用於換臉")

    def _out_dir(self):
        return Path(self.settings.values.get("output_dir") or "") / "faceswap"

    def _next_output(self, target):
        out_dir = self._out_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(target).suffix or ".mp4"
        for index in range(1, 10000):
            path = out_dir / f"{self.prefix}_{index:05d}{suffix}"
            if not path.exists():
                return path
        raise FaceFusionError("輸出檔名已滿")

    def _trim_frames(self):
        fps = self._info.get("fps") or 0
        if fps <= 0:
            return None
        start = int(round(self.start_spin.value() * fps))
        end = int(round(self.end_spin.value() * fps))
        if end <= start:
            return None
        return start, end

    def _require(self):
        if not self.video_box.path():
            self.message.emit("請先選擇目標影片")
            return False
        if not self.source_box.path():
            self.message.emit("請先選擇來源臉")
            return False
        return True

    def preview_single(self):
        if self._worker is not None:
            self.message.emit("正在處理中，請先等待或按取消")
            return
        if not self._require():
            return
        out_dir = self._out_dir() / "preview"
        out_dir.mkdir(parents=True, exist_ok=True)
        video_path = self.video_box.path()
        source_path = self.source_box.path()
        start_sec = self.start_spin.value()
        face_idx = self.face_spin.value()
        enhance = self.enhance_check.isChecked()

        def task():
            frame = self.runner.preview_frame(
                video_path,
                start_sec,
                out_dir / "preview_frame.jpg",
            )
            return self.runner.swap(
                source_path,
                frame,
                out_dir / "preview_result.jpg",
                face_index=face_idx,
                enhance=enhance,
            )

        worker = FunctionWorker(task, self)
        worker.cancel = self.runner.cancel
        worker.result.connect(self._preview_done)
        worker.error.connect(self._failed)
        worker.finished.connect(lambda w=worker: self._finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        self.progress.setRange(0, 0)
        self.progress_label.setText("單幀預覽處理中…")
        self.message.emit("正在產生單幀預覽…")
        worker.start()

    def _preview_done(self, result):
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.progress_label.setText("單幀預覽完成")
        self.preview.set_image(result)
        self.video_frame.hide()
        self.message.emit("單幀預覽完成")

    def start(self):
        if self._worker is not None:
            self.message.emit("正在處理中，請先等待或按取消")
            return
        if not self._require():
            return
        trim = self._trim_frames()
        if trim is None:
            self.message.emit("起訖時間不正確")
            return
        output = self._next_output(self.video_box.path())
        worker = FaceVideoWorker(
            self.runner,
            self.source_box.path(),
            self.video_box.path(),
            output,
            self.face_spin.value(),
            self.enhance_check.isChecked(),
            trim,
            self.quality_slider.value(),
            self.audio_check.isChecked(),
            self,
        )
        worker.ok.connect(self._done)
        worker.failed.connect(self._failed)
        worker.progress.connect(self._progress)
        worker.finished.connect(lambda w=worker: self._finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        self.progress.setValue(0)
        self.progress_label.setText("開始…")
        self.message.emit("開始換臉…")
        worker.start()

    def cancel(self):
        if self._worker is not None:
            self.progress_label.setText("正在取消…")
            self._worker.cancel()

    def _progress(self, percent, remaining, phase):
        self.progress.setValue(int(percent))
        name = "分析中" if phase == "analysing" else "處理中"
        self.progress_label.setText(f"{name} {int(percent)}%（剩餘約 {int(remaining)} 秒）")

    def _done(self, path):
        self._result = path
        self.progress.setValue(100)
        self.progress_label.setText("完成")
        self.play_button.setEnabled(True)
        write_sidecar(
            path,
            {
                "workflow": "faceswap_video",
                "adult": False,
                "source_image": self.source_box.path(),
                "target_video": self.video_box.path(),
                "face_index": self.face_spin.value(),
                "trim": self._trim_frames(),
                "enhance": self.enhance_check.isChecked(),
                "keep_audio": self.audio_check.isChecked(),
                "video_quality": self.quality_slider.value(),
                "images": [str(path)],
            },
        )
        self._play(path)
        self.message.emit(f"影片換臉完成：{Path(path).name}")

    def _play(self, path):
        self.video_frame.show()
        if not HAS_MULTIMEDIA:
            return
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoOutput(self.video_widget)
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def _failed(self, text):
        self.progress.setRange(0, 100)
        self.progress_label.setText("失敗")
        self.message.emit(f"換臉失敗：{text}")

    def _finished(self, worker):
        if worker is self._worker:
            self._worker = None
            self._set_busy(False)

    def _set_busy(self, busy):
        self.start_button.setEnabled(not busy)
        self.preview_button.setEnabled(not busy)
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

    def _open_result(self):
        if self._result and Path(self._result).exists():
            os.startfile(str(self._result))

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
        self.face_spin.setValue(int(state.get("face_index", -1) or -1))
        self.enhance_check.setChecked(bool(state.get("enhance", True)))
        self.audio_check.setChecked(bool(state.get("keep_audio", True)))
        self.quality_slider.set_value(state.get("video_quality", 80))
        source = str(state.get("source_image") or "")
        target = str(state.get("target_video") or "")
        if source and Path(source).exists():
            self.source_box.set_image(source)
        if target and Path(target).exists():
            self.video_box.set_image(target)

    def save_state(self):
        self.settings.set_tab(
            self.tab_key,
            {
                "source_image": self.source_box.path() or "",
                "target_video": self.video_box.path() or "",
                "face_index": self.face_spin.value(),
                "enhance": self.enhance_check.isChecked(),
                "keep_audio": self.audio_check.isChecked(),
                "video_quality": self.quality_slider.value(),
            },
        )
        try:
            self.settings.save()
        except OSError:
            pass
