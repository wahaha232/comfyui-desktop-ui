import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_config():
    cfg = {}
    for name in ("config.json", "config.local.json"):
        path = BASE_DIR / name
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"{name} 必須是 JSON 物件")
            cfg.update(data)
    return cfg
