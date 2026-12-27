#!/usr/bin/env python3
"""Initialize a durable project workspace for one business venture."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from workspace import RESEARCH_MANIFEST_REL, create_project_workspace, cases, ROOT, slugify


def ensure_repository(workspace: Path) -> None:
    """Give projects/<slug>/ its own repository; never fail project creation."""
    import project_repo
    projects = (ROOT / 'projects').resolve()
    resolved = workspace.resolve()
    if projects not in resolved.parents:
        return
    try:
        project_repo.init_repo(projects / resolved.relative_to(projects).parts[0])
    except (ValueError, RuntimeError, OSError) as exc:
        print(f'warning: no project repository created: {project_repo.redact(str(exc))}', file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a topic with lazy research cases; legacy workspaces are preserved."
    )
    parser.add_argument(
        "--project",
        "--topic",
        dest="project",
        required=True,
        help="Venture/project name. --topic is a deprecated alias.",
    )
    parser.add_argument("--customer-segment", default="")
    parser.add_argument("--workspace", default="", help="Optional explicit workspace path.")
    parser.add_argument("--case", default="", help="Register a specific investigated idea.")
    args = parser.parse_args()
    candidate = Path(args.workspace) if args.workspace else ROOT / 'projects' / slugify(args.project)
    from subprojects import business, is_umbrella
    if is_umbrella(candidate):
        candidate = business(candidate)
    if args.case and ((candidate / cases.PROJECT).exists() or (candidate / RESEARCH_MANIFEST_REL).exists()):
        cases.read_project(candidate)  # reject legacy case requests before any writes
    workspace = create_project_workspace(args.project, args.workspace, args.customer_segment)
    if args.case:
        cases.add_case(workspace, args.case, args.customer_segment or args.case)
    ensure_repository(workspace)
    controller = workspace / "project-manifest.json"
    print(
        json.dumps(
            {
                "project": args.project,
                "workspace": str(workspace),
                "manifest": str((cases.resolve(workspace, args.case) if args.case else workspace) / RESEARCH_MANIFEST_REL) if args.case or (workspace / RESEARCH_MANIFEST_REL).exists() else None,
                "project_manifest": str(controller) if controller.exists() else "",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
