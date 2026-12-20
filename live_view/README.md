# Live spatial viewer

See [the staged plan](../LIVE_VIEW_PLAN.md). The mock-backed Python/HTML viewer
is ready to try. It imports rfmux from the existing environment without
modifying it. Separate launchers support mock acquisition and passive hardware reception.

## Physical board on Warwick

`run_hardware.sh` listens to the existing slow stream from `rfmux0162.local`,
module 2, using `tuning_mapping/derived_20261219_201324/catalog_spatial.pkl`.
The user confirmed this tuning is applied. There are no board RPC calls:
the receiver does not tune, configure, start or stop the board. It can share
multicast reception with Periscope. No Periscope process needed closing for this run.

On Warwick:

```bash
cd /home/maclean_crs/code/test_maps
bash live_view/run_hardware.sh
```

The deployed instance was started in the background with `nohup`; its log is
`live_view/runtime/hardware.log` and PID is in `live_view/runtime/hardware.pid`.
Do not start a second backend on the same HTTP port. To stop this instance:

```bash
kill -TERM "$(cat /home/maclean_crs/code/test_maps/live_view/runtime/hardware.pid)"
```

The page also has **Stop receiver** beside **Re-zero baseline**. It stops only
this viewer's reception, finishes any recording, and keeps the web page and
retained history available. **Start receiver** in the Applied tuning panel
resumes with a fresh baseline. The stopped state survives backend restart;
closing the browser or tunnel never resumes it. The board keeps streaming.

The shell command above stops the receiver/web server, leaving the physical board unchanged.
It is not installed as a reboot-persistent service. On the laptop:

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:8876:127.0.0.1:8876 maclean_crs_warwick
```

Open `http://127.0.0.1:8876`. If that laptop port is occupied, use 8877 as the
first port in `-L` and open `http://127.0.0.1:8877` instead. Closing the browser
or tunnel leaves the backend running. Recording files stay on Warwick and can
be downloaded through the page.

The receiver reads 32 existing packet timestamps to select the exact nominal
sample rate. It chooses approximately two seconds of baseline and 0.1-second
bins (1,192 and 60 samples at the observed 596.046447754 Hz). It uses the same
raw-IQ/counts → calibrated Hz transform as the mock. The catalog loader checks
module/board metadata, geometry fingerprint, channel/pixel uniqueness and
calibration, and excludes entries not marked eligible in the derived catalog.
No claim of independent board-state verification is made. If tuning or stream
rate changes, use the pause/load/resume workflow below; reception re-detects the rate.

The first hardware deployment displayed all 284 tuned detectors through an
SSH tunnel. Browser checks covered source/mapping labels, freeze, detector
selection, colour limits and return-to-live. The mock-stop button is absent.
Nineteen tests passed locally and remotely, including passive lifecycle,
catalog loading and exact nominal rate selection. This verifies our adapter,
not the board's performance. GDS identities remain provisional and sensitive
to matching settings; unavailable positions remain grey.

At the full 600-frame history bound, the optimized publisher retained all 284
channels with zero reported discontinuities; one full-history HTTP request took
0.214 seconds. Publication inspects only new frame tails instead of rebuilding
all channel histories on every feed. These are observations from this run, not
latency guarantees.

## Updating after retuning

Click **Update tuning** to open a file browser for the control PC. Reception
continues while you browse. Navigate folders (double-click a folder or use
**Open folder** / **Parent folder**), select a pickle file and **Select as
catalog**, or enter its full remote path. **Use latest** selects the newest
`bias_catalog*.pkl` by modification time in the displayed folder. It fills the
selection; **Update display** applies it to this viewer. No confirmation
checkbox or separate pause/review/resume sequence is needed.

The bias catalog supplies channel assignments, bias values and df calibration;
a multisweep file is not required. With no netanal selected, matching names
inherit the previous provisional spatial associations, even after frequency
or channel changes. New names remain unresolved until a mapping is supplied.

To use a catalog regenerated from a new resonance search, also **Select as
netanal** (or **Use latest netanal** in the displayed folder). **Update display**
then rebuilds the full netanal-to-geometry alignment using the existing GDS
geometry and the same documented scale/skip/sensitivity settings. Catalog
entries link through their saved `bias_sweep.original_center_frequency`, within
1 kHz of exactly one search candidate. If later sweeps moved those centres,
the viewer automatically reads named input catalogs from `multisweep*.pkl`
files in the bias catalog directory to recover the original search links.
These files supply identity provenance only; calibration still comes from the
selected bias catalog. Conflicting origins, duplicate associations and names
without usable centres remain unresolved. Final biased tone frequencies are not substituted.
The entire search list participates even when only a subset is tuned. Names
may change completely. Reference tones share parent locations without becoming
extra pixels. Positions remain provisional; crossings are ignored and
sensitivity fractions are not probabilities. **Keep existing mapping** clears
the optional netanal selection.

Validation and mapping run before switching reception. A validation failure
leaves the current receiver and recording running. A successful update finishes
any recording, switches channels/calibration, clears old history and collects a
fresh baseline. HTTP and the SSH tunnel stay open. Tuning the board itself still
happens externally in Periscope/scripts; choosing files never configures it.

Derived catalogs and summaries go to `live_view/retunings/`; rebuilds also save
a full `reference_chain.json`/TSV and enriched measurement envelope. Sources,
fingerprints and settings are retained; original files and catalog fields are
preserved. Added catalog data stays under `notes['spatial_mapping']`.
`live_view/runtime/active_tuning.json` remembers the selected catalog for future
launches. A previously paused backend can use **Resume current tuning** or
select a replacement. Ordinary viewing writes no stream samples.

The 29 live-view tests cover calibration, recording, lifecycle and update
behavior, including catalog-only updates, regenerated names/subsets with a new
netanal, file browsing/latest order, failed loads and metadata replacement over
an existing SSE connection. Five original reference-chain tests also pass.

## Open the live mock viewer

From `/home/maclean/code/test_maps`:

```bash
bash live_view/run_mock.sh
```

Set `RFMUX_PYTHON=/path/to/python` to use a different existing rfmux environment.
See [Warwick deployment](../REMOTE_DEPLOYMENT.md) for the remote installation.

The viewer now defaults to **60 synthetic resonators** (seed 42), assigned to
60 distinct, evenly spaced geometry rows. Choose another size with
`bash live_view/run_mock.sh --resonators 100`; use `--resonators 8` for the
original small demo. Sizes 1–311 are accepted because the GDS has 311 science
positions; larger sizes than 60 have not yet been performance-validated.
Each new array is calibrated before streaming. The complete mock configuration
is included in the in-memory metadata, and the page shows the actual count.
The standalone `mock_check.py` remains the original eight-detector check.

Open **http://127.0.0.1:8876**. The server binds only to loopback. If that port
is occupied, pass `--port 8877`; leave the other application alone. Ctrl-C stops
the server and its owned mock process. `--run-seconds 30` stops automatically.
The launcher disables bytecode writes and places compilation caches in `/tmp`.

- The map updates at about 10 frames/s. Initial calibration and a two-second
  fixed baseline precede the first coloured frame.
- Click a detector or choose its name to inspect its rolling trace.
- **Freeze display** copies the current bounded history locally; reception
  continues. Scrub the history slider, then **Return to live**.
- **Re-zero baseline** starts a new two-second baseline and timeline segment.
  Older segments remain in the bounded history and can be inspected frozen.
- **Stop mock streamer** shuts down the owned simulator and freezes the
  retained history, including its final aligned partial bin. The web server
  remains available for inspection. The control is shown only while this
  process owns a mock source; the endpoint rejects non-owned sources. To stream
  again, stop the web server with Ctrl-C and rerun the launcher. Closing the
  browser alone does not stop acquisition.
- Colour limits begin at ±700 Hz and change only through the numeric control.
  Orange outlines indicate saturation; the trace has its own labelled scale
  and retains actual values. Missing/stale live data is grey, not zero.
- Up to 600 frames are retained on each side, plus at most one frozen browser
  copy. No timestream, frames or catalog are saved during ordinary viewing. Source paths
  and mapping provenance travel in the in-memory metadata.

## Optional map recordings

Choose a duration (1–600 seconds) and press **Record map** while live.
No name is required to start. Enter a **Recording name** and click **Save name**
while recording or after it completes. The field targets the running clip, or
otherwise the latest completed clip (also restored after backend restart).
Names appear in the replay title, saved JSON/HTML data and suggested download
filenames. Files on the server keep stable unique IDs so links keep working;
renaming does not change values, timing or calibration. Clearing the name
restores the default title and ID-based download filename. Recording
ends automatically, or use **Finish recording** to end early. The server saves
new published averaged Hz frames, independently of browser rendering cadence;
it never saves raw I/Q. Closing the browser does not cancel a timed recording.
Files are written under `live_view/recordings/` only when recording is requested:

- **Open movie / Download shareable HTML**: a standalone interactive movie with
  embedded data and geometry, play/pause, frame stepping, speed, scrubbing and
  detector selection. Send this one file to colleagues; no Python/server or
  companion JSON is required. It is designed to open directly in a browser.
- **Values (JSON)**: full-precision values for every detector, in
  `metadata.detectors` order, with sample counts and source-time bin boundaries.
  The same JSON can also be downloaded from inside the movie.

These are data-backed map movies, not MP4s or screen captures: browser navigation
and detector-selection changes are not recorded. The starting selection and
colour limits are saved; live freeze and colour changes are disabled during a
recording. Replay permits inspecting other detectors and adjusting the scale.
Values remain unclipped. Metadata retains the synthetic mapping, geometry,
mock settings, sample rate, measured projection factors and actual fixed I/Q
baselines. No reference subtraction, common-mode removal or normalization is
added. Source times retain the original segment-relative origin, rather than
being reset at the recording button press.

Re-zero or a discontinuity ends the current clip before the new segment.
Stopping the source/server saves the frames received so far, including aligned
final partial bins when available. Manual/timed recording stops retain already
published bins; they do not flush the raw receiver's current partial bin.
An empty recording writes no files. A clip buffers at most ten minutes of map
frames and writes in a worker thread, alongside the existing bounded live history.

A 30-second, 60-detector test produced 298 frames: 450,937 bytes JSON and
469,530 bytes standalone HTML. Every saved frame matched the live published
values exactly, with zero detected discontinuities. Playback and detector
inspection were checked in a real browser over HTTP. Direct `file://` opening
could not be tested because the browser tool disallows local-file URLs; the
movie embeds its data and makes no streaming connection in replay mode.

`server.py` serves incremental SSE updates; a new connection receives bounded
history, and slow clients have no unbounded outgoing queue. Browser reconnection
to a restarted server clears old history. Sample discontinuities close the
current segment and begin a new baseline. Aligned final partial bins are kept;
an unequal channel tail following an interrupted feed is not joined into a map.
The last discontinuity remains visible in the status message.

The server and mock use local sockets. The app must run outside a sandbox that
forbids socket creation. Do not start another mock receiver on port 9876.

## Verification

While the viewer is running, this check verifies incremental SSE delivery and
re-zeros the mock display once:

```bash
PYTHONDONTWRITEBYTECODE=1 /home/maclean/code/rfmux-tuning-headless/.venv/bin/python live_view/check_http.py
```

Fifteen numerical/server/recording tests cover calibrated means, timing, partial bins,
bounded buffers, quantization, invalid data/calibration, aligned publication and
segment/cursor bookkeeping, mock-only stopping, history retention, opt-in writes,
exact-value recording/HTML embedding, duration limits and segment-ending saves.
Run them outside a socket-restricted sandbox: asyncio worker-thread completion
uses a local wakeup socket. The real-browser check on 2026-12-19 covered live
updates, freezing, scrubbing, detector selection, return-to-live, colour-limit
changes/saturation, re-zero and disconnected state. The 600-frame bound was
observed. The integrated HTTP check passed with zero discontinuities. A test
server stopped cleanly after emitting 76,800 slow packets and zero fast packets;
its mock process was reaped. These checks are not hardware or latency benchmarks.
The stop button was also exercised against a real eight-detector mock: the
simulator exited, the page showed “Mock stopped”, and 67 frames remained
inspectable, including a final 16-sample partial bin. The temporary test web
server was then shut down too.

## Headless signal check

From `/home/maclean/code/test_maps`:

```bash
PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=/tmp/test-maps-numba MPLCONFIGDIR=/tmp/test-maps-mpl \
  /home/maclean/code/rfmux-tuning-headless/.venv/bin/python \
  -m unittest discover -s live_view -v

PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=/tmp/test-maps-numba MPLCONFIGDIR=/tmp/test-maps-mpl \
  /home/maclean/code/rfmux-tuning-headless/.venv/bin/python \
  live_view/mock_check.py --duration 6 --report live_view/mock_check_report.json
```

The integration check needs local RPC and UDP socket access. A socket-restricted
sandbox cannot run it. Use one mock receiver on port 9876; stop other mock
sessions before running. First use can take longer while Numba compiles.
Bytecode writing is disabled and compilation/plot caches go to `/tmp`.

The mock runner owns a fresh eight-resonator module-1 session and closes it even
on failure. It measures df calibration with `save=False`, verifies a synthetic
spatial catalog in memory, and receives the slow stream using rfmux's existing
`run_slow_source`. It never creates a capture/recording session. The optional
report is summary statistics and configuration only, not acquired samples.

`stream.py` removes the fixed mean of the first 1,192 ADC-count IQ samples and
uses rfmux's raw-IQ/counts → df/Hz transform. Subsequent nonoverlapping bins
contain 60 samples, except the retained final partial bin. Each channel keeps
at most 600 frames plus one partial bin. Metadata includes actual sample time
centres, start, end (last timestamp + nominal sample period), and counts.
Relative time starts at the first baseline sample. Baseline samples are not
display frames. No reference or common-mode subtraction, clipping or automatic
normalization is applied.

The stage-1 headless check deliberately fails on missing/nonfinite timestamps, nonfinite IQ,
duplicate or backward times, or sample gaps. Microsecond timestamp quantization
in the mock is accepted (1.1 µs tolerance at stage 6), but a missing sample is
not. A clock reset or midnight wrap requires a new segment. The prototype is
single-module, single-source and fixed-rate. The browser server catches these
failures and starts a separate segment. Hardware serial selection belongs to
the next stage.

Validation checks independent bin means and counts-to-Hz conversion, partial
bins, bounded history, missing calibration, quantized timestamps and gaps.
The live check additionally checks unique spatial/channel/name assignments,
native catalog serialization round trip and preservation of original fields,
finite calibrated results, channel timeline agreement, weighted bin sums,
frame counts and stream shutdown. Pulse targeting, hardware reception and
display latency have not been validated.

## First successful check: 2026-12-19

`mock_check_report.json` records the configuration and summary:

- Eight detectors, 3,578 received samples each, zero detected sample gaps.
- Rate: 596.0464477539062 Hz; source elapsed time: 6.001210 s.
- 1,192 baseline samples, then 40 frames each; final bin: 46 samples.
- Across the retained bins, df ranged from −425.27 to +442.78 Hz.
- Setup: 2.34 s with warm compilation caches; receive-and-stop: 6.05 s.
  These are one-run measurements, not throughput or display-latency guarantees.
- Five numerical tests passed; native catalog round trip, original-field
  preservation, aligned channel timelines, bin totals and shutdown passed.
- Dependency fingerprints: all 1,403 checked non-environment/non-cache files
  unchanged. Only new project files and temporary caches/logs were written.

Initial development runs exposed two corrected issues in this project's code:
the nominal timestamp tolerance was too strict for the mock's microsecond
clock construction, and RPC status was accessed as a dictionary instead of a
Tuber attribute. The default sandbox also denied local socket creation; the
successful integration run used approved local socket access outside it.

Automatic association lookup is restricted to multisweeps whose saved creation
labels fall between the selected netanal and bias catalog in the same directory.
This excludes reused names from earlier searches. These local labels are not
converted to UTC. Without usable creation metadata, only direct saved-centre
links are used.
