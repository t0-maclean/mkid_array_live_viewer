# S01 spatial noise movies

Open **player.html** in a browser. It works offline, with both recordings embedded. Press Play/Pause, drag the frame slider, or use Previous/Next and left/right arrow keys to step individual frames. Home/End jump to the ends. Change playback speed or select a detector to see its binned trace and instantaneous value. Frames are not interpolated.

## Data and colour

- 11:26:29 recording: **60 detectors**, 11,647 stored slow-stream samples → **195 frames**.
- 11:28:34 recording: **8 detectors**, 11,575 samples → **193 frames**.
- Source rate: **596.0464478 samples/s**. Each full frame averages **60 samples**, spanning **0.100663296 s**.
- Each recording is displayed on its own timeline, starting at its first stored sample. These are separate acquisitions, not simultaneous views of the chip.
- Colour is the estimated frequency displacement **Δf in Hz relative to each detector's full-recording mean**. The same fixed, linear **−700 to +700 Hz** scale is used for every frame of both recordings. It encompasses all binned values, without clipping.
- Grey pixels were not recorded. Crosses are unassigned GDS resonators. Active positions are the provisional frequency-to-GDS associations, in the native GDS orientation.
- Off-resonance reference tones are excluded; they are not extra physical detectors. No reference subtraction or common-mode subtraction is applied.

The channel data are stored in I/Q volts. The existing rfmux `display_transform` converts stored IQ into the calibrated frequency direction. For these files this is equivalent to

`df = real(((I + 1j*Q) - mean(I + 1j*Q)) / (dI_df + 1j*dQ_df))`.

The dI/df and dQ/df values come from the **recording-specific noise catalog**, not the initial multisweep catalog. This is a local linear-response estimate, not a temperature or energy measurement.

Non-overlapping block averaging provides a simple boxcar low-pass filter before decimation. It suppresses high-frequency noise but can dilute short pulses; it is not a peak-preserving event display or a sharp anti-alias filter. Original samples are unchanged. The final partial bin is retained: 7 samples in the first recording and 55 in the second. Binned time centres, exact bin boundaries, and sample counts are saved.

## Files

- `player.html`: portable interactive movie with frame stepping, detector selection, and per-frame PNG download links.
- `frames_112629/frame_0000.png` through `frame_0194.png`: full 60-detector frame sequence.
- `frames_112834/frame_0000.png` through `frame_0192.png`: full eight-detector frame sequence.
- `preview_112629.gif`, `preview_112834.gif`: animated previews. GIF delays are rounded to 10 ms; the player and numeric outputs retain precise bin timing.
- `preview.png`: representative static frame.
- `binned_112629.npz`, `binned_112834.npz`: full-precision binned arrays. `df_hz` has shape `(frames, detectors)`; names, channel IDs, GDS IDs, coordinates, time centres, starts, ends, and sample counts are included.
- `frames.json`: player data, per-detector baseline and conversion factors, and spatial coordinates.
- `manifest.json`: sources, settings, and timing metadata.
- `build_movies.py`, `player_template.html`: reproducible generation.
- `verify_player.cjs`: offline control-logic checks with a minimal DOM double; this does not replace a real-browser layout test.

Keep the player beside the frame folders to use its PNG download links. The player itself embeds all frame values and needs no server, network, or other files to display and step through the movies.

## Regenerate

```bash
/home/maclean/code/rfmux-tuning-headless/.venv/bin/python /home/maclean/code/test_maps/s01_noise_movies/build_movies.py
```

For a different averaging factor, use `--bin-samples 30 --output /home/maclean/code/test_maps/s01_noise_movies_30` to keep a separate frame sequence. All displayed calculations use the saved HDF5 time axis directly, without adding the acquisition's time-offset metadata a second time.

Checks cover matching time/channel lengths, strictly uniform increasing timestamps, finite samples and calibration, mean-subtraction and bin-mean identities, catalog-to-channel associations, fixed colour limits, and frame counts. Player control logic is tested offline; PNG layouts are visually inspected.
