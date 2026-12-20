import copy
import json
from pathlib import Path
import pickle
import unittest

from build_chain import enrich, search_links

HERE = Path(__file__).resolve().parent


class LinkRules(unittest.TestCase):
    def test_ambiguous_candidates_and_colliding_names_are_unresolved(self):
        def catalog(**names):
            return {'resonators': {n: {'bias': {'frequency_hz': f}} for n,f in names.items()}}
        self.assertEqual(search_links([{'frequency_hz': 10000}, {'frequency_hz': 10500}],
                                      catalog(A=10100))['A']['status'], 'unresolved')
        links = search_links([{'frequency_hz': 10000}], catalog(A=10001, B=10002))
        self.assertTrue(all(v['status']=='unresolved' for v in links.values()))
        self.assertEqual(search_links([{'frequency_hz': 10000}], catalog(A=15000))['A']['status'], 'unresolved')


class SavedTuningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ms = pickle.loads(next((HERE/'inputs').glob('multisweep*')).read_bytes())['crs0162_rmod2']
        cls.original = pickle.loads(next((HERE/'inputs').glob('bias_catalog*')).read_bytes())['catalog']
        cls.report = json.loads((HERE/'derived_20261219_201324/reference_chain.json').read_text())

    def enrich(self, catalog):
        r=self.report
        return enrich(catalog, self.ms, r['multisweep_links'], r['search_mapping'], r['sources'])

    def test_subset_and_channel_reassignment_preserve_identity(self):
        subset=copy.deepcopy(self.original)
        subset['resonators']={n:v for i,(n,v) in enumerate(subset['resonators'].items()) if i%5==0}
        for i, entry in enumerate(subset['resonators'].values()):
            entry['channel']=500+i
        _, rows=self.enrich(subset)
        full={r['name']:r for r in self.report['catalog_links']}
        for row in rows:
            self.assertEqual(row['gds_resonator_id'],full[row['name']]['gds_resonator_id'])
            self.assertEqual(row['reference_chain']['netanal_candidate_index'],
                             full[row['name']]['reference_chain']['netanal_candidate_index'])
            self.assertGreaterEqual(row['live_channel'],500)
            self.assertTrue(row['eligible_for_live_map'])

    def test_reused_name_with_different_sweep_does_not_link(self):
        bad=copy.deepcopy(self.original)
        name=next(iter(bad['resonators']))
        bad['resonators'][name]['bias']['bias_sweep']['iq_volts'][0]+=1
        _, rows=self.enrich(bad)
        row=next(r for r in rows if r['name']==name)
        self.assertFalse(row['reference_chain'])
        self.assertFalse(row['eligible_for_live_map'])

    def test_missing_calibration_preserves_link_but_disables_hz_display(self):
        bad=copy.deepcopy(self.original)
        name=next(iter(bad['resonators']))
        bad['resonators'][name]['bias']['dI_df']=None
        bad['resonators'][name]['bias']['dQ_df']=None
        _,rows=self.enrich(bad)
        row=next(r for r in rows if r['name']==name)
        self.assertTrue(row['reference_chain'])
        self.assertFalse(row['eligible_for_live_map'])

    def test_reference_tone_inherits_position_not_pixel_count(self):
        augmented=copy.deepcopy(self.original)
        name=next(iter(augmented['resonators']))
        ref=copy.deepcopy(augmented['resonators'][name]);ref['channel']=900
        augmented['resonators'][name+'_offres']=ref
        _,rows=self.enrich(augmented)
        parent=next(r for r in rows if r['name']==name)
        reference=next(r for r in rows if r['name']==name+'_offres')
        self.assertEqual(parent['gds_resonator_id'],reference['gds_resonator_id'])
        self.assertFalse(reference['eligible_for_live_map'])
        self.assertEqual(reference['tone_role'],'off_resonance_reference')


if __name__=='__main__':
    unittest.main()
