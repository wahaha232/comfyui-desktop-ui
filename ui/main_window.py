import sys
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.comfy_client import ComfyClient
from core.comfy_process import ComfyProcess
from core.paths import resource_dir, user_dir
from core.settings import Settings
from ui.tab_faceswap_image import FaceSwapImageTab
from ui.tab_faceswap_video import FaceSwapVideoTab
from ui.tab_history import HistoryTab
from ui.tab_img2img import Img2ImgTab
from ui.tab_settings import SettingsTab
from ui.tab_tagger import TaggerTab
from ui.tab_txt2img import Txt2ImgTab
from ui.queue_panel import QueuePanel
from ui.widgets import ProgressBar
from ui.workers import FunctionWorker, StatsWorker

BASE_DIR = resource_dir()
USER_DIR = user_dir()

ERROR_HINTS = ("沒有回應", "錯誤", "失敗", "不存在", "逾時", "不能", "必須", "FaceFusion", "內容檢查", "偵測不到", "節點")

ADULT_STYLE = "QPushButton { background-color: #d97706; color: white; font-weight: bold; }"


class MainWindow(QMainWindow):
    def __init__(self, app, settings=None, parent=None):
        super().__init__(parent)
        self.app = app
        self.settings = settings or Settings()
        self.base_dir = BASE_DIR
        self.logs_dir = USER_DIR / "logs"
        self.client = self._make_client()
        self.process = ComfyProcess(
            self.settings.get("comfy_root", r"G:\ComfyUI"),
            self.logs_dir / "comfyui.log",
            self.client.url,
            port=self._url_port(self.client.url),
        )
        self.connected = False
        self._comfy_start_pending = False
        self.stats_worker = None
        self._workers = []

        self.setWindowTitle("ComfyUI 桌面版")
        self.setWindowIcon(qta.icon("mdi6.palette"))
        self.resize(1280, 820)
        self._restore_geometry()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._build_top_bar())
        self.progress = ProgressBar()
        self.tabs = QTabWidget()
        self._build_tabs()
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        self.statusBar().addWidget(self.progress, 1)
        self.statusBar().setSizeGripEnabled(True)
        self.queue_panel = QueuePanel(lambda: self.client)
        self.queue_panel.message.connect(self._on_message)
        self.queue_dock = QDockWidget("佇列", self)
        self.queue_dock.setObjectName("queue_dock")
        self.queue_dock.setWidget(self.queue_panel)
        self.queue_dock.setAllowedAreas(Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        self.addDockWidget(Qt.RightDockWidgetArea, self.queue_dock)
        self.queue_dock.hide()
        self.progress.queue_label.clicked.connect(self._toggle_queue_dock)

        self._start_stats()
        self._update_power_button()

    def _make_client(self):
        return ComfyClient(
            self.settings.get("comfy_url", "http://127.0.0.1:8188"),
            self.settings.get("output_dir", str(USER_DIR / "output")),
            config=self.settings.values,
        )

    @staticmethod
    def _url_port(url):
        try:
            return int(str(url).rstrip("/").rsplit(":", 1)[-1])
        except ValueError:
            return 8188

    def _build_top_bar(self):
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 6, 8, 6)
        self.conn_label = QLabel("未連線")
        self.url_label = QLabel(str(self.settings.get("comfy_url", "")))
        self.vram_label = QLabel("VRAM —")
        self.adult_button = QPushButton(qta.icon("mdi6.power"), "成人模式：關")
        self.adult_button.setCheckable(True)
        self.adult_button.setChecked(bool(self.settings.get("adult_mode", False)))
        self.adult_button.clicked.connect(self._adult_toggled)
        self._refresh_adult_button()
        self.power_button = QPushButton("啟動 ComfyUI")
        self.power_button.clicked.connect(self._toggle_comfy)
        layout.addWidget(self.conn_label)
        layout.addWidget(self.url_label)
        layout.addSpacing(12)
        layout.addWidget(self.vram_label)
        layout.addStretch(1)
        layout.addWidget(self.adult_button)
        layout.addWidget(self.power_button)
        self._set_connected(False)
        return bar

    def _workflows_dir(self):
        external = USER_DIR / "workflows"
        if external.exists():
            return external
        return self.base_dir / "workflows"

    def _build_tabs(self):
        workflows = self._workflows_dir()
        adult_getter = lambda: self.adult_button.isChecked()
        self.txt2img_tab = Txt2ImgTab(
            lambda: self.client, workflows, self.settings, adult_getter
        )
        self.img2img_tab = Img2ImgTab(
            lambda: self.client, workflows, self.settings, adult_getter
        )
        self.face_image_tab = FaceSwapImageTab(self.settings, lambda: self.client, workflows)
        self.face_video_tab = FaceSwapVideoTab(self.settings)
        self.caption_tab = TaggerTab(lambda: self.client, workflows, self.settings)
        self.history_tab = HistoryTab(self.settings)
        self.settings_tab = SettingsTab(self.settings, USER_DIR)
        self.tabs.addTab(self.txt2img_tab, qta.icon("mdi6.image"), "文生圖")
        self.tabs.addTab(self.img2img_tab, qta.icon("mdi6.image"), "圖生圖")
        self.tabs.addTab(self.face_image_tab, "換臉-圖片")
        self.tabs.addTab(self.face_video_tab, "換臉-影片")
        self.tabs.addTab(self.caption_tab, "反推提示詞")
        self.tabs.addTab(self.history_tab, "歷史")
        self.tabs.addTab(self.settings_tab, qta.icon("mdi6.cog"), "設定")

        for tab in (self.txt2img_tab, self.img2img_tab):
            tab.busy_changed.connect(self._on_busy)
            tab.progress_signal.connect(self.progress.update_progress)
            tab.message.connect(self._on_message)
        self.txt2img_tab.send_to_img2img.connect(self._send_to_img2img)
        self.img2img_tab.send_to_img2img.connect(self._send_to_img2img)
        for tab in (self.txt2img_tab, self.img2img_tab):
            tab.send_to_face.connect(self._send_to_face)
            tab.send_to_caption.connect(self._caption_from_result)
        self.face_image_tab.message.connect(self._on_message)
        self.face_image_tab.send_to_img2img.connect(self._send_to_img2img)
        self.face_video_tab.message.connect(self._on_message)
        self.history_tab.message.connect(self._on_message)
        self.history_tab.send_to_img2img.connect(self._send_to_img2img)
        self.history_tab.send_to_face.connect(self._send_to_face)
        self.history_tab.send_to_caption.connect(self._caption_from_result)
        self.history_tab.restore_requested.connect(self._restore_history)
        self.caption_tab.message.connect(self._on_message)
        self.caption_tab.send_to_txt2img.connect(self._caption_to_txt2img)
        self.caption_tab.send_to_img2img.connect(self._caption_to_img2img)
        self.settings_tab.theme_changed.connect(self._apply_theme)
        self.settings_tab.comfy_url_changed.connect(self._url_changed)

    def _select_tab(self, widget):
        self.tabs.setCurrentWidget(widget)

    def _send_to_img2img(self, path):
        self.img2img_tab.set_input_image(path)
        self._select_tab(self.img2img_tab)
        self._on_message("已把圖片送到圖生圖")

    def _send_to_face(self, path):
        self.face_image_tab.set_target_image(path)
        self._select_tab(self.face_image_tab)
        self._on_message("已把圖片送到換臉（目標圖）")

    def _restore_history(self, kind, values, path):
        tab = self.img2img_tab if kind == "img2img" else self.txt2img_tab
        input_image = str(values.get("input_image") or "")
        if kind == "img2img" and input_image and Path(input_image).exists():
            tab.set_input_image(input_image)
        tab._apply_state(values)
        tab._apply_pending_model()
        self._select_tab(tab)
        self._on_message("已還原參數")

    def _caption_from_result(self, path):
        self._select_tab(self.caption_tab)
        self.caption_tab.caption_image(path)

    @staticmethod
    def _join_prompt(base, text):
        base = (base or "").strip()
        return f"{base}, {text}" if base else text

    def _caption_to_txt2img(self, text, append):
        tab = self.txt2img_tab
        if append:
            tab.positive.setPlainText(self._join_prompt(tab.positive.toPlainText(), text))
        else:
            tab.positive.setPlainText(text)
        self._select_tab(tab)
        self._on_message("已把標籤送到文生圖")

    def _caption_to_img2img(self, text, path):
        tab = self.img2img_tab
        tab.positive.setPlainText(text)
        if path:
            tab.set_input_image(path)
        self._select_tab(tab)
        self._on_message("已把標籤送到圖生圖")

    def _on_busy(self, busy):
        if busy:
            self.progress.start()
        else:
            self.progress.finish()
            self._refresh_queue()

    def _on_message(self, text):
        self.statusBar().showMessage(str(text), 8000)
        if any(hint in str(text) for hint in ERROR_HINTS):
            QMessageBox.warning(self, "提示", str(text))

    def _adult_toggled(self):
        enabled = self.adult_button.isChecked()
        self.settings.set("adult_mode", enabled)
        try:
            self.settings.save()
        except OSError as exc:
            self._on_message(f"無法儲存設定：{exc}")
        self._refresh_adult_button()
        self.txt2img_tab.reload_models()
        self.img2img_tab.reload_models()
        self._on_message("已開啟成人模式" if enabled else "已關閉成人模式")

    def _refresh_adult_button(self):
        enabled = self.adult_button.isChecked()
        self.adult_button.setText("成人模式：開" if enabled else "成人模式：關")
        self.adult_button.setStyleSheet(ADULT_STYLE if enabled else "")

    def _toggle_comfy(self):
        if self.connected:
            self._ask_stop_comfy()
        else:
            self._start_comfy()

    def _start_comfy(self):
        self.statusBar().showMessage("正在啟動 ComfyUI…")
        worker = FunctionWorker(self.process.start, self)
        worker.result.connect(self._start_done)
        worker.error.connect(lambda text: self._on_message(f"啟動失敗：{text}"))
        self._track(worker)
        worker.start()

    def _start_done(self, status):
        if status == "started":
            self._on_message("ComfyUI 已啟動")
        elif status == "already_running":
            self._on_message("ComfyUI 已在執行")
        elif status == "starting":
            self._comfy_start_pending = True
            self._on_message("ComfyUI 仍在啟動中，連線後會自動更新狀態")
        else:
            self._on_message("ComfyUI 啟動後立即結束，請查看 logs\\comfyui.log")
        self._restart_stats()

    def _ask_stop_comfy(self):
        def queue_task():
            try:
                return self.client.get_queue()
            except Exception:
                return {}

        worker = FunctionWorker(queue_task, self)
        worker.result.connect(self._confirm_stop)
        worker.error.connect(lambda _text: self._confirm_stop({}))
        self._track(worker)
        worker.start()

    def _confirm_stop(self, queue):
        busy = bool(queue.get("queue_running") or queue.get("queue_pending"))
        text = "ComfyUI 有任務正在執行或排隊，Telegram Bot 或其他程式可能正在使用。仍要關閉嗎？"
        if not busy:
            text = "要關閉 ComfyUI 嗎？"
        answer = QMessageBox.question(
            self,
            "關閉 ComfyUI",
            text,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.statusBar().showMessage("正在關閉 ComfyUI…")
        worker = FunctionWorker(self.process.stop, self)
        worker.result.connect(lambda pids: self._on_message(f"已關閉 ComfyUI（{len(pids)} 個程序）"))
        worker.error.connect(lambda text: self._on_message(f"關閉失敗：{text}"))
        self._track(worker)
        worker.start()

    def _track(self, worker):
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._forget(w))
        worker.finished.connect(worker.deleteLater)

    def _forget(self, worker):
        if worker in self._workers:
            self._workers.remove(worker)

    def _start_stats(self):
        if self.stats_worker is not None:
            return
        worker = StatsWorker(self.client.url)
        worker.stats.connect(self._on_stats)
        worker.queue_count.connect(self.progress.set_queue)
        self.stats_worker = worker
        worker.start()

    def _restart_stats(self):
        if self.stats_worker is not None:
            self.stats_worker.stop()
            self.stats_worker = None
        self._start_stats()

    def _on_stats(self, data):
        was_connected = self.connected
        connected = bool(data)
        self._set_connected(connected)
        if connected and not was_connected and self._comfy_start_pending:
            self._comfy_start_pending = False
            self._on_message("ComfyUI 已啟動")
        devices = data.get("devices") or []
        if devices:
            device = devices[0]
            try:
                total = float(device.get("vram_total") or 0) / 1024**3
                free = float(device.get("vram_free") or 0) / 1024**3
                self.vram_label.setText(f"VRAM {total - free:.1f} / {total:.0f} GB")
            except (TypeError, ValueError):
                self.vram_label.setText("VRAM —")
        else:
            self.vram_label.setText("VRAM —")
        self._update_power_button()

    def _set_connected(self, connected):
        self.connected = connected
        if connected:
            self.conn_label.setText("已連線")
            self.conn_label.setStyleSheet("color: #16a34a; font-weight: bold;")
        else:
            self.conn_label.setText("未連線")
            self.conn_label.setStyleSheet("color: #dc2626; font-weight: bold;")
        self.url_label.setText(str(self.settings.get("comfy_url", "")))

    def _update_power_button(self):
        self.power_button.setText("關閉 ComfyUI" if self.connected else "啟動 ComfyUI")

    def _refresh_queue(self):
        pass

    def _toggle_queue_dock(self):
        visible = not self.queue_dock.isVisible()
        self.queue_dock.setVisible(visible)
        if visible:
            self.queue_panel.refresh()

    def _apply_theme(self, key):
        from ui.theme import apply_theme

        apply_theme(self.app, key)

    def _url_changed(self, url):
        self.client = self._make_client()
        self.process = ComfyProcess(
            self.settings.get("comfy_root", r"G:\ComfyUI"),
            self.logs_dir / "comfyui.log",
            self.client.url,
            port=self._url_port(self.client.url),
        )
        self._set_connected(False)
        self._restart_stats()
        self.txt2img_tab.reload_models()
        self.img2img_tab.reload_models()
        self._on_message("ComfyUI 網址已更新")

    def _restore_geometry(self):
        win = self.settings.get_window()
        size = win.get("size")
        if isinstance(size, list) and len(size) == 2:
            self.resize(int(size[0]), int(size[1]))
        geometry = win.get("geometry")
        if isinstance(geometry, str) and geometry:
            try:
                self.restoreGeometry(QByteArray.fromHex(geometry.encode("ascii")))
            except (ValueError, TypeError):
                pass

    def closeEvent(self, event):
        active = [
            tab
            for tab in (
                self.txt2img_tab,
                self.img2img_tab,
                self.face_image_tab,
                self.face_video_tab,
            )
            if tab.has_active_task()
        ]
        if active:
            answer = QMessageBox.question(
                self,
                "關閉",
                "目前有任務正在執行，關閉會中斷它。確定要關閉嗎？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            for tab in active:
                try:
                    tab.interrupt_and_wait(10000)
                except Exception:
                    pass
        for tab in (
            self.txt2img_tab,
            self.img2img_tab,
            self.caption_tab,
            self.face_image_tab,
            self.face_video_tab,
        ):
            try:
                tab.save_state()
            except Exception:
                pass
        self.settings.set_window(
            size=[self.width(), self.height()],
            geometry=bytes(self.saveGeometry().toHex()).decode("ascii"),
        )
        try:
            self.settings.save()
        except OSError:
            pass
        if self.stats_worker is not None:
            self.stats_worker.stop()
            self.stats_worker = None
        for worker in list(self._workers):
            if worker.isRunning():
                worker.wait(2000)
        super().closeEvent(event)
