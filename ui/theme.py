from qt_material import apply_stylesheet

THEMES = {
    "dark": "dark_teal.xml",
    "light": "light_teal.xml",
}


def apply_theme(app, key="dark"):
    apply_stylesheet(app, theme=THEMES.get(str(key), THEMES["dark"]))
