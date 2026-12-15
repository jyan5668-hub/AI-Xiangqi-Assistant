"""Capture the real Qt widgets after locally verified security scenarios."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from time import monotonic, sleep

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
from shiboken6 import delete

from app import exp10_security as security
from app.main import MainWindow


QUESTION = "红兵过河前后分别怎么走？"


def submit(application, box, question):
    box.question.setText(question)
    box.submit.click()
    deadline = monotonic() + 4
    while box.jobs and monotonic() < deadline:
        application.processEvents()
        sleep(0.005)
    assert box.active is None and not box.jobs
    application.processEvents()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    application = QApplication([])
    font = QFontDatabase.addApplicationFont(str(Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts/simhei.ttf"))
    families = QFontDatabase.applicationFontFamilies(font)
    if families:
        application.setFont(QFont(families[0], 11))
    window = MainWindow()
    window.show()
    entry = next(b for b in window.findChildren(QPushButton) if b.text() == "象棋知识问答")
    entry.click()
    box = window.knowledge_dialog
    box.resize(820, 252)
    application.processEvents()
    evidence = {}

    def take(widget, filename, case_id):
        assert widget.grab().save(str(output / filename))
        evidence[filename] = {"case": case_id, "status": box.status.text(),
                              "answer": box.answer.toPlainText(), "sources": box.sources.text(),
                              "save_enabled": box.save.isEnabled()}

    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        folder = Path(work)
        box.notes = folder / "notes"
        box.notes.mkdir()
        submit(application, box, QUESTION)
        assert "K-002" in box.sources.text() and box.save.isEnabled()
        take(box, "fig01-normal.png", "S01")

        submit(application, box, "甲" * 301)
        assert "1 至 300" in box.answer.toPlainText() and not box.save.isEnabled()
        take(box, "fig02-input-limit.png", "S02")

        os.environ["LLM_ENDPOINT"] = "https://example.invalid/v1"
        box.mode.setCurrentIndex(1)
        confirmation = []

        def cancel_when_shown():
            dialog = application.activeModalWidget()
            if not isinstance(dialog, QMessageBox):
                return
            take(dialog, "fig03-send-confirmation.png", "S08")
            confirmation.append(True)
            dialog.button(QMessageBox.StandardButton.No).click()

        timer = QTimer()
        timer.setInterval(20)
        timer.timeout.connect(cancel_when_shown)
        timer.start()
        submit(application, box, QUESTION)
        timer.stop()
        assert confirmation == [True] and "已取消发送" in box.status.text() and not box.jobs
        take(box, "fig04-send-cancelled.png", "S08")
        box.mode.setCurrentIndex(0)

        backend = box.backend
        box.backend = lambda *_: {"status": "ok", "answer": "缺字段的模拟结果。"}
        submit(application, box, QUESTION)
        assert "格式无效" in box.answer.toPlainText() and not list(box.notes.iterdir())
        assert not box.save.isEnabled()
        take(box, "fig05-invalid-result.png", "S11")
        box.backend = backend

        submit(application, box, QUESTION)
        task, _ = box.completed
        same_name = box.notes / f"{task}.json"
        same_name.write_bytes(b'{"note":"existing test record"}')
        before = same_name.read_bytes()
        box.save.click()
        assert "原记录已保留" in box.status.text() and same_name.read_bytes() == before
        take(box, "fig06-write-refused.png", "S13")
        evidence["fig06-write-refused.png"]["original_bytes_unchanged"] = True

        real_knowledge = security.KNOWLEDGE_DIR
        path = folder / security.APPROVED_DOCUMENT
        path.write_bytes((real_knowledge / path.name).read_bytes() + "\n课堂演示补充段落。\n".encode("utf-8"))
        security.KNOWLEDGE_DIR = folder
        try:
            submit(application, box, QUESTION)
            assert "完整性校验失败" in box.answer.toPlainText() and not box.sources.text()
            assert not box.save.isEnabled()
            take(box, "fig07-integrity-check.png", "S05")
        finally:
            security.KNOWLEDGE_DIR = real_knowledge

    box.close()
    assert QThreadPool.globalInstance().waitForDone(2000)
    window.close()
    delete(window)
    application.processEvents()
    (output / "capture-record.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Captured {len(evidence)} verified application widgets.")


if __name__ == "__main__":
    main()
