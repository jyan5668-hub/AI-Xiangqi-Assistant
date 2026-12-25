"""Validation, data minimization and local persistence for knowledge QA."""

import hashlib
import ipaddress
import json
import logging
import os
import re
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from app.exp5_rag import KNOWLEDGE_DIR, OpenAICompatibleModel, clean_text, split_documents


QUESTION_LIMIT = 300
ANSWER_LIMIT = 6000
NOTE_LIMIT = 6000
CONTEXT_LIMIT = 4096
RESPONSE_BYTES = 256 * 1024
REQUEST_TIMEOUT = 20
DEFAULT_ENDPOINT = "https://api.deepseek.com/v1"
APPROVED_DOCUMENT = "xiangqi_rules.md"
DOCUMENT_DIGEST = "6369c605829b96627b42b78eee37bbd8101dd554ff93f791c8240b96ade93320"
SOURCE_ID = re.compile(r"K-\d{3,}", re.ASCII)
TASK_ID = re.compile(r"[0-9a-f]{32}", re.ASCII)
PRIVATE_TEXT = (
    (re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I | re.ASCII), "[邮箱已隐藏]"),
    (re.compile(r"(?<!\d)(?:\+?86[ -]?)?1[3-9]\d[ -]?\d{4}[ -]?\d{4}(?!\d)"), "[手机号已隐藏]"),
    (re.compile(r"\b(?:sk-|ghp_|github_pat_)[A-Za-z0-9_\-]{16,}\b", re.I | re.ASCII), "[密钥已隐藏]"),
)


class UnsafeKnowledge(ValueError):
    """The approved local knowledge document could not be verified."""


def redact(text):
    for pattern, replacement in PRIVATE_TEXT:
        text = pattern.sub(replacement, text)
    return text


def validate_question(question):
    if not isinstance(question, str):
        return None
    question = question.strip()
    if not 1 <= len(question) <= QUESTION_LIMIT or any(ord(c) < 32 and c not in "\n\r\t" for c in question):
        return None
    return redact(question)


def approved_chunks(directory=None):
    folder = KNOWLEDGE_DIR if directory is None else directory
    path = folder / APPROVED_DOCUMENT
    try:
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise UnsafeKnowledge("knowledge_file_too_large")
        content = raw.decode("utf-8-sig").replace("\r\n", "\n")
    except (OSError, UnicodeError) as error:
        raise UnsafeKnowledge("knowledge_file_unreadable") from error
    if hashlib.sha256(content.encode("utf-8")).hexdigest() != DOCUMENT_DIGEST:
        raise UnsafeKnowledge("knowledge_integrity_check_failed")
    return split_documents([(APPROVED_DOCUMENT, clean_text(content))])


def cloud_data(question, chunks):
    evidence = [{"id": chunk.chunk_id, "text": redact(chunk.text)} for chunk in chunks]
    data = json.dumps({"question": question, "evidence": evidence}, ensure_ascii=False)
    if len(data) > CONTEXT_LIMIT:
        raise ValueError("context_limit")
    return data


def validated_endpoint(endpoint):
    if not endpoint or any(char.isspace() or ord(char) < 32 for char in endpoint):
        raise ValueError("invalid_https_endpoint")
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or
            parsed.password is not None or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
        raise ValueError("invalid_https_endpoint")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        hostname = parsed.hostname.encode("idna").decode("ascii")
        if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.I | re.ASCII)
                   for label in hostname.rstrip(".").split(".")):
            raise ValueError("invalid_https_host") from None
    return parsed


def configured_host():
    return validated_endpoint(os.getenv("LLM_ENDPOINT", DEFAULT_ENDPOINT)).hostname


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def make_qa_model(mode):
    key = os.getenv("LLM_API_KEY", "").strip()
    if mode != "cloud" or not key:
        raise RuntimeError("model_not_configured")
    endpoint = os.getenv("LLM_ENDPOINT", DEFAULT_ENDPOINT)
    validated_endpoint(endpoint)
    return OpenAICompatibleModel(
        key, os.getenv("LLM_MODEL", "deepseek-chat"), endpoint, timeout=REQUEST_TIMEOUT,
        opener=urllib.request.build_opener(NoRedirect()).open, max_response_bytes=RESPONSE_BYTES,
    )


def valid_sources(values):
    return (isinstance(values, list) and all(isinstance(value, str) and SOURCE_ID.fullmatch(value) for value in values)
            and len(set(values)) == len(values))


def valid_success(result):
    if not isinstance(result, dict) or result.get("status") != "ok":
        return False
    question, answer, sources = (result.get(name) for name in ("question", "answer", "sources"))
    direct_cloud = (result.get("mode") == "cloud" and result.get("direct_cloud") is True
                    and sources == [] and result.get("retrieved") == [])
    if (not isinstance(question, str) or not question.strip() or len(question) > 2 * QUESTION_LIMIT
            or question != redact(question)
            or result.get("mode") not in ("offline", "cloud") or not isinstance(answer, str)
            or not answer.strip() or len(answer) > ANSWER_LIMIT or answer != redact(answer)
            or not valid_sources(sources) or (not sources and not direct_cloud)):
        return False
    items = result.get("retrieved")
    if not isinstance(items, list):
        return False
    retrieved = [item.get("id") for item in items if isinstance(item, dict)]
    return all(source in retrieved for source in sources)


def write_new_note(folder, task, result, edited):
    if not isinstance(task, str) or not TASK_ID.fullmatch(task) or not valid_success(result):
        raise ValueError("invalid_note_task")
    if not isinstance(edited, str) or not 1 <= len(edited.strip()) <= NOTE_LIMIT:
        raise ValueError("invalid_note_length")
    folder = Path(os.path.abspath(folder))
    if folder.resolve() != folder:
        raise OSError("redirected_note_directory")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{task}.json"
    payload = {name: result[name] for name in ("question", "mode", "sources")}
    payload.update(task=task, original=result["answer"], note=redact(edited.strip()))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        # Publish the complete record atomically. An existing name, including a link, fails.
        os.link(temporary, target)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                logging.warning("QA note temporary cleanup failed")
    return target
