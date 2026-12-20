# Current tuning reference chain

This workflow builds **GDS pixel ↔ full netanal candidate ↔ named multisweep ↔ current catalog channel** for CRS 0162 module 2, without changing source measurements or rfmux. It does not configure the board or start acquisition.

## Selected measurement set

The latest compatible products found on Warwick for the requested run were:

- `netanal_20261219_201031_M2_S01_resfind_detail.pkl`
- `multisweep_20261219_201251_mod2_s01pig_resfind_narrow_notpruned.pkl`
- `bias_catalog_20261219_201324.pkl`

Original directory: `/home/maclean_crs/rfmux_data/session_20261219_185312_cooldown_mod2_s01pig/`.
Local `inputs/` contains byte-for-byte copies. Paths, recorded original paths and SHA-256 fingerprints appear in `reference_chain.json`. Filename timestamps are retained as source labels, not converted into an assumed acquisition timezone.

Results in `derived_20261219_201324/`:

- 284 accepted search candidates, 284 named multisweep entries and 284 bias catalog entries.
- Every catalog entry has a unique, verified search/sweep association and valid df calibration.
- Maximum search-to-quantized-sweep-centre offset: **296.645 Hz**. All saved bias sweep centres equal their multisweep input centres. Every catalog entry agrees with the multisweep's bias report in this run.
- All 284 candidates receive a **provisional** distinct GDS association; 27 of 311 science positions remain unassigned. The Nb calibration resonator is excluded.
- Geometry scale 0.3562451751; residual RMS 0.855237 MHz. These residuals describe a rough geometry model, not the precision of the file-to-file association.

## Association rules and gaps

The full netanal list establishes the spatial mapping, regardless of which candidates were subsequently biased. Each multisweep input centre must have exactly one netanal candidate within 1 kHz, and no two names may claim the same candidate. We do not silently choose the closest member of an ambiguous group.

A catalog name is linked only if its saved `bias_sweep.original_center_frequency` agrees with that named multisweep input (1 Hz tolerance), and its saved frequency and IQ-volts arrays exactly match an actual named result in the multisweep. For this initial search-to-sweep construction, a name alone is insufficient. Unresolved entries remain in the output catalog with their original fields intact and no invented position. No looser fallback using the shifted final bias tone is used.

The report keeps netanal frequency-sort indices, original candidate-list indices, raw netanal sample indices, sweep result paths/steps/directions, original sweep channels and current catalog channels. Identities are scoped to fingerprinted files; names are not assumed globally unique across independent searches.

`search_mapping` retains every accepted search candidate, including those absent from a future biased subset. `catalog_links` retains every current catalog entry, including unresolved ones. `unassigned_gds` contains geometry positions without a match. No search for additional dips has been performed: unassigned positions are **not confirmed missed resonances or failed detectors**. The search itself may omit resonances or contain spurious candidates.

The GDS association reuses the existing monotonic alignment with skips, the 0.345–0.370 scale search, 1.5 MHz scatter allowance and skip penalty 9. Frequency crossings remain ignored. All 21 existing scale/scatter sensitivity trials and their alternative identities are retained. **None of this run's GDS assignments is unchanged in all trials.** Many middle-band identities change substantially; these are demonstration-quality best guesses, not verified physical identifications. Sensitivity fractions are not probabilities. Coordinates remain native GDS micrometres at TiN meander centres with no rotation/reflection.

## Products and use

- `catalog_spatial.pkl`: native `ResonatorCatalog.to_dict()` representation; load with `ResonatorCatalog.from_dict()`.
- `bias_catalog_spatial.pkl`: original measurement envelope with the enriched catalog under `catalog`.
- `reference_chain.json`: complete provenance, associations, sensitivity alternatives and summary.
- `reference_chain.tsv`: readable full-search index, names, positions and subset membership.
- `mapping_overview.png`: position, frequency-residual and sensitivity diagnostic. Colours show search-centre MHz, not streaming data.

All additions to catalog entries live under `notes['spatial_mapping']`. Original names, channels, bias fields, calibration and arrays are preserved, and native serialization round trips are checked. `eligible_for_live_map` selects resolved detector entries with a positive tone amplitude, channel and valid df transform. This is eligibility based on the saved catalog; it does not establish that the board is still in that state. Reference tones inherit their parent's position but are not extra pixels. No raw I/Q is transformed or rotated by the mapping builder.

The passive hardware live-view adapter now consumes this catalog. Its [retuning workflow](../live_view/README.md#updating-after-retuning) inherits established positions by matching names, as agreed with the user, without requiring a multisweep. An optional new netanal rebuilds the spatial alignment and links directly through saved catalog original sweep centres. It retains the original search chain and records successive tuning associations. New names remain unresolved.

## Reproduce on Warwick

Use explicit paths to pin a coherent run; do not independently select the newest files each time. A new output directory is required, so older derived runs are never overwritten.

```bash
cd /home/maclean_crs/code/test_maps
export PYTHONDONTWRITEBYTECODE=1
export NUMBA_CACHE_DIR=/tmp/test-maps-numba
export MPLCONFIGDIR=/tmp/test-maps-mpl
measurement_dir=/home/maclean_crs/rfmux_data/session_20261219_185312_cooldown_mod2_s01pig
/home/maclean_crs/CRS/bin/python3 tuning_mapping/build_chain.py \
  --netanal "$measurement_dir/netanal_20261219_201031_M2_S01_resfind_detail.pkl" \
  --multisweep "$measurement_dir/multisweep_20261219_201251_mod2_s01pig_resfind_narrow_notpruned.pkl" \
  --bias-catalog "$measurement_dir/bias_catalog_20261219_201324.pkl" \
  --geometry s01_spatial_mapping/geometry.json \
  --output tuning_mapping/derived_20261219_201324
/home/maclean_crs/CRS/bin/python3 tuning_mapping/plot_chain.py \
  tuning_mapping/derived_20261219_201324/reference_chain.json s01_spatial_mapping/geometry.json
/home/maclean_crs/CRS/bin/python3 -m unittest discover -s tuning_mapping -v
```

Five regression tests cover smaller biased subsets with reassigned channels, ambiguous/duplicate associations, a reused name with inconsistent sweep data, absent calibration, and reference-tone treatment. Each enrichment also checks original-field preservation, native catalog round trips and unique candidate/pixel/channel associations. Source hashes are checked before and after building. The diagnostic was visually inspected locally.

The builder also accepts no `--multisweep` argument. In this mode, search links
use the bias catalog's saved original sweep centres (1 kHz unique-candidate
tolerance), with no separate sweep-array cross-check. If these centres have moved in
later tuning, named input catalogs in nearby `multisweep*.pkl` files can
automatically recover the search origins. Conflicting candidates remain
unresolved, and every used association file is fingerprinted and recorded. This is the mode used
for new-netanal rebuilds from the live viewer. All existing provenance, source
preservation, native round-trip and uniqueness checks still apply.

Automatic association lookup is restricted to multisweeps whose saved creation
labels fall between the selected netanal and bias catalog in the same directory.
This excludes reused names from earlier searches. These local labels are not
converted to UTC. Without usable creation metadata, only direct saved-centre
links are used.
