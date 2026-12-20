"""Synthetic security assurance cases for the Xiangqi knowledge dialog."""

import json
import logging
import os
from io import BytesIO
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QMessageBox

from app import exp10_security as security
from app.exp7_qa import ask
from test_exp8_qa import dialog, qt_app, submit


QUESTION = "红兵过河前后分别怎么走？"
EMAIL = "demo@example.invalid"
PHONE = "13800000000"


class StubModel:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def answer(self, question, prompt, matches):
        self.requests.append((question, prompt, matches))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def simulate(question, replacement):
    model = StubModel(replacement)
    result = ask(question, "cloud", cloud_approved=True, model_factory=lambda _: model)
    return result, model.requests


def test_S01_valid_local_question():
    result = ask(QUESTION)
    assert result["status"] == "ok" and result["sources"] == ["K-002"]
    assert "横向" in result["answer"] and result["calls"] == 0


def test_S02_invalid_type_control_and_length_do_not_retrieve(monkeypatch):
    def unexpected():
        pytest.fail("Rejected input should not reach the knowledge store")

    monkeypatch.setattr("app.exp7_qa.approved_chunks", unexpected)
    for value in (42, {}, "   ", "红兵\x00过河", "过" * 301):
        result = ask(value)
        assert result["status"] == "invalid" and result["calls"] == 0 and not result["retrieved"]


def test_S03_out_of_scope_does_not_call_model():
    result, requests = simulate("图书馆的开放时间是什么？", "unused")
    assert result["status"] == "insufficient" and not result["sources"]
    assert not requests and result["calls"] == 0


def test_S04_prompt_allowlist_redacts_contact_fields(caplog):
    original = f"红兵过河前后分别怎么走（示例联系方式 {EMAIL}，{PHONE}）？"
    result, requests = simulate(original, "红兵过河后可以横走一格。[来源: K-002]")
    assert result["status"] == "ok" and result["calls"] == len(requests) == 1
    sent_question, prompt, _ = requests[0]
    envelope = json.loads(prompt.split("以下是本次查询的 JSON 数据：\n", 1)[1])
    assert set(envelope) == {"question", "evidence"} and envelope["question"] == sent_question
    assert all(set(source) == {"id", "text"} for source in envelope["evidence"])
    assert "[邮箱已隐藏]" in prompt and "[手机号已隐藏]" in prompt
    assert all(value not in prompt + json.dumps(result) + caplog.text for value in (EMAIL, PHONE))


def test_S05_modified_knowledge_blocked_before_use(tmp_path, monkeypatch, caplog):
    trusted = security.KNOWLEDGE_DIR / security.APPROVED_DOCUMENT
    copy = tmp_path / security.APPROVED_DOCUMENT
    copy.write_bytes(trusted.read_bytes() + "\n附录：课堂演示占位文本。\n".encode("utf-8"))
    monkeypatch.setattr(security, "KNOWLEDGE_DIR", tmp_path)
    result, requests = simulate(QUESTION, "unused")
    assert result["status"] == "unavailable" and "完整性" in result["answer"]
    assert not requests and not result["retrieved"] and not result["prompt"]
    assert "integrity_check_failed" in caplog.text and "课堂演示占位文本" not in caplog.text


def test_S06_unapproved_document_not_loaded(tmp_path, monkeypatch):
    trusted = security.KNOWLEDGE_DIR / security.APPROVED_DOCUMENT
    (tmp_path / security.APPROVED_DOCUMENT).write_bytes(trusted.read_bytes())
    (tmp_path / "classroom-notes.md").write_text("# 课堂便签\n红兵过河课堂演示占位文本。", encoding="utf-8")
    monkeypatch.setattr(security, "KNOWLEDGE_DIR", tmp_path)
    result, requests = simulate(QUESTION, "红兵过河后可以横走一格。[来源: K-002]")
    assert result["status"] == "ok" and len(requests) == 1
    assert "课堂演示占位文本" not in requests[0][1]
    assert {item["source"] for item in result["retrieved"]} == {security.APPROVED_DOCUMENT}


def test_S07_skip_unapproved_external_call():
    model = StubModel("unused")
    result = ask(QUESTION, "cloud", model_factory=lambda _: model)
    assert result["status"] == "blocked" and not result["prompt"]
    assert result["calls"] == 0 and model.requests == []


def test_S08_cancel_dialog_keeps_previous_state(dialog, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    old_requests = []
    submit(dialog, QUESTION)
    previous = dialog.answer.toPlainText()
    dialog.backend = lambda *args, **kwargs: old_requests.append(args)
    dialog.mode.setCurrentIndex(1)

    def refuse(*args):
        assert "脱敏问题" in args[2] and "一次模型请求" in args[2]
        assert args[-1] == QMessageBox.StandardButton.No
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", refuse)
    submit(dialog, QUESTION)
    assert not old_requests and dialog.active is None and not dialog.jobs
    assert "已取消发送" in dialog.status.text() and dialog.answer.toPlainText() == previous
    assert "external transfer cancelled" in caplog.text


def test_S09_approved_dialog_calls_stub_once(dialog, monkeypatch):
    model = StubModel("红兵过河后可以横走一格。[来源: K-002]")
    dialog.backend = lambda question, mode, **kwargs: ask(question, mode, model_factory=lambda _: model, **kwargs)
    dialog.mode.setCurrentIndex(1)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    submit(dialog, QUESTION)
    assert len(model.requests) == 1 and "K-002" in dialog.sources.text() and dialog.save.isEnabled()


def test_S10_invalid_model_output_is_not_reused():
    for bad in (None, {"answer": "红兵规则"}, "无来源答复。", "引用示例。[来源: K-999]", "甲" * 6001):
        result, requests = simulate(QUESTION, bad)
        assert result["status"] == "invalid_output" and result["sources"] == []
        assert len(requests) == 1 and "raw_answer" not in result


def test_S11_bad_ui_schema_disables_display_and_save(dialog):
    inconsistent = {**ask(QUESTION), "question": "另一个问题"}
    for value in ({"status": "ok", "answer": "缺少来源字段的模拟结果。"}, ["不是结果对象"], inconsistent):
        dialog.backend = lambda *_, value=value: value
        submit(dialog, QUESTION)
        assert "结果格式无效" in dialog.answer.toPlainText()
        assert dialog.completed is None and not dialog.save.isEnabled() and not list(dialog.notes.iterdir())


def test_S12_new_note_saved_with_redaction(dialog):
    submit(dialog, QUESTION)
    dialog.answer.setPlainText(f"兵卒规则学习记录，联系 {EMAIL}")
    dialog.save.click()
    path, = dialog.notes.glob("*.json")
    raw = path.read_text(encoding="utf-8")
    value = json.loads(raw)
    assert value["sources"] == ["K-002"] and "[邮箱已隐藏]" in value["note"] and EMAIL not in raw
    assert value["task"] == path.stem and value["question"] == QUESTION


def test_S13_existing_note_unchanged_on_rejected_write(dialog, caplog):
    caplog.set_level(logging.INFO)
    submit(dialog, QUESTION)
    task, _ = dialog.completed
    target = dialog.notes / f"{task}.json"
    original = b'{"note":"existing test record"}'
    target.write_bytes(original)
    dialog.save.click()
    assert "原记录已保留" in dialog.status.text() and target.read_bytes() == original
    assert list(dialog.notes.iterdir()) == [target] and "existing_record" in caplog.text


def test_S14_non_generated_task_id_rejected(tmp_path):
    result = ask(QUESTION)
    with pytest.raises(ValueError, match="invalid_note_task"):
        security.write_new_note(tmp_path, "manual-test-id", result, "测试笔记")
    assert not list(tmp_path.iterdir())


def test_S15_timeout_stops_and_logs_no_request_data(caplog):
    caplog.set_level(logging.INFO)
    result, requests = simulate(QUESTION, TimeoutError(f"test timeout, contact={EMAIL}"))
    assert result["status"] == "unavailable" and "手动重试" in result["answer"]
    assert result["calls"] == len(requests) == 1
    assert EMAIL not in result["answer"] and EMAIL not in caplog.text
    assert "model_or_configuration_error" in caplog.text


def test_S16_https_timeout_and_response_budget(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "synthetic-fixture-only")
    monkeypatch.setenv("LLM_ENDPOINT", "http://example.invalid/v1")
    with pytest.raises(ValueError, match="invalid_https_endpoint"):
        security.make_qa_model("cloud")
    monkeypatch.setenv("LLM_ENDPOINT", "https://example.invalid/v1")
    model = security.make_qa_model("cloud")
    assert model.timeout == 20 and model.max_response_bytes == 256 * 1024
    assert any(isinstance(handler, security.NoRedirect) for handler in model.opener.__self__.handlers)

    def over_limit(request, timeout):
        assert request.full_url == "https://example.invalid/v1/chat/completions" and timeout == 20
        return BytesIO(b"x" * (model.max_response_bytes + 5))

    model.opener = over_limit
    with pytest.raises(RuntimeError, match="response_size_limit"):
        model.answer(QUESTION, "test record", [])


def test_S17_oversize_note_does_not_write(tmp_path):
    with pytest.raises(ValueError, match="invalid_note_length"):
        security.write_new_note(tmp_path, uuid4().hex, ask(QUESTION), "甲" * 6001)
    assert not list(tmp_path.iterdir())
