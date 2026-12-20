#!/usr/bin/env bash
set -euo pipefail
viewer_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
rfmux_python="${RFMUX_PYTHON:-$viewer_dir/../../rfmux-tuning-headless/.venv/bin/python}"
if [[ ! -x "$rfmux_python" ]]; then
  echo "Set RFMUX_PYTHON to a Python environment with rfmux and aiohttp installed." >&2
  exit 1
fi
export PYTHONDONTWRITEBYTECODE=1
export NUMBA_CACHE_DIR=/tmp/test-maps-numba
export MPLCONFIGDIR=/tmp/test-maps-mpl
exec "$rfmux_python" "$viewer_dir/server.py" "$@"
