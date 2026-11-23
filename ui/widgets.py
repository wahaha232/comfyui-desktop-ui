import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def load_qimage(path):
    image = QImage(str(path))
    return None if image.isNull() else image


class ImagePreview(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setText("尚無結果")

    def set_image(self, image):
        if isinstance(image, (str, Path)):
            image = load_qimage(image)
        if isinstance(image, QImage) and image.isNull():
            image = None
        self._image = image
        self._rescale()

    def clear_image(self):
        self._image = None
        self.setText("尚無結果")

    def current_image(self):
        return self._image

    def _rescale(self):
        if self._image is None:
            return
        pix = QPixmap.fromImage(self._image)
        self.setPixmap(
            pix.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()


class ThumbStrip(QListWidget):
    selected_path = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(96, 96))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setSpacing(4)
        self.setFixedHeight(120)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.currentItemChanged.connect(self._emit_current)

    def _emit_current(self, current, previous=None):
        if current is None:
            return
        path = current.data(Qt.UserRole)
        if path:
            self.selected_path.emit(path)

    def set_images(self, paths):
        self.blockSignals(True)
        self.clear()
        for path in paths:
            image = load_qimage(path)
            item = QListWidgetItem(Path(path).name)
            if image is not None:
                item.setIcon(
                    QPixmap.fromImage(
                        image.scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    )
                )
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
            self.addItem(item)
        self.blockSignals(False)
        if self.count():
            self.setCurrentRow(0)

    def add_image(self, path):
        image = load_qimage(path)
        item = QListWidgetItem(Path(path).name)
        if image is not None:
            item.setIcon(
                QPixmap.fromImage(
                    image.scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
            )
        item.setData(Qt.UserRole, str(path))
        item.setToolTip(str(path))
        self.blockSignals(True)
        self.addItem(item)
        self.blockSignals(False)
        if self.count() == 1:
            self.setCurrentRow(0)


class ImageDropBox(QFrame):
    image_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = None
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumHeight(160)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.thumb = QLabel("拖放圖片到這裡，或點擊選檔\n(png / jpg / webp)")
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setMinimumHeight(120)
        layout.addWidget(self.thumb)

    def path(self):
        return self._path

    def set_image(self, path):
        self._path = str(path)
        image = load_qimage(self._path)
        if image is None:
            return
        self.thumb.setPixmap(
            QPixmap.fromImage(image).scaled(
                self.thumb.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        self.thumb.setText(f"{Path(self._path).name}\n{image.width()}×{image.height()}")
        self.image_changed.emit(self._path)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            start = Path(self._path).parent if self._path else Path.home()
            path, _ = QFileDialog.getOpenFileName(
                self,
                "選擇輸入圖片",
                str(start),
                "圖片 (*.png *.jpg *.jpeg *.webp)",
            )
            if path:
                self.set_image(path)
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if self._first_image(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        path = self._first_image(event.mimeData())
        if path:
            self.set_image(path)
            event.acceptProposedAction()

    @staticmethod
    def _first_image(mime):
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() in IMAGE_SUFFIXES:
                return str(path)
        return None


class SafeImageDropBox(ImageDropBox):
    rejected = Signal(str)

    def set_image(self, path):
        from core.sidecar import is_adult

        if is_adult(path):
            self.rejected.emit(str(path))
            return
        super().set_image(path)


class VideoDropBox(QFrame):
    image_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = None
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumHeight(90)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.thumb = QLabel("拖放影片到這裡，或點擊選檔\n(mp4 / mov / mkv / webm / avi)")
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setMinimumHeight(60)
        layout.addWidget(self.thumb)

    def path(self):
        return self._path

    def set_image(self, path):
        self._path = str(path)
        self.thumb.setText(f"{Path(self._path).name}")
        self.image_changed.emit(self._path)

    def clear(self):
        self._path = None
        self.thumb.setText("拖放影片到這裡，或點擊選檔\n(mp4 / mov / mkv / webm / avi)")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            start = Path(self._path).parent if self._path else Path.home()
            path, _ = QFileDialog.getOpenFileName(
                self,
                "選擇影片",
                str(start),
                "影片 (*.mp4 *.mov *.mkv *.webm *.avi)",
            )
            if path:
                self.set_image(path)
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if self._first_video(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        path = self._first_video(event.mimeData())
        if path:
            self.set_image(path)
            event.acceptProposedAction()

    @staticmethod
    def _first_video(mime):
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() in VIDEO_SUFFIXES:
                return str(path)
        return None


class LabeledSlider(QWidget):
    valueChanged = Signal(float)

    def __init__(self, text, minimum, maximum, step, value, decimals=0, suffix="", parent=None):
        super().__init__(parent)
        self._min = float(minimum)
        self._step = float(step)
        self._decimals = int(decimals)
        self._suffix = suffix
        self._steps = int(round((float(maximum) - self._min) / self._step))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        self.name_label = QLabel(text)
        self.value_label = QLabel()
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(self.name_label)
        header.addStretch(1)
        header.addWidget(self.value_label)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self._steps)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(max(1, self._steps // 10))
        layout.addLayout(header)
        layout.addWidget(self.slider)
        self.slider.valueChanged.connect(self._on_slider)
        self.set_value(value)

    def _to_value(self, position):
        return round(self._min + position * self._step, self._decimals)

    def _on_slider(self, position):
        value = self._to_value(position)
        self._update_label(value)
        self.valueChanged.emit(value)

    def _update_label(self, value):
        text = f"{value:.{self._decimals}f}{self._suffix}" if self._decimals else f"{int(value)}{self._suffix}"
        self.value_label.setText(text)

    def value(self):
        return self._to_value(self.slider.value())

    def set_value(self, value):
        value = min(max(float(value), self._min), self._min + self._steps * self._step)
        position = int(round((value - self._min) / self._step))
        self.slider.setValue(position)
        self._update_label(self._to_value(position))


class ClickableLabel(QLabel):
    clicked = Signal()

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ProgressBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._started = None
        self._value = 0
        self._maximum = 0
        self._node = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        self.node_label = QLabel("待機")
        self.node_label.setMinimumWidth(140)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.eta_label = QLabel("")
        self.eta_label.setMinimumWidth(90)
        self.queue_label = ClickableLabel("佇列 0")
        self.queue_label.setMinimumWidth(70)
        self.queue_label.setToolTip("點一下打開佇列面板")
        layout.addWidget(self.node_label)
        layout.addWidget(self.bar, 1)
        layout.addWidget(self.eta_label)
        layout.addWidget(self.queue_label)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh_eta)
        self._timer.start()

    def start(self):
        self._started = time.time()
        self._value = 0
        self._maximum = 0
        self._node = ""
        self.node_label.setText("準備中")
        self.bar.setRange(0, 0)
        self.eta_label.setText("")
        self._refresh_eta()

    def update_progress(self, value, maximum, node=None):
        self._value = int(value or 0)
        self._maximum = int(maximum or 0)
        if node:
            self._node = str(node)
            self.node_label.setText(self._node)
        if self._maximum > 0:
            self.bar.setRange(0, self._maximum)
            self.bar.setValue(self._value)
        else:
            self.bar.setRange(0, 0)
        self._refresh_eta()

    def set_queue(self, count):
        self.queue_label.setText(f"佇列 {int(count)}")

    def retry_unknown(self):
        self.bar.setRange(0, 0)

    def finish(self, text="完成"):
        self._started = None
        self._node = ""
        self.node_label.setText(text)
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.eta_label.setText("")

    def reset(self):
        self._started = None
        self._node = ""
        self.node_label.setText("待機")
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.eta_label.setText("")

    def _refresh_eta(self):
        if not self._started or self._maximum <= 0 or self._value <= 0:
            return
        elapsed = time.time() - self._started
        remaining = elapsed / self._value * (self._maximum - self._value)
        self.eta_label.setText(f"剩餘約 {int(round(remaining))} 秒")
        prefix = f"{self._node}　" if self._node else ""
        self.node_label.setText(f"{prefix}步數 {self._value}/{self._maximum}")
