# Study Atelier – MyGo Atmosphere, Endel Focus & Review Workspace

An atmospheric, distraction-free Anki 25.09+ / 26+ workspace combining visual serenity, Focus soundscapes, and high-efficiency review tools.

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
