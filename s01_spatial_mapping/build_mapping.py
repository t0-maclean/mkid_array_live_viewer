"""Map the saved S01 netanal candidates to GDS positions and enrich saved catalogs.

Run with the rfmux-tuning-headless environment; raw measurements are read only.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import pickle
import sys

os.environ.setdefault('NUMBA_CACHE_DIR', '/tmp/s01_mapping_numba')
os.environ.setdefault('MPLCONFIGDIR', '/tmp/s01_mapping_matplotlib')
import numpy as np
from alignment import align


def equal(a, b):
    if isinstance(a, np.ndarray):
        return isinstance(b, np.ndarray) and np.array_equal(a, b, equal_nan=True)
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(equal(x,y) for x,y in zip(a,b))
    if isinstance(a, float) and np.isnan(a):
        return isinstance(b, float) and np.isnan(b)
    if isinstance(b, (dict, list, tuple, np.ndarray)):
        return False
    return a == b


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit_scale(g, f, sigma=1.5, penalty=9.):
    # Broad initial search, then refine the best five starts by alternating
    # exact sequence alignment and least-squares scale estimation.
    starts = []
    for s in np.linspace(.345, .370, 251):
        score, mapping = align(g, f, s, sigma, penalty)
        starts.append((score, s, mapping))
    best = None
    for _, s, mapping in sorted(starts, key=lambda x:x[0])[:5]:
        for iteration in range(100):
            good = mapping >= 0
            x, y = g[mapping[good]], f[good]
            new_s = float(x @ y / (x @ x))
            score, new_mapping = align(g, f, new_s, sigma, penalty)
            converged = abs(s-new_s) < 1e-12 and np.array_equal(mapping,new_mapping)
            s, mapping = new_s, new_mapping
            if converged:
                break
        if best is None or score < best[0]:
            best = (float(score), s, mapping)
    return best


def main(root, output, rfmux_root):
    output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0,str(rfmux_root))
    from rfmux.core.resonators import ResonatorCatalog, Resonator, BiasPoint
    import h5py
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    netanal = root/'s01_pig/netanal_20261210_104910_S01pig_r1c5_mod2_resfind.pkl'
    geometry_path = output/'geometry.json'
    geometry = json.loads(geometry_path.read_text())
    gds = next(root.glob('S01*.gds'))
    multisweep = root/'s01_pig/multisweep_20261210_105341_S01pig_r1c5_mod2_lowpower.pkl'
    inputs = [netanal,gds,multisweep,root/'s01_tin_frequency_audit/frequency_estimates.json']
    catalog_sources = sorted((root/'s01_pig').rglob('noise_index.pkl'))
    inputs += catalog_sources
    before = {str(p):digest(p) for p in inputs}
    na = pickle.load(netanal.open('rb'))
    module_id, block = next(iter(na.items()))
    candidates = sorted(block['results']['resonance_search']['candidates'],key=lambda c:c['frequency_hz'])
    f = np.array([c['frequency_hz'] for c in candidates])/1e6
    design = sorted(geometry['resonators'],key=lambda r:r['geometry_LC_MHz'])
    g = np.array([r['geometry_LC_MHz'] for r in design])
    score, scale, assignment = fit_scale(g,f)
    good = assignment>=0
    assert len(set(assignment[good])) == int(good.sum())
    assert np.all(np.diff(assignment[good])>0)
    residual = f[good]-scale*g[assignment[good]]
    sensitivity = []
    settings = []
    for sigma in [1.,1.5,2.]:
        for delta in [-.001,-.0005,-.00025,0.,.00025,.0005,.001]:
            _, trial = align(g,f,scale+delta,sigma,9.)
            sensitivity.append(trial)
            settings.append(dict(scale=scale+delta,scatter_MHz=sigma,skip_penalty=9.))
    sensitivity = np.array(sensitivity)
    measured = []
    for j,c in enumerate(candidates):
        i = int(assignment[j])
        alternatives, counts = np.unique(sensitivity[:,j],return_counts=True)
        record = dict(netanal_index=j,measured_frequency_hz=float(f[j]*1e6),
                      names=[], reference_names=[], recording_associations=[],
                      status='best_guess' if i>=0 else 'unmatched',
                      sensitivity_same_assignment_fraction=float(np.mean(sensitivity[:,j]==i)),
                      sensitivity_alternatives=[dict(gds_resonator_id=design[int(k)]['port'] if k>=0 else None,
                                                    runs=int(n)) for k,n in zip(alternatives,counts)],
                      candidate_depth_db=c['depth_db'],candidate_q_estimate=c['q_estimate'])
        if i>=0:
            d=design[i]
            record.update(gds_resonator_id=d['port'],x_um=d['x_um'],y_um=d['y_um'],
                          inductor_bbox_um=d['inductor_bbox_um'],
                          design_geometry_frequency_hz=float(g[i]*1e6),
                          scaled_design_frequency_hz=float(scale*g[i]*1e6),
                          residual_hz=float((f[j]-scale*g[i])*1e6),
                          target_frequency_hz=d['target_MHz']*1e6)
        measured.append(record)

    catalog_summaries=[]
    name_links={}
    for source in catalog_sources:
        original=pickle.load(source.open('rb'))['catalog']
        catalog=ResonatorCatalog.from_dict(copy.deepcopy(original))
        stamp=source.parent.name.split('_')[-1].split('.')[0]
        main_recording=stamp=='112629'
        filename='catalog_spatial.pkl' if main_recording else f'catalog_spatial_{stamp}.pkl'
        original_filename='catalog_original.pkl' if main_recording else f'catalog_original_{stamp}.pkl'
        original_catalog=copy.deepcopy(catalog.to_dict())
        parent_links={}
        for r in catalog:
            if r.name.endswith('_offres'):
                continue
            sweep=r.bias.bias_sweep
            link_frequency=float(sweep['original_center_frequency']) if sweep else float(r.bias.frequency_hz)
            distances=abs(f*1e6-link_frequency)
            nearest=np.argsort(distances)
            j=int(nearest[0])
            # Saved sweep centres are hardware-quantized; allow 1 kHz.
            # A fallback bias-tone link has a wider, explicitly recorded tolerance.
            tolerance=1000 if sweep else 25000
            assert distances[j]<tolerance,(r.name,distances[j])
            assert distances[nearest[1]]>distances[j],r.name
            if r.name in name_links:
                assert name_links[r.name]==j
            name_links[r.name]=j
            parent_links[r.name]=(j,link_frequency,'bias_sweep.original_center_frequency' if sweep else 'bias.frequency_hz')
        assert len({v[0] for v in parent_links.values()})==len(parent_links)
        tod=source.with_name('noise_tod.h5')
        with h5py.File(tod,'r') as h:
            for r in catalog:
                reference=r.name.endswith('_offres')
                parent=r.name[:-7] if reference else r.name
                j,link_frequency,link_method=parent_links[parent]
                m=measured[j]
                metadata={k:copy.deepcopy(v) for k,v in m.items()
                          if k not in ('names','reference_names','recording_associations')}
                metadata.update(mapping_version=1,chip_id='S01',
                                coordinate_system=geometry['coordinate_system'],
                                tone_role='off_resonance_reference' if reference else 'detector',
                                parent_detector_name=parent,
                                catalog_netanal_association_method=link_method,
                                catalog_link_frequency_hz=link_frequency,
                                catalog_link_minus_netanal_hz=float(link_frequency-f[j]*1e6),
                                scale_factor=scale,
                                method='Monotonic frequency alignment with skips; crossings ignored',
                                source_catalog=str(source.relative_to(root)),
                                source_netanal=str(netanal.relative_to(root)),
                                source_gds=gds.name,
                                timestream_file=str(tod.relative_to(root)),
                                slow_i_path=f'/tod/slow/channel_{r.channel}/I',
                                slow_q_path=f'/tod/slow/channel_{r.channel}/Q')
                assert metadata['slow_i_path'] in h and metadata['slow_q_path'] in h
                r.notes['spatial_mapping']=metadata
                name_key='reference_names' if reference else 'names'
                if r.name not in m[name_key]:m[name_key].append(r.name)
                m['recording_associations'].append(dict(name=r.name,channel=r.channel,
                    module=catalog.module,recording=str(tod.relative_to(root)),tone_role=metadata['tone_role'],
                    slow_i_path=metadata['slow_i_path'],slow_q_path=metadata['slow_q_path']))
        enriched=catalog.to_dict()
        # Verify every original field, including calibration arrays, after removing only the added metadata.
        stripped=copy.deepcopy(enriched)
        for rd in stripped['resonators'].values():del rd['notes']['spatial_mapping']
        assert equal(original_catalog,stripped)
        assert equal(original, stripped), 'Source dictionary changed beyond spatial metadata'
        with (output/filename).open('wb') as out:pickle.dump(enriched,out,protocol=pickle.HIGHEST_PROTOCOL)
        with (output/original_filename).open('wb') as out:pickle.dump(original,out,protocol=pickle.HIGHEST_PROTOCOL)
        reloaded=ResonatorCatalog.from_dict(pickle.load((output/filename).open('rb')))
        assert equal(enriched,reloaded.to_dict())
        for r in reloaded:
            if r.name.endswith('_offres'):
                a=r.notes['spatial_mapping'];b=reloaded[r.name[:-7]].notes['spatial_mapping']
                assert a['gds_resonator_id']==b['gds_resonator_id'] and a['x_um']==b['x_um'] and a['y_um']==b['y_um']
        catalog_summaries.append(dict(source=str(source.relative_to(root)),output=filename,
            entries=len(catalog),detectors=len(parent_links),references=len(catalog)-len(parent_links)))

    # The full multisweep catalog retains its own channel bindings. Noise
    # recordings are joined by identity and explicit per-recording channels.
    ms_data=pickle.load(multisweep.open('rb'))
    ms_block=ms_data[module_id]
    original_full=copy.deepcopy(ms_block['call_params']['catalog'])
    full=ResonatorCatalog.from_dict(copy.deepcopy(original_full))
    assert full.module==block['module']
    full_links={}
    catalog_join_deltas=[]
    for r in full:
        distances=abs(f*1e6-r.bias.frequency_hz)
        j=int(np.argmin(distances))
        assert distances[j]<1000,(r.name,distances[j])
        assert j not in full_links.values(),r.name
        if r.name in name_links:
            assert name_links[r.name]==j,(r.name,'noise/multisweep identity mismatch')
        full_links[r.name]=j
        catalog_join_deltas.append(float(distances[j]))
    assert set(name_links).issubset(full_links), 'Noise name missing from multisweep'
    added=[]
    entries=list(full)
    used_channels={r.channel for r in entries}
    used_names={r.name for r in entries}
    for j in range(len(measured)):
        if j in full_links.values():
            continue
        name=f'NA{j:04d}'
        assert name not in used_names
        channel=max(used_channels,default=0)+1
        used_channels.add(channel);used_names.add(name)
        entries.append(Resonator(name=name,channel=channel,bias=BiasPoint(
            frequency_hz=float(f[j]*1e6),amplitude=block['results']['sweep_amplitude']),
            notes={'catalog_extension':{'source':'netanal','channel_is_provisional':True,
                   'historical_multisweep_or_noise_channel':None}}))
        full_links[name]=j;added.append(name)
    # Reconstruct through the public constructor if extensions were needed.
    if added:
        full=ResonatorCatalog(entries,module=full.module,name=full.name,
                              min_separation_hz=full.min_separation_hz)
    for r in full:
        j=full_links[r.name];m=measured[j]
        if r.name not in m['names']:m['names'].append(r.name)
        m['multisweep_name']=r.name
        m['multisweep_channel']=r.channel if r.name not in added else None
        m['master_catalog_channel']=r.channel
        r.notes['spatial_mapping']={
            **{k:copy.deepcopy(v) for k,v in m.items() if k not in ('names','reference_names')},
            'mapping_version':1,'chip_id':'S01','tone_role':'detector',
            'coordinate_system':geometry['coordinate_system'],
            'scale_factor':scale,
            'method':'Monotonic frequency alignment with skips; crossings ignored',
            'catalog_netanal_association_method':'bias.frequency_hz (hardware-quantized netanal centre)' if r.name not in added else 'new netanal entry',
            'catalog_link_minus_netanal_hz':float(r.bias.frequency_hz-f[j]*1e6),
            'source_catalog':str(multisweep.relative_to(root)) if r.name not in added else None,
            'source_netanal':str(netanal.relative_to(root)), 'source_gds':gds.name,
            'channel_scope':'multisweep' if r.name not in added else 'provisional; no historical timestream',
        }
    full_dict=full.to_dict()
    restored=copy.deepcopy(full_dict)
    for name in added:del restored['resonators'][name]
    for rd in restored['resonators'].values():del rd['notes']['spatial_mapping']
    assert equal(original_full,restored), 'Full catalog changed beyond spatial metadata'
    with (output/'catalog_full_original.pkl').open('wb') as handle:
        pickle.dump(original_full,handle,protocol=pickle.HIGHEST_PROTOCOL)
    with (output/'catalog_full_spatial.pkl').open('wb') as handle:
        pickle.dump(full_dict,handle,protocol=pickle.HIGHEST_PROTOCOL)
    roundtrip=ResonatorCatalog.from_dict(pickle.load((output/'catalog_full_spatial.pkl').open('rb')))
    assert equal(full_dict,roundtrip.to_dict())
    assert len(full)==len(measured)
    assert len({r.notes['spatial_mapping']['netanal_index'] for r in full})==len(measured)
    # Check full-catalog noise associations against each saved recording catalog.
    for cs in catalog_summaries:
        nc=ResonatorCatalog.from_dict(pickle.load((output/cs['output']).open('rb')))
        for r in nc:
            parent=r.name[:-7] if r.name.endswith('_offres') else r.name
            a=full[parent].notes['spatial_mapping'];b=r.notes['spatial_mapping']
            assert (a['gds_resonator_id'],a['x_um'],a['y_um'])==(b['gds_resonator_id'],b['x_um'],b['y_um'])
            assert any(link['name']==r.name and link['channel']==r.channel
                       and link['recording']==b['timestream_file'] for link in a['recording_associations'])

    unmatched=[dict(gds_resonator_id=d['port'],x_um=d['x_um'],y_um=d['y_um'],
                    geometry_frequency_hz=d['geometry_LC_MHz']*1e6)
               for i,d in enumerate(design) if i not in assignment]
    summary=dict(scale_factor=scale,alignment_cost=score,scatter_allowance_MHz=1.5,skip_penalty=9.,
        cost_definition='Sum ((measured_MHz-scale*geometry_MHz)/1.5)^2 + 9 for each skipped item in either list',
        measured_candidates=len(f),science_design_resonators=len(g),matched_candidates=int(good.sum()),
        unmatched_candidates=int((~good).sum()),unmatched_design_resonators=len(unmatched),
        unique_named_detectors=len(full_links),noise_named_detectors=len(name_links),
        full_catalog_source_entries=len(original_full['resonators']),full_catalog_added_names=added,
        full_catalog_output='catalog_full_spatial.pkl',
        max_multisweep_netanal_association_error_hz=max(catalog_join_deltas),
        unnamed_candidates=sum(not r['names'] for r in measured),
        residual_rms_MHz=float(np.sqrt(np.mean(residual**2))),
        residual_max_abs_MHz=float(max(abs(residual))),
        sensitivity_runs=len(settings),
        median_sensitivity_same_assignment_fraction=float(np.median([r['sensitivity_same_assignment_fraction'] for r in measured])),
        sensitivity_note='Parameter sensitivity only, not a probability of correct physical identity.',
        coordinate_system=geometry['coordinate_system'],catalogs=catalog_summaries,
        calibration='S311 is Nb and excluded from the TiN scale and assignments.',
        source_sha256=before)
    assert before=={str(p):digest(p) for p in inputs},'Original input changed'
    output_data=dict(summary=summary,sensitivity_settings=settings,resonances=measured,
                     unmatched_design_resonators=unmatched)
    (output/'mapping.json').write_text(json.dumps(output_data,indent=2)+'\n')

    # A human-readable table; JSON retains alternatives and per-recording associations.
    columns=['netanal_index','names','gds_resonator_id','x_um','y_um','measured_frequency_hz',
             'scaled_design_frequency_hz','residual_hz','sensitivity_same_assignment_fraction']
    import csv
    with (output/'mapping.tsv').open('w') as out:
        writer=csv.DictWriter(out,fieldnames=columns,delimiter='\t',lineterminator='\n')
        writer.writeheader()
        for r in measured:
            row={k:r.get(k,'') for k in columns};row['names']=','.join(r['names']);writer.writerow(row)

    fig,axs=plt.subplots(2,1,figsize=(12,7),gridspec_kw={'height_ratios':[1,1.3]},layout='constrained')
    axs[0].plot(scale*g[assignment[good]],f[good],'.',ms=3,color='#126b91')
    lim=[min(f)-1,max(f)+1];axs[0].plot(lim,lim,'--',color='gray',lw=1)
    axs[0].set(xlabel='Scaled GDS prediction (MHz)',ylabel='Measured resonance (MHz)',
               title=f'S01 best-guess mapping · scale {scale:.7f} · residual RMS {summary["residual_rms_MHz"]:.3f} MHz')
    scatter=axs[1].scatter([r['x_um']/1000 for r in measured if r['status']=='best_guess'],
        [r['y_um']/1000 for r in measured if r['status']=='best_guess'],
        c=[r['measured_frequency_hz']/1e6 for r in measured if r['status']=='best_guess'],s=20,cmap='viridis')
    named=[r for r in measured if r['recording_associations'] and r['status']=='best_guess']
    axs[1].scatter([r['x_um']/1000 for r in named],[r['y_um']/1000 for r in named],
                   s=65,facecolors='none',edgecolors='black',lw=.7,label='Named detector in noise catalog')
    axs[1].scatter([r['x_um']/1000 for r in unmatched],[r['y_um']/1000 for r in unmatched],
                   marker='x',s=18,c='gray',label='Unassigned GDS resonator')
    axs[1].set(xlim=(0,25),ylim=(0,10),xlabel='GDS x (mm)',ylabel='GDS y (mm)',
               title='TiN meander centres · native GDS orientation · provisional identities')
    axs[1].set_aspect('equal');axs[1].legend(loc='upper center',ncol=2,fontsize=8)
    fig.colorbar(scatter,ax=axs[1],label='Measured MHz',shrink=.8)
    fig.savefig(output/'mapping_overview.png',dpi=180)
    plt.close(fig)
    print(json.dumps({k:v for k,v in summary.items() if k not in ['source_sha256','coordinate_system','catalogs']},indent=2))
    print('Catalog outputs:',catalog_summaries)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--rfmux-root',type=Path,default=Path('/home/maclean/code/rfmux-tuning-headless'))
    args=parser.parse_args()
    main(args.root,args.output,args.rfmux_root)
