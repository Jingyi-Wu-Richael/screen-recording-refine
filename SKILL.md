---
name: screen-recording-refine
description: Turn a raw phone screen recording + voiceover + script into a polished vertical explainer — animated focus boxes, highlighter sweeps, hand-drawn circles, handwritten notes and tap ripples, each timed to the spoken word. Use when asked to "refine / polish a screen recording", "highlight and annotate", "add callouts synced to the voiceover", or in Chinese 「在视频基础上精修」「重点突出和框选」「加批注」「按相同标准做这一段」.
---

# Screen Recording Refine

Raw screen capture in → voiceover-synced, annotated vertical clip out.
The style is fixed on purpose: same look, same timing rules, every segment. Don't improvise a new style.

**Inputs**: a phone screen recording (often 1320×2868 HEVC), the voiceover (mp3), and the segment's script (what must be shown + the spoken lines).
**Outputs** (save all deliverables in the user's output folder and present them):
- `<project>_<segment>_refined.mp4` — 1080×1920 @ 30 fps, H.264 crf 17, AAC 192k
- `<project>_<segment>_voiceover.srt` — on the output timeline, **not burned in** (the user styles captions in their editor)
- the render script + mix config, so any label can be changed and re-rendered in minutes

## Setup (check every session)

Use a project virtual environment or another existing project environment. Do not modify the system Python interpreter.

```bash
# Start in the folder containing SKILL.md, with the project environment active.
S="$PWD/scripts"
python3 -m pip install -q -r requirements.txt
```

The renderer needs `ffmpeg`, a Cairo runtime, and fonts that provide `Noto Sans CJK SC` and `ZCOOL KuaiLe`. On macOS or Linux, install the Cairo runtime and `pkg-config` with the platform's package manager before installing `pycairo`. Set `REFINE_SANS_FONT` and `REFINE_HAND_FONT` when the installed family names differ. Install word-timing support only when needed with `python3 -m pip install -r requirements-optional.txt`.

For Vosk, choose a model that matches the spoken language and pass it with `--model`, or set `VOSK_MODEL`. The default path is the Chinese model for backward compatibility. Sandboxes may wipe `/tmp`, so keep models and extracted frames in a persistent work directory when possible. If your image viewer can only open certain folders, write previews there, such as `outputs/.scratch/`, and remove only the previews you created before delivery.

## Workflow (track with a task list)

Use a fresh work directory for each project. Replace the sample path `/tmp/work` consistently, including the `FR` environment variable in the render template.

1. **Probe**: `python3 "$S/probe.py" rec.mp4 vo.mp3 /tmp/work <preview_dir> --model <vosk_model> --words-out /tmp/work/words.json` → streams, motion map, contact sheets, voiceover pauses, and optional word timings. Compare what the recording *actually* shows with the script and list every mismatch (missing screen, different entry name, two words changed instead of one…). Omit the timing flags when Vosk is unavailable.
2. **Measure**: `python3 "$S/probe.py" grid rec.mp4 <preview_dir> 5.2,9.5` → key frames with a source-pixel grid. For character-exact boxes, threshold the frame and take column projections. Write every coordinate in source pixels.
3. **Extract**: `mkdir -p /tmp/work/fr` then `ffmpeg -ss START -t DUR -i rec.mp4 -r 30 -q:v 3 /tmp/work/fr/%04d.jpg` (only the range you use).
4. **Timeline**: output time = voiceover time + block offset. Split voiceover only inside pauses; shift a block later when the picture needs reading time. Remap the picture with `SEGS`: speed up typing / generating / scrolling 3–8×, freeze the frames that matter. Verify that `SEGS` is sorted, covers the complete output range without gaps or overlaps, and stays inside the extracted source range. Output length ≈ voiceover + 0.3–0.6 s — if that's longer than the script says, say why instead of cramming.
5. **Render**: copy `"$S/template_render.py"` and `"$S/refine_lib.py"` into the project work directory. Name the template copy `render_x.py`. Set `SW`, `SH`, `FR_START`, `TOTAL`, `SEGS`, `CAM` and `draw()` to match the footage and narration. Preview 10–15 key moments with `python3 "$S/still.py" render_x.py p.jpg 0.6,1.8,…`, look at every one, fix, then `bash "$S/render_all.sh" render_x.py video.mp4`.
6. **Mix**: write a config like `examples/mix.example.json`, run `python3 "$S/mix.py" mix.json mix.wav`, then `bash "$S/render_all.sh" render_x.py final.mp4 mix.wav` (or mux with ffmpeg).
7. **QA**: sample the final file at 2 fps into contact sheets and check against the list below. Correct recognizer output against the script, then run `python3 "$S/write_srt.py" /tmp/work/segments.json <project>_<segment>_voiceover.srt`. The input may be Vosk JSON or a list of corrected `{start, end, text}` segments on the output timeline. Clean up previews and deliver.

## Style in one screen

Full spec, parameters and examples: [references/style-guide.md](references/style-guide.md).

- **Focus box** `focus()` — orange stroke draws on in 0.45 s; dim outside 0.45–0.55 for the subject, `dim=0` for secondary.
- **Tag** `tag()` — orange→pink pill, pops in just outside the box's top-left: `(rect[0]+6, rect[1]-22, anchor='lb')`.
- **Highlighter** `highlighter()` — yellow multiply sweep, line by line. **Circle** `circle()` — red hand-drawn ellipse on single words/numbers, staggered 0.08–0.12 s.
- **Hand note** `hand_note()` — handwritten sticky note that says *why it matters* in a short spoken phrase; `arrow()` to point at the source text.
- **Ripple** `ripple()` on every real tap. **Zoom card** `liftcard()` for caption close-ups.
- **Camera** `Cam` — zoom ≤ 1.15 for full-width UI (else the sides crop); hard cuts = two keys 0.01 s apart.
- **Timing** — every element pops 0–0.15 s before its word. Per spoken sentence: max one main box + one tag + one note. Nothing may cover what is being emphasised.
- **Audio** — voice −16 LUFS; original song −15 LUFS, ducked to 0.28 under voice; before/after clips matched within 0.1 LU; SFX barely audible (no pitched "pop/biu"); limiter 0.89.

## Non-negotiables

- **Never fake footage.** If the script asks for a screen the recording doesn't have, use the closest real footage and tell the user exactly what to re-record.
- **Flag uncertainty with a timestamp.** If you can't verify something by machine (e.g. which audio clip is the "before" version), give your best evidence-based pick and ask the user to listen at second X; make swapping it a one-parameter change.
- **Brand safety.** For sponsored content, read the brief's banned phrases first; no absolute claims; add "subject to official rules" next to prize/reward callouts.
- Report length differences and name mismatches in the delivery note.

## QA checklist

- [ ] Every box / circle lands on the right word, including during camera moves and cuts
- [ ] No label or note leaves the frame, overlaps another, or hides key UI
- [ ] White text on light backgrounds has a dark backing
- [ ] Each element appears with its word; section changes sit in voiceover pauses
- [ ] Comparison clips within 0.1 LU; final peak ≤ 0.89
- [ ] Typos, banned phrases, product names match the recording

Delivery note template (zh/en): [references/delivery-note.md](references/delivery-note.md).
