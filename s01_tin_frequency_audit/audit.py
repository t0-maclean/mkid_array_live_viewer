"""Read-only audit of the historical SEEQC TiN S01 GDS; writes JSON estimates.
Uses the original port-map inductances, not an independent inductance extraction.
Capacitance uses drawn main-electrode area, neglecting fringing and loading.
"""
from pathlib import Path
import json
import gdspy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
source = next(ROOT.glob('S01*.gds'))
port_map = Path(__file__).with_name('S01_port_map.txt')
rows = [line.split('\t') for line in port_map.read_text().splitlines()[5:]]
lib = gdspy.GdsLibrary(infile=str(source))
polys = lib.top_level()[0].get_polygons(by_spec=True)[(103, 0)]
bases = [p for p in polys if len(p) == 12 and np.allclose(np.ptp(p, axis=0), [150, 104], atol=.002)]
rects = [p for p in polys if len(p) == 4 and np.isclose(np.ptp(p, axis=0)[1], 104, atol=.002)]
assert len(bases) == 2 * len(rows) == 624
EPS0 = 8.8541878128e-12
records = []
for i, row in enumerate(rows):
    index, port, freq, inductance, x, y, orientation = row
    areas, lengths = [], []
    pair = bases[2*i:2*i+2]
    for base in pair:
        lo, hi = base.min(0), base.max(0)
        matches = [p for p in rects
                   if np.isclose(p.min(0)[1], lo[1], atol=.002)
                   and np.isclose(p.max(0)[1], hi[1], atol=.002)
                   and (np.isclose(p.min(0)[0], hi[0], atol=.002)
                        or np.isclose(p.max(0)[0], lo[0], atol=.002))]
        assert len(matches) == 1, (i, len(matches))
        ext = matches[0]
        areas.append(gdspy.Polygon(base).area() + gdspy.Polygon(ext).area())
        lengths.append(float(np.ptp(ext, axis=0)[0]))
    assert abs(areas[0]-areas[1]) < .001
    # Verify the association with the saved placement map (x is rounded to 2 sig figs).
    center = np.concatenate(pair).mean(0)
    assert abs(center[0]-float(x)) < 600 and abs(center[1]-float(y)) < 200
    L = float(inductance)
    f_target = float(freq)*1e9
    # Recover exact nominal grid frequency before comparing the area residual.
    if i != 311:
        f_target = 6e8 + round((f_target-6e8)/(2e8/311))*(2e8/311)
    C = EPS0*7.5*(areas[0]*1e-12)/(0.3e-6)/2
    f_geom = 1/(2*np.pi*np.sqrt(L*C))
    expected_area = 2/( (2*np.pi*f_target)**2 * L) * .3e-6/(EPS0*7.5)*1e12
    records.append(dict(port=port, role='calibration' if i==311 else 'science',
        target_MHz=f_target/1e6, assumed_L_nH=L*1e9,
        main_plate_area_each_um2=areas[0], extension_length_um=lengths[0],
        main_series_C_pF=C*1e12, geometry_LC_MHz=f_geom/1e6,
        area_deficit_vs_target_um2=expected_area-areas[0],
        map_x_um=float(x), map_y_um=float(y), orientation_deg=float(orientation)))
result = dict(source=str(source),historical_commit='a07c8dc',
 assumptions={'dielectric_thickness_um':.3,'relative_permittivity':7.5,
 'inductance':'Historical port-map values; not extracted independently from GDS',
 'capacitance':'Main drawn electrode areas, two equal capacitors in series; excludes coupling, fringing, ground-cutout overlap corrections and other parasitics'},
 resonators=records)
out = Path(__file__).with_name('frequency_estimates.json')
out.write_text(json.dumps(result,indent=2)+'\n')
for i in [0,1,2,3,310,311]: print(records[i])
science=records[:-1]
print('science frequency range MHz',min(r['geometry_LC_MHz'] for r in science),max(r['geometry_LC_MHz'] for r in science))
print('area deficit range', min(r['area_deficit_vs_target_um2'] for r in records),max(r['area_deficit_vs_target_um2'] for r in records))
print('output',out)
