"""Bind the security case catalogue to pytest's actual JUnit results."""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    rows = json.loads((ROOT / "docs/experiments/exp10/cases.json").read_text(encoding="utf-8"))
    found = {}
    for test in ET.parse(args.junit).iter("testcase"):
        match = re.match(r"test_(S\d+)_", test.attrib["name"])
        if match:
            case_id = match[1]
            if case_id in found:
                raise ValueError(f"Duplicate case in test output: {case_id}")
            found[case_id] = test

    for row in rows:
        test = found.get(row["id"])
        if test is None:
            row.update(verdict="not_run", actual="未找到该用例的执行记录")
            continue
        row.update(test=test.attrib["name"], elapsed_ms=round(float(test.attrib["time"]) * 1000))
        failure = next((child for child in test if child.tag in ("failure", "error", "skipped")), None)
        if failure is None:
            row.update(verdict="pass", actual=row["expected"], evidence="pytest 断言通过，见 JUnit 同名测试")
        else:
            row.update(verdict="not_run" if failure.tag == "skipped" else "fail",
                       actual=f"测试状态为 {failure.tag}，详见 pytest 日志")
    counts = {key: sum(row["verdict"] == key for row in rows) for key in ("pass", "fail", "not_run")}
    if set(found) - {row["id"] for row in rows}:
        raise ValueError("A security test was omitted from the case catalogue")
    args.output.write_text(json.dumps({"commit": args.commit, "summary": counts, "cases": rows},
                                     ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(counts)


if __name__ == "__main__":
    main()
