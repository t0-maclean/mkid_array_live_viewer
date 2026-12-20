import asyncio
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch
import numpy as np
from hardware import load_catalog, rate_from_timestamps
from server import ViewState, acquire_hardware

ROOT=Path(__file__).resolve().parents[1]
CAT=ROOT/'tuning_mapping/derived_20261219_201324/catalog_spatial.pkl'
GEO=ROOT/'s01_spatial_mapping/geometry.json'

class HardwareTests(unittest.TestCase):
    def test_load_preserves_channel_order_and_calibration(self):
        cat, meta=load_catalog(CAT,GEO,'0162',2)
        self.assertEqual(len(cat),284)
        self.assertEqual([r.channel for r in cat],[r['channel'] for r in meta['detectors']])
        self.assertFalse(meta['synthetic'])
        self.assertTrue(meta['passive_receiver'])
        for r in cat:
            self.assertIsNotNone(r.bias.df_calibration)

    def test_wrong_board_or_module_rejected(self):
        for board,module in [('0163',2),('0162',1)]:
            with self.assertRaises(ValueError):load_catalog(CAT,GEO,board,module)

    def test_rate_detection_uses_exact_nominal_rate(self):
        rate=625e6/256/64/64
        self.assertEqual(rate_from_timestamps(80000+np.arange(32)/rate),rate)
        with self.assertRaises(ValueError):rate_from_timestamps([1]*32)
        with self.assertRaises(ValueError):rate_from_timestamps(np.arange(32)*.003)

class PassiveLifecycle(unittest.IsolatedAsyncioTestCase):
    async def test_hardware_never_enters_mock_setup_or_shutdown(self):
        state=ViewState()
        with patch('hardware.detect_rate',new=AsyncMock(return_value=596.0464477539062)), \
             patch('server.receive',new=AsyncMock()) as receive, \
             patch('server.standard_array',new=AsyncMock()) as mock:
            await acquire_hardware(state,'rfmux0162.local',2,'0162',CAT)
            mock.assert_not_awaited()
            receive.assert_awaited_once()
            self.assertFalse(state.owns_mock)
            self.assertEqual(state.metadata['bin_samples'],60)
            self.assertEqual(state.status,'Stopped')

if __name__=='__main__':unittest.main()
