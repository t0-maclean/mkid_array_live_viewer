"""Build binned spatial detector frames and a portable offline frame player."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import sys

os.environ.setdefault('MPLCONFIGDIR','/tmp/s01_movies_mpl')
os.environ.setdefault('NUMBA_CACHE_DIR','/tmp/s01_movies_numba')
import h5py
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image


def build(root, out, bin_samples=60):
    sys.path.insert(0,'/home/maclean/code/rfmux-tuning-headless')
    from rfmux.core.resonators import ResonatorCatalog
    from rfmux.pulse_capture.analysis import display_transform
    out.mkdir(parents=True,exist_ok=True)
    mapping_path=root/'s01_spatial_mapping/mapping.json'
    geometry_path=root/'s01_spatial_mapping/geometry.json'
    mapping=json.loads(mapping_path.read_text())
    geometry=json.loads(geometry_path.read_text())
    inputs=[mapping_path,geometry_path]
    recordings=[]
    source_paths=[]
    for key,filename in [('112629','catalog_spatial.pkl'),('112834','catalog_spatial_112834.pkl')]:
        catpath=root/'s01_spatial_mapping'/filename
        inputs.append(catpath)
        catalog=ResonatorCatalog.from_dict(pickle.load(catpath.open('rb')))
        detectors=[r for r in catalog if r.notes['spatial_mapping']['tone_role']=='detector']
        source=root/detectors[0].notes['spatial_mapping']['timestream_file']
        source_paths.append(source)
        with h5py.File(source,'r') as h:
            t=np.asarray(h['tod/slow/time'],dtype=float)
            fs=float(h['metadata'].attrs['sample_rate_slow'])
            assert np.all(np.isfinite(t)) and np.all(np.diff(t)>0)
            assert np.allclose(np.diff(t),1/fs,rtol=1e-5,atol=1e-8),'Time gaps need explicit handling'
            starts=np.arange(0,len(t),bin_samples)
            counts=np.minimum(bin_samples,len(t)-starts)
            relative=t-t[0]
            centers=np.add.reduceat(relative,starts)/counts
            ends=relative[starts]+counts/fs
            values=[];info=[];baseline=[]
            for r in detectors:
                m=r.notes['spatial_mapping']
                assert root/m['timestream_file']==source
                I=np.asarray(h[m['slow_i_path']],dtype=float)
                Q=np.asarray(h[m['slow_q_path']],dtype=float)
                assert I.shape==Q.shape==t.shape and np.all(np.isfinite(I)) and np.all(np.isfinite(Q))
                group=h[m['slow_i_path']].parent
                units=str(group.attrs.get('stored_units',h['metadata'].attrs['stored_units']))
                basis=str(group.attrs.get('trigger_basis',h['metadata'].attrs['trigger_basis']))
                transform=display_transform(r.bias.df_calibration,basis,units,'df','Hz')
                assert transform is not None and transform[1]=='Hz',r.name
                factor=transform[0]
                # No common-mode or off-resonance-reference subtraction.
                z=I+1j*Q
                mean=z.mean()
                df=((z-mean)*factor).real
                binned=np.add.reduceat(df,starts)/counts
                assert abs(np.dot(binned,counts)/len(t)) < 1e-6
                # Check block mean independently at the first and final bins.
                for k in [0,len(starts)-1]:
                    assert np.isclose(binned[k],df[starts[k]:starts[k]+counts[k]].mean(),atol=1e-8)
                values.append(binned)
                baseline.append({'name':r.name,'mean_stored_I':float(mean.real),'mean_stored_Q':float(mean.imag),
                                 'stored_basis':basis,'stored_units':units,
                                 'conversion_to_df_Hz_real':float(factor.real),'conversion_to_df_Hz_imag':float(factor.imag)})
                info.append(dict(name=r.name,channel=r.channel,gds_id=m['gds_resonator_id'],
                                 x_mm=m['x_um']/1000,y_mm=m['y_um']/1000,
                                 mapping_status=m['status']))
            values=np.array(values).T
            np.savez_compressed(out/f'binned_{key}.npz',df_hz=values,time_center_s=centers,
                time_start_s=relative[starts],time_end_s=ends,sample_count=counts,
                names=np.array([r['name'] for r in info]),channels=np.array([r['channel'] for r in info]),
                gds_ids=np.array([r['gds_id'] for r in info]),
                x_um=np.array([r['x_mm']*1000 for r in info]),y_um=np.array([r['y_mm']*1000 for r in info]))
            recordings.append(dict(id=key,label=f'{key[:2]}:{key[2:4]}:{key[4:]} · {len(info)} detectors',
                source=str(source.relative_to(root)),catalog=str(catpath.relative_to(root)),
                sample_rate_hz=fs,source_sample_count=len(t),bin_samples=bin_samples,
                frame_count=len(starts),source_time_origin_s=float(t[0]),
                duration_s=float(ends[-1]),time_center_s=centers.tolist(),
                time_start_s=relative[starts].tolist(),time_end_s=ends.tolist(),
                sample_count=counts.tolist(),detectors=info,baselines=baseline,
                df_hz=values.tolist()))
    limit=float(np.ceil(max(np.max(np.abs(r['df_hz'])) for r in recordings)/100)*100)
    payload=dict(title='S01 · detector signals across the chip',units='Hz',color_limit_hz=limit,
        signal='Estimated frequency change relative to each detector’s full-recording mean',
        method='Block average of calibrated IQ projection; no reference subtraction; final partial bin retained',
        coordinate_system=geometry['coordinate_system'],
        geometry=[dict(gds_id=r['port'],x_mm=r['x_um']/1000,y_mm=r['y_um']/1000) for r in geometry['resonators']],
        unassigned_gds_ids=[r['gds_resonator_id'] for r in mapping['unmatched_design_resonators']],
        recordings=recordings)
    from matplotlib.colors import to_hex
    payload['palette']=[to_hex(plt.get_cmap('RdBu_r')(i/255)) for i in range(256)]
    (out/'frames.json').write_text(json.dumps(payload,separators=(',',':'))+'\n')
    template=Path(__file__).with_name('player_template.html').read_text()
    # All player data are local and embedded; no server or network is required.
    (out/'player.html').write_text(template.replace('__DATA__',json.dumps(payload,separators=(',',':'))))
    hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    manifest=dict(bin_samples=bin_samples,color_limit_hz=limit,units='Hz',
        formula='df = Re[(stored_IQ - full_recording_mean_IQ) * display_transform(calibration, stored_basis, stored_units, df, Hz)]',
        filtering='Non-overlapping block means (boxcar low-pass then decimation); no peak-preserving event extraction',
        separate_recordings=True,time_reference='Seconds since first stored slow-stream sample, separately for each recording; HDF5 time used directly',
        original_files_modified=False,input_sha256=hashes,
        recordings=[{k:v for k,v in r.items() if k not in ['df_hz','baselines']} for r in recordings])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    # Scientific frame series, with one common linear colour scale for all frames.
    for rec in recordings:
        frame_dir=out/f'frames_{rec["id"]}';frame_dir.mkdir(exist_ok=True)
        fig,ax=plt.subplots(figsize=(12,6),dpi=100)
        fig.subplots_adjust(left=.075,right=.88,bottom=.17,top=.81)
        active={d['gds_id'] for d in rec['detectors']}
        inactive=[p for p in payload['geometry'] if p['gds_id'] not in active]
        ax.scatter([p['x_mm'] for p in inactive],[p['y_mm'] for p in inactive],s=16,color='#d9dee4',label='Not recorded')
        unassigned=[p for p in payload['geometry'] if p['gds_id'] in payload['unassigned_gds_ids']]
        ax.scatter([p['x_mm'] for p in unassigned],[p['y_mm'] for p in unassigned],marker='x',s=16,color='#919ba5',label='Unassigned GDS')
        scat=ax.scatter([p['x_mm'] for p in rec['detectors']],[p['y_mm'] for p in rec['detectors']],
            c=rec['df_hz'][0],s=72,cmap='RdBu_r',vmin=-limit,vmax=limit,edgecolors='#263342',linewidths=.6)
        ax.set(xlim=(0,25),ylim=(0,10),xlabel='GDS x (mm)',ylabel='GDS y (mm)')
        ax.set_aspect('equal');ax.legend(loc='upper center',ncol=2,fontsize=8,frameon=False)
        cbax=fig.add_axes([.91,.23,.018,.48]);fig.colorbar(scat,cax=cbax,label='Estimated Δf (Hz)')
        title=fig.suptitle('',fontsize=14,y=.96)
        fig.text(.5,.88,'Relative to each detector’s recording mean · fixed colour scale · provisional pixel identities',ha='center',fontsize=9,color='#52606d')
        footer=fig.text(.5,.055,'',ha='center',fontsize=10)
        for i,vals in enumerate(rec['df_hz']):
            scat.set_array(np.array(vals))
            title.set_text(f'S01 · {len(rec["detectors"])} recorded detectors · t = {rec["time_center_s"][i]:.3f} s')
            footer.set_text(f'Frame {i+1}/{rec["frame_count"]}   |   bin {rec["time_start_s"][i]:.3f}–{rec["time_end_s"][i]:.3f} s   |   {rec["sample_count"][i]} samples averaged')
            fig.savefig(frame_dir/f'frame_{i:04d}.png')
        plt.close(fig)
        # GIF previews are convenient exports; the HTML player preserves exact frame stepping.
        images=[]
        for i in range(rec['frame_count']):
            with Image.open(frame_dir/f'frame_{i:04d}.png') as im:
                images.append(im.convert('RGB').quantize(colors=128))
        durations=[max(10,round((b-a)*1000/10)*10) for a,b in zip(rec['time_start_s'],rec['time_end_s'])]
        images[0].save(out/f'preview_{rec["id"]}.gif',save_all=True,append_images=images[1:],duration=durations,disposal=2)
        for im in images:im.close()
        print(f'{rec["id"]}: {rec["source_sample_count"]} samples -> {rec["frame_count"]} frames; {len(rec["detectors"])} detectors; {rec["duration_s"]:.3f} s',flush=True)
    # Copy a representative frame as a static preview without changing the sequence.
    import shutil
    preview_index=min(97,recordings[0]['frame_count']-1)
    shutil.copy2(out/f'frames_112629/frame_{preview_index:04d}.png',out/'preview.png')
    print('Fixed colour limits:',-limit,limit,'Hz',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path('/home/maclean/code/test_maps'))
    p.add_argument('--output',type=Path,default=Path(__file__).resolve().parent)
    p.add_argument('--bin-samples',type=int,default=60)
    args=p.parse_args()
    if args.bin_samples<1:p.error('--bin-samples must be positive')
    build(args.root,args.output,args.bin_samples)
