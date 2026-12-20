#!/usr/bin/env bash
set -euo pipefail
viewer_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# This starts only a passive listener. The applied catalog and source are explicit.
rfmux_python="${RFMUX_PYTHON:-/home/maclean_crs/CRS/bin/python3}"
export PYTHONDONTWRITEBYTECODE=1
export NUMBA_CACHE_DIR=/tmp/test-maps-numba
export MPLCONFIGDIR=/tmp/test-maps-mpl
exec "$rfmux_python" "$viewer_dir/server.py" \
  --hardware-host rfmux0162.local --board 0162 --module 2 \
  --tuning-state "$viewer_dir/runtime/active_tuning.json" \
  --catalog "$viewer_dir/../tuning_mapping/derived_20261219_201324/catalog_spatial.pkl" "$@"
