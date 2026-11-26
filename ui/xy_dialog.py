import os
import random
import re
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.workflow_runner import WorkflowRunner
from ui.workers import GenerateWorker

AXES = ["步數", "CFG", "取樣器", "排程器", "模型", "LoRA 權重"]
MULTI_AXES = ("取樣器", "排程器", "模型")
NUMERIC_AXES = ("步數", "CFG", "LoRA 權重")


def parse_numeric(text, as_int=False):
    values = []
    for token in str(text).replace("，", ",").split(","):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"(-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?):(-?\d+(?:\.\d+)?)", token)
        if match:
            start, end, step = (float(part) for part in match.groups())
            current = start
            while (step > 0 and current <= end + 1e-9) or (step < 0 and current >= end - 1e-9):
                values.append(current)
                current += step
        else:
            try:
                values.append(float(token))
            except ValueError:
                continue
    unique = []
    for value in values:
        if value not in unique:
            unique.append(value)
    if as_int:
        return [int(round(value)) for value in unique]
    return [round(value, 2) for value in unique]


class XYDialog(QDialog):
    def __init__(self, tab, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.setWindowTitle("XY 參數比較")
        self.resize(1020, 760)
        self._worker = None
        self._jobs = []
        self._results = []
        self._index = 0
        self._seed = 0
        self._x_axis = "步數"
        self._y_axis = "CFG"
        self._x_values = []
        self._y_values = []
        self._running = False
        self._interrupted = False
        self._grid_path = None
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        x_row = QHBoxLayout()
        self.x_combo = QComboBox()
        self.x_combo.addItems(AXES)
        self.x_combo.currentTextChanged.connect(lambda _t: self._axis_changed("x"))
        self.x_edit = QLineEdit("20,30,40")
        self.x_list = QListWidget()
        self.x_list.setMaximumHeight(80)
        self.x_list.hide()
        x_row.addWidget(QLabel("X 軸"))
        x_row.addWidget(self.x_combo)
        x_row.addWidget(self.x_edit, 1)
        layout.addLayout(x_row)
        layout.addWidget(self.x_list)

        y_row = QHBoxLayout()
        self.y_combo = QComboBox()
        self.y_combo.addItems(["無"] + AXES)
        self.y_combo.setCurrentText("CFG")
        self.y_combo.currentTextChanged.connect(lambda _t: self._axis_changed("y"))
        self.y_edit = QLineEdit("5,7,9")
        self.y_list = QListWidget()
        self.y_list.setMaximumHeight(80)
        self.y_list.hide()
        y_row.addWidget(QLabel("Y 軸"))
        y_row.addWidget(self.y_combo)
        y_row.addWidget(self.y_edit, 1)
        layout.addLayout(y_row)
        layout.addWidget(self.y_list)

        self.info_label = QLabel("")
        layout.addWidget(self.info_label)

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(True)
        self.preview = QLabel("尚無比較表")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(600, 360)
        self.preview_scroll.setWidget(self.preview)
        layout.addWidget(self.preview_scroll, 1)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("開始")
        self.start_button.setProperty("primary", True)
        self.start_button.clicked.connect(self.start)
        self.stop_button = QPushButton("中斷")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        self.open_button = QPushButton("開啟資料夾")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._open_folder)
        close_button = QPushButton("關閉")
        close_button.clicked.connect(self.reject)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self.open_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self.status = QLabel("")
        layout.addWidget(self.status)
        self._axis_changed("x")
        self._axis_changed("y")
        self._update_info()

    def _axis_changed(self, which):
        combo = self.x_combo if which == "x" else self.y_combo
        axis = combo.currentText()
        edit = self.x_edit if which == "x" else self.y_edit
        widget = self.x_list if which == "x" else self.y_list
        multi = axis in MULTI_AXES
        edit.setVisible(not multi and axis != "無")
        widget.setVisible(multi)
        if multi:
            self._fill_axis_list(widget, axis)
        self._update_info()

    def _fill_axis_list(self, widget, axis):
        widget.clear()
        if axis == "取樣器":
            options = [self.tab.sampler_combo.itemText(i) for i in range(self.tab.sampler_combo.count())]
        elif axis == "排程器":
            options = [self.tab.scheduler_combo.itemText(i) for i in range(self.tab.scheduler_combo.count())]
        else:
            options = [self.tab.model_combo.itemText(i) for i in range(self.tab.model_combo.count())]
        for option in options:
            item = QListWidgetItem(option)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            widget.addItem(item)
        if widget.count():
            widget.item(0).setCheckState(Qt.Checked)

    def _values_for(self, which):
        if which == "x":
            axis, combo, edit, widget = self._x_axis, self.x_combo, self.x_edit, self.x_list
        else:
            axis, combo, edit, widget = self._y_axis, self.y_combo, self.y_edit, self.y_list
        axis = combo.currentText()
        if axis == "無":
            return []
        if axis in MULTI_AXES:
            return [widget.item(i).text() for i in range(widget.count()) if widget.item(i).checkState() == Qt.Checked]
        return parse_numeric(edit.text(), as_int=(axis == "步數"))

    def _counts(self):
        x_values = self._values_for("x")
        y_axis = self.y_combo.currentText()
        y_values = [] if y_axis == "無" else self._values_for("y")
        return x_values, y_values

    def _update_info(self):
        x_values, y_values = self._counts()
        rows = max(1, len(y_values))
        total = len(x_values) * rows
        steps = int(self.tab.steps_slider.value())
        seconds = max(8, steps * 0.8) + 4
        minutes = max(1, round(total * seconds / 60))
        seed = self.tab._values().get("seed")
        self.info_label.setText(
            f"共 {total} 張、預估約 {minutes} 分鐘；種子固定 {seed}（-1 會自動選一個）"
        )

    def start(self):
        if self._running:
            return
        x_values, y_values = self._counts()
        if not x_values:
            QMessageBox.warning(self, "XY 參數比較", "請先選擇或輸入 X 軸的值")
            return
        x_axis = self.x_combo.currentText()
        y_axis = self.y_combo.currentText()
        total = len(x_values) * max(1, len(y_values))
        if total > 25:
            answer = QMessageBox.question(
                self,
                "XY 參數比較",
                f"共 {total} 張，確定要開始嗎？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        base = self.tab._values()
        try:
            seed = int(base.get("seed", -1))
        except (TypeError, ValueError):
            seed = -1
        if seed == -1:
            seed = random.randint(0, 2**32 - 1)
        self._seed = seed
        self.info_label.setText(f"共 {total} 張、種子固定 {seed}")
        self._x_axis = x_axis
        self._y_axis = y_axis
        self._x_values = x_values
        self._y_values = y_values or [None]
        self._jobs = []
        for y_value in self._y_values:
            for x_value in x_values:
                self._jobs.append((x_value, y_value, dict(base)))
        self._results = [None] * len(self._jobs)
        self._index = 0
        self._interrupted = False
        self._running = True
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.open_button.setEnabled(False)
        self.preview.setText("生成中…")
        self.status.setText(f"0 / {len(self._jobs)}")
        self._run_next()

    def _apply_axis(self, values, axis, value):
        if value is None:
            return
        if axis == "步數":
            values["steps"] = int(value)
        elif axis == "CFG":
            values["cfg"] = float(value)
        elif axis == "取樣器":
            values["sampler_name"] = str(value)
        elif axis == "排程器":
            values["scheduler"] = str(value)
        elif axis == "模型":
            values["ckpt"] = str(value)
        elif axis == "LoRA 權重":
            loras = [dict(item) for item in (values.get("loras") or []) if isinstance(item, dict)]
            target = None
            for lora in loras:
                if lora.get("enabled", True):
                    target = lora
                    break
            if target is None:
                if not loras:
                    return
                target = loras[0]
            target["strength_model"] = float(value)
            target["strength_clip"] = float(value)
            values["loras"] = loras

    def _run_next(self):
        if self._interrupted or self._index >= len(self._jobs):
            self._finish()
            return
        x_value, y_value, values = self._jobs[self._index]
        values = dict(values)
        values["seed"] = self._seed
        self._apply_axis(values, self._x_axis, x_value)
        self._apply_axis(values, self._y_axis, y_value)
        runner = WorkflowRunner(self.tab.client_getter(), self.tab.workflows_dir)
        worker = GenerateWorker(
            runner,
            self.tab.workflow_name,
            values,
            adult_mode=bool(self.tab.adult_getter()),
            parent=self,
            extra_sidecar={
                "xy": {
                    "x": x_value,
                    "y": y_value,
                    "x_axis": self._x_axis,
                    "y_axis": self._y_axis,
                }
            },
            settings=self.tab.settings,
            translator=None,
        )
        self._worker = worker
        worker.finished_ok.connect(self._one_done)
        worker.failed.connect(self._one_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _one_done(self, paths):
        if paths:
            self._results[self._index] = paths[0]
            pix = QPixmap(paths[0])
            if not pix.isNull():
                self.preview.setPixmap(pix.scaledToHeight(360, Qt.SmoothTransformation))
        self._advance()

    def _one_failed(self, text):
        self.status.setText(f"第 {self._index + 1} 張失敗：{text.splitlines()[0]}")
        self._results[self._index] = None
        self._advance()

    def _advance(self):
        self._index += 1
        self._worker = None
        self.status.setText(f"{self._index} / {len(self._jobs)}")
        QTimer.singleShot(0, self._run_next)

    def stop(self):
        self._interrupted = True
        if self._worker is not None:
            self._worker.request_interrupt()
        self.status.setText("正在中斷…")

    def is_running(self):
        return bool(self._running)

    def closeEvent(self, event):
        if self._running:
            answer = QMessageBox.question(
                self,
                "關閉 XY 比較",
                "XY 比較仍在執行，關閉會中斷它。確定要關閉嗎？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.stop()
            event.ignore()
            QTimer.singleShot(200, self._poll_close)
            return
        super().closeEvent(event)

    def reject(self):
        self.close()

    def _poll_close(self):
        if self._running:
            QTimer.singleShot(200, self._poll_close)
            return
        self.close()

    def _finish(self):
        self._running = False
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        if not any(self._results):
            self.status.setText("沒有完成的結果")
            return
        try:
            path = self._compose()
        except Exception as exc:
            self.status.setText(f"拼接失敗：{exc}")
            return
        self._grid_path = str(path)
        self.open_button.setEnabled(True)
        pix = QPixmap(str(path))
        if not pix.isNull():
            self.preview.setPixmap(pix.scaledToWidth(960, Qt.SmoothTransformation))
        done = sum(1 for item in self._results if item)
        self.status.setText(f"完成 {done} / {len(self._results)}　{path}")

    def _compose(self):
        from PIL import Image, ImageDraw, ImageFont

        output_dir = Path(str(self.tab.settings.get("output_dir") or ""))
        target_dir = output_dir / "xy"
        target_dir.mkdir(parents=True, exist_ok=True)
        cell = 320
        pad = 8
        left = 132
        header = 64
        footer = 44
        cols = len(self._x_values)
        rows = len(self._y_values)
        width = left + cols * cell + pad
        height = header + rows * cell + footer
        canvas = Image.new("RGB", (width, height), (24, 27, 32))
        draw = ImageDraw.Draw(canvas)
        font_path = Path(r"C:\Windows\Fonts\msjh.ttc")
        try:
            font = ImageFont.truetype(str(font_path), 18)
            small = ImageFont.truetype(str(font_path), 14)
        except OSError:
            font = ImageFont.load_default()
            small = font
        draw.text((pad, pad), f"X：{self._x_axis}", fill=(220, 220, 220), font=font)
        draw.text((pad, pad + 26), f"Y：{self._y_axis}", fill=(220, 220, 220), font=font)
        for col, value in enumerate(self._x_values):
            x = left + col * cell + cell // 2
            draw.text((x, header - 20), str(value), fill=(0, 220, 190), font=small, anchor="mm")
        for row, value in enumerate(self._y_values):
            y = header + row * cell + cell // 2
            draw.text((left - pad, y), "無" if value is None else str(value), fill=(0, 220, 190), font=small, anchor="rm")
            for col in range(cols):
                index = row * cols + col
                x0 = left + col * cell + 4
                y0 = header + row * cell + 4
                path = self._results[index] if index < len(self._results) else None
                if path and Path(path).exists():
                    image = Image.open(path).convert("RGB")
                    image.thumbnail((cell - 8, cell - 8))
                    canvas.paste(image, (x0 + (cell - 8 - image.width) // 2, y0 + (cell - 8 - image.height) // 2))
                else:
                    draw.rectangle([x0, y0, x0 + cell - 8, y0 + cell - 8], fill=(48, 52, 58))
                    draw.text((x0 + cell // 2, y0 + cell // 2), "未完成", fill=(160, 160, 160), font=font, anchor="mm")
        footer_text = f"seed {self._seed}　{time.strftime('%Y-%m-%d %H:%M:%S')}"
        draw.text((pad, height - footer + 8), footer_text, fill=(150, 150, 150), font=small)
        target = target_dir / f"xy_{time.strftime('%Y%m%d_%H%M%S')}.png"
        canvas.save(target)
        return target

    def _open_folder(self):
        if self._grid_path:
            os.startfile(str(Path(self._grid_path).parent))
