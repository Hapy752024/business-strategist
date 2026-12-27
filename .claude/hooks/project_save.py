#!/usr/bin/env python3
"""Save every project repository, then push where autopush is on. Never blocks."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import project_repo  # noqa: E402

BUDGET = float(os.environ.get("STRATEGIST_HOOK_BUDGET") or 25)  # seconds in total; settings allow 30
GRACE = min(3.0, BUDGET / 4)  # kept free to print the report
PUSH_LIMIT = 10.0
PENDING = ("history/pending.json", "business-analysis/history/pending.json", "business/history/pending.json")


def repositories(projects: Path):
    for path in sorted(projects.iterdir()) if projects.is_dir() else []:
        if path.is_dir() and not path.name.startswith(("_", ".")) and (path / ".git").exists():
            yield path


def without_repository(projects: Path):
    for path in sorted(projects.iterdir()) if projects.is_dir() else []:
        if path.is_dir() and not path.name.startswith(("_", ".")) and not (path / ".git").exists():
            yield path


def run(projects: Path, start: float) -> list[str]:
    lines, pushable = [], []
    project_repo.set_deadline(start + BUDGET - GRACE)  # every git call, not only save
    for path in without_repository(projects):
        lines.append(f"{path.name} has no copy outside this computer (no repository; run python3 scripts/project_repo.py init --project {path.name})")
    for path in repositories(projects):
        slug = path.name
        if any((path / rel).exists() for rel in PENDING):
            lines.append(f"{slug}: skipped, a publication was interrupted (history/pending.json)")
            continue
        if time.monotonic() - start > BUDGET - GRACE:
            lines.append(f"{slug}: not saved, out of time; retried at the next start")
            continue
        try:
            project_repo.save(path, "chore: auto-save", deadline=start + BUDGET - GRACE)
            secrets = project_repo.exposed_secrets(path)
            if secrets:
                lines.append(f"{slug}: secret files left uncommitted (your ignore rules do not cover them): {', '.join(map(project_repo.printable, secrets[:5]))}")
            exports = project_repo.raw_exports(path)
            if exports:
                lines.append(f"{slug}: files with email addresses left unsaved; move them outside projects/: {', '.join(map(project_repo.printable, exports[:5]))}")
        except ValueError as exc:
            lines.append(f"{slug}: NOT saved. {project_repo.redact(str(exc))}")
        except Exception as exc:  # noqa: BLE001 - a hook must never raise
            lines.append(f"{slug}: save failed: {project_repo.redact(str(exc))[:200]}")
        pushable.append(path)
    for path in pushable:
        try:
            if not (project_repo.autopush(path) and project_repo.has_remote(path)):
                lines.append(f"{path.name} has no copy outside this computer")
                continue
            left = BUDGET - GRACE - (time.monotonic() - start)
            if left < 1:
                lines.append(f"{path.name}: not pushed, out of time; retried at the next start")
                continue
            result = project_repo.push(path, timeout=min(PUSH_LIMIT, left))
            if result != "pushed":
                lines.append(f"{path.name}: push {result}; retried at the next start")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"{path.name}: push failed: {project_repo.redact(str(exc))[:200]}")
    project_repo.set_deadline(None)
    return lines


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except (json.JSONDecodeError, TypeError):
        data = {}
    text = ""
    try:
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
        lines = run(root / "projects", time.monotonic())
        if lines:
            text = "Project repositories:\n" + "\n".join(f"- {project_repo.printable(line)}" for line in lines)
    except Exception as exc:  # noqa: BLE001
        text = f"Project repositories could not be checked or saved ({type(exc).__name__})."
        print(f"project_save: {type(exc).__name__}", file=sys.stderr)
    if text and data.get("hook_event_name") != "SessionEnd":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
