#!/usr/bin/env python3
"""One private git repository per project: history, damage checks, optional push.

Local commits give history, not protection. A project is safe only with a
private remote and ``git config strategist.autopush true``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 50 * 1024 * 1024
SKIP_DIRS = {'.git', 'node_modules', '.next', '.next-preview', '.tools'}
BEGIN, END = '# strategist:begin', '# strategist:end'
STATIC_IGNORE = ['.env*', '.secrets', 'node_modules/', '.next/', '.next-preview/', '.tools/',
                 '*.lock', '!package-lock.json', 'responders.salt', '__pycache__/']
IDENTITY_HELP = ('Set the project identity once (kept out of git):\n'
                 '  git config strategist.projectName "Your Name"\n'
                 '  git config strategist.projectEmail you@example.com\n'
                 'Missing: {missing} (strategist.projectName / strategist.projectEmail).')


def _is_secret(name: str) -> bool:
    return name == '.secrets' or name.startswith('.env')


def redact(text: str) -> str:
    """Remove credentials from URLs inside any text."""
    return re.sub(r'(://)[^/\s@]*@', r'\1', text)


def zeroed(path: Path) -> bool:
    """True for a non-empty regular file containing only NUL bytes."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return False
    seen = False
    with path.open('rb') as handle:
        while chunk := handle.read(1 << 16):
            seen = True
            if chunk.count(0) != len(chunk):
                return False
    return seen


def scan(source: Path) -> dict:
    source = Path(source)
    out = {'files': 0, 'zeroed': [], 'unreadable': []}
    for base, dirs, names in os.walk(source):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(base) / d).is_symlink() and not _is_secret(d))
        for name in sorted(names):
            path = Path(base) / name
            if path.is_symlink() or _is_secret(name):
                continue
            out['files'] += 1
            rel = str(path.relative_to(source))
            try:
                if zeroed(path):
                    out['zeroed'].append(rel)
            except OSError:
                out['unreadable'].append(rel)
    return out


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_DIR') and k not in ('GIT_WORK_TREE', 'GIT_INDEX_FILE')}
    env['GIT_TERMINAL_PROMPT'] = '0'
    env.setdefault('GIT_SSH_COMMAND', 'ssh -o BatchMode=yes')
    return env


def _run(cwd: Path, *args: str, timeout: float = 60, check: bool = True, inp: str | None = None):
    cmd = ['git', '-C', str(cwd), '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_env(), input=inp)
    if check and proc.returncode:
        raise RuntimeError(redact(proc.stderr.strip() or proc.stdout.strip()))
    return proc


def _git(project: Path, *args: str, **kw) -> str:
    return _run(project, *args, **kw).stdout.strip()


def _verify(project: Path) -> Path:
    project = Path(project).resolve()
    top = _run(project, 'rev-parse', '--show-toplevel', check=False) if project.is_dir() else None
    if top is None or top.returncode or Path(top.stdout.strip()).resolve() != project:
        raise ValueError(f'{project} is not a repository of its own; refusing to write')
    return project


def _config_repo() -> Path:
    return Path(os.environ.get('STRATEGIST_CONFIG_REPO') or ROOT)


def _identity() -> tuple[str, str]:
    values = {}
    for key in ('projectName', 'projectEmail'):
        proc = _run(_config_repo(), 'config', '--local', '--get', f'strategist.{key}', check=False)
        values[key] = proc.stdout.strip()
    missing = [k for k, v in values.items() if not v]
    if missing:
        raise ValueError(IDENTITY_HELP.format(missing=', '.join(f'strategist.{m}' for m in missing)))
    return values['projectName'], values['projectEmail']


def nested_repos(project: Path) -> list[str]:
    found = []
    for base, dirs, _ in os.walk(project):
        keep = []
        for d in sorted(dirs):
            path = Path(base) / d
            if d in SKIP_DIRS or path.is_symlink():
                continue
            if (path / '.git').exists():
                found.append(path.relative_to(project).as_posix())
            else:
                keep.append(d)
        dirs[:] = keep
    return sorted(found)


def _link_info(project: Path, rel: str) -> dict:
    remote = _run(project / rel, 'remote', 'get-url', 'origin', check=False).stdout.strip()
    commit = _run(project / rel, 'rev-parse', 'HEAD', check=False).stdout.strip()
    return {'path': rel, 'remote': redact(remote), 'commit': commit}


def _write_if_changed(path: Path, text: str) -> None:
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def _refresh_links(project: Path) -> None:
    repos = nested_repos(project)
    block = '\n'.join([BEGIN, *STATIC_IGNORE, *(f'/{r}/' for r in repos), END]) + '\n'
    gi = project / '.gitignore'
    old = gi.read_text() if gi.exists() else ''
    if BEGIN in old and END in old:
        head, rest = old.split(BEGIN, 1)
        new = head + block + rest.split(END, 1)[1].lstrip('\n')
    else:
        new = old + ('\n' if old and not old.endswith('\n') else '') + block
    _write_if_changed(gi, new)
    links = project / 'linked-repos.json'
    if repos or links.exists():
        _write_if_changed(links, json.dumps([_link_info(project, r) for r in repos], indent=2) + '\n')
    # Ignore rules do not apply to tracked files: drop anything already tracked.
    for rel in repos:
        _run(project, 'rm', '-r', '--cached', '-q', '--ignore-unmatch', '--', rel, check=False)


def _staged(project: Path) -> list[str]:
    out = _git(project, 'diff', '--cached', '--name-only', '-z', '--diff-filter=AMT')
    return [n for n in out.split('\0') if n]


def _drop_gitlinks(project: Path) -> None:
    for line in _git(project, 'ls-files', '-s').splitlines():
        if line.startswith('160000'):
            _run(project, 'rm', '--cached', '-q', '-f', '--', line.split('\t', 1)[1])


def save(project: Path, message: str) -> str | None:
    project = _verify(project)
    _refresh_links(project)
    _run(project, 'add', '-A')
    _drop_gitlinks(project)
    bad = []
    for name in _staged(project):
        path = project / name
        if _is_secret(path.name) or path.is_symlink():
            continue
        try:
            if zeroed(path):
                bad.append(f'{name} (only zero bytes)')
            elif path.stat().st_size > MAX_BYTES:
                bad.append(f'{name} (larger than 50 MB)')
        except OSError:
            bad.append(f'{name} (unreadable)')
    if bad:
        _run(project, 'reset', '-q')
        raise ValueError('refusing to commit: ' + ', '.join(bad))
    if _run(project, 'diff', '--cached', '--quiet', check=False).returncode == 0:
        return None
    _run(project, 'commit', '-q', '-m', message)
    return _git(project, 'rev-parse', 'HEAD')


def init_repo(project: Path) -> bool:
    project = Path(project).resolve()
    if (project / '.git').exists():
        return False
    name, email = _identity()
    _run(project, 'init', '-q', '-b', 'main')
    _run(project, 'config', 'core.fsync', 'all')
    _run(project, 'config', 'user.name', name)
    _run(project, 'config', 'user.email', email)
    save(project, 'chore: initial project snapshot')
    return True


def has_remote(project: Path) -> bool:
    return bool(_run(project, 'remote', check=False).stdout.strip())


def autopush(project: Path) -> bool:
    return _run(project, 'config', '--local', '--get', 'strategist.autopush', check=False).stdout.strip() == 'true'


def push(project: Path, timeout: float = 10) -> str:
    project = _verify(project)
    if not autopush(project):
        return 'off'
    if not has_remote(project):
        return 'failed: no remote configured'
    try:
        proc = _run(project, 'push', 'origin', 'HEAD', timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 'failed: timed out'
    if proc.returncode:
        lines = redact(proc.stderr).strip().splitlines()
        return 'failed: ' + (lines[-1] if lines else f'exit {proc.returncode}')
    return 'pushed'


def status_line(project: Path) -> str:
    project = Path(project)
    last = _git(project, 'log', '-1', '--format=%h %cs %s', check=False) or 'no commits'
    dirty = len(_git(project, 'status', '--porcelain', check=False).splitlines())
    remote = redact(_git(project, 'remote', 'get-url', 'origin', check=False)) or 'none'
    return f'{project.name}: last {last}; {dirty} uncommitted; remote {remote}; autopush {"on" if autopush(project) else "off"}'


def projects_dir() -> Path:
    return ROOT / 'projects'


def _slug_path(slug: str) -> Path:
    if not slug or '/' in slug or slug.startswith('.'):
        raise SystemExit(f'invalid project slug: {slug}')
    return projects_dir() / slug


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check', help='report zero-byte or unreadable files')
    c.add_argument('--source', default=str(projects_dir()))
    for name in ('init', 'save'):
        s = sub.add_parser(name)
        s.add_argument('--project', required=True)
        if name == 'save':
            s.add_argument('--message', default='chore: save project')
    sub.add_parser('status')
    args = parser.parse_args(argv)
    if args.cmd == 'check':
        result = scan(Path(args.source))
        print(f"{result['files']} files scanned")
        for key in ('zeroed', 'unreadable'):
            for rel in result[key]:
                print(f'{key.upper()}: {rel}')
        return 1 if result['zeroed'] or result['unreadable'] else 0
    try:
        if args.cmd == 'init':
            print('initialised' if init_repo(_slug_path(args.project)) else 'already a repository')
        elif args.cmd == 'save':
            print(save(_slug_path(args.project), args.message) or 'nothing to save')
        else:
            for p in sorted(projects_dir().iterdir()) if projects_dir().is_dir() else []:
                if (p / '.git').exists() and not p.name.startswith('_'):
                    print(status_line(p))
    except (ValueError, RuntimeError) as exc:
        print(redact(str(exc)), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
