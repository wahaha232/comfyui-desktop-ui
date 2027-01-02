"""Theme-aware Lucide-style (ISC open-source) SVG icon system & brand icon loader."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from core.paths import resource_dir

_CURRENT_THEME = "dark"

# Crisp 24x24 stroke SVG paths inspired by Lucide Icons (ISC License)
SVG_PATHS = {
    "txt2img": (
        '<rect x="3" y="3" width="18" height="18" rx="3"/>'
        '<circle cx="9" cy="9" r="2"/>'
        '<path d="m21 15-3.5-3.5a2 2 0 0 0-2.8 0L6 21"/>'
    ),
    "img2img": (
        '<path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>'
        '<path d="M18.375 2.625a2.121 2.121 0 1 1 3 3L12 15l-4 1 1-4Z"/>'
    ),
    "video": (
        '<rect x="2" y="4" width="20" height="16" rx="2.5"/>'
        '<path d="m10 9 5 3-5 3Z" fill="currentColor" stroke="none"/>'
    ),
    "tagger": (
        '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/>'
        '<circle cx="7.5" cy="7.5" r="1.25" fill="currentColor" stroke="none"/>'
    ),
    "faceswap_image": (
        '<circle cx="9" cy="8" r="3.5"/>'
        '<path d="M3 20c0-3.3 2.7-5.5 6-5.5"/>'
        '<circle cx="16.5" cy="11.5" r="3"/>'
        '<path d="M12 21c0-2.6 2-4.5 4.5-4.5s4.5 1.9 4.5 4.5"/>'
        '<path d="M15 4h5v5"/>'
        '<path d="m15 9 5-5"/>'
    ),
    "faceswap_video": (
        '<path d="m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.934a.5.5 0 0 0-.777-.416L16 11"/>'
        '<rect x="2" y="6" width="14" height="12" rx="2.5"/>'
        '<circle cx="9" cy="11" r="2"/>'
        '<path d="M6.2 15.8c.7-1.2 1.7-1.8 2.8-1.8s2.1.6 2.8 1.8"/>'
    ),
    "history": (
        '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/>'
        '<path d="M3 3v5h5"/>'
        '<path d="M12 7v5l3.5 2"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.08a1.65 1.65 0 0 0 .92-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.08a1.65 1.65 0 0 0 1.51.92H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    "queue": (
        '<path d="M4 6h16"/>'
        '<path d="M4 12h16"/>'
        '<path d="M4 18h10"/>'
        '<circle cx="19" cy="18" r="2"/>'
    ),
    "play": '<polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="2.5" fill="currentColor" stroke="none"/>',
    "folder": (
        '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>'
    ),
    "zoom": (
        '<circle cx="11" cy="11" r="7"/>'
        '<path d="m21 21-4.35-4.35"/>'
        '<path d="M11 8v6"/>'
        '<path d="M8 11h6"/>'
    ),
    "more": (
        '<circle cx="5" cy="12" r="1.75" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.75" fill="currentColor" stroke="none"/>'
        '<circle cx="19" cy="12" r="1.75" fill="currentColor" stroke="none"/>'
    ),
    "refresh": (
        '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
        '<path d="M3 3v5h5"/>'
        '<path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/>'
        '<path d="M16 16h5v5"/>'
    ),
    "dice": (
        '<rect x="3" y="3" width="18" height="18" rx="3"/>'
        '<circle cx="8.5" cy="8.5" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="15.5" cy="8.5" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="8.5" cy="15.5" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="15.5" cy="15.5" r="1.2" fill="currentColor" stroke="none"/>'
    ),
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "grid": (
        '<rect x="3" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1.5"/>'
    ),
    "palette": (
        '<circle cx="13.5" cy="6.5" r="1" fill="currentColor" stroke="none"/>'
        '<circle cx="17.5" cy="10.5" r="1" fill="currentColor" stroke="none"/>'
        '<circle cx="8.5" cy="7.5" r="1" fill="currentColor" stroke="none"/>'
        '<circle cx="6.5" cy="12.5" r="1" fill="currentColor" stroke="none"/>'
        '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>'
    ),
    "power": (
        '<path d="M12 2v10"/>'
        '<path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>'
    ),
    "chevron_down": '<path d="m6 9 6 6 6-6"/>',
    "chevron_right": '<path d="m9 18 6-6-6-6"/>',
    "sparkles": (
        '<path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/>'
    ),
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "copy": (
        '<rect x="9" y="9" width="13" height="13" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "trash": (
        '<path d="M3 6h18"/>'
        '<path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>'
        '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
    ),
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
}

PALETTE = {
    "dark": {
        "default": "#94a3b8",
        "active": "#2dd4bf",
        "primary_fg": "#042f2e",
        "muted": "#64748b",
        "danger": "#f87171",
        "warning": "#fbbf24",
    },
    "light": {
        "default": "#475569",
        "active": "#0d9488",
        "primary_fg": "#ffffff",
        "muted": "#94a3b8",
        "danger": "#dc2626",
        "warning": "#d97706",
    },
}


def set_icon_theme(theme):
    global _CURRENT_THEME
    _CURRENT_THEME = "light" if str(theme) == "light" else "dark"


def get_icon_theme():
    return _CURRENT_THEME


@lru_cache(maxsize=256)
def _render_svg_pixmap(svg_text, size=48):
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def icon(name, theme=None, color=None, active=False, role=None, size=48):
    """Return a crisp theme-aware QIcon for the given icon name."""
    t = "light" if str(theme or _CURRENT_THEME) == "light" else "dark"
    colors = PALETTE[t]
    if color is None:
        if role and role in colors:
            color = colors[role]
        else:
            color = colors["active"] if active else colors["default"]

    body = SVG_PATHS.get(name)
    if body is None:
        try:
            import qtawesome as qta

            return qta.icon(name, color=color)
        except Exception:
            return QIcon()

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.85" '
        f'stroke-linecap="round" stroke-linejoin="round" color="{color}">'
        f"{body}</svg>"
    )
    qicon = QIcon()
    qicon.addPixmap(_render_svg_pixmap(svg, size))
    if not active and role is None:
        active_color = colors["active"]
        svg_on = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
            f'fill="none" stroke="{active_color}" stroke-width="2.0" '
            f'stroke-linecap="round" stroke-linejoin="round" color="{active_color}">'
            f"{body}</svg>"
        )
        qicon.addPixmap(_render_svg_pixmap(svg_on, size), QIcon.Normal, QIcon.On)
        qicon.addPixmap(_render_svg_pixmap(svg_on, size), QIcon.Active, QIcon.On)
    return qicon


@lru_cache(maxsize=4)
def app_icon(size=128):
    """Load the ComfyUI Desktop UI brand icon from assets/app_icon.svg."""
    assets = resource_dir() / "assets"
    svg_path = assets / "app_icon.svg"
    if svg_path.exists():
        svg_text = svg_path.read_text(encoding="utf-8")
        qicon = QIcon()
        for px in (16, 24, 32, 48, 64, 128, 256):
            qicon.addPixmap(_render_svg_pixmap(svg_text, px))
        return qicon
    ico_path = assets / "app_icon.ico"
    if ico_path.exists():
        return QIcon(str(ico_path))
    return icon("sparkles", active=True, size=size)
