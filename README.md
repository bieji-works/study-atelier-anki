# Study Atelier – Atmosphere, Endel Focus & Review Workspace

An atmospheric, distraction-free workspace for **Anki 25.09+ / 26+**.
专为 **Anki 25.09+ / 26+** 打造的沉浸式静心学习工作区：整合光影氛围、今日专注与计划、那年今日、关注雷达、流光刻尺专注节奏、Endel 声景舱、专注音乐播放器、烟花夸夸鼓励与效率复习工具。

> **Quick Start（3 分钟上手）**
> 1. **Install**: Install from AnkiWeb (`1310147420`) or download `StudyAtelier-1.2.0.ankiaddon` from [Releases](https://github.com/bieji-works/study-atelier-anki/releases) → **Tools → Add-ons → Install from file...** → restart Anki.
> 2. **Try the Card Template (Optional & Safe)**: Open **Tools → Study Atelier → Settings… → General → Quick Actions → Import Template & Sample** to install the standalone **`Study Atelier`** note type + 1 demo card inside **`Study Atelier Demo`**. Never modifies your existing note types.
> 3. **Set Your Deck Rhythm**: Click any deck's **gear icon → Options**, scroll to **Add-ons → Flow Ruler · Focus Pace**, set your alert / reveal / auto-flag timing, and click **Save & apply to deck + subdecks** (or **Apply to all presets**).

---

## Feature Guide & How to Use（核心功能与使用详解）

### 1. Unified Home Dashboard（统一主界面：光影氛围 × 顶栏战绩 × 双栏工作区 × 增强牌组树）

![Dashboard & On This Day Atelier](docs/screenshots/dashboard_stage.jpg)

从上到下分为四个专注区块，底部搭配热力图与右下角氛围预设胶囊（如 `极简纸 / 暖墨 / 林雾 / 夜灯`）：

- **顶部悬浮导航栏**：最左侧一键收起/展开工具侧边栏，右侧保留 `Decks / Add / Browse / Stats / Sync`。
- **顶栏战绩与「那年今日」（Scholar Ribbon）**
  - **今日专注 XP 与等级**：例如 `Lv.87 · 23.6 / 30 XP` 进度条，采用防刷分机制（低于思考阈值不计 XP 且不放烟花，诚实点「重来」仍计入有效努力）。
  - **连续学习天数**：实时统计连续打卡天数（如 `第 987 天`）。
  - **那年今日（On This Day）**：用年份下拉框切换 `2024 / 2023…`，右侧自动汇总当年今日复习张数、时长、正确率及各牌组明细；下方展示历史复习摘录或 Flomo/Obsidian 个人日记，点 **`↻ 换一条`** 随机切换，点最右分屏按钮展开完整侧窗。
- **双栏核心区**
  - **左侧「今日计划」**：显示今日日期、`+` 新建定时排期、日历视图；**牌组进度**（按时长与剩余卡数跟踪，如 `_Reading 22分·剩5`、`_Language ✓ 5分`）；**定时排期与 `+ 微习惯`** 可直接点击 **`▶`** 开始专注计时。
  - **右侧「关注雷达」**：从 X 账号、X 书签与博客/RSS 源精选高价值洞见并提炼为卡片；支持 **`@账号 ↗`** 直跳原帖、**`↻ 换一条`** 零延迟切换预存卡片、**`✨ 抓取筛选`** 手动更新，底部可 **`展开思考练习 ▾`** 做主动思考。
- **增强多列牌组树**：整合自定义多列统计（`牌组 / 新卡 / 学习中 / 到期 / 搁置/暂停 / 熟卡/巩固 / 预设`），鼠标右键表头可自定义列顺序与显示项，点击齿轮直达牌组选项。
- **学习热力图与氛围切换**：底部集成复习热力图，右下角胶囊一键切换氛围视觉风格。

---

### 2. Flow Ruler · Focus Pace in Deck Options（牌组齿轮 → 选项：流光刻尺 · 专注节奏）

直接嵌入 Anki 26 新版 **牌组齿轮 → 选项 → Add-ons** 下方，**无需按住 Shift 打开旧界面**：

1. **轻柔提示音 + 琥珀脉冲（秒）**（如 `15`）：正面计时达到设定秒数时，发出温润的 `C5–E5` 双音轻铃并轻脉冲一次（纯 Web Audio 合成，**不打断 Anki 原生单词/句子发音**）。
2. **正面自动翻面（秒）**（如 `0`）：设 `0` 关闭，设正整数则在到达时自动翻开背面。
3. **自动动作（秒）+ 执行动作**：
   - 支持 **重来 (Again) / 良好 (Good) / 搁置 (Bury)**；
   - **动态读取你在 Anki 中自定义的 7 个旗标名称**（如 `旗标 · 🀚优化`）；
   - 支持 **`自定义标签…`**（空格或逗号分隔多个标签，如 `需优化 待拆卡`）。
4. **两个关键勾选框（实现「提醒 → 自动打旗标/标签 → 同时翻面」闭环）**：
   - **`在正面直接计时触发（不等待翻面）`**：适合“想超过 30s 还没翻面就自动标记需优化”的场景。
   - **`触发标旗/标签时同时自动显示答案`**：配合上一项，例如设 `提示音 = 15s`、`自动动作 = 30s`、`执行动作 = 旗标 · 🀚优化` 并同时勾选两项，即可在 **15s 轻响提醒 → 30s 自动打旗标并翻开答案**（且先写入旗标/标签，80ms 后再翻面，确保状态即时更新）。
5. **跨预设一键保存**：
   - **`保存并应用到当前及子牌组`**：解决父牌组与其子牌组绑定不同预设（如 `Notes/0.90`、`Notes/0.85`、`Notes/0.70`）时逐个改的麻烦。
   - **`应用到全部预设`**：一次同步所有牌组预设（只更新流光刻尺的 7 个节奏字段，绝不触碰 FSRS 参数、间隔或每日上限）。
   - 设为 `0` 表示关闭；若既未设提示音也未设自动翻面，正面默认在 `45s` 提醒「超时 · 建议拆卡」并轻响一次。

---

### 3. Endel Focus Pod（Endel 专注声景舱）

打开侧边栏或点击「今日计划」排期旁的 **`▶`** 即可唤出悬浮专注舱：

- **呼吸计时环**：点击圆环暂停/继续，提供 **`暂停 / 重置 / 跳过`** 三个主控按钮，以及 **`15m / 25m / 45m / 60m`** 一键切换。
- **内置零依赖 Web Audio 声景（Soundscape）**：提供 **`专注 / 记忆 / 深潜 / 舒缓`** 四档实时合成环境音，勾选 **`随番茄自动启停`** 后随计时自动淡入淡出，并配独立音量滑块。
- **Endel 桌面客户端联动（macOS 可选）**：支持 **`自动联动`** 与一键 **`打开 Endel`**（Windows/Linux 自动隐藏无关选项）。

---

### 4. Focus Music Player（专注音乐播放器）

- **双源切换**：顶部切换 **`本地`** 或 **`SoundCloud`**。
- **三种唱片机皮肤**：自由切换 **`Cassette`（磁带机）/ `Vinyl`（黑胶）/ `Cover`（封面）**，带播放进度条、上一首/播放/下一首与音量调节。
- **分类曲目与启动续播**：提供 Alpha Waves / Beta Waves / Library / Jazz / Rain / Cozy 六组场景入口；开启底部 **`启动时继续播放`** 后打开 Anki 自动恢复专注氛围。
  - *合规说明：公开版出于版权原因不内置 MP3 音频文件，请自行添加本地音频或使用 Endel 声景舱 / SoundCloud。*

---

### 5. Settings: AI Mind Studio & Follow Radar（设置：AI 思维工坊与关注雷达）

打开 **Tools → Study Atelier → 设置…** 配置：

- **AI 引擎与密钥**：支持本地 Ollama（免密）或云端模型 API；云端密钥以 **`0600` 权限仅保存于本地**，随时可点 **`清除密钥`**。
- **思维工坊 / 任务小组件**：开关首页卡片并在 **`AI 时代思维卡片`** 与 **`待办清单`** 之间切换；`思维训练主题` 支持切到 **`关注雷达 · X / RSS 精选`**。
- **联动个人笔记与牌组主题**：开启后优先结合近 14 天的 Flomo 闪念/日记（过滤账单类内容）、Obsidian 日记、日常聚焦与正在学习的 Anki 牌组出题。
- **关注雷达数据引擎**：默认 **`自动（X 直连 / 智能 RSS / Gemini 轮换）`**，也可切换 xAI Grok 原生搜索。
- **内置 X 账号登录**：点击 **`登录 X`** 在内置浏览器完成一次登录，凭据以 `0600` 权限仅存本地并带限流熔断保护；可勾选 **`同时精选我的 X 书签 (Bookmarks)`**。
- **关注名单与开放信源**：逗号分隔 `@账号` 或人物名；下方文本框每行一条博客/Substack 主页（自动嗅探 RSS）、Bluesky、V2EX/HN/GitHub 地址。
- **快捷操作（设置 → 通用 → Quick Actions）**：集中收纳 **`配置学习计划…`** 与 **`导入模板与示例卡`**，保持 `Tools → Study Atelier` 菜单清爽。

---

### 6. Review Desk: Flow Ruler, Dewdrop Tags & HUD（复习界面：流光刻尺 · 水珠标签 · XP 胶囊）

- **顶部渐隐水珠标签**：前两级标签（如 `A1Book::如何阅读一本书`）清晰保留以明确学科/书名，第 3 级起自动溶入背景防泄题；**鼠标滑过时呈水珠聚光效果渐显完整路径**。
- **右上角 `XP` 胶囊**：实时显示今日专注进度（如 `23.6 / 30 XP`）；点击展开今日/本周配额详情或切换极简模式。**打上 Anki 旗标时，XP 胶囊、浮动 `+XP` 提示与详情弹窗会自动平滑左移避让，零重叠。**
- **中央「流光刻尺」计时分割线**：
  - 正面显示 `Recall / Deep / Overdue · Split?`（中文版 `回忆 / 深思 / 超时 · 建议拆卡`），背面显示 `Fast / Check / Read`（中文版 `快翻 / 核对 / 精读`），简洁克制不塞多余文字。
  - **三种防误计自动暂停**：切换窗口或离开屏幕（**`离屏暂停`**）、在输入框/内联字段编辑（**`编辑暂停`**）、打开 Browse/Edit 等弹窗。
  - **手势操作**：点击计时框或按 **`P` 键**暂停并取消本张卡的自动翻面/自动标旗（再按恢复秒表但不重启自动动作）；**双击**计时框重置计时。
- **配套卡片排版（通过「导入模板与示例卡」按需启用）**：暖纸底色 + 鼠尾草绿点缀、三级字号（问 `1.06em` > 答 `1.02em` > 引 `0.88em`）、超长引用自动雾化折叠（点击展开全文）、音频播放按钮紧贴句末、图片靠左缩略并在悬停时视口内平滑放大。
  - *字体说明：公开版使用跨平台系统衬线/人文无衬线字体栈，不打包任何商业版权字体文件；如需个人字体，可在 `Tools → Note Types → Study Atelier → Styling` 中自行添加 `@font-face`。*

---

### 7. Fireworks & Praise Controls（复习界面右下角：烟花与鼓励面板）

![Reviewer Fireworks](docs/screenshots/reviewer_fireworks.jpg)

复习界面右下角常驻 **`✦ 鼓励`** 浮标，点击展开紧凑控制面板：

- **烟花与鼓励**：一键总开关（`已开启 / 已关闭`），白天为矿物颜料质感，夜间为微光星尘效果。
- **鼓励文字**：可单独切换 `显示 / 隐藏`（方便只想听夸夸语音、不想分散注意力的场景）。
- **选择夸夸语音 / 音效**：五档即时切换 —— **`中文夸夸` / `英文夸夸` / `风铃` / `烟花` / `静音`**（也支持放入自定义语音文件 `SynapsePro_Data/custom_praise_voices/{zh,en}/`）。
- **触发时机**：选择 **`好/简单放烟花`** 或 **`每次都放烟花`**。
- **音量滑块（`0–100%`）** 与 **`✦ 试听鼓励 · 放烟花`** 一键预览效果。

---

## Installation & Compatibility
- **Requirements**: Anki **25.09+ / 26.09+** (PyQt6).
- **AnkiWeb / File install**: Install from AnkiWeb (`1310147420`) or download `StudyAtelier-1.2.0.ankiaddon` from the [Releases](https://github.com/bieji-works/study-atelier-anki/releases) page, then open Anki → **Tools → Add-ons → Install from file…** and restart Anki.
- **macOS Audio Bass Pulse (Optional)**: If Xcode Command Line Tools (`xcode-select --install`) are available, `mygo_bass_tap.swift` compiles automatically on first launch to `~/Library/Caches/StudyAtelier/mygo_bass_tap`; otherwise ambient shader breathing continues cleanly.

## What's New in v1.2.0
- Added **Flow Ruler · Focus Pace** right inside Anki 26's native **Deck Options** (`options.auxData()` fix, dynamic custom flag names, custom text tags, `subdecks` / `all presets` one-click apply, gentle Web Audio reminder chime, and simultaneous auto-flag/tag + auto-reveal).
- Added opt-in **Import Template & Sample** under **Settings → General → Quick Actions**: installs the standalone `Study Atelier` note template (warm paper, sage green, full-width Flow Ruler, 2-level dewdrop tag reveal, misty long-ref fold, inline audio, left-aligned hover-zoom images, legal system serif font stack) plus 1 demo card without touching existing note types.
- Fixed top-right Anki Flag icon (`#_flag`) overlapping the reviewer gamification HUD via dynamic `MutationObserver` offset.
- Consolidated `Configure Study Plan…` into **Settings → General → Quick Actions** and kept `Tools → Study Atelier` clean.
- Added AI Mind Studio, Radar Sources (X / RSS / Bluesky / V2EX / HN / GitHub), Study Plan AI, and Math Academy-inspired reviewer XP modules.

## What's New in v1.1.0
- Added **On This Day (那年今日)** unified editorial card with Flomo cloud sync, Obsidian daily diary, random authentic note shuffle & right-edge hover full-text popover, and ChatGPT cross-year summary bridge.
- Renamed user-facing branding from `MyGo` to **Atmosphere (`光影氛围`)**.
- Unified `920px` card & deck tree alignment and typography scale across the dashboard, plus wider `480px` docked side window.
- Symmetrized Reviewer praise & fireworks popover layout and updated interval tooltips to `≥ 21`.

## Acknowledgements & Upstream Add-ons（致谢与参考改造的插件）

Study Atelier stands on the shoulders of generous open-source Anki developers. Warm thanks to all of the following authors and projects:

| Add-on / Project | Author(s) | Role in Study Atelier | Original Links |
| --- | --- | --- | --- |
| **Synapse / SynapsePro** | MobesaMedia | Original workspace architecture & MIT-licensed source foundation（工作台整体基础架构、学习计划、侧边栏、番茄钟与仪表盘原型） | [GitHub](https://github.com/mobesamedia/SynapsePro) |
| **Enhance main window** | Arthur Milchior | Customizable multi-column deck tree stats, preset column & deck highlights（主界面多列牌组统计、预设列与高亮，`enhanced_deck_tree.py`） | [AnkiWeb `877182321`](https://ankiweb.net/shared/info/877182321) · [GitHub](https://github.com/Arthur-Milchior/anki-enhance-main-window) |
| **Clickable Tags** | Abdolmahdi Saravi, Joseph Lorimer, AnKingMed (v2.0 port) | Click / double-click `{{clickable:Tags}}` to filter cards in Browser（复习页点击/双击标签筛选卡片，`review_power_tools.py`） | [AnkiWeb `1739176371`](https://ankiweb.net/shared/info/1739176371) · [GitHub](https://github.com/jdlorimer/anki-misc) |
| **Quick Colour Changing** | Ankitects Pty Ltd & contributors | Editor keyboard shortcuts for fast font colour formatting（编辑器快捷键快速改字色，`review_power_tools.py`） | [AnkiWeb `2491935955`](https://ankiweb.net/shared/info/2491935955) |
| **Quick Tagging** | Cayenne Boyer & Arthur Milchior | Instant reviewer tagging, bury & suspend hotkeys（复习页快捷键快速打标签/搁置/暂停，`review_power_tools.py`） | [AnkiWeb `304770511`](https://ankiweb.net/shared/info/304770511) · [GitHub](https://github.com/Arthur-Milchior/Quick_Tagging) |
| **Edit Field During Review** | Nickolay Nonard (`kelciour`) & BlueGreenMagick (Cloze fork) | Right-click inline `{{edit:Field}}` editing during review（复习页内联直接编辑字段，`review_power_tools.py`） | [AnkiWeb `1020366288`](https://ankiweb.net/shared/info/1020366288) · [Cloze Fork `385888438`](https://ankiweb.net/shared/info/385888438) · [GitHub](https://github.com/kelciour/edit-field-during-review) |
| **Speed Focus Mode** | Glutanimate | Deck-level alert / auto-reveal / auto-action & pause rhythm adapted into **Flow Ruler · Focus Pace**（按牌组节奏提醒、自动翻面、自动动作与暂停思路，改造融入「流光刻尺」） | [AnkiWeb `1046608507`](https://ankiweb.net/shared/info/1046608507) · [GitHub](https://github.com/glutanimate/speed-focus-mode) |

Additional open-source libraries & assets: **PDF.js 3.11.174** ([GitHub](https://github.com/mozilla/pdf.js/tree/v3.11.174)), **wordcloud2.js** ([GitHub](https://github.com/timdream/wordcloud2.js)), **Piper Voices** ([Hugging Face](https://huggingface.co/rhasspy/piper-voices)), and **Lucide Icons** ([GitHub](https://github.com/lucide-icons/lucide)).

## Open-Source License
- Distributed as a combined work under **GNU AGPLv3** (`LICENSE`).
- Full third-party copyright notices & open-source asset licenses are listed in `THIRD_PARTY_NOTICES.md`.
- Note: System audio bass capture (`mygo_audio_bass.py`) and `Endel.app` playback sync (`endel_bridge.py`) are optional macOS-only enhancements and automatically disable/hide on Windows and Linux.
