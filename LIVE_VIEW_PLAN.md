# Live spatial viewer plan

Agreed scope, 2026-12-19: a Python backend and HTML/SVG map in `test_maps`,
using the CRS slow stream only. Import the existing `rfmux` implementation;
make no changes to `rfmux-tuning-headless`. Do not save acquired timestreams.
Original GDS, catalogs, and measurement products remain unchanged.

## Stages and check-in points

1. **Headless mock proof.** Create eight seeded mock resonators, measure their
   df calibration without autosaving, attach explicitly synthetic positions
   from the existing GDS geometry, receive real UDP packets, subtract a fixed
   initial baseline and form 60-sample means. Verify catalog preservation and
   round trips, channel associations, finite values, timestamps, bin arithmetic,
   partial bins and shutdown. Pause here to report measured results.
2. **Local browser display.** Serve a live variant of the existing SVG map
   and small JSON frame updates (initially server-sent events). Keep a bounded
   30–60 second history in RAM. Add selected-detector trace, freeze/return-live,
   re-zero, fixed adjustable colour limits and stale/gap indicators. Inspect
   representative frames in a real browser as well as testing frame delivery.
3. **Load a real tuning.** Join current applied catalog names/channels and
   calibration to the existing spatial metadata by name. Explicitly select
   board and module (S01 uses module 2). Begin as a passive stream listener;
   any configuration controls must be explicit. Verify against hardware when
   available, without assuming historical channel assignments still apply.
4. **Optional polish.** Larger mock array, targeted pulses, alternate averaging
   and explicitly labelled peak/RMS display if short pulses need highlighting.

## Signal and timing contract

- Live receiver values are raw-basis ADC counts. Use rfmux `display_transform`
  once to project baseline-subtracted samples into df in Hz. Missing calibration
  is unavailable in the Hz view, never silently interpreted as Hz.
- Initially use decimation 6 (~596.046448 samples/s), long packets and 60 samples
  per frame (~0.100663 s). Source timestamps define bin centres and boundaries.
- Baseline: fixed mean of the first 1,192 valid samples per detector (about two
  seconds at stage 6). Exclude baseline samples from displayed bins. Re-zero
  will deliberately start a new baseline segment; do not continuously detrend.
- No reference subtraction, common-mode removal or normalization. Start the GUI
  at ±700 Hz, indicate saturation, and keep limits fixed until changed by user.
- Retain the final partial bin. Record counts and boundaries in memory. Never
  average across clock discontinuities. Stage 1 rejects invalid/nonmonotonic
  timestamps or gaps; stage 2 will show gaps and start a new segment.
- Keep bounded buffers. Slow browser clients should catch up to current data
  rather than force an ever-growing acquisition backlog.

## Mock fixture and provenance

Use `standard_array()` with its fixed seed, then
`empirically_calibrate_df(module=1, save=False)`. Mock auto-bias currently uses
module 1; do not mistake that for the S01 hardware module. Start slow UDP only
after calibration; close the owned session in `finally`.

Assign eight mock names to eight deterministic, spread-out entries in
`s01_spatial_mapping/geometry.json`. Store additions only in
`notes['spatial_mapping']`, including source path, coordinate convention and
synthetic status. These are demonstration placements, not inferred or verified
S01 detector identities. Preserve every original catalog field and calibration.
Use native `ResonatorCatalog.to_dict()` / `from_dict()` serialization.

Noise and TLS wander exercise the basic display. Add targeted, longer-decay
mock pulses after calibration for visible demonstrations; default 5 ms pulses
may be diluted by 100 ms averaging. Retain the mock configuration and seed
alongside any derived fixture. A user-generated Periscope applied bias catalog
is useful later but is not required for stage 1.

## Existing components to reuse

- `rfmux/mock/standard_array.py`: seeded array and initial catalog.
- `rfmux/algorithms/measurement/empirical_df.py`: measured calibration.
- `rfmux/pulse_capture/sources.py`: `run_slow_source` and `SlowIngest`.
- `rfmux/pulse_capture/analysis.py`: basis/unit conversion.
- `rfmux/algorithms/measurement/streamer_config.py`: stream configuration.
- `s01_noise_movies/player_template.html`: SVG map and selected-detector trace.

The first receiver is the headless source with a small in-memory consumer,
not a recording session. The C++ batch receiver is a possible later replacement
if measurements show a need. Multicast supports concurrent listeners; the
mock's unicast fallback does not. Use one receiver for initial tests.

## Progress

- Stage 3 passive receiver deployed on Warwick for CRS 0162, module 2 and the
  user-confirmed `201324` tuning. `run_hardware.sh` loads the derived catalog,
  infers the nominal rate from existing timestamps, and uses the shared
  calibrated-bin/SSE/recording pipeline. All 284 detectors displayed through
  SSH; 19 tests passed on both machines. No board control calls were introduced.
  Restart with a new catalog after tuning changes. See the live-view README.

- Stage 3 catalog preparation complete for the December-19 `201031` netanal,
  `201251` multisweep and `201324` bias catalog. The `tuning_mapping/` workflow
  links all 284 entries with exact named sweep evidence, preserves original
  catalog fields, and retains the full search mapping when the biased subset
  changes. Derived products are also built on Warwick. Physical GDS identities
  remain sensitive to matching settings; alternative assignments are recorded.
  Hardware reception and board-state validation remain outstanding.

- Optional map recording added: timed or manually finished clips save only
  published averaged Hz frames, plus geometry/calibration/baseline provenance.
  Each clip produces JSON and a standalone HTML replay under
  `live_view/recordings/`; no raw stream capture or dependency changes. Clips
  end at segment boundaries, preserve available final partial bins, and retain
  fixed initial display limits. See the live-view README for controls and checks.

- Stage 1 complete, 2026-12-19. See `live_view/README.md` and
  `live_view/mock_check_report.json` for reproduction and measured results.
- Stage 2 complete: `live_view/server.py` and `viewer.html` provide the local
  mock-backed map, incremental SSE, bounded history, detector trace, freeze,
  scrubbing, re-zero, colour limits, saturation and stale/gap indicators.
- Nine tests and an integrated HTTP/SSE/re-zero check pass. A real browser was
  used to inspect the map and exercise controls. See `live_view/README.md`.
- Next checkpoint: stage 3, loading current applied tuning and joining spatial
  associations by name for a passive hardware listener. No hardware connected.
- Larger mock demo: viewer defaults to 60 resonators, configurable with
  `--resonators` (1–311 distinct synthetic GDS positions). The original headless
  check stays at eight. The 60-detector HTTP/SSE/re-zero check passed with zero
  detected discontinuities, and all nine numerical/server tests still pass.
- Five numerical tests pass. The mock UDP check received 3,578 samples per
  detector at 596.046448 samples/s: 1,192 baseline samples followed by 40 frames,
  including a 46-sample final partial bin, across all eight synthetic pixels.
  No sample gaps detected. Catalog preservation/round-trip and shutdown passed.
- Timestamp validation now allows the mock's microsecond quantization; this
  was found during live reception and has a regression test. A missing sample
  remains an error. RPC results in the runner use Tuber's attribute access.
- Fingerprints of 1,403 dependency files (excluding environment, Git and cache
  directories) were unchanged across the integration runs. No dependency edits.

## Retuning checkpoint — 2026-12-19

Implemented hardware pause → external retune → explicit multisweep/catalog
review → applied-tuning confirmation → resume. Matching names preserve the
existing provisional positions across changed frequencies/channels and subsets.
Original reference chains survive in catalog notes with successive provenance.
New names remain unresolved. Recording ends on pause; resume clears history and
rebuilds the baseline. Active catalog and pause state survive backend restart.
All 24 live-view tests passed locally/remotely; unchanged applied tuning was
reloaded through the browser and all 284 detectors returned live. No board RPCs
or rfmux changes. See live_view/README.md for operational steps.

## Simplified update and new-search rebuild — 2026-12-19

Update tuning opens a control-PC file browser with Use latest by modification
time in the displayed folder. The bias catalog alone supplies calibration and
channel data; no applied-tuning checkbox or separate pause is needed. Optional
netanal selection rebuilds the full search mapping against unchanged geometry
and joins catalog saved original sweep centres, allowing regenerated names.
Validation precedes the receiver swap; a successful swap ends recording and
starts a fresh baseline/history. Existing positions inherit by name otherwise.

Later sweeps can move saved centres: new-search rebuilds automatically recover
named origins from multisweeps in the selected catalog folder when needed.
Only unique nonconflicting candidate associations are used. These source files
are fingerprinted; channel/calibration data still come from the selected catalog.
