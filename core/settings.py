import json
from copy import deepcopy
from pathlib import Path

from core.paths import resource_dir, user_dir

BASE_DIR = resource_dir()


def _read_json(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _merge(base, override):
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _diff(base, data):
    out = {}
    for key, value in data.items():
        base_value = base.get(key)
        if isinstance(value, dict):
            if isinstance(base_value, dict):
                sub = _diff(base_value, value)
                if sub:
                    out[key] = sub
            elif value:
                out[key] = deepcopy(value)
        elif base_value != value:
            out[key] = deepcopy(value)
    return out


class Settings:
    def __init__(self, base_path=None, local_path=None):
        user_config = user_dir() / "config.json"
        default_base = user_config if user_config.exists() else BASE_DIR / "config.json"
        self.base_path = Path(base_path or default_base)
        self.local_path = Path(local_path or user_dir() / "config.local.json")
        self._base = {}
        self.values = {}
        self.load()

    def load(self):
        self._base = _read_json(self.base_path)
        local = _read_json(self.local_path)
        self.values = _merge(self._base, local)
        return self.values

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value

    def update(self, mapping):
        self.values.update(mapping)

    def get_tab(self, name):
        tabs = self.values.get("tabs") or {}
        params = tabs.get(name) if isinstance(tabs, dict) else None
        return dict(params) if isinstance(params, dict) else {}

    def set_tab(self, name, params):
        tabs = self.values.get("tabs")
        if not isinstance(tabs, dict):
            tabs = {}
            self.values["tabs"] = tabs
        tabs[name] = dict(params or {})

    def get_window(self):
        win = self.values.get("window") or {}
        return dict(win) if isinstance(win, dict) else {}

    def set_window(self, **fields):
        win = self.values.get("window")
        if not isinstance(win, dict):
            win = {}
            self.values["window"] = win
        win.update(fields)

    def save(self):
        data = _diff(self._base, self.values)
        self.local_path.parent.mkdir(parents=True, exist_ok=True)
        self.local_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return self.local_path
