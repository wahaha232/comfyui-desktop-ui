import json
import random
import threading
import time
from pathlib import Path

import requests
import websocket
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from core.comfy_client import ComfyError


def friendly_error(exc):
    if isinstance(exc, websocket.WebSocketException):
        return "ComfyUI 沒有回應，請按右上角啟動"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "ComfyUI 沒有回應，請按右上角啟動"
    if isinstance(exc, requests.exceptions.Timeout):
        return "ComfyUI 回應逾時，請確認服務是否正常"
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return "ComfyUI 沒有回應，請按右上角啟動"
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in (10061, 10060, 111):
        return "ComfyUI 沒有回應，請按右上角啟動"
    if isinstance(exc, ComfyError):
        return str(exc)
    text = str(exc) or exc.__class__.__name__
    if text == "已取消":
        return "已中斷"
    return text


class FunctionWorker(QThread):
    result = Signal(object)
    error = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.result.emit(self._fn())
        except Exception as exc:
            self.error.emit(friendly_error(exc))


class GenerateWorker(QThread):
    progress = Signal(int, int, str)
    preview = Signal(QImage)
    finished_ok = Signal(list)
    failed = Signal(str)
    notice = Signal(str)

    def __init__(
        self,
        runner,
        name,
        values,
        adult_mode=False,
        parent=None,
        extra_sidecar=None,
        settings=None,
        translator=None,
    ):
        super().__init__(parent)
        self.runner = runner
        self.name = name
        self.values = dict(values or {})
        self.adult_mode = bool(adult_mode)
        self.extra_sidecar = dict(extra_sidecar or {})
        self.settings = settings
        self.translator = translator
        self._interrupting = False
        client = getattr(self.runner, "client", None)
        self._task = client.new_task() if client is not None and hasattr(client, "new_task") else None

    def current_seed(self):
        return self.values.get("seed")

    def request_interrupt(self):
        if self._task is not None:
            with self._task._lock:
                self._task.cancel_requested = True
        if self._interrupting:
            return
        self._interrupting = True
        threading.Thread(target=self._do_interrupt, daemon=True).start()

    def _do_interrupt(self):
        try:
            if self.isRunning() or self._task is not None:
                self.runner.client.interrupt(task=self._task)
        except Exception as exc:
            self.notice.emit(f"中斷失敗：{exc}")
        finally:
            self._interrupting = False

    def run(self):
        if self.translator is not None:
            auto = False
            if self.settings is not None:
                auto = bool(self.settings.get("auto_translate", False))
            if auto:
                original = str(self.values.get("positive") or "")
                if self.translator.needed(original):
                    translated = self.translator.translate(original)
                    if translated:
                        self.values["positive"] = translated
                        self.notice.emit(f"已翻譯：{translated[:40]}")
                    else:
                        self.notice.emit("翻譯服務暫時無法使用，已改用原文生成。")
        seed = self.values.get("seed", -1)
        try:
            seed = int(seed)
        except (TypeError, ValueError):
            seed = -1
        if seed == -1:
            self.values["seed"] = random.randint(0, 2**32 - 1)
        try:
            paths = self.runner.run(
                self.name,
                self.values,
                adult_mode=self.adult_mode,
                on_progress=self._on_progress,
                on_preview=self._on_preview,
                task=self._task,
            )
        except Exception as exc:
            self.failed.emit(friendly_error(exc))
            return
        self._write_sidecars(paths)
        self.finished_ok.emit(paths)

    def _on_progress(self, value, maximum, node):
        self.progress.emit(int(value or 0), int(maximum or 0), str(node or ""))

    def _on_preview(self, data):
        image = QImage.fromData(data)
        if not image.isNull():
            self.preview.emit(image)

    def _write_sidecars(self, paths):
        payload = {
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "workflow": self.name,
            "adult": self.adult_mode,
            "params": self.values,
            "images": [str(p) for p in paths],
        }
        payload.update(self.extra_sidecar)
        for path in paths:
            sidecar = Path(path).with_suffix(".json")
            try:
                sidecar.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            except OSError:
                continue


class StatsWorker(QThread):
    stats = Signal(dict)
    queue_count = Signal(int)

    def __init__(self, url, interval=5.0, timeout=5.0, parent=None):
        super().__init__(parent)
        self.url = url.rstrip("/")
        self.interval = float(interval)
        self.timeout = float(timeout)
        self._stop = False

    def stop(self):
        self._stop = True
        self.wait(6000)

    def run(self):
        while not self._stop:
            self.stats.emit(self._fetch("/system_stats"))
            queue = self._fetch("/queue")
            if isinstance(queue, dict):
                count = len(queue.get("queue_running") or []) + len(
                    queue.get("queue_pending") or []
                )
                self.queue_count.emit(count)
            if self._sleep(self.interval):
                break

    def _fetch(self, path):
        try:
            r = requests.get(f"{self.url}{path}", timeout=self.timeout)
            if r.status_code == 200:
                return r.json()
        except (requests.RequestException, ValueError):
            return {}
        return {}

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._stop:
                return True
            time.sleep(0.1)
        return self._stop
