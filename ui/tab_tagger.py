import threading
import time
from pathlib import Path

from PySide6.QtCore import Signal, QThread, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.workflow_runner import WorkflowRunner
from ui.widgets import CollapsibleCard, ImageDropBox, LabeledSlider
from ui.workers import FunctionWorker, friendly_error

WORKFLOW = "tagger_wd14"
DEFAULT_MODELS = [
    "wd-eva02-large-tagger-v3",
    "wd-vit-tagger-v3",
    "wd-swinv2-tagger-v3",
    "wd-convnext-tagger-v3",
    "wd-v1-4-moat-tagger-v2",
    "wd-v1-4-convnextv2-tagger-v2",
    "wd-v1-4-convnext-tagger-v2",
    "wd-v1-4-convnext-tagger",
    "wd-v1-4-vit-tagger-v2",
    "wd-v1-4-swinv2-tagger-v2",
    "wd-v1-4-vit-tagger",
]
DEFAULTS = {"model": "wd-v1-4-moat-tagger-v2", "threshold": 0.35, "character_threshold": 0.85}


class TaggerWorker(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, runner, values, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.values = values
        client = getattr(self.runner, "client", None)
        self._task = client.new_task() if client is not None and hasattr(client, "new_task") else None

    def interrupt(self):
        if self._task is not None:
            with self._task._lock:
                self._task.cancel_requested = True
        threading.Thread(target=self._do_interrupt, daemon=True).start()

    def _do_interrupt(self):
        try:
            self.runner.client.interrupt(task=self._task)
        except Exception as exc:
            self.failed.emit(f"中斷失敗：{exc}")

    def run(self):
        try:
            text = self.runner.run_text(WORKFLOW, self.values, task=self._task)
        except Exception as exc:
            self.failed.emit(friendly_error(exc))
            return
        self.ok.emit(text)


class BatchTaggerWorker(QThread):
    progress = Signal(int, int, str)
    failed = Signal(str, str)
    done = Signal(int, int, int)

    def __init__(self, runner, files, values, prefix, policy, parent=None):
        super().__init__(parent)
        self.runner = runner
        self.files = [Path(path) for path in files]
        self.values = dict(values)
        self.prefix = str(prefix or "").strip()
        self.policy = policy
        self._stop = False
        self._current_task = None

    def stop(self):
        self._stop = True
        task = self._current_task
        if task is not None:
            with task._lock:
                task.cancel_requested = True
        threading.Thread(target=lambda t=task: self._do_stop(t), daemon=True).start()

    def _do_stop(self, task):
        try:
            self.runner.client.interrupt(task=task)
        except Exception as exc:
            self.failed.emit("", f"中斷失敗：{exc}")

    def _target(self, path):
        if self.policy == "另存 _tags":
            return path.with_name(path.stem + "_tags.txt")
        return path.with_suffix(".txt")

    def run(self):
        success = skip = fail = 0
        total = len(self.files)
        started = time.time()
        for index, path in enumerate(self.files, start=1):
            if self._stop:
                break
            target = self._target(path)
            if target.exists() and self.policy == "略過":
                skip += 1
                self.progress.emit(index, total, f"第 {index} / {total} 張（略過）")
                continue
            client = getattr(self.runner, "client", None)
            task = client.new_task() if client is not None and hasattr(client, "new_task") else None
            self._current_task = task
            if self._stop:
                break
            try:
                try:
                    text = self.runner.run_text(
                        WORKFLOW, dict(self.values, image=str(path)), task=task
                    )
                except TypeError:
                    text = self.runner.run_text(
                        WORKFLOW, dict(self.values, image=str(path))
                    )
            except Exception as exc:
                if self._stop:
                    break
                fail += 1
                self.failed.emit(str(path), str(exc))
            else:
                text = str(text or "").strip()
                if not text:
                    fail += 1
                    self.failed.emit(str(path), "沒有得到標籤")
                else:
                    content = f"{self.prefix}, {text}" if self.prefix else text
                    try:
                        target.write_text(content + "\n", encoding="utf-8")
                        success += 1
                    except OSError as exc:
                        fail += 1
                        self.failed.emit(str(path), f"寫入失敗：{exc}")
            elapsed = time.time() - started
            remaining = int(elapsed / max(1, index) * (total - index))
            self.progress.emit(index, total, f"第 {index} / {total} 張，剩餘約 {remaining} 秒")
        self.done.emit(success, skip, fail)


class BatchTaggerDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.worker = None
        self.failures = []
        self.setWindowTitle("批次反推")
        self.resize(620, 520)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("選擇圖片資料夾")
        browse = QPushButton("瀏覽…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder_edit, 1)
        row.addWidget(browse)
        layout.addLayout(row)

        self.count_label = QLabel("尚未選擇資料夾")
        layout.addWidget(self.count_label)

        options = QHBoxLayout()
        options.addWidget(QLabel("已有 .txt"))
        self.policy_combo = QComboBox()
        self.policy_combo.addItems(["略過", "覆蓋", "另存 _tags"])
        options.addWidget(self.policy_combo)
        self.recursive_check = QCheckBox("包含子資料夾")
        self.recursive_check.toggled.connect(self._refresh_count)
        options.addWidget(self.recursive_check)
        options.addStretch(1)
        layout.addLayout(options)

        prefix_row = QHBoxLayout()
        prefix_row.addWidget(QLabel("固定前綴"))
        self.prefix_edit = QLineEdit()
        self.prefix_edit.setPlaceholderText("例如訓練用觸發詞（可留空）")
        prefix_row.addWidget(self.prefix_edit, 1)
        layout.addLayout(prefix_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.progress_label = QLabel("")
        layout.addWidget(self.progress_label)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("失敗清單會出現在這裡")
        layout.addWidget(self.log, 1)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("開始")
        self.start_button.setProperty("primary", True)
        self.start_button.clicked.connect(self.start)
        self.stop_button = QPushButton("中斷")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        self.copy_button = QPushButton("複製失敗清單")
        self.copy_button.clicked.connect(self._copy_failures)
        close_button = QPushButton("關閉")
        close_button.clicked.connect(self.reject)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "選擇圖片資料夾", self.folder_edit.text())
        if path:
            self.folder_edit.setText(path)
            self._refresh_count()

    def files(self):
        root = Path(self.folder_edit.text().strip())
        if not root.exists():
            return []
        suffixes = {".png", ".jpg", ".jpeg", ".webp"}
        iterator = root.rglob("*") if self.recursive_check.isChecked() else root.glob("*")
        return sorted(
            path for path in iterator if path.is_file() and path.suffix.lower() in suffixes
        )

    def _refresh_count(self, *_args):
        files = self.files()
        self.count_label.setText(f"找到 {len(files)} 張圖片" if files else "尚未選擇資料夾")

    def start(self):
        files = self.files()
        if not files:
            self.count_label.setText("沒有可處理的圖片")
            return
        if self.worker is not None and self.worker.isRunning():
            return
        values = self.tab._values()
        values.pop("image", None)
        runner = WorkflowRunner(self.tab.client_getter(), self.tab.workflows_dir)
        self.failures = []
        self.log.setPlainText("")
        self.progress_bar.setRange(0, len(files))
        self.progress_bar.setValue(0)
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.worker = BatchTaggerWorker(
            runner,
            files,
            values,
            self.prefix_edit.text(),
            self.policy_combo.currentText(),
            self,
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.failed.connect(self._on_failed)
        self.worker.done.connect(self._on_done)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.start()

    def stop(self):
        if self.worker is not None:
            self.progress_label.setText("正在中斷…")
            self.worker.stop()

    def _on_progress(self, done, total, text):
        self.progress_bar.setValue(done)
        self.progress_label.setText(f"{text}（{done} / {total}）")

    def _on_failed(self, path, error):
        self.failures.append(f"{path}：{error}")
        self.log.appendPlainText(self.failures[-1])

    def _on_done(self, success, skip, fail):
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.progress_label.setText(f"成功 {success}、略過 {skip}、失敗 {fail}")
        self.worker = None

    def is_running(self):
        return self.worker is not None and self.worker.isRunning()

    def closeEvent(self, event):
        if self.is_running():
            answer = QMessageBox.question(
                self,
                "關閉批次反推",
                "批次反推仍在執行，關閉會中斷它。確定要關閉嗎？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.stop()
            event.ignore()
            QTimer.singleShot(200, self._poll_close)
            return
        super().closeEvent(event)

    def reject(self):
        self.close()

    def _poll_close(self):
        if self.is_running():
            QTimer.singleShot(200, self._poll_close)
            return
        self.close()

    def _copy_failures(self):
        if not self.failures:
            self.log.setPlainText("沒有失敗項目")
            return
        QGuiApplication.clipboard().setText("\n".join(self.failures))
        self.log.appendPlainText("已複製失敗清單")


class TaggerTab(QWidget):
    message = Signal(str)
    send_to_txt2img = Signal(str, bool)
    send_to_img2img = Signal(str, str)

    tab_key = "tagger"

    def __init__(self, client_getter, workflows_dir, settings, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        self.settings = settings
        self._worker = None
        self._build()
        self._restore_state()
        self.reload_models()

    def _build(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        left.addWidget(QLabel("輸入圖片"))
        self.drop_box = ImageDropBox()
        self.drop_box.image_changed.connect(lambda _p: self._save_state())
        left.addWidget(self.drop_box)

        params = CollapsibleCard("參數", expanded=True)
        box, self.model_combo = self._labeled_combo("模型")
        params.content_layout.addWidget(box)
        self.threshold_slider = LabeledSlider(
            "門檻", 0.05, 0.95, 0.05, DEFAULTS["threshold"], decimals=2
        )
        self.character_slider = LabeledSlider(
            "角色門檻", 0.05, 0.95, 0.05, DEFAULTS["character_threshold"], decimals=2
        )
        params.content_layout.addWidget(self.threshold_slider)
        params.content_layout.addWidget(self.character_slider)
        params.content_layout.addWidget(QLabel("排除標籤（逗號分隔）"))
        self.exclude_edit = QLineEdit()
        self.exclude_edit.setPlaceholderText("例如：watermark, text")
        params.content_layout.addWidget(self.exclude_edit)
        left.addWidget(params)
        left.addStretch(1)

        right = QVBoxLayout()
        actions = QHBoxLayout()
        self.run_button = QPushButton("反推")
        self.run_button.clicked.connect(self.generate)
        self.interrupt_button = QPushButton("中斷")
        self.interrupt_button.setEnabled(False)
        self.interrupt_button.clicked.connect(self.interrupt)
        self.batch_button = QPushButton("批次資料夾…")
        self.batch_button.clicked.connect(self._open_batch)
        actions.addWidget(self.run_button)
        actions.addWidget(self.interrupt_button)
        actions.addWidget(self.batch_button)
        actions.addStretch(1)
        right.addLayout(actions)

        result_card = CollapsibleCard("標籤結果（可編輯）", expanded=True)
        self.result_edit = QPlainTextEdit()
        self.result_edit.setPlaceholderText("反推結果會出現在這裡")
        result_card.content_layout.addWidget(self.result_edit, 1)
        row = QHBoxLayout()
        copy_button = QPushButton("複製")
        copy_button.clicked.connect(self._copy)
        self.to_txt_button = QPushButton("送到文生圖")
        self.to_txt_button.clicked.connect(self._choose_txt_mode)
        self.to_img_button = QPushButton("送到圖生圖")
        self.to_img_button.clicked.connect(self._send_img2img)
        row.addWidget(copy_button)
        row.addWidget(self.to_txt_button)
        row.addWidget(self.to_img_button)
        row.addStretch(1)
        result_card.content_layout.addLayout(row)
        right.addWidget(result_card, 1)

        layout.addWidget(left_widget, 0)
        layout.addLayout(right, 1)
        left_widget.setFixedWidth(320)

    @staticmethod
    def _labeled_combo(text):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(text))
        combo = QComboBox()
        layout.addWidget(combo)
        return box, combo

    def reload_models(self):
        def task():
            info = self.client_getter()._get("/object_info/WD14Tagger%7Cpysssss", timeout=30)
            node = (info or {}).get("WD14Tagger|pysssss") or {}
            spec = ((node.get("input") or {}).get("required") or {}).get("model") or []
            options = spec[0] if spec and isinstance(spec[0], list) else None
            return options or DEFAULT_MODELS

        worker = FunctionWorker(task, self)
        worker.result.connect(self._models_loaded)
        worker.error.connect(lambda _text: None)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _models_loaded(self, names):
        current = self.model_combo.currentText() or DEFAULTS["model"]
        self.model_combo.clear()
        self.model_combo.addItems(list(names or DEFAULT_MODELS))
        index = self.model_combo.findText(current)
        if index < 0:
            index = self.model_combo.findText(DEFAULTS["model"])
        self.model_combo.setCurrentIndex(max(0, index))

    def _values(self):
        return {
            "image": self.drop_box.path(),
            "model": self.model_combo.currentText() or DEFAULTS["model"],
            "threshold": float(self.threshold_slider.value()),
            "character_threshold": float(self.character_slider.value()),
            "exclude_tags": self.exclude_edit.text().strip(),
        }

    def set_image(self, path):
        self.drop_box.set_image(path)

    def _open_batch(self):
        dialog = BatchTaggerDialog(self, self)
        self._batch_dialog = dialog
        dialog.exec()

    def caption_image(self, path):
        self.drop_box.set_image(path)
        self.generate()

    def generate(self):
        if self._worker is not None:
            self.message.emit("正在反推中，請先等待或按中斷")
            return
        values = self._values()
        if not values["image"]:
            self.message.emit("請先選擇圖片")
            return
        self._save_state()
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        worker = TaggerWorker(runner, values, self)
        worker.ok.connect(self._done)
        worker.failed.connect(self._failed)
        worker.finished.connect(lambda w=worker: self._finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True)
        worker.start()

    def has_active_task(self):
        dialog = getattr(self, "_batch_dialog", None)
        return self._worker is not None or bool(dialog is not None and dialog.is_running())

    def running_jobs(self):
        jobs = []
        if self._worker is not None:
            jobs.append({"label": "反推", "cancel": self.interrupt, "worker": self._worker})
        dialog = getattr(self, "_batch_dialog", None)
        if dialog is not None and dialog.is_running():
            jobs.append({"label": "批次反推", "cancel": dialog.stop, "worker": dialog.worker})
        return jobs

    def interrupt_and_wait(self, timeout_ms=10000):
        if not self.has_active_task():
            return True
        worker = self._worker
        dialog = getattr(self, "_batch_dialog", None)
        dialog_worker = dialog.worker if dialog is not None and dialog.is_running() else None
        self.interrupt()
        ok = True
        if worker is not None:
            ok = worker.wait(int(timeout_ms))
        if dialog_worker is not None:
            dialog.stop()
            ok = dialog_worker.wait(int(timeout_ms)) and ok
        return ok

    def interrupt(self):
        if self._worker is not None:
            self.message.emit("正在中斷…")
            self._worker.interrupt()

    def _done(self, text):
        self.result_edit.setPlainText(text)
        if text:
            self.message.emit("反推完成")
        else:
            self.message.emit("沒有得到標籤，請確認圖片或門檻")

    def _failed(self, text):
        self.message.emit(text)

    def _finished(self, worker):
        if worker is self._worker:
            self._worker = None
            self._set_busy(False)

    def _set_busy(self, busy):
        self.run_button.setEnabled(not busy)
        self.interrupt_button.setEnabled(busy)

    def _copy(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有可複製的標籤")
            return
        QGuiApplication.clipboard().setText(text)
        self.message.emit("已複製標籤")

    def _choose_txt_mode(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有標籤可以送出")
            return
        menu = QMenu(self)
        overwrite = menu.addAction("覆蓋正向提示詞")
        append = menu.addAction("附加到正向提示詞")
        chosen = menu.exec(self.to_txt_button.mapToGlobal(self.to_txt_button.rect().bottomLeft()))
        if chosen is overwrite:
            self.send_to_txt2img.emit(text, False)
        elif chosen is append:
            self.send_to_txt2img.emit(text, True)

    def _send_img2img(self):
        text = self.result_edit.toPlainText().strip()
        if not text:
            self.message.emit("沒有標籤可以送出")
            return
        self.send_to_img2img.emit(text, self.drop_box.path() or "")

    def _restore_state(self):
        state = self.settings.get_tab(self.tab_key) or {}
        self.model_combo.addItem(str(state.get("model") or DEFAULTS["model"]))
        self.threshold_slider.set_value(state.get("threshold", DEFAULTS["threshold"]))
        self.character_slider.set_value(
            state.get("character_threshold", DEFAULTS["character_threshold"])
        )
        self.exclude_edit.setText(str(state.get("exclude_tags") or ""))
        path = str(state.get("image") or "")
        if path and Path(path).exists():
            self.drop_box.set_image(path)

    def _save_state(self):
        values = self._values()
        values["model"] = self.model_combo.currentText() or DEFAULTS["model"]
        self.settings.set_tab(self.tab_key, values)
        try:
            self.settings.save()
        except OSError:
            pass

    def save_state(self):
        self._save_state()
