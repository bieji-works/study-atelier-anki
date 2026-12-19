# Study Atelier – Atmosphere, Endel Focus & Review Workspace

An atmospheric, distraction-free Anki 25.09+ / 26+ workspace combining visual serenity, Endel-inspired Focus soundscapes, multi-year study reflection, and high-efficiency review tools.

## Screenshots & Highlights

### 1. Atmosphere Stage, On This Day & Unified Dashboard（光影氛围 × 那年今日 × 统一学习仪表盘）
- **Shader Fog, Glinting Embers & System-Audio Bass Reactivity**: Switch smoothly between *Partita (Warm Ink)*, *Greenwood Mist*, *Night Lamp*, and *Minimal Paper* presets with optional macOS system-audio bass pulse.
- **On This Day (那年今日) Unified Card & Side Window**: Reconnect with past learning — browse historical Anki study logs by year, surface authentic personal memories (Flomo cloud sync or local Obsidian daily diary with bill filtering), shuffle entries, hover anywhere on the quote band for a right-docked full-text reading popover, or pin a ChatGPT cross-year summary back to Home.
- **Scholar Ribbon + Study Plan 2.0**: Symmetric `920px` unified Rank / Streak / On This Day bar, Deck Rhythm progress bars, Daily Micro-Habits, Enhanced Multi-Column Deck Tree (`熟卡/巩固`, interval `≥ 21` days), and integrated Review Heatmap.

![Dashboard & On This Day Atelier](docs/screenshots/dashboard_stage.jpg)

### 2. Eye-Friendly Day/Night Review Desk & Celebratory Fireworks（昼夜护眼书桌 × 烟花与语音鼓励）
- **Full-Bleed Paper & Night Sky Desk**: Warm Xuan paper background (`#F2ECE0`) in Day mode and velvety deep night sky (`#0D1018`) in Night mode — crisp contrast, zero glare, full-width card layout, plus auto-fitting Concept Tags sidebar (`LeftTagDock`).
- **Celebratory Mineral/Luminous Fireworks & Symmetric Praise Controls**: Subtle mineral-pigment fireworks burst gently across the study desk on Good/Easy answers (or every review), paired with quick-fading whisper encouragement text (independently toggleable for audio-only mode), Chinese/English praise voice clips, Web Audio chimes, and a **Custom Voice Folder** (`SynapsePro_Data/custom_praise_voices/{zh,en}/`).

![Reviewer Fireworks](docs/screenshots/reviewer_fireworks.jpg)

## Key Features
- **Atmosphere Stage & Day/Night Review Desk**: Volumetric shader fog, floating embers, warm Xuan paper in Day mode (`#F2ECE0`), deep starlight sky in Night mode (`#0D1018`), and optional macOS system-audio bass pulse.
- **On This Day (那年今日)**: Unified dual-tier Atelier header, Flomo cloud token sync (with diary-first expansion & reading-note folding), Obsidian daily diary split & quick append, random personal reflection picker with right-margin full-text popover, docked side window, and ChatGPT cross-year summary bridge.
- **Celebratory Fireworks & Whisper Praise**: Day/Night mineral/luminous fireworks, optional whisper encouragement banners, built-in CN/EN spoken praise + chimes, and Custom Voice Folder support.
- **Endel Focus Pod & Pomodoro**: Floating sacred-geometry timer pod with 4 zero-dependency Web Audio soundscapes (`Focus`, `Study`, `Deep`, `Relax`), `15m / 25m / 45m / 60m` presets, and optional macOS `Endel.app` playback sync.
- **Integrated Review Power Tools**: Clickable Tags (`{{clickable:Tags}}`), Quick Editor Font Colours, Reviewer Quick Tagging (`q`, `w`, custom hotkeys), and right-click Edit Field During Review (`{{edit:Field}}`).

## Installation
- **AnkiWeb / File install**: Install from AnkiWeb or download `StudyAtelier-1.2.0.ankiaddon` from the [Releases](https://github.com/bieji-works/study-atelier-anki/releases) page, then open Anki → **Tools → Add-ons → Install from file...** and restart Anki.
- **macOS Audio Bass Pulse (Optional)**: If Xcode Command Line Tools (`xcode-select --install`) are available, `mygo_bass_tap.swift` compiles automatically on first launch to `~/Library/Caches/StudyAtelier/mygo_bass_tap`; otherwise ambient shader breathing continues cleanly.

## What's New in v1.2.0
- Added **Flow Ruler · Focus Pace** right inside Anki 26's native **Deck Options** (`auxData()` fix, dynamic custom flag names, custom text tags, `subdecks` / `all presets` one-click apply, gentle Web Audio reminder chime, and simultaneous auto-flag/tag + auto-reveal).
- Added opt-in **Import Template & Sample** under **Settings → General → Quick Actions**: installs the standalone `Study Atelier` note template (warm paper, sage green, full-width Flow Ruler, 2-level dewdrop tag reveal, misty long-ref fold, inline audio, left-aligned hover-zoom images, system serif font stack) plus 1 demo card without touching existing note types.
- Fixed top-right Anki Flag icon (`#_flag`) overlapping the reviewer gamification HUD via dynamic `MutationObserver` offset.
- Consolidated `Configure Study Plan...` into **Settings → General → Quick Actions** and kept `Tools → Study Atelier` clean.
- Added AI Mind Studio, Radar Sources (X / RSS / Bluesky / V2EX / HN / GitHub), Study Plan AI, and Math Academy-inspired reviewer XP modules.

## What's New in v1.1.0
- Added **On This Day (那年今日)** unified editorial card with Flomo cloud sync, Obsidian daily diary, random authentic note shuffle & right-edge hover full-text popover, and ChatGPT cross-year summary bridge.
- Renamed user-facing branding from `MyGo` to **Atmosphere (`光影氛围`)**.
- Unified `920px` card & deck tree alignment and typography scale across the dashboard, plus wider `480px` docked side window.
- Symmetrized Reviewer praise & fireworks popover layout and updated interval tooltips to `≥ 21`.

## Open-Source License & Attributions
- Distributed as a combined work under **GNU AGPLv3** (`LICENSE`).
- Full third-party copyright notices & open-source asset licenses are listed in `THIRD_PARTY_NOTICES.md`.
- Note: System audio bass capture (`mygo_audio_bass.py`) and `Endel.app` playback sync (`endel_bridge.py`) are optional macOS-only enhancements and automatically disable/hide on Windows and Linux.
