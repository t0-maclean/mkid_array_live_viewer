"""Check an already-running mock viewer; re-zero its display baseline once."""

import argparse
import asyncio
import json
import math

from aiohttp import ClientSession, ClientTimeout


async def check(url):
    # Initial SSE snapshot includes up to 600 frames of the whole array.
    async with ClientSession(timeout=ClientTimeout(total=20),
                             read_bufsize=8 * 1024 * 1024) as client:
        async with client.get(url + "/events") as response:
            assert response.status == 200
            payloads = []
            metadata = None
            async for line in response.content:
                if line.startswith(b"data: "):
                    payload = json.loads(line[6:])
                    metadata = payload["metadata"] or metadata
                    if payload["frames"]:
                        payloads.append(payload)
                        if len(payloads) == 2:
                            break
            first, second = payloads
            assert second["frames"][0]["id"] > first["frames"][-1]["id"]
            assert len(first["frames"]) <= 600
            detectors = metadata["detectors"]
            count = len(detectors)
            assert len({d["channel"] for d in detectors}) == count
            assert len({d["gds_resonator_id"] for d in detectors}) == count
            assert all(len(f["values"]) == count for f in first["frames"])
            assert all(math.isfinite(v) for f in first["frames"] for v in f["values"])
        async with client.post(url + "/api/rezero", json={}) as response:
            assert response.status == 200
        old_segment = second["segment"]
        async with client.get(url + "/events") as response:
            async for line in response.content:
                if not line.startswith(b"data: "):
                    continue
                p = json.loads(line[6:])
                if p["segment"] > old_segment and p["frames"]:
                    current = [f for f in p["frames"] if f["segment"] == p["segment"]]
                    if current:
                        assert p["baseline_samples"] == 1192
                        assert current[0]["time_start_s"] >= 1.99
                        break
        print(json.dumps(dict(status="passed", detectors=count, incremental_sse=True,
                              rezero_segment=p["segment"],
                              current_frame_count=current[0]["count"],
                              gaps=p["gaps"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8876")
    asyncio.run(check(parser.parse_args().url))
