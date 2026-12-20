"""Build a derived retuning catalog without changing physical-board state."""
import copy
import hashlib
import json
from pathlib import Path
import pickle
import sys
import uuid

import numpy as np
from rfmux.core.resonators import ResonatorCatalog
from rfmux.pulse_capture.analysis import display_transform

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'s01_spatial_mapping'))
from build_mapping import equal
from hardware import load_catalog


def read_product(path):
    path=Path(path).expanduser().resolve(strict=True)
    if path.suffix != '.pkl':
        raise ValueError('Select a saved .pkl measurement')
    data=path.read_bytes()
    return pickle.loads(data), dict(path=str(path), sha256=hashlib.sha256(data).hexdigest())


def derive(previous_path, multisweep_path, bias_path, geometry, board, module, output_root, netanal_path=None):
    previous, previous_source=read_product(previous_path)
    previous=previous.get('catalog',previous)
    sweep_file, sweep_source=read_product(multisweep_path) if multisweep_path else (None, None)
    bias_file, bias_source=read_product(bias_path)
    ms=sweep_file[f'crs{board}_rmod{module}'] if sweep_file else None
    original=bias_file.get('catalog',bias_file)
    if any(x['module'] != module for x in (previous,bias_file,original) + ((ms,ms['call_params']['catalog']) if ms else ())):
        raise ValueError('All products must belong to the selected module')
    catalog=ResonatorCatalog.from_dict(copy.deepcopy(original))
    if not equal(catalog.to_dict(),original):
        raise ValueError('New catalog does not round-trip losslessly')
    if netanal_path:
        if (board,module) != ('0162',2): raise ValueError('Spatial rebuild supports S01 board 0162 module 2')
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tuning_mapping'))
        from build_chain import build
        folder=Path(output_root)/('remap_'+uuid.uuid4().hex)
        report=build(netanal_path,None,bias_path,geometry,folder)
        path=folder/'catalog_spatial.pkl'
        _,metadata=load_catalog(path,geometry,board,module)
        old=previous['resonators'];new=original['resonators']
        summary=dict(retained=sorted(set(new)&set(old)),added=sorted(set(new)-set(old)),
                     removed=sorted(set(old)-set(new)),unresolved=[r['name'] for r in report['catalog_links'] if r['status']!='best_guess'],
                     changed_bias=[],displayed=len(metadata['detectors']),excluded=len(new)-len(metadata['detectors']),
                     multisweep=None,bias_catalog=bias_source,previous_catalog=previous_source,
                     netanal=report['sources']['netanal'],association_multisweeps=report['sources'].get('association_multisweeps',[]),mapping_rebuilt=True,mapping_summary=report['summary'],
                     catalog_path=str(path.resolve()))
        (folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        return path,summary
    inputs=ms['call_params']['catalog']['resonators'] if ms else {}
    old=previous['resonators']
    names, unresolved, changed=[],[],[]
    for r in catalog:
        reference=r.name.endswith('_offres')
        parent=r.name[:-7] if reference else r.name
        parent_entry=original['resonators'].get(parent)
        prior=old.get(parent)
        incoming=inputs.get(parent)
        saved=parent_entry['bias'].get('bias_sweep') if parent_entry else None
        evidence=[]
        if ms and saved and incoming:
            for step,directions in ms['results'].items():
                for direction,records in directions.items():
                    result=records.get(parent)
                    if result and all(equal(saved.get(k),result.get(k)) for k in ('frequencies','iq_volts')):
                        evidence.append(dict(amplitude_step=step,direction=direction,name=parent,channel=result['channel']))
        centre_ok=bool(saved and incoming and abs(float(saved['original_center_frequency'])-float(incoming['bias']['frequency_hz']))<=1.)
        # Names are stable identities across retuning, by user agreement.
        # Sweep evidence checks the selected new files agree, not identity
        # against the predecessor's frequencies, amplitudes or calibration.
        prior_mapping=prior.get('notes',{}).get('spatial_mapping',{}) if prior else {}
        valid=bool((not ms or (centre_ok and evidence)) and prior_mapping.get('status')=='best_guess')
        # Existing metadata is preserved in the lineage, never silently lost.
        existing=copy.deepcopy(r.notes.get('spatial_mapping'))
        if valid:
            m=copy.deepcopy(prior_mapping)
            m.pop('reason',None)
            names.append(r.name)
        else:
            m=dict(status='unresolved',synthetic=False,board=board,
                   reason='Name has no mapped predecessor, or selected sweep/catalog disagree',
                   sources=copy.deepcopy(prior_mapping.get('sources',{})))
            unresolved.append(r.name)
        m.update(live_module=module,live_channel=r.channel,
                 tone_role='off_resonance_reference' if reference else 'detector',parent_detector_name=parent)
        m['sources'].setdefault('initial_multisweep',copy.deepcopy(m['sources'].get('multisweep')))
        m['sources'].setdefault('initial_bias_catalog',copy.deepcopy(m['sources'].get('bias_catalog')))
        m['sources'].update(previous_catalog=previous_source,multisweep=sweep_source,bias_catalog=bias_source)
        history=m.setdefault('retuning_history',[])
        history.append(dict(previous_catalog=previous_source, multisweep=sweep_source,bias_catalog=bias_source,
                            method='Stable detector name (user-agreed identity)',
                            inherited=valid, sweep_results=evidence, input_channel=incoming['channel'] if incoming else None,
                            output_channel=r.channel, previous_spatial_mapping_in_input=existing))
        transform=display_transform(r.bias.df_calibration,'iq','counts','df','Hz')
        calibrated=transform is not None and bool(np.isfinite(transform[0])) and abs(transform[0])>0
        m['valid_df_calibration']=calibrated
        m['eligible_for_live_map']=bool(valid and calibrated and not reference and r.channel is not None
                                       and r.bias.amplitude is not None and r.bias.amplitude>0)
        if valid:
            m['reference_chain']['latest_tuning']=dict(catalog_name=r.name,catalog_module=module,catalog_channel=r.channel,
                                       multisweep_name=parent,multisweep_results=evidence,
                                       multisweep_input_channel=incoming['channel'] if incoming else None,multisweep=sweep_source,bias_catalog=bias_source)
        r.notes['spatial_mapping']=m
        if prior and not equal(prior['bias'],original['resonators'][r.name]['bias']):
            changed.append(r.name)
    enriched=catalog.to_dict()
    restored=ResonatorCatalog.from_dict(pickle.loads(pickle.dumps(enriched))).to_dict()
    if not equal(restored,enriched):raise ValueError('Derived catalog round trip failed')
    stripped=copy.deepcopy(enriched)
    for name,entry in stripped['resonators'].items():
        if 'spatial_mapping' in original['resonators'][name].get('notes',{}):
            entry['notes']['spatial_mapping']=copy.deepcopy(original['resonators'][name]['notes']['spatial_mapping'])
        else:del entry['notes']['spatial_mapping']
    if not equal(stripped,original):raise ValueError('Original catalog fields changed')
    for source in (previous_source,sweep_source,bias_source):
        if source is None: continue
        if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('A source file changed during loading; try again after saving finishes')
    # Each load writes a separate derived result. Zero-eligible loads fail in
    # load_catalog and cannot replace the current tuning.
    folder=Path(output_root)/('retune_'+uuid.uuid4().hex)
    folder.mkdir(parents=True)
    path=folder/'catalog_spatial.pkl'
    path.write_bytes(pickle.dumps(enriched,protocol=pickle.HIGHEST_PROTOCOL))
    _, metadata=load_catalog(path,geometry,board,module)
    eligible=[r['name'] for r in metadata['detectors']]
    summary=dict(retained=sorted(set(names)&set(old)),added=sorted(set(original['resonators'])-set(old)),
                 removed=sorted(set(old)-set(original['resonators'])),unresolved=unresolved,
                 changed_bias=changed,displayed=len(eligible),excluded=len(original['resonators'])-len(eligible),
                 multisweep=sweep_source,bias_catalog=bias_source,previous_catalog=previous_source,
                 catalog_path=str(path.resolve()))
    (folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return path,summary


class RetuningController:
    def __init__(self,state,receiver,host,module,board,catalog_path,geometry,state_path=None,output_root=None):
        import asyncio
        self.state,self.receiver=state,receiver
        self.host,self.module,self.board=host,module,board
        self.geometry=geometry
        self.output_root=Path(output_root) if output_root else Path(__file__).parent/"retunings"
        self.current=Path(catalog_path).resolve()
        self.state_path=Path(state_path) if state_path else None
        saved_paused=False
        self.stopped=False
        if self.state_path and self.state_path.exists():
            saved=json.loads(self.state_path.read_text())
            if (saved['host'],saved['module'],saved['board'])!=(host,module,board):
                raise ValueError('Saved tuning belongs to another source')
            self.current=Path(saved['catalog_path'])
            saved_paused=saved.get('paused',False)
            self.stopped=saved.get('receiver_stopped',False)
        self.task=None
        self.paused=saved_paused
        self.busy=False
        self.staged=None
        self.error=''
        self.lock=asyncio.Lock()

    def snapshot(self):
        return dict(paused=self.paused,receiver_stopped=self.stopped,busy=self.busy,active_catalog=str(self.current),
                    staged=self.staged,error=self.error)

    def launch(self):
        import asyncio
        self.task=asyncio.create_task(self.receiver(self.state,self.host,self.module,self.board,self.current))

    async def run(self):
        import asyncio
        if self.paused:
            _,self.state.metadata=load_catalog(self.current,self.geometry,self.board,self.module)
            self.state.status='Stopped' if self.stopped else 'Retuning'
        else:self.launch()
        await self.state.stop.wait()
        if self.task:
            self.task.cancel()
            try:await self.task
            except asyncio.CancelledError:pass

    def clear_history(self):
        self.state.frames.clear()
        self.state.consumer=None
        self.state.last_sample=None
        self.state.stream_id=uuid.uuid4().hex
        self.state.sequence=0
        self.state.issue=''
        self.state.gaps=0

    async def stop_receiver(self):
        import asyncio
        async with self.lock:
            self.busy=True
            try:
                self.state.recorder.finish('receiver_stopped')
                if self.task and not self.task.done():
                    self.task.cancel()
                    try: await self.task
                    except asyncio.CancelledError: pass
                await self.state.recorder.close()
                self.state.consumer=None
                self.state.last_sample=None
                self.state.status='Stopped'
                self.paused=True
                self.stopped=True
                self.staged=None
                self.error=''
                self.persist(self.current,True,receiver_stopped=True)
            finally: self.busy=False
            return self.snapshot()

    async def pause(self):
        async with self.lock:
            return await self._pause()

    async def _pause(self):
        import asyncio
        if self.paused:return self.snapshot()
        self.busy=True
        try:
            self.state.recorder.finish('retuning')
            if self.task:
                self.task.cancel()
                try:await self.task
                except asyncio.CancelledError:pass
            await self.state.recorder.close()
            self.clear_history()
            self.state.status='Retuning'
            self.paused=True
            self.staged=None
            self.error=''
            self.persist(self.current,True)
        finally:self.busy=False
        return self.snapshot()

    async def stage(self,multisweep,bias):
        import asyncio
        async with self.lock:
            if not self.paused:raise ValueError('Pause for retuning first')
            self.busy=True
            self.staged=None
            self.error=''
            try:
                path,summary=await asyncio.to_thread(derive,self.current,multisweep,bias,self.geometry,
                                                    self.board,self.module,self.output_root)
                self.staged=dict(token=uuid.uuid4().hex,**summary)
            except Exception as exc:
                self.error=str(exc)
                raise ValueError(str(exc)) from exc
            finally:self.busy=False
            return self.snapshot()

    async def resume(self,token=None,unchanged=False):
        async with self.lock:
            return await self._resume(token,unchanged)

    async def _resume(self,token=None,unchanged=False):
        if not self.paused:raise ValueError('Receiver is not paused')
        if unchanged:
            if self.staged:raise ValueError('A replacement is staged; resume it or pause/reload the intended tuning')
            path=self.current
        else:
            if not self.staged or token!=self.staged['token']:raise ValueError('Load and review the selected applied tuning first')
            for key in ('multisweep','bias_catalog','previous_catalog','netanal'):
                source=self.staged.get(key)
                if source is None: continue
                if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest()!=source['sha256']:
                    self.staged=None
                    raise ValueError('Selected files changed; load them again')
            for source in self.staged.get('association_multisweeps',[]):
                if hashlib.sha256(Path(source['path']).read_bytes()).hexdigest()!=source['sha256']:
                    self.staged=None
                    raise ValueError('Association files changed; load again')
            path=Path(self.staged['catalog_path'])
        load_catalog(path,self.geometry,self.board,self.module)
        self.persist(path,False)
        self.current=path
        self.clear_history()
        self.state.metadata=None
        self.paused=False
        self.stopped=False
        self.staged=None
        self.error=''
        self.state.status='Loading applied catalog'
        self.launch()
        return self.snapshot()

    def persist(self,path,paused,receiver_stopped=False):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.state_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(host=self.host,module=self.module,board=self.board,
                                           catalog_path=str(path),paused=paused,receiver_stopped=receiver_stopped)))
            tmp.replace(self.state_path)

    async def update(self,bias,netanal=None):
        import asyncio
        async with self.lock:
            self.busy=True
            self.error=''
            try:
                # Validate and derive while reception continues. A failed load
                # leaves the current receiver and any recording untouched.
                path,summary=await asyncio.to_thread(derive,self.current,None,bias,self.geometry,
                                                    self.board,self.module,self.output_root,netanal)
                staged=dict(token=uuid.uuid4().hex,**summary)
                await self._pause()
                self.busy=True
                self.staged=staged
                await self._resume(staged['token'])
                return dict(self.snapshot(),busy=False,updated=summary)
            except Exception as exc:
                self.error=str(exc)
                raise ValueError(str(exc)) from exc
            finally:self.busy=False

    def files(self,directory=None):
        if directory:
            folder=Path(directory).expanduser().resolve(strict=True)
        else:
            raw=pickle.loads(self.current.read_bytes());cat=raw.get('catalog',raw)
            source=next(iter(cat['resonators'].values()))['notes']['spatial_mapping']['sources']['bias_catalog']
            folder=Path(source.get('recorded_source_path') or source['path']).parent
        if not folder.is_dir(): raise ValueError('Choose a directory on the control PC')
        children=list(folder.iterdir())
        products={kind:[str(p) for p in sorted(children,key=lambda p:p.stat().st_mtime,reverse=True)
                        if p.is_file() and p.match(pattern)]
                  for kind,pattern in [('multisweep','multisweep*.pkl'),('bias_catalog','bias_catalog*.pkl'),('netanal','netanal*.pkl')]}
        return dict(directory=str(folder),parent=str(folder.parent),
                    directories=[str(p) for p in sorted(children) if p.is_dir() and not p.name.startswith('.')],
                    files=[str(p) for p in sorted(children) if p.is_file() and p.suffix=='.pkl'],**products)
