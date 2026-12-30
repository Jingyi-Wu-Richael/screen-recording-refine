<div align="center">

# 🎬 录屏精修 Screen Recording Refine

**把一段平平无奇的手机录屏，自动精修成和口播严丝合缝的讲解视频。**

自己画出来的框选 · 荧光笔横扫 · 手绘红圈 · 手写便签批注 · 点击涟漪——
每一个都卡在口播说到那个词的瞬间。

[English](README.md) · **简体中文**

<img src="docs/hero_zh.png" width="560" alt="原始录屏 vs 精修后">

</div>

---

## 为什么做这个

录屏是展示产品最真实的方式，也是最难看下去的画面。
传统做法是在剪辑软件里一帧帧拖框、对关键帧——一条视频几个小时，日更根本扛不住。

**录屏精修**是一个 [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) 加一个轻量 Python 库。你只要交给 AI 三样东西：

1. 📱 原始录屏
2. 🎙️ 口播 mp3
3. 📝 这一段的脚本

就能拿回一条 1080×1920 竖屏成片：按口播时间标出重点，附带 SRT 字幕和可改可重出的渲染脚本。

<div align="center">
<img src="docs/demo_zh.gif" width="300" alt="动态演示">
</div>

## 亮点

| | |
|---|---|
| 🎯 **逐词对位** | 用口播的逐词时间驱动画面：每个框、标签、批注都在对应词出口前 0–0.15 秒弹出。 |
| ✂️ **智能变速** | 打字、加载、滚动自动加速 3–8 倍，关键画面定格，不留一秒废镜头。 |
| 🎥 **虚拟运镜** | 在原画面上缓动推近、平移，在口播停顿处硬切。 |
| ✍️ **有人味的批注** | 描边动画、回弹弹出、手写便签，用来解释这一步为什么重要。 |
| 🔊 **专业的声音** | 口播 −16 LUFS，说话时音乐自动压低，修改前后对比两段响度差 < 0.1 LU，音效轻到刚好。 |
| 🧾 **绝不造假** | 录屏里没有的画面不伪造；缺镜头、拿不准的地方，精确到秒告诉你。 |
| 🔁 **随时可改** | 每段就是一个短 Python 文件：修改文字或时间后可以重新渲染。 |

## 快速上手

### 作为 Agent Skill 使用

请使用能在本地运行 Python 和 FFmpeg 的 Agent。先查看[环境要求](#环境要求)。

[下载 ZIP](https://github.com/Jingyi-Wu-Richael/screen-recording-refine/archive/refs/heads/main.zip)，解压后将包含 `SKILL.md`、`scripts/` 和 `references/` 的目录改名为 `screen-recording-refine`，整个放进 Agent 的 skills 目录。重新加载后，附上录屏、口播和脚本，试试这句话。

> 「根据我的录屏、口播和脚本帮我精修，要精细的重点突出、框选和批注。」

Agent 会按 [`SKILL.md`](SKILL.md) 执行：摸素材 → 量坐标 → 变速 → 出预览 → 混音 → 质检 → 交付。

### 作为 Python 库使用

```bash
git clone https://github.com/Jingyi-Wu-Richael/screen-recording-refine && cd screen-recording-refine
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt            # numpy、opencv-python、pycairo、pillow
# python3 -m pip install -r requirements-optional.txt   # 可选：vosk 逐词时间
# 用系统字体工具安装 Noto Sans CJK 和 ZCOOL KuaiLe
# 字体名称不同时设置 REFINE_SANS_FONT / REFINE_HAND_FONT

python3 examples/demo.py --lang zh --out docs      # 不需要任何素材，生成上面的演示
```

以下示例使用自己的录屏和口播。请按素材修改模板里的分辨率、抽帧起点、成片时长、变速和批注。每个项目使用单独的工作目录，示例中为 `/tmp/work`。

```bash
python3 scripts/probe.py rec.mp4 vo.mp3 /tmp/work previews          # 素材里到底有什么
# 可选，安装 Vosk 并填入本地模型路径后使用
# python3 scripts/probe.py rec.mp4 vo.mp3 /tmp/work previews --model /path/to/vosk-model --words-out /tmp/work/words.json
python3 scripts/probe.py grid rec.mp4 previews 5.2,9.5             # 带源像素坐标网格的关键帧
mkdir -p /tmp/work/fr
ffmpeg -ss 1 -t 25 -i rec.mp4 -r 30 -q:v 3 /tmp/work/fr/%04d.jpg   # 抽帧
cp scripts/template_render.py scripts/render_intro.py              # 改 SEGS / CAM / draw()
python3 scripts/still.py scripts/render_intro.py preview.jpg 0.6,1.8,3.2
# 先复制示例并替换素材路径和时间，再执行
cp examples/mix.example.json /tmp/work/mix.json
python3 scripts/mix.py /tmp/work/mix.json mix.wav
bash scripts/render_all.sh scripts/render_intro.py final.mp4 mix.wav
# 先按成片时间轴写好 /tmp/work/segments.json，时间单位为秒。示例为
# [{"start":0.4,"end":2.1,"text":"点开搜索框"}]
python3 scripts/write_srt.py /tmp/work/segments.json captions.srt
```

一段的叠加层代码读起来就像分镜表：

```python
def draw(ctx, t, cam):
    box = cam.r(68, 342, 1255, 935)                                   # 源像素坐标
    focus(ctx, t, box, 2.30, 5.0)                                     # 「……挑了最顺的那一版」
    tag(ctx, t, '挑最顺的：候选 2', box[0] + 6, box[1] - 22, 2.40, 5.0)
    highlighter(ctx, t, cam.spans([(130, 485, 565, 62)]), 2.6)
    circle(ctx, t, cam.r(300, 530, 380, 600), 3.0)
    hand_note(ctx, t, '其余歌词\n一个字都不动', box[2] - 230, box[3] + 30, 3.2, 5.0, anchor='r')
```

## 目录结构

```
SKILL.md                    给 Agent 的说明（流程、风格、底线、质检）
references/style-guide.md   完整的视觉 / 时间 / 音频规范 + 验证过的套路
references/delivery-note.md 中英双语交付说明模板
scripts/refine_lib.py       基元：框选、标签、荧光笔、红圈、箭头、手写批注、涟漪、浮起卡、虚拟镜头、时间重映射
scripts/template_render.py  每段的模板（SEGS · CAM · draw）
scripts/probe.py            运动图、联系表、口播停顿与逐词时间、坐标网格
scripts/still.py            关键时刻预览拼图
scripts/mix.py              JSON 驱动混音：口播分块、闪避、等响度对比片段、轻音效
scripts/write_srt.py        从 Vosk 词级时间或修正后的时间段生成 SRT
scripts/render_all.sh       并行渲染 + 拼接 + 合成
examples/demo.py            虚构界面演示（生成 docs 里的 GIF 和封面图）
```

## 环境要求

Python 3.9+、ffmpeg、numpy、opencv-python、pycairo、pillow · 字体：Noto Sans CJK SC、ZCOOL KuaiLe · 可选：vosk（逐词时间）。
macOS 和 Linux 需要先安装 Cairo 运行库与 `pkg-config`，再安装 `pycairo`。建议使用项目虚拟环境安装 Python 依赖。字体名称不同时设置 `REFINE_SANS_FONT` 和 `REFINE_HAND_FONT`。


## 常见问题

**横屏、英文内容能用吗？** 能。画布默认 1080×1920（`refine_lib.py` 里的 `W, H`）；安装英文 Vosk 模型后，通过 `probe.py --model` 指定即可，所有文字都只是字符串。

**能从音频里识别歌词吗？** 不能——歌声的语音识别不可靠。需要人耳确认的地方，skill 会告诉你在第几秒。

**为什么不做成图形界面？** 因为剪辑由 Agent 来写。你只需要看预览和成片，修改就是一行代码的差异。

## 许可证

[MIT](LICENSE)。字体遵循各自许可（Noto CJK 与 ZCOOL KuaiLe 均为 SIL Open Font License 1.1）。请只处理你有权使用的素材。
