# Style Guide · 视觉与音频规范

The look is deliberately consistent so a whole video made of many segments feels like one piece.
所有段落共用同一套风格，拼成一条完整视频时不会割裂。

## 1. Visual vocabulary · 视觉元素

| Element 元素 | Function | Defaults | When to use 什么时候用 |
|---|---|---|---|
| Focus box 框选 | `focus(ctx,t,rect,t0,t1,dim,r,lw)` | `dim=0.55, r=30, lw=7`, draw-on 0.45 s | The one thing the viewer must look at now. `dim=0` = outline only for secondary items. 当下唯一要看的东西 |
| Tag 标签 | `tag(ctx,t,text,x,y,t0,t1,size,anchor,style)` | `size=46, style='grad'` | Names what is in the box, ≤ 12 Chinese chars / 4 English words. `'white'` secondary, `'dark'` status. 给框起名字 |
| Highlighter 荧光笔 | `highlighter(ctx,t,cam.spans([...]),t0,per)` | yellow, α 0.62, `per=0.24` s/line | Exact words the voiceover quotes or the user typed. 口播引用的原文 |
| Circle 红圈 | `circle(ctx,t,rect,t0,t1,lw,pad)` | red, `lw=6, pad=10` | A single character, number or icon: rhymes, the changed word, "1000". Stagger 0.08–0.12 s. 单字/数字/图标 |
| Hand note 手写批注 | `hand_note(ctx,t,text,x,y,t0,t1,size,anchor)` | ZCOOL KuaiLe, red on cream, rot −0.03 | *Why it matters*, in spoken language: "your own words went straight into the lyrics". 写「为什么重要」 |
| Arrow 箭头 | `arrow(ctx,t,p0,p1,t0,bend)` | red, `bend=±0.2` | Link a note to the exact text it explains. 连接批注和原文 |
| Ripple 涟漪 | `ripple(ctx,t,x,y,t0)` | white, 0.55 s | Every real tap in the recording. 每次真实点击 |
| Zoom card 浮起卡 | `liftcard(ctx,t,img,srect,scale,cx,cy,t0,t1,masks)` | gradient frame | Caption close-up of a message the script says to "特写". Mask neighbouring text. 字幕特写 |
| Progress chips 进度条 | custom (see examples) | dark bar, white pills | Counting things: candidates 1–4, listening notes lighting up one by one. 计数类信息 |

Colours: `ORANGE (1,.40,.10)` · `PINK (1,.24,.43)` · `YEL (1,.86,.30)` · `RED (.96,.22,.20)` · gradient orange→pink.
Fonts: tags `Noto Sans CJK SC Bold`; notes `ZCOOL KuaiLe` (no `→ ✓` glyphs — write words instead, 用文字代替符号).

## 2. Layout rules · 版面

- Tag sits just outside the focus box's top-left corner (`anchor='lb'`); if that collides with UI, put it below the box (`anchor='lt'`).
- Notes go in empty space next to the box, never on the emphasised text. Long notes: two lines with `\n`.
- One sentence of voiceover → at most **one main box + one tag + one note**. More information = more beats, not more clutter.
- Camera zoom on full-width phone UI ≤ 1.15; zoom further only on a small region of text.
- Light backgrounds + white text → add a dark rounded backing.

## 3. Timing rules · 时间

- Output time = voiceover time + block offset. Cut voiceover blocks only inside detected pauses (fade 12 ms).
- Each element starts 0–0.15 s **before** the word it illustrates. Typical reveal order within a sentence: box → tag (+0.1 s) → highlighter / circles (on the keyword) → note (+0.3 s).
- Section changes (new screen, new camera position) sit inside voiceover pauses. 0.15–0.18 s crossfade between sections that change layout.
- Remap time instead of letting the recording play: typing / generating / scrolling 3–8× faster; freeze the frame that carries the point. If a script says "scroll slowly", freeze + slow push-in.
- If something needs reading time and the voiceover doesn't pause, shift the next voiceover block later.

## 4. Audio · 音频

| Layer | Level |
|---|---|
| Voiceover 口播 | −16 LUFS integrated |
| Original song / app audio 原声 | −15 LUFS; ducked to 0.28 (≈ −11 dB) under voice, 0.12 s down / 0.6 s up |
| Before / after clips 对比片段 | each normalised to −15 LUFS; verify in the final file, difference < 0.1 LU |
| Listening beds 试听垫底 | −15 LUFS × 0.15 under the voice |
| SFX 音效 | whoosh 0.035, tap 0.03, tick 0.035 — barely there. No pitched pops. 要非常轻 |
| Master | `alimiter limit=0.89` |

Measuring tips: read peaks from one channel (`pan=mono|c0=c0`) — a stereo→mono downmix overstates peaks by ~3 dB. `ffmpeg -v error` hides `volumedetect` output.

## 5. Patterns that worked · 用过的好套路

- **Chat with an AI**: box the user's message → highlighter on the key request → zoom card of that sentence → each key reply gets its own box + tag ("organised into 4 parts", "rhymes on -an") → circles on rhyme characters.
- **Before / after**: title card ("same line · same volume") → big lyric card with the changed characters underlined + live waveform + top-left "Before" / "After" badge → note "only these two characters changed".
- **Candidates**: progress chips "1 · 2 · 3 · 4" lighting up as each is generated / auditioned; the chosen one turns gradient with "Picked".
- **Song playback**: karaoke line underline + a short note per line linking lyrics to what the user said; "listening notes" chips that light up with the voiceover; a chip that pulses on real detected drum hits.
- **Mini-program / app tour**: box the search field → dim everything except the result row → circle the icon → ripple on tap → one box per entry point, ~1 s each.
