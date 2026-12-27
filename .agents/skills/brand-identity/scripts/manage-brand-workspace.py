#!/usr/bin/env python3
"""Create brand workspaces and archive stage iterations portably."""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from scripts.case_outputs import run_staged, cases
from scripts import project_repo


STAGES = ["discovery", "naming", "research", "strategy", "voice", "logo", "colors", "typography", "imagery-style", "motion-concept", "imagery", "tokens", "motion", "components", "ui", "website", "marketing", "qa", "guidelines", "export"]


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "brand-project"


def create_workspace(root: Path) -> list[str]:
    repo = Path(__file__).resolve().parents[4]
    resolved = root.resolve()
    legacy_roots = [(repo / "projects" / "brand-projects").resolve(), (repo / "brand-projects").resolve()]
    if any(resolved.is_relative_to(legacy) for legacy in legacy_roots):
        raise ValueError("Workspace relocated; use projects/<project-slug>/branding/. Old roots are not created.")
    paths = [
        root / "stages",
        root / "old",
        root / "tokens",
        root / "logos" / "source",
        root / "logos" / "export",
        root / "icons",
        root / "ui",
        root / "marketing",
    ]
    paths.extend(root / "stages" / stage for stage in STAGES)
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)
    return [str(path) for path in paths]


def write_manifest(root: Path, *, entry_mode: str, business_to_brand: str = "", brand_id: str = "") -> Path:
    manifest_path = root / "brand-manifest.json"
    if not manifest_path.exists():
        manifest = {
            "schema_version": "1.0",
            "manifest_revision": 1,
            "brand_id": brand_id or root.name,
            "entry_mode": entry_mode,
            "business_to_brand": business_to_brand or None,
            "current_stage": "discovery",
            "requested_deliverables": [],
            "excluded_deliverables": [],
            "stages": {stage: "not_started" for stage in STAGES},
            "approvals": {},
            "artifacts": [],
            "open_blockers": [],
            "accepted_residual_risks": [],
            "completion_status": "in_progress",
            "next_action": "Complete the brand brief and select the first stage."
        }
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    elif entry_mode == 'business_linked' and business_to_brand:
        manifest = json.loads(manifest_path.read_text())
        if manifest.get('entry_mode') != entry_mode or manifest.get('business_to_brand') != business_to_brand:
            manifest.update(entry_mode=entry_mode, business_to_brand=business_to_brand,
                            manifest_revision=manifest.get('manifest_revision', 1) + 1)
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    return manifest_path


def archive_stage(root: Path, stage: str) -> Path | None:
    stage_dir = root / "stages" / stage
    if not stage_dir.exists():
        stage_dir.mkdir(parents=True, exist_ok=True)
        return None

    items = [item for item in stage_dir.iterdir() if item.name != ".gitkeep"]
    if not items:
        return None

    archive_dir = root / "old" / stage / datetime.now().strftime("%Y%m%d-%H%M%S")
    archive_dir.mkdir(parents=True, exist_ok=True)
    for item in items:
        shutil.move(str(item), str(archive_dir / item.name))
    return archive_dir


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="Brand/project name")
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[4] / "projects")
    parser.add_argument("--project", default="", help="Project slug: brand workspace goes to projects/<slug>/branding.")
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--archive-stage", action="store_true")
    parser.add_argument("--entry-mode", choices=("standalone", "business_linked"), default="standalone")
    parser.add_argument("--business-to-brand", default="")
    args = parser.parse_args()
    return execute(args)


def execute(args, root_override=None):
    if args.entry_mode == 'business_linked' and not args.business_to_brand:
        raise ValueError('business_linked entry requires --business-to-brand')

    if args.project:
        root = Path(__file__).resolve().parents[4] / "projects" / slugify(args.project) / "branding"
    else:
        root = args.base_dir / slugify(args.name)
    root = root_override or root
    created_project = None
    if root_override is None:
        with project_repo.creation_lock(root):
            created_project = project_repo.new_project(root)
            if args.project and args.entry_mode == 'standalone':
                from scripts import subprojects
                parent = root.parent
                if not (parent / cases.PROJECT).exists() and not (parent / 'market_research/manifest.json').exists():
                    subprojects.start(parent, 'branding', args.name)
    if root_override is None and cases.locate_publication(root):
        result = run_staged(root, 'brand', lambda stage: execute(args, stage), entry_mode=args.entry_mode,
            handoff=args.business_to_brand or None)
        project_repo.ensure_repository(created_project)
        return result
    created = create_workspace(root)
    manifest_path = write_manifest(root, entry_mode=args.entry_mode, business_to_brand=args.business_to_brand,
                                   brand_id=slugify(args.project) if args.project else "")
    archived = None
    if args.archive_stage and args.stage:
        archived_path = archive_stage(root, args.stage)
        archived = str(archived_path) if archived_path else None
    project_repo.ensure_repository(created_project)

    print(json.dumps({
        "platform": platform.system(),
        "workspace": str(root),
        "manifest": str(manifest_path),
        "created": created,
        "archived": archived,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
