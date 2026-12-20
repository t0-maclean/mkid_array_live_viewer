"""In-memory calibrated bins for a single uninterrupted slow-stream segment."""

from collections import deque

import numpy as np

from rfmux.pulse_capture.analysis import display_transform


class ChannelBins:
    def __init__(self, calibration, sample_rate, baseline_samples=1192,
                 bin_samples=60, history_frames=600):
        if min(sample_rate, baseline_samples, bin_samples, history_frames) <= 0:
            raise ValueError("Rate and buffer sizes must be positive")
        transform = display_transform(calibration, "iq", "counts", "df", "Hz")
        if transform is None or not np.isfinite(transform[0]):
            raise ValueError("A finite nonzero df calibration is required")
        self.factor = transform[0]
        self.sample_rate = sample_rate
        self.baseline_samples = baseline_samples
        self.bin_samples = bin_samples
        self.frames = deque(maxlen=history_frames)
        self.baseline_sum = 0j
        self.baseline_count = 0
        self.baseline = None
        self.previous_time = None
        self.origin = None
        self.pending = []
        self.received = 0
        self.display_samples = 0
        self.frame_count = 0
        self.gap_count = 0
        self.sample_df_sum = 0.0
        self.binned_df_sum = 0.0

    def feed(self, i, q, timestamps):
        z = np.asarray(i) + 1j * np.asarray(q)
        times = np.asarray(timestamps)
        if z.ndim != 1 or z.shape != times.shape:
            raise ValueError("I/Q and timestamps must be matching vectors")
        if not np.isfinite(z).all() or not np.isfinite(times).all():
            raise ValueError("Invalid I/Q or timestamps")
        for value, stamp in zip(z, times):
            stamp = float(stamp)
            if self.previous_time is not None:
                step = stamp - self.previous_time
                # Mock timestamps use datetime microseconds before wire encoding.
                # Allow that quantization, but never a duplicate or missing sample.
                tolerance = min(1.1e-6, 0.1 / self.sample_rate)
                if step <= 0 or abs(step - 1 / self.sample_rate) > tolerance:
                    self.gap_count += 1
                    raise ValueError(
                        f"Stream gap or clock discontinuity after {self.received} samples: "
                        f"step={step:.12g}s, expected={1 / self.sample_rate:.12g}s; "
                        "restart segment")
            else:
                self.origin = stamp
            self.previous_time = stamp
            self.received += 1
            if self.baseline is None:
                self.baseline_sum += value
                self.baseline_count += 1
                if self.baseline_count == self.baseline_samples:
                    self.baseline = self.baseline_sum / self.baseline_count
                continue
            df = float(((value - self.baseline) * self.factor).real)
            self.display_samples += 1
            self.sample_df_sum += df
            self.pending.append((stamp - self.origin, df))
            if len(self.pending) == self.bin_samples:
                self.flush()

    def flush(self):
        if not self.pending:
            return
        times, values = np.asarray(self.pending).T
        frame = dict(index=self.frame_count, time_start_s=float(times[0]),
                     time_end_s=float(times[-1] + 1 / self.sample_rate),
                     time_center_s=float(times.mean()), count=len(values),
                     df_hz=float(values.mean()))
        self.frames.append(frame)
        self.frame_count += 1
        self.binned_df_sum += frame["df_hz"] * frame["count"]
        self.pending.clear()


class LiveBins:
    """Consumer interface accepted by rfmux run_slow_source; no file writer."""

    def __init__(self, catalog, sample_rate, **settings):
        self.channels = [r.channel for r in catalog]
        if len(set(self.channels)) != len(self.channels):
            raise ValueError("Duplicate live channel")
        self.bins = {r.channel: ChannelBins(r.bias.df_calibration, sample_rate,
                                          **settings) for r in catalog}
        self.day_epoch = None

    def set_time_origin(self, day_epoch):
        self.day_epoch = day_epoch

    def feed_block(self, channel, i, q, timestamps):
        self.bins[channel].feed(i, q, timestamps)

    def flush(self):
        for bins in self.bins.values():
            bins.flush()
