#!/bin/sh
# Launcher so the hooks work wherever Python 3 is installed as python3, python or py
# (Windows usually has `python` or `py`). Never fails: a missing Python is a silent no-op.
for py in python3 python py; do
  if "$py" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
    exec "$py" "$(dirname "$0")/collector.py" "$@"
  fi
done
exit 0
