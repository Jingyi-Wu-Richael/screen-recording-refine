# -*- coding: utf-8 -*-
"""
refine_lib — annotation primitives for polishing phone screen recordings.

Everything you need to turn a raw screen capture into a voiceover-synced explainer:
easing, a virtual camera (push-in / pan on the source), time remapping, and animated
overlays — focus boxes, gradient tags, highlighter sweeps, hand-drawn circles, arrows,
handwritten sticky notes, tap ripples and lifted "zoom cards".

Output canvas: 1080×1920 @ 30 fps (vertical). Source resolution can be anything;
all overlay coordinates are written in *source pixels* and mapped through `Cam`.

录屏精修绘图库：缓动、虚拟镜头、时间重映射，以及框选 / 渐变标签 / 荧光笔 / 手绘圈 / 箭头 /
手写便签 / 点击涟漪 / 浮起放大卡。输出 1080×1920@30，坐标一律写源像素，经 Cam 换算。

License: MIT
"""
import math
import os
import subprocess

import cairo
import cv2
import numpy as np

W, H, FPS = 1080, 1920, 30

# Fonts (override with env vars). HAND must be installed in ~/.fonts — see SKILL.md.
# 字体可用环境变量覆盖。ZCOOL KuaiLe 不含 → ✓ 等符号，批注里用文字代替。
HAND = os.environ.get('REFINE_HAND_FONT', 'ZCOOL KuaiLe')
SANS = os.environ.get('REFINE_SANS_FONT', 'Noto Sans CJK SC')

# Palette 调色板
ORANGE = (1.0, 0.40, 0.10)
PINK = (1.0, 0.24, 0.43)
YEL = (1.0, 0.86, 0.30)
RED = (0.96, 0.22, 0.20)
INK = (0.10, 0.10, 0.12)
PAPER = (1.0, 0.97, 0.86)

# ───────────────────────────── easing / timing ─────────────────────────────

def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))

def ease_io(u):
    u = clamp(u)
    return 4 * u * u * u if u < .5 else 1 - (-2 * u + 2) ** 3 / 2

def ease_out(u):
    u = clamp(u)
    return 1 - (1 - u) ** 3

def ease_back(u):
    """Overshoot ease used for the 'pop-in' of tags and notes."""
    u = clamp(u); c1 = 1.9; c3 = c1 + 1
    return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2

def prog(t, t0, d):
    """0→1 progress of an animation that starts at t0 and lasts d seconds."""
    return clamp((t - t0) / d)

def vis(t, t0, t1, fin=0.15, fout=0.2):
    """Opacity of an element visible from t0 to t1 with fade-in / fade-out."""
    if t < t0 or t > t1 + fout:
        return 0.0
    return min(clamp((t - t0) / fin), clamp((t1 + fout - t) / fout))

def pop_scale(t, t0, d=0.32):
    return 0.55 + 0.45 * ease_back(prog(t, t0, d))

# ───────────────────────────── drawing helpers ─────────────────────────────

def rrect(ctx, x0, y0, x1, y1, r):
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    ctx.new_sub_path()
    ctx.arc(x1 - r, y0 + r, r, -math.pi / 2, 0); ctx.arc(x1 - r, y1 - r, r, 0, math.pi / 2)
    ctx.arc(x0 + r, y1 - r, r, math.pi / 2, math.pi); ctx.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()

def _rrect_from_top(ctx, x0, y0, x1, y1, r):
    """Rounded rect path that starts at the top-left corner (for the draw-on stroke). Returns its length."""
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    ctx.new_path(); ctx.move_to(x0 + r, y0); ctx.line_to(x1 - r, y0)
    ctx.arc(x1 - r, y0 + r, r, -math.pi / 2, 0); ctx.line_to(x1, y1 - r)
    ctx.arc(x1 - r, y1 - r, r, 0, math.pi / 2); ctx.line_to(x0 + r, y1)
    ctx.arc(x0 + r, y1 - r, r, math.pi / 2, math.pi); ctx.line_to(x0, y0 + r)
    ctx.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    return 2 * (x1 - x0 + y1 - y0) - 8 * r + 2 * math.pi * r

def grad_or(ctx, x0, y0, x1, y1, a=1.0):
    """Signature orange → pink gradient."""
    g = cairo.LinearGradient(x0, y0, x1, y1)
    g.add_color_stop_rgba(0, 1.0, 0.52, 0.12, a); g.add_color_stop_rgba(1, 1.0, 0.22, 0.42, a)
    return g

def font(ctx, fam, size, bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)

def text_w(ctx, s):
    return ctx.text_extents(s).x_advance

def check_icon(ctx, x, y, s, color, a=1.0):
    ctx.move_to(x, y + s * 0.5); ctx.line_to(x + s * 0.38, y + s * 0.86); ctx.line_to(x + s, y + s * 0.1)
    ctx.set_line_width(s * 0.2); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_source_rgba(*color, a); ctx.stroke()

# ───────────────────────────── overlay primitives ─────────────────────────────
# All primitives take output-space coordinates (use cam.r / cam.p / cam.spans to convert).
# 所有基元接收输出坐标，用 cam.r / cam.p / cam.spans 从源像素换算。

def tag(ctx, t, text, x, y, t0, t1, size=46, anchor='lb', style='grad', hand=False, rot=0.0):
    """Pill-shaped label that pops in. 渐变胶囊标签。

    anchor: two letters — horizontal l/c/r + vertical t/c/b — saying which point of the pill sits at (x, y).
    Convention: put it just outside the top-left of a focus box → (rect[0]+6, rect[1]-22, anchor='lb').
    style: 'grad' (primary) | 'white' (secondary, orange outline) | 'dark' (status / caption).
    Returns the drawn bounding box, or None when invisible.
    """
    a = vis(t, t0, t1)
    if a <= 0:
        return None
    font(ctx, HAND if hand else SANS, size, bold=not hand)
    tw = text_w(ctx, text); px, py = size * 0.62, size * 0.36
    w, h = tw + 2 * px, size + 2 * py
    ox = {'l': 0, 'c': -w / 2, 'r': -w}[anchor[0]]
    oy = {'t': 0, 'c': -h / 2, 'b': -h}[anchor[1]]
    sc = pop_scale(t, t0)
    x = clamp(x, 18 - ox, W - 18 - ox - w); y = clamp(y, 18 - oy, H - 18 - oy - h)   # keep on screen
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(sc, sc); ctx.translate(ox, oy)
    ctx.push_group()
    rrect(ctx, 4, 8, w + 4, h + 8, h / 2); ctx.set_source_rgba(0, 0, 0, 0.22); ctx.fill()
    rrect(ctx, 0, 0, w, h, h / 2)
    if style == 'grad':
        ctx.set_source(grad_or(ctx, 0, 0, w, h)); ctx.fill()
    elif style == 'white':
        ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); ctx.set_line_width(4); ctx.set_source_rgb(*ORANGE); ctx.stroke()
    else:
        ctx.set_source_rgba(0.08, 0.08, 0.1, 0.86); ctx.fill()
    ctx.set_source_rgb(*(INK if style == 'white' else (1, 1, 1)))
    ctx.move_to(px, py + size * (0.84 if hand else 0.86)); ctx.show_text(text)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
    ctx.restore()
    return (x + ox * sc, y + oy * sc, x + (ox + w) * sc, y + (oy + h) * sc)

def focus(ctx, t, rect, t0, t1, dim=0.55, r=30, color=ORANGE, lw=7, draw=0.45):
    """Focus box: stroke draws on from the top-left corner; optional dimming outside. 框选 + 外部压暗。

    dim 0.45–0.55 for the main subject, 0 for a secondary outline-only box.
    """
    a = vis(t, t0, t1, 0.2, 0.25)
    if a <= 0:
        return
    x0, y0, x1, y1 = rect
    if dim > 0:
        ctx.save(); ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        ctx.rectangle(0, 0, W, H); rrect(ctx, x0, y0, x1, y1, r)
        ctx.set_source_rgba(0, 0, 0, dim * a); ctx.fill(); ctx.restore()
    p = ease_io(prog(t, t0, draw))
    L = _rrect_from_top(ctx, x0, y0, x1, y1, r)
    ctx.save(); ctx.set_line_width(lw + 8); ctx.set_source_rgba(*color, 0.25 * a)       # soft glow
    ctx.set_dash([L * p, L + 10]); ctx.stroke_preserve()
    ctx.set_line_width(lw); ctx.set_source_rgba(*color, a); ctx.stroke(); ctx.restore()

def highlighter(ctx, t, spans, t0, per=0.24, t1=99, color=YEL, alpha=0.62):
    """Marker sweep over text lines, one after another; MULTIPLY blend keeps glyphs crisp. 荧光笔。

    spans: [(x0, x1, y_center, height)] in output space — build with cam.spans().
    per:   seconds per line.
    """
    a = vis(t, t0, t1, 0.05, 0.25)
    if a <= 0 or not spans:
        return
    ctx.save(); ctx.set_operator(cairo.OPERATOR_MULTIPLY)
    tot = sum(s[1] - s[0] for s in spans) or 1; acc = 0
    p_all = clamp((t - t0) / (per * len(spans)))
    for (x0, x1, yc, h) in spans:
        seg = (x1 - x0) / tot
        pp = clamp((p_all - acc) / seg) if seg > 0 else 1; acc += seg
        if pp <= 0:
            continue
        xe = x0 + (x1 - x0) * ease_out(pp)
        rrect(ctx, x0 - 4, yc - h * 0.52, xe + 4, yc + h * 0.52, 6)
        ctx.set_source_rgba(*color, alpha * a); ctx.fill()
    ctx.restore()

def circle(ctx, t, rect, t0, t1=99, color=RED, lw=6, pad=10):
    """Hand-drawn ellipse around a word, number or icon (slight overshoot). 手绘红圈。
    Stagger several by 0.08–0.12 s (rhymes, changed characters…)."""
    a = vis(t, t0, t1, 0.05, 0.25)
    if a <= 0:
        return
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; rx, ry = (x1 - x0) / 2 + pad, (y1 - y0) / 2 + pad * 0.8
    p = ease_out(prog(t, t0, 0.3))
    ctx.save(); ctx.translate(cx, cy); ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, -2.2, -2.2 + 2 * math.pi * 1.08 * p); ctx.restore()
    ctx.set_line_width(lw); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_source_rgba(*color, a); ctx.stroke()

def arrow(ctx, t, p0, p1, t0, t1=99, color=RED, lw=5, bend=0.25):
    """Curved hand-drawn arrow from p0 to p1 (e.g. from a note to the text it explains). 弯箭头。"""
    a = vis(t, t0, t1, 0.05, 0.2)
    if a <= 0:
        return
    p = ease_out(prog(t, t0, 0.35))
    (x0, y0), (x1, y1) = p0, p1
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2; dx, dy = x1 - x0, y1 - y0
    cx, cy = mx - dy * bend, my + dx * bend
    n = 30; pts = []
    for i in range(int(n * p) + 1):
        u = i / n
        pts.append(((1 - u) ** 2 * x0 + 2 * (1 - u) * u * cx + u * u * x1, (1 - u) ** 2 * y0 + 2 * (1 - u) * u * cy + u * u * y1))
    if len(pts) < 2:
        return
    ctx.set_line_width(lw); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(*pts[0])
    for q in pts[1:]:
        ctx.line_to(*q)
    ctx.set_source_rgba(*color, a); ctx.stroke()
    if p > 0.85:
        (ax, ay), (bx, by) = pts[-2], pts[-1]; ang = math.atan2(by - ay, bx - ax); L = 22
        ctx.move_to(bx - L * math.cos(ang - 0.5), by - L * math.sin(ang - 0.5)); ctx.line_to(bx, by)
        ctx.line_to(bx - L * math.cos(ang + 0.5), by - L * math.sin(ang + 0.5))
        ctx.stroke()

def hand_note(ctx, t, text, x, y, t0, t1, size=52, color=RED, anchor='l', bg=True, rot=-0.03):
    """Handwritten sticky note — says *why it matters*, in a short spoken phrase. 手写便签批注。
    (x, y) = top edge; anchor l/c/r = horizontal alignment. Multi-line with '\\n'."""
    a = vis(t, t0, t1)
    if a <= 0:
        return
    font(ctx, HAND, size)
    lines = text.split('\n'); tw = max(text_w(ctx, s) for s in lines)
    lh = size * 1.22; w, h = tw + size * 0.9, lh * len(lines) + size * 0.45
    ox = {'l': 0, 'c': -w / 2, 'r': -w}[anchor]
    x = clamp(x, 18 - ox, W - 18 - ox - w)
    sc = pop_scale(t, t0)
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(sc, sc); ctx.translate(ox, 0)
    ctx.push_group()
    if bg:
        rrect(ctx, 5, 9, w + 5, h + 9, 14); ctx.set_source_rgba(0, 0, 0, 0.18); ctx.fill()
        rrect(ctx, 0, 0, w, h, 14); ctx.set_source_rgb(*PAPER); ctx.fill()
    ctx.set_source_rgb(*color)
    for i, s in enumerate(lines):
        ctx.move_to(size * 0.45, size * 0.22 + lh * i + size * 0.95); ctx.show_text(s)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a); ctx.restore()

def ripple(ctx, t, x, y, t0):
    """Tap feedback — add one for every real tap in the recording. 点击涟漪。"""
    u = prog(t, t0, 0.55)
    if u <= 0 or u >= 1:
        return
    for k in (0, 0.25):
        v = clamp((u - k) / 0.75)
        if v <= 0:
            continue
        ctx.arc(x, y, 18 + 70 * ease_out(v), 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 0.85 * (1 - v)); ctx.set_line_width(7); ctx.stroke()
    ctx.arc(x, y, 26, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 0.55 * (1 - u)); ctx.fill()

def liftcard(ctx, t, src_img, srect, scale, cx, cy, t0, t1, masks=(), mask_color=None):
    """Lift a region of the source frame into a floating zoom card (caption close-up). 浮起放大卡。

    srect: (x0, y0, x1, y1) source pixels; scale: zoom factor; (cx, cy): card centre in output space.
    masks: source-space rects inside srect to paint over (hide neighbouring text).
    """
    a = vis(t, t0, t1, 0.22, 0.25)
    if a <= 0:
        return None
    x0, y0, x1, y1 = srect
    crop = src_img[y0:y1, x0:x1].copy()
    fill = mask_color if mask_color is not None else crop[2:6, 2:6].mean((0, 1))
    for (mx0, my0, mx1, my1) in masks:
        crop[my0 - y0:my1 - y0, mx0 - x0:mx1 - x0] = fill
    cw, ch = int((x1 - x0) * scale), int((y1 - y0) * scale)
    big = cv2.resize(crop, (cw, ch), interpolation=cv2.INTER_CUBIC)
    bgra = np.dstack([big, np.full(big.shape[:2], 255, np.uint8)]).copy()
    surf = cairo.ImageSurface.create_for_data(bgra, cairo.FORMAT_RGB24, cw, ch, cw * 4)
    sc = 0.8 + 0.2 * ease_back(prog(t, t0, 0.38)); pad = 26
    ctx.save(); ctx.translate(cx, cy); ctx.scale(sc, sc); ctx.translate(-cw / 2, -ch / 2)
    ctx.push_group()
    rrect(ctx, -pad + 8, -pad + 14, cw + pad + 8, ch + pad + 14, 30); ctx.set_source_rgba(0, 0, 0, 0.3); ctx.fill()
    rrect(ctx, -pad, -pad, cw + pad, ch + pad, 30); ctx.set_source(grad_or(ctx, -pad, -pad, cw + pad, ch + pad)); ctx.fill()
    rrect(ctx, -pad + 7, -pad + 7, cw + pad - 7, ch + pad - 7, 24); ctx.set_source_rgb(1.0, 0.95, 0.93); ctx.fill()
    ctx.set_source_surface(surf, 0, 0); ctx.rectangle(0, 0, cw, ch); ctx.fill()
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a); ctx.restore()
    surf.finish()
    return (cx - (cw / 2 + pad) * sc, cy - (ch / 2 + pad) * sc, cx + (cw / 2 + pad) * sc, cy + (ch / 2 + pad) * sc)

# ───────────────────────────── virtual camera ─────────────────────────────

class Cam:
    """Virtual camera over the source frame. 虚拟镜头。

    keys: [(t, cx, cy, s), ...] — centre in source pixels, s = zoom where 1.0 fills the output width.
    Eased between keys. For a hard cut, place two keys 0.01 s apart.
    Keep s ≤ ~1.15 for full-width UI on tall phone recordings, or the sides get cropped.
    """
    def __init__(self, keys, t, sw, sh):
        if not keys:
            raise ValueError('CAM must contain at least one key')
        if any(keys[i][0] > keys[i + 1][0] for i in range(len(keys) - 1)):
            raise ValueError('CAM keys must be sorted by output time')
        if t <= keys[0][0]:
            _, cx, cy, s = keys[0]
        else:
            cx = cy = s = None
            for i in range(len(keys) - 1):
                t0, x0, y0, s0 = keys[i]; t1, x1, y1, s1 = keys[i + 1]
                if t0 <= t <= t1:
                    u = ease_io((t - t0) / (t1 - t0)) if t1 > t0 else 1
                    cx, cy, s = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, s0 + (s1 - s0) * u
                    break
            if cx is None:
                _, cx, cy, s = keys[-1]
        z = W / sw * s
        hw, hh = W / 2 / z, H / 2 / z
        self.cx = clamp(cx, hw, sw - hw); self.cy = clamp(cy, hh, sh - hh); self.z = z

    def p(self, x, y):
        """source point → output point"""
        return ((x - self.cx) * self.z + W / 2, (y - self.cy) * self.z + H / 2)

    def r(self, x0, y0, x1, y1):
        """source rect → output rect"""
        a = self.p(x0, y0); b = self.p(x1, y1)
        return (a[0], a[1], b[0], b[1])

    def spans(self, spans_src):
        """highlighter spans [(x0, x1, yc, h)] source → output"""
        out = []
        for x0, x1, yc, h in spans_src:
            a = self.p(x0, yc); b = self.p(x1, yc); out.append((a[0], b[0], a[1], h * self.z))
        return out

    def warp(self, img):
        z = self.z
        M = np.float32([[z, 0, W / 2 - self.cx * z], [0, z, H / 2 - self.cy * z]])
        return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_REPLICATE)

# ───────────────────────────── time remap + frames ─────────────────────────────

class Source:
    """Time-remapped access to pre-extracted frames. 时间重映射 + 读帧。

    frames_dir: JPGs from `ffmpeg -ss START -i rec.mp4 -r 30 -q:v 3 DIR/%04d.jpg`
    segs: [(out_start, out_end, src_start, src_end)] — src_start == src_end means freeze-frame.
    Speed up long actions (typing, generating, scrolling) 3–8×; hold the frames that matter.
    """
    def __init__(self, frames_dir, start, segs):
        if not segs:
            raise ValueError('SEGS must contain at least one segment')
        previous_end = None
        for a, b, s0, s1 in segs:
            if b <= a:
                raise ValueError(f'Invalid SEGS interval {a}–{b}')
            if previous_end is not None and abs(a - previous_end) > 1e-6:
                raise ValueError('SEGS must be contiguous with no gaps or overlaps')
            if s1 < s0:
                raise ValueError(f'Source time must not move backwards in SEGS: {s0}–{s1}')
            previous_end = b
        self.d, self.start, self.segs, self.cache = frames_dir, start, segs, {}

    def src_t(self, t):
        if t < self.segs[0][0]:
            return self.segs[0][2]
        for a, b, s0, s1 in self.segs:
            if a <= t < b:
                return s0 if s0 == s1 else s0 + (s1 - s0) * (t - a) / (b - a)
        return self.segs[-1][3]

    def load(self, st):
        i = int(round((st - self.start) * FPS)) + 1
        if i not in self.cache:
            if len(self.cache) > 8:
                self.cache.clear()
            im = cv2.imread(f'{self.d}/{i:04d}.jpg')
            if im is None:
                raise FileNotFoundError(f'Missing frame {self.d}/{i:04d}.jpg (recording {st:.2f}s): '
                                        f'extracted range does not cover SEGS / 抽帧范围没覆盖 SEGS')
            self.cache[i] = im
        return self.cache[i]

# ───────────────────────────── compose + encode ─────────────────────────────

def compose(base_bgr, draw_fn):
    """Draw overlays (draw_fn(ctx)) on a 1080×1920 BGR frame; returns BGRA."""
    buf = np.dstack([base_bgr, np.full((H, W), 255, np.uint8)]).copy()
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, W, H, W * 4)
    ctx = cairo.Context(surf); ctx.set_antialias(cairo.ANTIALIAS_BEST)
    draw_fn(ctx); surf.flush(); out = buf.copy(); surf.finish()
    return out

def render(frame_fn, f0, f1, out, crf=17):
    """Encode frames [f0, f1) of frame_fn(t) → H.264. ~15–20 fps on 4 cores; run halves in parallel (render_all.sh)."""
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(crf),
                            '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    try:
        for f in range(f0, f1):
            enc.stdin.write(frame_fn(f / FPS).tobytes())
        enc.stdin.close()
    except Exception:
        if enc.stdin and not enc.stdin.closed:
            enc.stdin.close()
        enc.kill()
        enc.wait()
        raise
    returncode = enc.wait()
    if returncode != 0:
        raise RuntimeError(f'ffmpeg failed while rendering {out} with exit code {returncode}')
