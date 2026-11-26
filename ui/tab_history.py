import ctypes
import hashlib
import json
import os
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDate, QSize, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QImageReader, QPixmap, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QListView,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ui.widgets import CollapsibleCard, IMAGE_SUFFIXES, ImagePreview

KIND_NAMES = {
    "txt2img": "文生圖",
    "img2img": "圖生圖",
    "inpaint": "圖生圖",
    "upscale": "放大",
    "faceswap_image": "換臉",
    "faceswap_comfy": "換臉",
    "faceswap_video": "換臉",
}
KIND_FILTERS = [("全部", None), ("文生圖", "txt2img"), ("圖生圖", "img2img"), ("換臉", "faceswap"), ("其他", "other")]
PAGE_SIZE = 100
THUMB_SIZE = 144


def recycle_file(path):
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    op = SHFILEOPSTRUCTW(
        None,
        3,
        str(path) + "\0\0",
        None,
        0x40 | 0x10 | 0x4,
        False,
        None,
        None,
    )
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


def read_sidecar_params(path):
    try:
        data = json.loads(Path(path).with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def format_readable(item, params):
    params = params if isinstance(params, dict) else {}
    lines = []
    lines.append(f"提示詞：{params.get('positive') or '（無）'}")
    lines.append(f"反向：{params.get('negative') or '（無）'}")
    if params.get("ckpt"):
        lines.append(f"模型：{params.get('ckpt')}")
    if params.get("width") and params.get("height"):
        lines.append(f"尺寸：{params.get('width')}×{params.get('height')}")
    if params.get("steps") is not None:
        lines.append(f"步數：{params.get('steps')}")
    if params.get("cfg") is not None:
        lines.append(f"CFG：{params.get('cfg')}")
    if params.get("seed") is not None:
        lines.append(f"種子：{params.get('seed')}")
    if params.get("denoise") is not None:
        lines.append(f"重繪幅度：{params.get('denoise')}")
    loras = params.get("loras") or []
    if loras:
        names = []
        for lora in loras:
            if isinstance(lora, dict):
                names.append(f"{lora.get('name')}（{lora.get('strength_model', 1.0)}）")
            elif lora:
                names.append(str(lora))
        lines.append("LoRA：" + "、".join(names))
    source = params.get("input_image") or params.get("source_image")
    if source:
        lines.append(f"來源圖：{source}")
    try:
        created = datetime.fromtimestamp(item.get("mtime") or 0).strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError, OverflowError):
        created = "（未知）"
    lines.append(f"建立時間：{created}")
    if item.get("workflow"):
        lines.append(f"工作流程：{item.get('workflow')}")
    lines.append(f"成人標記：{'是' if item.get('adult') else '否'}")
    return "\n".join(lines)


def parse_embedded_prompt(path):
    reader = QImageReader(str(path))
    text = reader.text("prompt")
    if not text:
        return None
    try:
        graph = json.loads(text)
    except ValueError:
        return None
    if not isinstance(graph, dict):
        return None
    state = {}
    sampler = None
    for node in graph.values():
        if not isinstance(node, dict):
            continue
        class_type = node.get("class_type")
        inputs = node.get("inputs") or {}
        if class_type == "KSampler":
            sampler = inputs
            state["seed"] = inputs.get("seed")
            state["steps"] = inputs.get("steps")
            state["cfg"] = inputs.get("cfg")
            state["sampler_name"] = inputs.get("sampler_name")
            state["scheduler"] = inputs.get("scheduler")
            if "denoise" in inputs:
                state["denoise"] = inputs.get("denoise")
        elif class_type == "CheckpointLoaderSimple":
            state["ckpt"] = inputs.get("ckpt_name")
        elif class_type == "EmptyLatentImage":
            state["width"] = inputs.get("width")
            state["height"] = inputs.get("height")
        elif class_type == "LoraLoader":
            state.setdefault("loras", []).append(
                {
                    "name": inputs.get("lora_name"),
                    "strength_model": inputs.get("strength_model", 1.0),
                    "strength_clip": inputs.get("strength_clip", 1.0),
                }
            )

    def resolve(link, field):
        if isinstance(link, list) and link:
            node = graph.get(str(link[0]))
            if isinstance(node, dict):
                value = (node.get("inputs") or {}).get("text")
                if isinstance(value, str):
                    state[field] = value

    if sampler:
        resolve(sampler.get("positive"), "positive")
        resolve(sampler.get("negative"), "negative")
    return state


class HistoryScanWorker(QThread):
    done = Signal(list)

    def __init__(self, root, thumbs_dir, parent=None, scale=1.0):
        super().__init__(parent)
        self.root = Path(root)
        self.thumbs_dir = Path(thumbs_dir)
        self.scale = max(1.0, float(scale or 1.0))

    def run(self):
        items = []
        if not self.root.exists():
            self.done.emit(items)
            return
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        for path in self.root.rglob("*"):
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            if ".thumbs" in path.parts:
                continue
            sidecar = read_sidecar_params(path)
            adult = bool(sidecar.get("adult")) if sidecar else False
            workflow = str((sidecar or {}).get("workflow") or "")
            if workflow:
                kind = KIND_NAMES.get(workflow, "other")
            else:
                kind = ""
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            items.append(
                {
                    "path": str(path),
                    "mtime": mtime,
                    "adult": adult,
                    "workflow": workflow,
                    "kind": kind,
                    "params": (sidecar or {}).get("params") or {},
                    "sidecar": sidecar,
                    "thumb": str(self._thumb(path, mtime) or ""),
                }
            )
        items.sort(key=lambda item: item["mtime"], reverse=True)
        self.done.emit(items)

    def _thumb(self, path, mtime):
        key = hashlib.md5(str(path).encode("utf-8")).hexdigest()[:12]
        px = int(THUMB_SIZE * self.scale)
        target = self.thumbs_dir / f"{key}_{int(mtime)}_{px}.png"
        if target.exists():
            return target
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid():
            return None
        scale = px / max(1, max(size.width(), size.height()))
        reader.setScaledSize(
            QSize(
                max(1, int(size.width() * scale)),
                max(1, int(size.height() * scale)),
            )
        )
        image = reader.read()
        if image.isNull():
            return None
        image.save(str(target), "PNG")
        return target


class HistoryTab(QWidget):
    message = Signal(str)
    restore_requested = Signal(str, dict, str)
    send_to_img2img = Signal(str)
    send_to_face = Signal(str)
    send_to_caption = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._items = []
        self._filtered = []
        self._shown = 0
        self._current = None
        self._worker = None
        self._icons = {}
        self.setAcceptDrops(True)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.kind_group = QButtonGroup(self)
        self.kind_group.setExclusive(True)
        self._kind_buttons = {}
        for index, (name, _value) in enumerate(KIND_FILTERS):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setMinimumHeight(26)
            button.clicked.connect(lambda _=False, i=index: self.kind_combo.setCurrentIndex(i))
            self.kind_group.addButton(button)
            self._kind_buttons[name] = button
            filters.addWidget(button)
        self._kind_buttons["全部"].setChecked(True)
        self.kind_combo = QComboBox()
        for name, _value in KIND_FILTERS:
            self.kind_combo.addItem(name)
        self.kind_combo.currentIndexChanged.connect(self._apply_filters)
        self.kind_combo.currentIndexChanged.connect(self._sync_kind_buttons)
        self.kind_combo.setVisible(False)
        filters.addWidget(self.kind_combo)
        filters.addSpacing(8)
        filters.addWidget(QLabel("日期"))
        self.from_date = QDateEdit(QDate.currentDate().addMonths(-1))
        self.from_date.setCalendarPopup(True)
        self.from_date.dateChanged.connect(self._apply_filters)
        filters.addWidget(self.from_date)
        filters.addWidget(QLabel("到"))
        self.to_date = QDateEdit(QDate.currentDate())
        self.to_date.setCalendarPopup(True)
        self._to_date_touched = False
        self._setting_to_date = False
        self.to_date.dateChanged.connect(self._apply_filters)
        self.to_date.dateChanged.connect(self._on_to_date_changed)
        filters.addWidget(self.to_date)
        filters.addWidget(QLabel("成人"))
        self.adult_combo = QComboBox()
        for name in ("全部", "只看一般", "只看成人"):
            self.adult_combo.addItem(name)
        self.adult_combo.currentIndexChanged.connect(self._apply_filters)
        filters.addWidget(self.adult_combo)
        self.refresh_button = QPushButton("重新整理")
        self.refresh_button.clicked.connect(self.refresh)
        filters.addWidget(self.refresh_button)
        filters.addStretch(1)
        layout.addLayout(filters)

        splitter = QSplitter(Qt.Horizontal)
        self.model = QStandardItemModel(self)
        self.list_view = QListView()
        self.list_view.setViewMode(QListView.IconMode)
        self.list_view.setIconSize(QSize(THUMB_SIZE, THUMB_SIZE))
        self.list_view.setResizeMode(QListView.Adjust)
        self.list_view.setMovement(QListView.Static)
        self.list_view.setUniformItemSizes(True)
        self.list_view.setModel(self.model)
        self.list_view.setStyleSheet(
            "QListView { background: transparent; border: none; }"
            "QListView::item { border-radius: 8px; padding: 4px; }"
            "QListView::item:selected { border: 2px solid #00bfa5;"
            " background-color: rgba(0,191,165,0.12); }"
        )
        self.list_view.selectionModel().currentChanged.connect(self._selected)
        self.list_view.verticalScrollBar().valueChanged.connect(self._maybe_load_more)
        self.list_view.verticalScrollBar().rangeChanged.connect(
            lambda _minimum, _maximum: self._maybe_load_more(
                self.list_view.verticalScrollBar().value()
            )
        )
        splitter.addWidget(self.list_view)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        detail = CollapsibleCard("詳情", expanded=True)
        self.preview = ImagePreview()
        self.preview.setMinimumHeight(280)
        detail.content_layout.addWidget(self.preview, 1)
        self.params_view = QPlainTextEdit()
        self.params_view.setReadOnly(True)
        self.params_view.setMinimumHeight(140)
        detail.content_layout.addWidget(self.params_view)
        self.raw_button = QPushButton("顯示原始資料")
        self.raw_button.setCheckable(True)
        self.raw_button.setEnabled(False)
        self.raw_button.toggled.connect(self._toggle_raw)
        detail.content_layout.addWidget(self.raw_button, 0, Qt.AlignLeft)
        buttons = QHBoxLayout()
        self.restore_button = QPushButton("還原參數")
        self.restore_button.clicked.connect(self._restore)
        self.open_button = QPushButton("開啟資料夾")
        self.open_button.clicked.connect(self._open_folder)
        self.to_img_button = QPushButton("送到圖生圖")
        self.to_img_button.clicked.connect(self._to_img2img)
        self.to_face_button = QPushButton("送到換臉")
        self.to_face_button.clicked.connect(self._to_face)
        self.caption_button = QPushButton("反推")
        self.caption_button.clicked.connect(self._to_caption)
        self.delete_button = QPushButton("刪除")
        self.delete_button.clicked.connect(self._delete)
        for button in (
            self.restore_button,
            self.open_button,
            self.to_img_button,
            self.to_face_button,
            self.caption_button,
            self.delete_button,
        ):
            buttons.addWidget(button)
        buttons.addStretch(1)
        detail.content_layout.addLayout(buttons)
        right_layout.addWidget(detail, 1)
        splitter.addWidget(right)
        splitter.setSizes([720, 480])
        layout.addWidget(splitter, 1)
        self._set_detail(None)

    def output_dir(self):
        return Path(self.settings.values.get("output_dir") or "")

    def refresh(self):
        self._sync_end_date()
        if self._worker is not None:
            return
        root = self.output_dir()
        worker = HistoryScanWorker(root, root / ".thumbs", self, self.devicePixelRatioF())
        worker.done.connect(self._loaded)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def has_active_task(self):
        return self._worker is not None and self._worker.isRunning()

    def running_jobs(self):
        if not self.has_active_task():
            return []
        return [{"label": "歷史掃描", "cancel": None, "worker": self._worker}]

    def interrupt_and_wait(self, timeout_ms=10000):
        worker = self._worker
        if worker is None:
            return True
        return worker.wait(int(timeout_ms))

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def _loaded(self, items):
        self._worker = None
        self._items = items
        self._apply_filters()

    def _on_to_date_changed(self, _date):
        if not self._setting_to_date:
            self._to_date_touched = True

    def _sync_end_date(self):
        if self._to_date_touched:
            return
        today = QDate.currentDate()
        if self.to_date.date() != today:
            self._setting_to_date = True
            try:
                self.to_date.setDate(today)
            finally:
                self._setting_to_date = False

    def _sync_kind_buttons(self, index):
        name = KIND_FILTERS[index][0] if 0 <= index < len(KIND_FILTERS) else "全部"
        button = self._kind_buttons.get(name)
        if button is not None:
            button.setChecked(True)

    def _apply_filters(self, *_args):
        kind = KIND_FILTERS[self.kind_combo.currentIndex()][1]
        start = self.from_date.date().toPython()
        end = self.to_date.date().toPython()
        adult_mode = self.adult_combo.currentIndex()
        filtered = []
        for item in self._items:
            if kind == "faceswap":
                if item["kind"] != "換臉":
                    continue
            elif kind == "other":
                if item["kind"] in ("文生圖", "圖生圖", "換臉"):
                    continue
            elif kind:
                if item["kind"] != KIND_NAMES.get(kind, ""):
                    continue
            day = QDate.fromString(
                datetime.fromtimestamp(item["mtime"]).strftime("%Y-%m-%d"), "yyyy-MM-dd"
            ).toPython()
            if day < start or day > end:
                continue
            if adult_mode == 1 and item["adult"]:
                continue
            if adult_mode == 2 and not item["adult"]:
                continue
            filtered.append(item)
        self._filtered = filtered
        self.model.clear()
        self._shown = 0
        self._load_more()

    def _load_more(self):
        chunk = self._filtered[self._shown : self._shown + PAGE_SIZE]
        if not chunk:
            return
        for item in chunk:
            icon = QIcon()
            thumb = item.get("thumb") or ""
            if thumb and Path(thumb).exists():
                pix = QPixmap(thumb)
                pix.setDevicePixelRatio(self.devicePixelRatioF() or 1.0)
                icon = QIcon(pix)
            entry = QStandardItem(icon, Path(item["path"]).name)
            entry.setData(item, Qt.UserRole)
            entry.setEditable(False)
            self.model.appendRow(entry)
        self._shown += len(chunk)

    def _maybe_load_more(self, value):
        bar = self.list_view.verticalScrollBar()
        if value >= bar.maximum() and self._shown < len(self._filtered):
            self._load_more()

    def _selected(self, current, _previous=None):
        if not current.isValid():
            self._set_detail(None)
            return
        item = current.data(Qt.UserRole)
        self._set_detail(item)

    def _set_detail(self, item):
        self._current = item
        has = item is not None
        for button in (
            self.restore_button,
            self.open_button,
            self.to_img_button,
            self.to_face_button,
            self.caption_button,
            self.delete_button,
        ):
            button.setEnabled(has)
        self.preview.clear_image()
        self.params_view.setPlainText("")
        self._raw_json = ""
        self._readable = ""
        self.raw_button.setChecked(False)
        self.raw_button.setText("顯示原始資料")
        self.raw_button.setEnabled(has)
        if not has:
            return
        self.preview.set_image(item["path"])
        sidecar = item.get("sidecar") or {}
        params = sidecar.get("params") if isinstance(sidecar, dict) else None
        info = dict(sidecar) if isinstance(sidecar, dict) else {}
        info.pop("params", None)
        if not params:
            params = parse_embedded_prompt(item["path"]) or {}
            if params:
                info["note"] = "沒有 .json，參數讀自 PNG 內嵌 prompt"
        self._raw_json = json.dumps({"params": params, "info": info}, ensure_ascii=False, indent=1)
        self._readable = format_readable(item, params)
        self.params_view.setPlainText(self._readable)
        self.to_face_button.setVisible(not item["adult"])
        self.restore_button.setEnabled(bool(params))

    def _toggle_raw(self, checked):
        if not self._current:
            return
        self.params_view.setPlainText(self._raw_json if checked else self._readable)
        self.raw_button.setText("隱藏原始資料" if checked else "顯示原始資料")

    def _restore(self):
        if not self._current:
            return
        sidecar = self._current.get("sidecar") or {}
        params = sidecar.get("params") if isinstance(sidecar, dict) else None
        if not params:
            params = parse_embedded_prompt(self._current["path"]) or {}
        workflow = self._current.get("workflow")
        kind = "img2img" if workflow in ("img2img", "inpaint") else "txt2img"
        if not params:
            self.message.emit("這張圖沒有可還原的參數")
            return
        values = dict(params)
        if kind == "img2img" and not values.get("input_image"):
            values["input_image"] = self._current["path"]
        self.restore_requested.emit(kind, values, self._current["path"])

    def _open_folder(self):
        if self._current:
            os.startfile(str(Path(self._current["path"]).parent))

    def _to_img2img(self):
        if self._current:
            self.send_to_img2img.emit(self._current["path"])

    def _to_face(self):
        if not self._current:
            return
        if self._current["adult"]:
            self.message.emit("成人模式產生的圖不能用於換臉")
            return
        self.send_to_face.emit(self._current["path"])

    def _to_caption(self):
        if self._current:
            self.send_to_caption.emit(self._current["path"])

    def _delete(self):
        if not self._current:
            return
        path = Path(self._current["path"])
        answer = QMessageBox.question(
            self,
            "刪除",
            f"把 {path.name} 移到資源回收筒？（旁邊的 .json 也會一起移）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        ok = recycle_file(path)
        sidecar = path.with_suffix(".json")
        if sidecar.exists():
            recycle_file(sidecar)
        if not ok:
            self.message.emit("刪除失敗，檔案可能還在")
            return
        self._items = [item for item in self._items if item["path"] != str(path)]
        self._apply_filters()
        self.message.emit(f"已移到資源回收筒：{path.name}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in IMAGE_SUFFIXES:
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            params = read_sidecar_params(path)
            item = {
                "path": str(path),
                "mtime": path.stat().st_mtime,
                "adult": bool((params or {}).get("adult")),
                "workflow": str((params or {}).get("workflow") or ""),
                "kind": "",
                "params": (params or {}).get("params") or {},
                "sidecar": params,
            }
            if item["workflow"] in KIND_NAMES:
                item["kind"] = KIND_NAMES[item["workflow"]]
            self._items = [entry for entry in self._items if entry["path"] != str(path)] + [item]
            self._items.sort(key=lambda entry: entry["mtime"], reverse=True)
            self._apply_filters()
            self._select_path(str(path))
            self.message.emit("已加入拖入的圖片")
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def _select_path(self, path):
        for row in range(self.model.rowCount()):
            entry = self.model.item(row)
            if entry and entry.data(Qt.UserRole)["path"] == path:
                self.list_view.setCurrentIndex(entry.index())
                return


