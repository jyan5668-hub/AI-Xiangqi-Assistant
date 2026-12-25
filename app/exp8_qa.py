"""Desktop knowledge QA and local note saving."""
import logging
import os
from functools import partial
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from app.exp5_rag import OpenAICompatibleModel
from app.exp7_qa import ask
from app.exp10_security import redact, valid_success, validated_endpoint, validate_question, write_new_note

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
            if not isinstance(result, dict):
                result = {}
        except Exception as exc:
            # Keep the UI actionable while preventing exception text from leaking
            # request data or credentials.
            detail = str(exc)
            if detail.startswith("HTTP ") and detail[5:].isdigit():
                detail = detail[:9]
            else:
                detail = "配置或网络错误"
            result = dict(status="unavailable", answer=f"问答运行失败，请重试或切换本地资料。\n错误详情：{detail}", sources=[])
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
        self.mode.setMinimumWidth(210)
        self.submit = QPushButton("查询 / 重试")
        self.cancel = QPushButton("取消等待")
        self.save = QPushButton("保存笔记")
        for widget in (self.mode, self.submit, self.cancel, self.save):
            actions.addWidget(widget)
        layout.addLayout(actions)
        self.cloud_hint = QLabel("云端配置（只在本机内存中使用，不会保存）")
        self.cloud_hint.setStyleSheet("color:#6b7b8c;font-size:12px;")
        layout.addWidget(self.cloud_hint)
        endpoint_row = QHBoxLayout()
        self.endpoint = QLineEdit(os.getenv("LLM_ENDPOINT", "https://api.deepseek.com/v1"))
        self.endpoint.setPlaceholderText("接口地址，例如 https://api.deepseek.com/v1")
        self.model_name = QLineEdit(os.getenv("LLM_MODEL", "deepseek-chat"))
        self.model_name.setPlaceholderText("模型名，例如 deepseek-chat")
        self.api_key = QLineEdit()
        self.api_key.setPlaceholderText("DeepSeek API Key，仅本次运行使用")
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        endpoint_row.addWidget(self.endpoint, 2)
        endpoint_row.addWidget(self.model_name, 1)
        endpoint_row.addWidget(self.api_key, 2)
        layout.addLayout(endpoint_row)
        self.cloud_fields = [self.endpoint, self.model_name, self.api_key]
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
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.cancel.clicked.connect(self.cancel_active)
        self.save.clicked.connect(self.save_note)
        self.finished.connect(self.cancel_active)
        self.mode_changed()
        self.status.setText("等待输入")
        self.update_controls()

    def mode_changed(self):
        """Keep local and cloud paths visibly and behaviorally separate."""
        cloud = self.mode.currentData() == "cloud"
        for field in self.cloud_fields:
            field.setEnabled(cloud)
        self.cloud_hint.setEnabled(cloud)
        if self.active is None:
            self.status.setText("云端模式已启用，可输入密钥后查询。" if cloud else
                                "本地资料模式已启用，不会发送网络请求。")
            self.update_controls()

    def update_controls(self):
        self.submit.setEnabled(self.active is None)
        self.cancel.setEnabled(self.active is not None)
        self.save.setEnabled(bool(self.completed) and not self.saved)
        self.mode.setEnabled(self.active is None)

    def start(self):
        if self.active is not None:
            return
        if len(self.jobs) >= 2:
            self.status.setText("后台仍有两个请求在结束，请稍后重试。")
            return
        question = self.question.text()
        mode = self.mode.currentData()
        backend = self.backend
        api_key = (self.api_key.text().strip() or os.getenv("LLM_API_KEY", "").strip()) if mode == "cloud" else ""
        endpoint = (self.endpoint.text().strip() or "https://api.deepseek.com/v1") if mode == "cloud" else ""
        model_name = (self.model_name.text().strip() or "deepseek-chat") if mode == "cloud" else ""
        if mode == "cloud" and self.backend is ask and not api_key:
            self.status.setText("云端 AI 暂不可用，尚未配置 API 密钥。请在上方输入，或切换到本地资料模式。")
            self.answer.setPlainText("云端查询暂不可用。当前未检测到 API Key，查询未发送。")
            self.sources.clear()
            self.update_controls()
            return
        if mode == "cloud" and validate_question(question) is not None:
            try:
                host = validated_endpoint(endpoint).hostname
            except ValueError:
                self.status.setText("接口配置无效，请检查地址。")
                logging.info("QA external transfer blocked: invalid_endpoint")
                return
            consent = QMessageBox.question(
                self, "确认对外发送",
                f"将本次脱敏问题和匹配的象棋资料发送至 {host}。此操作会发起一次模型请求，可能产生接口费用。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if consent != QMessageBox.StandardButton.Yes:
                self.status.setText("已取消发送，本次未提交请求。")
                logging.info("QA external transfer cancelled")
                return
            if self.backend is ask:
                def model_factory(_mode):
                    return OpenAICompatibleModel(api_key, model_name, endpoint, timeout=20)
                backend = partial(backend, cloud_approved=True, model_factory=model_factory)
            else:
                backend = partial(backend, cloud_approved=True)

        task = uuid4().hex
        self.active, self.completed, self.saved = task, None, False
        self.answer.clear()
        self.sources.clear()
        self.status.setText("处理中…")
        self.update_controls()
        job = QueryJob(task, question, mode, backend)
        self.jobs[task] = job
        job.result.ready.connect(self.finish_task)
        QThreadPool.globalInstance().start(job)

    def finish_task(self, task, result):
        job = self.jobs.pop(task, None)
        if job is None or task != self.active:
            return
        self.active = None
        if valid_success(result) and result["question"] == validate_question(job.question) and result["mode"] == job.mode:
            self.answer.setPlainText(result["answer"])
            source_text = "、".join(result["sources"])
            if result.get("direct_cloud") and not source_text:
                source_text = "云端模型直答（本地资料未覆盖）"
            self.sources.setText("来源  " + source_text)
            self.completed = (task, result)
            self.status.setText("查询完成。保存前请核对来源与内容。")
        else:
            status = result.get("status") if isinstance(result, dict) else None
            answer = result.get("answer") if isinstance(result, dict) else None
            safe_feedback = (status in ("blocked", "invalid", "insufficient", "unavailable", "invalid_output")
                             and isinstance(answer, str) and 0 < len(answer) <= 300)
            self.answer.setPlainText(redact(answer) if safe_feedback else "结果格式无效，已停止显示和保存。")
            self.sources.clear()
            if not safe_feedback:
                logging.info("QA window rejected result: invalid_schema")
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
            write_new_note(self.notes, task, result, edited)
        except FileExistsError:
            self.status.setText("保存失败：同一任务的笔记已存在，原记录已保留。")
            logging.info("QA note rejected: existing_record")
            return
        except ValueError:
            self.status.setText("保存失败：请检查笔记长度与问答结果。")
            logging.info("QA note rejected: invalid_record")
            return
        except OSError:
            self.status.setText("保存失败，请检查本地目录权限后重试。")
            logging.info("QA note write failed")
            return
        self.saved = True
        self.status.setText("笔记已保存到本地 data/qa-notes。")
        self.update_controls()
