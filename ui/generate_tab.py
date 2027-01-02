import fnmatch
import json
import random
import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices, QIntValidator, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.sidecar import write_sidecar
from core.translator import Translator
from core.workflow_runner import WorkflowRunner
from ui.icons import icon as ui_icon
from ui.widgets import (
    CollapsibleCard,
    ElidedComboBox,
    ImagePreview,
    LabeledSlider,
    PreviewPane,
    ThumbStrip,
)
from ui.workers import FunctionWorker, GenerateWorker

QUALITY_PRESETS = {"快速": (15, 6), "標準": (25, 7), "精細": (40, 7)}
DEFAULT_SDXL_MODELS = ["ponyDiffusion*", "bigASP*"]
DEFAULT_FAVORITE_TAGS = {
    "畫質": ["best quality", "masterpiece", "highres"],
    "光線": ["soft lighting", "cinematic lighting"],
    "構圖": ["close-up", "full body", "from above"],
}
ADULT_TAG_WORDS = ("nsfw", "nude", "naked", "explicit", "hentai", "sex", "erotic")


class PromptHistoryDialog(QDialog):
    picked = Signal(str, bool)

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setWindowTitle("提示詞歷史")
        self.resize(560, 420)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜尋提示詞…")
        layout.addWidget(self.search)
        self.list = QListWidget()
        for text in items:
            item = QListWidgetItem(str(text))
            item.setData(Qt.UserRole, str(text))
            self.list.addItem(item)
        layout.addWidget(self.list, 1)
        hint = QLabel("點選填入；Shift＋點選附加。")
        hint.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(hint)
        self.search.textChanged.connect(self._filter)
        self.list.itemClicked.connect(self._pick)

    def _filter(self, text):
        text = text.strip().lower()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(bool(text) and text not in item.text().lower())

    def _pick(self, item):
        append = bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)
        self.picked.emit(item.data(Qt.UserRole), append)
        self.accept()

FALLBACK_OBJECT_INFO = {
    "sampler_name": ["euler", "euler_ancestral", "dpmpp_2m", "dpmpp_2m_sde", "ddim"],
    "scheduler": ["normal", "karras", "exponential", "sgm_uniform", "simple"],
}


def lora_fits(lora, is_xl):
    name = str((lora or {}).get("name") if isinstance(lora, dict) else lora or "").lower()
    if "sdxl" in name or "pony" in name or "illustrious" in name:
        return is_xl
    if "sd15" in name or "sd_15" in name:
        return not is_xl
    return True


class GenerateTab(QWidget):
    progress_signal = Signal(int, int, str)
    busy_changed = Signal(bool)
    message = Signal(str)
    send_to_img2img = Signal(str)
    send_to_face = Signal(str)
    send_to_caption = Signal(str)

    workflow_name = "txt2img"
    tab_key = "txt2img"
    default_preset = "2:3"
    auto_upscale_supported = False
    supports_styles = False

    def __init__(self, client_getter, workflows_dir, settings, adult_getter, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self.workflows_dir = Path(workflows_dir)
        self.settings = settings
        self.adult_getter = adult_getter
        self.results = []
        self._adult_by_path = {}
        self._worker = None
        self._remaining = 0
        self._interrupted = False
        self._last_seed = None
        self._restored_size = None
        self._upscale_workers = set()
        self.translator = Translator()
        self._style_queue = []
        self._style_active = False
        self._style_total = 0
        self._style_done = 0
        self._styles_loading = False
        self._styles_list_worker = None
        self._user_sampling = {
            "steps": 25,
            "cfg": 7.0,
            "sampler_name": "dpmpp_2m",
            "scheduler": "karras",
        }
        self._build()
        self._restore_state()
        QTimer.singleShot(0, self.reload_models)
        QTimer.singleShot(50, self.reload_object_info)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(2)
        splitter.setStyleSheet("QSplitter::handle { background: transparent; }")

        prompt_widget = QWidget()
        prompt_row = QHBoxLayout(prompt_widget)
        prompt_row.setContentsMargins(0, 0, 0, 0)
        prompt_row.setSpacing(8)
        prompt_col = QVBoxLayout()
        prompt_col.setSpacing(4)
        self.positive = QPlainTextEdit()
        self.positive.setPlaceholderText("描述想要生成的內容")
        self.positive.setMinimumHeight(64)
        positive_row = QHBoxLayout()
        positive_row.setSpacing(4)
        positive_row.addWidget(self.positive, 1)
        side = QVBoxLayout()
        side.setSpacing(4)
        self.history_button = QPushButton(ui_icon("history"), "")
        self.history_button.setToolTip("提示詞歷史")
        self.history_button.setFixedSize(32, 32)
        self.history_button.clicked.connect(self._show_prompt_history)
        side.addWidget(self.history_button)
        side.addStretch(1)
        positive_row.addLayout(side)
        self.negative = QPlainTextEdit()
        self.negative.setPlaceholderText("不想出現的內容")
        self.negative.setFixedHeight(54)
        self.negative.setVisible(False)
        self._negative_cleared = False
        self.negative_toggle = QPushButton("反向：預設 ▼")
        self.negative_toggle.setCheckable(True)
        self.negative_toggle.setChecked(False)
        self.negative_toggle.clicked.connect(self._toggle_negative)
        self.negative_clear = QPushButton("清空")
        self.negative_clear.setToolTip("明確送出空的反向提示詞")
        self.negative_clear.clicked.connect(self._clear_negative)
        negative_row = QHBoxLayout()
        negative_row.setContentsMargins(0, 0, 0, 0)
        negative_row.addWidget(self.negative_toggle)
        negative_row.addWidget(self.negative_clear)
        negative_row.addStretch(1)
        prompt_col.addLayout(positive_row)
        prompt_col.addLayout(negative_row)
        prompt_col.addWidget(self.negative)

        self.tags_toggle = QPushButton("常用標籤 ▲")
        self.tags_toggle.setCheckable(True)
        self.tags_toggle.setChecked(True)
        self.tags_toggle.setProperty("flat", True)
        self.tags_toggle.clicked.connect(self._toggle_tags)
        tags_header = QHBoxLayout()
        tags_header.addWidget(self.tags_toggle)
        tags_header.addStretch(1)
        self.tags_manage = QPushButton("管理")
        self.tags_manage.setProperty("flat", True)
        self.tags_manage.setFixedHeight(26)
        self.tags_manage.clicked.connect(self._manage_tags)
        tags_header.addWidget(self.tags_manage)
        prompt_col.addLayout(tags_header)
        self.tags_scroll = QScrollArea()
        self.tags_scroll.setWidgetResizable(True)
        self.tags_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tags_scroll.setFixedHeight(38)
        self.tags_host = QWidget()
        self.tags_layout = QHBoxLayout(self.tags_host)
        self.tags_layout.setContentsMargins(0, 0, 0, 0)
        self.tags_layout.setSpacing(4)
        self.tags_scroll.setWidget(self.tags_host)
        prompt_col.addWidget(self.tags_scroll)
        prompt_row.addLayout(prompt_col, 1)

        action_col = QVBoxLayout()
        action_col.setSpacing(6)
        self.generate_button = QPushButton(ui_icon("play", role="primary_fg"), "生成")
        self.generate_button.setDefault(True)
        self.generate_button.setMinimumHeight(44)
        self.generate_button.setMinimumWidth(122)
        self.generate_button.setCursor(Qt.PointingHandCursor)
        self.generate_button.clicked.connect(self.generate)
        self.interrupt_button = QPushButton(ui_icon("stop", role="danger"), "中斷")
        self.interrupt_button.setProperty("danger", True)
        self.interrupt_button.setEnabled(False)
        self.interrupt_button.setCursor(Qt.PointingHandCursor)
        self.interrupt_button.clicked.connect(self.interrupt)
        action_col.addWidget(self.generate_button)
        action_col.addWidget(self.interrupt_button)
        action_col.addStretch(1)
        prompt_row.addLayout(action_col)
        splitter.addWidget(prompt_widget)

        body_widget = QWidget()
        body = QHBoxLayout(body_widget)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setMinimumWidth(244)
        left_scroll.setMaximumWidth(284)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        card_host = QWidget()
        cards = QVBoxLayout(card_host)
        cards.setContentsMargins(0, 0, 4, 0)
        cards.setSpacing(8)
        cards.addWidget(self._build_basic_card())
        cards.addWidget(self._build_advanced_card())
        cards.addStretch(1)
        left_scroll.setWidget(card_host)
        body.addWidget(left_scroll)

        right = QVBoxLayout()
        right.setSpacing(6)
        preview_top = self._build_preview_top()
        if preview_top is not None:
            right.addWidget(preview_top)
        self.preview = ImagePreview(placeholder="輸入提示詞後按生成")
        self.preview.setStyleSheet("color: #9aa4b2;")
        self.preview_pane = PreviewPane(self.preview)
        self.preview_pane.open_folder.connect(self._open_folder)
        self.preview_pane.zoom.connect(self._open_original)
        self.preview_pane.more.connect(self._show_more_menu)
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(self.preview_pane)
        right.addWidget(self.view_stack, 1)
        preview_bottom = self._build_preview_bottom()
        if preview_bottom is not None:
            right.addWidget(preview_bottom)
        self.thumbs = ThumbStrip()
        self.thumbs.setFixedHeight(96)
        self.thumbs.setVisible(False)
        self.thumbs.selected_path.connect(self._show_path)
        self.thumbs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self._thumb_menu)
        right.addWidget(self.thumbs)
        self.actions_widget = QWidget()
        actions_layout = QHBoxLayout(self.actions_widget)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.addLayout(self._result_buttons())
        self.actions_widget.setVisible(False)
        right.addWidget(self.actions_widget)
        body.addLayout(right, 1)
        splitter.addWidget(body_widget)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([112, 648])
        root.addWidget(splitter, 1)

        self.negative.textChanged.connect(self._update_negative_label)
        self._sync_quality()
        self._after_build()
        self._setup_shortcuts()
        self._ensure_favorite_tags()
        self._refresh_tags()

    def _after_build(self):
        pass

    def _open_xy(self):
        from ui.xy_dialog import XYDialog

        dialog = XYDialog(self, self)
        dialog.exec()

    def _setup_shortcuts(self):
        for sequence, delta in (("Ctrl+Up", 0.1), ("Ctrl+Down", -0.1)):
            shortcut = QShortcut(QKeySequence(sequence), self.positive)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda d=delta: self._adjust_weight(d))

    def _adjust_weight(self, delta):
        cursor = self.positive.textCursor()
        text = cursor.selectedText().replace("\u2029", " ").strip()
        if not text:
            return
        match = re.fullmatch(r"\((.*):([0-9]*\.?[0-9]+)\)", text)
        if match:
            base = match.group(1)
            weight = float(match.group(2))
        else:
            base = text
            weight = 1.0
        weight = max(0.1, min(2.0, round(weight + delta, 1)))
        cursor.insertText(f"({base}:{weight:g})")
        self.positive.setTextCursor(cursor)

    def _show_prompt_history(self):
        items = [str(item) for item in (self.settings.get("prompt_history") or [])]
        if not items:
            self.message.emit("尚無提示詞歷史")
            return
        dialog = PromptHistoryDialog(items, self)
        dialog.picked.connect(self._apply_history_prompt)
        dialog.exec()

    def _apply_history_prompt(self, text, append):
        current = self.positive.toPlainText().strip()
        if append and current:
            self.positive.setPlainText(current.rstrip() + ", " + text)
        else:
            self.positive.setPlainText(text)

    def _remember_prompt(self, text):
        text = str(text or "").strip()
        if not text:
            return
        history = [str(item) for item in (self.settings.get("prompt_history") or [])]
        history = [item for item in history if item != text]
        history.insert(0, text)
        self.settings.set("prompt_history", history[:200])
        try:
            self.settings.save()
        except OSError:
            pass

    def _ensure_favorite_tags(self):
        tags = self.settings.get("favorite_tags")
        if not isinstance(tags, dict) or not tags:
            self.settings.set(
                "favorite_tags",
                {group: list(values) for group, values in DEFAULT_FAVORITE_TAGS.items()},
            )
            try:
                self.settings.save()
            except OSError:
                pass

    def _tag_allowed(self, tag):
        if bool(self.adult_getter()):
            return True
        lowered = str(tag).lower()
        return not any(word in lowered for word in ADULT_TAG_WORDS)

    def _refresh_tags(self):
        while self.tags_layout.count():
            item = self.tags_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        tags = self.settings.get("favorite_tags")
        if not isinstance(tags, dict):
            tags = {}
        for group, values in tags.items():
            if not isinstance(values, list):
                continue
            for tag in values:
                tag = str(tag).strip()
                if not tag or not self._tag_allowed(tag):
                    continue
                button = QPushButton(tag)
                button.setProperty("chip", True)
                button.setFixedHeight(26)
                button.setCursor(Qt.PointingHandCursor)
                button.setToolTip(f"{group}｜點擊附加，右鍵移除")
                button.clicked.connect(lambda _=False, t=tag: self._append_tag(t))
                button.setContextMenuPolicy(Qt.CustomContextMenu)
                button.customContextMenuRequested.connect(
                    lambda pos, b=button, t=tag, g=group: self._remove_tag_menu(b, pos, t, g)
                )
                self.tags_layout.addWidget(button)
        self.tags_layout.addStretch(1)

    def _toggle_tags(self, checked):
        self.tags_scroll.setVisible(bool(checked))
        self.tags_toggle.setText("常用標籤 ▲" if checked else "常用標籤 ▼")

    def _append_tag(self, tag):
        current = self.positive.toPlainText().strip()
        existing = [part.strip().lower() for part in current.split(",")] if current else []
        if tag.lower() in existing:
            return
        self.positive.setPlainText((current.rstrip() + ", " if current else "") + tag)

    def _remove_tag_menu(self, button, pos, tag, group):
        menu = QMenu(self)
        action = menu.addAction(f"從「{group}」移除 {tag}")
        if menu.exec(button.mapToGlobal(pos)) is action:
            tags = self.settings.get("favorite_tags")
            if isinstance(tags, dict) and isinstance(tags.get(group), list):
                tags[group] = [item for item in tags[group] if str(item) != tag]
                self.settings.set("favorite_tags", tags)
                try:
                    self.settings.save()
                except OSError:
                    pass
                self._refresh_tags()

    def _save_favorite_tags(self, tags):
        self.settings.set("favorite_tags", tags)
        try:
            self.settings.save()
        except OSError:
            pass
        self._refresh_tags()

    def _manage_tags(self):
        tags = self.settings.get("favorite_tags")
        tags = dict(tags) if isinstance(tags, dict) else {}
        if not tags:
            tags = {group: list(values) for group, values in DEFAULT_FAVORITE_TAGS.items()}
        dialog = QDialog(self)
        dialog.setWindowTitle("管理常用標籤")
        dialog.resize(440, 380)
        layout = QVBoxLayout(dialog)
        group_combo = QComboBox()
        group_combo.addItems(list(tags.keys()))
        layout.addWidget(group_combo)
        tag_list = QListWidget()
        layout.addWidget(tag_list, 1)

        def load_group():
            tag_list.clear()
            for tag in tags.get(group_combo.currentText()) or []:
                tag_list.addItem(str(tag))

        load_group()
        group_combo.currentTextChanged.connect(lambda _text: load_group())
        add_row = QHBoxLayout()
        tag_edit = QLineEdit()
        tag_edit.setPlaceholderText("新增標籤（例如 best quality）")
        add_tag = QPushButton("新增標籤")
        add_row.addWidget(tag_edit, 1)
        add_row.addWidget(add_tag)
        layout.addLayout(add_row)
        buttons = QHBoxLayout()
        add_group = QPushButton("新增分組")
        remove_tag = QPushButton("刪除選取")
        close_button = QPushButton("關閉")
        buttons.addWidget(add_group)
        buttons.addWidget(remove_tag)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        def do_add_tag():
            group = group_combo.currentText()
            text = tag_edit.text().strip()
            if not group or not text:
                return
            values = tags.setdefault(group, [])
            if text not in values:
                values.append(text)
            tag_edit.clear()
            self._save_favorite_tags(tags)
            load_group()

        def do_remove_tag():
            group = group_combo.currentText()
            item = tag_list.currentItem()
            if item is None:
                return
            tags[group] = [tag for tag in (tags.get(group) or []) if str(tag) != item.text()]
            self._save_favorite_tags(tags)
            load_group()

        def do_add_group():
            name, ok = QInputDialog.getText(dialog, "新增分組", "分組名稱：")
            name = name.strip()
            if ok and name and name not in tags:
                tags[name] = []
                group_combo.addItem(name)
                group_combo.setCurrentText(name)
                self._save_favorite_tags(tags)

        add_tag.clicked.connect(do_add_tag)
        tag_edit.returnPressed.connect(do_add_tag)
        remove_tag.clicked.connect(do_remove_tag)
        add_group.clicked.connect(do_add_group)
        close_button.clicked.connect(dialog.accept)
        dialog.exec()

    def _build_basic_card(self):
        self.basic_card = CollapsibleCard("基本", expanded=True)
        layout = self.basic_card.content_layout
        extra_top = self._build_extra_top()
        if extra_top is not None:
            layout.addWidget(extra_top)
        self._extra_sliders = QVBoxLayout()
        self._extra_sliders.setSpacing(4)
        layout.addLayout(self._extra_sliders)
        self._build_extra_sliders()
        layout.addWidget(self._model_row())
        layout.addWidget(self._build_size_section())
        layout.addWidget(self._build_quality_section())
        layout.addLayout(self._seed_row())
        layout.addLayout(self._count_row())
        return self.basic_card

    def _build_advanced_card(self):
        self.advanced_card = CollapsibleCard("進階", expanded=self._advanced_open())
        layout = self.advanced_card.content_layout
        sampler_row = QHBoxLayout()
        self.sampler_combo = QComboBox()
        self.scheduler_combo = QComboBox()
        sampler_row.addWidget(self._labeled("取樣器", self.sampler_combo))
        sampler_row.addWidget(self._labeled("排程器", self.scheduler_combo))
        layout.addLayout(sampler_row)

        sliders = QHBoxLayout()
        self.steps_slider = LabeledSlider("步數", 1, 60, 1, 25, decimals=0)
        self.cfg_slider = LabeledSlider("CFG", 1, 15, 0.5, 7, decimals=1)
        sliders.addWidget(self.steps_slider)
        sliders.addWidget(self.cfg_slider)
        layout.addLayout(sliders)
        self.steps_slider.valueChanged.connect(self._sync_quality)
        self.cfg_slider.valueChanged.connect(self._sync_quality)
        self.sampler_combo.currentTextChanged.connect(self._remember_user_sampling)
        self.scheduler_combo.currentTextChanged.connect(self._remember_user_sampling)

        self.loras_layout = QVBoxLayout()
        self.loras_layout.setSpacing(4)
        layout.addLayout(self.loras_layout)
        self._lora_rows = []
        self._lora_names = []
        self.lora_button = QPushButton(ui_icon("plus"), "加入 LoRA")
        self.lora_button.clicked.connect(lambda: self._add_lora_row())
        layout.addWidget(self.lora_button)

        self.styles_button = QPushButton(ui_icon("palette"), "全模型批次")
        self.styles_button.setToolTip("用所有 checkpoint 各產一張（與 TG /styles 相同）")
        self.styles_button.clicked.connect(self.generate_styles)
        self.styles_button.setVisible(self.supports_styles)
        layout.addWidget(self.styles_button)

        if self.auto_upscale_supported:
            auto_row = QHBoxLayout()
            self.auto_upscale_check = QCheckBox("生成後自動放大")
            self.auto_upscale_check.setChecked(False)
            self.auto_upscale_combo = QComboBox()
            for ratio in (1.5, 2.0, 4.0):
                self.auto_upscale_combo.addItem(f"{ratio:g} 倍", ratio)
            self.auto_upscale_combo.setCurrentIndex(1)
            auto_row.addWidget(self.auto_upscale_check)
            auto_row.addWidget(self.auto_upscale_combo)
            layout.addLayout(auto_row)

        layout.addLayout(self._preset_row())
        if self.tab_key == "txt2img":
            self.xy_button = QPushButton(ui_icon("grid"), "XY 參數比較…")
            self.xy_button.clicked.connect(self._open_xy)
            layout.addWidget(self.xy_button)
        self.advanced_card.toggled.connect(self._remember_advanced)
        return self.advanced_card

    def _build_size_section(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel("尺寸比例"))
        row = QHBoxLayout()
        row.setSpacing(2)
        self.size_group = QButtonGroup(self)
        self.size_group.setExclusive(True)
        self._size_buttons = {}
        for name in self._preset_names():
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setProperty("segment", True)
            btn.setMinimumHeight(26)
            btn.clicked.connect(lambda _=False, n=name: self._size_selected(n))
            self.size_group.addButton(btn)
            self._size_buttons[name] = btn
            row.addWidget(btn)
        layout.addLayout(row)

        self.size_spin_widget = QWidget()
        spin_row = QHBoxLayout(self.size_spin_widget)
        spin_row.setContentsMargins(0, 0, 0, 0)
        self.width_spin = QSpinBox()
        self.height_spin = QSpinBox()
        for spin in (self.width_spin, self.height_spin):
            spin.setRange(64, 4096)
            spin.setSingleStep(8)
            spin.setValue(512)
        self.width_spin.valueChanged.connect(lambda v: self._snap_spin(self.width_spin, v))
        self.height_spin.valueChanged.connect(lambda v: self._snap_spin(self.height_spin, v))
        spin_row.addWidget(QLabel("寬"))
        spin_row.addWidget(self.width_spin)
        spin_row.addWidget(QLabel("高"))
        spin_row.addWidget(self.height_spin)
        spin_row.addStretch(1)
        self.size_spin_widget.setVisible(False)
        layout.addWidget(self.size_spin_widget)
        self.size_hint = QLabel("")
        self.size_hint.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(self.size_hint)
        return box

    def _build_quality_section(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel("品質"))
        row = QHBoxLayout()
        row.setSpacing(2)
        self.quality_group = QButtonGroup(self)
        self.quality_group.setExclusive(True)
        self._quality_buttons = {}
        for name in QUALITY_PRESETS:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setProperty("segment", True)
            btn.setMinimumHeight(26)
            btn.clicked.connect(lambda _=False, n=name: self._quality_selected(n))
            self.quality_group.addButton(btn)
            self._quality_buttons[name] = btn
            row.addWidget(btn)
        layout.addLayout(row)
        self.quality_hint = QLabel("")
        self.quality_hint.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(self.quality_hint)
        return box

    def _build_preview_top(self):
        return None

    def _build_preview_bottom(self):
        return None

    def _on_path_shown(self, path):
        pass

    def _toggle_negative(self, checked):
        self.negative.setVisible(bool(checked))
        self._update_negative_label()

    def _clear_negative(self):
        self._negative_cleared = True
        self.negative.setPlainText("")
        self._update_negative_label()

    def _update_negative_label(self):
        text = self.negative.toPlainText().strip().replace("\n", " ")
        if text:
            self._negative_cleared = False
        summary = text[:40] + ("…" if len(text) > 40 else "")
        if summary:
            prefix = f"反向：{summary}"
        elif self._negative_cleared:
            prefix = "反向：（已清空）"
        else:
            prefix = "反向：預設"
        arrow = "▲" if self.negative.isVisible() else "▼"
        self.negative_toggle.setText(f"{prefix} {arrow}")

    def _quality_selected(self, name):
        steps, cfg = self._quality_presets()[name]
        self._quality_applying = True
        self.steps_slider.set_value(steps)
        self.cfg_slider.set_value(cfg)
        self._quality_applying = False
        self._sync_quality()

    def _remember_user_sampling(self, *_):
        if getattr(self, "_quality_applying", False):
            return
        profile = self._profile() if hasattr(self, "model_combo") else {}
        if not (profile and ("steps" in profile or "cfg" in profile)):
            self._user_sampling["steps"] = int(round(self.steps_slider.value()))
            self._user_sampling["cfg"] = round(float(self.cfg_slider.value()), 1)
        if not profile.get("sampler_name") and self.sampler_combo.currentText():
            self._user_sampling["sampler_name"] = self.sampler_combo.currentText()
        if not profile.get("scheduler") and self.scheduler_combo.currentText():
            self._user_sampling["scheduler"] = self.scheduler_combo.currentText()

    def _sync_quality(self, *_):
        if getattr(self, "_quality_applying", False):
            return
        self._remember_user_sampling()
        current = (
            int(round(self.steps_slider.value())),
            round(float(self.cfg_slider.value()), 1),
        )
        matched = None
        for name, preset in self._quality_presets().items():
            if (preset[0], float(preset[1])) == current:
                matched = name
                break
        for name, button in self._quality_buttons.items():
            self.quality_group.setExclusive(False)
            button.setChecked(name == matched)
        self.quality_group.setExclusive(True)
        self.quality_hint.setText("" if matched else "自訂")

    def _advanced_open(self):
        ui = self.settings.values.get("ui")
        tab = ui.get(self.tab_key) if isinstance(ui, dict) else None
        return bool(tab.get("advanced_open")) if isinstance(tab, dict) else False

    def _remember_advanced(self, expanded):
        ui = self.settings.values.get("ui")
        if not isinstance(ui, dict):
            ui = {}
            self.settings.values["ui"] = ui
        tab = ui.get(self.tab_key)
        if not isinstance(tab, dict):
            tab = {}
            ui[self.tab_key] = tab
        tab["advanced_open"] = bool(expanded)
        try:
            self.settings.save()
        except OSError:
            pass

    def _profile(self, model_name=None):
        raw = self.model_combo.currentText() if model_name is None else str(model_name or "")
        name = raw.lower()
        base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        profiles = self.settings.get("model_profiles") or {}
        if not name or not isinstance(profiles, dict):
            return {}
        for pattern, profile in profiles.items():
            pat = str(pattern).lower()
            if (fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(base, pat)) and isinstance(profile, dict):
                return profile
        return {}

    def _quality_presets(self, model_name=None):
        profile = self._profile(model_name)
        if profile and ("steps" in profile or "cfg" in profile):
            steps = int(profile.get("steps", 25) or 25)
            cfg = float(profile.get("cfg", 7) or 7)
            quick_steps = max(1, int(round(steps * 0.66)))
            quick_cfg = round(max(0.5, cfg * 0.85) * 10) / 10
            fine_steps = min(60, max(steps + 1, int(round(steps * 1.6))))
            return {"快速": (quick_steps, quick_cfg), "標準": (steps, cfg), "精細": (fine_steps, cfg)}
        return QUALITY_PRESETS

    def _sampling_for_model(self, model_name=None, base=None):
        profile = self._profile(model_name)
        fallback = self._user_sampling
        source = base if isinstance(base, dict) else fallback
        steps = int(source.get("steps", fallback["steps"]) or fallback["steps"])
        cfg = float(source.get("cfg", fallback["cfg"]) or fallback["cfg"])
        sampler = str(source.get("sampler_name") or fallback["sampler_name"])
        scheduler = str(source.get("scheduler") or fallback["scheduler"])
        if profile and ("steps" in profile or "cfg" in profile):
            steps, cfg = self._quality_presets(model_name)["標準"]
        if profile.get("sampler_name"):
            sampler = str(profile["sampler_name"])
        if profile.get("scheduler"):
            scheduler = str(profile["scheduler"])
        return steps, float(cfg), sampler, scheduler

    def _enable_profiles(self):
        self._profile_ready = True

    def _apply_profile(self):
        profile = self._profile()
        steps, cfg, sampler, scheduler = self._sampling_for_model(base=self._user_sampling)
        self._quality_applying = True
        self.steps_slider.set_value(steps)
        self.cfg_slider.set_value(cfg)
        if sampler:
            if self.sampler_combo.findText(sampler) < 0:
                self.sampler_combo.addItem(sampler)
            self.sampler_combo.setCurrentText(sampler)
        if scheduler:
            if self.scheduler_combo.findText(scheduler) < 0:
                self.scheduler_combo.addItem(scheduler)
            self.scheduler_combo.setCurrentText(scheduler)
        self._quality_applying = False
        self._sync_quality()
        self.model_hint.setText("已套用此模型建議設定" if profile else "")

    def _is_xl(self, model_name=None):
        raw = self.model_combo.currentText() if model_name is None else str(model_name or "")
        name = raw.lower()
        if not name:
            return False
        base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        family = str(self._profile(raw).get("family") or "").lower()
        if family == "sdxl":
            return True
        if family == "sd15":
            return False
        patterns = self.settings.get("sdxl_models") or DEFAULT_SDXL_MODELS
        if any(
            fnmatch.fnmatch(name, str(pattern).lower()) or fnmatch.fnmatch(base, str(pattern).lower())
            for pattern in patterns
        ):
            return True
        return "xl" in name or "pony" in name

    def _ratio_size(self, name, model_name=None):
        if self._is_xl(model_name):
            sizes = {"2:3": (832, 1216), "3:2": (1216, 832), "1:1": (1024, 1024)}
        else:
            sizes = {"2:3": (512, 768), "3:2": (768, 512), "1:1": (512, 512)}
        return sizes.get(name, (512, 768))

    def _apply_model_params(self, base, ckpt, size_name=None):
        values = dict(base)
        values["ckpt"] = ckpt
        is_xl = self._is_xl(ckpt)
        ratio = size_name if size_name is not None else self._selected_size_name()
        if ratio in ("2:3", "3:2", "1:1"):
            values["width"], values["height"] = self._ratio_size(ratio, ckpt)
        elif "width" not in values or "height" not in values:
            values["width"], values["height"] = self._ratio_size("2:3", ckpt)
        steps, cfg, sampler, scheduler = self._sampling_for_model(ckpt, base=self._user_sampling)
        values["steps"] = int(steps)
        values["cfg"] = float(cfg)
        values["sampler_name"] = sampler
        values["scheduler"] = scheduler
        profile = self._profile(ckpt)
        if profile.get("clip_skip"):
            values["clip_skip"] = int(profile["clip_skip"])
        else:
            values.pop("clip_skip", None)
        values["loras"] = [
            lora for lora in (base.get("loras") or []) if lora_fits(lora, is_xl)
        ]
        return values

    def _on_model_changed(self, _text=None):
        if getattr(self, "_profile_ready", False):
            self._apply_profile()
        name = self._selected_size_name()
        if name == "沿用原圖":
            self._size_selected(name)
            return
        restored = getattr(self, "_restored_size", None)
        if restored:
            self._restored_size = None
            width, height = restored
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
            self.size_hint.setText(f"{width}×{height}")
            return
        if name in ("2:3", "3:2", "1:1"):
            self._size_selected(name)

    def _result_menu(self, parent):
        menu = QMenu(parent)
        action = menu.addAction(ui_icon("img2img"), "送到圖生圖")
        action.triggered.connect(self._send_img2img)
        path = self._current_path()
        face = menu.addAction(ui_icon("faceswap_image"), "送到換臉")
        face.setEnabled(bool(path) and not self._sidecar_adult(path))
        face.triggered.connect(self._send_face)
        caption = menu.addAction(ui_icon("tagger"), "反推")
        caption.triggered.connect(self._send_caption)
        upscale = menu.addMenu(ui_icon("zoom"), "放大")
        for ratio in (1.5, 2.0, 4.0):
            item = upscale.addAction(f"{ratio:g} 倍")
            item.setEnabled(bool(path))
            item.triggered.connect(
                lambda _checked=False, value=ratio: self._upscale_current(value)
            )
        menu.addSeparator()
        folder = menu.addAction(ui_icon("folder"), "開啟資料夾")
        folder.triggered.connect(self._open_folder)
        return menu

    def _show_more_menu(self):
        self._result_menu(self.preview_pane).exec(QCursor.pos())

    def _thumb_menu(self, pos):
        item = self.thumbs.itemAt(pos)
        if item is None:
            return
        self.thumbs.setCurrentItem(item)
        self._result_menu(self.thumbs).exec(self.thumbs.mapToGlobal(pos))

    def _open_original(self):
        path = self._current_path()
        if not path:
            self.message.emit("請先選一張結果")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(Path(path).name)
        dialog.resize(900, 700)
        layout = QVBoxLayout(dialog)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        label = QLabel()
        pix = QPixmap(str(path))
        pix.setDevicePixelRatio(self.devicePixelRatioF() or 1.0)
        label.setPixmap(pix)
        label.setAlignment(Qt.AlignCenter)
        scroll.setWidget(label)
        layout.addWidget(scroll)
        dialog.exec()


    def _labeled(self, text, widget):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(text))
        layout.addWidget(widget)
        return box

    def _fill_lora_combo(self, combo, preferred=None):
        current = preferred if preferred is not None else combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._lora_names)
        index = combo.findText(current)
        if index < 0 and self._lora_names:
            index = 0
        combo.setCurrentIndex(max(0, index))
        combo.blockSignals(False)

    def _add_lora_row(self, state=None):
        state = state or {}
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        enabled = QCheckBox()
        enabled.setChecked(bool(state.get("enabled", True)))
        combo = QComboBox()
        combo.setMinimumWidth(150)
        self._fill_lora_combo(combo)
        name = str(state.get("name") or "")
        if name:
            index = combo.findText(name)
            if index >= 0:
                combo.setCurrentIndex(index)
        strength = QSlider(Qt.Horizontal)
        strength.setRange(-200, 200)
        strength.setValue(int(round(float(state.get("strength_model", 1.0)) * 100)))
        value_label = QLabel("%.2f" % (strength.value() / 100.0))
        value_label.setMinimumWidth(44)
        strength.valueChanged.connect(
            lambda value, label=value_label: label.setText("%.2f" % (value / 100.0))
        )
        remove = QPushButton("×")
        remove.setFixedWidth(26)
        row.addWidget(enabled)
        row.addWidget(combo, 1)
        row.addWidget(strength, 1)
        row.addWidget(value_label)
        row.addWidget(remove)
        self.loras_layout.addWidget(row_widget)
        entry = {
            "widget": row_widget,
            "enabled": enabled,
            "combo": combo,
            "strength": strength,
            "label": value_label,
            "name": name,
        }
        remove.clicked.connect(lambda _checked=False, item=entry: self._remove_lora_row(item))
        self._lora_rows.append(entry)
        return entry

    def _remove_lora_row(self, entry):
        if entry in self._lora_rows:
            self._lora_rows.remove(entry)
            entry["widget"].setParent(None)
            entry["widget"].deleteLater()

    def _clear_lora_rows(self):
        for entry in list(self._lora_rows):
            entry["widget"].setParent(None)
            entry["widget"].deleteLater()
        self._lora_rows = []

    def _lora_values(self):
        values = []
        for entry in self._lora_rows:
            name = entry["combo"].currentText().strip()
            if not name:
                continue
            weight = entry["strength"].value() / 100.0
            values.append(
                {
                    "name": name,
                    "strength_model": weight,
                    "strength_clip": weight,
                    "enabled": entry["enabled"].isChecked(),
                }
            )
        return values

    def _preset_row(self):
        row = QHBoxLayout()
        row.addWidget(QLabel("預設組"))
        self.preset_combo = QComboBox()
        self.preset_combo.setEditable(False)
        self.preset_combo.activated.connect(self._load_preset)
        row.addWidget(self.preset_combo, 1)
        save = QPushButton("儲存")
        save.setToolTip("把目前參數存成預設組")
        save.clicked.connect(self._save_preset)
        delete = QPushButton("刪除")
        delete.clicked.connect(self._delete_preset)
        row.addWidget(save)
        row.addWidget(delete)
        self._reload_presets()
        return row

    def _preset_store(self):
        presets = self.settings.values.get("presets")
        if not isinstance(presets, dict):
            presets = {}
            self.settings.values["presets"] = presets
        return presets

    def _tab_presets(self):
        store = self._preset_store()
        bucket = store.get(self.tab_key)
        if not isinstance(bucket, dict):
            bucket = {}
            store[self.tab_key] = bucket
        return bucket

    def _reload_presets(self, keep=None):
        if not hasattr(self, "preset_combo"):
            return
        bucket = self._tab_presets()
        current = keep if keep is not None else self.preset_combo.currentText()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItems(sorted(bucket.keys()))
        index = self.preset_combo.findText(current)
        if index >= 0:
            self.preset_combo.setCurrentIndex(index)
        self.preset_combo.blockSignals(False)

    def _preset_values(self):
        values = self._values()
        values["size"] = self._selected_size_name()
        values["count"] = self.count_spin.value()
        return values

    def _save_preset(self):
        name, ok = QInputDialog.getText(self, "儲存預設組", "名稱：", text=self.preset_combo.currentText())
        name = (name or "").strip()
        if not ok or not name:
            return
        bucket = self._tab_presets()
        bucket[name] = self._preset_values()
        try:
            self.settings.save()
        except OSError:
            pass
        self._reload_presets(keep=name)
        self.message.emit(f"已儲存預設組：{name}")

    def _delete_preset(self):
        name = self.preset_combo.currentText()
        if not name:
            self.message.emit("請先選擇預設組")
            return
        bucket = self._tab_presets()
        if name not in bucket:
            return
        del bucket[name]
        try:
            self.settings.save()
        except OSError:
            pass
        self._reload_presets(keep="")
        self.message.emit(f"已刪除預設組：{name}")

    def _load_preset(self, _index=None):
        name = self.preset_combo.currentText()
        bucket = self._tab_presets()
        state = bucket.get(name)
        if not isinstance(state, dict):
            return
        self._apply_state(dict(state))
        self._apply_pending_model()
        input_image = str(state.get("input_image") or "")
        if input_image and hasattr(self, "set_input_image"):
            from pathlib import Path

            if Path(input_image).exists():
                self.set_input_image(input_image)
        self.message.emit(f"已套用預設組：{name}")

    def _model_row(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        row = QHBoxLayout()
        self.model_combo = ElidedComboBox()
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(6)
        self.model_combo.setMinimumWidth(0)
        self.model_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.model_combo.currentTextChanged.connect(self._on_model_changed)
        self.refresh_button = QPushButton(ui_icon("refresh"), "")
        self.refresh_button.setToolTip("重新整理模型清單")
        self.refresh_button.setFixedWidth(30)
        self.refresh_button.clicked.connect(self.reload_models)
        row.addWidget(QLabel("模型"))
        row.addWidget(self.model_combo, 1)
        row.addWidget(self.refresh_button)
        layout.addLayout(row)
        self.model_hint = QLabel("")
        self.model_hint.setStyleSheet("color: gray; font-size: 11px;")
        self.model_hint.setWordWrap(True)
        layout.addWidget(self.model_hint)
        return box

    def _build_extra_top(self):
        return QWidget()

    def _build_extra_sliders(self):
        pass

    def _preset_names(self):
        return ["2:3", "3:2", "1:1", "自訂"]

    def _snap_spin(self, spin, value):
        snapped = max(64, int(round(value / 8.0)) * 8)
        if snapped != value:
            spin.setValue(snapped)

    def _seed_row(self):
        row = QHBoxLayout()
        self.seed_edit = QLineEdit("-1")
        self.seed_edit.setValidator(QIntValidator(-1, 2**31 - 1, self))
        self.seed_edit.setToolTip("-1 = 隨機")
        dice = QPushButton(ui_icon("dice"), "")
        dice.setToolTip("設回 -1（隨機）")
        dice.setFixedWidth(32)
        dice.clicked.connect(lambda: self.seed_edit.setText("-1"))
        self._dice_button = dice
        reuse = QPushButton(ui_icon("history"), "")
        reuse.setToolTip("沿用上一張的種子")
        reuse.setFixedWidth(32)
        reuse.clicked.connect(self._reuse_seed)
        self._reuse_button = reuse
        row.addWidget(QLabel("種子"))
        row.addWidget(self.seed_edit, 1)
        row.addWidget(dice)
        row.addWidget(reuse)
        return row

    def _count_row(self):
        row = QHBoxLayout()
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 8)
        self.count_spin.setValue(1)
        row.addWidget(QLabel("張數"))
        row.addWidget(self.count_spin)
        row.addStretch(1)
        return row

    def _result_buttons(self):
        row = QHBoxLayout()
        open_button = QPushButton(ui_icon("folder"), "開啟資料夾")
        open_button.clicked.connect(self._open_folder)
        self._open_folder_button = open_button
        self.to_img2img_button = QPushButton("送到圖生圖")
        self.to_img2img_button.clicked.connect(self._send_img2img)
        self.to_face_button = QPushButton("送到換臉")
        self.to_face_button.clicked.connect(self._send_face)
        to_caption = QPushButton("反推")
        to_caption.clicked.connect(self._send_caption)
        self.upscale_button = QPushButton("放大")
        menu = QMenu(self)
        for ratio in (1.5, 2.0, 4.0):
            action = menu.addAction(f"{ratio:g} 倍")
            action.triggered.connect(
                lambda _checked=False, value=ratio: self._upscale_current(value)
            )
        self.upscale_button.setMenu(menu)
        row.addWidget(open_button)
        row.addWidget(self.to_img2img_button)
        row.addWidget(self.to_face_button)
        row.addWidget(to_caption)
        row.addWidget(self.upscale_button)
        return row

    def refresh_icons(self, theme=None):
        self.history_button.setIcon(ui_icon("history", theme=theme))
        self.generate_button.setIcon(ui_icon("play", theme=theme, role="primary_fg"))
        self.interrupt_button.setIcon(ui_icon("stop", theme=theme, role="danger"))
        self.refresh_button.setIcon(ui_icon("refresh", theme=theme))
        self.lora_button.setIcon(ui_icon("plus", theme=theme))
        self.styles_button.setIcon(ui_icon("palette", theme=theme))
        if hasattr(self, "xy_button"):
            self.xy_button.setIcon(ui_icon("grid", theme=theme))
        if hasattr(self, "_dice_button"):
            self._dice_button.setIcon(ui_icon("dice", theme=theme))
        if hasattr(self, "_reuse_button"):
            self._reuse_button.setIcon(ui_icon("history", theme=theme))
        if hasattr(self, "_open_folder_button"):
            self._open_folder_button.setIcon(ui_icon("folder", theme=theme))

    def _reuse_seed(self):
        if self._last_seed is None:
            self.message.emit("還沒有上一張的種子")
            return
        self.seed_edit.setText(str(self._last_seed))

    def reload_models(self):
        def task():
            client = self.client_getter()
            adult = bool(self.adult_getter())
            return (
                client.list_models("checkpoints", adult),
                client.list_models("loras", adult),
            )

        worker = FunctionWorker(task, self)
        worker.result.connect(self._models_loaded)
        worker.error.connect(lambda text: self.message.emit(f"讀取模型失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _models_loaded(self, payload):
        if isinstance(payload, tuple):
            names, loras = payload
        else:
            names, loras = payload, []
        self._lora_names = list(loras or [])
        for row in self._lora_rows:
            self._fill_lora_combo(row["combo"], row.get("name"))
        current = self.model_combo.currentText()
        self.model_combo.clear()
        self.model_combo.addItems(list(names or []))
        if current:
            index = self.model_combo.findText(current)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)
        self._apply_pending_model()
        self._profile_ready = False
        QTimer.singleShot(0, self._enable_profiles)
        if not names:
            self.message.emit("模型清單是空的，請確認 ComfyUI 的 models\\checkpoints")

    def reload_object_info(self):
        def task():
            client = self.client_getter()
            info = client._get("/object_info/KSampler", timeout=30)
            node = (info or {}).get("KSampler") or {}
            required = (node.get("input") or {}).get("required") or {}
            result = {}
            for key in ("sampler_name", "scheduler"):
                spec = required.get(key) or []
                options = spec[0] if spec and isinstance(spec[0], list) else None
                result[key] = options or FALLBACK_OBJECT_INFO[key]
            return result

        worker = FunctionWorker(task, self)
        worker.result.connect(self._object_info_loaded)
        worker.error.connect(lambda text: self.message.emit(f"讀取取樣器失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _object_info_loaded(self, data):
        self._quality_applying = True
        for key, combo, fallback in (
            ("sampler_name", self.sampler_combo, "euler"),
            ("scheduler", self.scheduler_combo, "normal"),
        ):
            current = combo.currentText() or fallback
            combo.clear()
            combo.addItems(list(data.get(key) or FALLBACK_OBJECT_INFO[key]))
            index = combo.findText(current)
            combo.setCurrentIndex(index if index >= 0 else 0)
        self._quality_applying = False
        self._remember_user_sampling()

    def _size_selected(self, name):
        custom = name == "自訂"
        self.size_spin_widget.setVisible(custom)
        if name in ("2:3", "3:2", "1:1"):
            width, height = self._ratio_size(name)
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
            self.size_hint.setText(f"{width}×{height}")
        elif custom:
            self.size_hint.setText(f"{self.width_spin.value()}×{self.height_spin.value()}")
        else:
            self.size_hint.setText("")
        self._update_original_button()
        self._original_size_requested(name)

    def _original_size_requested(self, name):
        pass

    def _update_original_button(self):
        pass

    def _current_size(self):
        return self.width_spin.value(), self.height_spin.value()

    def _selected_size_name(self):
        button = self.size_group.checkedButton()
        return button.text() if button else self.default_preset

    def _values(self):
        try:
            steps = int(self.steps_slider.value())
        except (TypeError, ValueError):
            steps = 25
        seed_text = self.seed_edit.text().strip()
        if seed_text in ("", "-"):
            seed = -1
        else:
            try:
                seed = int(seed_text)
            except ValueError:
                seed = -1
        width, height = self._current_size()
        negative_text = self.negative.toPlainText().strip()
        if negative_text:
            negative = negative_text
        elif self._negative_cleared:
            negative = ""
        else:
            negative = str(self.settings.get("default_negative") or "")
        values = {
            "ckpt": self.model_combo.currentText(),
            "positive": self.positive.toPlainText(),
            "negative": negative,
            "sampler_name": self.sampler_combo.currentText(),
            "scheduler": self.scheduler_combo.currentText(),
            "steps": steps,
            "cfg": float(self.cfg_slider.value()),
            "seed": seed,
            "width": width,
            "height": height,
        }
        values["loras"] = self._lora_values()
        profile = self._profile()
        if profile.get("clip_skip"):
            values["clip_skip"] = int(profile["clip_skip"])
        self._collect_extra(values)
        return values

    def _store_tab_state(self, values):
        state = dict(values)
        state["negative"] = self.negative.toPlainText()
        state["negative_cleared"] = bool(self._negative_cleared)
        self.settings.set_tab(self.tab_key, state)

    def _collect_extra(self, values):
        pass

    def _output_adult(self, mode):
        return bool(mode)

    def _sidecar_meta(self):
        return {}

    def has_active_task(self):
        return (
            self._worker is not None
            or bool(getattr(self, "_styles_loading", False))
            or bool(self._upscale_workers)
        )

    def interrupt_and_wait(self, timeout_ms=10000):
        worker = self._worker
        if not self.has_active_task():
            return True
        self.interrupt()
        ok = True
        if worker is not None:
            ok = worker.wait(int(timeout_ms))
        for up in list(self._upscale_workers):
            ok = up.wait(int(timeout_ms)) and ok
        return ok

    def _job_title(self):
        return "文生圖" if self.workflow_name == "txt2img" else "圖生圖"

    def _cancel_upscale(self, worker):
        task = getattr(worker, "_comfy_task", None)
        if task is not None:
            self.client_getter().interrupt(task=task)

    def running_jobs(self):
        title = self._job_title()
        jobs = []
        if self._worker is not None:
            jobs.append({"label": f"{title}生成", "cancel": self.interrupt, "worker": self._worker})
        if getattr(self, "_styles_loading", False):
            jobs.append({"label": f"{title}全模型批次（取得模型清單）", "cancel": self.interrupt, "worker": None})
        for worker in list(self._upscale_workers):
            jobs.append(
                {
                    "label": f"{title}放大",
                    "cancel": lambda w=worker: self._cancel_upscale(w),
                    "worker": worker,
                }
            )
        return jobs

    def _all_checkpoints(self):
        client = self.client_getter()
        adult = bool(self.adult_getter())
        if hasattr(client, "list_models"):
            return client.list_models("checkpoints", adult)
        names = client._get("/models/checkpoints")
        exclude = {str(n).lower() for n in (self.settings.get("exclude_models") or [])}
        adult_patterns = []
        if not adult:
            adult_patterns = [str(p).lower() for p in (self.settings.get("adult_models") or [])]
        seen = set()
        result = []
        for name in names or []:
            base = str(name).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            key = base.lower()
            if key in seen or key in exclude:
                continue
            if any(fnmatch.fnmatch(key, pattern) for pattern in adult_patterns):
                continue
            seen.add(key)
            result.append(name)
        return result

    def _style_jobs(self, base, models, seed):
        ratio = self._selected_size_name()
        if ratio not in ("2:3", "3:2", "1:1", "自訂", "沿用原圖"):
            ratio = "2:3"
        jobs = []
        for ckpt in models:
            values = self._apply_model_params(base, ckpt, size_name=ratio)
            values["seed"] = seed
            jobs.append(values)
        return jobs

    def generate_styles(self):
        if not self.supports_styles:
            return
        if self._worker is not None or getattr(self, "_styles_loading", False):
            self.message.emit("正在生成中，請先等待或中斷")
            return
        base = self._values()
        self._prompt_sent = self.positive.toPlainText().strip()
        if base["width"] % 8 or base["height"] % 8:
            self.message.emit("寬高必須是 8 的倍數")
            return
        if not base["positive"].strip():
            self.message.emit("請提供提示詞")
            return
        self._styles_loading = True
        self._interrupted = False
        self._set_busy(True)
        worker = FunctionWorker(self._all_checkpoints, self)
        self._styles_list_worker = worker
        worker.result.connect(lambda models, b=base: self._on_styles_models_loaded(b, models))
        worker.error.connect(self._on_styles_models_failed)
        worker.finished.connect(self._on_styles_list_worker_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_styles_list_worker_finished(self):
        self._styles_list_worker = None

    def _on_styles_models_failed(self, text):
        self._styles_loading = False
        self._set_busy(False)
        self.message.emit(f"讀取模型失敗：{text}")

    def _on_styles_models_loaded(self, base, models):
        self._styles_loading = False
        if self._interrupted:
            self._set_busy(False)
            return
        models = list(models or [])
        if not models:
            self._set_busy(False)
            self.message.emit("ComfyUI 沒有可用的 checkpoint")
            return
        seed = base["seed"]
        if seed in (None, -1):
            seed = random.randint(0, 2**32 - 1)
        jobs = self._style_jobs(base, models, seed)
        self._store_tab_state(base)
        try:
            self.settings.save()
        except OSError:
            pass
        self._style_queue = jobs
        self._style_active = True
        self._style_total = len(jobs)
        self._style_done = 0
        self._remaining = len(jobs)
        self._interrupted = False
        self.results = []
        self.thumbs.clear()
        self.thumbs.setVisible(False)
        self.actions_widget.setVisible(False)
        self._adult_by_path = {}
        self.preview.clear_image()
        self.message.emit(f"全模型批次：{len(jobs)} 個模型，seed {seed}")
        self._start_next()

    def generate(self):
        if self._worker is not None:
            self.message.emit("正在生成中，請先等待或中斷")
            return
        self._style_queue = []
        self._style_active = False
        values = self._values()
        self._prompt_sent = self.positive.toPlainText().strip()
        if values["width"] % 8 or values["height"] % 8:
            self.message.emit("寬、高必須是 8 的倍數")
            return
        if not values["ckpt"]:
            self.message.emit("請先選擇模型")
            return
        if not values["positive"].strip():
            self.message.emit("請輸入正向提示詞")
            return
        family = str(self._profile().get("family") or ("sdxl" if self._is_xl() else "sd15")).lower()
        width, height = values["width"], values["height"]
        if family == "sd15" and max(width, height) > 1024:
            self.message.emit(
                f"此模型建議解析度為 512～1024，目前 {width}×{height} 可能變形"
            )
        elif family == "sdxl" and min(width, height) < 768:
            self.message.emit(
                f"此模型建議解析度為 832×1216 等，目前 {width}×{height} 可能變形"
            )
        self._store_tab_state(values)
        try:
            self.settings.save()
        except OSError:
            pass
        self._remaining = self.count_spin.value()
        self._interrupted = False
        self.results = []
        self.thumbs.clear()
        self.thumbs.setVisible(False)
        self.actions_widget.setVisible(False)
        self._adult_by_path = {}
        self.preview.clear_image()
        self._start_next()

    def _start_next(self):
        if self._style_queue:
            values = self._style_queue.pop(0)
        else:
            values = self._values()
        if values["width"] % 8 or values["height"] % 8:
            self.message.emit("寬高必須是 8 的倍數")
            self._finish_batch()
            return
        adult = bool(self.adult_getter())
        output_adult = bool(self._output_adult(adult))
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        worker = GenerateWorker(
            runner,
            self.workflow_name,
            values,
            adult_mode=output_adult,
            parent=self,
            extra_sidecar=self._sidecar_meta(),
            settings=self.settings,
            translator=self.translator,
        )
        worker.progress.connect(self.progress_signal)
        worker.preview.connect(self.preview.set_image)
        worker.notice.connect(self.message.emit)
        worker.finished_ok.connect(self._run_ok)
        worker.failed.connect(self._run_failed)
        worker.finished.connect(lambda w=worker: self._worker_finished(w))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._current_adult = output_adult
        self._set_busy(True)
        worker.start()

    def _run_ok(self, paths):
        self._last_seed = self._worker.current_seed() if self._worker else None
        if paths:
            self._remember_prompt(getattr(self, "_prompt_sent", ""))
            self.thumbs.setVisible(True)
            self.actions_widget.setVisible(True)
        for path in paths:
            self.results.append(path)
            self._adult_by_path[path] = getattr(self, "_current_adult", False)
            self.thumbs.add_image(path)
        if paths:
            self.preview.set_image(paths[-1])
        if self._style_active and paths:
            self._style_done += 1
            self.message.emit(f"[{self._style_done}/{self._style_total}] 完成：{Path(paths[-1]).name}")
        if (
            not self._style_active
            and getattr(self, "auto_upscale_check", None) is not None
            and self.auto_upscale_check.isChecked()
        ):
            ratio = float(self.auto_upscale_combo.currentData() or 2.0)
            for path in paths:
                self._upscale_path(path, ratio)
        self._remaining -= 1
        if self._remaining > 0 and not self._interrupted:
            self._worker = None
            self._start_next()

    def _run_failed(self, text):
        self._remaining = 1
        self._style_queue.clear()
        self.message.emit(text)

    def _worker_finished(self, worker=None):
        if worker is not None and self._worker is not worker:
            return
        self._worker = None
        self._finish_batch()

    def _finish_batch(self):
        if self._style_active:
            self.message.emit(f"全模型批次完成：{self._style_done}/{self._style_total} 張")
        self._style_active = False
        self._style_queue = []
        self._set_busy(False)

    def _set_busy(self, busy):
        self.generate_button.setEnabled(not busy)
        if hasattr(self, "styles_button"):
            self.styles_button.setEnabled(not busy)
        self.interrupt_button.setEnabled(busy)
        self.busy_changed.emit(busy)

    def interrupt(self):
        if self._worker is None and not getattr(self, "_styles_loading", False) and not self._upscale_workers:
            return
        self._interrupted = True
        self._remaining = 0
        self._style_queue = []
        self.message.emit("正在中斷…")
        for worker in list(self._upscale_workers):
            self._cancel_upscale(worker)
        if self._worker is not None:
            self._worker.request_interrupt()
        elif getattr(self, "_styles_loading", False):
            self._styles_loading = False
            self._set_busy(False)

    def _show_path(self, path):
        self.preview.set_image(path)
        self.actions_widget.setVisible(True)
        adult = self._adult_by_path.get(path)
        if adult is None:
            adult = self._sidecar_adult(path)
            self._adult_by_path[path] = adult
        self.to_face_button.setVisible(not adult)
        self._on_path_shown(path)

    @staticmethod
    def _sidecar_adult(path):
        sidecar = Path(path).with_suffix(".json")
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return bool(data.get("adult"))

    def _current_path(self):
        item = self.thumbs.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _upscale_current(self, ratio):
        path = self._current_path()
        if not path:
            self.message.emit("請先選一張結果")
            return
        self._upscale_path(path, ratio)

    def _upscale_path(self, path, ratio):
        source = path
        adult = bool(self._adult_by_path.get(path, self._output_adult(bool(self.adult_getter()))))
        runner = WorkflowRunner(self.client_getter(), self.workflows_dir)
        comfy_task = runner.client.new_task() if hasattr(runner.client, "new_task") else None

        def task():
            outputs = runner.run(
                "upscale",
                {"image": source, "scale_by": float(ratio) / 4.0},
                adult_mode=False,
                task=comfy_task,
            )
            return outputs[0] if outputs else ""

        worker = FunctionWorker(task, self)
        worker._comfy_task = comfy_task
        worker.result.connect(
            lambda out, src=source, r=ratio, ad=adult: self._upscale_done(out, src, r, ad)
        )
        worker.error.connect(lambda text: self.message.emit(f"放大失敗：{text}"))
        worker.finished.connect(lambda w=worker: self._upscale_workers.discard(w))
        worker.finished.connect(worker.deleteLater)
        self._upscale_workers.add(worker)
        self.message.emit(f"放大 {ratio:g} 倍中…")
        worker.start()

    def _upscale_done(self, path, source, ratio, adult):
        if not path:
            self.message.emit("放大失敗：沒有輸出")
            return
        write_sidecar(
            path,
            {
                "workflow": "upscale",
                "adult": adult,
                "params": {"image": source, "scale_by": float(ratio) / 4.0, "ratio": ratio},
                "images": [str(path)],
            },
        )
        self.results.append(path)
        self._adult_by_path[path] = adult
        self.thumbs.setVisible(True)
        self.actions_widget.setVisible(True)
        self.thumbs.add_image(path)
        self.preview.set_image(path)
        self.message.emit(f"已放大 {ratio:g} 倍：{Path(path).name}")

    def _open_folder(self):
        path = self._current_path()
        folder = Path(path).parent if path else Path(str(self.settings.get("output_dir", ".")))
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _send_img2img(self):
        path = self._current_path()
        if path:
            self.send_to_img2img.emit(path)

    def _send_face(self):
        path = self._current_path()
        if not path:
            return
        if self._sidecar_adult(path):
            self.message.emit("成人模式產生的圖片不能送到換臉")
            return
        self.send_to_face.emit(path)

    def _send_caption(self):
        path = self._current_path()
        if path:
            self.send_to_caption.emit(path)

    def _restore_state(self):
        saved = self.settings.get_tab(self.tab_key)
        if not saved:
            default = self._default_state()
            self._apply_state(default)
            return
        self._apply_state(saved)

    def _default_state(self):
        return {
            "steps": 25,
            "cfg": 7,
            "seed": -1,
            "count": 1,
            "sampler_name": "dpmpp_2m",
            "scheduler": "karras",
            "width": 512,
            "height": 768,
            "size": self.default_preset,
        }

    def _apply_state(self, state):
        self._clear_lora_rows()
        for lora in state.get("loras") or []:
            if isinstance(lora, dict):
                self._add_lora_row(lora)
        self.positive.setPlainText(str(state.get("positive", "")))
        self.negative.setPlainText(str(state.get("negative", "")))
        self._negative_cleared = bool(state.get("negative_cleared")) and not self.negative.toPlainText().strip()
        self._update_negative_label()
        self.steps_slider.set_value(state.get("steps", 25))
        self.cfg_slider.set_value(state.get("cfg", 7))
        self.seed_edit.setText(str(state.get("seed", -1)))
        self.count_spin.setValue(int(state.get("count", 1) or 1))
        self._apply_custom_state(state)
        width = int(state.get("width", 512) or 512)
        height = int(state.get("height", 768) or 768)
        size = str(state.get("size") or "")
        legacy = {
            "512×768": "2:3",
            "832×1216": "2:3",
            "768×512": "3:2",
            "512×512": "1:1",
            "768×768": "1:1",
        }
        name = legacy.get(size, size)
        if name not in self._size_buttons:
            if (width, height) in ((512, 768), (832, 1216)):
                name = "2:3"
            elif (width, height) in ((768, 512), (1216, 832)):
                name = "3:2"
            elif width == height:
                name = "1:1"
            else:
                name = "自訂"
        button = self._size_buttons.get(name) or self._size_buttons["自訂"]
        button.setChecked(True)
        self._restored_size = (width, height)
        self._size_selected(name)
        self.width_spin.setValue(width)
        self.height_spin.setValue(height)
        if name != "沿用原圖":
            self.size_hint.setText(f"{width}×{height}")
        model = str(state.get("ckpt") or "")
        if model:
            self._pending_model = model

    def _apply_custom_state(self, state):
        sampler = str(state.get("sampler_name") or "dpmpp_2m")
        scheduler = str(state.get("scheduler") or "karras")
        if self.sampler_combo.findText(sampler) < 0:
            self.sampler_combo.addItem(sampler)
        self.sampler_combo.setCurrentText(sampler)
        if self.scheduler_combo.findText(scheduler) < 0:
            self.scheduler_combo.addItem(scheduler)
        self.scheduler_combo.setCurrentText(scheduler)

    def _apply_pending_model(self):
        model = getattr(self, "_pending_model", None)
        if not model:
            return
        index = self.model_combo.findText(model)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)

    def save_state(self):
        values = self._values()
        values["size"] = self._selected_size_name()
        values["count"] = self.count_spin.value()
        self._store_tab_state(values)
        try:
            self.settings.save()
        except OSError:
            pass
