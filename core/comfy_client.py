import fnmatch
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import requests
import websocket

NODE_ERROR_TEXT = {
    "value_not_in_list": "值不在清單中",
    "required_input_missing": "缺少必填欄位",
    "invalid_input_type": "輸入類型錯誤",
    "return_type_mismatch": "節點連線類型不符",
    "exception_during_validation": "驗證時發生例外",
}


class ComfyError(Exception):
    def __init__(self, message, node_errors=None):
        super().__init__(message)
        self.node_errors = node_errors or {}


class ComfyTask:
    def __init__(self, client_id=None):
        self.client_id = str(client_id or uuid.uuid4())
        self.prompt_id = None
        self.cancel_requested = False
        self.cancelled = False
        self.finished = False
        self._lock = threading.Lock()


class ComfyClient:
    def __init__(self, comfy_url, output_dir, config=None):
        self.url = comfy_url.rstrip("/")
        self.output_dir = Path(output_dir)
        self.config = config or {}
        self.client_id = str(uuid.uuid4())
        self._lock = threading.Lock()
        self._client_ids = {self.client_id}
        self._active_tasks = {}
        self._default_task = None

    def new_task(self):
        task = ComfyTask()
        with self._lock:
            self._client_ids.add(task.client_id)
        return task

    @property
    def client_ids(self):
        with self._lock:
            return set(self._client_ids)

    def is_our_client(self, client_id):
        if not client_id:
            return False
        with self._lock:
            return str(client_id) in self._client_ids

    def _get(self, path, timeout=30):
        r = requests.get(f"{self.url}{path}", timeout=timeout)
        r.raise_for_status()
        return r.json()

    def _post(self, path, payload=None, timeout=60):
        r = requests.post(f"{self.url}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json() if r.text else {}

    def queue_prompt(self, workflow, client_id=None):
        cid = str(client_id or self.client_id)
        with self._lock:
            self._client_ids.add(cid)
        payload = {"prompt": workflow, "client_id": cid}
        try:
            res = self._post("/prompt", payload)
        except requests.HTTPError as exc:
            response = exc.response
            if response is not None and response.status_code == 400:
                try:
                    body = response.json()
                except ValueError:
                    body = {}
                raise ComfyError(
                    self._format_node_errors(body, workflow),
                    body.get("node_errors"),
                ) from None
            raise
        if res.get("error") or res.get("node_errors"):
            raise ComfyError(
                self._format_node_errors(res, workflow),
                res.get("node_errors"),
            )
        return res["prompt_id"]

    @staticmethod
    def _format_node_errors(payload, workflow):
        node_errors = payload.get("node_errors") or {}
        messages = []
        for node_id, info in node_errors.items():
            class_type = (
                info.get("class_type")
                or (workflow.get(str(node_id)) or {}).get("class_type")
                or "未知節點"
            )
            errors = info.get("errors") or []
            if not errors:
                messages.append(f"節點 {node_id}（{class_type}）：驗證失敗")
                continue
            for error in errors:
                extra = error.get("extra_info") or {}
                field = extra.get("input_name") or "?"
                err_type = error.get("type")
                detail = NODE_ERROR_TEXT.get(err_type) or error.get("message") or err_type or "未知錯誤"
                text = f"節點 {node_id}（{class_type}）的 {field}：{detail}"
                if error.get("details") and err_type not in NODE_ERROR_TEXT:
                    text += f"（{error['details']}）"
                messages.append(text)
        if not messages:
            error = payload.get("error")
            if isinstance(error, dict):
                messages.append(error.get("message") or error.get("type") or "未知錯誤")
            elif error:
                messages.append(str(error))
            else:
                messages.append("未知錯誤")
        return "ComfyUI 工作流錯誤：" + "；".join(messages)

    def run(self, workflow, on_progress=None, on_preview=None, timeout=900, task=None):
        if task is None:
            with self._lock:
                if (
                    self._default_task is not None
                    and self._default_task.prompt_id is None
                    and not self._default_task.finished
                ):
                    task = self._default_task
                else:
                    task = ComfyTask()
                    self._default_task = task
                self._client_ids.add(task.client_id)
        else:
            with self._lock:
                self._client_ids.add(task.client_id)

        prompt_id = None
        ws = websocket.WebSocket()
        ws.connect(self._ws_url(task.client_id))
        ws.settimeout(1.0)
        try:
            prompt_id = self.queue_prompt(workflow, client_id=task.client_id)
            with self._lock:
                with task._lock:
                    task.prompt_id = prompt_id
                    should_cancel = task.cancel_requested
                self._active_tasks[prompt_id] = task
            if should_cancel:
                self._cancel_queued(prompt_id, task=task)
                raise RuntimeError("已取消")
            self._listen(ws, prompt_id, on_progress, on_preview, timeout, task=task)
        finally:
            try:
                ws.close()
            except Exception as exc:
                print(f"關閉 WebSocket 失敗：{exc}", file=sys.stderr)
            with self._lock:
                with task._lock:
                    task.finished = True
                if prompt_id:
                    self._active_tasks.pop(prompt_id, None)
                if self._default_task is task:
                    self._default_task = None
        return prompt_id

    def _ws_url(self, client_id=None):
        cid = str(client_id or self.client_id)
        host = self.url.split("://", 1)[-1]
        scheme = "wss" if self.url.startswith("https://") else "ws"
        return f"{scheme}://{host}/ws?clientId={cid}"

    def _history_exists(self, prompt_id):
        try:
            return bool(self._get(f"/history/{prompt_id}").get(prompt_id))
        except requests.RequestException:
            return False

    def _listen(self, ws, prompt_id, on_progress, on_preview, timeout, task=None):
        deadline = time.time() + timeout
        last_message = time.time()
        while True:
            if task is not None and (task.cancelled or task.cancel_requested):
                raise RuntimeError("已取消")
            now = time.time()
            if now > deadline:
                raise TimeoutError(f"等待 ComfyUI 超過 {timeout} 秒")
            if now - last_message >= 5:
                if self._history_exists(prompt_id):
                    break
                last_message = now
            try:
                out = ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            last_message = time.time()
            if isinstance(out, (bytes, bytearray)):
                if on_preview and len(out) >= 8:
                    event_type = int.from_bytes(out[:4], "big")
                    if event_type == 1:
                        on_preview(bytes(out[8:]))
                    elif event_type == 4:
                        meta_len = int.from_bytes(out[4:8], "big")
                        if 0 < meta_len < len(out) - 8:
                            try:
                                meta = json.loads(bytes(out[8:8 + meta_len]).decode("utf-8"))
                            except (ValueError, UnicodeDecodeError):
                                meta = None
                            if isinstance(meta, dict) and meta.get("prompt_id") in (None, prompt_id):
                                on_preview(bytes(out[8 + meta_len:]))
                continue
            try:
                message = json.loads(out)
            except ValueError:
                continue
            mtype = message.get("type")
            data = message.get("data") or {}
            event_pid = data.get("prompt_id")
            if event_pid != prompt_id:
                if (
                    event_pid is None
                    and mtype in ("executing", "execution_success")
                    and (mtype == "execution_success" or data.get("node") is None)
                    and self._history_exists(prompt_id)
                ):
                    break
                continue
            if mtype == "progress":
                if on_progress:
                    on_progress(data.get("value", 0), data.get("max", 0), data.get("node"))
            elif mtype == "executing":
                if data.get("node") is None:
                    break
            elif mtype == "execution_success":
                break
            elif mtype == "execution_error":
                err = data.get("exception_message") or data.get("exception_type") or "未知錯誤"
                raise RuntimeError(f"ComfyUI 執行錯誤：{err}")
            elif mtype == "execution_interrupted":
                raise RuntimeError("已中斷")

    def interrupt(self, prompt_id=None, task=None):
        if task is not None:
            with task._lock:
                task.cancel_requested = True
                pid = prompt_id or task.prompt_id
            if not pid:
                return {}
            return self._cancel_queued(pid, task=task)

        if prompt_id:
            with self._lock:
                matched_task = self._active_tasks.get(prompt_id)
            if matched_task is not None:
                with matched_task._lock:
                    matched_task.cancel_requested = True
            return self._cancel_queued(prompt_id, task=matched_task)

        with self._lock:
            target = self._default_task
            if target is None:
                target = ComfyTask()
                target.cancel_requested = True
                self._default_task = target
                self._client_ids.add(target.client_id)
                return {}
        return self.interrupt(task=target)

    def _cancel_queued(self, prompt_id, task=None):
        if task is not None:
            with task._lock:
                task.cancel_requested = True
                task.cancelled = True
        for _ in range(10):
            try:
                queue = self.get_queue()
            except requests.RequestException:
                queue = {}
            running = [item[1] for item in queue.get("queue_running") or []]
            pending = [item[1] for item in queue.get("queue_pending") or []]
            if prompt_id in pending:
                return self._post("/queue", {"delete": [prompt_id]})
            if prompt_id in running:
                return self._post("/interrupt", {"prompt_id": prompt_id})
            if self._history_exists(prompt_id):
                return {}
            time.sleep(0.1)
        try:
            return self._post("/queue", {"delete": [prompt_id]})
        except requests.RequestException:
            return {}

    def clear_queue(self):
        return self._post("/queue", {"clear": True})

    def delete_queued(self, prompt_ids):
        ids = [str(pid) for pid in prompt_ids if pid]
        if not ids:
            return {}
        return self._post("/queue", {"delete": ids})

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
        root_resolved = self.output_dir.resolve()
        paths = []
        seen = set()
        outputs = entry.get("outputs") or {}
        for node_id in sorted(outputs):
            node_out = outputs[node_id] or {}
            media_items = []
            for key in ("images", "videos", "gifs"):
                media_items.extend(node_out.get(key) or [])
            for item in media_items:
                if not isinstance(item, dict) or not item.get("filename"):
                    continue
                filename = Path(str(item["filename"])).name
                subfolder = str(item.get("subfolder") or "").strip().strip("/\\")
                media_key = (subfolder, filename, item.get("type", "output"))
                if media_key in seen:
                    continue
                seen.add(media_key)
                r = requests.get(
                    f"{self.url}/view",
                    params={
                        "filename": item["filename"],
                        "subfolder": item.get("subfolder", ""),
                        "type": item.get("type", "output"),
                    },
                    timeout=120,
                )
                r.raise_for_status()
                safe_sub = Path(*[p for p in Path(subfolder).parts if p not in ("", ".", "..")]) if subfolder else Path()
                dest = (self.output_dir / safe_sub / filename).resolve()
                if root_resolved != dest and root_resolved not in dest.parents:
                    raise ComfyError(f"不安全的輸出路徑：{item['filename']}")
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
            base = str(name).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            key = base.lower()
            if key in seen or key in exclude:
                continue
            if any(fnmatch.fnmatch(key, pattern) for pattern in adult):
                continue
            seen.add(key)
            result.append(name)
        return result
