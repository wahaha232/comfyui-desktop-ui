import fnmatch
import json
import time
import uuid
from pathlib import Path

import requests
import websocket


class ComfyClient:
    def __init__(self, comfy_url, output_dir, config=None):
        self.url = comfy_url.rstrip("/")
        self.output_dir = Path(output_dir)
        self.config = config or {}
        self.client_id = str(uuid.uuid4())

    def _get(self, path, timeout=30):
        r = requests.get(f"{self.url}{path}", timeout=timeout)
        r.raise_for_status()
        return r.json()

    def _post(self, path, payload=None, timeout=60):
        r = requests.post(f"{self.url}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json() if r.text else {}

    def queue_prompt(self, workflow):
        res = self._post("/prompt", {"prompt": workflow, "client_id": self.client_id})
        if res.get("error") or res.get("node_errors"):
            raise RuntimeError(f"ComfyUI 拒絕工作流：{res.get('error') or res.get('node_errors')}")
        return res["prompt_id"]

    def run(self, workflow, on_progress=None, on_preview=None, timeout=900):
        prompt_id = self.queue_prompt(workflow)
        self._listen(prompt_id, on_progress, on_preview, timeout)
        return prompt_id

    def _ws_url(self):
        host = self.url.split("://", 1)[-1]
        scheme = "wss" if self.url.startswith("https://") else "ws"
        return f"{scheme}://{host}/ws?clientId={self.client_id}"

    def _listen(self, prompt_id, on_progress, on_preview, timeout):
        ws = websocket.WebSocket()
        ws.connect(self._ws_url())
        ws.settimeout(1.0)
        deadline = time.time() + timeout
        try:
            while True:
                if time.time() > deadline:
                    raise TimeoutError(f"等待 ComfyUI 超過 {timeout} 秒")
                try:
                    out = ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                if isinstance(out, (bytes, bytearray)):
                    if on_preview and len(out) > 8:
                        on_preview(bytes(out[8:]))
                    continue
                message = json.loads(out)
                mtype = message.get("type")
                data = message.get("data") or {}
                if data.get("prompt_id") not in (None, prompt_id):
                    continue
                if mtype == "progress":
                    if on_progress:
                        on_progress(data.get("value", 0), data.get("max", 0), data.get("node"))
                elif mtype == "executing":
                    if data.get("node") is None:
                        break
                elif mtype == "execution_error":
                    err = data.get("exception_message") or data.get("exception_type") or "未知錯誤"
                    raise RuntimeError(f"ComfyUI 執行錯誤：{err}")
                elif mtype == "execution_interrupted":
                    raise RuntimeError("已中斷")
        finally:
            ws.close()

    def interrupt(self):
        return self._post("/interrupt")

    def clear_queue(self):
        return self._post("/queue", {"clear": True})

    def get_queue(self):
        return self._get("/queue")

    def upload_image(self, path):
        path = Path(path)
        with path.open("rb") as fh:
            r = requests.post(
                f"{self.url}/upload/image",
                files={"image": (path.name, fh)},
                timeout=120,
            )
        r.raise_for_status()
        res = r.json()
        name = res.get("name") or path.name
        subfolder = res.get("subfolder") or ""
        return f"{subfolder}/{name}" if subfolder else name

    def get_outputs(self, prompt_id, timeout=60):
        deadline = time.time() + timeout
        entry = None
        while time.time() < deadline:
            entry = self._get(f"/history/{prompt_id}").get(prompt_id)
            if entry:
                break
            time.sleep(0.5)
        if not entry:
            raise RuntimeError("找不到輸出歷史紀錄")
        status = entry.get("status") or {}
        if status.get("status_str") == "error":
            raise RuntimeError("ComfyUI 執行失敗")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        outputs = entry.get("outputs") or {}
        for node_id in sorted(outputs):
            for image in outputs[node_id].get("images") or []:
                r = requests.get(
                    f"{self.url}/view",
                    params={
                        "filename": image["filename"],
                        "subfolder": image.get("subfolder", ""),
                        "type": image.get("type", "output"),
                    },
                    timeout=120,
                )
                r.raise_for_status()
                dest = self.output_dir / image.get("subfolder", "") / image["filename"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
                paths.append(str(dest))
        return paths

    def list_models(self, kind, adult_mode):
        if kind not in ("checkpoints", "loras"):
            raise ValueError("kind 只能是 checkpoints 或 loras")
        names = self._get(f"/models/{kind}")
        exclude = {str(n).lower() for n in self.config.get("exclude_models") or []}
        adult = []
        if not adult_mode:
            adult = [str(p).lower() for p in self.config.get("adult_models") or []]

        result = []
        seen = set()
        for name in names:
            base = str(name).rsplit("/", 1)[-1]
            key = base.lower()
            if key in seen or key in exclude:
                continue
            if any(fnmatch.fnmatch(key, pattern) for pattern in adult):
                continue
            seen.add(key)
            result.append(name)
        return result
