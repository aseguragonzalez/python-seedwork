#!/usr/bin/env bash
# An empty Python project with the package installed in .venv, so the docs are in site-packages.
set -euo pipefail
python3 -m venv .venv
.venv/bin/pip install --quiet --disable-pip-version-check python-seedwork
