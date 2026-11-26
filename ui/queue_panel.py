from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.workers import FunctionWorker


def prompt_summary(prompt):
    if not isinstance(prompt, dict):
        return ""
    texts = []
    for node in prompt.values():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") == "CLIPTextEncode":
            text = str((node.get("inputs") or {}).get("text") or "").strip()
            if text:
                texts.append(text)
    summary = texts[0] if texts else ""
    return summary if len(summary) <= 60 else summary[:57] + "…"


class QueuePanel(QWidget):
    message = Signal(str)

    def __init__(self, client_getter, parent=None):
        super().__init__(parent)
        self.client_getter = client_getter
        self._worker = None
        self._rows = []
        self.card_buttons = []
        self._build()
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start()
        self.refresh()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        header = QHBoxLayout()
        header.addWidget(QLabel("執行中／等待中的任務（本程式送出的才能刪）"))
        header.addStretch(1)
        self.clear_button = QPushButton("清空本程式的等待")
        self.clear_button.clicked.connect(self._clear_ours)
        header.addWidget(self.clear_button)
        layout.addLayout(header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.cards_host = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(6)
        self.cards_layout.addStretch(1)
        scroll.setWidget(self.cards_host)
        layout.addWidget(scroll, 1)
        self.status = QLabel("")
        layout.addWidget(self.status)

    def _make_card(self, state, item, pending):
        prompt_id = item[1]
        prompt = item[2] if len(item) > 2 else {}
        is_ours = self._is_ours(item)
        card = QFrame()
        card.setFrameShape(QFrame.StyledPanel)
        card.setStyleSheet(
            "QFrame { background-color: rgba(128,128,128,0.10); border-radius: 8px; }"
        )
        row = QHBoxLayout(card)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(8)
        state_label = QLabel(state)
        state_label.setMinimumWidth(42)
        state_label.setStyleSheet("font-weight: bold;")
        source = QLabel("本程式" if is_ours else "其他")
        source.setMinimumWidth(44)
        summary = QLabel(prompt_summary(prompt) or "（無提示詞）")
        summary.setWordWrap(False)
        button = QPushButton("刪除")
        button.setEnabled(bool(is_ours and pending))
        button.clicked.connect(lambda _checked=False, pid=prompt_id: self._delete_one(pid))
        row.addWidget(state_label)
        row.addWidget(source)
        row.addWidget(summary, 1)
        row.addWidget(button)
        self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)
        self.card_buttons.append(button)
        return is_ours

    def refresh(self):
        if self._worker is not None:
            return
        client = self.client_getter()
        worker = FunctionWorker(lambda: (client.get_queue(), client.client_id), self)
        worker.result.connect(self._loaded)
        worker.error.connect(self._load_failed)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _load_failed(self, text):
        self._worker = None
        self.status.setText(f"無法讀取佇列：{text}")

    def _loaded(self, payload):
        self._worker = None
        queue, _client_id = payload
        rows = []
        for item in queue.get("queue_running") or []:
            rows.append(("執行中", item, False))
        for item in queue.get("queue_pending") or []:
            rows.append(("等待", item, True))
        self._rows = rows
        while self.cards_layout.count() > 1:
            wrapper = self.cards_layout.takeAt(0)
            widget = wrapper.widget()
            if widget is not None:
                widget.deleteLater()
        self.card_buttons = []
        ours = 0
        for state, item, pending in rows:
            if self._make_card(state, item, pending):
                ours += 1
        self.status.setText(f"共 {len(rows)} 筆，本程式 {ours} 筆")

    def _delete_one(self, prompt_id):
        client = self.client_getter()

        def task():
            return client.delete_queued([prompt_id])

        worker = FunctionWorker(task, self)
        worker.result.connect(lambda _r: (self.message.emit("已刪除佇列中的任務"), self.refresh()))
        worker.error.connect(lambda text: self.message.emit(f"刪除失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _clear_ours(self):
        ids = [item[1] for _state, item, pending in self._rows if pending and self._is_ours(item)]
        if not ids:
            self.message.emit("沒有本程式等待中的任務")
            return
        client = self.client_getter()

        def task():
            return client.delete_queued(ids)

        worker = FunctionWorker(task, self)
        worker.result.connect(
            lambda _r: (self.message.emit(f"已刪除 {len(ids)} 筆等待任務"), self.refresh())
        )
        worker.error.connect(lambda text: self.message.emit(f"清空失敗：{text}"))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _is_ours(self, item):
        client = self.client_getter()
        extra = item[3] if len(item) > 3 else {}
        if not isinstance(extra, dict):
            return False
        cid = extra.get("client_id")
        if hasattr(client, "is_our_client"):
            return client.is_our_client(cid)
        return cid == getattr(client, "client_id", None)


