import json
from pathlib import Path

from core.paths import resource_dir, user_dir


def _config_paths():
    dirs = []
    for folder in (resource_dir(), user_dir()):
        if folder not in dirs:
            dirs.append(folder)
    paths = [folder / "config.json" for folder in dirs]
    paths.append(user_dir() / "config.local.json")
    return paths


def load_config():
    cfg = {}
    for path in _config_paths():
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"{path.name} 格式錯誤：必須是 JSON 物件")
            cfg.update(data)
    return cfg
