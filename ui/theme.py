from PySide6.QtGui import QFont, QFontDatabase
from qt_material import apply_stylesheet

THEMES = {
    "dark": "dark_teal.xml",
    "light": "light_teal.xml",
}

FONT_CANDIDATES = ("Microsoft JhengHei UI", "Microsoft JhengHei")


def _font_family():
    families = set(QFontDatabase.families())
    for name in FONT_CANDIDATES:
        if name in families:
            return name
    return ""


def _overrides(key):
    dark = key != "light"
    hover = "rgba(255, 255, 255, 0.08)" if dark else "rgba(0, 0, 0, 0.06)"
    pressed = "rgba(255, 255, 255, 0.14)" if dark else "rgba(0, 0, 0, 0.12)"
    disabled = "rgba(255, 255, 255, 0.35)" if dark else "rgba(0, 0, 0, 0.30)"
    primary = "#00bfa5" if dark else "#00897b"
    primary_hover = "#1de9b6" if dark else "#009688"
    primary_text = "#06231f" if dark else "#ffffff"
    track = "rgba(255, 255, 255, 0.06)" if dark else "rgba(0, 0, 0, 0.06)"
    segment_text = "#e6edf3" if dark else "#1f2937"
    segment_checked = "rgba(0, 191, 165, 0.30)" if dark else "rgba(0, 137, 123, 0.18)"
    family = _font_family()
    font_rule = f'font-family: "{family}";' if family else ""
    return f"""
* {{ {font_rule} text-transform: none; }}
QPushButton {{
    text-transform: none;
    border: none;
    background: transparent;
    padding: 5px 10px;
    border-radius: 6px;
}}
QToolButton, QCheckBox, QRadioButton, QLabel {{ text-transform: none; }}
QPushButton:hover {{ background-color: {hover}; }}
QPushButton:pressed {{ background-color: {pressed}; }}
QPushButton:disabled {{ color: {disabled}; background: transparent; }}
QPushButton[primary="true"], QPushButton[primary="true"]:default {{
    background-color: {primary};
    color: {primary_text};
    font-weight: bold;
    padding: 7px 16px;
}}
QPushButton[primary="true"]:hover {{ background-color: {primary_hover}; }}
QPushButton[primary="true"]:disabled {{ background-color: {hover}; color: {disabled}; }}
QPushButton[adult="true"] {{ background-color: #d97706; color: white; font-weight: bold; }}
QPushButton[segment="true"] {{
    background-color: rgba(128, 128, 128, 0.10);
    padding: 4px 6px;
    color: {segment_text};
}}
QPushButton[segment="true"]:hover {{ background-color: {hover}; }}
QPushButton[segment="true"]:checked {{
    background-color: {segment_checked};
    color: {segment_text};
    font-weight: bold;
}}
QToolButton {{ border: none; background: transparent; border-radius: 6px; padding: 4px; }}
QToolButton:hover {{ background-color: {hover}; }}
QProgressBar {{
    border: none;
    background-color: {track};
    border-radius: 3px;
    max-height: 6px;
}}
QProgressBar::chunk {{ background-color: {primary}; border-radius: 3px; }}
"""


def apply_theme(app, key="dark"):
    key = str(key)
    apply_stylesheet(app, theme=THEMES.get(key, THEMES["dark"]))
    family = _font_family()
    if family:
        font = QFont(app.font())
        font.setFamily(family)
        font.setCapitalization(QFont.MixedCase)
        app.setFont(font)
    app.setStyleSheet(app.styleSheet() + _overrides(key))
