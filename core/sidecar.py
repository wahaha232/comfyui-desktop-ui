import json
import time
from pathlib import Path


def read_sidecar(path):
    try:
        data = json.loads(Path(path).with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def is_adult(path):
    return bool(read_sidecar(path).get("adult"))


def write_sidecar(path, payload):
    data = {"created": time.strftime("%Y-%m-%d %H:%M:%S")}
    data.update(payload or {})
    Path(path).with_suffix(".json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return data
