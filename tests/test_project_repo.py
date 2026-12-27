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
