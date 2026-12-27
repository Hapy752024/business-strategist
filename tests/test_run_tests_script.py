"""The test runner covers every test path once and says plainly when it cannot run."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(tmp_path, python_body, **env):
    """Run the script with a stand-in python3 and without uv."""
    tools = tmp_path / 'bin'
    tools.mkdir()
    for name in ('bash', 'dirname', 'mktemp', 'ls', 'grep', 'tail', 'rm'):
        (tools / name).symlink_to(next(p for p in (Path('/usr/bin') / name, Path('/bin') / name) if p.exists()))
    (tools / 'python3').write_text(f'#!/bin/bash\n{python_body}\n')
    (tools / 'python3').chmod(0o755)
    return subprocess.run([str(tools / 'bash'), str(ROOT / 'scripts/run_tests.sh')], capture_output=True, text=True,
                          env={'PATH': str(tools), 'TMPDIR': str(tmp_path), **env})


def test_missing_pytest_and_uv_is_not_run_rather_than_failed(tmp_path):
    done = run(tmp_path, 'exit 1')
    assert done.returncode == 3 and 'Tests not run' in done.stdout and 'requirements-dev.txt' in done.stdout


def test_every_test_path_runs_exactly_once(tmp_path):
    record = tmp_path / 'args'
    done = run(tmp_path, '[ "$1" = -c ] && exit 0; printf "%s\\n" "$@" | grep ^tests/ >> "$RECORD"; echo 1 passed', RECORD=str(record))
    assert done.returncode == 0, done.stdout + done.stderr
    expected = [f'tests/{p.name}' for p in (ROOT / 'tests').glob('test_*.py')]
    expected += [f'tests/{p.name}/' for p in (ROOT / 'tests').iterdir() if p.is_dir() and p.name != '__pycache__']
    assert sorted(record.read_text().split()) == sorted(expected)


def test_one_failing_part_fails_the_run(tmp_path):
    done = run(tmp_path, '[ "$1" = -c ] && exit 0; case "$*" in *test_routing_regression*) echo "FAILED x"; exit 1;; esac')
    assert done.returncode == 1 and 'FAILED x' in done.stdout


def test_setup_check_uses_the_runner():
    text = (ROOT / 'scripts/validate_setup.sh').read_text()
    assert 'bash scripts/run_tests.sh' in text and 'python3 -m pytest' not in text
