# -*- coding: utf-8 -*-
"""
Audio mix driven by a JSON config. 按 JSON 配置混音。

  python3 mix.py mix.json mix.wav          (see examples/mix.example.json)

Keys
  total       output length (s)
  vo          voiceover file;  vo_blocks: [[vo_start, vo_end, offset], ...] — cut only inside pauses
  src         recording / source audio for the keys below
  music       [[src_start, dur, at]]  long original audio (song playback etc.), −15 LUFS
  duck        [[t0, t1]]              music ducked to 0.28 (≈ −11 dB) while talking; 0.12 s in, 0.6 s out
  clips       [[src_start, dur, at]]  clips that MUST match loudness (before/after comparisons) — each −15 LUFS
  beds        [[src_start, dur, at]]  quiet original audio under the voice (−16.5 dB relative)
  whoosh / tap / tick                 times for subtle synthesized SFX

Standards: voice −16 LUFS · comparison clips equal within 0.1 LU · SFX barely audible
(no pitched "pop/biu" sounds) · final limiter at 0.89.
"""
import json
import os
import subprocess
import sys

import numpy as np

SR = 48000


def load(path, ss=None, t=None, first_ch=False):
    cmd = ['ffmpeg', '-v', 'error']
    if ss is not None:
        cmd += ['-ss', str(ss)]
    if t is not None:
        cmd += ['-t', str(t)]
    # first_ch: read the left channel only — a stereo→mono downmix inflates peaks by ~3 dB
    cmd += ['-i', path] + (['-af', 'pan=mono|c0=c0'] if first_ch else ['-ac', '1']) + ['-ar', str(SR), '-f', 'f32le', '-']
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        err = p.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'ffmpeg could not read {path}: {err}')
    x = np.frombuffer(p.stdout, np.float32).astype(np.float64)
    if x.size == 0:
        raise RuntimeError(f'No audio samples were read from {path}')
    return x


def lufs(x):
    if x is None or len(x) == 0:
        raise ValueError('Cannot measure LUFS for an empty signal')
    p = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                        '-af', 'loudnorm=print_format=json', '-f', 'null', '-'], input=x.astype(np.float32).tobytes(),
                       capture_output=True).stderr.decode()
    start = p.find('{')
    if start < 0:
        raise RuntimeError(f'ffmpeg did not return loudness data: {p[-500:]}')
    try:
        data, _ = json.JSONDecoder().raw_decode(p[start:])
        value = float(data['input_i'])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f'Could not parse loudness data from ffmpeg: {p[-500:]}') from exc
    if not np.isfinite(value):
        raise ValueError(f'LUFS measurement is not finite: {value}')
    return value


def fade(x, ms_in=12, ms_out=12):
    if len(x) == 0:
        return x
    a = min(int(SR * ms_in / 1000), len(x))
    b = min(int(SR * ms_out / 1000), len(x))
    if a + b > len(x):
        a = min(a, len(x) // 2)
        b = min(b, len(x) - a)
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)
    return x


rng = np.random.default_rng(7)


def _env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def whoosh(dur=0.38, lo=600, hi=4500):
    n = int(SR * dur); X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    y = np.zeros(n); seg = 8; L = n // seg
    for k in range(seg):                       # stepped band-pass = filtered noise sweep
        c = lo + (hi - lo) * (k + .5) / seg
        yk = np.fft.irfft(X * np.exp(-((f - c) / (c * 0.6)) ** 2), n)
        y[k * L:(k + 1) * L] = yk[k * L:(k + 1) * L]
    return y / np.abs(y).max() * np.sin(np.pi * np.clip(np.arange(n) / n, 0, 1)) ** 2


def tap():
    n = int(SR * 0.05)
    return rng.standard_normal(n) * _env(n, 0.0005, 0.006) * 0.6


def tick():
    n = int(SR * 0.06); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1900 * t) + 0.4 * np.sin(2 * np.pi * 3100 * t)) * _env(n, 0.001, 0.012)


def main(cfg_path, out):
    c = json.load(open(cfg_path, encoding='utf-8'))
    N = int(c['total'] * SR)
    voice, music, sfx = np.zeros(N), np.zeros(N), np.zeros(N)

    def put(buf, sig, at, g=1.0):
        if sig is None or len(sig) == 0:
            return
        j = int(round(at * SR))
        src0 = max(0, -j)
        dst0 = max(0, j)
        if dst0 >= len(buf) or src0 >= len(sig):
            return
        count = min(len(sig) - src0, len(buf) - dst0)
        if count > 0:
            buf[dst0:dst0 + count] += g * sig[src0:src0 + count]

    vo = load(c['vo']); vo *= 10 ** ((-16 - lufs(vo)) / 20)
    for a, b, off in c.get('vo_blocks', [[0, 99, 0.3]]):
        put(voice, fade(vo[int(a * SR):int(min(b, len(vo) / SR) * SR)].copy()), a + off)

    src = c.get('src')
    for st, d, at in c.get('music', []):
        m = load(src, st, d); m *= 10 ** ((-15 - lufs(m)) / 20); put(music, fade(m, 20, 300), at)
    if c.get('duck'):
        t = np.arange(N) / SR; g = np.ones(N)
        for d0, d1 in c['duck']:
            dist = np.maximum((d0 - t) / 0.12, (t - d1) / 0.6)     # <0 inside, grows outside
            g = np.minimum(g, 0.28 + 0.72 * np.clip(dist, 0, 1))
        music *= g
    for st, d, at in c.get('clips', []):
        x = load(src, st, d); x *= 10 ** ((-15 - lufs(x)) / 20); put(music, fade(x, 10, 150), at)
    for st, d, at in c.get('beds', []):
        x = load(src, st, d); x *= 10 ** ((-15 - lufs(x)) / 20) * 0.15; put(music, fade(x, 60, 60), at)

    for at in c.get('whoosh', []):
        put(sfx, whoosh(), at - 0.08, 0.035)
    for at in c.get('tap', []):
        put(sfx, tap(), at, 0.03)
    for at in c.get('tick', []):
        put(sfx, tick(), at, 0.035)

    mix = voice + music + sfx
    st = np.repeat(mix[:, None], 2, 1).astype(np.float32)
    encoded = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-',
                              '-af', 'alimiter=level_in=1:level_out=1:limit=0.89:attack=5:release=60:level=0',
                              '-c:a', 'pcm_s16le', out], input=st.tobytes(), capture_output=True)
    if encoded.returncode != 0:
        err = encoded.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'ffmpeg could not write {out}: {err}')
    if not os.path.exists(out) or os.path.getsize(out) == 0:
        raise RuntimeError(f'ffmpeg produced no audio file at {out}')
    chk = load(out, first_ch=True)
    print('output LUFS', round(lufs(chk), 1), '| peak', round(float(np.abs(chk).max()), 3))
    for st_, d, at in c.get('clips', []):
        print(f'  clip @{at}s loudness', round(lufs(chk[int(at * SR):int((at + d) * SR)]), 2), 'LUFS')


if __name__ == '__main__':
    main(*sys.argv[1:3])
