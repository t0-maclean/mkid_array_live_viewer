import unittest

import numpy as np

from rfmux.core.transferfunctions import VOLTS_PER_ROC
from stream import ChannelBins


class BinningTests(unittest.TestCase):
    def test_calibrated_mean_partial_tail_and_chunk_independence(self):
        # A complex slope tests both quadratures and the counts-to-volts scale.
        calibration = 2e6 + 3e6j
        z = np.array([3+4j, 5+6j, 7+8j, 9+10j, 11+12j, 13+14j, 15+16j])
        times = 100 + np.arange(len(z)) / 10
        bins = ChannelBins(calibration, 10, baseline_samples=2, bin_samples=3)
        for start, end in [(0, 1), (1, 4), (4, 7)]:
            bins.feed(z[start:end].real, z[start:end].imag, times[start:end])
        bins.flush()
        expected = ((z[2:] - z[:2].mean()) * VOLTS_PER_ROC * calibration).real
        np.testing.assert_allclose([f["df_hz"] for f in bins.frames],
                                   [expected[:3].mean(), expected[3:].mean()])
        self.assertEqual([f["count"] for f in bins.frames], [3, 2])
        np.testing.assert_allclose([bins.frames[0]["time_start_s"],
                                    bins.frames[0]["time_center_s"],
                                    bins.frames[-1]["time_end_s"]], [.2, .3, .7])
        bins.flush()
        self.assertEqual(bins.frame_count, 2)

    def test_history_is_bounded_without_losing_total_counts(self):
        bins = ChannelBins(1e6, 1, baseline_samples=1, bin_samples=1, history_frames=2)
        bins.feed(np.arange(10), np.zeros(10), np.arange(10))
        self.assertEqual(len(bins.frames), 2)
        self.assertEqual(bins.frame_count, 9)
        self.assertEqual(bins.frames[0]["index"], 7)

    def test_gap_duplicate_and_invalid_timestamp_rejected(self):
        for times in ([0., 1., 3.], [0., 1., 1.], [0., np.nan, 2.]):
            with self.subTest(times=times):
                bins = ChannelBins(1e6, 1, baseline_samples=1)
                with self.assertRaises(ValueError):
                    bins.feed([1, 2, 3], [0, 0, 0], times)

    def test_missing_calibration_rejected(self):
        for cal in (None, 0, np.nan):
            with self.subTest(cal=cal), self.assertRaises(ValueError):
                ChannelBins(cal, 10)

    def test_microsecond_timestamp_quantization_is_accepted(self):
        rate = 596.0464477539062
        times = np.round((100 + np.arange(100) / rate) * 1e6) / 1e6
        bins = ChannelBins(1e6, rate, baseline_samples=2)
        bins.feed(np.arange(100), np.zeros(100), times)
        self.assertEqual(bins.received, 100)
        with self.assertRaises(ValueError):
            bins.feed([100], [0], [times[-1] + 2 / rate])


if __name__ == "__main__":
    unittest.main()
