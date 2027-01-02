"""Modern Obsidian / Porcelain Studio theme engine for ComfyUI Desktop UI."""

from PySide6.QtGui import QFont, QFontDatabase

from ui.icons import set_icon_theme

THEMES = {
    "dark": "obsidian_studio",
    "light": "porcelain_studio",
}

FONT_CANDIDATES = ("Microsoft JhengHei UI", "Microsoft JhengHei", "Segoe UI")

PALETTES = {
    "dark": {
        "bg": "#0e1117",
        "surface": "#151923",
        "surface_alt": "#1b2130",
        "elevated": "#22293a",
        "rail": "#11151e",
        "header": "#121620",
        "canvas": "#0a0d12",
        "border": "#252d3f",
        "border_strong": "#334155",
        "text": "#f1f5f9",
        "text_secondary": "#94a3b8",
        "text_muted": "#64748b",
        "accent": "#14b8a6",
        "accent_hover": "#2dd4bf",
        "accent_pressed": "#0d9488",
        "accent_fg": "#042f2e",
        "accent_soft": "rgba(20, 184, 166, 0.16)",
        "accent_border": "rgba(45, 212, 191, 0.45)",
        "hover": "rgba(148, 163, 184, 0.12)",
        "pressed": "rgba(148, 163, 184, 0.20)",
        "disabled_fg": "#475569",
        "disabled_bg": "rgba(148, 163, 184, 0.06)",
        "danger": "#ef4444",
        "danger_soft": "rgba(239, 68, 68, 0.16)",
        "warning": "#d97706",
        "warning_hover": "#f59e0b",
        "success": "#22c55e",
        "pill_bg": "#1a202e",
        "scroll_handle": "#334155",
        "scroll_hover": "#475569",
    },
    "light": {
        "bg": "#f3f6fa",
        "surface": "#ffffff",
        "surface_alt": "#f8fafc",
        "elevated": "#eef2f7",
        "rail": "#eaf0f6",
        "header": "#ffffff",
        "canvas": "#e9eef5",
        "border": "#d8e1ec",
        "border_strong": "#cbd5e1",
        "text": "#0f172a",
        "text_secondary": "#475569",
        "text_muted": "#64748b",
        "accent": "#0d9488",
        "accent_hover": "#0f766e",
        "accent_pressed": "#115e59",
        "accent_fg": "#ffffff",
        "accent_soft": "rgba(13, 148, 136, 0.12)",
        "accent_border": "rgba(13, 148, 136, 0.42)",
        "hover": "rgba(15, 23, 42, 0.06)",
        "pressed": "rgba(15, 23, 42, 0.11)",
        "disabled_fg": "#94a3b8",
        "disabled_bg": "rgba(15, 23, 42, 0.04)",
        "danger": "#dc2626",
        "danger_soft": "rgba(220, 38, 38, 0.10)",
        "warning": "#d97706",
        "warning_hover": "#b45309",
        "success": "#16a34a",
        "pill_bg": "#f1f5f9",
        "scroll_handle": "#cbd5e1",
        "scroll_hover": "#94a3b8",
    },
}


def get_palette(key="dark"):
    return PALETTES["light" if str(key) == "light" else "dark"]


def _font_family():
    families = set(QFontDatabase.families())
    for name in FONT_CANDIDATES:
        if name in families:
            return name
    return ""


def build_stylesheet(key="dark"):
    c = get_palette(key)
    family = _font_family()
    font_rule = f'font-family: "{family}";' if family else ""
    return f"""
* {{
    {font_rule}
    text-transform: none;
    outline: none;
}}

QMainWindow, QDialog {{
    background-color: {c["bg"]};
    color: {c["text"]};
}}

QWidget {{
    color: {c["text"]};
    font-size: 13px;
}}

QLabel {{
    background: transparent;
    color: {c["text"]};
}}
QLabel[muted="true"] {{
    color: {c["text_muted"]};
    font-size: 11px;
}}

/* Navigation Rail */
NavRail {{
    background-color: {c["rail"]};
    border-right: 1px solid {c["border"]};
}}
NavRail QToolButton {{
    border: none;
    border-left: 3px solid transparent;
    border-radius: 10px;
    background: transparent;
    padding: 6px;
}}
NavRail QToolButton:hover {{
    background-color: {c["hover"]};
}}
NavRail QToolButton:checked {{
    background-color: {c["accent_soft"]};
    border-left: 3px solid {c["accent"]};
}}

/* Header Bar */
HeaderBar {{
    background-color: {c["header"]};
    border-bottom: 1px solid {c["border"]};
}}
QLabel#HeaderTitle {{
    font-size: 16px;
    font-weight: 700;
    color: {c["text"]};
}}
QFrame#StatusPill, QLabel#MetricPill {{
    background-color: {c["pill_bg"]};
    border: 1px solid {c["border"]};
    border-radius: 13px;
    padding: 2px 10px;
    color: {c["text_secondary"]};
    font-size: 12px;
}}
QFrame#StatusPill {{
    padding: 0px 10px;
}}

/* Collapsible Cards */
CollapsibleCard {{
    background-color: {c["surface"]};
    border: 1px solid {c["border"]};
    border-radius: 10px;
}}
CollapsibleCard QToolButton#CardHeader {{
    background: transparent;
    border: none;
    border-radius: 6px;
    text-align: left;
    padding: 4px 6px;
    font-weight: 600;
    color: {c["text"]};
}}
CollapsibleCard QToolButton#CardHeader:hover {{
    background-color: {c["hover"]};
}}

/* Preview & Drop Zones */
PreviewPane {{
    background-color: {c["canvas"]};
    border: 1px solid {c["border"]};
    border-radius: 12px;
}}
PreviewPane QToolButton {{
    background-color: {c["surface_alt"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    padding: 4px;
}}
PreviewPane QToolButton:hover {{
    background-color: {c["elevated"]};
    border-color: {c["accent_border"]};
}}

ImageDropBox, SafeImageDropBox, VideoDropBox {{
    background-color: {c["surface_alt"]};
    border: 1.5px dashed {c["border_strong"]};
    border-radius: 10px;
}}
ImageDropBox:hover, SafeImageDropBox:hover, VideoDropBox:hover {{
    border-color: {c["accent"]};
    background-color: {c["accent_soft"]};
}}

/* Buttons */
QPushButton {{
    background-color: {c["surface_alt"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 7px;
    padding: 5px 12px;
    min-height: 20px;
}}
QPushButton:hover {{
    background-color: {c["elevated"]};
    border-color: {c["border_strong"]};
}}
QPushButton:pressed {{
    background-color: {c["pressed"]};
}}
QPushButton:disabled {{
    color: {c["disabled_fg"]};
    background-color: {c["disabled_bg"]};
    border-color: transparent;
}}

QPushButton[flat="true"] {{
    background: transparent;
    border-color: transparent;
}}
QPushButton[flat="true"]:hover {{
    background-color: {c["hover"]};
}}

QPushButton[primary="true"], QPushButton[primary="true"]:default {{
    background-color: {c["accent"]};
    color: {c["accent_fg"]};
    border: 1px solid {c["accent"]};
    font-weight: 700;
    padding: 7px 16px;
}}
QPushButton[primary="true"]:hover {{
    background-color: {c["accent_hover"]};
    border-color: {c["accent_hover"]};
}}
QPushButton[primary="true"]:pressed {{
    background-color: {c["accent_pressed"]};
}}
QPushButton[primary="true"]:disabled {{
    background-color: {c["disabled_bg"]};
    color: {c["disabled_fg"]};
    border-color: {c["border"]};
}}

QPushButton[danger="true"] {{
    background-color: {c["danger_soft"]};
    color: {c["danger"]};
    border: 1px solid rgba(239, 68, 68, 0.35);
    font-weight: 600;
}}
QPushButton[danger="true"]:hover {{
    background-color: {c["danger"]};
    color: #ffffff;
}}

QPushButton[adult="true"] {{
    background-color: {c["warning"]};
    color: #ffffff;
    border: 1px solid {c["warning"]};
    font-weight: 700;
}}
QPushButton[adult="true"]:hover {{
    background-color: {c["warning_hover"]};
}}

QPushButton[segment="true"] {{
    background-color: {c["surface_alt"]};
    color: {c["text_secondary"]};
    border: 1px solid {c["border"]};
    border-radius: 7px;
    padding: 4px 8px;
}}
QPushButton[segment="true"]:hover {{
    background-color: {c["elevated"]};
    color: {c["text"]};
}}
QPushButton[segment="true"]:checked {{
    background-color: {c["accent_soft"]};
    color: {c["accent_hover"] if key != "light" else c["accent"]};
    border: 1px solid {c["accent_border"]};
    font-weight: 700;
}}

QPushButton[chip="true"] {{
    background-color: {c["surface_alt"]};
    color: {c["text_secondary"]};
    border: 1px solid {c["border"]};
    border-radius: 13px;
    padding: 2px 10px;
    font-size: 12px;
}}
QPushButton[chip="true"]:hover {{
    background-color: {c["accent_soft"]};
    color: {c["text"]};
    border-color: {c["accent_border"]};
}}

QToolButton {{
    border: 1px solid transparent;
    background: transparent;
    border-radius: 7px;
    padding: 4px;
    color: {c["text"]};
}}
QToolButton:hover {{
    background-color: {c["hover"]};
}}

/* Inputs */
QPlainTextEdit, QTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background-color: {c["surface_alt"]};
    color: {c["text"]};
    border: 1px solid {c["border"]};
    border-radius: 7px;
    padding: 5px 8px;
    selection-background-color: {c["accent"]};
    selection-color: {c["accent_fg"]};
}}
QPlainTextEdit:focus, QTextEdit:focus, QLineEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {{
    border: 1px solid {c["accent"]};
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 18px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {c["hover"]};
    border-radius: 3px;
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: {c["surface"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 6px;
    selection-background-color: {c["accent_soft"]};
    selection-color: {c["text"]};
    padding: 4px;
}}

/* Sliders */
QSlider::groove:horizontal {{
    height: 4px;
    background: {c["border"]};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {c["accent"]};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {c["text"]};
    border: 2px solid {c["accent"]};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{
    background: {c["accent_hover"]};
}}

/* CheckBoxes */
QCheckBox {{
    spacing: 8px;
    color: {c["text"]};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1.5px solid {c["border_strong"]};
    background: {c["surface_alt"]};
}}
QCheckBox::indicator:hover {{
    border-color: {c["accent"]};
}}
QCheckBox::indicator:checked {{
    background-color: {c["accent"]};
    border-color: {c["accent"]};
}}

/* Lists, ScrollAreas & Splitters */
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QListWidget, QListView {{
    background-color: {c["surface_alt"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    padding: 4px;
    color: {c["text"]};
}}
QListWidget::item, QListView::item {{
    border-radius: 6px;
    padding: 4px;
}}
QListWidget::item:selected, QListView::item:selected {{
    background-color: {c["accent_soft"]};
    border: 1px solid {c["accent_border"]};
    color: {c["text"]};
}}

QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:hover {{
    background: {c["accent_soft"]};
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c["scroll_handle"]};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c["scroll_hover"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c["scroll_handle"]};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {c["scroll_hover"]};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Progress Bar */
QProgressBar {{
    border: none;
    background-color: {c["border"]};
    border-radius: 3px;
    max-height: 6px;
}}
QProgressBar::chunk {{
    background-color: {c["accent"]};
    border-radius: 3px;
}}

/* Menus & Tooltips */
QMenu {{
    background-color: {c["surface"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 16px;
    border-radius: 5px;
}}
QMenu::item:selected {{
    background-color: {c["accent_soft"]};
}}
QMenu::separator {{
    height: 1px;
    background: {c["border"]};
    margin: 4px 8px;
}}
QToolTip {{
    background-color: {c["surface"]};
    color: {c["text"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 6px;
    padding: 4px 8px;
}}

/* Status Bar & Dock */
QStatusBar {{
    background-color: {c["header"]};
    border-top: 1px solid {c["border"]};
    color: {c["text_secondary"]};
}}
QDockWidget {{
    color: {c["text"]};
    titlebar-close-icon: none;
}}
QDockWidget::title {{
    background-color: {c["header"]};
    border-bottom: 1px solid {c["border"]};
    padding: 6px 10px;
    font-weight: 600;
}}
"""


def apply_theme(app, key="dark"):
    key = "light" if str(key) == "light" else "dark"
    set_icon_theme(key)
    family = _font_family()
    if family:
        font = QFont(app.font())
        font.setFamily(family)
        font.setPointSize(10)
        font.setCapitalization(QFont.MixedCase)
        app.setFont(font)
    app.setStyleSheet(build_stylesheet(key))
