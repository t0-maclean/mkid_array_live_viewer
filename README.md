# Detector spatial analysis

Working folder: `/home/maclean/code/test_maps`.

Associate measured resonances with physical KID pixels, preserve named detector/channel bookkeeping, and visualize detector timestreams across a chip. The first dataset is the SEEQC TiN S01 chip measured as S01pig on CRS 0162, module 2.

## Start here

- [Repository workflow](REPOSITORY.md): versioned source, local data, checkout setup and working between Warwick and the laptop.

- [Current tuning reference chain](tuning_mapping/README.md): December-19 full-search to multisweep to bias-catalog links, with provisional GDS positions and subset-safe bookkeeping.

- [Live viewer plan](LIVE_VIEW_PLAN.md) and [headless mock check](live_view/README.md): staged development of an in-memory slow-stream spatial viewer.
- [Spatial movie player](s01_noise_movies/player.html): two recordings, frame stepping, time slider, detector selection, calibrated frequency-change colours.
- [Movie documentation](s01_noise_movies/README.md): signals, time bins, saved arrays, frame sequences, and regeneration.
- [Spatial mapping documentation](s01_spatial_mapping/README.md): catalog loading, detector coordinates, and recording/channel associations.
- Full named catalog: `s01_spatial_mapping/catalog_full_spatial.pkl` (dictionary exported by `ResonatorCatalog.to_dict()`).

## Directory guide

| Location | Contents |
|---|---|
| Root `.gds` | Copy of the S01 TiN layout; retain as a source input |
| `s01_pig/` | Raw measurement files, two noise recordings, and embedded source catalogs |
| `s01_tin_frequency_audit/` | GDS capacitor audit, frequency estimates, historical generator snapshots |
| `s01_spatial_mapping/` | Frequency-to-position mapping, named catalogs, provenance, and reproducible scripts |
| `s01_noise_movies/` | Spatial frame player, PNG sequences, GIF previews, binned data, and scripts |

## Established results and assumptions

- 311 TiN science resonators plus Nb calibration resonator S311. An original generator area-counting bug made the capacitor extensions smaller than their nominal frequency targets imply. The audit uses actual drawn main-plate areas and an assumed TiN inductance of 5.12 nH.
- 291 accepted module-2 netanal candidates are associated with distinct science resonators using monotonic frequency alignment with skips. Scale factor 0.3563521109; residual RMS 0.9741 MHz; 20 unassigned GDS resonators. These are best guesses, not independently verified identities; crossings are ignored by agreement.
- The full module-2 multisweep catalog has all 291 original names. All 60 detector names in the larger noise recording occur in it. The second noise recording contains an eight-detector subset. Each detector has an off-resonance reference tone in the noise catalogs.
- Multisweep and noise channel numbers differ. Join by names and explicit recording associations. `notes['spatial_mapping']` contains locations and links; use recording-specific catalogs for historical bias/calibration.
- Positions are active TiN meander centres, in native GDS micrometres: x right, y up, chip origin lower-left. No mounting rotation applied.
- Movies use the slow-stream I/Q data projected onto the calibrated frequency direction, with each detector's full-recording mean removed. No reference or common-mode subtraction. Sixty samples per bin at 596.0464478 samples/s gives about 0.100663 s per frame: 195 and 193 frames. The common scale is ±700 Hz; final partial bins are retained. Recordings have separate time origins.

## Source selection

Use the S01pig module-2 files dated 2026-12-10:

- `netanal_20261210_104910_S01pig_r1c5_mod2_resfind.pkl`
- `multisweep_20261210_105341_S01pig_r1c5_mod2_lowpower.pkl`

The module-1 H01 multisweep and module-1 wide netanal also present in the folder are unrelated to this mapping.

## Current dependencies

This folder is not yet a standalone installable package. Scripts currently use existing environments:

- `/home/maclean/code/cryopatchkids/.venv/bin/python` for GDS extraction (`gdspy`).
- `/home/maclean/code/rfmux-tuning-headless/.venv/bin/python` for mapping/catalogs and movie generation.
- `/home/maclean/code/rfmux-tuning-headless` supplies `ResonatorCatalog` and calibration transforms.
- Node runs the offline movie-player control checks.

See the two workflow READMEs for exact regeneration commands. A later development task can consolidate dependencies and generalize the scripts to other chips without changing the archived inputs.

## Continuing in Codex

Add this existing folder as a local project, optionally named **Detector spatial analysis**. Set it as the project's primary folder. Future chats should read this README and `AGENTS.md`; the detailed workflow documentation and reproducible outputs preserve the context of the initial analysis.
