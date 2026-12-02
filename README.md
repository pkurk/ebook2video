# ebook2video

把电子书 / 科技文章做成**有人声讲解、有图解释**的视频。

当前仓库是第一个可跑通的 MVP：以《古今数学思想 第一册》第 1 章为样本，完成
**PDF → OCR → 大纲 → 讲解脚本 → 分镜 → 视觉图 → 配音 → 逐场视频 → 成片** 的全流程，
所有中间结果都保留，便于逐步分析和替换。

## 示例视频

- 电子书讲解示例：[Bilibili BV1hg1kziE8o](https://www.bilibili.com/video/BV1hg1kziE8o/)
- 电子书转视频示例：[Bilibili BV1NN1CzZEPZ](https://www.bilibili.com/video/BV1NN1CzZEPZ/)
- 论文讲解示例：[Bilibili BV1111CzhEPd](https://www.bilibili.com/video/BV1111CzhEPd/)

## 技术文档

完整架构、输入格式、章节识别、页码偏移、视觉/TTS/合成、论文 LLM 接入与已知限制：

- [技术文档：文本内容生成讲解视频](docs/技术文档_文本内容生成讲解视频.md)

## 样本结果

| 项 | 结果 |
| --- | --- |
| 输入 | `ebook/古今数学思想  （第一册）.pdf`（357 页，扫描版） |
| 试点 | 第 1 章 美索不达米亚的数学（印刷页 1–15） |
| 分镜 | 8 场：标题 / 时间线 / 六十进制 / 算术 / 代数 / 几何 / 书页 / 总结 |
| 旁白 | 1401 字，edge-tts 中文男声 |
| 成片 | 约 4.4 分钟，1920×1080，软字幕 |
| 输出 | `projects/古今数学思想_第一册/output/EP01 美索不达米亚的数学.mp4` |

示例画面：

![标题页](docs/sample_title.png)

![六十进制](docs/sample_number.png)

## 流程

```text
PDF
 │ 01b_ingest_toc.py     目录页 OCR（校正小节标题）
 │ 01_ingest_pdf.py      页图 + 正文 OCR
 ▼
source/pages/*.png, source/ocr/*.txt, source/toc/*
 │ 02_outline.py         章节小节 → outline.json
 │ 03_script.py          逐节抽取旁白 → script.json / script.md
 │ 04_storyboard.py      视觉类型 + 时长 → storyboard.json
 │ 05_visuals.py         1920×1080 视觉图 → assets/visuals/*.png
 │ 06_tts.py             逐场配音 → assets/audio/*.wav + timing.json
 │ 07_render_scenes.py   图 + 音 → assets/scenes/*.mp4
 │ 08_assemble.py        拼接 + SRT → output/EP01_*.mp4
 ▼
成片
```

## 快速开始

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

ffmpeg：默认优先用 `tools/ffmpeg_safe/ffmpeg.exe`，也可以设置 `FFMPEG_BIN`。

只跑第 1 章（已 OCR 过会跳过）：

```powershell
python run_pipeline.py `
  --pdf "ebook\古今数学思想  （第一册）.pdf" `
  --project "projects\古今数学思想_第一册" `
  --start-page 6 --end-page 20 --printed-start 1 `
  --toc-pages 1-4 `
  --chapter "第一章 美索不达米亚的数学" `
  --book-title "古今数学思想 第一册" `
  --voice zh-CN-YunxiNeural
```

也可以逐步跑：

```powershell
python 01b_ingest_toc.py "ebook\...pdf" --project "projects\..." --pages 1-4
python 01_ingest_pdf.py "ebook\...pdf" --project "projects\..." --start-page 6 --end-page 20 --printed-start 1
python 02_outline.py "projects\..." --chapter "第一章 美索不达米亚的数学"
python 03_script.py "projects\..."
python 04_storyboard.py "projects\..."
python 05_visuals.py "projects\..."
python 06_tts.py "projects\..." --voice zh-CN-YunxiNeural
python 07_render_scenes.py "projects\..."
python 08_assemble.py "projects\..."
```

## 中间结果

```text
projects/古今数学思想_第一册/
├─ source/
│  ├─ pages/page_0006.png ...      页图
│  ├─ ocr/page_0006.txt ...        逐页 OCR
│  ├─ toc/page_0001.txt ...        目录 OCR
│  ├─ pages.json
│  └─ toc_pages.json
├─ work/
│  ├─ outline.json                 章节小节
│  ├─ script.json / script.md      讲解脚本
│  ├─ storyboard.json              分镜（视觉类型/时长/页码）
│  ├─ timing.json                  每场配音时长
│  └─ EP01.srt                     字幕
├─ assets/
│  ├─ visuals/S01.png ...          每场视觉图
│  ├─ audio/S01.wav ...            每场配音
│  └─ scenes/S01.mp4 ...           每场视频
└─ output/
   └─ EP01_美索不达米亚的数学.mp4
```

## 只给电子书路径：auto_book.py

```powershell
# 先看自动识别出的章节
python auto_book.py "ebook\古今数学思想  （第一册）.pdf" --detect-only

# 全量或指定章节
python auto_book.py "ebook\古今数学思想  （第一册）.pdf" --chapter-range 1-14
python auto_book.py "ebook\某本书.epub" --chapter-range 1-3
python auto_book.py "ebook\某本书.azw3" --voice zh-CN-YunxiNeural
```

输出：

```text
projects/<书名>/output/EP01 ....mp4
projects/<书名>/output/EP02 ....mp4
...
```

每章的 `chXX_.../output` 仍保留一份；`run_book.py` / `auto_book.py` 会自动把成片汇总到书目录下的 `output/`，
也可以手动汇总已有结果：

```powershell
python collect_outputs.py "projects\<书名>"
```

### 支持的格式

| 格式 | 处理方式 | 状态 |
| --- | --- | --- |
| PDF（有文本层/书签） | PyMuPDF + 书签 | 支持 |
| PDF（扫描版） | 页图 + RapidOCR + 目录页识别 | 支持 |
| EPUB | ebooklib 解析 spine/nav，按章生成文字页图 | 支持 |
| AZW3 / MOBI | Calibre `ebook-convert` 转 EPUB | 支持（非 DRM） |
| DOCX / TXT / MD | 暂未接入 | 待加 |

注意：

- 扫描版 PDF 会自动 OCR 前面的目录页（`--toc-pages`，默认 8 页），支持中文章节号（第一章、第十一章）和 OCR 的 `第十--章` 变体；
- 印刷页码与 PDF 页码的偏移会自动检测：在目录之后找第一章正文页，用 `PDF 页 - 印刷页` 得到偏移；《数学精英》检测出的偏移是 10；
- 识别不准时可用 `books/<书名>/chapters.json` 手工校正；
- 本书仓库里已有准确的 `books/古今数学思想_第一册/chapters.json`，`auto_book.py` 会优先使用它；
- AZW3 如果有 DRM，Calibre 也无法转换，需要先获得无 DRM 的 EPUB/PDF；
- AZW3/EPUB 按顶层目录合并，避免一个 EPUB 被拆成几十个 spine 片段；
- 默认跳过版权信息、版权声明、目录、译者序、前言、序言、封面、扉页、致谢；需要保留时加 `--include-front-matter`；
- 过滤后章节重新从 1 编号，`--chapter-range` 按过滤后的章节算。
- 如果终端把中文文件名传乱，脚本会按 `ebook/` 下同后缀文件做唯一/相似匹配；也可以用 `Get-ChildItem` 取完整路径再传入。
- EPUB 没有"原书页图"，脚本会把章节文字渲染成文字页图，再走现有的书页/图示流程。
- 旁白/画面里的书名来自 `source/book.json`：PDF 由 `--book-title` 传入，EPUB 用电子书元数据标题，`auto_book.py` 会自动写入；不同书不会再念成同一本。

## 用 LLM 改写书籍口播

`auto_book.py`、`run_book.py`、`run_pipeline.py`、`03_script.py` 都支持 `--rewrite-llm`：

```powershell
# 本地 Ollama（默认）
python auto_book.py "ebook\数学精英.pdf" --chapter-range 1-2 --rewrite-llm

# 火山方舟
$env:ARK_API_KEY = "ark-..."
python auto_book.py "ebook\数学精英.pdf" --chapter-range 1-2 `
  --rewrite-llm `
  --api-model "deepseek-v4-flash-ga-260731"
```

关键参数：

| 参数 | 说明 |
| --- | --- |
| `--rewrite-llm` | 开启 LLM 改写；不传则继续抽取式 |
| `--llm-provider auto\|ollama\|volcano` | 默认 auto |
| `--api-key` / `--llm-api-key` | 火山 API Key；也可用 `ARK_API_KEY` |
| `--api-model` / `--llm-model` | 模型 ID 或 `ep-...`；也可用 `ARK_MODEL` |
| `--api-mode auto\|chat\|responses` | 火山接口模式 |
| `--api-thinking auto\|enabled\|disabled` | 默认 disabled |
| `--force-llm` | 忽略缓存，重新改写 |

行为：

- 每节原文 + 页码 → LLM 改写为 180–240 字中文口播；
- 数字、年份、算式要求原样保留，不允许自行计算；
- 结果缓存到 `work/script_llm.json`；
- LLM 失败/超时自动回退到抽取式脚本，不阻断出片；
- `04_storyboard` 会优先使用 LLM 返回的 `bullets` 做分条图。



## 用 Rexwit 生图（场景/氛围图）

`auto_book.py`、`run_book.py`、`run_pipeline.py`、`05_visuals.py` 支持 Rexwit 生图：

```powershell
$env:REXWIT_ACCESS_ID  = "你的 accessID"
$env:REXWIT_ACCESS_KEY = "你的 accessKey"
$env:REXWIT_USER       = "你的 rexwit-user"

python auto_book.py "ebook\数学精英.pdf" `
  --chapter-range 1-2 `
  --rewrite-llm `
  --visual-style mixed `
  --image-provider rexwit `
  --image-model rexwit-gpt-image-2.6-flare
```

参数：

| 参数 | 说明 |
| --- | --- |
| `--image-provider` | `none`（默认）或 `rexwit` |
| `--image-model` | 默认 `rexwit-gpt-image-2.6-flare` |
| `--visual-style` | `bullets`=分条；`image`=中间场景都生图；`mixed`=历史/场景类生图，其余分条 |
| `--image-access-id` / `--image-access-key` / `--image-user` | 也可用环境变量 |
| `--image-base` | 默认 `https://dev.rexwit.com/rexwit-gateway-api` |
| `--image-ratio` | 默认 `16:9` |
| `--image-quality` | 默认 `high` |
| `--image-force` | 已生成过也重新生图 |

行为：

- 只对 `visual.type=image` 生效；标题/小结/数学图示仍本地绘制；
- 生成图会裁成 1920×1080，并叠加章节标题、书名、页码；
- 生图失败自动回退分条图，不阻断整章；
- 视觉图已存在时默认跳过，`--image-force` 强制重生成；
- `auto_book` 发现章节已有成片会跳过整章，测试新参数要加 `--force`；
- 测试生图建议用 `--visual-style image`，确保中间场景都走生图；
- 数学/几何/公式图不要交给生图模型，继续用 PIL。

## 整本书批量

章节清单在 `books/古今数学思想_第一册/chapters.json`（印刷页范围 + PDF 偏移）。

> 这份清单来自目录页 OCR + 人工校正：印刷页 1 对应 PDF 第 6 页，偏移为 5；`auto_book.py` 会优先使用它。

先跑第 1–2 章验证：

```powershell
python run_book.py `
  --pdf "ebook\古今数学思想  （第一册）.pdf" `
  --book "古今数学思想_第一册" `
  --chapters "books\古今数学思想_第一册\chapters.json" `
  --chapter-range 1-2 `
  --voice zh-CN-YunxiNeural
```

全量 14 章：

```powershell
python run_book.py ... --chapter-range 1-14
```

每章独立目录：

```text
projects/古今数学思想_第一册/ch01_美索不达米亚的数学/
projects/古今数学思想_第一册/ch02_埃及的数学/
...
```

- 第 1 章保留定制分镜（时间线/六十进制/代数/几何）；
- 其他章节当前走通用分镜：标题 + 原书页 + 小结，后续可按章增加定制模板或接 LLM 规划；
- 第 2 章已用该脚本完整跑通（约 3.2 分钟成片）；
- 扫描版全书 OCR 约 357 页，建议分 1–3 章一段跑。

## 学术论文讲解：paper2video.py

已用 `paper/1706.03762v7.pdf`（Attention Is All You Need）跑通一版中文讲解：

```powershell
python paper2video.py `
  --pdf "paper\1706.03762v7.pdf" `
  --project "projects\paper_Attention" `
  --voice zh-CN-YunxiNeural
```

成片：

```text
projects/paper_Attention/output/Attention_Is_All_You_Need_中文精读.mp4
```

内容结构（11 个场景，约 5.7 分钟）：

1. 标题与论文信息；
2. 背景：RNN/LSTM、CNN、注意力的历史；
3. 核心观点：去掉循环与卷积；
4. 整体结构：编码器/解码器各 6 层；
5. 自注意力：Q/K/V 与缩放点积；
6. 多头注意力：8 个头；
7. 实现细节：数据、优化器、warmup、硬件；
8. 实验结果：BLEU 对比；
9. 消融分析：多头、位置编码、可视化；
10. 影响力：BERT/GPT/大模型；
11. 结论与局限。

视觉全部由脚本绘制（架构图、注意力公式、结果柱状图、消融表、时间线），**不使用论文页面截图**。

![论文架构图](docs/sample_paper_arch.png)

![论文结果图](docs/sample_paper_results.png)

### 使用火山方舟（豆包）LLM 生成讲解稿

没有 profile 时，除了本地 Ollama，也可以接火山方舟的 OpenAI 兼容接口：

```powershell
$env:ARK_API_KEY = "你的方舟 API Key"
$env:ARK_MODEL   = "模型 ID 或 ep-xxxxxxxx"   # 可选，也可以用 --llm-model

python paper2video.py `
  --pdf "paper\某篇论文.pdf" `
  --project "projects\某篇论文" `
  --llm-provider volcano `
  --llm-model "ep-xxxxxxxx" `
  --llm-base "https://ark.cn-beijing.volces.com/api/v3"
```

参数：

| 参数 | 环境变量 | 说明 |
| --- | --- | --- |
| `--llm-provider` | — | `auto`（默认）：传了 `--api-key`/`--api-model` 自动用火山；否则本地 Ollama |
| `--api-mode` | — | `auto`（默认）：先试 `chat/completions`，失败再试 `responses`；也可强制 `chat` 或 `responses` |
| `--api-thinking` | — | `disabled`（默认）：关闭深度思考，避免 reasoning 占满输出；`auto` 表示不传该字段 |

例如控制台「快捷 API 接入」里选择 **DeepSeek-V4-Flash 正式版 260731**，示例中的模型 ID 是：

```text
deepseek-v4-flash-ga-260731
```

命令：

```powershell
python paper2video.py `
  --pdf "paper\2606.19348v1.pdf" `
  --project "projects\deepseekv4" `
  --api-key "ark-xxxxxxxx" `
  --api-model "deepseek-v4-flash-ga-260731" `
  --api-mode responses
```

控制台示例用的是 `/api/v3/responses`，所以这里可以显式 `--api-mode responses`；不写时脚本会先试 chat，再自动回退到 responses。
| `--llm-api-key` / `--api-key` | `ARK_API_KEY` 或 `VOLC_ARK_API_KEY` | 方舟 API Key |
| `--llm-model` / `--api-model` | `ARK_MODEL` 或 `VOLC_ARK_MODEL` | 模型 ID 或推理接入点 `ep-...` |
| `--llm-base` / `--api-base` | `ARK_BASE_URL` | 默认 `https://ark.cn-beijing.volces.com/api/v3` |

API Key 在火山方舟控制台的 [API Key 页面](https://console.volcengine.com/ark/region:cn-beijing/apikey) 创建。

`--api-model` 不是 API Key 页面里的东西，有两个来源：

1. **推理接入点 ID（推荐）**：控制台左侧「在线推理」→「自定义推理接入点」→ 创建接入点 → 复制 `ep-...`；
2. **模型 ID**：控制台「模型广场」→ 选择模型 → 详情/API 示例里复制 `doubao-...` 形式的 Model ID。

参考：[在线推理](https://docs.volcengine.com/docs/ark/online-inference-standard?lang=zh)、[模型列表](https://docs.volcengine.com/docs/ark/model-list?lang=zh)。使用前要确认对应模型已开通/有权限。

注意：

- 如果 `papers/<文件名>/profile.json` 已存在，脚本会直接用它，不会再调用 LLM；要重新生成，先删除该文件；
- API Key 只通过环境变量或参数传入，不写入 profile，也不会提交到仓库。

### 已内置的两篇论文

| 论文 | profile | 成片 |
| --- | --- | --- |
| 1706.03762v7 Attention Is All You Need | `papers/1706.03762v7/` | `projects/paper_Attention/output/Attention_Is_All_You_Need_中文精读.mp4` |
| 2203.02155v1 InstructGPT | `papers/2203.02155v1/profile.json` | `projects/paper_InstructGPT/output/InstructGPT_中文精读.mp4` |
| 2606.19348v1 DeepSeek-V4 | `papers/2606.19348v1/profile.json` | `projects/deepseekv4/output/DeepSeek-V4_中文精读.mp4` |

InstructGPT 示例：

```powershell
python paper2video.py `
  --pdf "paper\2203.02155v1.pdf" `
  --project "projects\paper_InstructGPT"
```

![InstructGPT 三阶段](docs/sample_paper_rlhf.png)

`paper2video.py` 会按 PDF 文件名优先加载 `papers/<文件名>/profile.json`；找不到时：

1. 先按论文首页标题识别；
2. 仍找不到，用本地 Ollama（`qwen2.5-3b-local`）自动生成讲解 profile，并缓存到 `papers/<文件名>/profile.json`；
3. 本地 LLM 不可用时，加 `--no-llm` 会直接报错并提示补 profile。

DeepSeek-V4 示例：

```powershell
python paper2video.py `
  --pdf "paper\2606.19348v1.pdf" `
  --project "projects\deepseekv4"
```

![DeepSeek-V4 架构升级](docs/sample_paper_deepseekv4.png)

换成其他论文时，可以：

1. 新建 `papers/<文件名>/profile.json`，写场景、旁白、视觉类型；
2. 或后续接入 LLM，从 PDF 自动生成讲解结构。

目前**还不是任意论文全自动**：论文讲解需要保证数字、方法、结论准确，所以采用“内容 profile + 脚本绘制图示”的方式。

## 脚本说明

| 脚本 | 作用 |
| --- | --- |
| `01b_ingest_toc.py` | OCR 目录页，供标题校正 |
| `01_ingest_pdf.py` | 渲染页图 + OCR，写 `pages.json` |
| `02_outline.py` | 解析小节标题，生成 `outline.json` |
| `03_script.py` | 从正文抽取/组织逐节旁白，保留页码 |
| `04_storyboard.py` | 每节分配视觉类型、时长、画面参数 |
| `05_visuals.py` | 生成标题/时间线/六十进制/算术/代数/几何/分条要点/总结图（默认不用原书页截图） |
| `06_tts.py` | edge-tts 逐场配音 + `timing.json` |
| `07_render_scenes.py` | 视觉图 + 配音 → 场景 mp4 |
| `08_assemble.py` | 拼接、字幕、输出成片 |
| `run_pipeline.py` | 单章全流程串联 |
| `run_book.py` | 按章批量（PDF） |
| `auto_book.py` | 只给电子书路径，自动识别章节/格式 |
| `collect_outputs.py` | 把各章 output 汇总到书目录统一 output |

## 视觉策略

默认不再把原书页截图放进视频，改用：

- 标题页；
- 时间线；
- 六十进制/算术/代数/几何等示意图；
- **PPT 式分条要点**（`bullets`）：每页 2–3 条短句，配编号卡片；
- 本章小结。

`book_crop` 仅作为可选的旧视觉类型保留，默认流程不再使用。

## 当前 MVP 的边界

- **旁白是"忠实抽取"**：直接从 OCR 正文摘句，保证可回溯，但语言不够口语化；
- **OCR 噪声**：扫描版公式、页眉、页码会混入文本，需要后续 LLM 清洗；
- **视觉是模板级**：标题/时间线/进制/代数/几何/书页/总结，尚未接入 Manim 动画；
- **字幕是软字幕**：播放器需支持字幕轨；
- **无 BGM/转场**：后续再加；
- 仅验证了第 1 章，未做全书批量和版权处理。

## 下一步

1. 接入 LLM（本地 Ollama / DeepSeek API）做 OCR 清洗、口语化讲解、分镜规划；
2. 接入 Manim：位值动画、Euclid 证明、面积/体积推导；
3. 视觉类型扩展到图表、地图、人物画像（Rexwit 生图，禁止图中文字）；
4. 加 BGM、转场、片头/片尾；
5. 批量跑第 1 章 2–3 集，再扩到全书。

## 依赖

```text
pymupdf
rapidocr_onnxruntime
pillow
edge-tts
numpy
ebooklib
beautifulsoup4
```

ffmpeg 需单独安装或放到 `tools/ffmpeg_safe/ffmpeg.exe`。
