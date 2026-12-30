# -*- coding: utf-8 -*-
"""
Render template — copy this file per segment and edit the three ★ blocks: SEGS, CAM, draw().
渲染模板：每段复制一份，只改 ★ 标注的三块。

  extract frames : ffmpeg -ss 1.0 -t 25 -i rec.mp4 -r 30 -q:v 3 /tmp/work/fr/%04d.jpg
  preview stills : python3 still.py render_mysegment.py preview.jpg 0.6,1.8,3.2
  full render    : bash render_all.sh render_mysegment.py out.mp4 [mix.wav]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refine_lib import *  # noqa: F401,F403  W/H/FPS, Cam, Source, compose, render, tag, focus, ...

SW, SH = 1320, 2868                               # ★ source resolution (iPhone 15/16 Pro: 1320×2868)
FR = os.environ.get('FR', '/tmp/work/fr')         #   extracted frames
FR_START = 1.0                                    # ★ recording second where extraction started
TOTAL = 11.0                                      # ★ output length ≈ voiceover length + 0.3–0.6 s
NFRAMES = int(round(TOTAL * FPS))

# ★ Time remap: (out_start, out_end, src_start, src_end). src_start == src_end → freeze-frame.
SEGS = [
    (0.00, 1.10, 1.80, 4.80),    # typing the search, 2.7× faster
    (1.10, 2.25, 6.00, 6.00),    # hold on the search result
    (2.25, TOTAL, 9.50, 9.50),   # hold on the home screen
]

# ★ Camera: (t, centre_x, centre_y, zoom) in source pixels. Two keys 0.01 s apart = hard cut.
CAM = [
    (0.00, SW / 2, 1300, 1.00), (1.10, SW / 2, 1180, 1.00),
    (2.25, SW / 2, 1300, 1.00), (3.30, SW / 2, 1100, 1.06), (TOTAL, SW / 2, 1100, 1.08),
]

SRC = Source(FR, FR_START, SEGS)


def draw(ctx, t, cam):
    """★ Overlays. Coordinates = source pixels (from `probe.py grid`), converted with cam.r / cam.p / cam.spans.
    Timings = voiceover word times + block offset: each element pops 0–0.15 s before its word."""
    if t < 2.25:
        sb = cam.r(118, 198, 1272, 342)
        focus(ctx, t, sb, 0.15, 2.25, dim=0, lw=6)                           # outline only
        tag(ctx, t, 'Search the app', sb[0] + 6, sb[3] + 20, 0.25, 1.15, anchor='lt')
    if t >= 2.25:
        bb = cam.r(68, 342, 1255, 935)
        focus(ctx, t, bb, 2.30, TOTAL, dim=0.55, r=34)                       # outline + dim the rest
        highlighter(ctx, t, cam.spans([(130, 485, 565, 62)]), 2.6, t1=TOTAL)
        circle(ctx, t, cam.r(130, 610, 690, 785), 3.0, TOTAL, lw=7, pad=16)
        hand_note(ctx, t, 'Why this matters', bb[2] - 230, bb[3] + 30, 3.2, TOTAL, anchor='r')
        ripple(ctx, t, *cam.p(1110, 1268), 3.5)


def frame(t):
    cam = Cam(CAM, t, SW, SH)
    return compose(cam.warp(SRC.load(SRC.src_t(t))), lambda ctx: draw(ctx, t, cam))


if __name__ == '__main__':
    f0, f1, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    render(frame, f0, min(f1, NFRAMES), out)
