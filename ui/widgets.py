import time
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionComboBox,
    QStylePainter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def load_qimage(path):
    image = QImage(str(path))
    return None if image.isNull() else image


MODEL_SUFFIXES = (".safetensors", ".ckpt", ".pt", ".bin", ".pth")


def short_model_name(text):
    name = str(text).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    lower = name.lower()
    for suffix in MODEL_SUFFIXES:
        if lower.endswith(suffix):
            return name[: -len(suffix)]
    return name


class _ModelItemDelegate(QStyledItemDelegate):
    def displayText(self, value, locale):
        return short_model_name(value)


class ElidedComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(_ModelItemDelegate(self))
        self.currentTextChanged.connect(self.setToolTip)

    def display_text(self, text):
        short = short_model_name(text)
        metrics = self.fontMetrics()
        return metrics.elidedText(short, Qt.ElideMiddle, max(80, self.width() - 44))

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.display_text(option.currentText)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)


class MaskCanvas(QWidget):
    mask_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._image = QImage()
        self._mask = QImage()
        self._overlay = QImage()
        self._zoom = 1.0
        self._offset = QPointF(0, 0)
        self._brush = 40
        self._eraser = False
        self._stroke_erase = False
        self._painting = False
        self._panning = False
        self._pan_start = QPointF(0, 0)
        self._has_mask = False
        self._fit = True
        self.setMinimumSize(320, 260)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

    def has_image(self):
        return not self._image.isNull()

    def image_size(self):
        return self._image.size()

    def has_mask(self):
        return self._has_mask

    def set_image(self, path):
        image = load_qimage(path)
        if image is None:
            return
        self._image = image
        self._mask = QImage(image.size(), QImage.Format_Grayscale8)
        self._mask.fill(0)
        self._overlay = QImage(image.size(), QImage.Format_ARGB32)
        self._overlay.fill(0)
        self._has_mask = False
        self._fit = True
        self._fit_view()
        self.mask_changed.emit(False)
        self.update()

    def set_brush_size(self, value):
        self._brush = max(1, int(value))

    def set_eraser(self, eraser):
        self._eraser = bool(eraser)

    def clear_mask(self):
        if self._mask.isNull():
            return
        self._mask.fill(0)
        self._overlay.fill(0)
        self._has_mask = False
        self.mask_changed.emit(False)
        self.update()

    def invert_mask(self):
        if self._mask.isNull():
            return
        self._mask.invertPixels()
        self._has_mask = self._contains_white()
        overlay = QImage(self._mask.size(), QImage.Format_ARGB32)
        overlay.fill(0)
        painter = QPainter(overlay)
        painter.drawImage(0, 0, self._mask)
        painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
        painter.fillRect(overlay.rect(), QColor(255, 40, 40, 150))
        painter.end()
        self._overlay = overlay
        self.mask_changed.emit(self._has_mask)
        self.update()

    def _contains_white(self):
        if self._mask.isNull():
            return False
        data = bytes(self._mask.constBits())
        return data.count(255) > 0

    def export_mask(self, path, size=None):
        if self._mask.isNull():
            return None
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mask = self._mask
        if size is not None and mask.size() != size:
            mask = mask.scaled(size, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        if not mask.save(str(path), "PNG"):
            return None
        return str(path)

    def _fit_view(self):
        if self._image.isNull():
            return
        width = max(1, self.width() - 8)
        height = max(1, self.height() - 8)
        self._zoom = min(width / self._image.width(), height / self._image.height())
        self._offset = QPointF(
            (self.width() - self._image.width() * self._zoom) / 2,
            (self.height() - self._image.height() * self._zoom) / 2,
        )

    def _to_image(self, point):
        return QPointF(
            (point.x() - self._offset.x()) / self._zoom,
            (point.y() - self._offset.y()) / self._zoom,
        )

    def _paint_at(self, point, erase=None):
        if self._mask.isNull():
            return
        erase = self._eraser if erase is None else erase
        radius = max(1.0, (self._brush / 2) / max(0.02, self._zoom))
        bounds = QRect(0, 0, self._mask.width(), self._mask.height())
        painter = QPainter(self._mask)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setClipRect(bounds)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0) if erase else QColor(255, 255, 255))
        painter.drawEllipse(point, radius, radius)
        painter.end()
        overlay = QPainter(self._overlay)
        overlay.setRenderHint(QPainter.Antialiasing, True)
        overlay.setClipRect(bounds)
        overlay.setPen(Qt.NoPen)
        if erase:
            overlay.setCompositionMode(QPainter.CompositionMode_Clear)
            overlay.setBrush(QColor(0, 0, 0, 255))
        else:
            overlay.setBrush(QColor(255, 40, 40, 150))
        overlay.drawEllipse(point, radius, radius)
        overlay.end()
        if not erase:
            self._has_mask = True
        else:
            self._has_mask = self._contains_white()
        self.mask_changed.emit(self._has_mask)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 24, 24))
        if self._image.isNull():
            painter.setPen(QColor(160, 160, 160))
            painter.drawText(self.rect(), Qt.AlignCenter, "尚未載入圖片")
            painter.end()
            return
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        target = QRect(
            int(self._offset.x()),
            int(self._offset.y()),
            max(1, int(self._image.width() * self._zoom)),
            max(1, int(self._image.height() * self._zoom)),
        )
        painter.drawImage(target, self._image)
        if self._has_mask:
            painter.drawImage(target, self._overlay)
        painter.setPen(QPen(QColor(200, 200, 200), 1))
        painter.drawRect(target)
        painter.end()

    def resizeEvent(self, event):
        if self._fit:
            self._fit_view()
        super().resizeEvent(event)

    def wheelEvent(self, event):
        if self._image.isNull():
            return
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        new_zoom = max(0.05, min(12.0, self._zoom * factor))
        anchor = event.position()
        image_point = self._to_image(anchor)
        self._zoom = new_zoom
        self._fit = False
        self._offset = QPointF(
            anchor.x() - image_point.x() * self._zoom,
            anchor.y() - image_point.y() * self._zoom,
        )
        self.update()

    def mousePressEvent(self, event):
        if self._image.isNull():
            return
        self._stroke_erase = bool(
            event.button() == Qt.LeftButton and event.modifiers() & Qt.ShiftModifier
        )
        if event.button() == Qt.MiddleButton or (
            event.button() == Qt.LeftButton and self._space_down()
        ):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.ClosedHandCursor)
            return
        if event.button() == Qt.LeftButton:
            self._painting = True
            self._paint_at(self._to_image(event.position()), erase=True if self._stroke_erase else None)

    def mouseMoveEvent(self, event):
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self._offset += delta
            self.update()
            return
        if self._painting:
            self._paint_at(self._to_image(event.position()), erase=True if self._stroke_erase else None)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            return
        if self._painting:
            self._painting = False
            self._stroke_erase = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            self._space_down_flag = True
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            self._space_down_flag = False
        super().keyReleaseEvent(event)

    def _space_down(self):
        return bool(getattr(self, "_space_down_flag", False))


class ImagePreview(QLabel):
    def __init__(self, parent=None, placeholder="尚無結果"):
        super().__init__(parent)
        self._image = None
        self._placeholder = placeholder
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setText(placeholder)

    def set_image(self, image):
        if isinstance(image, (str, Path)):
            image = load_qimage(image)
        if isinstance(image, QImage) and image.isNull():
            image = None
        self._image = image
        self._rescale()

    def clear_image(self):
        self._image = None
        self.setText(self._placeholder)

    def current_image(self):
        return self._image

    def _rescale(self):
        if self._image is None:
            return
        dpr = self.devicePixelRatioF() or 1.0
        logical = QSize(
            max(1, int(round(self._image.width() / dpr))),
            max(1, int(round(self._image.height() / dpr))),
        )
        if self.width() >= logical.width() and self.height() >= logical.height():
            pix = QPixmap.fromImage(self._image)
        else:
            target = QSize(
                min(self._image.width(), max(1, int(self.width() * dpr))),
                min(self._image.height(), max(1, int(self.height() * dpr))),
            )
            pix = QPixmap.fromImage(self._image).scaled(
                target, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        pix.setDevicePixelRatio(dpr)
        self.setPixmap(pix)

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

    def _icon(self, path):
        image = load_qimage(path)
        if image is None:
            return QIcon()
        dpr = self.devicePixelRatioF() or 1.0
        size = int(96 * dpr)
        pix = QPixmap.fromImage(
            image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        pix.setDevicePixelRatio(dpr)
        return QIcon(pix)

    def set_images(self, paths):
        self.blockSignals(True)
        self.clear()
        for path in paths:
            item = QListWidgetItem(self._icon(path), Path(path).name)
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
            self.addItem(item)
        self.blockSignals(False)
        if self.count():
            self.setCurrentRow(0)

    def add_image(self, path):
        item = QListWidgetItem(self._icon(path), Path(path).name)
        item.setData(Qt.UserRole, str(path))
        item.setToolTip(str(path))
        self.blockSignals(True)
        self.addItem(item)
        self.blockSignals(False)
        if self.count() == 1:
            self.setCurrentRow(0)


class ImageDropBox(QFrame):
    image_changed = Signal(str)

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self._path = None
        self._image = None
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumHeight(110 if compact else 160)
        if compact:
            self.setMaximumHeight(170)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.thumb = QLabel("拖放圖片到這裡，或點擊選檔\n(png / jpg / webp)")
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setMinimumHeight(80 if compact else 120)
        if compact:
            self.thumb.setMaximumHeight(130)
        layout.addWidget(self.thumb)
        self._placeholder = self.thumb.text()
        self.name_label = QLabel("")
        self.name_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.name_label)

    def path(self):
        return self._path

    def set_image(self, path):
        self._path = str(path)
        image = load_qimage(self._path)
        if image is None:
            return
        self._image = image
        self.name_label.setText(f"{Path(self._path).name}\n{image.width()}×{image.height()}")
        self._update_thumb()
        self.image_changed.emit(self._path)

    def _update_thumb(self):
        if self._image is not None:
            dpr = self.devicePixelRatioF() or 1.0
            target = QSize(
                max(1, int(self.thumb.width() * dpr)),
                max(1, int(self.thumb.height() * dpr)),
            )
            pix = QPixmap.fromImage(self._image).scaled(
                target, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            pix.setDevicePixelRatio(dpr)
            self.thumb.setPixmap(pix)
            self.thumb.setText("")
        else:
            self.thumb.setPixmap(QPixmap())
            self.thumb.setText(self._placeholder)

    def clear(self):
        self._path = None
        self._image = None
        self.name_label.setText("")
        self._update_thumb()
        self.image_changed.emit("")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_thumb()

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
        self.bar.setVisible(False)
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
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.eta_label.setText("")
        self._refresh_eta()

    def update_progress(self, value, maximum, node=None):
        self._value = int(value or 0)
        self._maximum = int(maximum or 0)
        self.bar.setVisible(True)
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
        self.bar.setVisible(True)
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
        self.bar.setVisible(False)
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


class CollapsibleCard(QWidget):
    toggled = Signal(bool)

    def __init__(self, title, expanded=True, parent=None):
        super().__init__(parent)
        self._title = title
        self._expanded = bool(expanded)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.setSpacing(4)
        self.header = QToolButton()
        self.header.setCheckable(True)
        self.header.setChecked(self._expanded)
        self.header.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.header.setText(title)
        self.header.setCursor(Qt.PointingHandCursor)
        self.header.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.header)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 2, 0, 0)
        self.content_layout.setSpacing(6)
        layout.addWidget(self.content)
        self.header.clicked.connect(self._on_clicked)
        self._apply_state()
        self.header.setStyleSheet(
            "QToolButton { background: transparent; border: none; text-align: left;"
            " padding: 2px 0; font-weight: bold; }"
            "QToolButton:checked { background: transparent; }"
            "QToolButton:hover { background-color: rgba(128,128,128,0.10);"
            " border-radius: 4px; }"
        )
        self.setStyleSheet(
            "CollapsibleCard { background-color: rgba(128,128,128,0.10); border-radius: 8px; }"
        )
        self.setAttribute(Qt.WA_StyledBackground, True)

    def _on_clicked(self, checked):
        self._expanded = bool(checked)
        self._apply_state()
        self.toggled.emit(self._expanded)

    def _apply_state(self):
        self.content.setVisible(self._expanded)
        icon = "mdi6.chevron-down" if self._expanded else "mdi6.chevron-right"
        self.header.setIcon(qta.icon(icon))

    def is_expanded(self):
        return self._expanded

    def set_expanded(self, expanded):
        self._expanded = bool(expanded)
        self.header.setChecked(self._expanded)
        self._apply_state()


class PreviewPane(QWidget):
    open_folder = Signal()
    zoom = Signal()
    more = Signal()

    def __init__(self, preview, parent=None):
        super().__init__(parent)
        self.preview = preview
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(preview)
        self._buttons = []
        for icon, tooltip, signal in (
            ("mdi6.folder-open", "開啟資料夾", self.open_folder),
            ("mdi6.magnify-plus-outline", "原尺寸檢視", self.zoom),
            ("mdi6.dots-horizontal", "更多", self.more),
        ):
            button = QToolButton(self)
            button.setIcon(qta.icon(icon))
            button.setToolTip(tooltip)
            button.setFixedSize(28, 28)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(signal)
            self._buttons.append(button)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("PreviewPane { background-color: #15181c; border-radius: 10px; }")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        x = self.width() - 10
        for button in self._buttons:
            x -= button.width()
            button.move(x, 10)
            x -= 4
            button.raise_()



