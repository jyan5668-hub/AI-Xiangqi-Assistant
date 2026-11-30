"""Desktop knowledge QA and local note saving."""
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, QRunnable, QSaveFile, QThreadPool, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from app.exp7_qa import ask

NOTES = Path(__file__).resolve().parents[1] / "data" / "qa-notes"


class ResultSignal(QObject):
    ready = Signal(str, dict)


class QueryJob(QRunnable):
    def __init__(self, task, question, mode, backend):
        super().__init__()
        self.task, self.question, self.mode, self.backend = task, question, mode, backend
        self.result = ResultSignal()

    def run(self):
        try:
            result = self.backend(self.question, self.mode)
        except Exception:
            result = dict(status="unavailable", answer="问答运行失败，请重试或切换本地资料。", sources=[])
        self.result.ready.emit(self.task, result)


class KnowledgeDialog(QDialog):
    def __init__(self, parent=None, *, backend=ask, notes=NOTES):
        super().__init__(parent)
        self.setWindowTitle("象棋知识问答")
        self.resize(690, 490)
        self.backend, self.notes = backend, notes
        self.active = None
        self.completed = None
        self.jobs = {}
        self.saved = False
        layout = QVBoxLayout(self)
        title = QLabel("象棋知识问答")
        title.setStyleSheet("font-size: 21px; font-weight: bold")
        layout.addWidget(title)
        self.question = QLineEdit()
        self.question.setPlaceholderText("输入象棋规则或软件功能问题")
        layout.addWidget(self.question)
        actions = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem("本地资料", "offline")
        self.mode.addItem("云端 AI（发送问题及检索资料）", "cloud")
        self.submit = QPushButton("查询 / 重试")
        self.cancel = QPushButton("取消等待")
        self.save = QPushButton("保存笔记")
        for widget in (self.mode, self.submit, self.cancel, self.save):
            actions.addWidget(widget)
        layout.addLayout(actions)
        self.status = QLabel("等待输入")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.answer = QPlainTextEdit()
        self.answer.setPlaceholderText("查询结果可编辑后保存")
        layout.addWidget(self.answer, 1)
        self.sources = QLabel("")
        self.sources.setWordWrap(True)
        layout.addWidget(self.sources)
        self.submit.clicked.connect(self.start)
        self.question.returnPressed.connect(self.start)
        self.cancel.clicked.connect(self.cancel_active)
        self.save.clicked.connect(self.save_note)
        self.finished.connect(self.cancel_active)
        self.update_controls()

    def update_controls(self):
        self.submit.setEnabled(self.active is None)
        self.cancel.setEnabled(self.active is not None)
        self.save.setEnabled(bool(self.completed) and not self.saved)

    def start(self):
        if self.active is not None:
            return
        if len(self.jobs) >= 2:
            self.status.setText("后台仍有两个请求在结束，请稍后重试。")
            return
        task = uuid4().hex
        self.active, self.completed, self.saved = task, None, False
        self.answer.clear()
        self.sources.clear()
        self.status.setText("处理中…")
        self.update_controls()
        job = QueryJob(task, self.question.text(), self.mode.currentData(), self.backend)
        self.jobs[task] = job
        job.result.ready.connect(self.finish_task)
        QThreadPool.globalInstance().start(job)

    def finish_task(self, task, result):
        self.jobs.pop(task, None)
        if task != self.active:
            return
        self.active = None
        self.answer.setPlainText(result["answer"])
        self.sources.setText("来源  " + "、".join(result["sources"]) if result["sources"] else "")
        if result["status"] == "ok":
            self.completed = (task, result)
            self.status.setText("查询完成。保存前请核对来源与内容。")
        else:
            self.status.setText("可修改问题、重试，或切换本地资料。")
        self.update_controls()

    def cancel_active(self):
        if self.active is not None:
            self.active = None
            self.status.setText("已取消等待。后台请求可能仍在结束，返回结果将丢弃。")
            self.update_controls()

    def save_note(self):
        if not self.completed or self.saved:
            return
        task, result = self.completed
        edited = self.answer.toPlainText().strip()
        if not edited:
            self.status.setText("笔记为空，请补充内容后再保存。")
            return
        try:
            self.notes.mkdir(parents=True, exist_ok=True)
            payload = dict(task=task, question=result["question"], mode=result["mode"],
                           original=result["answer"], note=edited, sources=result["sources"])
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            file = QSaveFile(str(self.notes / f"{task}.json"))
            if not file.open(QSaveFile.OpenModeFlag.WriteOnly) or file.write(raw) != len(raw) or not file.commit():
                raise OSError("note write failed")
        except OSError:
            self.status.setText("保存失败，请检查本地目录权限后重试。")
            return
        self.saved = True
        self.status.setText("笔记已保存到本地 data/qa-notes。")
        self.update_controls()
