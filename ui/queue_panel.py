from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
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
        self._build()
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        header = QHBoxLayout()
        header.addWidget(QLabel("執行中／等待中的任務（本程式送出的才能刪）"))
        header.addStretch(1)
        self.clear_button = QPushButton("清空本程式的等待")
        self.clear_button.clicked.connect(self._clear_ours)
        header.addWidget(self.clear_button)
        layout.addLayout(header)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["狀態", "提示詞", ""])
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setColumnWidth(0, 70)
        self.table.setColumnWidth(1, 320)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        layout.addWidget(self.table, 1)
        self.status = QLabel("")
        layout.addWidget(self.status)

    def refresh(self):
        if self._worker is not None:
            return
        client = self.client_getter()
        worker = FunctionWorker(lambda: (client.get_queue(), client.client_id), self)
        worker.result.connect(self._loaded)
        worker.error.connect(lambda _text: None)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _loaded(self, payload):
        self._worker = None
        queue, client_id = payload
        rows = []
        for item in queue.get("queue_running") or []:
            rows.append(("執行中", item, False))
        for item in queue.get("queue_pending") or []:
            rows.append(("等待", item, True))
        self._rows = rows
        ours = 0
        self.table.setRowCount(len(rows))
        for index, (state, item, pending) in enumerate(rows):
            prompt_id = item[1]
            prompt = item[2] if len(item) > 2 else {}
            extra = item[3] if len(item) > 3 else {}
            is_ours = isinstance(extra, dict) and extra.get("client_id") == client_id
            if is_ours:
                ours += 1
            self.table.setItem(index, 0, QTableWidgetItem(state))
            self.table.setItem(index, 1, QTableWidgetItem(prompt_summary(prompt)))
            button = QPushButton("刪除")
            button.setEnabled(bool(is_ours and pending))
            button.clicked.connect(lambda _checked=False, pid=prompt_id: self._delete_one(pid))
            self.table.setCellWidget(index, 2, button)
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
        return isinstance(extra, dict) and extra.get("client_id") == client.client_id
