"""Exercise real mock UDP reception without recording acquired samples."""

import argparse
import asyncio
import copy
import hashlib
import json
import pickle
from pathlib import Path
import time

import numpy as np

from rfmux.core.resonators import ResonatorCatalog
from rfmux.mock.standard_array import standard_array
from rfmux.pulse_capture.sources import run_slow_source
from stream import LiveBins

ROOT = Path(__file__).resolve().parents[1]
GEOMETRY = ROOT / "s01_spatial_mapping/geometry.json"


def assert_equal(left, right):
    if isinstance(left, dict):
        assert left.keys() == right.keys()
        for key in left:
            assert_equal(left[key], right[key])
    elif isinstance(left, (list, tuple)):
        assert len(left) == len(right)
        for a, b in zip(left, right):
            assert_equal(a, b)
    elif isinstance(left, np.ndarray):
        np.testing.assert_array_equal(left, right)
    else:
        assert left == right, (left, right)


def spatial_fixture(catalog):
    original = copy.deepcopy(catalog.to_dict())
    result = ResonatorCatalog.from_dict(copy.deepcopy(original))
    geometry = json.loads(GEOMETRY.read_text())
    pixels = [p for p in geometry["resonators"] if p["role"] == "science"]
    indices = np.linspace(0, len(pixels) - 1, len(result), dtype=int)
    assert len(set(indices)) == len(result)
    for r, index in zip(result, indices):
        p = pixels[index]
        assert "spatial_mapping" not in r.notes
        r.notes["spatial_mapping"] = dict(
            status="synthetic_demonstration_assignment", tone_role="detector",
            gds_resonator_id=p["port"], x_um=p["x_um"], y_um=p["y_um"],
            geometry_source=str(GEOMETRY),
            geometry_sha256=hashlib.sha256(GEOMETRY.read_bytes()).hexdigest(),
            coordinate_system=geometry["coordinate_system"],
            assignment_method="Evenly spaced geometry row indices in catalog order",
            live_module=result.module, live_channel=r.channel)
    restored = ResonatorCatalog.from_dict(pickle.loads(pickle.dumps(result.to_dict())))
    assert_equal(result.to_dict(), restored.to_dict())
    stripped = ResonatorCatalog.from_dict(copy.deepcopy(restored.to_dict()))
    for r in stripped:
        del r.notes["spatial_mapping"]
    assert_equal(original, stripped.to_dict())
    assert_equal(original, catalog.to_dict())
    assert len({r.name for r in result}) == len(result)
    return restored


async def check(duration):
    started = time.monotonic()
    print("Building seeded eight-detector mock array...", flush=True)
    crs, _ = await standard_array()
    session = crs.hwm
    stopped = False
    try:
        print("Measuring df calibration (save=False)...", flush=True)
        catalog = await crs.empirically_calibrate_df(module=1, save=False)
        catalog = spatial_fixture(catalog)
        config = vars(await crs.get_mock_configuration())
        info = await crs.configure_streamer(6, short=False, modules=[1])
        consumer = LiveBins(catalog, info["sample_rate_hz"])
        setup_seconds = time.monotonic() - started
        print(f"Receiving {duration:g} seconds of slow UDP data...", flush=True)
        assert await crs.start_udp_streaming()
        receive_started = time.monotonic()
        try:
            elapsed = await asyncio.wait_for(
                run_slow_source(consumer, "127.0.0.1", module=1,
                                duration_s=duration), timeout=duration + 30)
        finally:
            stopped = await crs.stop_udp_streaming()
        receive_seconds = time.monotonic() - receive_started
        consumer.flush()
        reference = None
        rows = []
        for r in catalog:
            b = consumer.bins[r.channel]
            assert b.baseline is not None and b.frame_count > 0
            assert b.frame_count == (b.display_samples + b.bin_samples - 1) // b.bin_samples
            assert b.received == b.baseline_count + b.display_samples
            assert np.isclose(b.sample_df_sum, b.binned_df_sum, rtol=1e-10, atol=1e-6)
            timeline = [(f["time_start_s"], f["time_end_s"], f["count"])
                        for f in b.frames]
            if reference is None:
                reference = timeline
            assert timeline == reference, "Channel timelines differ"
            values = [f["df_hz"] for f in b.frames]
            assert np.isfinite(values).all()
            rows.append(dict(name=r.name, channel=r.channel,
                             gds_id=r.notes["spatial_mapping"]["gds_resonator_id"],
                             received=b.received, baseline_samples=b.baseline_count,
                             frames=b.frame_count, final_bin_count=b.frames[-1]["count"],
                             gap_count=b.gap_count,
                             df_min_hz=min(values), df_max_hz=max(values)))
        assert stopped
        assert not (await crs.get_udp_streaming_status()).active
        return dict(status="passed", source="mock slow UDP", module=1,
                    sample_rate_hz=info["sample_rate_hz"], sample_elapsed_s=elapsed,
                    receive_wall_s=receive_seconds, setup_wall_s=setup_seconds,
                    geometry_source=str(GEOMETRY), mock_configuration=config,
                    settings=dict(bin_samples=60, baseline_samples=1192,
                                  history_frames=600, input_basis="iq",
                                  input_units="counts", output_units="Hz"),
                    stream_stopped=stopped, detectors=rows)
    finally:
        session.close()
        print("Owned mock session closed.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=6.0)
    parser.add_argument("--report", type=Path,
                        help="Optional summary/settings JSON; never writes samples")
    args = parser.parse_args()
    if not np.isfinite(args.duration) or args.duration < 3:
        parser.error("duration must be finite and at least 3 seconds")
    report = asyncio.run(check(args.duration))
    text = json.dumps(report, indent=2, allow_nan=False)
    if args.report:
        args.report.write_text(text + "\n")
    print(text)
