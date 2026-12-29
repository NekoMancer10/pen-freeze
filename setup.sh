#!/usr/bin/env bash
# Creates .venv with Python 3.12 and downloads the MediaPipe hand model.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "install uv first (Fedora: sudo dnf install uv)"; exit 1; }
command -v ffmpeg >/dev/null || { echo "install ffmpeg first"; exit 1; }
uv python install 3.12
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
mkdir -p models
[ -f models/hand_landmarker.task ] || curl -fL -o models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
echo "ready: .venv/bin/python pen_freeze.py input/video.mp4"
