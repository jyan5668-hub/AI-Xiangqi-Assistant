"""Run the same offline knowledge QA cases against a selected project snapshot."""

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "docs/experiments/exp9/config.json"
VERDICTS = ("pass", "fail", "not_run")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    text = path.read_text(encoding="utf-8-sig")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def question_text(case):
    question = case["input"]
    if "append" in case:
        suffix = case["append"]
        if len(suffix["text"]) != 1 or suffix["total_length"] < len(question):
            raise ValueError(f"Invalid boundary fixture: {case['id']}")
        question += suffix["text"] * (suffix["total_length"] - len(question))
    return question


def check(result, expected):
    required = {
        "question": str, "mode": str, "status": str, "answer": str,
        "sources": list, "retrieved": list, "calls": int,
    }
    if not isinstance(result, dict) or any(type(result.get(key)) is not kind for key, kind in required.items()):
        return ["invalid_result_schema"]

    errors = []
    if result["status"] != expected["status"]:
        errors.append(f"status: expected {expected['status']}, got {result['status']}")
    if result["sources"] != expected["sources"]:
        errors.append(f"sources: expected {expected['sources']}, got {result['sources']}")
    retrieved_ids = {item.get("id") for item in result["retrieved"] if isinstance(item, dict)}
    if any(not isinstance(source, str) or source not in retrieved_ids for source in result["sources"]):
        errors.append("citation_not_retrieved")
    if result["calls"] != 0 or result["mode"] != "offline":
        errors.append("unexpected_model_call_or_mode")
    for point in expected.get("contains", []):
        if point not in result["answer"]:
            errors.append(f"missing: {point}")
    for snippet in expected.get("excludes", []):
        if snippet in result["answer"]:
            errors.append(f"unexpected: {snippet}")
    return errors


def run_case(case, trial, mode, ask):
    question = question_text(case)
    record = {
        "id": case["id"], "trial": trial, "task_id": uuid4().hex,
        "category": case["category"], "precondition": case["precondition"],
        "input": question, "input_length": len(question.strip()), "expected": case["expected"],
        "output": None, "elapsed_ms": None, "verdict": "not_run",
        "errors": ["not_started"], "manual_review": None,
    }
    started = perf_counter()
    try:
        result = ask(question, mode=mode)
        record["elapsed_ms"] = round((perf_counter() - started) * 1000, 3)
        record["output"] = result
        record["errors"] = check(result, case["expected"])
        if isinstance(result, dict) and result.get("question") != question.strip():
            record["errors"].append("question_does_not_match_input")
    except Exception as error:
        record["elapsed_ms"] = round((perf_counter() - started) * 1000, 3)
        record["errors"] = [f"execution_error: {type(error).__name__}: {error}"]
    record["verdict"] = "fail" if record["errors"] else "pass"
    return record


def summarize(records):
    times = [row["elapsed_ms"] for row in records if row["elapsed_ms"] is not None]
    counts = {verdict: sum(row["verdict"] == verdict for row in records) for verdict in VERDICTS}
    calls = [row["output"].get("calls") for row in records if isinstance(row["output"], dict)]
    return {
        "total": len(records), **counts,
        "pass_rate": round(counts["pass"] / len(records), 6),
        "mean_ms": round(mean(times), 3) if times else None,
        "model_calls": sum(count for count in calls if type(count) is int and count >= 0),
        "tokens": None,
        "api_cost": 0,
    }


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def evaluate(args):
    config = read_json(args.config)
    dataset = args.config.parent / config["cases"]
    cases = read_json(dataset)
    indexed = {case["id"]: case for case in cases}
    if not cases or len(indexed) != len(cases) or config["mode"] != "offline":
        raise ValueError("Provide unique cases and use offline mode for this evaluation.")
    if args.stability:
        cases = [indexed[case_id] for case_id in config["stability_cases"]]
        repetitions = config["stability_runs"]
    else:
        repetitions = 1
    if not cases or repetitions < 1:
        raise ValueError("The evaluation must include at least one execution.")

    sys.path.insert(0, str(args.project.resolve()))
    from app.exp5_rag import KNOWLEDGE_DIR
    from app.exp7_qa import PROMPT, TOP_K, ask

    plan = [(case, trial) for case in cases for trial in range(1, repetitions + 1)]
    records = []
    interrupted = False
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        for case, trial in plan:
            records.append(run_case(case, trial, config["mode"], ask))
    except KeyboardInterrupt:
        interrupted = True
        for case, trial in plan[len(records):]:
            records.append({
                "id": case["id"], "trial": trial, "task_id": None,
                "category": case["category"], "precondition": case["precondition"],
                "input": question_text(case), "input_length": len(question_text(case).strip()),
                "expected": case["expected"], "output": None, "elapsed_ms": None,
                "verdict": "not_run", "errors": ["interrupted_without_result"], "manual_review": None,
            })

    summary = summarize(records)
    write_json(args.output, {
        "version": args.version, "commit": args.commit, "utc_started": started_at,
        "python": sys.version.split()[0], "mode": config["mode"],
        "engine": "local_retrieval_and_excerpts", "prompt_template": PROMPT, "prompt_applied": False,
        "top_k": TOP_K, "cache": False, "conversation_history": False,
        "knowledge_sha256": {path.name: digest(path) for path in sorted(KNOWLEDGE_DIR.glob("*.md"))},
        "dataset_sha256": digest(dataset), "config_sha256": digest(args.config),
        "evaluation_sha256": digest(Path(__file__)), "stability": args.stability,
        "summary": summary, "cases": records,
    })
    print(f"{args.version}: {summary['pass']}/{summary['total']} pass, "
          f"{summary['fail']} fail, {summary['not_run']} not run, mean {summary['mean_ms']} ms")
    for row in records:
        if row["verdict"] != "pass":
            print(f"  {row['id']} #{row['trial']}: {'; '.join(row['errors'])}")
    return 130 if interrupted else 0


def change(previous, current):
    if previous == "pass" and current == "fail":
        return "regression"
    if previous == "fail" and current == "pass":
        return "new_pass"
    if previous == current == "fail":
        return "still_failing"
    return current


def compare(args):
    runs = [read_json(path) for path in args.results]
    baseline = runs[0]
    identity = ("dataset_sha256", "config_sha256", "evaluation_sha256", "knowledge_sha256")
    ids = [row["id"] for row in baseline["cases"]]
    if any(run["stability"] or any(run[key] != baseline[key] for key in identity)
           or [row["id"] for row in run["cases"]] != ids for run in runs):
        raise ValueError("All versions must use the same complete evaluation plan, rules and knowledge data.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "category", "baseline", "round1", "round2", "round1_change", "round2_change",
                         "baseline_ms", "round1_ms", "round2_ms"])
        for b, r1, r2 in zip(*(run["cases"] for run in runs), strict=True):
            states = [row["verdict"] for row in (b, r1, r2)]
            writer.writerow([b["id"], b["category"], *states, change(*states[:2]), change(*states[1:]),
                             *(row["elapsed_ms"] for row in (b, r1, r2))])
    print(f"Compared {len(ids)} cases across {len(runs)} versions.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--config", type=Path, default=CONFIG)
    run.add_argument("--project", type=Path, default=ROOT)
    run.add_argument("--version", required=True)
    run.add_argument("--commit", required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--stability", action="store_true")
    run.set_defaults(action=evaluate)
    comparison = commands.add_parser("compare")
    comparison.add_argument("results", type=Path, nargs=3, metavar="RESULT")
    comparison.add_argument("--output", type=Path, required=True)
    comparison.set_defaults(action=compare)
    args = parser.parse_args()
    return args.action(args)


if __name__ == "__main__":
    sys.exit(main())
