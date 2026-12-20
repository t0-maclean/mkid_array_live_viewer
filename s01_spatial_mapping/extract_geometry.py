"""Extract this S01 release's TiN meander centres, preserving GDS polygon order."""
import argparse
import json
from pathlib import Path
import gdspy
import numpy as np


def extract(root, output):
    gds = next(root.glob('S01*.gds'))
    records = json.loads((root / 's01_tin_frequency_audit/frequency_estimates.json').read_text())['resonators']
    lib = gdspy.GdsLibrary(infile=str(gds))
    top = lib.top_level()[0]
    polys = top.get_polygons(by_spec=True)
    tin = polys[(104, 0)]
    bases = [p for p in polys[(103, 0)] if len(p) == 12 and np.allclose(np.ptp(p, axis=0), [150, 104], atol=.002)]
    assert len(tin) == 311 * 85 and len(bases) == 624
    result = []
    for i, record in enumerate(records[:311]):
        assert record['port'] == f'S{i}' and record['role'] == 'science'
        group = tin[85*i:85*(i+1)]
        assert sum(len(p) == 12 for p in group) == 60
        # The final two polygons are galvanic patches, not the active meander.
        assert all(np.allclose(np.ptp(p, axis=0), [7, 6]) for p in group[-2:])
        vertices = np.concatenate(group[:-2])
        lower, upper = vertices.min(0), vertices.max(0)
        center = (lower + upper)/2
        plates = np.concatenate(bases[2*i:2*i+2])
        hole_center = (plates.min(0) + plates.max(0))/2
        assert np.all(abs(center-hole_center) < [10, 2]), (i, center, hole_center)
        result.append(dict(record, x_um=float(center[0]), y_um=float(center[1]),
                           inductor_bbox_um=[lower.tolist(), upper.tolist()],
                           capacitor_base_bbox_um=[plates.min(0).tolist(), plates.max(0).tolist()]))
    output.write_text(json.dumps({'gds':str(gds), 'coordinate_system':
        'Native top-level GDS micrometres: x right, y up, origin chip lower-left; '
        'position is TiN meander bounding-box centre excluding galvanic patches; no cryostat rotation applied.',
        'chip_bbox_um':top.get_bounding_box().tolist(), 'resonators':result}, indent=2)+'\n')
    print(f'Extracted and checked {len(result)} meander centres to {output}')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('geometry.json'))
    args=parser.parse_args()
    extract(args.root, args.output)
