from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import qtawesome as qta

NAV_WIDTH = 56

ADULT_STYLE = "QPushButton { background-color: #d97706; color: white; font-weight: bold; }"

NAV_STYLE = """
QToolButton { border: none; border-radius: 8px; }
QToolButton:hover { background-color: rgba(128, 128, 128, 0.18); }
QToolButton:checked { background-color: rgba(0, 150, 136, 0.30); }
"""

BADGE_STYLE = """
QLabel { background-color: #dc2626; color: white; font-size: 9px;
         font-weight: bold; border-radius: 7px; }
"""

CONNECTED_STYLE = "color: #16a34a; font-weight: bold;"
DISCONNECTED_STYLE = "color: #dc2626; font-weight: bold;"


class NavRail(QWidget):
    page_selected = Signal(str)
    queue_clicked = Signal()

    def __init__(self, pages, bottom_pages, parent=None):
        super().__init__(parent)
        self.setFixedWidth(NAV_WIDTH)
        self.setStyleSheet(NAV_STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(4)
        self._buttons = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        logo = self._make_button("mdi6.palette", "ComfyUI 桌面版")
        logo.setCheckable(False)
        logo.setCursor(Qt.ArrowCursor)
        layout.addWidget(logo, 0)

        for key, icon, text in pages:
            self._add_button(layout, key, icon, text)
        layout.addStretch(1)

        self.queue_button = self._make_button("mdi6.tray-full", "佇列")
        self.queue_button.clicked.connect(self.queue_clicked)
        layout.addWidget(self.queue_button, 0)
        self.badge = QLabel("", self.queue_button)
        self.badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.badge.setStyleSheet(BADGE_STYLE)
        self.badge.setFixedSize(14, 14)
        self.badge.move(32, 2)
        self.badge.hide()

        for key, icon, text in bottom_pages:
            self._add_button(layout, key, icon, text)

    def _make_button(self, icon, text):
        button = QToolButton(self)
        button.setIcon(qta.icon(icon))
        button.setIconSize(QSize(22, 22))
        button.setToolTip(text)
        button.setFixedSize(48, 44)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _add_button(self, layout, key, icon, text):
        button = self._make_button(icon, text)
        button.setCheckable(True)
        button.clicked.connect(lambda _checked=False, k=key: self.page_selected.emit(k))
        self._group.addButton(button)
        self._buttons[key] = button
        layout.addWidget(button, 0)
        return button

    def set_current(self, key):
        button = self._buttons.get(key)
        if button is not None and not button.isChecked():
            button.setChecked(True)

    def set_queue_count(self, count):
        count = int(count or 0)
        if count <= 0:
            self.badge.hide()
            return
        self.badge.setText("99+" if count > 99 else str(count))
        self.badge.setFixedWidth(20 if count > 99 else 14)
        self.badge.move(48 - self.badge.width() - 2, 2)
        self.badge.show()
        self.badge.raise_()


class HeaderBar(QWidget):
    adult_clicked = Signal()
    power_clicked = Signal()

    def __init__(self, title, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(10)
        self.title = QLabel(title)
        self.title.setStyleSheet("font-size: 17px; font-weight: bold;")
        layout.addWidget(self.title)
        layout.addStretch(1)

        self.dot = QLabel("●")
        self.conn_label = QLabel("ComfyUI 未連線")
        self.conn_label.setMinimumWidth(118)
        self.vram_label = QLabel("VRAM —")
        self.vram_label.setMinimumWidth(132)
        self.ram_label = QLabel("RAM —")
        self.ram_label.setMinimumWidth(126)
        self.adult_button = QPushButton("成人模式：關")
        self.adult_button.setCheckable(True)
        self.adult_button.setCursor(Qt.PointingHandCursor)
        self.adult_button.setFixedHeight(28)
        self.power_button = QPushButton("啟動 ComfyUI")
        self.power_button.setCursor(Qt.PointingHandCursor)
        self.power_button.setFixedHeight(28)
        for widget in (
            self.dot,
            self.conn_label,
            self.vram_label,
            self.ram_label,
            self.adult_button,
            self.power_button,
        ):
            layout.addWidget(widget)

        self.adult_button.clicked.connect(self.adult_clicked)
        self.power_button.clicked.connect(self.power_clicked)
        self.set_connected(False)
        self.set_adult(False)

    def set_connected(self, connected):
        self.dot.setStyleSheet(CONNECTED_STYLE if connected else DISCONNECTED_STYLE)
        self.conn_label.setText("ComfyUI 已連線" if connected else "ComfyUI 未連線")
        self.power_button.setText("關閉 ComfyUI" if connected else "啟動 ComfyUI")

    def set_vram(self, text):
        self.vram_label.setText(text)

    def set_ram(self, text):
        self.ram_label.setText(text)

    def set_adult(self, enabled):
        enabled = bool(enabled)
        self.adult_button.setChecked(enabled)
        self.adult_button.setText("成人模式：開" if enabled else "成人模式：關")
        self.adult_button.setStyleSheet(ADULT_STYLE if enabled else "")


class PageContainer(QWidget):
    def __init__(self, title, content, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = HeaderBar(title)
        layout.addWidget(self.header)
        layout.addWidget(content, 1)
