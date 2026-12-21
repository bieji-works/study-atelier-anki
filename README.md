# Study Atelier – Atmosphere, Endel Focus & Review Workspace

**English** | [中文说明](#中文详细说明)

An atmospheric, distraction-free workspace for **Anki 25.09+ / 26+**. Study Atelier brings together visual calm (warm paper & night sky shaders), unified daily planning, *On This Day* reflection, *Follow Radar* insight curation, *Flow Ruler* deck pacing, an *Endel Focus Pod*, a *Focus Music Player*, gentle *Fireworks & Praise* encouragement, and battle-tested review power tools in one cohesive add-on.

> **Quick Start (3 Minutes)**
> 1. **Install**: Get it from AnkiWeb (`1310147420`) or download `StudyAtelier-1.2.2.ankiaddon` from [Releases](https://github.com/bieji-works/study-atelier-anki/releases) → **Tools → Add-ons → Install from file…** → restart Anki.
> 2. **Try the Optional Card Template**: Go to **Tools → Study Atelier → Settings… → General → Quick Actions → Import Template & Sample**. This adds the standalone **`Study Atelier`** note type + 1 demo card in **`Study Atelier Demo`** without modifying any of your existing note types.
> 3. **Set Your Deck Rhythm**: Click any deck's **gear icon → Options**, scroll to **Add-ons → Flow Ruler · Focus Pace**, tune your alert / reveal / auto-flag timings, and click **Save & apply to deck + subdecks** (or **Apply to all presets**).

---

## English Guide — Core Features & How to Use

### 1. Unified Home Dashboard (Atmosphere · Ribbon · Plan & Radar · Deck Tree · Heatmap)

![Unified Home Dashboard](docs/screenshots/01_home_dashboard.jpg)

- **Floating Top Navigation**: Leftmost button toggles the tool sidebar; keeps `Decks / Add / Browse / Stats / Sync` centered cleanly.
- **Scholar Ribbon & On This Day**
  - **Daily Focus XP & Level**: Tracks focused effort (e.g., `Lv.87 · 23.6 / 30 XP`) with anti-gaming protection (rushed clicks under the think threshold earn `0 XP` and block fireworks; honest *Again* still counts as real effort).
  - **Study Streak**: Live consecutive-day counter.
  - **On This Day**: Switch past years (`2024 / 2023…`) to view review count, duration, accuracy, per-deck breakdown, and past review notes or Flomo/Obsidian diary entries. Click **`Shuffle`** (`↻`) for another entry or the right split-view button to open the side window. Can be toggled completely on/off in **Settings → Dashboard → Enable On This Day (Time Capsule)**.
- **Two-Column Workspace**
  - **Left — Today's Plan**: Date pill, `+` button to add timed blocks, calendar toggle, **Deck Rhythm** progress bars (minutes & remaining cards), **Timed Schedule** and **`+ Habit`** rows with one-click **`▶`** launch.
  - **Right — Follow Radar**: Curates high-signal insights from followed X accounts, X bookmarks, blogs/Substack RSS, Bluesky, V2EX/HN/GitHub. Click **`@handle ↗`** to jump to the original post, **`Shuffle`** to flip instantly through pre-cached cards, **`Fetch & Curate`** to refresh, or expand **`Thinking Exercise ▾`**.
- **Enhanced Multi-Column Deck Tree**: Shows `Deck / New / Learning / Due / Buried/Suspended / Mature/Consolidated / Preset`. Right-click column headers to reorder or toggle columns; click the gear icon to open Deck Options.
- **Review Heatmap & Atmosphere Pill**: Integrated heatmap beneath the deck list, plus a bottom-right pill to switch Atmosphere presets (`Minimal Paper / Warm Ink / Greenwood Mist / Night Lamp`).

### 2. Deck Options: Flow Ruler · Focus Pace

> **Important:** To use **Flow Ruler** (visual divider, timer, soft chime, auto-flag/tag & auto-reveal), you must first import the companion template via **Tools → Study Atelier → Settings… → General → Quick Actions → Import Template & Sample** (public edition imports the standalone `Study Atelier` note type — equivalent to the personal `bieji` template — plus 1 demo card; never alters existing note types).

![Settings Quick Actions — Import / Refresh Note Card Appearance](docs/screenshots/08_settings_quick_actions_template.png)

Embedded directly inside Anki 26's native **Deck Gear → Options → Add-ons** panel (**no Shift-click to legacy options needed**):

![Deck Options — Flow Ruler Focus Pace](docs/screenshots/02_deck_options_flow_ruler.png)

1. **Gentle alert chime (sec)** (e.g., `15`): Plays a soft Web Audio `C5–E5` chime and subtle amber pulse once on the question side without interrupting Anki's native card audio.
2. **Auto-reveal answer (sec)** (e.g., `0`): `0` disables; positive values reveal the answer automatically at the set second.
3. **Auto action (sec) + Action**: Supports **Again / Good / Bury**, all **7 custom Anki flag names loaded dynamically from your profile**, and **Custom tag(s)** (space/comma separated).
4. **Two Key Checkboxes**:
   - **Trigger on question side (without waiting to flip)** — e.g., auto-flag a card at `30s` if you haven't flipped yet.
   - **Also reveal answer when auto-flag/tag fires** — e.g., set `Alert = 15s`, `Auto action = 30s`, `Flag · Optimize`, and tick both boxes to get: **soft chime at 15s → auto-flag & flip answer at 30s** (flag/tag writes first, then flips `80ms` later).
5. **One-Click Cross-Preset Sync**:
   - **Save & apply to deck + subdecks** (solves parent/child decks using different presets such as `Notes/0.90`, `Notes/0.85`, `Notes/0.70`).
   - **Apply to all presets** (updates only Flow Ruler's pacing keys — never touches FSRS, intervals, or daily limits).
   - When both Alert and Auto-reveal are `0`, the front side defaults to a gentle `Overdue · Split?` cue and soft chime at `45s`.

### 3. Endel Focus Pod

![Endel Focus Pod](docs/screenshots/03_endel_focus_pod.jpg)

Open from the sidebar or click **`▶`** on a timed plan item:

- **Breathing Timer Ring**: Click the ring to pause/resume; **`Pause / Reset / Skip`** buttons and **`15m / 25m / 45m / 60m`** presets.
- **Zero-Dependency Web Audio Soundscapes**: **`Focus / Study / Deep / Relax`**, independent volume slider, and **`Auto-start/stop with Pomodoro`**.
- **Optional macOS `Endel.app` Bridge**: **`Auto-sync`** and **`Open Endel`** (automatically hidden on Windows/Linux).

### 4. Focus Music Player

![Focus Music Player](docs/screenshots/04_focus_music_player.jpg)

- **Dual Modes**: **`Local`** and **`SoundCloud`**.
- **Three Player Skins**: **`Cassette`**, **`Vinyl`**, and **`Cover`**, with progress scrubber, prev/play/next, and volume slider.
- **Category Cards & Resume on Launch**: `Alpha Waves / Beta Waves / Library / Jazz / Rain / Cozy` slots plus **`Resume on startup`** toggle.
  - *Note: No copyrighted MP3 files are bundled in the public release — add your own local tracks or use SoundCloud / Endel Web Audio soundscapes.*

### 5. Settings: AI Mind Studio & Follow Radar

![Settings — AI Mind Studio & Follow Radar](docs/screenshots/05_settings_ai_radar.jpg)

Open **Tools → Study Atelier → Settings…**:

- **AI Engine & API Keys**: Local Ollama needs no key; cloud API keys are stored locally with **`0600`** permissions and can be cleared in one click.
- **Mind Studio / Tasks Widget**: Toggle the home card, switch between **AI Thinking Cards** and **To-Do List**, or select **`Follow Radar · X / RSS Curated`** as the training theme.
- **Personal Context Grounding**: Optionally ground prompts in your recent 14 days of Flomo memos/diaries (bills filtered), Obsidian daily notes, daily focus, and active Anki decks.
- **Follow Radar Data Engine**: Default **`Auto (X Direct / Smart RSS / Gemini rotation)`**, plus optional xAI Grok native `x_search`.
- **Built-in X Sign-in**: Sign in once via the built-in browser; credentials save locally (`0600`) with rate-limit circuit breaker protection. Optional **`Also curate my X Bookmarks`**.
- **Following List & Open Feeds**: Comma-separated `@handles`; newline-separated blog/Substack URLs (auto-discovers RSS), Bluesky, V2EX/HN/GitHub URLs.
- **Quick Actions (`Settings → General`)**: Houses **`Configure Study Plan…`** and **`Import Template & Sample`**, keeping the `Tools → Study Atelier` menu uncluttered.

### 6. Review Desk: Flow Ruler, Dewdrop Tags & HUD

![Review Desk — Flow Ruler & Dewdrop Tags](docs/screenshots/06_reviewer_flow_ruler.jpg)

- **2-Level Dewdrop Tag Bar**: First two levels (book/subject) stay legible while deeper spoiler levels dissolve into the background — glide your cursor over the bar to peek through a radial spotlight.
- **Top-Right XP Pill**: Displays live daily XP; click for Today/Weekly quota details or Compact mode. **Automatically shifts left whenever an Anki flag is visible (zero overlap).**
- **Center Flow Ruler Divider**: Clean phase wording (`Recall / Deep / Overdue · Split?` on Front; `Fast / Check / Read` on Back). Auto-pauses when switching away/blurring (**`Away`**), editing/typing in any field (**`Typing`**), or opening dialogs. Click the pill or press **`P`** to pause and cancel the active countdown on that card; **double-click** to reset.
- **Optional `Study Atelier` Template Styling**: Warm paper + sage green, 3-tier hierarchy (Q `1.06em` > A `1.02em` > Ref `0.88em`), misty auto-fold for long references, inline `▶` audio buttons beside text, and left-aligned compact thumbnails with viewport-capped hover zoom.
  - *Font note: Uses legal cross-platform system serif/sans fallbacks (no bundled commercial `.ttf` font). You may add your own `@font-face` in `Tools → Note Types → Study Atelier → Styling`.*

### 7. Fireworks & Praise Controls (Bottom-Right `✦ Praise` Button)

![Reviewer Fireworks & Praise Controls](docs/screenshots/07_reviewer_fireworks_praise.jpg)

Click the bottom-right **`✦ Praise`** pill during review to open the compact control popover:

- **Fireworks & Praise**: Master on/off toggle (mineral pigments in Day mode; luminous bursts in Night mode).
- **Praise Text**: Toggle text independently for audio-only encouragement.
- **Voice / Sound Selector**: **`Chinese Praise` / `English Praise` / `Chime` / `Firework` / `Mute`** (also supports custom voices in `SynapsePro_Data/custom_praise_voices/{zh,en}/`).
- **Trigger Mode**: **`Good/Easy`** or **`Every review`**.
- **Volume Slider (`0–100%`)** and **`Test Praise & Fireworks`** preview button.

---

<a id="中文详细说明"></a>
## 中文详细说明 — 核心功能与使用详解

> **3 分钟快速上手**
> 1. **安装插件**：从 AnkiWeb（`1310147420`）安装，或到 [Releases](https://github.com/bieji-works/study-atelier-anki/releases) 下载 `StudyAtelier-1.2.2.ankiaddon` → Anki 顶部 **工具 → 插件 → 从文件安装…** → 重启 Anki。
> 2. **导入配套模板（可选，零侵入）**：打开 **工具 → Study Atelier → 设置… → 通用 → 快捷操作 → 导入模板与示例卡**，自动创建独立模板 **`Study Atelier`** 并在 **`Study Atelier Demo`** 牌组生成 1 张演示卡，绝不修改你现有的任何模板。
> 3. **配置牌组节奏**：点击任意牌组右侧**齿轮 → 选项**，滑到最下方 **Add-ons → 流光刻尺 · 专注节奏**，设好提示音 / 自动翻面 / 自动旗标或标签秒数，点 **`保存并应用到当前及子牌组`**（或 **`应用到全部预设`**）。

### 1. 统一主界面仪表盘（光影氛围 × 顶栏战绩 × 今日计划/关注雷达 × 增强牌组树 × 热力图）

![统一主界面仪表盘](docs/screenshots/01_home_dashboard.jpg)

- **顶部悬浮导航栏**：最左按钮收起/展开侧边栏，保留 `Decks / Add / Browse / Stats / Sync`。
- **顶栏战绩与「那年今日」**：
  - **今日专注 XP 与等级**：如 `Lv.87 · 23.6 / 30 XP` 进度条，内置防刷分机制（低于思考阈值不计 XP 且不触发烟花，诚实按「重来」仍计入有效努力）。
  - **连续学习天数**：实时统计打卡连胜天数。
  - **那年今日**：通过年份下拉框切换 `2024 / 2023…`，汇总当年今日复习张数、时长、正确率与各牌组明细；下方展示历史卡片摘录或 Flomo/Obsidian 日记，点 **`↻ 换一条`** 切换，点最右按钮展开侧边分屏；可在 **设置 → 仪表盘 → 显示「那年今日 · 跨软件时光胶囊」** 中一键开启或完全隐藏。
- **双栏核心工作区**：
  - **左侧「今日计划」**：日期胶囊、`+` 新建定时排期、日历视图；**牌组进度**（按时长和剩余卡数展示）；**定时排期与 `+ 微习惯`** 点 **`▶`** 直接开练。
  - **右侧「关注雷达」**：精选 X 关注账号、X 书签、博客/Substack RSS、Bluesky、V2EX/HN/GitHub 洞见；支持 **`@账号 ↗`** 直跳原帖、**`↻ 换一条`** 零延迟切卡、**`✨ 抓取筛选`** 手动拉新、底部 **`展开思考练习 ▾`**。
- **增强多列牌组树**：显示 `牌组 / 新卡 / 学习中 / 到期 / 搁置/暂停 / 熟卡/巩固 / 预设`，右键表头可增减与重排列，点齿轮直达选项。
- **底部热力图与氛围切换**：集成学习热力图，右下角胶囊一键切换 `极简纸 / 暖墨 / 林雾 / 夜灯`。

### 2. 牌组齿轮 → 选项：流光刻尺 · 专注节奏

> **重要提示：** 若要使用「流光刻尺」功能（分割线计时、轻柔提示音、自动翻面/打旗标/标签、水珠标签与长引用雾化折叠），请先在 **工具 → Study Atelier → 设置 → 常规 → 快捷操作** 中点击 **`导入模板与示例卡`**（公开版对应个人版的 `bieji` 模板，导入为独立的 `Study Atelier` 模板 + 1 张演示卡；不会改动你原有的任何模板）。

![设置 — 快捷操作（导入/刷新流光刻尺模板）](docs/screenshots/08_settings_quick_actions_template.png)

直接嵌入 Anki 26 原生 **牌组选项 → Add-ons** 区，**不用按住 Shift 打开旧界面**：

![牌组选项 — 流光刻尺 · 专注节奏](docs/screenshots/02_deck_options_flow_ruler.png)

1. **轻柔提示音 + 琥珀脉冲（秒）**（如 `15`）：正面到达该秒数轻响 `C5–E5` 双音并脉冲一次（纯 Web Audio 合成，**不打断 Anki 原生发音**）。
2. **正面自动翻面（秒）**（如 `0`）：设 `0` 关闭。
3. **自动动作（秒）+ 执行动作**：支持 **重来 / 良好 / 搁置**、**动态读取你在 Anki 里自定义的 7 个旗标名称**（如 `旗标 · 🀚优化`）、以及 **`自定义标签…`**（空格或逗号分隔多标签）。
4. **两个关键勾选框**：
   - **`在正面直接计时触发（不等待翻面）`**
   - **`触发标旗/标签时同时自动显示答案`**（例：设 `提示音 = 15s`、`自动动作 = 30s`、`旗标 · 🀚优化` 并勾选两项，实现 **15s 轻响 → 30s 自动标旗并翻面**；先标旗/打标签，80ms 后再翻面）。
5. **跨预设一键保存**：**`保存并应用到当前及子牌组`**（一次同步父子牌组绑定的不同预设如 `Notes/0.90 / 0.85 / 0.70`）与 **`应用到全部预设`**（只写节奏字段，不动 FSRS 参数、间隔和上限）。

### 3. Endel 专注声景舱

![Endel 专注声景舱](docs/screenshots/03_endel_focus_pod.jpg)

- 呼吸计时圆环（点击暂停/继续）、`暂停 / 重置 / 跳过` 与 **`15m / 25m / 45m / 60m`** 快捷档位。
- 零依赖 Web Audio 四档声景：**`专注 / 记忆 / 深潜 / 舒缓`**，支持 **`随番茄自动启停`** 与音量滑块。
- macOS 可选联动 **Endel 桌面客户端**（`自动联动` / `打开 Endel`；Windows/Linux 自动隐藏）。

### 4. 专注音乐播放器

![专注音乐播放器](docs/screenshots/04_focus_music_player.jpg)

- 顶部切换 **`本地`** / **`SoundCloud`**。
- 三种播放皮肤：**`Cassette`（磁带机）/ `Vinyl`（黑胶）/ `Cover`（封面）**，带进度条、切歌、音量滑块及 **`启动时继续播放`**。
- *合规说明：公开版出于版权原因不内置 MP3 文件，请自行添加本地音频或使用 SoundCloud / Endel 声景舱。*

### 5. 设置：AI 思维工坊与关注雷达

![设置 — AI 思维工坊与关注雷达](docs/screenshots/05_settings_ai_radar.jpg)

- **API 密钥**：本地 Ollama 免密；云端密钥以 **`0600`** 权限仅存本地，支持一键清除。
- **思维工坊 / 任务小组件**：在 `AI 时代思维卡片` 与 `待办清单` 间切换；训练主题可选 **`关注雷达 · X / RSS 精选`**。
- **联动个人笔记与牌组主题**：结合近 14 天 Flomo（过滤账单）、Obsidian 日记、日常聚焦与在学牌组出题。
- **关注雷达引擎与内置 X 登录**：默认 **`自动（X 直连 / 智能 RSS / Gemini 轮换）`**；内置浏览器登录一次 X（`0600` 本地凭据 + 限流熔断），可选 **`同时精选我的 X 书签`**。
- **关注名单与智能信源**：逗号分隔 `@账号`，每行一条博客/Substack 主页（自动嗅探 RSS）、Bluesky、V2EX/HN/GitHub 地址。
- **快捷操作（设置 → 通用）**：收纳 **`配置学习计划…`** 与 **`导入模板与示例卡`**。

### 6. 复习界面：流光刻尺 · 水珠标签 · XP 胶囊

![复习界面 — 流光刻尺与水珠标签](docs/screenshots/06_reviewer_flow_ruler.jpg)

- **渐隐水珠标签**：前两级（书名/学科）清晰显示，第 3 级起溶入背景防泄题，鼠标滑过水珠聚光显形。
- **右上角 `XP` 胶囊**：点击看今日/本周配额或切极简模式；**卡片有旗标时自动左移避让，零重叠。**
- **中央「流光刻尺」**：简洁状态文案（`回忆 / 深思 / 超时 · 建议拆卡`；背面 `快翻 / 核对 / 精读`）。支持 **离屏暂停 / 编辑暂停 / 打开弹窗暂停**；点击计时框或按 **`P` 键**暂停并取消本卡自动动作，双击重置。
- **配套模板**：暖纸 + 鼠尾草绿、三级字号（问 `1.06em` > 答 `1.02em` > 引 `0.88em`）、长引用雾化折叠、内联音标、靠左缩略图悬停放大（公开版使用合法系统衬线字体栈，不打包商业字体）。

### 7. 烟花与鼓励悬浮面板（右下角 `✦ 鼓励`）

![烟花与鼓励悬浮面板](docs/screenshots/07_reviewer_fireworks_praise.jpg)

- 总开关（`已开启 / 已关闭`）、鼓励文字独立开关（`显示 / 隐藏`）。
- 语音/音效：**`中文夸夸` / `英文夸夸` / `风铃` / `烟花` / `静音`**（支持自定义语音目录 `SynapsePro_Data/custom_praise_voices/{zh,en}/`）。
- 触发时机：**`好/简单放烟花`** / **`每次都放烟花`**，带音量滑块与 **`✦ 试听鼓励 · 放烟花`** 预览。

---

## Installation & Compatibility（安装与兼容）
- **Requirements / 环境要求**: Anki **25.09+ / 26.09+** (PyQt6).
- **Download / 安装方式**: AnkiWeb (`1310147420`) or [`StudyAtelier-1.2.2.ankiaddon`](https://github.com/bieji-works/study-atelier-anki/releases/tag/v1.2.2).
- **macOS Audio Bass Pulse (Optional)**: Automatically compiles `mygo_bass_tap.swift` when Xcode Command Line Tools are available; gracefully skipped on Windows/Linux.

## What's New in v1.2.2
- Integrated a lightweight, zero-dependency **Native Review Heatmap** (`review_heatmap.py`) that automatically adapts to your Atmosphere mood and Day/Night mode, with a dedicated **Review Heatmap** settings card under **Settings → Dashboard** (on/off toggle, Rolling 12m vs Current Year default view, Show Future Due Days, and Color Palette).
- Integrated **Export Notes (HTML / PDF)** (`export_notes.py`) supporting By Deck, By Tag (with parent tag expansion and natural sorting), By Date, and By Schedules — accessible via **Tools → Export Notes…**, **Browse → Notes → Export Notes…**, and **Settings → General → Quick Actions**.
- Fixed word & sentence inline audio buttons (`.audio-button`) disappearing when `{{edit:...}}` appended `<script>` tags, and placed word audio inline beside the front field `A` and sentence audio beside `C`.

## What's New in v1.2.1
- Clicking **Tools → Study Atelier** now opens **Settings** directly instead of expanding a single-item submenu (submenu is kept only when Developer Console is unlocked).
- Removed the redundant **Toggle Gamification Sidebar** menu entry (the sidebar launcher button remains unchanged).
- Retired the legacy **Minimalist Dashboard** toggle and automatically migrated old configs back to the redesigned dashboard.
- Cleaned up remaining **Daily Fact / 每日知识** UI strings in favor of **Mind Studio / 思维工坊**.
- Added an **Enable On This Day (Time Capsule)** toggle under **Settings → Dashboard** to show or completely hide the On This Day band while keeping AI Mind Studio independent (clean balanced 2-column Scholar Ribbon when hidden).

## What's New in v1.2.0
- Added **Flow Ruler · Focus Pace** inside Anki 26 Deck Options (`options.auxData()` fix, dynamic custom flag names, custom tags, `subdecks` / `all presets` one-click apply, gentle Web Audio reminder chime, and simultaneous auto-flag/tag + auto-reveal).
- Added opt-in **Import Template & Sample** under **Settings → General → Quick Actions** (`Study Atelier` note type + 1 demo card; legal system serif font stack, never alters existing note types).
- Fixed top-right Anki Flag icon (`#_flag`) overlapping the reviewer gamification HUD via dynamic `MutationObserver` offset.
- Consolidated `Configure Study Plan…` into **Settings → General → Quick Actions**.
- Added AI Mind Studio, Radar Sources, Study Plan AI, and Math Academy-inspired reviewer XP modules.

## Acknowledgements & Upstream Add-ons（致谢与参考改造的插件）

Study Atelier stands on the shoulders of generous open-source Anki developers. Warm thanks to every author and project below / 衷心感谢以下所有开源作者与原插件：

| Add-on / Project | Author(s) | Role in Study Atelier（作用与改造说明） | Original Links（原地址） |
| --- | --- | --- | --- |
| **Synapse / SynapsePro** | MobesaMedia | Original workspace architecture & MIT source foundation（工作台整体基础架构、学习计划、侧边栏、番茄钟与仪表盘原型） | [GitHub](https://github.com/mobesamedia/SynapsePro) |
| **Schema Weaver - XXHK** | 学习骇客 (XXHK) | Design & concept inspiration for the **Concept Tags** hierarchical context dock beside the reviewer（复习界面两侧层级标签树与图式联想侧栏设计灵感，`schema_weaver.py`） | [AnkiWeb `1564281814`](https://ankiweb.net/shared/info/1564281814) · [xxhk.org](https://xxhk.org) |
| **Enhance main window** | Arthur Milchior | Customizable multi-column deck tree stats, preset column & deck highlights（主界面多列牌组统计、预设列与高亮，`enhanced_deck_tree.py`，AGPLv3） | [AnkiWeb `877182321`](https://ankiweb.net/shared/info/877182321) · [GitHub](https://github.com/Arthur-Milchior/anki-enhance-main-window) |
| **Clickable Tags** | Abdolmahdi Saravi, Joseph Lorimer, AnKingMed (v2.0) | Click / double-click `{{clickable:Tags}}` to filter cards in Browser（复习页点击/双击标签筛选卡片，`review_power_tools.py`，AGPLv3） | [AnkiWeb `1739176371`](https://ankiweb.net/shared/info/1739176371) · [GitHub](https://github.com/jdlorimer/anki-misc) |
| **Quick Colour Changing** | Ankitects Pty Ltd & contributors | Editor keyboard shortcuts for fast font colour formatting（编辑器快捷键快速改字色，`review_power_tools.py`，GPLv3+） | [AnkiWeb `2491935955`](https://ankiweb.net/shared/info/2491935955) |
| **Quick Tagging** | Cayenne Boyer & Arthur Milchior | Instant reviewer tagging, bury & suspend hotkeys（复习页快捷键快速打标签/搁置/暂停，`review_power_tools.py`，GPLv3+） | [AnkiWeb `304770511`](https://ankiweb.net/shared/info/304770511) · [GitHub](https://github.com/Arthur-Milchior/Quick_Tagging) |
| **Edit Field During Review** | Nickolay Nonard (`kelciour`) & BlueGreenMagick (Cloze fork) | Right-click inline `{{edit:Field}}` editing during review（复习页内联直接编辑字段，`review_power_tools.py`，GPLv3+） | [AnkiWeb `1020366288`](https://ankiweb.net/shared/info/1020366288) · [Cloze `385888438`](https://ankiweb.net/shared/info/385888438) · [GitHub](https://github.com/kelciour/edit-field-during-review) |
| **Speed Focus Mode** | Glutanimate | Deck-level alert / auto-reveal / auto-action & pause rhythm adapted into **Flow Ruler · Focus Pace**（按牌组节奏提醒、自动翻面、自动动作与暂停思路，改造融入「流光刻尺」） | [AnkiWeb `1046608507`](https://ankiweb.net/shared/info/1046608507) · [GitHub](https://github.com/glutanimate/speed-focus-mode) |
| **Review Heatmap** | Glutanimate | Calendar heatmap layout & streak/rolling-window UX inspiration for the lightweight atmosphere-adaptive **Native Review Heatmap**（底部日历热力图排布与统计灵感，轻量原生重绘于 `review_heatmap.py`，AGPLv3） | [AnkiWeb `1771074083`](https://ankiweb.net/shared/info/1771074083) · [GitHub](https://github.com/glutanimate/review-heatmap) |
| **Export Notes** | 学习骇客 (XXHK) | Book-style HTML & headless Chrome/Edge PDF export by Deck, Tag, Date, and Schedules, adapted with natural sorting & misty ref folding（按牌组/标签/日期/排期导出 HTML 笔记，经自然排序、PDF 导出与雾化折叠改造，`export_notes.py`） | [AnkiWeb `1573321651`](https://ankiweb.net/shared/info/1573321651) · [xxhk.org](https://xxhk.org) |

Additional open-source libraries & assets: **PDF.js 3.11.174** ([GitHub](https://github.com/mozilla/pdf.js/tree/v3.11.174)), **wordcloud2.js** ([GitHub](https://github.com/timdream/wordcloud2.js)), **Piper Voices** ([Hugging Face](https://huggingface.co/rhasspy/piper-voices)), and **Lucide Icons** ([GitHub](https://github.com/lucide-icons/lucide)).

## Open-Source License
- Distributed as a combined work under **GNU AGPLv3** (`LICENSE`).
- Full third-party copyright notices & open-source asset licenses are listed in `THIRD_PARTY_NOTICES.md`.
- Note: System audio bass capture (`mygo_audio_bass.py`) and `Endel.app` playback sync (`endel_bridge.py`) are optional macOS-only enhancements and automatically disable/hide on Windows and Linux.
