# Study Atelier – MyGo Atmosphere, Endel Focus & Review Workspace

An atmospheric, distraction-free Anki 25.09+ / 26+ workspace combining visual serenity, Focus soundscapes, and high-efficiency review tools.

## Screenshots & Highlights

### 1. MyGo Atmosphere Stage & Unified Dashboard（主页流光烟雾舞台 × 统一学习仪表盘）
- **Shader Fog, Glinting Embers & System-Audio Bass Reactivity**: Switch smoothly between *Partita (Warm Ink)*, *Greenwood Mist*, *Night Stage*, and *Minimal Paper* presets with optional macOS bass pulse.
- **Scholar Ribbon + Study Plan 2.0**: Compact Rank / Streak / Daily Goal bar, Deck Rhythm progress bars, Daily Micro-Habits, Enhanced Multi-Column Deck Tree (`熟卡/巩固`), and integrated Review Heatmap.

![Dashboard & MyGo Stage](docs/screenshots/dashboard_stage.jpg)

### 2. Eye-Friendly Xuan Paper Desk, Concept Tags Sidebar & Praise Panel（昼夜护眼书桌 × 概念标签侧栏 × 鼓励语音面板）
- **Full-Bleed Paper & Night Sky Desk**: Warm Xuan paper background (`#F2ECE0`) in Day mode and velvety deep night sky (`#0D1018`) in Night mode — high contrast, zero glare, full-width card layout.
- **Auto-Fitting Concept Tags Sidebar & Quick Praise Controls**: Left hierarchical Concept Tags tree auto-fits to tag width (and locks after manual drag), paired with a compact popover supporting Chinese/English spoken praise, chimes, custom audio folder, and audio-only whisper toggle.

![Reviewer Sanctuary & Praise Controls](docs/screenshots/reviewer_sanctuary.jpg)

### 3. Celebratory Mineral/Luminous Fireworks（答题烟花与零干扰渐隐微光鼓励）
- Subtle mineral-pigment fireworks burst gently across the study desk on Good/Easy answers (or every review), accompanied by brief fading whisper text and natural encouragement audio without breaking study flow.

![Reviewer Fireworks](docs/screenshots/reviewer_fireworks.jpg)

## Key Features
- **MyGo Atmosphere & Day/Night Review Desk**: Drifting volumetric shader fog, floating embers, warm eye-friendly Xuan paper in Day mode (`#F2ECE0`), deep starlight night sky in Night mode (`#0D1018`), and optional macOS system-audio bass pulse.
- **Celebratory Fireworks & Whisper Praise**: Responsive fireworks with Day/Night mineral/luminous palettes, quick-fading zero-distraction whisper encouragement text (independently toggleable for audio-only mode), Web Audio chimes, built-in open-licensed Chinese/English spoken praise clips, plus a **Custom Voice Folder** (`SynapsePro_Data/custom_praise_voices/{zh,en}/`) for your own `.mp3`/`.wav`/`.ogg` clips.
- **Endel Focus Pod & Pomodoro**: Floating sacred-geometry timer pod with 4 zero-dependency Web Audio soundscapes (`Focus`, `Study`, `Deep`, `Relax`), quick `15m / 25m / 45m / 60m` presets, and optional macOS `Endel.app` playback sync.
- **Unified Dashboard & Study Plan 2.0**: Compact Scholar Ribbon (Rank / Streak / Daily Challenge / XP), Deck Rhythm progress tracker, Daily Micro-Habits checklist (`+`, streak counter, daily/today toggle), Enhanced Multi-Column Deck Tree (`enhanced_deck_tree`), and Concept Tags sidebar (`LeftTagDock`) with auto-fit width & manual drag lock.
- **Integrated Review Power Tools**: Clickable Tags (`{{clickable:Tags}}`), Quick Editor Font Colours, Reviewer Quick Tagging (`q`, `w`, custom hotkeys), and right-click Edit Field During Review (`{{edit:Field}}`).

## Installation
- **AnkiWeb / File install**: Download `StudyAtelier-1.0.0.ankiaddon` from the [Releases](https://github.com/bieji-works/study-atelier-anki/releases) page (or install from AnkiWeb once published), then open Anki → **Tools → Add-ons → Install from file...** and restart Anki.
- **macOS Audio Bass Pulse (Optional)**: If Xcode Command Line Tools (`xcode-select --install`) are available, `mygo_bass_tap.swift` compiles automatically on first launch to `~/Library/Caches/StudyAtelier/mygo_bass_tap`; otherwise the ambient shader breathing continues without interruption.

## Open-Source License & Attributions
- Distributed as a combined work under **GNU AGPLv3** (`LICENSE`).
- Full third-party copyright notices & open-source asset licenses are listed in `THIRD_PARTY_NOTICES.md`.
- Note: System audio bass capture (`mygo_audio_bass.py`) and `Endel.app` playback sync (`endel_bridge.py`) are optional macOS-only enhancements and automatically disable/hide on Windows and Linux.
