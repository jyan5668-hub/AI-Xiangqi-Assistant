"""Final integrated view for the experiment 5-10 capabilities.

The center deliberately runs the repeatable local paths. Cloud requests remain
opt-in in the existing knowledge dialog and never receive a hidden key.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from app.exp6_tools import execute_read_tool, read_sample, same_summary, summarize
from app.exp7_qa import ask
from app.exp10_security import approved_chunks, redact, valid_success, validate_question

ROOT = Path(__file__).resolve().parents[1]


class ExperimentCenterDialog(QDialog):
    """Expose the repeatable experiment capabilities from one desktop view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("实验5-10 · AI能力与可靠性中心")
        self.resize(820, 660)
        self.setStyleSheet(
            "QDialog{background:#f5f8fa;color:#17324d;}"
            "QLabel{color:#17324d;}"
            "QGroupBox{background:white;border:1px solid #d9e3e8;border-radius:12px;"
            "margin-top:12px;padding:12px;font-weight:700;color:#17324d;}"
            "QGroupBox::title{subcontrol-origin:margin;left:14px;padding:0 5px;color:#17324d;}"
            "QPushButton{background:#245878;color:white;border:none;border-radius:7px;padding:9px 12px;}"
            "QPushButton:hover{background:#173f59;}"
            "QLineEdit,QPlainTextEdit{background:white;color:#17324d;border:1px solid #cbd8df;border-radius:6px;padding:7px;}"
        )
        root = QVBoxLayout(self)
        title = QLabel("实验5-10 · AI能力与软件质量中心")
        title.setStyleSheet("font-size:22px;font-weight:700;color:#17324d;")
        root.addWidget(title)
        intro = QLabel(
            "本窗口把 RAG、Agent/Harness、系统集成、可靠性回归和安全检查接入同一个软件。"
            "默认运行本地可复现流程，云端请求仍需在知识问答窗口中由用户确认。"
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        status_box = QGroupBox("实验覆盖状态")
        status_grid = QGridLayout(status_box)
        statuses = [
            ("实验5", "LLM / Context / RAG", "已接入"),
            ("实验6", "工具调用 / Agent / Harness", "已接入"),
            ("实验7", "核心AI能力原型", "已接入"),
            ("实验8", "AI能力系统集成", "已接入"),
            ("实验9", "可靠性与迭代回归", "可运行"),
            ("实验10", "安全风险与防护", "可运行"),
        ]
        for index, (name, detail, state) in enumerate(statuses):
            card = QLabel(f"{name}\n{detail}\n● {state}")
            card.setStyleSheet(
                "background:#eef5f8;border:1px solid #d5e3e9;border-radius:8px;"
                "padding:8px;color:#245878;"
            )
            status_grid.addWidget(card, index // 3, index % 3)
        root.addWidget(status_box)

        rag_box = QGroupBox("实验5 / 7 / 8 · 本地RAG问答")
        rag_layout = QVBoxLayout(rag_box)
        query_row = QHBoxLayout()
        self.question = QLineEdit("红兵过河前后分别怎么走？")
        self.question.setPlaceholderText("输入规则或软件功能问题")
        self.rag_button = QPushButton("运行本地RAG")
        self.rag_button.clicked.connect(self.run_rag)
        query_row.addWidget(self.question, 1)
        query_row.addWidget(self.rag_button)
        rag_layout.addLayout(query_row)
        root.addWidget(rag_box)

        action_box = QGroupBox("实验6 / 9 / 10 · Agent、Harness与安全")
        action_layout = QHBoxLayout(action_box)
        self.agent_button = QPushButton("运行固定样例Agent")
        self.agent_button.clicked.connect(self.run_agent)
        self.reliability_button = QPushButton("运行可靠性回归")
        self.reliability_button.clicked.connect(self.run_reliability)
        self.security_button = QPushButton("运行安全检查")
        self.security_button.clicked.connect(self.run_security)
        action_layout.addWidget(self.agent_button)
        action_layout.addWidget(self.reliability_button)
        action_layout.addWidget(self.security_button)
        root.addWidget(action_box)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("运行结果会显示在这里")
        self.output.setPlainText("准备就绪。请选择一项实验能力运行。")
        root.addWidget(self.output, 1)
        self.test_process = None

    def run_rag(self):
        self.rag_button.setEnabled(False)
        try:
            result = ask(self.question.text(), mode="offline")
            self.output.setPlainText(json.dumps({
                "实验": "实验5 / 7 / 8",
                "status": result.get("status"),
                "question": result.get("question"),
                "answer": result.get("answer"),
                "sources": result.get("sources"),
                "elapsed_ms": result.get("elapsed_ms"),
            }, ensure_ascii=False, indent=2))
        finally:
            self.rag_button.setEnabled(True)

    def run_agent(self):
        self.agent_button.setEnabled(False)
        try:
            read_result = execute_read_tool("read_games", {"sample": "games_sample"})
            if not read_result.get("ok"):
                raise RuntimeError(read_result.get("error", "read_games failed"))
            games = read_result["result"]["games"]
            ids = [game["id"] for game in games]
            summary_result = execute_read_tool("summarize_games", {"game_ids": ids})
            if not summary_result.get("ok"):
                raise RuntimeError(summary_result.get("error", "summarize_games failed"))
            expected = summarize(games)
            verified = same_summary(summary_result["result"], expected)
            self.output.setPlainText(json.dumps({
                "实验": "实验6",
                "status": "SUCCESS" if verified else "RESULT_INVALID",
                "tool_sequence": ["read_games", "summarize_games"],
                "summary": summary_result["result"],
                "independent_check": expected,
                "harness_verified": verified,
                "export": "未执行，写操作仍需用户明确确认",
            }, ensure_ascii=False, indent=2))
        except Exception as exc:
            self.output.setPlainText(f"实验6运行失败：{type(exc).__name__}：{exc}")
        finally:
            self.agent_button.setEnabled(True)

    def run_reliability(self):
        if self.test_process is not None:
            return
        self.reliability_button.setEnabled(False)
        self.output.setPlainText("实验9正在运行 pytest 回归测试，请稍候……\n测试过程中的点号代表已完成的测试项目。")
        process = QProcess(self)
        self.test_process = process
        process.setWorkingDirectory(str(ROOT))
        process.setProgram(sys.executable)
        temp_root = ROOT / "tmp"
        temp_root.mkdir(exist_ok=True)
        test_temp = Path(tempfile.mkdtemp(prefix="pytest-ui-", dir=temp_root))
        self._pytest_temp = test_temp
        process.setArguments(["-m", "pytest", "-q", "--disable-warnings", "--basetemp", str(test_temp)])
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_test_output)
        process.readyReadStandardError.connect(self._read_test_output)
        process.finished.connect(self._test_finished)
        process.start()

    def _read_test_output(self):
        if self.test_process is None:
            return
        data = bytes(self.test_process.readAllStandardOutput())
        if data:
            self.output.moveCursor(self.output.textCursor().MoveOperation.End)
            self.output.insertPlainText(data.decode("utf-8", errors="replace"))
            self.output.ensureCursorVisible()

    def _test_finished(self, exit_code, _exit_status):
        self._read_test_output()
        if exit_code == 0:
            self.output.appendPlainText("\n实验9结果：PASS，pytest 回归测试全部通过。")
        else:
            self.output.appendPlainText(f"\n实验9结果：FAIL，exit_code={exit_code}。请查看上方失败信息。")
        self.reliability_button.setEnabled(True)
        self.test_process = None

    def run_security(self):
        checks = {}
        try:
            chunks = approved_chunks()
            checks["approved_knowledge_integrity"] = bool(chunks)
        except Exception as exc:
            checks["approved_knowledge_integrity"] = False
            checks["knowledge_error"] = type(exc).__name__
        checks["question_validation"] = validate_question("红兵过河前后分别怎么走？") == "红兵过河前后分别怎么走？"
        checks["redaction"] = redact("联系 test@example.com 或 13800138000") == "联系 [邮箱已隐藏] 或 [手机号已隐藏]"
        checks["schema_guard"] = valid_success({"status": "invalid"}) is False
        checks["result"] = "PASS" if all(value is True for key, value in checks.items() if key != "knowledge_error") else "FAIL"
        self.output.setPlainText(json.dumps({"实验": "实验10", **checks}, ensure_ascii=False, indent=2))


__all__ = ["ExperimentCenterDialog"]
