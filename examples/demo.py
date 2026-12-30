# -*- coding: utf-8 -*-
"""
Self-contained demo: draws a fictional app screen (no real footage needed) and animates
every primitive on it. Produces the README hero image and GIF.
自带演示：画一个虚构 App 界面并演示全部基元，生成 README 用的封面图和 GIF。

  python3 examples/demo.py --lang en --out docs      # → docs/demo_en.gif, docs/hero_en.png
  python3 examples/demo.py --lang zh --out docs      # → docs/demo_zh.gif, docs/hero_zh.png
"""
import argparse
import os
import subprocess
import sys
import tempfile

import cairo
import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from refine_lib import (FPS, H, INK, SANS, W, Cam, arrow, circle, compose, focus, font, hand_note,  # noqa: E402
                        highlighter, ripple, rrect, tag, text_w)

TEXT = {
    'en': dict(title='Song Studio', sub='Chat → song, edit any line',
               me='Make the last line feel warmer —\nkeep the melody, change one word.',
               bot='Here are 3 candidates. Listen and pick one:',
               cands=[('Candidate 1', 'one more draft, one more try'),
                      ('Candidate 2', 'one more year, one more try'),
                      ('Candidate 3', 'one more year, one more time')],
               use='Use', t_box='Only this line changes', t_pick='Picked: Candidate 2',
               note='Rest of the song\nstays untouched', changed=('year',), raw='RAW', out='REFINED'),
    'zh': dict(title='写歌工作室', sub='聊着写歌，哪句不满意改哪句',
               me='最后一句想更温暖一点，\n旋律不动，只换一个字。',
               bot='给你 3 个候选，听完选一个：',
               cands=[('候选 1', '再来一版 再来一次'),
                      ('候选 2', '再来一年 再来一次'),
                      ('候选 3', '再来一年 再来一回')],
               use='选用', t_box='只改这一句', t_pick='挑最顺的：候选 2',
               note='其余歌词\n一个字都不动', changed=('年',), raw='原始录屏', out='精修后'),
}


def draw_screen(L):
    """A fictional phone UI, 1080×1920, returned as BGR. Also returns the coordinates we annotate."""
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.99, 0.95, 0.92); g.add_color_stop_rgb(1, 0.95, 0.94, 0.99)
    c.set_source(g); c.paint()
    font(c, SANS, 30, True); c.set_source_rgb(*INK); c.move_to(48, 60); c.show_text('9:41')
    font(c, SANS, 52, True); c.move_to(60, 190); c.show_text(L['title'])
    font(c, SANS, 32); c.set_source_rgb(0.45, 0.45, 0.5); c.move_to(60, 245); c.show_text(L['sub'])
    # user bubble
    rrect(c, 260, 320, 1020, 520, 36); c.set_source_rgb(1.0, 0.91, 0.86); c.fill()
    font(c, SANS, 36); c.set_source_rgb(*INK)
    for i, s in enumerate(L['me'].split('\n')):
        c.move_to(300, 400 + i * 58); c.show_text(s)
    # bot bubble
    rrect(c, 60, 570, 900, 680, 36); c.set_source_rgb(1, 1, 1); c.fill()
    font(c, SANS, 36); c.set_source_rgb(*INK); c.move_to(100, 638); c.show_text(L['bot'])
    boxes = {}
    y = 730
    for i, (name, line) in enumerate(L['cands']):
        rrect(c, 60, y, 1020, y + 250, 34); c.set_source_rgb(1, 1, 1); c.fill()
        font(c, SANS, 32, True); c.set_source_rgb(0.95, 0.42, 0.15); c.move_to(100, y + 62); c.show_text(name)
        font(c, SANS, 46, True); c.set_source_rgb(*INK); c.move_to(100, y + 140); c.show_text(line)
        # word positions for the changed character(s)
        spans = []
        for k in L['changed']:
            idx = line.find(k)
            if idx >= 0:
                x0 = 100 + text_w(c, line[:idx])
                spans.append((x0, x0 + text_w(c, k)))
        boxes[i] = dict(card=(60, y, 1020, y + 250), line=(100, 100 + text_w(c, line), y + 124), spans=spans)
        # play bar + use button
        c.arc(130, y + 200, 26, 0, 6.3); c.set_source_rgb(0.93, 0.93, 0.95); c.fill()
        c.move_to(122, y + 186); c.line_to(122, y + 214); c.line_to(144, y + 200); c.close_path(); c.set_source_rgb(*INK); c.fill()
        rrect(c, 180, y + 196, 760, y + 204, 4); c.set_source_rgb(0.85, 0.85, 0.88); c.fill()
        rrect(c, 820, y + 172, 980, y + 228, 28); c.set_source_rgb(1.0, 0.88, 0.82); c.fill()
        font(c, SANS, 30, True); c.set_source_rgb(0.9, 0.35, 0.1)
        c.move_to(900 - text_w(c, L['use']) / 2, y + 211); c.show_text(L['use'])
        boxes[i]['use'] = (900, y + 200)
        y += 290
    surf.flush()
    img = np.ndarray((H, W, 4), np.uint8, surf.get_data())[:, :, :3].copy()
    return img, boxes


def build(lang):
    L = TEXT[lang]
    screen, B = draw_screen(L)
    CAM = [(0.0, 540, 960, 1.0), (0.8, 540, 960, 1.0), (1.6, 540, 1180, 1.12), (5.6, 540, 1200, 1.14)]
    b = B[1]

    def frame(t):
        cam = Cam(CAM, t, W, H)

        def draw(ctx):
            card = cam.r(*b['card'])
            focus(ctx, t, card, 0.9, 9, dim=0.55, r=34)
            tag(ctx, t, L['t_box'], card[0] + 6, card[1] - 22, 1.1, 2.9)
            tag(ctx, t, L['t_pick'], card[0] + 6, card[1] - 22, 3.0, 9)
            x0, x1, yc = b['line']
            highlighter(ctx, t, cam.spans([(x0, x1, yc, 58)]), 1.6, per=0.45)
            for k, (sx0, sx1) in enumerate(b['spans']):
                circle(ctx, t, cam.r(sx0 - 2, yc - 32, sx1 + 2, yc + 26), 2.2 + 0.12 * k, lw=7, pad=12)
            ux, uy = b['use']
            ripple(ctx, t, *cam.p(ux, uy), 3.0)
            note_y = cam.p(0, b['card'][3])[1] + 40
            hand_note(ctx, t, L['note'], W - 80, note_y, 3.6, 9, size=58, anchor='r')
            if b['spans']:
                sx0, sx1 = b['spans'][0]
                arrow(ctx, t, (W - 420, note_y + 10), cam.p((sx0 + sx1) / 2 + 30, yc + 40), 3.9, bend=-0.25)
        return compose(cam.warp(screen), draw)
    return screen, frame


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--lang', default='en', choices=['en', 'zh']); ap.add_argument('--out', default='docs')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    screen, frame = build(a.lang)
    L = TEXT[a.lang]
    # GIF: 5.4 s at 15 fps, 432×768
    with tempfile.TemporaryDirectory() as td:
        for i in range(int(5.4 * 15)):
            cv2.imwrite(f'{td}/{i:04d}.png', cv2.resize(frame(i / 15)[:, :, :3], (432, 768), interpolation=cv2.INTER_AREA))
        gif = os.path.join(a.out, f'demo_{a.lang}.gif')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '15', '-i', f'{td}/%04d.png', '-vf',
                        'split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4',
                        gif], check=True)
    # hero: raw vs refined side by side
    raw = cv2.resize(screen, (540, 960), interpolation=cv2.INTER_AREA)
    ref = cv2.resize(frame(4.8)[:, :, :3], (540, 960), interpolation=cv2.INTER_AREA)
    gap = np.full((960, 40, 3), 255, np.uint8)
    hero = np.hstack([raw, gap, ref])
    bar = np.full((90, hero.shape[1], 3), 255, np.uint8)
    hero = np.vstack([bar, hero])
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, hero.shape[1], hero.shape[0])
    buf = np.ndarray((hero.shape[0], hero.shape[1], 4), np.uint8, surf.get_data()); buf[:, :, :3] = hero; buf[:, :, 3] = 255
    c = cairo.Context(surf); font(c, SANS, 40, True); c.set_source_rgb(0.4, 0.4, 0.45)
    c.move_to(270 - text_w(c, L['raw']) / 2, 62); c.show_text(L['raw'])
    c.set_source_rgb(0.95, 0.4, 0.1); c.move_to(580 + 270 - text_w(c, L['out']) / 2, 62); c.show_text(L['out'])
    surf.flush()
    cv2.imwrite(os.path.join(a.out, f'hero_{a.lang}.png'), np.ndarray((hero.shape[0], hero.shape[1], 4), np.uint8, surf.get_data())[:, :, :3])
    print('wrote', gif, 'and hero')


if __name__ == '__main__':
    main()
