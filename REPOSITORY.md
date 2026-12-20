# Repository workflow

GitHub home: `t0-maclean/mkid_array_live_viewer` (public, as requested). Initial history is created in
`/home/maclean_crs/code/test_maps` on Warwick and mirrored into the existing
`/home/maclean/code/test_maps` laptop folder. Neither checkout owns or modifies
the separate rfmux repository.

## What is versioned

Source, tests, workflow documentation, HTML templates, and the small S01 geometry,
frequency estimates and provisional mapping reference JSON files. The source-first
`.gitignore` excludes other files by default; explicitly allow new asset formats
when needed. Geometry/mapping references retain their existing source provenance.

Raw GDS/measurements, pickle catalogs, derived tuning runs, runtime PID/log/state
files, screenshots, exported movies and recordings remain local and untracked.
They are not deleted or moved by Git. GitHub is not a backup of those files.
No license has been selected; publishing this repository does not add a license.

## New checkout

Use an existing Python environment with rfmux, aiohttp and the scientific
packages used by the relevant workflow; see README.md and live_view/README.md.
The mock viewer uses the tracked geometry and can run without saved measurements:

```bash
RFMUX_PYTHON=/path/to/existing/python bash live_view/run_mock.sh
```

Hardware viewing needs locally available catalog products and the current
`live_view/runtime/active_tuning.json`, or an explicitly selected initial derived
catalog. `run_hardware.sh` describes the Warwick defaults. A Git pull does not
restart a running backend. Stop/restart it explicitly only when appropriate;
never interrupt an active recording merely to deploy code.

Full tests also need the ignored measurement fixtures in `tuning_mapping/inputs/`
and the initial derived catalog in `tuning_mapping/derived_20261219_201324/`.
Those already exist in both working folders. A source-only checkout can run the
stream/server/recording checks without those fixtures:

```bash
cd live_view
/path/to/existing/python -m unittest test_stream test_server test_recording
```

## Working on either machine

Before editing, fetch/pull changes from the other machine. Commit only intended
source changes, and push before switching machines. Do not edit the same files
concurrently in both checkouts. Keep local measurement and runtime paths local.
The initial commit uses the established identity `maclean
<maclean.rouble@t0.technology>` in repository-local Git configuration.

The laptop's SSH alias `github-t0` selects the t0-maclean key. Warwick fetches from the
public HTTPS URL without credentials; its push URL uses GitHub SSH, so direct
pushes there need an SSH agent containing the t0 key. Do not copy private keys to Warwick. Without a forwarded agent, the
laptop can fetch Warwick's committed main branch over its existing SSH access
and push that exact commit to GitHub:

```bash
git fetch warwick main
git push origin refs/remotes/warwick/main:refs/heads/main
```

This relay uses the laptop's existing GitHub key, without granting Warwick that
key. It pushes the committed branch only, not uncommitted files or local data.
