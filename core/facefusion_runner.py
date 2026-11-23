import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

PROGRESS_RE = re.compile(
    r"^(analysing|processing):\s*(\d+)%\|[^|]*\|\s*(\d+)/(\d+)\s*\[(\d+):(\d+)<(\d+):(\d+)"
)
CANCEL_WAIT = 15


class FaceFusionError(RuntimeError):
    pass


class ContentBlockedError(FaceFusionError):
    pass


class FaceFusionRunner:
    def __init__(
        self,
        ps1_path=r"G:\FaceResearch\run-facefusion.ps1",
        ffmpeg=r"G:\FaceResearch\bin\ffmpeg\bin\ffmpeg.exe",
        ffprobe=r"G:\FaceResearch\bin\ffmpeg\bin\ffprobe.exe",
    ):
        self.ps1_path = str(ps1_path)
        self.ffmpeg = str(ffmpeg)
        self.ffprobe = str(ffprobe)
        self._proc = None
        self._cancelled = False
        self._lock = threading.Lock()
        self.phase = ""

    def _build_command(self, source, target, output, face_index, enhance, trim, output_quality=None):
        processors = ["face_swapper"]
        if enhance:
            processors.append("face_enhancer")
        cmd = [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            self.ps1_path,
            "headless-run",
            "-s",
            str(source),
            "-t",
            str(target),
            "-o",
            str(output),
            "--processors",
            *processors,
            "--execution-providers",
            "cuda",
            "--log-level",
            "info",
        ]
        if face_index is not None and int(face_index) >= 0:
            cmd += [
                "--face-selector-mode",
                "reference",
                "--reference-face-position",
                str(int(face_index)),
            ]
        else:
            cmd += ["--face-selector-mode", "many"]
        if trim:
            start, end = trim
            if start is not None:
                cmd += ["--trim-frame-start", str(int(start))]
            if end is not None:
                cmd += ["--trim-frame-end", str(int(end))]
        if output_quality is not None:
            is_video = str(output).lower().endswith((".mp4", ".mov", ".mkv", ".webm", ".avi"))
            flag = "--output-video-quality" if is_video else "--output-image-quality"
            cmd += [flag, str(int(output_quality))]
        return cmd

    def swap(
        self,
        source,
        target,
        output,
        face_index=None,
        trim=None,
        enhance=True,
        on_progress=None,
        output_quality=None,
    ):
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            output.unlink()
        cmd = self._build_command(source, target, output, face_index, enhance, trim, output_quality)
        self._cancelled = False
        self.phase = ""
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        with self._lock:
            self._proc = proc
        lines = []
        try:
            self._pump(proc, lines, on_progress)
            proc.wait()
        finally:
            with self._lock:
                self._proc = None
        text = "\n".join(lines)
        if self._cancelled:
            raise FaceFusionError("已取消換臉")
        if "nsfw" in text.lower() or "content check" in text.lower():
            raise ContentBlockedError("此內容被 FaceFusion 的內容檢查擋下")
        if "no source face detected" in text.lower():
            raise FaceFusionError("來源臉偵測不到臉，請換一張清楚的正面臉")
        if "no target face detected" in text.lower():
            raise FaceFusionError("目標圖偵測不到臉")
        if proc.returncode not in (0, None):
            raise FaceFusionError(self._tail_message(lines) or f"FaceFusion 結束代碼 {proc.returncode}")
        if not output.exists():
            raise FaceFusionError("FaceFusion 沒有產出檔案（可能偵測不到臉）")
        if on_progress:
            on_progress(100, 0)
        return str(output)

    def _pump(self, proc, lines, on_progress):
        buffer = b""
        while True:
            chunk = os.read(proc.stdout.fileno(), 8192)
            if not chunk:
                break
            buffer += chunk
            parts = re.split(rb"[\r\n]+", buffer)
            buffer = parts.pop()
            for part in parts:
                line = part.decode("utf-8", "replace").strip()
                if not line:
                    continue
                lines.append(line)
                match = PROGRESS_RE.match(line)
                if match and on_progress:
                    self.phase = match.group(1)
                    percent = int(match.group(2))
                    remaining = int(match.group(7)) * 60 + int(match.group(8))
                    on_progress(percent, remaining)
        tail = buffer.decode("utf-8", "replace").strip()
        if tail:
            lines.append(tail)

    @staticmethod
    def _tail_message(lines):
        for line in reversed(lines):
            if line.startswith("[FACEFUSION"):
                continue
            if "error" in line.lower() or "failed" in line.lower():
                return line.strip()
        return lines[-1].strip() if lines else ""

    def cancel(self):
        with self._lock:
            proc = self._proc
        self._cancelled = True
        if proc is None or proc.poll() is not None:
            return
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            proc.wait(timeout=CANCEL_WAIT)
        except subprocess.TimeoutExpired:
            pass

    def preview_frame(self, video, seconds, out_path=None):
        video = Path(video)
        if out_path is None:
            out_path = video.parent / f"{video.stem}_preview_{int(float(seconds))}.jpg"
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                self.ffmpeg,
                "-y",
                "-v",
                "error",
                "-ss",
                f"{float(seconds):.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_path),
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode != 0 or not out_path.exists():
            raise FaceFusionError(f"擷取畫面失敗：{result.stderr.strip()[:200]}")
        return str(out_path)

    def strip_audio(self, path):
        path = Path(path)
        temp = path.with_name(f"{path.stem}_noaudio{path.suffix}")
        result = subprocess.run(
            [
                self.ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(path),
                "-c",
                "copy",
                "-an",
                str(temp),
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode != 0 or not temp.exists():
            raise FaceFusionError(f"移除音訊失敗：{result.stderr.strip()[:200]}")
        temp.replace(path)
        return str(path)

    def probe(self, video):
        result = subprocess.run(
            [
                self.ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,r_frame_rate:format=duration",
                "-of",
                "json",
                str(video),
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode != 0:
            raise FaceFusionError(f"讀取影片資訊失敗：{result.stderr.strip()[:200]}")
        data = json.loads(result.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        duration = float((data.get("format") or {}).get("duration") or 0)
        fps = 0.0
        rate = str(stream.get("r_frame_rate") or "0/1")
        try:
            num, den = rate.split("/")
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        return {
            "duration": duration,
            "width": int(stream.get("width") or 0),
            "height": int(stream.get("height") or 0),
            "fps": fps,
            "frames": int(round(duration * fps)) if duration and fps else 0,
        }
