#!/bin/bash

# argcomplete sets PYTHONSAFEPATH, which hides bootstrap.py from run.py
exec env -u PYTHONSAFEPATH uv run "$(dirname "$0")/../tests/addon/run.py" "$@"
