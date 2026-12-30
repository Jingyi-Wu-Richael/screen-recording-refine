<div align="center">

# 🎬 Screen Recording Refine

**Turn a raw phone screen recording into a polished, voiceover-synced explainer — automatically.**

Focus boxes that draw themselves · highlighter sweeps · hand-drawn circles · handwritten sticky notes · tap ripples —
each one landing on the exact word the narrator says.

**English** · [简体中文](README.zh-CN.md)

<img src="docs/hero_en.png" width="560" alt="Raw recording vs refined output">

</div>

---

## Why

Screen recordings are the most honest way to show a product. They are also the most boring thing to watch.
The usual fix — hours in an editor dragging rectangles and nudging keyframes — doesn't scale when you ship a video every day.

**Screen Recording Refine** is an [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) plus a small Python library. Hand your AI agent three things:

1. 📱 the raw screen recording
2. 🎙️ the voiceover (mp3)
3. 📝 the script for that segment

…and get back a vertical 1080×1920 clip where every callout is timed to the speech, plus an SRT and an editable render script.

<div align="center">
<img src="docs/demo_en.gif" width="300" alt="Animated demo">
</div>

## What you get

| | |
|---|---|
| 🎯 **Word-level sync** | Voiceover word timings drive the picture: every box, tag and note pops 0–0.15 s before its word. |
| ✂️ **Smart time remap** | Typing, loading and scrolling get sped up 3–8×; the frames that matter freeze. No dead air. |
| 🎥 **Virtual camera** | Eased push-ins and pans on the source, with hard cuts at voiceover pauses. |
| ✍️ **Human-feeling annotations** | Draw-on strokes, overshoot pops, handwritten notes that explain why each step matters. |
| 🔊 **Broadcast-sane audio** | Voice at −16 LUFS, music ducked under speech, before/after clips loudness-matched within 0.1 LU, SFX kept subtle. |
| 🧾 **Honest by design** | Never fakes footage. Missing shots and unverifiable assumptions are reported with exact timestamps. |
| 🔁 **Re-editable** | Every segment is a short Python file: edit a label or timing and render again. |

## Quick start

### As an Agent Skill

Use an agent that can run Python and FFmpeg locally. Check the [requirements](#requirements) first.

[Download the ZIP](https://github.com/Jingyi-Wu-Richael/screen-recording-refine/archive/refs/heads/main.zip), extract it and rename the folder containing `SKILL.md`, `scripts/` and `references/` to `screen-recording-refine`. Place the entire folder in your agent’s skills directory. Reload the agent and attach the recording, voiceover and script with this prompt.

> "Refine this screen recording with this voiceover and script — highlight and annotate the key steps."

The agent follows [`SKILL.md`](SKILL.md): probe → measure → remap → render previews → mix → QA → deliver.

### As a library

```bash
git clone https://github.com/Jingyi-Wu-Richael/screen-recording-refine && cd screen-recording-refine
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt            # numpy, opencv-python, pycairo, pillow
# python3 -m pip install -r requirements-optional.txt   # optional word-level timings with vosk
# install Noto Sans CJK and ZCOOL KuaiLe with your OS font tools
# set REFINE_SANS_FONT / REFINE_HAND_FONT when the family names differ

python3 examples/demo.py --lang en --out docs      # renders the demo above, no footage needed
```

For your own footage, adapt the template’s source size, start time, duration, remapping and overlays. Use a fresh project directory for each run. These examples use `/tmp/work`.

```bash
python3 scripts/probe.py rec.mp4 vo.mp3 /tmp/work previews          # what's in the footage?
# Optional. Install Vosk first and set the local model path below.
# python3 scripts/probe.py rec.mp4 vo.mp3 /tmp/work previews --model /path/to/vosk-model --words-out /tmp/work/words.json
python3 scripts/probe.py grid rec.mp4 previews 5.2,9.5             # source-pixel grids
mkdir -p /tmp/work/fr
ffmpeg -ss 1 -t 25 -i rec.mp4 -r 30 -q:v 3 /tmp/work/fr/%04d.jpg   # extract frames
cp scripts/template_render.py scripts/render_intro.py              # edit SEGS / CAM / draw()
python3 scripts/still.py scripts/render_intro.py preview.jpg 0.6,1.8,3.2
# copy the example, replace its input paths and timings, then run it
cp examples/mix.example.json /tmp/work/mix.json
python3 scripts/mix.py /tmp/work/mix.json mix.wav
bash scripts/render_all.sh scripts/render_intro.py final.mp4 mix.wav
# First create /tmp/work/segments.json with times in seconds on the final timeline.
# [{"start":0.4,"end":2.1,"text":"Tap the search box"}]
python3 scripts/write_srt.py /tmp/work/segments.json captions.srt
```

A segment's overlay code reads like a storyboard:

```python
def draw(ctx, t, cam):
    box = cam.r(68, 342, 1255, 935)                                   # source pixels
    focus(ctx, t, box, 2.30, 5.0)                                     # "...pick the one that flows"
    tag(ctx, t, 'Picked: Candidate 2', box[0] + 6, box[1] - 22, 2.40, 5.0)
    highlighter(ctx, t, cam.spans([(130, 485, 565, 62)]), 2.6)
    circle(ctx, t, cam.r(300, 530, 380, 600), 3.0)
    hand_note(ctx, t, 'Rest of the song\nstays untouched', box[2] - 230, box[3] + 30, 3.2, 5.0, anchor='r')
```

## Repository layout

```
SKILL.md                    agent instructions (workflow, style, non-negotiables, QA)
references/style-guide.md   full visual / timing / audio spec + proven patterns
references/delivery-note.md bilingual delivery-note template
scripts/refine_lib.py       primitives: focus, tag, highlighter, circle, arrow, hand_note, ripple, liftcard, Cam, Source
scripts/template_render.py  per-segment template (SEGS · CAM · draw)
scripts/probe.py            motion map, contact sheets, voiceover pauses & word timings, coordinate grids
scripts/still.py            preview grid of key moments
scripts/mix.py              JSON-driven mix: voice blocks, ducking, loudness-matched clips, subtle SFX
scripts/write_srt.py        SRT writer for Vosk words or corrected timed segments
scripts/render_all.sh       parallel render + concat + mux
examples/demo.py            synthetic demo (generates docs/*.gif, docs/*.png)
```

## Requirements

Python 3.9+, ffmpeg, numpy, opencv-python, pycairo, pillow · fonts: Noto Sans CJK SC, ZCOOL KuaiLe · optional: vosk for word timings.
On macOS and Linux, install a Cairo runtime and `pkg-config` before installing `pycairo`. Use a project virtual environment for Python packages. Set `REFINE_SANS_FONT` and `REFINE_HAND_FONT` when your font family names differ.


## FAQ

**Does it work for landscape or English content?** Yes. The canvas is 1080×1920 by default (`W, H` in `refine_lib.py`); install the English Vosk model and pass it with `probe.py --model`, and all text is just strings.

**Can it read song lyrics from audio?** No — speech recognition on singing is unreliable. The skill tells you when something needs your ears and at which timestamp.

**Why not a GUI editor?** Because the agent writes the edit. You review previews and the final cut; changes are one-line diffs.

## License

[MIT](LICENSE). Fonts keep their own licenses (Noto CJK and ZCOOL KuaiLe are SIL Open Font License 1.1). Only use footage you have the rights to.
