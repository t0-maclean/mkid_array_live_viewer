"""Optional recording of published map frames, never raw receiver samples."""

import asyncio
import copy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
import uuid

HERE = Path(__file__).resolve().parent


def write_recording(folder, data):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
    template = (HERE / "viewer.html").read_text()
    embedded = encoded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = template.replace('<script id="recording-data" type="application/json">null</script>',
                            '<script id="recording-data" type="application/json">' + embedded + '</script>')
    if html == template:
        raise ValueError("Recording placeholder missing from viewer")
    paths = {"json": folder / (data["id"] + ".json"),
             "html": folder / (data["id"] + ".html")}
    for kind, text in (("json", encoded), ("html", html)):
        temporary = paths[kind].with_suffix("." + kind + ".tmp")
        temporary.write_text(text)
        temporary.replace(paths[kind])
    return dict(id=data["id"], name=data.get("name", ""), frames=len(data["frames"]), reason=data["stop_reason"],
                duration_s=data["elapsed_wall_s"],
                files={k: {"url": "/recordings/" + p.name, "bytes": p.stat().st_size}
                       for k, p in paths.items()})


class FrameRecorder:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.active = None
        self.last = None
        self.error = ""
        self.timer = None
        self.saving = None
        self.pending = None
        self.name_lock = asyncio.Lock()
        # Restore the latest completed clip so it can still be named after restart.
        for path in sorted(self.folder.glob('map_*.json'), key=lambda p:p.stat().st_mtime, reverse=True):
            try:
                data=json.loads(path.read_text())
                paths={kind:self.folder/(data['id']+'.'+kind) for kind in ('json','html')}
                if paths['json']!=path or not paths['html'].is_file(): continue
                self.last=dict(id=data['id'],name=data.get('name',''),frames=len(data['frames']),
                               reason=data['stop_reason'],duration_s=data['elapsed_wall_s'],
                               files={k:dict(url='/recordings/'+p.name,bytes=p.stat().st_size) for k,p in paths.items()})
                break
            except (OSError,ValueError,KeyError,TypeError):
                continue

    def start(self, metadata, provenance, duration_s, colour_limit_hz, selected):
        if self.active or (self.saving and not self.saving.done()):
            raise ValueError("A recording is already running or being saved")
        if not math.isfinite(duration_s) or not 0 < duration_s <= 600:
            raise ValueError("Choose a recording duration between 0 and 600 seconds")
        if not math.isfinite(colour_limit_hz) or not 1 <= colour_limit_hz <= 1e9:
            raise ValueError("Invalid colour limit")
        if not 0 <= selected < len(metadata["detectors"]):
            raise ValueError("Invalid selected detector")
        self.error = ""
        stamp = datetime.now(timezone.utc)
        self.started = time.monotonic()
        self.active = dict(
            schema_version=1, id=stamp.strftime("map_%Y%m%dT%H%M%S_") + uuid.uuid4().hex[:8],
            name="", created_utc=stamp.isoformat(), requested_duration_s=duration_s,
            metadata=copy.deepcopy(metadata), provenance=copy.deepcopy(provenance),
            display=dict(colour_limit_hz=colour_limit_hz, selected_detector=selected),
            signal=dict(units="Hz", values="frame.values follows metadata.detectors order",
                        baseline="Fixed initial mean; actual per-detector baselines in provenance",
                        averaging="Nonoverlapping sample means; counts and source-time boundaries per frame",
                        clipping="None in saved values; colours saturate at fixed display limits",
                        reference_subtraction=False, common_mode_subtraction=False,
                        scope="New published live map frames, not screen pixels or browser interactions"),
            frames=[])
        self.timer = asyncio.get_running_loop().call_later(duration_s, self.finish, "duration_reached")

    def add(self, frame):
        if self.active is None:
            return
        if time.monotonic() - self.started >= self.active["requested_duration_s"]:
            self.finish("duration_reached")
            return
        self.active["frames"].append(copy.deepcopy(frame))

    def finish(self, reason="user_stopped"):
        if self.active is None:
            return
        data, self.active = self.active, None
        self.timer.cancel()
        data["stop_reason"] = reason
        data["elapsed_wall_s"] = time.monotonic() - self.started
        if not data["frames"]:
            self.error = "No new frames arrived; no recording files were written"
            return

        self.pending = data

        async def save():
            try:
                self.last = await asyncio.to_thread(write_recording, self.folder, data)
            except Exception as exc:
                self.error = "Recording save failed: " + str(exc)
            finally:
                self.pending = None

        self.saving = asyncio.create_task(save())

    async def rename(self, recording_id, name):
        if not isinstance(name, str) or len(name) > 120 or any(ord(c) < 32 for c in name):
            raise ValueError("Use a recording name of at most 120 characters, without control characters")
        name = name.strip()
        async with self.name_lock:
            if self.active and self.active['id'] == recording_id:
                self.active['name'] = name
                return self.snapshot()
            if self.saving:
                await self.saving
            if not self.last or self.last['id'] != recording_id:
                raise ValueError("This recording is no longer selected; refresh and try again")
            async def save_name():
                def rewrite():
                    data = json.loads((self.folder / (recording_id + '.json')).read_text())
                    data['name'] = name
                    return write_recording(self.folder, data)
                self.last = await asyncio.to_thread(rewrite)
            self.saving = asyncio.create_task(save_name())
            await self.saving
            return self.snapshot()

    def snapshot(self):
        current = self.active or self.pending or self.last
        return dict(current_id=current["id"] if current else None,
                    name=current.get("name", "") if current else "",
                    active=self.active is not None,
                    saving=bool(self.saving and not self.saving.done()),
                    frames=0 if self.active is None else len(self.active["frames"]),
                    remaining_s=0 if self.active is None else max(
                        0, self.active["requested_duration_s"] - (time.monotonic() - self.started)),
                    last=self.last, error=self.error)

    async def close(self):
        self.finish("server_stopped")
        if self.saving:
            await self.saving
