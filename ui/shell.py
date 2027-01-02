from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ui.icons import app_icon, icon as ui_icon

NAV_WIDTH = 64

BADGE_STYLE = (
    "QLabel { background-color: #ef4444; color: #ffffff; font-size: 10px; "
    "font-weight: 700; border-radius: 8px; padding: 0px 3px; }"
)

CONNECTED_STYLE = "color: #22c55e; font-size: 11px;"
DISCONNECTED_STYLE = "color: #ef4444; font-size: 11px;"


class NavRail(QWidget):
    page_selected = Signal(str)
    queue_clicked = Signal()

    def __init__(self, pages, bottom_pages, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(NAV_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 10, 6, 10)
        layout.setSpacing(6)

        self._buttons = {}
        self._icon_names = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self.logo = QToolButton(self)
        self.logo.setIcon(app_icon())
        self.logo.setIconSize(QSize(34, 34))
        self.logo.setToolTip("ComfyUI 桌面版")
        self.logo.setFixedSize(50, 48)
        self.logo.setCheckable(False)
        self.logo.setCursor(Qt.ArrowCursor)
        self.logo.setStyleSheet("QToolButton { border: none; background: transparent; padding: 2px; }")
        layout.addWidget(self.logo, 0, Qt.AlignHCenter)

        sep = QFrame(self)
        sep.setFrameShape(QFrame.HLine)
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: rgba(148, 163, 184, 0.20); margin: 2px 6px;")
        layout.addWidget(sep)

        for key, icon_name, text in pages:
            self._add_button(layout, key, icon_name, text)
        layout.addStretch(1)

        self.queue_button = self._make_button("queue", "佇列")
        self.queue_button.clicked.connect(self.queue_clicked)
        layout.addWidget(self.queue_button, 0, Qt.AlignHCenter)

        self.badge = QLabel("", self.queue_button)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setStyleSheet(BADGE_STYLE)
        self.badge.setFixedHeight(16)
        self.badge.setMinimumWidth(16)
        self.badge.move(30, 3)
        self.badge.hide()

        for key, icon_name, text in bottom_pages:
            self._add_button(layout, key, icon_name, text)

    def _make_button(self, icon_name, text):
        button = QToolButton(self)
        button.setIcon(ui_icon(icon_name))
        button.setIconSize(QSize(22, 22))
        button.setToolTip(text)
        button.setFixedSize(50, 44)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _add_button(self, layout, key, icon_name, text):
        button = self._make_button(icon_name, text)
        button.setCheckable(True)
        button.clicked.connect(lambda _checked=False, k=key: self.page_selected.emit(k))
        self._group.addButton(button)
        self._buttons[key] = button
        self._icon_names[key] = icon_name
        layout.addWidget(button, 0, Qt.AlignHCenter)
        return button

    def refresh_icons(self, theme=None):
        for key, button in self._buttons.items():
            button.setIcon(ui_icon(self._icon_names[key], theme=theme))
        self.queue_button.setIcon(ui_icon("queue", theme=theme))

    def set_current(self, key):
        button = self._buttons.get(key)
        if button is not None and not button.isChecked():
            button.setChecked(True)

    def set_queue_count(self, count):
        count = int(count or 0)
        if count <= 0:
            self.badge.hide()
            return
        text = "99+" if count > 99 else str(count)
        self.badge.setText(text)
        width = 24 if count > 99 else (20 if count > 9 else 16)
        self.badge.setFixedWidth(width)
        self.badge.move(50 - width - 2, 2)
        self.badge.show()
        self.badge.raise_()


class HeaderBar(QWidget):
    adult_clicked = Signal()
    power_clicked = Signal()

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(52)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 16, 8)
        layout.setSpacing(8)

        self.title = QLabel(title)
        self.title.setObjectName("HeaderTitle")
        layout.addWidget(self.title)
        layout.addStretch(1)

        # Connection status pill
        status_pill = QFrame(self)
        status_pill.setObjectName("StatusPill")
        status_pill.setFixedHeight(28)
        pill_layout = QHBoxLayout(status_pill)
        pill_layout.setContentsMargins(10, 0, 10, 0)
        pill_layout.setSpacing(6)
        self.dot = QLabel("●")
        self.conn_label = QLabel("ComfyUI 未連線")
        pill_layout.addWidget(self.dot)
        pill_layout.addWidget(self.conn_label)
        layout.addWidget(status_pill)

        self.vram_label = QLabel("VRAM —")
        self.vram_label.setObjectName("MetricPill")
        self.vram_label.setFixedHeight(28)
        self.vram_label.setAlignment(Qt.AlignCenter)
        self.vram_label.setMinimumWidth(116)
        layout.addWidget(self.vram_label)

        self.ram_label = QLabel("RAM —")
        self.ram_label.setObjectName("MetricPill")
        self.ram_label.setFixedHeight(28)
        self.ram_label.setAlignment(Qt.AlignCenter)
        self.ram_label.setMinimumWidth(110)
        layout.addWidget(self.ram_label)

        self.adult_button = QPushButton("成人模式：關")
        self.adult_button.setCheckable(True)
        self.adult_button.setCursor(Qt.PointingHandCursor)
        self.adult_button.setFixedHeight(28)
        layout.addWidget(self.adult_button)

        self.power_button = QPushButton(ui_icon("power"), "啟動 ComfyUI")
        self.power_button.setIconSize(QSize(14, 14))
        self.power_button.setCursor(Qt.PointingHandCursor)
        self.power_button.setFixedHeight(28)
        layout.addWidget(self.power_button)

        self.adult_button.clicked.connect(self.adult_clicked)
        self.power_button.clicked.connect(self.power_clicked)
        self.set_connected(False)
        self.set_adult(False)

    def refresh_icons(self, theme=None):
        self.power_button.setIcon(ui_icon("power", theme=theme))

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
        self.adult_button.setProperty("adult", enabled)
        self.adult_button.style().unpolish(self.adult_button)
        self.adult_button.style().polish(self.adult_button)


class PageContainer(QWidget):
    def __init__(self, title, content, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = HeaderBar(title)
        layout.addWidget(self.header)
        layout.addWidget(content, 1)
