"""Run the same cases against any checked-out revision of exp7_qa."""
import json
from pathlib import Path

from app.exp7_qa import ask

CASES = Path(__file__).resolve().parents[1] / "docs/experiments/exp7-cases.json"


def evaluate():
    rows = []
    for case, question, status, keyword, source in json.loads(CASES.read_text(encoding="utf-8")):
        row = ask(question, "offline")
        passed = (row["status"] == status and keyword in row["answer"]
                  and (source in row["sources"] if source else not row["sources"]))
        rows.append(dict(case=case, expected=status, passed=passed, **row))
    return rows


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
