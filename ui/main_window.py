import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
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
from ui.tab_video import VideoTab
from ui.icons import app_icon
from ui.queue_panel import QueuePanel
from ui.shell import NavRail, PageContainer
from ui.widgets import CollapsibleCard, PreviewPane, ProgressBar
from ui.workers import FunctionWorker, StatsWorker

BASE_DIR = resource_dir()
USER_DIR = user_dir()

ERROR_PREFIXES = (
    "失敗",
    "錯誤",
    "無法",
    "ComfyUI 沒有回應",
    "ComfyUI 工作流錯誤",
    "ComfyUI 執行錯誤",
    "ComfyUI 工作流驗證錯誤",
)
ERROR_HINTS = ("沒有回應", "錯誤", "失敗", "不存在", "逾時", "不能", "必須", "FaceFusion", "內容檢查", "偵測不到", "節點")

NAV_PAGES = [
    ("txt2img", "txt2img", "文生圖"),
    ("img2img", "img2img", "圖生圖"),
    ("video", "video", "影片生成"),
    ("tagger", "tagger", "反推"),
    ("faceswap_image", "faceswap_image", "換臉-圖片"),
    ("faceswap_video", "faceswap_video", "換臉-影片"),
    ("history", "history", "歷史"),
]
NAV_BOTTOM_PAGES = [("settings", "settings", "設定")]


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
        self._comfy_busy = False
        self.stats_worker = None
        self._workers = []
        self.tray = None
        self._quitting = False
        self._tray_notice_target = None
        self._tray_notice_once = False
        self._busy_counts = {}
        self._last_errors = {}
        self._closing = False
        self._close_requested = False
        self._shutdown_deadline = 0.0
        self._last_output_dir = str(self.settings.get("output_dir") or "")

        self.setWindowTitle("ComfyUI 桌面版")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(1024, 700)
        self._restore_geometry()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.progress = ProgressBar()
        self.nav = NavRail(NAV_PAGES, NAV_BOTTOM_PAGES, self)
        self.tabs = QStackedWidget()
        self._build_tabs()
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        body_layout.addWidget(self.nav)
        body_layout.addWidget(self.tabs, 1)
        layout.addWidget(body, 1)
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
        self.nav.queue_clicked.connect(self._toggle_queue_dock)
        self.nav.page_selected.connect(self._nav_selected)

        self._start_stats()
        self._update_power_button()
        self._setup_tray()

    def _make_client(self):
        return ComfyClient(
            self.settings.get("comfy_url", "http://127.0.0.1:8188"),
            self.settings.get("output_dir", str(USER_DIR / "output")),
            config=self.settings.values,
        )

    @staticmethod
    def _url_port(url):
        try:
            parsed = urlparse(str(url))
            if parsed.port:
                return int(parsed.port)
            return 443 if parsed.scheme == "https" else 8188
        except ValueError:
            return 8188

    def _workflows_dir(self):
        external = USER_DIR / "workflows"
        if external.exists():
            return external
        return self.base_dir / "workflows"

    def _build_tabs(self):
        workflows = self._workflows_dir()
        self._adult_enabled = bool(self.settings.get("adult_mode", False))
        adult_getter = lambda: self.adult_button.isChecked() if getattr(self, "adult_button", None) is not None else self._adult_enabled
        self.txt2img_tab = Txt2ImgTab(
            lambda: self.client, workflows, self.settings, adult_getter
        )
        self.img2img_tab = Img2ImgTab(
            lambda: self.client, workflows, self.settings, adult_getter
        )
        self.face_image_tab = FaceSwapImageTab(self.settings, lambda: self.client, workflows)
        self.face_video_tab = FaceSwapVideoTab(self.settings)
        self.caption_tab = TaggerTab(lambda: self.client, workflows, self.settings)
        self.video_tab = VideoTab(lambda: self.client, workflows, self.settings)
        self.history_tab = HistoryTab(self.settings)
        self.settings_tab = SettingsTab(self.settings, USER_DIR)

        self._headers = []
        self._pages = {}
        self._containers = {}
        self._page_keys = {}
        specs = [
            ("txt2img", "文生圖", self.txt2img_tab),
            ("img2img", "圖生圖", self.img2img_tab),
            ("video", "影片生成", self.video_tab),
            ("tagger", "反推提示詞", self.caption_tab),
            ("faceswap_image", "換臉-圖片", self.face_image_tab),
            ("faceswap_video", "換臉-影片", self.face_video_tab),
            ("history", "歷史", self.history_tab),
            ("settings", "設定", self.settings_tab),
        ]
        for key, title, widget in specs:
            container = PageContainer(title, widget)
            container.header.adult_clicked.connect(
                lambda h=container.header: self._adult_toggled(h)
            )
            container.header.power_clicked.connect(self._toggle_comfy)
            self.tabs.addWidget(container)
            self._headers.append(container.header)
            self._pages[key] = widget
            self._containers[key] = container
            self._page_keys[widget] = key
            self._page_keys[container] = key

        first = self._headers[0]
        self.conn_label = first.conn_label
        self.vram_label = first.vram_label
        self.adult_button = first.adult_button
        self.power_button = first.power_button
        self.adult_button.setChecked(bool(self.settings.get("adult_mode", False)))
        self._refresh_adult_button()
        self.tabs.currentChanged.connect(self._page_changed)
        self._page_changed(self.tabs.currentIndex())

        for button in (
            getattr(self.txt2img_tab, "generate_button", None),
            getattr(self.img2img_tab, "generate_button", None),
            self.video_tab.generate_button,
            getattr(self.caption_tab, "run_button", None),
            getattr(self.face_image_tab, "start_button", None),
            getattr(self.face_video_tab, "start_button", None),
        ):
            self._mark_primary(button)

        for tab in (self.txt2img_tab, self.img2img_tab, self.video_tab):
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
        self.settings_tab.message.connect(self._on_message)
        self.settings_tab.saved.connect(self._settings_saved)
        self.settings_tab.favorite_tags_changed.connect(self.txt2img_tab._refresh_tags)
        self.settings_tab.favorite_tags_changed.connect(self.img2img_tab._refresh_tags)

    def _nav_selected(self, key):
        container = self._containers.get(key)
        if container is not None:
            self.tabs.setCurrentWidget(container)

    def _page_changed(self, index):
        key = self._page_keys.get(self.tabs.widget(index))
        if key:
            self.nav.set_current(key)

    @staticmethod
    def _mark_primary(button):
        if button is None:
            return
        button.setProperty("primary", True)
        button.style().unpolish(button)
        button.style().polish(button)

    def _select_tab(self, widget):
        key = self._page_keys.get(widget)
        container = self._containers.get(key)
        if container is not None:
            self.tabs.setCurrentWidget(container)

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
        tab = self.sender()
        if busy:
            if tab is not None:
                self._busy_counts[tab] = len(getattr(tab, "results", []))
            self.progress.start()
        else:
            self._refresh_queue()
            if tab is not None:
                before = self._busy_counts.pop(tab, None)
                error = self._last_errors.pop(tab, "")
                gained = len(getattr(tab, "results", [])) - (before or 0)
                if before is not None and not getattr(tab, "_interrupted", False):
                    key = self._page_keys.get(tab, "")
                    title = {"txt2img": "文生圖", "img2img": "圖生圖", "video": "影片生成"}.get(key, "生成")
                    if gained > 0:
                        self._notify(f"{title}完成", f"{gained} 個檔案", key)
                    elif error:
                        self._notify(f"{title}失敗", error, key)
            if not self._busy_counts:
                self.progress.finish()

    def _is_error_message(self, sender, text):
        first = str(text).splitlines()[0] if text else ""
        if sender in (self.face_image_tab, self.face_video_tab):
            return any(hint in first for hint in ERROR_HINTS)
        return first.startswith(ERROR_PREFIXES) or first.endswith("失敗") or "失敗：" in first

    def _on_message(self, text):
        self.statusBar().showMessage(str(text), 8000)
        sender = self.sender()
        text = str(text)
        is_error = self._is_error_message(sender, text)
        if sender is not None and sender in self._busy_counts and is_error:
            self._last_errors[sender] = text.splitlines()[0] if text else "未知錯誤"
        key = self._page_keys.get(sender, "") if sender is not None else ""
        first = text.splitlines()[0] if text else ""
        if sender is self.caption_tab and text == "反推完成":
            self._notify("反推完成", "標籤已產生", "tagger")
        elif sender is self.caption_tab and is_error:
            self._notify("反推失敗", first, "tagger")
        elif key in ("txt2img", "img2img") and text.startswith("已放大"):
            self._notify("放大完成", first, key)
        elif key in ("txt2img", "img2img") and text.startswith("放大失敗"):
            self._notify("放大失敗", first, key)
        if (
            is_error
            and not self.isHidden()
            and not self.isMinimized()
        ):
            QMessageBox.warning(self, "提示", text)

    def _adult_toggled(self, header=None):
        enabled = header.adult_button.isChecked() if header is not None else self.adult_button.isChecked()
        self.settings.set("adult_mode", enabled)
        try:
            self.settings.save()
        except OSError as exc:
            self._on_message(f"無法儲存設定：{exc}")
        self.adult_button.setChecked(enabled)
        self._refresh_adult_button()
        self.txt2img_tab.reload_models()
        self.img2img_tab.reload_models()
        self.txt2img_tab._refresh_tags()
        self.img2img_tab._refresh_tags()
        self._on_message("已開啟成人模式" if enabled else "已關閉成人模式")

    def _refresh_adult_button(self):
        enabled = self.adult_button.isChecked()
        for header in getattr(self, "_headers", []):
            header.set_adult(enabled)

    def _toggle_comfy(self):
        if self.connected:
            self._ask_stop_comfy()
        else:
            self._start_comfy()

    def _start_comfy(self):
        if self._comfy_busy:
            return
        self._set_comfy_busy(True)
        self.statusBar().showMessage("正在啟動 ComfyUI…")
        worker = FunctionWorker(self.process.start, self)
        worker.result.connect(self._start_done)
        worker.error.connect(lambda text: self._start_failed(text))
        self._track(worker, "啟動 ComfyUI")
        worker.start()

    def _start_failed(self, text):
        self._set_comfy_busy(False)
        self._on_message(f"啟動失敗：{text}")

    def _start_done(self, status):
        self._set_comfy_busy(False)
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
        self._track(worker, "查詢 ComfyUI 佇列")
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
        self._set_comfy_busy(True)
        self.statusBar().showMessage("正在關閉 ComfyUI…")
        worker = FunctionWorker(self.process.stop, self)
        worker.result.connect(self._stop_done)
        worker.error.connect(self._stop_failed)
        self._track(worker, "關閉 ComfyUI")
        worker.start()

    def _stop_done(self, pids):
        self._set_comfy_busy(False)
        self._set_connected(False)
        self._on_message(f"已關閉 ComfyUI（{len(pids)} 個程序）")
        self._restart_stats()

    def _stop_failed(self, text):
        self._set_comfy_busy(False)
        self._on_message(f"關閉失敗：{text}")

    def _track(self, worker, label="背景工作", cancellable=False):
        worker.job_label = label
        worker.job_cancellable = cancellable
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
        worker.queue_count.connect(self._on_queue_count)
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
        if connected and not was_connected:
            self.video_tab.reload_models()
            if self.txt2img_tab.model_combo.count() == 0:
                self.txt2img_tab.reload_models()
            if self.img2img_tab.model_combo.count() == 0:
                self.img2img_tab.reload_models()
        if connected and not was_connected and self._comfy_start_pending:
            self._comfy_start_pending = False
            self._on_message("ComfyUI 已啟動")
        devices = data.get("devices") or []
        if devices:
            device = devices[0]
            try:
                total = float(device.get("vram_total") or 0) / 1024**3
                free = float(device.get("vram_free") or 0) / 1024**3
                text = f"VRAM {total - free:.1f} / {total:.0f} GB"
            except (TypeError, ValueError):
                text = "VRAM —"
        else:
            text = "VRAM —"
        for header in self._headers:
            header.set_vram(text)
        system = data.get("system") or {}
        try:
            total = float(system.get("ram_total") or 0) / 1024**3
            free = float(system.get("ram_free") or 0) / 1024**3
            ram_text = f"RAM {total - free:.1f} / {total:.0f} GB" if total else "RAM —"
        except (TypeError, ValueError):
            ram_text = "RAM —"
        for header in self._headers:
            header.set_ram(ram_text)
        self._update_power_button()

    def _set_connected(self, connected):
        self.connected = connected
        for header in getattr(self, "_headers", []):
            header.set_connected(connected)

    def _update_power_button(self):
        busy = bool(getattr(self, "_comfy_busy", False))
        for header in getattr(self, "_headers", []):
            header.set_connected(self.connected)
            header.power_button.setEnabled(not busy)
        if getattr(self, "tray_power_action", None) is not None:
            self.tray_power_action.setText(
                "關閉 ComfyUI" if self.connected else "啟動 ComfyUI"
            )
            self.tray_power_action.setEnabled(not busy)

    def _set_comfy_busy(self, busy):
        self._comfy_busy = bool(busy)
        self._update_power_button()

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("ComfyUI 桌面版")
        menu = QMenu(self)
        self.tray_show_action = menu.addAction("顯示主視窗")
        self.tray_show_action.triggered.connect(self._show_from_tray)
        self.tray_power_action = menu.addAction("啟動 ComfyUI")
        self.tray_power_action.triggered.connect(self._toggle_comfy)
        menu.addSeparator()
        self.tray_quit_action = menu.addAction("結束程式")
        self.tray_quit_action.triggered.connect(self._quit_from_tray)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self._tray_message_clicked)
        self.tray.show()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._show_from_tray()

    def _show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        target = self._tray_notice_target
        if not target:
            return
        self._tray_notice_target = None
        container = self._containers.get(target)
        if container is not None:
            self.tabs.setCurrentWidget(container)
            self.nav.set_current(target)
        tab = self._pages.get(target)
        if tab is not None and getattr(tab, "results", None) and hasattr(tab, "thumbs"):
            tab.thumbs.setVisible(True)
            if tab.thumbs.count():
                tab.thumbs.setCurrentRow(tab.thumbs.count() - 1)

    def _tray_message_clicked(self):
        self._show_from_tray()

    def _notify(self, title, text, target=None):
        if not bool(self.settings.get("notify_on_done", True)):
            return
        if self.tray is None or not self.tray.isVisible():
            return
        foreground = self.isVisible() and self.isActiveWindow() and not self.isMinimized()
        if foreground:
            return
        self._tray_notice_target = target
        self.tray.showMessage(title, str(text), QSystemTrayIcon.Information, 8000)

    def _quit_from_tray(self):
        from PySide6.QtWidgets import QApplication

        self._quitting = True
        self.close()
        if self.isVisible():
            self._quitting = False
            return
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()

    def _tray_hint_once(self):
        if self._tray_notice_once or self.tray is None:
            return
        self._tray_notice_once = True
        self.tray.showMessage(
            "ComfyUI 桌面版",
            "已縮到系統匣；右鍵圖示可結束程式。",
            QSystemTrayIcon.Information,
            3000,
        )

    def _on_queue_count(self, count):
        self.progress.set_queue(count)
        self.nav.set_queue_count(count)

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
        self.nav.refresh_icons(key)
        for header in getattr(self, "_headers", []):
            header.refresh_icons(key)
        for card in self.findChildren(CollapsibleCard):
            card.refresh_icons(key)
        for pane in self.findChildren(PreviewPane):
            pane.refresh_icons(key)
        for tab in (self.txt2img_tab, self.img2img_tab):
            if hasattr(tab, "refresh_icons"):
                tab.refresh_icons(key)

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
        self.video_tab.reload_models()
        self._on_message("ComfyUI 網址已更新")

    def _settings_saved(self):
        output_dir = Path(str(self.settings.get("output_dir") or ""))
        if output_dir:
            self.client.output_dir = output_dir
        if str(output_dir) != self._last_output_dir:
            self._last_output_dir = str(output_dir)
            self.history_tab.refresh()
        self._on_message("設定已儲存")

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

    def _collect_jobs(self):
        jobs = []
        for tab in (self.txt2img_tab, self.img2img_tab, self.video_tab, self.caption_tab):
            getter = getattr(tab, "running_jobs", None)
            if getter is not None:
                jobs.extend(getter())
        if self.history_tab.has_active_task():
            jobs.extend(self.history_tab.running_jobs())
        for tab, label in ((self.face_image_tab, "圖片換臉"), (self.face_video_tab, "影片換臉")):
            worker = getattr(tab, "_worker", None)
            if worker is not None:
                jobs.append({"label": label, "cancel": worker.cancel, "worker": worker})
        for worker in list(self._workers):
            if worker.isRunning():
                jobs.append(
                    {
                        "label": getattr(worker, "job_label", "背景工作"),
                        "cancel": None,
                        "worker": worker,
                    }
                )
        return [job for job in jobs if job.get("worker") is None or job["worker"].isRunning()]

    def closeEvent(self, event):
        if self._close_requested:
            self._save_and_finish(event)
            return
        if self._closing:
            event.ignore()
            return
        if (
            not self._quitting
            and bool(self.settings.get("minimize_to_tray", False))
            and self.tray is not None
            and self.tray.isVisible()
        ):
            event.ignore()
            self.hide()
            self._tray_hint_once()
            return
        jobs = self._collect_jobs()
        if jobs:
            labels = "\n".join(f"- {job['label']}" for job in jobs)
            answer = QMessageBox.question(
                self,
                "關閉",
                f"目前有任務正在執行，關閉會中斷它：\n{labels}\n\n確定要關閉嗎？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self._closing = True
            for job in jobs:
                cancel = job.get("cancel")
                if cancel is None:
                    continue
                try:
                    cancel()
                except Exception as exc:
                    self._on_message(f"中斷「{job['label']}」失敗：{exc}")
            self._shutdown_deadline = time.time() + 15
            self.statusBar().showMessage(f"正在結束 {len(jobs)} 個工作…")
            event.ignore()
            QTimer.singleShot(200, self._poll_shutdown)
            return
        self._save_and_finish(event)

    def _poll_shutdown(self):
        jobs = self._collect_jobs()
        if not jobs:
            self._closing = False
            self._close_requested = True
            self.close()
            return
        labels = "、".join(job["label"] for job in jobs)
        if time.time() >= self._shutdown_deadline:
            answer = QMessageBox.question(
                self,
                "關閉",
                f"以下工作仍未結束：{labels}\n\n要繼續等待嗎？選「否」取消關閉。",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                self._closing = False
                self.statusBar().showMessage("已取消關閉，工作繼續執行", 5000)
                return
            self._shutdown_deadline = time.time() + 15
        self.statusBar().showMessage(f"正在結束工作（{len(jobs)}）：{labels}")
        QTimer.singleShot(200, self._poll_shutdown)

    def _save_and_finish(self, event):
        for tab in (
            self.txt2img_tab,
            self.img2img_tab,
            self.video_tab,
            self.caption_tab,
            self.face_image_tab,
            self.face_video_tab,
        ):
            try:
                tab.save_state()
            except Exception as exc:
                self._on_message(f"儲存狀態失敗：{exc}")
        self.settings.set_window(
            size=[self.width(), self.height()],
            geometry=bytes(self.saveGeometry().toHex()).decode("ascii"),
        )
        try:
            self.settings.save()
        except OSError as exc:
            self._on_message(f"儲存設定失敗：{exc}")
        if self.stats_worker is not None:
            self.stats_worker.stop()
            self.stats_worker = None
        for worker in list(self._workers):
            if worker.isRunning():
                worker.wait(2000)
        if self.tray is not None:
            self.tray.hide()
        super().closeEvent(event)




