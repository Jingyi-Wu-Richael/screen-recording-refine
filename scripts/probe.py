# -*- coding: utf-8 -*-
"""
Step 1 — understand the footage before designing anything. 第 1 步：先摸清素材。

  python3 probe.py <recording> <voiceover.mp3> <work_dir> <preview_dir>
      → stream info, motion map (cuts / scrolls), 1-fps contact sheets,
        voiceover pauses, and word-level timings (if a Vosk model is available)

  python3 probe.py grid <recording> <preview_dir> 5.2,9.5,15.0
      → key frames with a source-pixel coordinate grid (every 100 px)

Word timings need `pip install vosk` + a model (default /tmp/vm/vosk-model-small-cn-0.22,
override with VOSK_MODEL). For English voiceovers use vosk-model-small-en-us-0.15.
Homophone errors are normal — correct them against the script.
"""
import argparse
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np


def run(*args, binary=False):
    """Keep paths literal and surface FFmpeg failures before using partial output."""
    p = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True)
    if p.returncode:
        detail = p.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'{args[0]} failed: {detail[-1200:]}')
    if binary:
        return p.stdout
    return (p.stdout + p.stderr).decode(errors='replace')


def motion_map(src):
    p = run('ffmpeg', '-v', 'error', '-i', src, '-vf', 'scale=135:240,format=gray',
            '-r', '30', '-f', 'rawvideo', '-', binary=True)
    a = np.frombuffer(p, np.uint8).reshape(-1, 240, 135).astype(np.int16)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    s = ''.join(' ' if v < 0.3 else ('.' if v < 2 else ('o' if v < 8 else '#')) for v in d)
    print('Motion map (1 char = 1/30 s; # = cut / fast scroll)')
    for i in range(0, len(s), 60):
        print(f'{i/30:5.1f}s |{s[i:i+60]}|')


def sheets(src, work, view):
    from PIL import Image, ImageDraw
    with tempfile.TemporaryDirectory(dir=work) as frames:
        run('ffmpeg', '-v', 'error', '-i', src, '-vf', 'fps=1,scale=200:-1',
            os.path.join(frames, '%06d.png'))
        files = sorted(Path(frames).glob('*.png'))
        for k in range(0, len(files), 14):
            with Image.open(files[k]) as first:
                w, h = first.size
            c = Image.new('RGB', (w * 7, h * 2), 'white')
            d = ImageDraw.Draw(c)
            for i, path in enumerate(files[k:k + 14]):
                x, y = (i % 7) * w, (i // 7) * h
                with Image.open(path) as im:
                    c.paste(im, (x, y))
                d.rectangle([x, y, x + 40, y + 16], fill='black')
                d.text((x + 3, y + 2), f'{k+i}s', fill='yellow')
            c.save(f'{view}/sheet{k//14}.png')
    print('Contact sheets →', view)


def grid_font(size=20):
    """Find a usable grid font on common platforms, then fall back to Pillow's default."""
    from PIL import ImageFont
    candidates = [
        os.environ.get('REFINE_GRID_FONT'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
        '/Library/Fonts/Arial Bold.ttf',
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def vo_info(vo, model_path=None, words_out=None):
    r = run('ffmpeg', '-hide_banner', '-i', vo, '-af', 'silencedetect=n=-38dB:d=0.15', '-f', 'null', '-')
    ss = re.findall(r'silence_(start|end): ([0-9.]+)', r)
    print('Voiceover pauses (only cut blocks here):', [(k, float(v)) for k, v in ss])
    model = model_path or os.environ.get('VOSK_MODEL', '/tmp/vm/vosk-model-small-cn-0.22')
    try:
        import vosk
        vosk.SetLogLevel(-1); m = vosk.Model(model)
        pcm = run('ffmpeg', '-v', 'error', '-i', vo, '-ac', '1', '-ar', '16000', '-f', 's16le', '-', binary=True)
        rec = vosk.KaldiRecognizer(m, 16000); rec.SetWords(True); rec.AcceptWaveform(pcm)
        j = json.loads(rec.FinalResult())
        print('Word timings:', ' '.join(f"{w['word']}@{w['start']:.2f}" for w in j.get('result', [])))
        if words_out:
            parent = os.path.dirname(os.path.abspath(words_out))
            os.makedirs(parent, exist_ok=True)
            with open(words_out, 'w', encoding='utf-8') as f:
                json.dump(j, f, ensure_ascii=False, indent=2)
            print('Word timing JSON →', words_out)
    except Exception as e:  # noqa: BLE001
        if words_out:
            raise RuntimeError(f'Cannot write the requested word timings: {e}') from e
        print('(word timings skipped:', e, ')')


def grid(src, view, times):
    from PIL import Image, ImageDraw
    os.makedirs(view, exist_ok=True)
    fnt = grid_font(20)
    for token in times.split(','):
        t = token.strip()
        if not re.fullmatch(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)', t) or not math.isfinite(float(t)):
            raise ValueError(f'Expected a non-negative time in seconds, got {t!r}')
        data = run('ffmpeg', '-v', 'error', '-ss', t, '-i', src, '-frames:v', '1',
                   '-f', 'image2pipe', '-c:v', 'png', '-', binary=True)
        if not data:
            raise ValueError(f'No frame at {t}s in {src}')
        im = Image.open(io.BytesIO(data)).convert('RGB')
        sw, shh = im.size
        sc = 660 / sw
        im = im.resize((660, int(shh * sc))); d = ImageDraw.Draw(im)
        for y in range(0, shh, 100):
            d.line([(0, y * sc), (660, y * sc)], fill=(255, 0, 0) if y % 500 == 0 else (0, 200, 255))
            d.text((2, y * sc + 1), str(y), fill=(255, 0, 0), font=fnt)
        for x in range(0, sw, 100):
            d.line([(x * sc, 0), (x * sc, im.height)], fill=(0, 200, 255))
            d.text((x * sc + 2, 2), str(x), fill=(255, 0, 0), font=fnt)
        im.save(f'{view}/grid_{t}.png')
    print('Grid frames (labels = source pixels) →', view)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'grid':
        parser = argparse.ArgumentParser(description='Create source-pixel grid frames')
        parser.add_argument('mode', choices=['grid'])
        parser.add_argument('recording')
        parser.add_argument('preview_dir')
        parser.add_argument('times')
        args = parser.parse_args()
        grid(args.recording, args.preview_dir, args.times)
        return

    parser = argparse.ArgumentParser(description='Probe a recording and its voiceover')
    parser.add_argument('recording')
    parser.add_argument('voiceover')
    parser.add_argument('work_dir')
    parser.add_argument('preview_dir')
    parser.add_argument('--model', help='Vosk model directory, or set VOSK_MODEL')
    parser.add_argument('--words-out', help='Write Vosk word timings as JSON')
    args = parser.parse_args()

    src, vo, work, view = args.recording, args.voiceover, args.work_dir, args.preview_dir
    os.makedirs(work, exist_ok=True); os.makedirs(view, exist_ok=True)
    print(run('ffprobe', '-v', 'error', '-show_entries',
              'stream=codec_type,codec_name,width,height,r_frame_rate:format=duration', '-of', 'compact', src))
    volume = run('ffmpeg', '-hide_banner', '-i', src, '-af', 'volumedetect', '-f', 'null', '-')
    print('\n'.join(line for line in volume.splitlines() if 'mean_volume' in line or 'max_volume' in line))
    motion_map(src); sheets(src, work, view); vo_info(vo, args.model, args.words_out)


if __name__ == '__main__':
    main()
