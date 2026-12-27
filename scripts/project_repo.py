#!/usr/bin/env python3
"""One private git repository per project: history, damage checks, optional push.

Local commits give history, not protection. A project is safe only with a
private remote and ``git config strategist.autopush true``.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import subprocess
import signal
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 50 * 1024 * 1024
# Private keys and login files by name. `*.key` is left out: Keynote presentations use it too.
SECRET_NAME = re.compile(r'\.secrets|\.env.*|id_(rsa|dsa|ecdsa|ed25519)|.*\.(pem|p12|pfx|ppk)|credentials\.json|\.netrc|\.git-credentials',
                         re.IGNORECASE | re.DOTALL)
SKIP_DIRS = {'.git', 'node_modules', '.next', '.next-preview', '.tools'}
# A JSON value that is exactly an email address: a raw signup export, not an address inside a sentence.
EMAIL_VALUE = re.compile(rb'"\s*[^"\s@\\]+@[^"\s@\\]+\.[^"\s@\\]+\s*"')
SHEETS = ('.csv', '.tsv', '.xls', '.xlsx')
BEGIN, END = '# strategist:begin', '# strategist:end'
STATIC_IGNORE = ['.env*', '.secrets', 'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'credentials.json', '.netrc', '.git-credentials',
                 '*.[pP][eE][mM]', '*.[pP]12', '*.[pP][fF][xX]', '*.[pP][pP][kK]',
                 'node_modules/', '.next/', '.next-preview/', '.tools/',
                 # The toolkit's own locks; yarn.lock and poetry.lock belong to the project.
                 'project.lock', 'manifest.lock', '*.salt', '__pycache__/',
                 # Raw signup exports in smoke-test runs hold names and emails.
                 *(f'{folder}/experiments/**/*.{ext}' for folder in ('**/market_research/**', '**/cases/*')
                   for ext in ('[cC][sS][vV]', '[tT][sS][vV]', '[xX][lL][sS]', '[xX][lL][sS][xX]'))]
IDENTITY_HELP = ('Set the project identity once (kept out of git):\n'
                 '  git config strategist.projectName "Your Name"\n'
                 '  git config strategist.projectEmail you@example.com\n'
                 'Missing: {missing} (strategist.projectName / strategist.projectEmail).')


def _is_secret(name: str) -> bool:
    return SECRET_NAME.fullmatch(name) is not None


def printable(text: str, keep: str = '') -> str:
    """Show control characters and bytes that are not UTF-8 as escapes, so any file name can be printed."""
    def show(ch: str) -> str:
        if ch in keep or unicodedata.category(ch) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp'):
            return ch
        return f'\\x{ord(ch) - 0xdc00:02x}' if '\udc80' <= ch <= '\udcff' else ch.encode('unicode_escape').decode()
    return ''.join(map(show, text))


def redact(text: str) -> str:
    """Remove credentials from URLs inside any text, never leaking part of one.

    If any `@` follows the first `?` or `#`, userinfo and query cannot be told
    apart, so the whole address is withheld. Otherwise userinfo is dropped up
    to the last `@`, and the query and fragment are dropped.
    """
    return re.sub(r'[A-Za-z][A-Za-z0-9+.-]*://\S+', lambda m: _clean_url(m.group(0)), text)


def _clean_url(url: str) -> str:
    scheme, rest = url.split('://', 1)
    cut = re.search(r'[?#]', rest)
    if cut and '@' in rest[cut.start():]:
        return f'{scheme}://[redacted]'
    rest = rest[:cut.start()] if cut else rest
    return f"{scheme}://{rest.rsplit('@', 1)[-1]}"


def redact_url(url: str) -> str:
    """For a stored address: the whole string is one URL, spaces included."""
    return _clean_url(url) if re.match(r'[A-Za-z][A-Za-z0-9+.-]*://', url) else url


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
    def unreadable_dir(error):
        out['unreadable'].append(str(Path(error.filename).relative_to(source)))
    for base, dirs, names in os.walk(source, onerror=unreadable_dir):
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


_DEADLINE: float | None = None  # monotonic time by which every git call must be finished


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_SSH')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1', GIT_ASKPASS='true', SSH_ASKPASS='true', SSH_ASKPASS_REQUIRE='never',
               GCM_INTERACTIVE='never', GIT_LITERAL_PATHSPECS='1',
               GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=8')
    return env


def _signal_group(proc: subprocess.Popen, sig: int) -> None:
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _stop(proc: subprocess.Popen) -> None:
    """SIGTERM git (it removes its own lock), then SIGKILL its whole process group."""
    try:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=2)
    except (subprocess.TimeoutExpired, ProcessLookupError):
        pass
    _signal_group(proc, signal.SIGKILL)  # helpers such as git-remote-http or ssh
    try:
        proc.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        if pipe:
            pipe.close()
    proc.wait()


def _run(cwd: Path, *args: str, timeout: float = 60, check: bool = True, inp: str | None = None):
    if _DEADLINE is not None:
        timeout = min(timeout, _DEADLINE - time.monotonic())
    if timeout <= 0:
        raise RuntimeError('git timed out (out of time)')
    cmd = ['git', '-C', str(cwd), '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null',
           '-c', 'core.askPass=true', *args]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if inp is not None else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=_env(),
                                start_new_session=True)
    except OSError as exc:
        raise RuntimeError(f'cannot run git: {exc}') from exc
    try:
        out, err = proc.communicate(None if inp is None else os.fsencode(inp), timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop(proc)
        raise RuntimeError(f'git {args[0]} timed out') from None
    _signal_group(proc, signal.SIGKILL)  # nothing may outlive the call
    # Not 'replace': a changed name handed back to git (`rm --cached` of a secret) would match nothing.
    out, err = (raw.decode(sys.getfilesystemencoding(), 'surrogateescape') for raw in (out, err))
    done = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    if check and done.returncode:
        raise RuntimeError(redact(err.strip() or out.strip()))
    return done


def set_deadline(deadline: float | None) -> None:
    """Bound every later git call to this time.monotonic() value (None removes the bound)."""
    global _DEADLINE
    _DEADLINE = deadline


def _git(project: Path, *args: str, **kw) -> str:
    return _run(project, *args, **kw).stdout.strip()


def _names(project: Path, *args: str) -> list[str]:
    """The NUL-separated entries of a git command run with -z, exactly as git holds them."""
    return [n for n in _run(project, *args).stdout.split('\0') if n]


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


def _require_local_identity(project: Path) -> None:
    for key in ('user.name', 'user.email'):
        if not _git(project, 'config', '--local', '--get', key, check=False):
            raise ValueError(f'{project.name} has no local {key}; run: python3 scripts/project_repo.py init --project {project.name}')


def _has_git(path: Path) -> bool:
    try:
        return (path / '.git').exists()
    except OSError:
        return False


def nested_repos(project: Path) -> list[str]:
    found = []
    for base, dirs, _ in os.walk(project):
        keep = []
        for d in sorted(dirs):
            path = Path(base) / d
            if d in SKIP_DIRS or _is_secret(d) or path.is_symlink():
                continue
            if _has_git(path):
                found.append(path.relative_to(project).as_posix())
            else:
                keep.append(d)
        dirs[:] = keep
    return sorted(found)


def _link_info(project: Path, rel: str) -> dict:
    remote = _run(project / rel, 'remote', 'get-url', 'origin', check=False).stdout.strip()
    commit = _run(project / rel, 'rev-parse', 'HEAD', check=False).stdout.strip()
    return {'path': rel, 'remote': redact_url(remote), 'commit': commit}


def _write_if_changed(path: Path, text: str) -> None:
    if not path.exists() or _read(path) != text:
        path.write_text(text, encoding='utf-8', errors='surrogateescape')


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8', errors='surrogateescape')


def _escape(path: str) -> str:
    return re.sub(r'([\\*?\[\] !#])', r'\\\1', path)


def _in_experiments(rel: str) -> bool:
    """In an experiments folder of a case or of market research, where signup exports land."""
    parts = Path(rel).parts[:-1]
    return any(part == 'experiments' and ('market_research' in parts[:i] or (i > 1 and parts[i - 2] == 'cases'))
               for i, part in enumerate(parts))


def raw_exports(project: Path) -> list[str]:
    """JSON files in experiment folders that list email addresses. They are never saved."""
    found = []
    for base, dirs, names in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not _is_secret(d) and not (Path(base) / d).is_symlink()
                         and not _has_git(Path(base) / d))
        for name in sorted(names):
            path = Path(base) / name
            rel = path.relative_to(project).as_posix()
            if not name.lower().endswith(('.json', '.jsonl', '.ndjson')) or not _in_experiments(rel) or path.is_symlink():
                continue
            try:
                if path.stat().st_size <= MAX_BYTES and EMAIL_VALUE.search(path.read_bytes()):
                    found.append(rel)
            except OSError:
                continue  # an unreadable file is refused when it is staged
    return found


def _refresh_links(project: Path) -> None:
    repos = nested_repos(project)
    exports = raw_exports(project)
    block = '\n'.join([BEGIN, *STATIC_IGNORE, *(f'/{_escape(r)}/' for r in repos),
                       *(f'/{_escape(e)}' for e in exports if '\n' not in e), END]) + '\n'
    gi = project / '.gitignore'
    old = _read(gi) if gi.exists() else ''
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
        _run(project, 'rm', '-r', '-f', '--cached', '-q', '--ignore-unmatch', '--', rel)
    _unstage(project, _tracked_exports(project, exports))


def _staged(project: Path) -> list[str]:
    return _names(project, 'diff', '--cached', '--name-only', '-z', '--diff-filter=AMT', '--no-renames')


def _drop_gitlinks(project: Path) -> None:
    for line in _names(project, 'ls-files', '-s', '-z'):
        if line.startswith('160000'):
            _run(project, 'rm', '--cached', '-q', '-f', '--', line.split('\t', 1)[1])


def _tracked_exports(project: Path, exports: list[str]) -> list[str]:
    return [n for n in _names(project, 'ls-files', '-z') if n in exports or _is_sheet_export(n)]


def _is_sheet_export(name: str) -> bool:
    return name.lower().endswith(SHEETS) and _in_experiments(name)


def _unstage(project: Path, names: list[str]) -> None:
    for name in names:
        _run(project, 'rm', '--cached', '-q', '-f', '--', name)


def _is_secret_path(name: str) -> bool:
    return any(_is_secret(part) for part in Path(name).parts)


def _unstage_secrets(project: Path) -> None:
    """Ignore rules can be overridden; the whole index must never hold a secret."""
    names = [n for n in _names(project, 'ls-files', '-z') if _is_secret_path(n)]
    _unstage(project, names)
    left = [n for n in _names(project, 'ls-files', '-z') if _is_secret_path(n)]
    if left:
        raise ValueError('refusing to commit secret files: ' + ', '.join(map(printable, left)))


def exposed_secrets(project: Path) -> list[str]:
    """Secret-named files that are visible to git, i.e. not protected by an ignore rule."""
    return sorted(n for n in _names(Path(project), 'ls-files', '-z', '--others', '--exclude-standard') if _is_secret_path(n))


def _unreadable_dirs(project: Path) -> list[str]:
    bad = []
    for base, dirs, _ in os.walk(project, onerror=lambda e: bad.append(str(Path(e.filename).relative_to(project)))):
        # never saved, so never a reason to refuse: secrets and nested repositories
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not _is_secret(d)
                   and not (Path(base) / d).is_symlink() and not _has_git(Path(base) / d)]
    return sorted(bad)


def save(project: Path, message: str, deadline: float | None = None) -> str | None:
    """Commit all changes; `deadline` is a time.monotonic() value for the whole call."""
    previous = _DEADLINE
    set_deadline(min(d for d in (deadline, previous) if d is not None) if (deadline or previous) else None)
    try:
        return _save(project, message)
    except OSError as exc:
        raise RuntimeError(f'cannot write project files: {exc}') from exc
    finally:
        set_deadline(previous)


def _save(project: Path, message: str) -> str | None:
    project = _verify(project)
    _require_local_identity(project)
    if (project / '.git/index.lock').exists():
        raise RuntimeError(f'{project / ".git/index.lock"} exists. Delete it if no git command is running, then retry.')
    unreadable = _unreadable_dirs(project)
    if unreadable:
        raise ValueError('refusing to save, folders cannot be read: ' + ', '.join(map(printable, unreadable)))
    _refresh_links(project)
    _run(project, 'add', '-A')
    _unstage_secrets(project)
    _unstage(project, _tracked_exports(project, raw_exports(project)))  # a nested ignore file can override the rules
    _drop_gitlinks(project)
    bad = []
    for name in _staged(project):
        path = project / name
        if path.is_symlink():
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
        raise ValueError('refusing to commit: ' + ', '.join(map(printable, bad)))
    if _run(project, 'diff', '--cached', '--quiet', check=False).returncode == 0:
        return None
    _run(project, 'commit', '-q', '-m', message)
    return _git(project, 'rev-parse', 'HEAD')


def init_repo(project: Path) -> bool:
    """Create the repository. For an existing one, repair local settings and return False."""
    project = Path(project).resolve()
    existing = (project / '.git').exists()
    name, email = _identity()
    if not existing:
        _run(project, 'init', '-q', '-b', 'main')
    try:
        _verify(project)  # never write config through a damaged .git into an outer repository
    except ValueError:
        raise ValueError(f'{project.name}: its .git folder is damaged and git does not use it; restore it from a copy. Nothing was changed.') from None
    _configure(project, name, email)
    if existing:
        return False
    save(project, 'chore: initial project snapshot')
    return True


def _configure(repo: Path, name: str, email: str) -> None:
    _run(repo, 'config', 'core.fsync', 'all')
    _run(repo, 'config', 'user.name', name)
    _run(repo, 'config', 'user.email', email)


@contextlib.contextmanager
def creation_lock(workspace: Path, root: Path | None = None):
    """Let one command at a time create a project, so another finds it complete and not half-written.

    The lock is on the projects/ folder itself and leaves no file. Do not nest it; other workspaces need none."""
    projects = ((root or ROOT) / 'projects').resolve()
    if projects not in Path(workspace).resolve().parents:
        yield
        return
    projects.mkdir(parents=True, exist_ok=True)
    handle = os.open(projects, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)  # also releases the lock


@contextlib.contextmanager
def creating(workspace: Path, root: Path | None = None):
    """Run a command that may create a project under the lock, then give a new project its repository."""
    with creation_lock(workspace, root):
        created = new_project(workspace, root)
        yield
    ensure_repository(created)


def new_project(workspace: Path, root: Path | None = None) -> Path | None:
    """The folder projects/<slug> of a workspace that a command is about to create; None when nothing new starts there.

    Ask before the command writes anything. Only a missing or empty folder is new: an existing project keeps its
    state. A workspace outside projects/, or in a shared folder such as _archive, is no project."""
    projects = ((root or ROOT) / 'projects').resolve()
    resolved = Path(workspace).resolve()
    if projects not in resolved.parents:
        return None
    folder = projects / resolved.relative_to(projects).parts[0]
    if folder.name.startswith(('_', '.')):
        return None
    try:
        return None if any(folder.iterdir()) else folder
    except FileNotFoundError:
        return folder
    except OSError:
        return None


def ensure_repository(created: Path | None) -> None:
    """Give the project that this command created (see `new_project`) its repository; never fail the command.

    A repository that is already there, or that another process makes meanwhile, is never touched or deleted.
    After a refused first save it stays, and the session hooks try again."""
    if created is None or os.path.lexists(created / '.git'):
        return
    try:
        if not _add_repository(created):
            return
    except (ValueError, RuntimeError, OSError) as exc:
        if not os.path.lexists(created / '.git'):
            print(f'warning: no project repository created: {printable(redact(str(exc)), keep=chr(10))}', file=sys.stderr)
        return
    try:
        save(created, 'chore: initial project snapshot')
    except (ValueError, RuntimeError, OSError) as exc:
        busy = isinstance(exc, RuntimeError) and 'index.lock' in str(exc)
        if not busy and not _has_commit(created):  # otherwise another process is saving, or has saved, the project
            print(f'warning: the repository of {printable(created.name)} exists, but nothing is saved in it yet: '
                  f'{printable(redact(str(exc)), keep=chr(10))}. It is tried again at the next session.', file=sys.stderr)


def _add_repository(project: Path) -> bool:
    """Make the repository beside the project, then move it in with one rename; False if one is there by then."""
    name, email = _identity()
    with tempfile.TemporaryDirectory(prefix='.new-repository-', dir=project.parent) as place:
        _run(Path(place), 'init', '-q', '-b', 'main')
        _configure(_verify(Path(place)), name, email)
        try:
            os.rename(Path(place) / '.git', project / '.git')  # fails when another repository is there
        except OSError:
            if os.path.lexists(project / '.git'):
                return False
            raise
    return True


def _has_commit(project: Path) -> bool:
    try:
        return _run(project, 'rev-parse', '-q', '--verify', 'HEAD', check=False).returncode == 0
    except RuntimeError:
        return False


def has_remote(project: Path) -> bool:
    return bool(_run(project, 'remote', check=False).stdout.strip())


def autopush(project: Path) -> bool:
    return _run(project, 'config', '--local', '--get', 'strategist.autopush', check=False).stdout.strip() == 'true'


def secrets_in_history(project: Path) -> list[str]:
    """Secret-named paths and signup exports in any commit reachable from HEAD (names only).

    Local tracking refs say nothing about what a remote holds, so nothing is excluded.
    """
    names = _names(Path(project), '-c', 'log.showRoot=true', 'log', '--diff-merges=separate', '--no-renames', '--name-only', '--format=', '-z', 'HEAD')
    exports = raw_exports(Path(project))
    return sorted({n for n in names if _is_secret_path(n) or _is_sheet_export(n) or n in exports})


PUSH_REASONS = [
    ('file too large for the server', ('http 413', 'error: 413', 'too large', 'file size limit', 'gh001', 'exceeds maximum allowed size', 'exceeded its size limit')),
    ('rejected because the remote has newer commits', ('(fetch first)', 'non-fast-forward')),
    ('the server refused the push; run git push in the project folder to see why', ('[remote rejected]',)),
    ('file too large for the server', ('exceeds',)),
    ('the remote address is not valid', ('url rejected', 'bad/illegal format')),
    ('could not reach the server', ('could not resolve host', 'could not connect', 'connection refused', 'connection timed out',
                                    'network is unreachable', 'failed to connect', 'unable to connect')),
    ('login needed or refused', ('authentication failed', 'permission denied', 'could not read username',
                                 'could not read password', 'terminal prompts disabled', 'invalid username', ' 401', ' 403')),
    ('repository not found', ('not found', 'does not appear to be a git repository', ' 404')),
]


def push_reason(returncode: int, stderr: str) -> str:
    """A fixed reason in our own words; nothing from git's text or from a URL is returned."""
    text = re.sub(r'exceed the [\d.]+ ?[kmgt]i?b limit', 'file size limit', stderr.lower())  # GitLab; not a rule on characters
    for reason, needles in PUSH_REASONS:
        if any(n in text for n in needles):
            return reason
    return f'git push failed (exit {returncode}); run git push in the project folder to see why'


def push(project: Path, timeout: float = 10) -> str:
    project = _verify(project)
    if not autopush(project):
        return 'off'
    if not has_remote(project):
        return 'failed: no remote configured'
    if 'origin' not in _git(project, 'remote').splitlines():
        return 'failed: no remote is named origin'
    try:
        leaked = secrets_in_history(project)
        if leaked:
            return 'failed: history contains secret files or signup exports (' + ', '.join(map(printable, leaked[:5])) + '); not pushing. The project history holds them and is never rewritten; deal with that first (names only shown)'
        proc = _run(project, 'push', 'origin', 'HEAD', timeout=timeout, check=False)
    except RuntimeError as exc:
        return 'failed: timed out' if 'timed out' in str(exc) else 'failed: could not run git'
    if proc.returncode:
        return 'failed: ' + push_reason(proc.returncode, proc.stderr)
    return 'pushed'


def status_line(project: Path) -> str:
    project = Path(project)
    last = _git(project, 'log', '-1', '--format=%h %cs %s', check=False) or 'no commits'
    dirty = len(_git(project, 'status', '--porcelain', check=False).splitlines())
    remote = redact_url(_git(project, 'remote', 'get-url', 'origin', check=False)) or 'none'
    return printable(f'{project.name}: last {last}; {dirty} uncommitted; remote {remote}; autopush {"on" if autopush(project) else "off"}')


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
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')  # a terminal without UTF-8 must not stop the report
    if args.cmd == 'check':
        if not Path(args.source).is_dir():
            print(f'source folder not found: {args.source}', file=sys.stderr)
            return 2
        result = scan(Path(args.source))
        print(f"{result['files']} files scanned")
        for key in ('zeroed', 'unreadable'):
            for rel in result[key]:
                print(f'{key.upper()}: {printable(rel)}')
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
    except (ValueError, RuntimeError, OSError) as exc:
        print(printable(redact(str(exc)), keep='\n'), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
