#!/usr/bin/env python3
"""pen-freeze: hides handwriting motion in a video by "freezing" the writing hand.

How it works:
  1. MediaPipe finds hands and their 21 landmarks in each frame.
  2. "Writing" = pen grip (thumb tip close to index tip) + small fast motion
     of the fingertips relative to the wrist. Hysteresis avoids flicker.
  3. While writing, every area the hand has covered is taken from a reference
     frame captured just before writing started, with feathered edges and a
     barely visible "breathing" motion so it does not look like a still image.
     This hides both the hand motion and the ink appearing stroke by stroke.
  4. When writing stops, the live picture fades back in.

Usage:
  .venv/bin/python pen_freeze.py input/video.mp4            -> output/video.frozen.mp4
  .venv/bin/python pen_freeze.py input/video.mp4 --debug    -> also draws scores/state
"""
import argparse
import collections
import math
import subprocess
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

HERE = Path(__file__).resolve().parent
MODEL = HERE / "models" / "hand_landmarker.task"

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_TIP, MIDDLE_MCP = 0, 4, 8, 12, 9


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", type=Path)
    p.add_argument("--debug", action="store_true", help="draw landmarks, scores and state")
    p.add_argument("--grip", type=float, default=0.45, help="max thumb-index distance (in hand sizes) for a pen grip")
    p.add_argument("--motion", type=float, default=0.15, help="min fingertip speed (hand sizes/sec) counted as writing")
    p.add_argument("--on", type=float, default=0.15, help="seconds of writing before freezing")
    p.add_argument("--off", type=float, default=0.8, help="seconds without writing before unfreezing")
    p.add_argument("--lookback", type=float, default=0.4, help="reference frame is taken this many seconds before onset")
    p.add_argument("--margin", type=float, default=0.5, help="mask margin around the hand, as a fraction of hand box size")
    p.add_argument("--no-breath", action="store_true", help="disable subtle motion of the frozen area")
    return p.parse_args()


def hand_box(lms, w, h, margin):
    xs = np.array([p.x for p in lms]) * w
    ys = np.array([p.y for p in lms]) * h
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    m = margin * max(x1 - x0, y1 - y0)
    return (int(max(0, x0 - m)), int(max(0, y0 - m)), int(min(w, x1 + m)), int(min(h, y1 + m)))


class HandTrack:
    """Per-hand history for the motion feature."""

    def __init__(self, window):
        self.rel = collections.deque(maxlen=window)  # fingertip pos relative to wrist, in hand sizes

    def update(self, lms, fps):
        pts = np.array([[p.x, p.y] for p in lms])
        size = np.linalg.norm(pts[MIDDLE_MCP] - pts[WRIST]) + 1e-6
        grip = np.linalg.norm(pts[THUMB_TIP] - pts[INDEX_TIP]) / size
        tips = (pts[THUMB_TIP] + pts[INDEX_TIP] + pts[MIDDLE_TIP]) / 3
        self.rel.append((tips - pts[WRIST]) / size)
        if len(self.rel) < 3:
            speed = 0.0
        else:
            r = np.array(self.rel)
            speed = float(np.linalg.norm(np.diff(r, axis=0), axis=1).mean() * fps)
        return grip, speed


def main():
    a = parse_args()
    if not a.input.exists():
        sys.exit(f"no such file: {a.input}")
    out = a.output or (HERE / "output" / f"{a.input.stem}.frozen.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(a.input))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    ok, frame = cap.read()
    if not ok:
        sys.exit("cannot read video")
    h, w = frame.shape[:2]

    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y",
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-",
         "-i", str(a.input), "-map", "0:v", "-map", "1:a?",
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "copy", "-shortest", str(out)],
        stdin=subprocess.PIPE)

    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mpt.BaseOptions(model_asset_path=str(MODEL)),
        running_mode=vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.4, min_hand_presence_confidence=0.4, min_tracking_confidence=0.4))

    window = max(3, int(0.5 * fps))
    tracks = {}
    history = collections.deque(maxlen=max(2, int(a.lookback * fps) + 1))  # (frame, boxes)
    on_need, off_need = max(1, int(a.on * fps)), max(1, int(a.off * fps))
    fade_in, fade_out = max(1, int(0.15 * fps)), max(1, int(0.5 * fps))
    yy, xx = np.mgrid[0:h, 0:w]

    frozen = False
    streak_on = streak_off = 0
    ref = None            # reference frame
    mask = None           # accumulated binary mask (uint8)
    alpha = 0.0           # current blend strength 0..1
    last_boxes = []
    last_ts = -1
    episodes = 0
    i = 0
    while ok:
        ts = int(cap.get(cv2.CAP_PROP_POS_MSEC))
        ts = max(ts, last_ts + 1)
        last_ts = ts
        res = landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)

        boxes, writing, info = [], False, []
        for k, lms in enumerate(res.hand_landmarks):
            label = res.handedness[k][0].category_name if res.handedness else str(k)
            tr = tracks.setdefault(label, HandTrack(window))
            grip, speed = tr.update(lms, fps)
            boxes.append(hand_box(lms, w, h, a.margin))
            hand_writing = grip < a.grip and speed > a.motion
            writing |= hand_writing
            info.append((label, grip, speed, hand_writing, lms))
        if boxes:
            last_boxes = boxes
        elif frozen:
            boxes = last_boxes  # hand lost to motion blur: keep covering where it was

        # hysteresis
        if writing:
            streak_on, streak_off = streak_on + 1, 0
        else:
            streak_off, streak_on = streak_off + 1, 0
        if not frozen and streak_on >= on_need:
            frozen = True
            episodes += 1
            ref_frame, ref_boxes = history[0] if history else (frame, boxes)
            ref = ref_frame.copy()
            mask = np.zeros((h, w), np.uint8)
            for x0, y0, x1, y1 in ref_boxes + boxes:
                mask[y0:y1, x0:x1] = 255
        elif frozen and streak_off >= off_need:
            frozen = False

        history.append((frame.copy(), boxes))

        if frozen:
            for x0, y0, x1, y1 in boxes:
                mask[y0:y1, x0:x1] = 255
            alpha = min(1.0, alpha + 1.0 / fade_in)
        else:
            alpha = max(0.0, alpha - 1.0 / fade_out)

        outf = frame
        if alpha > 0 and ref is not None:
            src = ref
            if not a.no_breath:
                t = i / fps
                dx, dy = 0.6 * math.sin(2 * math.pi * 0.23 * t), 0.4 * math.sin(2 * math.pi * 0.31 * t + 1)
                src = cv2.warpAffine(ref, np.float32([[1, 0, dx], [0, 1, dy]]), (w, h), borderMode=cv2.BORDER_REFLECT)
            k = max(15, (int(0.04 * max(w, h)) | 1))
            m = cv2.GaussianBlur(mask, (k, k), 0).astype(np.float32)[..., None] / 255.0 * alpha
            outf = (src.astype(np.float32) * m + frame.astype(np.float32) * (1 - m)).astype(np.uint8)

        if a.debug:
            outf = outf.copy()
            for label, grip, speed, hw, lms in info:
                for p in lms:
                    cv2.circle(outf, (int(p.x * w), int(p.y * h)), 3, (0, 0, 255) if hw else (0, 255, 0), -1)
                x0, y0, _, _ = hand_box(lms, w, h, 0)
                cv2.putText(outf, f"{label} grip={grip:.2f} speed={speed:.2f}", (x0, max(15, y0 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1, cv2.LINE_AA)
            if mask is not None and alpha > 0:
                cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                cv2.drawContours(outf, cs, -1, (255, 0, 255), 1)
            cv2.putText(outf, f"{'FROZEN' if frozen else 'live'} a={alpha:.2f}", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255) if frozen else (0, 255, 0), 2, cv2.LINE_AA)

        ff.stdin.write(outf.tobytes())
        i += 1
        if total and i % 30 == 0:
            print(f"\r{i}/{total} frames, freezes: {episodes}", end="", file=sys.stderr)
        ok, frame = cap.read()

    ff.stdin.close()
    ff.wait()
    print(f"\rdone: {i} frames, freezes: {episodes} -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
