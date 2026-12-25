"""Scope checks for the local Xiangqi knowledge excerpts."""

import re

from app.exp5_rag import retrieve


# Each current knowledge section declares the query terms that establish its subject.
TOPIC_PATTERNS = {
    "项目范围": re.compile(r"象棋引擎|ai\s*对弈|本地练习|基础走子|将军|将死|重复局面|终局|棋盘尺寸|10\s*[×x]\s*9", re.I),
    "兵卒移动规则": re.compile(r"红兵|黑卒|兵卒|红方的兵|黑方的卒|过河"),
    "马的移动规则": re.compile(r"马|走日|马腿|拐角|马脚"),
    "象的移动规则": re.compile(r"象|相|走田|田字|象眼|河界"),
    "棋局保存": re.compile(
        r"data/games\.json|current_turn|saved_at|存档|历史对局|"
        r"(?:棋局|棋盘|对局|json).*(?:保存|持久化|文件|记录|写入|读取|损坏)|"
        r"(?:保存|持久化|文件|记录|写入|读取|损坏).*(?:棋局|棋盘|对局|json)", re.I,
    ),
    "RAG流程与限制": re.compile(
        r"\brag\b|(?:检索|片段|来源编号|引用).*(?:资料|上下文|模型|相关性|top.?k)|"
        r"(?:资料|上下文|模型|相关性|top.?k).*(?:检索|片段|来源编号|引用)", re.I,
    ),
}
QUESTION_BREAK = re.compile(r"[？?；;。！!\r\n]+|[，,]\s*(?:另外|同时)[，,\s]*")


def retrieve_scoped(question, chunks, top_k):
    headings = [heading for heading, pattern in TOPIC_PATTERNS.items() if pattern.search(question)]
    candidates = retrieve(question, chunks, top_k=len(chunks))
    matches = [item for item in candidates if item.chunk.heading in headings][:top_k]
    trace = {
        "question": question,
        "eligible_headings": headings,
        "candidates": [
            {"id": item.chunk.chunk_id, "score": item.score, "terms": item.matched_terms,
             "eligible": item.chunk.heading in headings}
            for item in candidates
        ],
        "accepted": [item.chunk.chunk_id for item in matches],
    }
    return matches, trace


def retrieve_parts(question, chunks, top_k):
    """Retrieve each explicit subquestion and deduplicate its selected excerpt."""
    parts = [piece.strip() for piece in QUESTION_BREAK.split(question) if piece.strip()]
    selected = {}
    retrieved = {}
    traces = []
    for part in parts:
        matches, trace = retrieve_scoped(part, chunks, top_k)
        traces.append(trace)
        for match in matches:
            retrieved.setdefault(match.chunk.chunk_id, match)
        if matches:
            first = matches[0].chunk
            selected.setdefault(first.chunk_id, first)
    complete = bool(parts) and all(trace["accepted"] for trace in traces)
    return list(retrieved.values()), list(selected.values()), traces, complete
