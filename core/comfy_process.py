import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import requests

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

MAIN_RE = re.compile(r'"([^"]*main\.py)"|(\S*main\.py)')
PORT_RE = re.compile(r"--port(?:=|\s+)(\d+)")


class ComfyProcess:
    def __init__(self, comfy_root, log_path, comfy_url, port=8188):
        self.comfy_root = Path(comfy_root)
        self.log_path = Path(log_path)
        self.url = comfy_url.rstrip("/")
        self.port = int(port)
        self._proc = None
        self._log_file = None
        self._lock = threading.Lock()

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

    def _processes(self):
        script = (
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
            "Where-Object { $_.CommandLine -like '*main.py*' } | "
            "Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress"
        )
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                timeout=30,
                creationflags=CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        text = out.stdout.decode("utf-8", "replace").strip()
        if not text:
            return []
        try:
            data = json.loads(text)
        except ValueError:
            return []
        if isinstance(data, dict):
            data = [data]
        result = []
        for item in data:
            try:
                result.append((int(item.get("ProcessId")), str(item.get("CommandLine") or "")))
            except (TypeError, ValueError):
                continue
        return result

    def _belongs(self, command_line):
        match = MAIN_RE.search(command_line or "")
        if not match:
            return False
        script = Path(match.group(1) or match.group(2)).resolve()
        root = self.comfy_root.resolve()
        if root != script.parent and root not in script.parents:
            return False
        port = PORT_RE.search(command_line)
        port_number = int(port.group(1)) if port else 8188
        return port_number == self.port

    def find_pids(self):
        return [pid for pid, cmdline in self._processes() if self._belongs(cmdline)]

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
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return "already_running"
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
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.comfy_root),
                    stdout=fh,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    env=self._env(),
                    creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                )
            except OSError:
                self._close_log()
                raise
            proc = self._proc
        deadline = time.time() + wait
        while time.time() < deadline:
            if self.is_responsive(timeout=2):
                return "started"
            if proc.poll() is not None:
                with self._lock:
                    self._close_log()
                    self._proc = None
                return "exited"
            time.sleep(poll)
        if proc.poll() is None:
            return "starting"
        with self._lock:
            self._close_log()
            self._proc = None
        return "exited"

    def _close_log(self):
        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None

    def _kill(self, pid, force):
        cmd = ["taskkill", "/PID", str(pid), "/T"]
        if force:
            cmd.append("/F")
        subprocess.run(cmd, capture_output=True, creationflags=CREATE_NO_WINDOW)

    def _wait_gone(self, pids, timeout, poll=0.5):
        deadline = time.time() + timeout
        remaining = list(pids)
        while time.time() < deadline:
            remaining = [pid for pid in remaining if self._pid_alive(pid)]
            if not remaining:
                return []
            time.sleep(poll)
        return [pid for pid in remaining if self._pid_alive(pid)]

    @staticmethod
    def _pid_alive(pid):
        try:
            out = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return f'"{pid}"' in out.stdout.decode("mbcs", "replace")

    def stop(self, timeout=15, poll=0.5, grace=5):
        with self._lock:
            pids = set(self.find_pids())
            if self._proc is not None and self._proc.poll() is None:
                pids.add(self._proc.pid)
            pids = sorted(pids)
            if not pids:
                self._close_log()
                self._proc = None
                return []
            for pid in pids:
                self._kill(pid, force=False)
            remaining = self._wait_gone(pids, min(grace, timeout), poll)
            if remaining:
                for pid in remaining:
                    self._kill(pid, force=True)
                remaining = self._wait_gone(remaining, max(1.0, timeout - min(grace, timeout)), poll)
            self._close_log()
            self._proc = None
            if remaining:
                raise RuntimeError(f"無法結束 ComfyUI 程序：{remaining}")
            return pids

    def queue_busy(self, client):
        try:
            queue = client.get_queue()
        except Exception:
            return False
        return bool(queue.get("queue_running") or queue.get("queue_pending"))
