"""Report credential-pattern locations in tracked source and reachable Git history."""

import argparse
import json
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIMIT = 2 * 1024 * 1024
PATTERNS = {
    "api_key_pattern": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b"),
    "github_token_pattern": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{28,}|github_pat_[A-Za-z0-9_]{35,})\b"),
    "private_key_header": re.compile(r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----"),
    "literal_credential_assignment": re.compile(
        r"\b(?:LLM_API_KEY|OPENAI_API_KEY|DEEPSEEK_API_KEY|GITHUB_TOKEN)\s*=\s*['\"]([A-Za-z0-9_\-]{20,})['\"]"
    ),
}


def run_git(git, *args, data=None):
    return subprocess.run([git, "-c", "core.quotePath=false", "-C", str(ROOT), *args], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def scan(value, path, revision):
    if len(value) > LIMIT or b"\0" in value[:8192]:
        return None
    content = value.decode("utf-8", errors="replace")
    found = []
    for kind, pattern in PATTERNS.items():
        for hit in pattern.finditer(content):
            found.append({"path": path, "revision": revision, "kind": kind,
                          "line": content.count("\n", 0, hit.start()) + 1})
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--git", default="git")
    args = parser.parse_args()
    git = args.git
    paths = [name.decode("utf-8") for name in run_git(git, "ls-files", "-z").split(b"\0") if name]
    counts = {"tracked_text": 0, "tracked_skipped": 0, "historical_text_blobs": 0, "historical_skipped_blobs": 0}
    findings = []
    for name in paths:
        path = ROOT / name
        result = scan(path.read_bytes(), name, "working_tree") if path.is_file() and path.stat().st_size <= LIMIT else None
        counts["tracked_skipped" if result is None else "tracked_text"] += 1
        if result:
            findings.extend(result)

    objects = dict(line.split(" ", 1) for line in run_git(git, "rev-list", "--objects", "--all").decode("utf-8").splitlines()
                   if " " in line and not line.endswith(" "))
    checks = run_git(git, "cat-file", "--batch-check", data=("\n".join(objects) + "\n").encode("ascii"))
    for item in checks.decode("ascii").splitlines():
        oid, kind, size = item.split()
        if kind != "blob":
            continue
        result = scan(run_git(git, "cat-file", "blob", oid), objects[oid], oid) if int(size) <= LIMIT else None
        counts["historical_skipped_blobs" if result is None else "historical_text_blobs"] += 1
        if result:
            findings.extend(result)

    args.output.write_text(json.dumps({"scope": "Git tracked working-tree text and reachable text blobs",
                                      "commit": run_git(git, "rev-parse", "HEAD").decode().strip(),
                                      "counts": counts, "findings": findings}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Credential audit checked {counts['tracked_text']} tracked files and "
          f"{counts['historical_text_blobs']} historical blobs. Pattern locations: {len(findings)}.")


if __name__ == "__main__":
    main()
