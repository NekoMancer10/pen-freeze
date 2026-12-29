# pen-freeze

A video filter that **freezes the writing hand** so handwriting can't be reconstructed from pen motion. It aims to look natural instead of blurring.

> ⚠️ **Early version.** It works end to end, but the writing-detection thresholds have not been tuned on real footage yet. Treat it as an experiment, not a finished protection.

## Why

In late 2026, viral videos claimed that new AI models can read handwriting from a video that shows only the hand and pen, not the page. This has not been independently confirmed, but the idea is plausible: similar attacks using keyboard sounds or "air-writing" are well known. pen-freeze hides the hand motion and tries to keep the video looking natural.

## How it works

1. [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) finds hands and their 21 landmarks.
2. A hand counts as **writing** when it holds a pen grip (thumb tip close to index tip) and the fingertips make small fast motions relative to the wrist. Hysteresis prevents flicker.
3. While writing, every area the hand has covered is taken from a reference frame captured **just before writing started**. The edges are feathered and the area has a subtle "breathing" drift so it doesn't look like a still image. This hides both the hand motion and the ink appearing stroke by stroke.
4. When writing stops, the live picture fades back in.

## Install

Requires `uv` and `ffmpeg` (Fedora: `sudo dnf install uv ffmpeg`).

```bash
git clone https://github.com/NekoMancer10/pen-freeze
cd pen-freeze
./setup.sh
```

## Usage

```bash
.venv/bin/python pen_freeze.py input/video.mp4            # -> output/video.frozen.mp4
.venv/bin/python pen_freeze.py input/video.mp4 --debug    # also draws landmarks, grip/speed, mask outline
```

Main options (`--help` lists all):

| flag | default | meaning |
|---|---|---|
| `--grip` | 0.45 | max thumb–index distance (in hand sizes) for a pen grip |
| `--motion` | 0.15 | min fingertip speed (hand sizes/sec) counted as writing |
| `--on` / `--off` | 0.15 / 0.8 | seconds of writing before freezing / without writing before unfreezing |
| `--margin` | 0.5 | mask margin around the hand, as a fraction of hand box size |
| `--no-breath` | — | disable the subtle motion of the frozen area |

## Limitations

- Thresholds are initial guesses. Use `--debug` and tune `--grip` and `--motion`.
- **The finished text on the page becomes visible once writing ends.** The filter hides the process, not the result, so keep the paper out of frame.
- Pen-on-paper sound is not processed yet.
- Recorded video files only; no live virtual camera yet.
- Camera movement can cause ghosting at the mask edges.

## Roadmap

- [ ] tune on real recordings
- [ ] suppress writing sounds
- [ ] live mode via a virtual camera (v4l2loopback)

## License

MIT. The hand model is downloaded from Google's MediaPipe storage (Apache 2.0) and is not included in this repo.
