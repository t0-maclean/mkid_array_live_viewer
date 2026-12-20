# Warwick deployment

Inspected and deployed 2026-12-19 using SSH alias `maclean_crs_warwick`.

- Remote project: `/home/maclean_crs/code/test_maps`.
- Existing dependency source: `/home/maclean_crs/code/rfmux` (commit `cf5dbf3`).
- Working interpreter: `/home/maclean_crs/CRS/bin/python3` (Python 3.14.7).
  This imports rfmux from the source above and aiohttp 3.14.3. The repository's
  own `.venv` lacks required packages; do not use or modify it for this viewer.
- Target supplied by user: CRS 0162, module 2.

The deployment contains live-view source/tests, derived geometry and mapping
JSON, documentation, and the small recorded demo. It excludes raw acquisitions,
GDS originals, historical pickle catalogs and Python environments. Some archive
links in the copied root/workflow READMEs therefore refer to files only present
in the original project.

## Verification and current status

**Hardware mode is now deployed and running.** It passively receives CRS 0162,
module 2 with the user-confirmed `201324` tuning and derived catalog. The log
and PID are under `live_view/runtime/`; see `live_view/README.md` for launch,
stop and laptop tunnel commands. No board RPCs or rfmux modifications were made.
Catalog-only Update tuning controls and optional new-netanal rebuilds are deployed; the selected catalog and paused state persist
in `live_view/runtime/active_tuning.json`. See the [retuning workflow](live_view/README.md#updating-after-retuning).
All 29 live-view tests passed locally and remotely; all 284 detector values
were displayed through the SSH tunnel. The earlier deployment notes below
describe the initial installation, before this hardware adapter was added.

All 15 numerical/server/recording tests passed using the working remote Python.
The HTTP application was tested on loopback port 8876 without starting an
acquisition task: page, state and saved HTML replay routes passed. The temporary
HTTP server was then closed. No persistent service has been installed.

Periscope was already listening on UDP port 9876. It was left running during
deployment. No mock UDP receiver or physical-board commands were started.
The user permits closing Periscope when required for the subsequent hookup.
At that initial installation the launcher was mock-only; hardware reception
and retuning controls have since been deployed.

Existing rfmux source/environment were not changed. Pre-existing untracked
files in that repository were `rfmux/log.txt` and `uv.lock`.

## Commands

Non-acquisition checks on the remote PC:

```bash
cd /home/maclean_crs/code/test_maps
PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=/tmp/test-maps-numba \
  MPLCONFIGDIR=/tmp/test-maps-mpl /home/maclean_crs/CRS/bin/python3 \
  -m unittest discover -s live_view -v
```

For a future mock demonstration, only when UDP port 9876 is free and no physical
stream is being delivered there:

```bash
cd /home/maclean_crs/code/test_maps
RFMUX_PYTHON=/home/maclean_crs/CRS/bin/python3 bash live_view/run_mock.sh
```

Once a viewer is running, forward HTTP from the laptop:

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:8876:127.0.0.1:8876 maclean_crs_warwick
```

Open `http://127.0.0.1:8876` in the laptop browser. UDP stays on the control PC;
the tunnel carries HTTP/SSE display traffic. Recordings are saved on the control
PC and downloadable through the page. Closing the tunnel does not stop a backend.

## Candidate current tuning

Superseded by the user's broader tuning run: the pinned netanal `201031`,
multisweep `201251` and bias catalog `201324` are now processed by
`tuning_mapping/build_chain.py`. See `tuning_mapping/README.md` and
`tuning_mapping/derived_20261219_201324/` for the complete reference chain.
The hardware adapter now consumes this chain; subsequent retunes inherit
positions by matching detector names.

The latest discovered saved bias catalog was:

`/home/maclean_crs/rfmux_data/session_20261219_185312_cooldown_mod2_s01pig/bias_catalog_20261219_194826.pkl`

Its filename/age alone does not establish that it is currently applied. Confirm
that association before using its channels/calibration for a physical display.
Do not substitute historical December-10 channel assignments. New resonator
names may also require a fresh provisional mapping to the existing geometry.
