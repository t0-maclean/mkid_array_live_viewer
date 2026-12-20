"""Passive CRS slow-stream setup: no RPC calls or board configuration."""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import pickle

import numpy as np
from rfmux import streamer
from rfmux.core.resonators import ResonatorCatalog
from rfmux.core.transferfunctions import decimation_to_sampling
from rfmux.pulse_capture.analysis import display_transform


def rate_from_timestamps(stamps):
    steps = np.diff(stamps)
    if len(steps) < 8 or not np.isfinite(steps).all() or np.any(steps <= 0):
        raise ValueError('Cannot infer slow-stream sample rate from timestamps')
    median = float(np.median(steps))
    rates = [float(decimation_to_sampling(stage)) for stage in range(7)]
    rate = min(rates, key=lambda value: abs(1/value-median))
    if abs(1/rate-median) > min(1.1e-6, .01/rate):
        raise ValueError(f'Unrecognized sample interval: {median} s')
    return rate


async def detect_rate(host, module):
    """Observe existing packets, then use the exact nominal firmware rate."""
    stamps = []
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 10
    with streamer.get_multicast_socket(host) as sock:
        sock.setblocking(False)
        while len(stamps) < 32:
            remaining = deadline-loop.time()
            if remaining <= 0:
                raise ValueError(f'No timestamped slow stream for module {module}')
            try:
                data = await asyncio.wait_for(loop.sock_recv(sock, streamer.LONG_PACKET_SIZE), remaining)
            except asyncio.TimeoutError as exc:
                raise ValueError(f'No timestamped slow stream for module {module}') from exc
            packet = streamer.ReadoutPacket(data)
            if packet.module+1 == module:
                stamp = streamer.ts_to_seconds(packet.ts)
                if stamp is not None:
                    stamps.append(stamp)
            await asyncio.sleep(0)
    return rate_from_timestamps(stamps)


def load_catalog(path, geometry_path, board, module):
    path, geometry_path = Path(path), Path(geometry_path)
    raw = pickle.loads(path.read_bytes())
    original = raw.get('catalog', raw)
    if original['module'] != module:
        raise ValueError('Catalog module does not match requested module')
    geometry_hash = hashlib.sha256(geometry_path.read_bytes()).hexdigest()
    selected = copy.deepcopy(original)
    selected['resonators'] = {}
    for name, entry in original['resonators'].items():
        m = entry.get('notes', {}).get('spatial_mapping', {})
        if not m.get('eligible_for_live_map'):
            continue
        if (m.get('board') != board or m.get('live_module') != module or
                m.get('live_channel') != entry['channel'] or m.get('synthetic') or
                m.get('tone_role') != 'detector' or m.get('status') != 'best_guess'):
            raise ValueError(f'Inconsistent hardware mapping for {name}')
        if m['sources']['geometry']['sha256'] != geometry_hash:
            raise ValueError('Geometry differs from the catalog mapping source')
        selected['resonators'][name] = copy.deepcopy(entry)
    catalog = ResonatorCatalog.from_dict(selected)
    if not len(catalog):
        raise ValueError('No mapped calibrated detectors in catalog')
    channels = [r.channel for r in catalog]
    pixels = [r.notes['spatial_mapping']['gds_resonator_id'] for r in catalog]
    if len(set(channels)) != len(channels) or len(set(pixels)) != len(pixels):
        raise ValueError('Duplicate channel or spatial pixel')
    for r in catalog:
        transform = display_transform(r.bias.df_calibration, 'iq', 'counts', 'df', 'Hz')
        if transform is None or not np.isfinite(transform[0]) or abs(transform[0]) == 0:
            raise ValueError(f'Invalid df calibration for {r.name}')
    geo = json.loads(geometry_path.read_text())
    metadata = dict(source=f'CRS {board} · module {module}', synthetic=False,
                    passive_receiver=True, board=board, module=module,
                    catalog_path=str(path.resolve()), catalog_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    excluded_catalog_entries=len(original['resonators'])-len(catalog),
                    tuning_state_basis='User-selected tuning catalog; no board configuration or verification RPCs',
                    mapping_notice='Provisional frequency-order placements; crossings ignored; sensitive to matching settings.',
                    history_frames=600,
                    geometry=[dict(id=p['port'], x_um=p['x_um'], y_um=p['y_um'])
                              for p in geo['resonators'] if p['role']=='science'],
                    detectors=[dict(name=r.name, channel=r.channel, **r.notes['spatial_mapping']) for r in catalog])
    return catalog, metadata
