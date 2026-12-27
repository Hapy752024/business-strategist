#!/usr/bin/env bash
# Full Python test suite in independent parallel parts. Exit 0 passed, 1 failed, 3 not run (no pytest and no uv).
set -u
cd "$(dirname "$0")/.." || exit 1

if python3 -c 'import pytest, jsonschema' 2>/dev/null; then
    PY=(python3)
elif command -v uv >/dev/null; then
    PY=(uv run --no-project --with-requirements requirements-dev.txt --with-requirements requirements.txt --with pyyaml --with openpyxl python)
else
    echo "Tests not run: this Python has no pytest, and uv is not installed. Run: python3 -m pip install -r requirements-dev.txt"
    exit 3
fi

slow=tests/test_routing_regression.py
logs=$(mktemp -d)
mapfile -t files < <(ls tests/test_*.py | grep -vx "$slow")
mapfile -t folders < <(ls -d tests/*/ | grep -v __pycache__)
parts=("${folders[*]}" "$slow" "" "" "")
for i in "${!files[@]}"; do parts[2 + i % 3]+=" ${files[i]}"; done

pids=()
for i in "${!parts[@]}"; do
    # shellcheck disable=SC2086  # each part is a list of paths without spaces
    "${PY[@]}" -m pytest -q --disable-warnings -p no:cacheprovider ${parts[i]} >"$logs/$i.log" 2>&1 &
    pids+=($!)
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
tail -qn 1 "$logs"/*.log
if [ "$failed" -ne 0 ]; then
    grep -h '^FAILED\|^ERROR' "$logs"/*.log
    echo "logs: $logs"
    exit 1
fi
rm -r "$logs"
