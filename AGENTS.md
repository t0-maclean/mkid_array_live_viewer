# Detector spatial analysis working instructions

Read `README.md` for project scope and current results. Read the relevant workflow README before changing mapping or movie generation.

- Keep original GDS and measurement files unchanged. Write derived products separately, with source paths and analysis settings recorded.
- Physical detector identities are best guesses from monotonic frequency matching; frequency crossings are deliberately ignored. Do not imply a verified spatial identification or convert sensitivity scores into confidence probabilities.
- Preserve original resonator names, bias fields, calibration arrays, and catalog schema. Store added information under `notes['spatial_mapping']`; use the existing rfmux catalog serialization rather than an incompatible replacement.
- Channel numbers are recording-specific. Use names and explicit recording/channel associations when joining multisweep and noise data. Off-resonance reference tones share their parent's location but are not additional pixels.
- Select the S01pig module-2 inputs explicitly. Other module-1 files in the source directory belong to different measurements.
- Coordinates are native GDS micrometres at the TiN meander centre, not rounded feedline-port positions. Record any later rotation or reflection explicitly.
- Check stored I/Q basis, units, sample timestamps, and calibration before converting signals. Prefer existing rfmux transforms. Do not apply time offsets or IQ rotations twice.
- Keep separate acquisitions on separate timelines unless synchronization is established. Retain final partial bins and record counts and time boundaries.
- Spatial movie colours must have documented units, baseline subtraction, averaging, and fixed limits across frames. Any reference subtraction, common-mode removal, normalization, or clipping must be explicit.
- Validate changes with the relevant checks: unique mapping associations and catalog round trips; original-field preservation; channel-path existence; bin means, timing, finite values, and frame counts. Inspect representative rendered frames. The current player checks use an offline DOM double, not a real-browser layout test.
- Existing execution environments live in the sibling cryopatchkids and rfmux-tuning-headless projects; see README.md. Keep changes within this project unless a task calls for modifying those dependencies.
