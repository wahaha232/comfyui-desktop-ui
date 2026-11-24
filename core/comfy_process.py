import os
import subprocess
import time
from pathlib import Path

import requests

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)


class ComfyProcess:
    def __init__(self, comfy_root, log_path, comfy_url, port=8188):
        self.comfy_root = Path(comfy_root)
        self.log_path = Path(log_path)
        self.url = comfy_url.rstrip("/")
        self.port = int(port)
        self._proc = None
        self._log_file = None

    def _python_exe(self):
        return self.comfy_root / "python_embeded" / "python.exe"

    def _log_dir(self):
        return self.log_path.parent

    def is_responsive(self, timeout=3):
        try:
            r = requests.get(f"{self.url}/system_stats", timeout=timeout)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def find_pids(self):
        script = (
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
            "Where-Object { $_.CommandLine -like '*ComfyUI\\main.py*' } | "
            "ForEach-Object { $_.ProcessId }"
        )
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        pids = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.isdigit():
                pids.append(int(line))
        return pids

    def is_running(self):
        return bool(self.find_pids())

    def _env(self):
        env = os.environ.copy()
        temp = self.comfy_root / "_temp"
        cache = self.comfy_root / "_cache"
        hf_home = cache / "huggingface"
        pip_cache = cache / "pip"
        for path in (temp, hf_home, pip_cache):
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        env["TEMP"] = str(temp)
        env["TMP"] = str(temp)
        env["HF_HOME"] = str(hf_home)
        env["PIP_CACHE_DIR"] = str(pip_cache)
        return env

    def start(self, wait=120, poll=1.0):
        if self.find_pids() or self.is_responsive(timeout=2):
            return "already_running"
        self._log_dir().mkdir(parents=True, exist_ok=True)
        fh = open(self.log_path, "ab")
        fh.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} start =====\n".encode("utf-8"))
        fh.flush()
        cmd = [
            str(self._python_exe()),
            "-s",
            str(self.comfy_root / "ComfyUI" / "main.py"),
            "--windows-standalone-build",
            "--port",
            str(self.port),
            "--preview-method",
            "latent2rgb",
        ]
        self._log_file = fh
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.comfy_root),
            stdout=fh,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            env=self._env(),
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
        deadline = time.time() + wait
        while time.time() < deadline:
            if self.is_responsive(timeout=2):
                return "started"
            if self._proc.poll() is not None:
                return "exited"
            time.sleep(poll)
        if self._proc is not None and self._proc.poll() is None:
            return "starting"
        return "exited"

    def stop(self, timeout=15, poll=0.5):
        pids = self.find_pids()
        for pid in pids:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        if self._proc is not None:
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            self._proc = None
        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self.find_pids():
                return pids
            time.sleep(poll)
        return pids

    def queue_busy(self, client):
        try:
            queue = client.get_queue()
        except Exception:
            return False
        return bool(queue.get("queue_running") or queue.get("queue_pending"))
