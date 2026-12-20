"""Local mock or passive hardware slow-stream viewer. Acquisition and HTTP share one asyncio loop."""

import argparse
import asyncio
from contextlib import suppress
from collections import deque
import json
import re
from pathlib import Path
import signal
import time
import uuid

from aiohttp import web
from rfmux.mock.standard_array import standard_array
from rfmux.pulse_capture.sources import run_slow_source

from mock_check import GEOMETRY, spatial_fixture
from stream import LiveBins
from recording import FrameRecorder

HERE = Path(__file__).resolve().parent


class ViewState:
    def __init__(self, recording_dir=None):
        self.recorder = FrameRecorder(recording_dir or HERE / "recordings")
        self.frames = deque(maxlen=600)
        self.stream_id = uuid.uuid4().hex
        self.metadata = None
        self.consumer = None
        self.segment = 0
        self.sequence = 0
        self.published = -1
        self.last_sample = None
        self.status = "Building mock array"
        self.issue = ""
        self.gaps = 0
        self.rezero = asyncio.Event()
        self.stop = asyncio.Event()
        self.mock_stop = asyncio.Event()
        self.owns_mock = False
        self.acquisition_task = None
        self.retuning = None

    def begin(self, catalog, rate, **settings):
        self.recorder.finish("segment_changed")
        self.segment += 1
        self.published = -1
        self.consumer = LiveBins(catalog, rate, **settings)
        self.status = "Measuring baseline"

    def publish(self):
        if self.consumer is None:
            return
        bins = list(self.consumer.bins.values())
        # Only inspect unpublished tails. Rebuilding 284 full 600-frame
        # histories on every feed needlessly competes with packet reception.
        if all(b.baseline is not None for b in bins):
            self.status = "Live"
        if any(not b.frames or b.frames[-1]["index"] <= self.published for b in bins):
            return
        rows = []
        for b in bins:
            row = {}
            for f in reversed(b.frames):
                if f["index"] <= self.published:
                    break
                row[f["index"]] = f
            rows.append(row)
        common = set.intersection(*(set(r) for r in rows))
        for index in sorted(i for i in common if i > self.published):
            group = [r[index] for r in rows]
            first = group[0]
            keys = ("time_start_s", "time_end_s", "time_center_s", "count")
            # A failed feed may leave unequal per-channel tails. Never join them.
            if any(any(f[k] != first[k] for k in keys) for f in group):
                continue
            self.sequence += 1
            self.frames.append(dict(id=self.sequence, segment=self.segment,
                                    **{k: first[k] for k in keys},
                                    values=[f["df_hz"] for f in group]))
            self.recorder.add(self.frames[-1])
            self.published = index
        if all(b.baseline is not None for b in bins):
            self.status = "Live"

    def snapshot(self, after=0):
        baseline = 0
        if self.consumer:
            baseline = min(b.baseline_count for b in self.consumer.bins.values())
        return dict(stream_id=self.stream_id, metadata=self.metadata, segment=self.segment,
                    status=self.status, issue=self.issue, gaps=self.gaps,
                    can_stop_mock=self.owns_mock and not self.mock_stop.is_set(),
                    recording=self.recorder.snapshot(),
                    retuning=self.retuning.snapshot() if self.retuning else None,
                    baseline_samples=baseline, baseline_target=(self.metadata or {}).get("baseline_samples", 1192),
                    age_s=None if self.last_sample is None else time.monotonic()-self.last_sample,
                    frames=[f for f in self.frames if f["id"] > after])


async def acquire(state, resonators=60):
    session = None
    crs = None
    try:
        crs, _ = await standard_array({"num_resonances": resonators})
        session = crs.hwm
        state.owns_mock = True
        state.status = "Calibrating detectors"
        catalog = spatial_fixture(await crs.empirically_calibrate_df(module=1, save=False))
        info = await crs.configure_streamer(6, short=False, modules=[1])
        geometry = json.loads(GEOMETRY.read_text())
        state.metadata = dict(
            source="Mock CRS · module 1", synthetic=True,
            mock_configuration=vars(await crs.get_mock_configuration()),
            sample_rate_hz=info["sample_rate_hz"], bin_samples=60, history_frames=600,
            geometry=[dict(id=p["port"], x_um=p["x_um"], y_um=p["y_um"])
                      for p in geometry["resonators"] if p["role"] == "science"],
            detectors=[dict(name=r.name, channel=r.channel,
                            **r.notes["spatial_mapping"]) for r in catalog])
        if state.stop.is_set() or state.mock_stop.is_set():
            return
        await crs.start_udp_streaming()
        await receive(state, catalog, info["sample_rate_hz"], "127.0.0.1", 1)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        state.status = "Error"
        state.issue = str(exc)
        print(f"Acquisition error: {exc}", flush=True)
    finally:
        state.recorder.finish("stream_stopped")
        try:
            if crs is not None:
                await crs.stop_udp_streaming()
        finally:
            if session is not None:
                session.close()
            state.owns_mock = False
        if state.status != "Error":
            state.status = "Stopped"


async def receive(state, catalog, rate, host, module, **settings):
    while not (state.stop.is_set() or state.mock_stop.is_set()):
        state.rezero.clear()
        state.begin(catalog, rate, **settings)
        consumer = state.consumer
        original_feed = consumer.feed_block

        def feed(channel, i, q, stamps):
            original_feed(channel, i, q, stamps)
            state.last_sample = time.monotonic()
            if channel == consumer.channels[-1]:
                state.publish()

        consumer.feed_block = feed
        failed = False
        try:
            await run_slow_source(
                consumer, host, module=module,
                should_stop=lambda: state.stop.is_set() or state.mock_stop.is_set()
                or state.rezero.is_set())
        except ValueError as exc:
            failed = True
            state.gaps += 1
            state.issue = str(exc)
        finally:
            consumer.flush()
            state.publish()
        if not (state.stop.is_set() or state.mock_stop.is_set() or state.rezero.is_set()):
            if not failed:
                state.gaps += 1
                state.issue = "Stream timed out; starting a new baseline segment"
            state.status = "Reconnecting"
            await asyncio.sleep(.25)


async def acquire_hardware(state, host, module, board, catalog_path):
    from hardware import load_catalog, detect_rate
    try:
        state.status = "Loading applied catalog"
        catalog, metadata = load_catalog(catalog_path, GEOMETRY, board, module)
        state.status = "Reading stream rate"
        rate = await detect_rate(host, module)
        settings = dict(baseline_samples=round(2*rate), bin_samples=max(1, round(rate/10)))
        metadata.update(sample_rate_hz=rate, host=host, **settings)
        state.metadata = metadata
        print(f"Passive {board} module {module}: {len(catalog)} detectors, {rate:.9f} Hz", flush=True)
        await receive(state, catalog, rate, host, module, **settings)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        state.status = "Error"
        state.issue = str(exc)
        print(f"Hardware receiver error: {exc}", flush=True)
    finally:
        state.recorder.finish("receiver_stopped")
        if state.status != "Error":
            state.status = "Stopped"


def application(state):
    def check_control_request(request):
        if request.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        if request.headers.get("Origin", f"http://{request.host}") != f"http://{request.host}":
            raise web.HTTPForbidden()

    async def index(request):
        return web.FileResponse(HERE / "viewer.html", headers={"Cache-Control": "no-store"})

    async def snapshot(request):
        return web.json_response(state.snapshot(), headers={"Cache-Control": "no-store"})

    async def rezero(request):
        check_control_request(request)
        if state.consumer is None or state.mock_stop.is_set() or state.status in ("Error", "Stopped", "Retuning"):
            raise web.HTTPConflict(text="Acquisition is not available")
        state.rezero.set()
        return web.json_response({"accepted": True})

    async def stop_mock(request):
        check_control_request(request)
        if not state.owns_mock or state.acquisition_task is None:
            raise web.HTTPConflict(text="No owned mock streamer is running")
        state.mock_stop.set()
        state.status = "Stopping"
        try:
            await asyncio.wait_for(asyncio.shield(state.acquisition_task), timeout=5)
        except asyncio.TimeoutError:
            state.acquisition_task.cancel()
            with suppress(asyncio.CancelledError):
                await state.acquisition_task
        return web.json_response({"status": state.status})

    async def record_start(request):
        check_control_request(request)
        if (state.status != "Live" or state.consumer is None or
                state.last_sample is None or time.monotonic() - state.last_sample > 2):
            raise web.HTTPConflict(text="Wait for live calibrated frames before recording")
        try:
            settings = await request.json()
            provenance = dict(stream_id=state.stream_id, segment=state.segment,
                              day_epoch=state.consumer.day_epoch,
                              input_basis="iq", input_units="counts", detectors=[])
            for r, b in zip(state.metadata["detectors"], state.consumer.bins.values()):
                provenance["detectors"].append(dict(
                    name=r["name"], channel=r["channel"], baseline_samples=b.baseline_count,
                    baseline_i_counts=float(b.baseline.real), baseline_q_counts=float(b.baseline.imag),
                    conversion_real=float(b.factor.real), conversion_imag=float(b.factor.imag),
                    source_origin_seconds_of_day=b.origin))
            state.recorder.start(state.metadata, provenance,
                                 float(settings["duration_s"]), float(settings["colour_limit_hz"]),
                                 int(settings["selected_detector"]))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        return web.json_response(state.recorder.snapshot())

    async def record_stop(request):
        check_control_request(request)
        state.recorder.finish("user_stopped")
        return web.json_response(state.recorder.snapshot())

    async def record_name(request):
        check_control_request(request)
        try:
            body = await request.json()
            return web.json_response(await state.recorder.rename(body['id'], body['name']))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc

    async def recording_file(request):
        name = request.match_info["name"]
        if not re.fullmatch(r"map_\d{8}T\d{6}_[0-9a-f]{8}\.(html|json)", name):
            raise web.HTTPNotFound()
        path = state.recorder.folder / name
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "no-store"})

    async def tuning_files(request):
        if not state.retuning:
            raise web.HTTPConflict(text="Hardware mode required")
        try:
            return web.json_response(state.retuning.files(request.query.get('directory')))
        except (OSError,ValueError) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc

    async def tuning_control(request):
        check_control_request(request)
        if not state.retuning:
            raise web.HTTPConflict(text="Hardware mode required")
        if state.retuning.busy:
            raise web.HTTPConflict(text="Another tuning operation is in progress")
        try:
            body=await request.json()
            action=request.match_info['action']
            if action=='stop':result=await state.retuning.stop_receiver()
            elif action=='pause':result=await state.retuning.pause()
            elif action=='load':result=await state.retuning.stage(body.get('multisweep'),body['bias_catalog'])
            elif action=='update':result=await state.retuning.update(body['bias_catalog'],body.get('netanal') or None)
            elif action=='resume':
                result=await state.retuning.resume(body.get('token'),body.get('unchanged',False))
            else:raise ValueError('Unknown tuning action')
        except (ValueError,KeyError,OSError,TypeError) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        return web.json_response(result)

    async def events(request):
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream",
                                               "Cache-Control": "no-store"})
        await response.prepare(request)
        cursor = 0
        sent_metadata = False
        sent_stream_id = None
        try:
            while not state.stop.is_set():
                if sent_stream_id != state.stream_id:
                    cursor=0
                    sent_metadata=False
                    sent_stream_id=state.stream_id
                payload = state.snapshot(cursor)
                if sent_metadata:
                    payload["metadata"] = None
                elif payload["metadata"]:
                    sent_metadata = True
                if payload["frames"]:
                    cursor = payload["frames"][-1]["id"]
                data = "data: " + json.dumps(payload, allow_nan=False) + "\n\n"
                await asyncio.wait_for(response.write(data.encode()), timeout=2)
                await asyncio.sleep(.1)
        except (ConnectionError, asyncio.TimeoutError):
            pass
        return response

    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/api/state", snapshot),
                    web.get("/events", events), web.post("/api/rezero", rezero),
                    web.post("/api/stop-mock", stop_mock),
                    web.post("/api/record/start", record_start),
                    web.post("/api/record/name", record_name),
                    web.post("/api/record/stop", record_stop),
                    web.get("/recordings/{name}", recording_file),
                    web.get("/api/tuning/files", tuning_files),
                    web.post("/api/tuning/{action}", tuning_control)])
    return app


async def main(port, run_seconds, resonators, hardware_host=None, module=2, board="0162", catalog_path=None, tuning_state=None):
    state = ViewState()
    runner = web.AppRunner(application(state), shutdown_timeout=2)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, state.stop.set)
    if run_seconds:
        loop.call_later(run_seconds, state.stop.set)
    if hardware_host:
        from retuning import RetuningController
        state.retuning=RetuningController(state,acquire_hardware,hardware_host,module,board,catalog_path,GEOMETRY,tuning_state)
    task = asyncio.create_task(state.retuning.run() if state.retuning else acquire(state, resonators))
    state.acquisition_task = task
    print(f"Live map: http://127.0.0.1:{port} — Ctrl-C to stop", flush=True)
    try:
        await state.stop.wait()
    finally:
        state.stop.set()
        try:
            await asyncio.wait_for(task, timeout=5)
        except asyncio.TimeoutError:
            print("Receiver cancelled during shutdown.", flush=True)
        finally:
            await state.recorder.close()
            await runner.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8876)
    parser.add_argument("--resonators", type=int, default=60,
                        help="Number of synthetic detectors (default: 60)")
    parser.add_argument("--run-seconds", type=float, default=0,
                        help="Stop automatically after this many wall seconds (0: until Ctrl-C)")
    parser.add_argument("--hardware-host", help="Listen passively to an already configured CRS")
    parser.add_argument("--board", default="0162")
    parser.add_argument("--module", type=int, default=2)
    parser.add_argument("--catalog", type=Path, help="Derived spatial catalog for the applied tuning")
    parser.add_argument("--tuning-state", type=Path, help="Persist explicitly selected hardware tuning")
    args = parser.parse_args()
    if args.hardware_host and not args.catalog:
        parser.error("--hardware-host requires --catalog")
    if args.catalog and not args.hardware_host:
        parser.error("--catalog requires --hardware-host")
    pixel_count = sum(p["role"] == "science"
                      for p in json.loads(GEOMETRY.read_text())["resonators"])
    if not 1 <= args.resonators <= pixel_count:
        parser.error(f"resonators must be between 1 and {pixel_count}")
    asyncio.run(main(args.port, args.run_seconds, args.resonators,
                     args.hardware_host, args.module, args.board, args.catalog, args.tuning_state))
