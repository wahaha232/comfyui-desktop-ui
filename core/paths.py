import sys
from pathlib import Path


def _project_dir():
    return Path(__file__).resolve().parent.parent


def resource_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return _project_dir()


def user_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _project_dir()
