# S01 TiN spatial mapping

This is a best-guess association of the 291 accepted candidates in the **module-2 S01pig** netanal with the 311 TiN science resonators in the supplied GDS. The Nb calibration resonator S311 is excluded. Identity is inferred from frequency order; crossings are ignored.

## Outputs

- `mapping.json`: all candidate-to-GDS assignments, names, recording/channel associations, residuals, alternative assignments from parameter variations, and unassigned GDS resonators.
- `mapping.tsv`: compact table for inspection; `netanal_index` is zero-based in increasing frequency order.
- `catalog_full_spatial.pkl`: full 291-detector catalog from the S01pig module-2 multisweep, with original names and channel bindings, added spatial metadata, and explicit noise-recording associations. All 291 netanal candidates are already present; no synthetic entries were needed.
- `catalog_full_original.pkl`: unmodified full catalog dictionary extracted from the multisweep.
- `catalog_spatial.pkl`: the 112629 noise recording's catalog, containing 60 detectors and their 60 off-resonance reference tones.
- `catalog_spatial_112834.pkl`: the 112834 recording's catalog, containing eight detectors and eight references.
- `catalog_original*.pkl`: unmodified catalog dictionaries extracted from the corresponding noise indexes.
- `geometry.json`: 311 science-resonator positions and geometric frequency estimates.
- `mapping_overview.png`: frequency fit and spatial distribution.

The original GDS, netanal, multisweep, noise indexes, and timestreams are not modified. Input SHA-256 fingerprints are recorded in `mapping.json`.

## Method and interpretation

The reference is the main-capacitor geometry estimate from the earlier GDS audit, with the assumed 5.12 nH TiN inductance. A single multiplicative factor accounts for the overall frequency displacement. The mapping minimizes

`sum(((measured_MHz - scale * geometry_MHz) / 1.5)**2) + 9 * number_of_skipped_items`

with monotonic one-to-one matches and skips permitted in both lists. A scale search from 0.345 to 0.370 is followed by alternating alignment and least-squares scale refinement from the best five starting points. The 1.5 MHz scatter allowance is an analysis choice, not a measured uncertainty; it permits all accepted candidates to receive a best-guess position. Twenty unused GDS identities are unassigned, not established detector failures.

Twenty-one sensitivity trials use scale offsets of -0.001, -0.0005, -0.00025, 0, 0.00025, 0.0005, and 0.001, and scatter allowances of 1.0, 1.5, and 2.0 MHz. `sensitivity_same_assignment_fraction` is the fraction of these trials retaining an identity. It is **not a probability** of correct identification. It does not cover crossings or errors in the physical model. Alternative identities and their run counts are retained.

The full multisweep catalog contains 291 original names. Its hardware-quantized bias frequencies link uniquely to all 291 netanal candidates, with a maximum difference of 294.71 Hz. All 60 detector names in the noise catalogs occur in the full catalog, and their netanal associations agree. No missing netanal entries needed to be added.

Names in the noise catalogs are linked to the nearest netanal candidate using the saved bias sweep's `original_center_frequency`, allowing 1 kHz for quantization. All 60 links are unique and within 0.3 kHz. These bookkeeping links are much tighter than the approximate frequency-to-GDS association.

## Coordinates and off-resonance tones

`x_um` and `y_um` are the bounding-box centre of the active TiN meander, excluding the two galvanic patches, extracted directly from GDS layer 104. They are not the rounded feedline port coordinates from the historical map. The native GDS chip is 25000 by 10000 micrometres; origin is lower-left, x increases right, y increases up. No mounting rotation or reflection is applied.

An `_offres` entry inherits its parent detector's spatial association, but has `tone_role="off_resonance_reference"`. It is not an additional physical detector. Its original channel, frequency, and calibration remain intact.

## Load a spatial catalog and locate a timestream

Use the rfmux-tuning-headless environment:

```python
from pathlib import Path
import pickle
import h5py
from rfmux.core.resonators import ResonatorCatalog

root = Path('/home/maclean/code/test_maps')
with (root / 's01_spatial_mapping/catalog_spatial.pkl').open('rb') as handle:
    catalog = ResonatorCatalog.from_dict(pickle.load(handle))

r = catalog['YEDE']
m = r.notes['spatial_mapping']
print(r.name, r.channel, m['gds_resonator_id'], m['x_um'], m['y_um'])
with h5py.File(root / m['timestream_file'], 'r') as h:
    I = h[m['slow_i_path']][:]
    Q = h[m['slow_q_path']][:]
```

For detector images, select entries whose `notes['spatial_mapping']['tone_role'] == 'detector'`. Use the catalog for the recording being read: channel numbers are recording-specific, and names and stored associations join recordings safely. The stored data units here are volts. This mapping does not perform timestream calibration or establish a common time origin between recordings.

## Reproduce

```bash
/home/maclean/code/cryopatchkids/.venv/bin/python /home/maclean/code/test_maps/s01_spatial_mapping/extract_geometry.py
/home/maclean/code/rfmux-tuning-headless/.venv/bin/python /home/maclean/code/test_maps/s01_spatial_mapping/build_mapping.py
```

The scripts use the existing environments and source checkout, and write only derived outputs. The builder preserves every original catalog field and calibration array, checks the output through the actual `ResonatorCatalog.from_dict()`/`to_dict()` round trip, verifies referenced HDF5 channel datasets, checks uniqueness and frequency order, and fingerprints original input files before and after.

## Use the full catalog across recordings

The full catalog's channel numbers belong to the multisweep, **not** to the later noise recordings. For example, look up a detector by its stable name, then select its explicit recording association. Detectors absent from the available noise recordings have an empty association list.

```python
with (root / 's01_spatial_mapping/catalog_full_spatial.pkl').open('rb') as handle:
    full_catalog = ResonatorCatalog.from_dict(pickle.load(handle))

r = full_catalog['YEDE']
m = r.notes['spatial_mapping']
detector_recordings = [a for a in m['recording_associations']
                      if a['tone_role'] == 'detector']
for a in detector_recordings:
    print(a['recording'], a['module'], a['channel'])
    with h5py.File(root / a['recording'], 'r') as h:
        I = h[a['slow_i_path']][:]
        Q = h[a['slow_q_path']][:]
```

Reference-tone associations are also retained, with `tone_role='off_resonance_reference'`. These share the parent detector position, but should not be counted as additional detectors. The full catalog retains the original multisweep bias state; the recording-specific catalogs retain their later noise bias and calibration state. Do not replace one with the other for calibrating historical data.

The unrelated module-1 H01 multisweep and module-1 wide netanal in the input folder are intentionally excluded. The builder selects the S01pig module-2 files explicitly.
