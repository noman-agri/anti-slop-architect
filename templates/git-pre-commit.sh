#!/bin/sh
# Plain git hook, no pre-commit framework needed.
# Copy to .git/hooks/pre-commit and run: chmod +x .git/hooks/pre-commit
# Needs the vendored gate at tools/anti_slop_gate.py. On Windows use "py" if "python" is missing.
exec python tools/anti_slop_gate.py --repo . --mode staged --allow-empty
