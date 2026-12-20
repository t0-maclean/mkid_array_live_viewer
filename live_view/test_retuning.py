import asyncio
import copy
import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import AsyncMock

from aiohttp.test_utils import TestClient, TestServer
from retuning import derive, RetuningController
from server import ViewState, application
from hardware import load_catalog

ROOT=Path(__file__).resolve().parents[1]
CAT=ROOT/'tuning_mapping/derived_20261219_201324/catalog_spatial.pkl'
GEO=ROOT/'s01_spatial_mapping/geometry.json'
INPUTS=ROOT/'tuning_mapping/inputs'
MS=next(INPUTS.glob('multisweep*'))
BC=next(INPUTS.glob('bias_catalog*'))

class DeriveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def build(self,ms,bias):
        a=self.root/'multisweep.pkl';a.write_bytes(pickle.dumps(ms))
        b=self.root/'bias.pkl';b.write_bytes(pickle.dumps(bias))
        return derive(CAT,a,b,GEO,'0162',2,self.root/'derived')

    def test_names_inherit_positions_with_changed_frequencies_channels_and_subset(self):
        ms=pickle.loads(MS.read_bytes());bias=pickle.loads(BC.read_bytes());old=pickle.loads(CAT.read_bytes())
        block=ms['crs0162_rmod2'];names=list(bias['catalog']['resonators'])[:3]
        bias['catalog']['resonators']={n:bias['catalog']['resonators'][n] for n in names}
        shift=336*625e6/2**20  # stay on the hardware frequency grid
        for i,n in enumerate(names):
            entry=bias['catalog']['resonators'][n];entry['channel']=700+i
            entry['bias']['frequency_hz']+=shift
            entry['bias']['bias_sweep']['original_center_frequency']+=shift
            entry['bias']['bias_sweep']['frequencies']+=shift
            block['call_params']['catalog']['resonators'][n]['bias']['frequency_hz']+=shift
            block['results'][0]['upward'][n]['frequencies']+=shift
        path,summary=self.build(ms,bias)
        got=pickle.loads(path.read_bytes())['resonators']
        self.assertEqual(summary['displayed'],3)
        self.assertEqual(len(summary['removed']),281)
        for n in names:
            self.assertEqual(got[n]['notes']['spatial_mapping']['gds_resonator_id'],old['resonators'][n]['notes']['spatial_mapping']['gds_resonator_id'])
            self.assertEqual(got[n]['channel'],bias['catalog']['resonators'][n]['channel'])

    def test_unknown_name_and_mismatched_files_remain_unresolved(self):
        ms=pickle.loads(MS.read_bytes());bias=pickle.loads(BC.read_bytes());names=list(bias['catalog']['resonators'])
        bias['catalog']['resonators']['NEW']=copy.deepcopy(bias['catalog']['resonators'][names[0]])
        bias['catalog']['resonators']['NEW']['channel']=900
        bias['catalog']['resonators'][names[1]]['bias']['bias_sweep']['iq_volts'][0]+=1
        _,summary=self.build(ms,bias)
        self.assertEqual(set(summary['unresolved']),{'NEW',names[1]})
        self.assertEqual(summary['displayed'],283)

    def test_catalog_only_uses_names_without_multisweep(self):
        bias=pickle.loads(BC.read_bytes());names=list(bias['catalog']['resonators'])[:2]
        bias['catalog']['resonators']={n:bias['catalog']['resonators'][n] for n in names}
        for i,r in enumerate(bias['catalog']['resonators'].values()):
            r['channel']=800+i
            r['bias']['bias_sweep']=None  # not required for inherited identity/calibration
        path=self.root/'bias.pkl';path.write_bytes(pickle.dumps(bias))
        result,summary=derive(CAT,None,path,GEO,'0162',2,self.root/'derived')
        self.assertEqual(summary['displayed'],2)
        self.assertIsNone(summary['multisweep'])

    def test_new_netanal_rebuilds_without_multisweep_or_old_names(self):
        bias=pickle.loads(BC.read_bytes());entries=bias['catalog']['resonators']
        # A regenerated catalog may replace every detector name and contain a subset.
        bias['catalog']['resonators']={'NEW_'+n:r for n,r in list(entries.items())[:4]}
        path=self.root/'bias.pkl';path.write_bytes(pickle.dumps(bias))
        result,summary=derive(CAT,None,path,GEO,'0162',2,self.root/'derived',next(INPUTS.glob('netanal*')))
        self.assertEqual(summary['displayed'],4)
        self.assertTrue(summary['mapping_rebuilt'])
        report=json.loads((result.parent/'reference_chain.json').read_text())
        self.assertEqual(report['summary']['search_candidates'],284)
        self.assertEqual(report['summary']['candidates_absent_from_catalog'],280)
        self.assertEqual(report['sources']['geometry']['path'],str(GEO))
        self.assertEqual(len(summary['added']),4)

    def test_new_netanal_recovers_named_origins_after_later_sweep_shift(self):
        bias=pickle.loads(BC.read_bytes());entries=bias['catalog']['resonators']
        bias['catalog']['resonators']=dict(list(entries.items())[:3])
        for r in bias['catalog']['resonators'].values():
            r['bias']['bias_sweep']['original_center_frequency']+=10000
        path=self.root/'bias.pkl';path.write_bytes(pickle.dumps(bias))
        (self.root/'multisweep_origin.pkl').write_bytes(MS.read_bytes())
        older=pickle.loads(MS.read_bytes());older['crs0162_rmod2']['file_metadata']['created']='2026-01-01T00:00:00'
        (self.root/'multisweep_older_search.pkl').write_bytes(pickle.dumps(older))
        result,summary=derive(CAT,None,path,GEO,'0162',2,self.root/'derived',next(INPUTS.glob('netanal*')))
        self.assertEqual(summary['displayed'],3)
        self.assertEqual(len(summary['association_multisweeps']),1)
        enriched=pickle.loads(result.read_bytes())
        for r in enriched['resonators'].values():
            self.assertTrue(r['notes']['spatial_mapping']['reference_chain']['association_evidence'])

    def test_empty_selection_cannot_load(self):
        ms=pickle.loads(MS.read_bytes());bias=pickle.loads(BC.read_bytes())
        bias['catalog']['resonators']={}
        with self.assertRaises(ValueError):self.build(ms,bias)

class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.state=ViewState(self.root/'recordings')
        async def receiver(state,host,module,board,path):
            _,state.metadata=load_catalog(path,GEO,board,module)
            state.metadata.update(sample_rate_hz=596.0464477539062,bin_samples=60)
            state.status='Live'
            try:await asyncio.Event().wait()
            finally:state.status='Stopped'
        self.controller=RetuningController(self.state,receiver,'rfmux0162.local',2,'0162',CAT,GEO,
                                          self.root/'active.json',self.root/'derived')
        self.state.retuning=self.controller
        self.supervisor=asyncio.create_task(self.controller.run());await asyncio.sleep(0)
        self.client=TestClient(TestServer(application(self.state)))
        await self.client.start_server();await asyncio.sleep(0)

    async def asyncTearDown(self):
        self.state.stop.set();await self.supervisor
        await self.state.recorder.close();await self.client.close()

    async def test_pause_finishes_recording_load_failure_is_safe_and_resume_changes_epoch(self):
        old_id=self.state.stream_id
        self.state.recorder.start(self.state.metadata,{},30,700,0)
        self.state.recorder.add(dict(id=1,segment=1,values=[1.]*284,count=60,time_start_s=0,time_end_s=.1,time_center_s=.05))
        self.state.frames.append({'id':99})
        r=await self.client.post('/api/tuning/pause',json={});self.assertEqual(r.status,200)
        self.assertTrue(self.controller.paused);self.assertTrue(self.controller.task.done())
        self.assertEqual(self.state.status,'Retuning');self.assertFalse(self.state.frames)
        self.assertNotEqual(old_id,self.state.stream_id)
        self.assertEqual(self.state.recorder.last['reason'],'retuning')
        restarted=RetuningController(self.state,self.controller.receiver,'rfmux0162.local',2,'0162',CAT,GEO,
                                     self.root/'active.json',self.root/'derived')
        self.assertTrue(restarted.paused)
        self.assertEqual(restarted.current,CAT)
        r=await self.client.post('/api/tuning/load',json={'multisweep':'/missing.pkl','bias_catalog':str(BC)})
        self.assertEqual(r.status,400);self.assertEqual(self.controller.current,CAT)
        self.assertTrue(self.controller.paused)
        r=await self.client.post('/api/tuning/resume',json={'unchanged':True})
        self.assertEqual(r.status,200);self.assertFalse(self.controller.paused)
        await asyncio.sleep(0);self.assertEqual(self.state.status,'Live')

    async def test_single_update_and_failed_update_leave_receiver_usable(self):
        old=self.controller.task
        r=await self.client.post('/api/tuning/update',json={'bias_catalog':'/missing.pkl'})
        self.assertEqual(r.status,400)
        self.assertIs(self.controller.task,old);self.assertFalse(old.done())
        r=await self.client.post('/api/tuning/update',json={'bias_catalog':str(BC)})
        self.assertEqual(r.status,200)
        result=await r.json();self.assertEqual(result['updated']['displayed'],284)
        self.assertFalse(result['busy']);self.assertFalse(result['paused'])
        self.assertTrue(old.done())
        await asyncio.sleep(0);self.assertEqual(self.state.status,'Live')

    async def test_remote_file_browser_and_latest_order(self):
        import os
        for name,stamp in [('bias_catalog_old.pkl',1),('bias_catalog_new.pkl',2),('netanal_a.pkl',3)]:
            p=self.root/name;p.touch();os.utime(p,(stamp,stamp))
        (self.root/'session').mkdir()
        r=await self.client.get('/api/tuning/files',params={'directory':str(self.root)})
        self.assertEqual(r.status,200);files=await r.json()
        self.assertTrue(files['bias_catalog'][0].endswith('_new.pkl'))
        self.assertIn(str(self.root/'session'),files['directories'])
        r=await self.client.get('/api/tuning/files',params={'directory':'/missing'})
        self.assertEqual(r.status,400)

    async def test_stop_receiver_keeps_history_finishes_recording_and_can_restart(self):
        epoch=self.state.stream_id
        frame=dict(id=1,segment=1,values=[1.]*284,count=60,time_start_s=0,time_end_s=.1,time_center_s=.05)
        self.state.frames.append(frame)
        self.state.recorder.start(self.state.metadata,{},30,700,0);self.state.recorder.add(frame)
        response=await self.client.post('/api/tuning/stop',json={})
        self.assertEqual(response.status,200)
        self.assertTrue(self.controller.task.done())
        self.assertEqual(self.state.status,'Stopped')
        self.assertEqual(list(self.state.frames),[frame]);self.assertEqual(epoch,self.state.stream_id)
        self.assertEqual(self.state.recorder.last['reason'],'receiver_stopped')
        restored=RetuningController(self.state,self.controller.receiver,'rfmux0162.local',2,'0162',CAT,GEO,self.root/'active.json')
        self.assertTrue(restored.stopped);self.assertTrue(restored.paused)
        self.assertEqual((await self.client.get('/')).status,200)
        response=await self.client.post('/api/tuning/resume',json={'unchanged':True})
        self.assertEqual(response.status,200)
        self.assertFalse(self.controller.stopped);self.assertFalse(self.state.frames)
        await asyncio.sleep(0);self.assertEqual(self.state.status,'Live')

    async def test_stage_review_token_and_sse_metadata_replacement(self):
        response=await self.client.get('/events',read_bufsize=2**23)
        async def event():
            while True:
                line=await asyncio.wait_for(response.content.readline(),3)
                if line.startswith(b'data: '):return json.loads(line[6:])
        first=await event();self.assertIsNotNone(first['metadata'])
        await self.controller.pause()
        await self.controller.stage(MS,BC)
        self.assertEqual(self.controller.current,CAT)
        token=self.controller.staged['token']
        with self.assertRaises(ValueError):await self.controller.resume('obsolete-token')
        await self.controller.resume(token)
        await asyncio.sleep(0)
        for _ in range(10):
            msg=await event()
            if msg['stream_id']==self.state.stream_id and msg['metadata']:break
        else:self.fail('New metadata was not delivered to existing SSE connection')
        self.assertNotEqual(first['stream_id'],msg['stream_id'])
        self.assertEqual(msg['metadata']['catalog_path'],str(self.controller.current))
        saved=json.loads((self.root/'active.json').read_text())
        self.assertEqual(saved['catalog_path'],str(self.controller.current))
        response.close()

if __name__=='__main__':unittest.main()
