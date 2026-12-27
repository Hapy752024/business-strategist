import json
import os
import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from project_repo import init_repo, push, save, scan, zeroed  # noqa: E402

HOOK = ROOT / '.claude/hooks/project_save.py'


def git(path, *args):
    return subprocess.run(['git', '-C', str(path), *args], capture_output=True, text=True, check=True).stdout.strip()


def make_identity_repo(path, name='Test Person', email='test@example.invalid'):
    path.mkdir(parents=True, exist_ok=True)
    git(path, 'init', '-q')
    if name:
        git(path, 'config', 'strategist.projectName', name)
        git(path, 'config', 'strategist.projectEmail', email)
    return path


@pytest.fixture(autouse=True)
def isolated_git(tmp_path, monkeypatch):
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('STRATEGIST_CONFIG_REPO', str(make_identity_repo(tmp_path / 'config-repo')))


@pytest.fixture
def no_project_identity(tmp_path, monkeypatch):
    monkeypatch.setenv('STRATEGIST_CONFIG_REPO', str(make_identity_repo(tmp_path / 'bare-config', name='')))


def project(tmp_path, slug='demo'):
    p = tmp_path / 'root' / 'projects' / slug
    p.mkdir(parents=True)
    (p / 'a.md').write_text('hello')
    (p / '.env.local').write_text('SECRET=1')
    (p / 'node_modules').mkdir()
    (p / 'node_modules/x.js').write_text('x')
    return p


def website(path, remote='https://user:token@example.invalid/org/site.git'):
    path.mkdir(parents=True)
    git(path, 'init', '-q')
    git(path, 'remote', 'add', 'origin', remote)
    (path / 'index.html').write_text('<p>hi</p>')
    git(path, 'add', '-A')
    git(path, '-c', 'user.name=w', '-c', 'user.email=w@example.invalid', 'commit', '-qm', 'site')
    return path


@pytest.fixture
def repo(tmp_path):
    p = project(tmp_path)
    assert init_repo(p)
    return p


def run_hook(p, event='SessionStart'):
    env = {**os.environ, 'CLAUDE_PROJECT_DIR': str(p.parent.parent)}
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({'hook_event_name': event}),
                       capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def session_start_text(p):
    out = run_hook(p)
    return json.loads(out)['hookSpecificOutput']['additionalContext'] if out else ''


def test_scan_reports_zeroed_but_not_empty_files(tmp_path):
    (tmp_path / 'bad.json').write_bytes(b'\0' * 50)
    (tmp_path / 'project.lock').write_bytes(b'')
    (tmp_path / 'ok.md').write_text('hi')
    (tmp_path / 'node_modules').mkdir()
    (tmp_path / 'node_modules/z.json').write_bytes(b'\0' * 5)
    (tmp_path / '.env.local').write_bytes(b'\0' * 5)
    result = scan(tmp_path)
    assert result['zeroed'] == ['bad.json'] and result['files'] == 3 and result['unreadable'] == []


def test_zeroed_stops_at_first_other_byte(tmp_path):
    f = tmp_path / 'f'
    f.write_bytes(b'\0' * 200000 + b'x')
    assert not zeroed(f)
    f.write_bytes(b'\0' * 200000)
    assert zeroed(f)
    f.write_bytes(b'')
    assert not zeroed(f)


def test_save_refuses_zeroed_files_and_keeps_history(repo):
    head = git(repo, 'rev-parse', 'HEAD')
    (repo / 'a.md').write_bytes(b'\0' * 50)
    with pytest.raises(ValueError, match='a.md'):
        save(repo, 'x')
    assert git(repo, 'rev-parse', 'HEAD') == head
    assert git(repo, 'diff', '--cached', '--name-only') == ''


def test_save_refuses_files_over_50_mb(repo):
    with (repo / 'big.bin').open('wb') as f:
        f.truncate(51 * 1024 * 1024)
        f.seek(0)
        f.write(b'x')
    with pytest.raises(ValueError, match='big.bin'):
        save(repo, 'x')


def test_unchanged_project_returns_none_and_change_returns_commit(repo):
    assert save(repo, 'x') is None
    (repo / 'b.md').write_text('b')
    assert save(repo, 'add b') == git(repo, 'rev-parse', 'HEAD')


def test_secrets_dependencies_and_website_are_not_committed(tmp_path):
    p = project(tmp_path)
    website(p / 'digital-assets/website')
    assert init_repo(p)
    files = git(p, 'ls-files').splitlines()
    assert 'a.md' in files and 'linked-repos.json' in files
    assert not [f for f in files if '.env' in f or 'node_modules' in f or f.startswith('digital-assets/website')]
    assert 'token' not in (p / 'linked-repos.json').read_text()
    link = json.loads((p / 'linked-repos.json').read_text())[0]
    assert link['path'] == 'digital-assets/website' and link['commit']
    assert git(p, 'ls-files', '-s').count('160000') == 0
    assert git(p, 'config', 'core.fsync') == 'all'


def test_signup_exports_in_smoke_test_runs_are_never_saved(repo):
    folder = repo / 'business/cases/a/market_research/runs/r1/experiments/smoke/exports'
    folder.mkdir(parents=True)
    for name in ('a.csv', 'b.TSV', 'c.xlsx', 'd.xls', 'result.json'):
        (folder / name).write_text('ana@example.com')
    (repo / 'strategy/experiments').mkdir(parents=True)
    (repo / 'strategy/experiments/plan.csv').write_text('x')
    (repo / 'economics.csv').write_text('month')
    save(repo, 'x')
    names = tracked(repo)
    assert [n for n in names if 'experiments/' in n] == [
        'business/cases/a/market_research/runs/r1/experiments/smoke/exports/result.json', 'strategy/experiments/plan.csv']
    assert 'economics.csv' in names


def test_website_cloned_after_init_is_ignored_and_untracked_at_next_save(repo):
    (repo / 'web').mkdir()
    (repo / 'web/page.html').write_text('copied before the clone')
    save(repo, 'copy')
    assert 'web/page.html' in git(repo, 'ls-files')
    (repo / 'web/.git').mkdir()  # the folder became its own repository
    git(repo / 'web', 'init', '-q')
    save(repo, 'after clone')
    assert not [f for f in git(repo, 'ls-files').splitlines() if f.startswith('web/')]
    assert git(repo, 'ls-files', '-s').count('160000') == 0
    assert (repo / 'web/page.html').exists()


def test_push_is_off_until_approved_and_start_warns(repo):
    assert push(repo) == 'off'
    assert 'demo has no copy outside this computer' in session_start_text(repo)


def test_push_to_local_bare_remote_and_failure_hides_credentials(repo, tmp_path):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'config', 'strategist.autopush', 'true')
    assert push(repo) == 'pushed'
    assert git(bare, 'rev-parse', 'main') == git(repo, 'rev-parse', 'HEAD')
    assert 'has no copy' not in session_start_text(repo)
    git(repo, 'remote', 'set-url', 'origin', 'https://user:token@127.0.0.1:9/x.git')
    result = push(repo, timeout=5)
    assert result.startswith('failed:') and 'token' not in result


def test_identity_is_required_and_not_borrowed(tmp_path, no_project_identity):
    with pytest.raises(ValueError, match='strategist.projectEmail'):
        init_repo(project(tmp_path))
    assert not (tmp_path / 'root/projects/demo/.git').exists()


def test_init_repo_uses_configured_identity_and_skips_existing(repo):
    assert git(repo, 'log', '-1', '--format=%an <%ae>') == 'Test Person <test@example.invalid>'
    assert init_repo(repo) is False


def test_save_never_uses_the_outer_repository(tmp_path):
    outer = tmp_path / 'outer'
    outer.mkdir()
    git(outer, 'init', '-q')
    inner = outer / 'projects/p'
    inner.mkdir(parents=True)
    (inner / 'a.md').write_text('x')
    with pytest.raises(ValueError, match='not a repository'):
        save(inner, 'x')
    assert git(outer, 'status', '--porcelain') == '?? projects/'
    with pytest.raises(ValueError, match='not a repository'):
        save(project(tmp_path / 'elsewhere'), 'x')


def test_hook_saves_others_when_one_project_is_damaged_and_exits_zero(tmp_path):
    good, bad = project(tmp_path, 'good'), project(tmp_path, 'bad')
    init_repo(good), init_repo(bad)
    (good / 'new.md').write_text('new')
    (bad / 'a.md').write_bytes(b'\0' * 9)
    text = session_start_text(good)
    assert 'bad: NOT saved' in text and 'a.md' in text
    assert 'new.md' in git(good, 'ls-files')


def test_hook_skips_project_with_pending_publication(tmp_path):
    a, b = project(tmp_path, 'a'), project(tmp_path, 'b')
    init_repo(a), init_repo(b)
    for p, rel in ((a, 'history'), (b, 'business-analysis/history')):
        (p / rel).mkdir(parents=True)
        (p / rel / 'pending.json').write_text('{}')
        (p / 'new.md').write_text('new')
    text = session_start_text(a)
    assert 'a: skipped' in text and 'b: skipped' in text
    assert 'new.md' not in git(a, 'ls-files') and 'new.md' not in git(b, 'ls-files')


def test_hook_session_end_is_silent_but_saves(repo):
    (repo / 'late.md').write_text('late')
    assert run_hook(repo, 'SessionEnd') == ''
    assert 'late.md' in git(repo, 'ls-files')


def test_settings_register_both_events_with_30s_timeout():
    hooks = json.loads((ROOT / '.claude/settings.json').read_text())['hooks']
    start = [e for e in hooks['SessionStart'] if 'project_save.py' in e['hooks'][0]['command']]
    end = hooks['SessionEnd']
    assert start[0]['matcher'] == 'startup|resume' and hooks['SessionStart'][0]['matcher'] == 'compact'
    assert start[0]['hooks'][0]['timeout'] == 30 and end[0]['hooks'][0]['timeout'] == 30


def test_check_cli_exits_1_on_damage(tmp_path):
    (tmp_path / 'bad.json').write_bytes(b'\0' * 5)
    cmd = [sys.executable, str(ROOT / 'scripts/project_repo.py'), 'check', '--source', str(tmp_path)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 1
    (tmp_path / 'bad.json').write_text('{}')
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0


def load_init_project():
    sys.path.insert(0, str(ROOT / 'scripts/evidence_scout'))
    spec = spec_from_file_location('init_project_under_test', ROOT / 'scripts/evidence_scout/init_project.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_init(monkeypatch, capsys, module, workspace):
    monkeypatch.setattr(sys, 'argv', ['init_project.py', '--project', 'Demo', '--workspace', str(workspace)])
    assert module.main() == 0
    return capsys.readouterr()


def test_init_project_creates_repository_at_project_level_under_projects(tmp_path, monkeypatch, capsys):
    module = load_init_project()
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    out = run_init(monkeypatch, capsys, module, tmp_path / 'projects/demo/business-analysis')
    json.loads(out.out)
    assert (tmp_path / 'projects/demo/.git').is_dir()
    assert not (tmp_path / 'projects/demo/business-analysis/.git').exists()
    assert git(tmp_path / 'projects/demo', 'rev-parse', '--show-toplevel') == str(tmp_path / 'projects/demo')


def test_init_project_leaves_other_workspaces_alone(tmp_path, monkeypatch, capsys):
    module = load_init_project()
    monkeypatch.setattr(module, 'ROOT', tmp_path / 'repo')
    run_init(monkeypatch, capsys, module, tmp_path / 'elsewhere/demo')
    assert not (tmp_path / 'elsewhere/demo/.git').exists()


def test_init_project_warns_without_identity_and_keeps_stdout_json(tmp_path, monkeypatch, capsys, no_project_identity):
    module = load_init_project()
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    out = run_init(monkeypatch, capsys, module, tmp_path / 'projects/demo')
    json.loads(out.out)
    assert 'strategist.projectEmail' in out.err
    assert not (tmp_path / 'projects/demo/.git').exists()


# ---- review round 1 -------------------------------------------------------
import shutil  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: E402

import project_repo  # noqa: E402


def slow_git_shim(tmp_path, monkeypatch, slow_on='add'):
    """A git on PATH that hangs on one subcommand, to prove deadlines are enforced."""
    real = shutil.which('git')
    shim = tmp_path / 'shim'
    shim.mkdir(exist_ok=True)
    (shim / 'git').write_text(f'#!/bin/bash\ncase " $* " in *" {slow_on} "*) exec sleep 30;; esac\nexec {real} "$@"\n')
    (shim / 'git').chmod(0o755)
    monkeypatch.setenv('PATH', f'{shim}:{os.environ["PATH"]}')


def tracked(p):
    return git(p, 'ls-files').splitlines()


def test_nested_gitignore_cannot_reinclude_secrets(repo):
    (repo / 'app/.secrets').mkdir(parents=True)
    (repo / 'app/.gitignore').write_text('!.env.production\n!.secrets\n')
    (repo / 'app/.env.production').write_text('K=1')
    (repo / 'app/.secrets/k').write_text('k')
    (repo / 'app/ok.md').write_text('ok')
    save(repo, 'x')
    files = tracked(repo)
    assert 'app/ok.md' in files
    assert not [f for f in files if '.env' in f or '.secrets' in f]


def test_root_override_and_already_staged_secrets_are_unstaged(repo):
    with (repo / '.gitignore').open('a') as f:
        f.write('!.env*\n')
    (repo / '.env.local').write_text('K=1')
    git(repo, 'add', '-f', '.env.local')
    (repo / 'b.md').write_text('b')
    save(repo, 'x')
    assert tracked(repo) == ['.gitignore', 'a.md', 'b.md'] or '.env.local' not in tracked(repo)
    assert '.env.local' not in git(repo, 'ls-tree', '-r', '--name-only', 'HEAD')
    assert '.env.local' in project_repo.exposed_secrets(repo)
    assert '.env.local' in session_start_text(repo)


def test_slow_git_is_stopped_at_the_hook_budget_and_session_still_reports(tmp_path, monkeypatch):
    p = project(tmp_path)
    init_repo(p)
    (p / 'new.md').write_text('n')
    slow_git_shim(tmp_path, monkeypatch)
    monkeypatch.setenv('STRATEGIST_HOOK_BUDGET', '3')
    started = time.monotonic()
    text = session_start_text(p)
    assert time.monotonic() - started < 12
    assert 'demo' in text and ('timed out' in text or 'out of time' in text)


def test_stale_index_lock_is_named_not_deleted(repo):
    lock = repo / '.git/index.lock'
    lock.write_text('')
    (repo / 'new.md').write_text('n')
    with pytest.raises(RuntimeError, match='index.lock'):
        save(repo, 'x')
    assert lock.exists()


def test_renamed_and_grown_file_is_size_checked(repo):
    with (repo / 'log.txt').open('wb') as f:
        f.write(b'a\n' * (45 * 1024 * 1024 // 2))
    save(repo, 'big but allowed')
    (repo / 'log.txt').rename(repo / 'log2.txt')
    with (repo / 'log2.txt').open('ab') as f:
        f.write(b'a\n' * (8 * 1024 * 1024 // 2))
    with pytest.raises(ValueError, match='log2.txt'):
        save(repo, 'x')


def test_timeout_and_missing_git_become_runtime_errors(repo, tmp_path, monkeypatch):
    slow_git_shim(tmp_path, monkeypatch, slow_on='status')
    with pytest.raises(RuntimeError, match='timed out'):
        project_repo._run(repo, 'status', timeout=0.5)
    empty = tmp_path / 'empty'
    empty.mkdir()
    monkeypatch.setenv('PATH', str(empty))
    with pytest.raises(RuntimeError):
        project_repo._run(repo, 'status')


def test_init_project_survives_missing_git(tmp_path, monkeypatch, capsys):
    module = load_init_project()
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    empty = tmp_path / 'empty'
    empty.mkdir()
    monkeypatch.setenv('PATH', str(empty))
    out = run_init(monkeypatch, capsys, module, tmp_path / 'projects/demo')
    json.loads(out.out)
    assert 'warning' in out.err


def test_hook_lists_projects_without_repository(tmp_path):
    p = project(tmp_path, 'norepo')
    (p.parent / '_infra').mkdir()
    (p.parent / '.hidden').mkdir()
    text = session_start_text(p)
    assert 'norepo has no copy outside this computer (no repository; run project_repo.py init --project norepo)' in text
    assert '_infra' not in text and '.hidden' not in text
    assert not (p / '.git').exists()


@pytest.mark.skipif(os.geteuid() == 0, reason='root ignores permissions')
def test_unreadable_folder_is_reported_and_blocks_save(repo):
    locked = repo / 'locked'
    locked.mkdir()
    (locked / 'z.json').write_bytes(b'\0' * 9)
    locked.chmod(0)
    try:
        assert scan(repo)['unreadable'] == ['locked']
        with pytest.raises(ValueError, match='locked'):
            save(repo, 'x')
    finally:
        locked.chmod(0o755)


def test_check_fails_for_missing_source(tmp_path):
    cmd = [sys.executable, str(ROOT / 'scripts/project_repo.py'), 'check', '--source', str(tmp_path / 'nope')]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode != 0


def test_git_environment_cannot_prompt(monkeypatch):
    monkeypatch.setenv('GIT_SSH_COMMAND', 'ssh -o BatchMode=no')
    monkeypatch.setenv('GIT_ASKPASS', '/tmp/x-asker')
    env = project_repo._env()
    assert env['GIT_ASKPASS'] != '/tmp/x-asker' and env['SSH_ASKPASS'] == env['GIT_ASKPASS']
    assert 'BatchMode=yes' in env['GIT_SSH_COMMAND'] and 'BatchMode=no' not in env['GIT_SSH_COMMAND']
    assert env['GCM_INTERACTIVE'] == 'never'


def test_push_never_runs_askpass_when_server_asks_for_login(repo, tmp_path, monkeypatch):
    class Deny(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(401)
            self.send_header('WWW-Authenticate', 'Basic realm="x"')
            self.end_headers()
        do_POST = do_GET

        def log_message(self, *a):
            pass
    server = HTTPServer(('127.0.0.1', 0), Deny)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    marker = tmp_path / 'asked'
    asker = tmp_path / 'asker.sh'
    asker.write_text(f'#!/bin/sh\ntouch {marker}\necho x\n')
    asker.chmod(0o755)
    monkeypatch.setenv('GIT_ASKPASS', str(asker))
    git(repo, 'remote', 'add', 'origin', f'http://127.0.0.1:{server.server_port}/r.git')
    git(repo, 'config', 'strategist.autopush', 'true')
    try:
        assert push(repo, timeout=8).startswith('failed')
    finally:
        server.shutdown()
    assert not marker.exists()


def test_cloned_project_needs_identity_and_init_repairs_it(repo, tmp_path):
    clone = tmp_path / 'clone'
    git(tmp_path, 'clone', '-q', str(repo), str(clone))
    (clone / 'n.md').write_text('n')
    with pytest.raises(ValueError, match='init'):
        save(clone, 'x')
    assert init_repo(clone) is False
    assert git(clone, 'config', 'core.fsync') == 'all'
    assert save(clone, 'x')
    assert git(clone, 'log', '-1', '--format=%ae') == 'test@example.invalid'


@pytest.mark.parametrize('url, leaked', [
    ('https://user:p@ss/w0rd@host.invalid/x.git', ['ss', 'w0rd', 'user']),
    ('https://host.invalid/x.git?token=abc123', ['abc123']),
    ('https://user:tok@host.invalid/x.git?a=1#frag', ['tok', 'a=1', 'frag', 'user']),
    ("fatal: unable to access 'https://u:secretpw@host.invalid/x.git/': boom", ['secretpw']),
])
def test_redact_removes_userinfo_and_query(url, leaked):
    out = project_repo.redact(url)
    assert not [x for x in leaked if x in out], out
    assert 'host.invalid' in out or 'w0rd' in url


def test_nested_repo_with_glob_characters_and_no_commits(repo):
    (repo / 'w[1]').mkdir()
    git(repo / 'w[1]', 'init', '-q')
    (repo / 'w[1]/f.txt').write_text('f')
    (repo / 'ok.md').write_text('ok')
    save(repo, 'x')
    assert 'ok.md' in tracked(repo) and not [f for f in tracked(repo) if f.startswith('w')]


# ---- review round 2 -------------------------------------------------------
def alive(pid):
    try:
        state = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0]
    except OSError:
        return False
    return state != 'Z'


def test_stopped_git_takes_its_children_with_it(repo, tmp_path, monkeypatch):
    real = shutil.which('git')
    shim = tmp_path / 'shim'
    shim.mkdir()
    pidfile = tmp_path / 'child.pid'
    (shim / 'git').write_text(f'#!/bin/bash\ncase " $* " in *" add "*) sleep 30 & echo $! > {pidfile}; wait;; esac\nexec {real} "$@"\n')
    (shim / 'git').chmod(0o755)
    monkeypatch.setenv('PATH', f'{shim}:{os.environ["PATH"]}')
    (repo / 'n.md').write_text('n')
    started = time.monotonic()
    try:
        with pytest.raises(RuntimeError, match='timed out'):
            save(repo, 'x', deadline=time.monotonic() + 1)
        assert time.monotonic() - started < 7
        time.sleep(0.3)
        assert not alive(int(pidfile.read_text()))
    finally:
        if pidfile.exists() and alive(int(pidfile.read_text())):
            os.kill(int(pidfile.read_text()), 9)


def test_hook_reports_when_the_server_never_answers(repo, monkeypatch):
    import socket
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(5)
    port = sock.getsockname()[1]
    git(repo, 'remote', 'add', 'origin', f'http://127.0.0.1:{port}/r.git')
    git(repo, 'config', 'strategist.autopush', 'true')
    monkeypatch.setenv('STRATEGIST_HOOK_BUDGET', '4')
    started = time.monotonic()
    try:
        text = session_start_text(repo)
        assert time.monotonic() - started < 10
        assert 'demo: push failed' in text
        time.sleep(0.3)
        assert subprocess.run(['pgrep', '-f', f'127.0.0.1:{port}'], capture_output=True).returncode == 1
    finally:
        sock.close()


def test_every_git_call_in_the_hook_is_under_the_deadline(repo, tmp_path, monkeypatch):
    git(repo, 'remote', 'add', 'origin', str(tmp_path / 'nowhere.git'))
    git(repo, 'config', 'strategist.autopush', 'true')
    slow_git_shim(tmp_path, monkeypatch, slow_on='remote')
    monkeypatch.setenv('STRATEGIST_HOOK_BUDGET', '3')
    started = time.monotonic()
    session_start_text(repo)
    assert time.monotonic() - started < 10


def test_init_repo_cannot_repair_through_a_damaged_git_dir(tmp_path):
    outer = tmp_path / 'outer'
    outer.mkdir()
    git(outer, 'init', '-q')
    before = (outer / '.git/config').read_bytes()
    inner = outer / 'projects/p'
    (inner / '.git').mkdir(parents=True)
    (inner / '.git/HEAD').write_text('')
    with pytest.raises(ValueError, match='damaged'):
        init_repo(inner)
    assert (outer / '.git/config').read_bytes() == before


@pytest.mark.skipif(os.geteuid() == 0, reason='root ignores permissions')
def test_unreadable_secret_folder_and_linked_website_folder_do_not_block_save(repo):
    (repo / '.secrets').mkdir()
    site = website(repo / 'site')
    (site / 'priv').mkdir()
    (site / 'priv/x').write_text('x')
    (repo / '.secrets').chmod(0)
    (site / 'priv').chmod(0)
    (repo / 'n.md').write_text('n')
    try:
        assert save(repo, 'x')
    finally:
        (repo / '.secrets').chmod(0o755)
        (site / 'priv').chmod(0o755)


def test_staged_then_edited_folder_that_becomes_a_repository_still_saves(repo):
    (repo / 'w').mkdir()
    (repo / 'w/x.txt').write_text('one')
    git(repo, 'add', 'w/x.txt')
    (repo / 'w/x.txt').write_text('two')
    git(repo / 'w', 'init', '-q')
    (repo / 'n.md').write_text('n')
    assert save(repo, 'x')
    assert not [f for f in tracked(repo) if f.startswith('w/')]


@pytest.mark.parametrize('url, leaked', [
    ('https://h.invalid/x?token=ab@TAIL', ['TAIL', 'ab']),
    ('https://h.invalid/x?e=a@b#tok@en', ['tok', 'en', 'a@b']),
    ('https://u:pa?ss@h.invalid/x', ['pa', 'ss']),
    ('https://u:pa#ss@h.invalid/x', ['pa', 'ss']),
    ('https://u:pa/ss@h.invalid/x?q=1', ['pa', 'ss', 'q=1']),
])
def test_redact_never_leaks_part_of_a_secret(url, leaked):
    out = project_repo.redact(url)
    assert not [x for x in leaked if x in out.replace('https', '')], out


def test_redact_keeps_host_for_ordinary_credentialed_url():
    assert project_repo.redact('https://u:tok@github.invalid/o/r.git?x=1') == 'https://github.invalid/o/r.git'


def test_push_refuses_history_containing_secret_paths(repo, tmp_path):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'config', 'strategist.autopush', 'true')
    git(repo, 'add', '-f', '.env.local')
    git(repo, 'commit', '-qm', 'by hand')
    save(repo, 'x')  # unstages it again, but history keeps it
    result = push(repo)
    assert result.startswith('failed:') and '.env.local' in result and 'SECRET=1' not in result
    assert git(bare, 'for-each-ref') == ''


# ---- review round 3 -------------------------------------------------------
@pytest.mark.parametrize('user', ['u', 'u@v', 'u/v'])
@pytest.mark.parametrize('password', ['PWD', 'PW@D', 'PW/D', 'PW?D', 'PW#D'])
@pytest.mark.parametrize('tail', ['', '?q=QRY', '?q=Q@RY', '?x@QRY', '#FRG', '#F@RG', '?a=b#F@RG'])
def test_redact_table_never_leaks_any_part_of_a_secret(user, password, tail):
    url = f'https://{user}:{password}@h.invalid/r.git{tail}'
    out = project_repo.redact(url)
    for marker in ('PW', 'D', 'QRY', 'RY', 'FRG', 'RG', 'u:', 'v:'):
        assert marker not in out.replace('h.invalid', '').replace('https', '').replace('redacted', '').replace('r.git', ''), (url, out)


@pytest.mark.parametrize('url', ['https://u:p@SECRET?x@h/r', 'https://u:p@SECRET#x@h/r', 'https://u:p@SECRET/p?x@h/r'])
def test_redact_withholds_address_when_an_at_follows_query_or_fragment(url):
    assert project_repo.redact(url) == 'https://[redacted]'


def test_redact_keeps_scp_style_addresses():
    assert project_repo.redact('git@github.invalid:org/r.git') == 'git@github.invalid:org/r.git'


def test_linked_repos_json_never_holds_part_of_a_secret(tmp_path):
    p = project(tmp_path)
    website(p / 'site', remote='https://u:p@SECRET?x@h/r')
    init_repo(p)
    assert 'SECRET' not in (p / 'linked-repos.json').read_text()


def test_push_refuses_a_secret_the_new_remote_has_never_seen(repo, tmp_path):
    old, new = tmp_path / 'old.git', tmp_path / 'new.git'
    for b in (old, new):
        git(tmp_path, 'init', '-q', '--bare', str(b))
    git(repo, 'remote', 'add', 'origin', str(old))
    git(repo, 'config', 'strategist.autopush', 'true')
    git(repo, 'add', '-f', '.env.local')
    git(repo, 'commit', '-qm', 'secret')
    git(repo, 'rm', '--cached', '-q', '.env.local')
    git(repo, 'commit', '-qm', 'removed')
    git(repo, 'push', '-q', 'origin', 'HEAD')  # by hand; origin/main now tracks it
    git(repo, 'remote', 'set-url', 'origin', str(new))
    save(repo, 'x')
    result = push(repo)
    assert result.startswith('failed:') and '.env.local' in result and 'SECRET=1' not in result
    assert git(new, 'for-each-ref') == ''


def test_push_sees_secrets_in_the_root_commit_despite_user_config(tmp_path):
    p = project(tmp_path)
    git(p, 'init', '-q', '-b', 'main')
    git(p, 'config', 'user.name', 'x')
    git(p, 'config', 'user.email', 'x@example.invalid')
    git(p, 'config', 'log.showRoot', 'false')
    git(p, 'add', '-f', '.env.local')
    git(p, 'commit', '-qm', 'root with secret')
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(p, 'remote', 'add', 'origin', str(bare))
    git(p, 'config', 'strategist.autopush', 'true')
    result = push(p)
    assert result.startswith('failed:') and '.env.local' in result
    assert git(bare, 'for-each-ref') == ''


def test_push_covers_secrets_added_in_merge_commits(repo, tmp_path):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'config', 'strategist.autopush', 'true')
    git(repo, 'checkout', '-q', '-b', 'side')
    (repo / 'side.md').write_text('s')
    git(repo, 'add', 'side.md')
    git(repo, 'commit', '-qm', 'side')
    git(repo, 'checkout', '-q', 'main')
    (repo / 'main.md').write_text('m')
    git(repo, 'add', 'main.md')
    git(repo, 'commit', '-qm', 'main')
    (repo / '.env.local').write_text('K')
    git(repo, 'merge', '-q', '--no-commit', '--no-ff', 'side')
    git(repo, 'add', '-f', '.env.local')
    git(repo, 'commit', '-qm', 'merge with secret')
    assert '.env.local' in push(repo)


# ---- review round 4 -------------------------------------------------------
@pytest.mark.parametrize('mode', ['off', 'none', 'first-parent'])
def test_push_sees_merge_only_secrets_whatever_log_diffmerges_says(repo, tmp_path, mode):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'config', 'strategist.autopush', 'true')
    git(repo, 'config', 'log.diffMerges', mode)
    git(repo, 'checkout', '-q', '-b', 'side')
    (repo / 'side.md').write_text('s')
    git(repo, 'add', 'side.md')
    git(repo, 'commit', '-qm', 'side')
    git(repo, 'checkout', '-q', 'main')
    (repo / 'main.md').write_text('m')
    git(repo, 'add', 'main.md')
    git(repo, 'commit', '-qm', 'main')
    git(repo, 'merge', '-q', '--no-commit', '--no-ff', 'side')
    (repo / '.env.local').write_text('K')
    git(repo, 'add', '-f', '.env.local')
    git(repo, 'commit', '-qm', 'merge with secret')
    assert '.env.local' in push(repo)
    assert git(bare, 'for-each-ref') == ''


def test_replace_refs_cannot_hide_secret_commits(repo, tmp_path):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    git(repo, 'remote', 'add', 'origin', str(bare))
    git(repo, 'config', 'strategist.autopush', 'true')
    root = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'add', '-f', '.env.local')
    git(repo, 'commit', '-qm', 'secret')
    git(repo, 'rm', '--cached', '-q', '.env.local')
    git(repo, 'commit', '-qm', 'removed')
    git(repo, 'replace', '--graft', 'HEAD', root)  # hides the two commits from a naive log
    assert '.env.local' in push(repo)
    assert git(bare, 'for-each-ref') == ''
    assert project_repo._env()['GIT_NO_REPLACE_OBJECTS'] == '1'


def test_stored_remote_with_a_space_in_the_password_is_fully_redacted(tmp_path):
    assert project_repo.redact_url('https://u:p SECRET@h.invalid/r') == 'https://h.invalid/r'
    p = project(tmp_path)
    website(p / 'site', remote='https://u:p SECRET@h.invalid/r')
    init_repo(p)
    assert 'SECRET' not in (p / 'linked-repos.json').read_text()
    assert 'SECRET' not in project_repo.status_line(p)


# ---- review round 5: push reports fixed reasons, never git's own text ------
import socket  # noqa: E402

MARKERS = ('SECRET', 'p%40', 'http://', 'fatal')


def http_server(status):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            if status == 401:
                self.send_header('WWW-Authenticate', 'Basic realm="x"')
            self.end_headers()
        do_POST = do_GET

        def log_message(self, *a):
            pass
    server = HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def with_remote(repo, url, pushurl=None):
    git(repo, 'remote', 'add', 'origin', url)
    if pushurl:
        git(repo, 'config', 'remote.origin.pushurl', pushurl)
    git(repo, 'config', 'strategist.autopush', 'true')


def creds(port):
    url = f'http://u:p%40SECRET@127.0.0.1:{port}/r.git'
    return url, url.replace('u:p%40SECRET', 'v:q%2FSECRET')


@pytest.mark.parametrize('status, reason', [(401, 'login needed or refused'), (404, 'repository not found')])
def test_push_reason_from_loopback_server_hides_url_and_git_text(repo, status, reason):
    server = http_server(status)
    try:
        url, pushurl = creds(server.server_port)
        with_remote(repo, url, pushurl)
        result = push(repo, timeout=8)
    finally:
        server.shutdown()
    assert result == f'failed: {reason}', result
    assert not [m for m in MARKERS if m in result]


def test_push_reason_cannot_reach_server(repo):
    url, pushurl = creds(1)
    with_remote(repo, url, pushurl)
    result = push(repo, timeout=8)
    assert result == 'failed: could not reach the server' and not [m for m in MARKERS if m in result]


def test_push_reason_timed_out(repo):
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(5)
    try:
        url, pushurl = creds(sock.getsockname()[1])
        with_remote(repo, url, pushurl)
        result = push(repo, timeout=2)
    finally:
        sock.close()
    assert result == 'failed: timed out'


def test_push_reason_remote_has_newer_commits(repo, tmp_path):
    bare = tmp_path / 'bare.git'
    git(tmp_path, 'init', '-q', '--bare', str(bare))
    with_remote(repo, str(bare))
    assert push(repo) == 'pushed'
    other = tmp_path / 'other'
    git(tmp_path, 'clone', '-q', '-b', 'main', str(bare), str(other))
    (other / 'o.md').write_text('o')
    git(other, 'add', 'o.md')
    git(other, '-c', 'user.name=o', '-c', 'user.email=o@example.invalid', 'commit', '-qm', 'o')
    git(other, 'push', '-q', 'origin', 'HEAD')
    (repo / 'm.md').write_text('m')
    save(repo, 'm')
    assert push(repo) == 'failed: rejected because the remote has newer commits'


@pytest.mark.parametrize('stderr, reason', [
    ('fatal: unable to access: Could not resolve host: x', 'could not reach the server'),
    ('fatal: Authentication failed for', 'login needed or refused'),
    ('git@x: Permission denied (publickey).', 'login needed or refused'),
    ("fatal: repository 'x' not found", 'repository not found'),
    (' ! [rejected] main -> main (fetch first)', 'rejected because the remote has newer commits'),
    ('error: RPC failed; HTTP 413 curl 22 The requested URL returned error: 413', 'file too large for the server'),
    ('remote: error: File big.bin is 120.00 MB; this exceeds the file size limit', 'file too large for the server'),
    ('something unexpected SECRET', 'git push failed (exit 7); run git push in the project folder to see why'),
])
def test_push_reason_mapping_table(stderr, reason):
    out = project_repo.push_reason(7, stderr)
    assert out == reason and 'SECRET' not in out


def test_secret_markers_never_reach_the_hook_output(repo):
    server = http_server(401)
    try:
        url, pushurl = creds(server.server_port)
        with_remote(repo, url, pushurl)
        text = session_start_text(repo)
    finally:
        server.shutdown()
    assert 'demo: push failed: login needed or refused' in text
    assert 'SECRET' not in text and 'p%40' not in text


def test_local_error_keeps_its_path_when_remote_user_is_git(repo):
    git(repo, 'remote', 'add', 'origin', 'git@github.invalid:org/r.git')
    (repo / '.git/index.lock').write_text('')
    (repo / 'n.md').write_text('n')
    with pytest.raises(RuntimeError, match=r'\.git/index\.lock'):
        save(repo, 'x')


def test_push_with_a_malformed_spaced_pushurl_gives_the_generic_reason(repo):
    with_remote(repo, 'http://127.0.0.1:1/r.git', 'http://u:p SECRET@127.0.0.1:1/r.git')
    result = push(repo, timeout=8)
    assert result.startswith('failed: ') and 'SECRET' not in result and 'http' not in result
