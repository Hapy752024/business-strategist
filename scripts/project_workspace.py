#!/usr/bin/env python3
"""Shared project control-plane helpers with atomic, revision-checked writes.

Track-specific manifests remain authoritative for their own stages. This module
only owns project links and active-track state.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any
try:
    from scripts import case_workspace as cases
except ModuleNotFoundError:
    import case_workspace as cases

try:
    from scripts.common_io import now_iso, read_json
except ModuleNotFoundError:
    from common_io import now_iso, read_json


ROOT = Path(__file__).resolve().parents[1]
PROJECTS_ROOT = ROOT / "projects"
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def slugify(value: str) -> str:
    safe = "".join(ch.lower() if ch.isalnum() else "-" for ch in value)
    return "-".join(part for part in safe.split("-") if part)[:80] or "project"


def _safe_path(path: str | Path, *, allow_external: bool = False) -> dict[str, Any]:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = (ROOT / candidate).resolve()
    else:
        candidate = candidate.resolve()
    try:
        relative = candidate.relative_to(ROOT.resolve())
    except ValueError:
        if not allow_external:
            raise ValueError(f"path is outside repository: {candidate}")
        return {"path": str(candidate), "external": True}
    return {"path": relative.as_posix(), "external": False}


def write_json_atomic(path: Path, value: dict[str, Any], *, expected_revision: int | None = None) -> int:
    """Atomically write JSON and fail on a stale manifest revision."""
    path.parent.mkdir(parents=True, exist_ok=True)
    current: dict[str, Any] | None = None
    if path.exists():
        current = read_json(path)
    if (path.parent / cases.PENDING).exists():
        raise ValueError('pending publication: recover before changing project state')
    if (current or {}).get('layout_version') in {2, 3}:
        raise ValueError('Case project state must use the project publication helper')
    actual = int((current or {}).get("manifest_revision", 0))
    if expected_revision is not None and actual != expected_revision:
        raise RuntimeError(f"manifest revision conflict: expected {expected_revision}, found {actual}")
    next_revision = actual + 1
    payload = dict(value)
    payload["manifest_revision"] = next_revision
    payload["updated_at"] = now_iso()
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return next_revision


def create_project(slug: str, *, business_workspace: str = "", brand_workspace: str = "") -> Path:
    raw = slug.strip().lower()
    slug = slugify(slug)
    # Reserved names are checked on the raw input too: slugify strips the
    # leading underscore, so "_infra" would otherwise become plain "infra".
    if raw in {"_infra", "_archive"} or slug in {"_infra", "_archive"}:
        raise ValueError(f"reserved project directory: {slug}")
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(f"invalid project slug: {slug}")
    directory = PROJECTS_ROOT / slug
    manifest_path = directory / "project-manifest.json"
    if manifest_path.exists():
        return manifest_path
    if not business_workspace and not brand_workspace and not (directory / 'market_research/manifest.json').exists():
        try:
            from scripts.subprojects import initialize
        except ModuleNotFoundError:
            from subprojects import initialize
        initialize(directory, slug.replace('-', ' ').title())
        return manifest_path
    timestamp = now_iso()
    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "project_id": slug,
        "slug": slug,
        "created_at": timestamp,
        "updated_at": timestamp,
        "manifest_revision": 0,
        "active_track": "none",
        "business_workspace": _safe_path(business_workspace, allow_external=True) if business_workspace else None,
        "brand_workspace": _safe_path(brand_workspace, allow_external=True) if brand_workspace else None,
        "links": [],
        "next_action": "Choose a business, brand, or website track.",
        "open_blockers": [],
    }
    write_json_atomic(manifest_path, manifest, expected_revision=0)
    return manifest_path


def _pain_gate_passed(manifest: dict[str, Any]) -> bool:
    """Check the linked business track's research manifest for the pain-first gate."""
    business = manifest.get("business_workspace") or {}
    raw = business.get("path") if isinstance(business, dict) else ""
    if not raw:
        return False
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    research_manifest = candidate / "manifest.json"
    if not research_manifest.exists():
        return False
    try:
        data = read_json(research_manifest)
    except (OSError, json.JSONDecodeError):
        return False
    stages = data.get("stages") if isinstance(data, dict) else None
    gate = stages.get("problem_validation") if isinstance(stages, dict) else None
    return (isinstance(gate, dict) and gate.get("status") == "passed"
            and gate.get("gate_result") in ("pass", "conditional_pass"))


def link_project(manifest_path: Path, *, track: str, workspace: str, active: bool = False, standalone: bool = True) -> int:
    if track not in {"business", "brand", "website"}:
        raise ValueError("track must be business, brand, or website")
    manifest = read_json(manifest_path)
    if manifest.get('layout_version') in {2, 3}:
        root = manifest_path.absolute().parent
        with cases.project_lock(root):
            manifest = cases.read_project(root)
            if track in {'brand', 'website'} and not standalone:
                from scripts.case_outputs import business_root
                source = business_root(root)
                cases.check_plan(source, cases.load(source / 'strategy/strategy-plan.json'))
            destination = Path(workspace)
            destination = destination.absolute() if destination.is_absolute() else (ROOT / destination).absolute()
            if destination.is_relative_to(root):
                cases.safe(root, str(destination.relative_to(root)))
            elif not standalone:
                raise ValueError('business-linked workspace must belong to this project')
            manifest[f'{track}_workspace'] = _safe_path(workspace, allow_external=True)
            manifest['links'] = [l for l in manifest.get('links', []) if l.get('track') != track]
            manifest['links'].append({'track': track, 'workspace': manifest[f'{track}_workspace'], 'linked_at': now_iso()})
            if active:
                manifest['active_track'] = track
            import uuid
            return cases.publish_locked(root, {}, expected_revision=manifest['manifest_revision'],
                decision_id='link-' + uuid.uuid4().hex, reason='Link ' + track + ' workspace', project=manifest)['manifest_revision']
    entry = _safe_path(workspace, allow_external=True)
    manifest[f"{track}_workspace"] = entry
    links = [link for link in manifest.get("links", []) if link.get("track") != track]
    link: dict[str, Any] = {"track": track, "workspace": entry, "linked_at": now_iso()}
    if track in {"brand", "website"}:
        # Pain-first rule: brand/website tracks on a business-linked project
        # should follow a validated pain gate; standalone tracks are exempt.
        validated = standalone or _pain_gate_passed(manifest)
        link["validated"] = validated
        if not validated:
            note = (
                f"{track} track linked before the pain-first gate passed (problem_validation). "
                "Validate customer segment, journey, and pain points first, or link with --standalone."
            )
            blockers = manifest.setdefault("open_blockers", [])
            if note not in blockers:
                blockers.append(note)
    links.append(link)
    manifest["links"] = links
    if active:
        manifest["active_track"] = track
    return write_json_atomic(manifest_path, manifest, expected_revision=int(manifest.get("manifest_revision", 0)))


def discover_projects(projects_root: Path = PROJECTS_ROOT) -> list[dict[str, Any]]:
    """List resumable projects without reading or moving track artifacts."""
    found: list[dict[str, Any]] = []
    for path in sorted(projects_root.glob("*/project-manifest.json")):
        try:
            data = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        found.append({
            "slug": data.get("slug", path.parent.name),
            "manifest": str(path),
            "active_track": data.get("active_track", "none"),
            "next_action": data.get("next_action", ""),
            "open_blockers": data.get("open_blockers", []),
            "manifest_revision": data.get("manifest_revision", 0),
        })
    return found


def next_actions(manifest_path: Path) -> list[dict[str, Any]]:
    """Return each linked track's declared next action without assuming ownership."""
    project = read_json(manifest_path)
    actions: list[dict[str, Any]] = []
    for link in project.get("links", []):
        track = link.get("track", "unknown")
        workspace = link.get("workspace", {})
        raw = workspace.get("path") if isinstance(workspace, dict) else ""
        if not raw:
            continue
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = ROOT / candidate
        manifest_name = "website-manifest.json" if track == "website" else "brand-manifest.json" if track == "brand" else "manifest.json"
        track_manifest = candidate / manifest_name
        record: dict[str, Any] = {"track": track, "workspace": str(candidate), "manifest": str(track_manifest), "next_action": "", "open_blockers": []}
        if track_manifest.exists():
            try:
                data = read_json(track_manifest)
                record["next_action"] = data.get("next_action", "")
                record["open_blockers"] = data.get("open_blockers", data.get("coverage_gaps", []))
            except (OSError, json.JSONDecodeError):
                record["error"] = "invalid linked manifest"
        else:
            record["error"] = "linked manifest missing"
        actions.append(record)
    return actions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("slug")
    create.add_argument("--business-workspace", default="")
    create.add_argument("--brand-workspace", default="")
    link = subparsers.add_parser("link")
    link.add_argument("manifest", type=Path)
    link.add_argument("--track", required=True)
    link.add_argument("--workspace", required=True)
    link.add_argument("--active", action="store_true")
    link.add_argument("--standalone", action="store_true", help="Exempt a brand/website link from the pain-first gate check.")
    link.add_argument('--entry-mode', choices=['standalone', 'business_linked'], default='standalone')
    discover = subparsers.add_parser("discover")
    discover.add_argument("--projects-root", type=Path, default=PROJECTS_ROOT)
    actions = subparsers.add_parser("next-actions")
    actions.add_argument("manifest", type=Path)
    migration = subparsers.add_parser('migrate-cases', help='Explicit layout switch; rehearse on a copy first.')
    migration.add_argument('workspace', type=Path)
    migration.add_argument('--mapping', type=Path, required=True)
    migration.add_argument('--decision-id', required=True)
    migration.add_argument('--reason', required=True)
    args = parser.parse_args()
    if args.command == "create":
        try:
            from scripts import project_repo
        except ModuleNotFoundError:
            import project_repo
        created = project_repo.new_project(PROJECTS_ROOT / slugify(args.slug))
        result = create_project(args.slug, business_workspace=args.business_workspace, brand_workspace=args.brand_workspace)
        project_repo.ensure_repository(created)
        print(json.dumps({"manifest": str(result), "revision": read_json(result)["manifest_revision"]}, indent=2))
    elif args.command == "link":
        revision = link_project(args.manifest.absolute(), track=args.track, workspace=args.workspace, active=args.active, standalone=args.standalone or args.entry_mode == 'standalone')
        print(json.dumps({"manifest": str(args.manifest), "revision": revision}, indent=2))
    elif args.command == "discover":
        print(json.dumps(discover_projects(args.projects_root), indent=2))
    elif args.command == 'migrate-cases':
        print(cases.encoded(cases.migrate(args.workspace, read_json(args.mapping), args.decision_id, args.reason)))
    else:
        print(json.dumps(next_actions(args.manifest.resolve()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
