import json
import os
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QMessageBox
from shiboken6 import delete

from app.exp8_qa import KnowledgeDialog
from app.main import MainWindow


@pytest.fixture
def dialog(tmp_path, qt_app):
    window = KnowledgeDialog(notes=tmp_path)
    yield window
    window.close()
    assert wait_for(lambda: not window.jobs)
    assert QThreadPool.globalInstance().waitForDone(2000)
    # Destroy the window on the Qt thread while the session application is alive.
    delete(window)


@pytest.fixture(scope="session")
def qt_app():
    return QApplication.instance() or QApplication([])


def wait_for(check):
    app = QApplication.instance()
    end = time.monotonic() + 4
    while time.monotonic() < end:
        app.processEvents()
        if check():
            return True
        time.sleep(0.005)
    return False


def submit(dialog, text):
    dialog.question.setText(text)
    dialog.submit.click()
    assert wait_for(lambda: dialog.active is None)


def test_E01_main_entry(dialog):
    main = MainWindow()
    try:
        main.show()
        from PySide6.QtWidgets import QPushButton
        next(b for b in main.findChildren(QPushButton) if b.text() == "象棋知识问答").click()
        assert main.knowledge_dialog.isVisible()
        main.knowledge_dialog.close()
    finally:
        main.close()
        delete(main)


def test_E02_result_and_source(dialog):
    submit(dialog, "棋局保存在哪里？")
    assert "data/games.json" in dialog.answer.toPlainText()
    assert "K-003" in dialog.sources.text()
    assert dialog.save.isEnabled()


def test_E03_blank(dialog):
    submit(dialog, " ")
    assert "300" in dialog.answer.toPlainText()
    assert not dialog.save.isEnabled()


def test_E04_no_source(dialog):
    submit(dialog, "明天的天气如何？")
    assert "资料不足" in dialog.answer.toPlainText()
    assert not dialog.sources.text()


def test_E05_edit_save_once(dialog):
    submit(dialog, "棋局保存在哪里？")
    dialog.answer.setPlainText("核对后保存的笔记")
    dialog.save.click()
    dialog.save_note()
    files = list(dialog.notes.glob("*.json"))
    assert len(files) == 1
    payload = json.loads(files[0].read_text(encoding="utf-8"))
    assert payload["note"] == "核对后保存的笔记" and payload["sources"] == ["K-003"]


def test_E06_cloud_unavailable_then_local(dialog, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    dialog.mode.setCurrentIndex(1)
    submit(dialog, "棋局保存在哪里？")
    assert "暂不可用" in dialog.answer.toPlainText()
    dialog.mode.setCurrentIndex(0)
    submit(dialog, "棋局保存在哪里？")
    assert "K-003" in dialog.sources.text()


def test_E07_wait_duplicate_cancel_late(dialog):
    release = threading.Event()
    backend = dialog.backend

    def delayed(question, mode):
        if "保存" in question:
            release.wait(3)
        return backend(question, mode)

    dialog.backend = delayed
    try:
        dialog.question.setText("棋局保存在哪里？")
        dialog.submit.click()
        old = dialog.active
        assert old and "处理中" in dialog.status.text()
        dialog.start()
        assert list(dialog.jobs) == [old]
        dialog.cancel.click()
        assert "已取消" in dialog.status.text()
        submit(dialog, "红兵过河前后分别怎么走？")
        assert "K-002" in dialog.sources.text()
        release.set()
        assert wait_for(lambda: not dialog.jobs)
        assert "K-002" in dialog.sources.text() and "K-003" not in dialog.sources.text()
    finally:
        release.set()


def test_E08_write_failure_then_retry(dialog):
    collision = dialog.notes / "blocked"
    collision.write_text("file", encoding="utf-8")
    dialog.notes = collision
    submit(dialog, "棋局保存在哪里？")
    dialog.save.click()
    assert "保存失败" in dialog.status.text() and dialog.save.isEnabled()
    dialog.notes = collision.parent / "retry"
    dialog.save.click()
    assert len(list(dialog.notes.glob("*.json"))) == 1


def test_E09_new_window(dialog):
    submit(dialog, "棋局保存在哪里？")
    dialog.save.click()
    reopened = KnowledgeDialog(notes=dialog.notes)
    try:
        assert reopened.status.text() == "等待输入" and not reopened.answer.toPlainText()
        assert len(list(dialog.notes.glob("*.json"))) == 1
    finally:
        reopened.close()
        delete(reopened)


def test_exp9_unrelated_question_with_common_terms(dialog):
    submit(dialog, "电脑上的照片保存在哪里？")
    assert "资料不足" in dialog.answer.toPlainText()
    assert not dialog.sources.text() and not dialog.save.isEnabled()


def test_exp9_two_subjects_and_saved_sources(dialog):
    submit(dialog, "红兵过河后怎么走？棋局保存在哪里？")
    answer = dialog.answer.toPlainText()
    assert "左右横向移动一格" in answer and "data/games.json" in answer
    assert "K-002、K-003" in dialog.sources.text()
    dialog.save.click()
    files = list(dialog.notes.glob("*.json"))
    assert len(files) == 1
    note = json.loads(files[0].read_text(encoding="utf-8"))
    assert note["original"] == answer and note["sources"] == ["K-002", "K-003"]


def test_exp9_incomplete_combined_question_is_not_saveable(dialog):
    submit(dialog, "棋局保存在哪里？天气如何？")
    assert "资料不足" in dialog.answer.toPlainText()
    assert "data/games.json" not in dialog.answer.toPlainText()
    assert not dialog.sources.text() and not dialog.save.isEnabled()


def test_exp9_close_while_waiting_discards_finished_job(dialog):
    started = threading.Event()
    release = threading.Event()
    backend = dialog.backend

    def delayed(question, mode):
        started.set()
        release.wait(3)
        return backend(question, mode)

    dialog.backend = delayed
    dialog.show()
    try:
        dialog.question.setText("棋局保存在哪里？")
        dialog.submit.click()
        assert started.wait(2) and dialog.active is not None
        dialog.close()
        assert dialog.active is None and not dialog.isVisible()
        release.set()
        assert wait_for(lambda: not dialog.jobs)
        assert not dialog.answer.toPlainText() and not dialog.sources.text()
    finally:
        release.set()
