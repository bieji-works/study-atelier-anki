# -*- coding: utf-8 -*-
"""
SynapsePro × MyGo Reviewer Fireworks & Encouragement
=====================================================

Provides gentle, battery-friendly celebratory fireworks, zero-distraction
whisper encouragement text (independently toggleable), and expressive
colloquial Chinese / English spoken encouragement voices inside Anki Reviewer.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
from typing import Any, Dict, Optional, Tuple

from .mygo_stage import is_zh_lang

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})$")

VALID_SOUNDS = ("voice_zh", "voice_en", "chime", "firework", "mute")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "mygo_fireworks_enabled": True,
    "mygo_fireworks_text_enabled": True,
    "mygo_fireworks_sound": "chime",
    "mygo_fireworks_volume": 70,
    "mygo_fireworks_mode": "smart",
}

_combo_count: int = 0
_voice_lock = threading.Lock()
_active_voice_proc: Any = None
_last_clip_path: str = ""
_VOICE_DIR = os.path.join(os.path.dirname(__file__), "media", "praise_voices")


def _normalize_sound(sound: Any, zh: bool = True) -> str:
    s = str(sound or "chime").strip()
    if s in VALID_SOUNDS:
        return s
    if s in ("piano", "woodblock"):
        return "voice_zh" if zh else "voice_en"
    return "chime"


_SPOKEN_ZH: Dict[str, list[str]] = {
    "easy": [
        "哇！你太棒了！直接秒杀！",
        "太厉害了吧！一眼就记住了！",
        "哇塞！轻松拿捏，太强了！",
        "绝了！答得又快又准！",
    ],
    "good": [
        "你太棒了！稳稳拿捏！",
        "太好了！再接再厉！",
        "漂亮！记忆越来越稳了！",
        "真棒！就是这种节奏！",
        "干得漂亮！继续冲！",
    ],
    "hard": [
        "顶住了！你真的很棒，继续加油！",
        "啃下硬骨头啦！再接再厉！",
        "不错不错，多练一次就彻底牢了！",
    ],
    "again": [
        "没关系！再来一次，加油，你一定行！",
        "别灰心！再瞄一眼，下回稳稳拿下！",
        "小插曲而已！重整旗鼓，继续加油！",
    ],
    "milestone": [
        "哇！连胜 {n} 题了！你也太棒了吧！",
        "连对 {n} 个啦！状态炸裂，继续冲呀！",
    ],
}

_SPOKEN_EN: Dict[str, list[str]] = {
    "easy": [
        "Woohoo! You're amazing! Instant recall!",
        "Boom! Nailed it in one second!",
        "Whoa, effortless! You crushed that one!",
    ],
    "good": [
        "Awesome job! Keep it going!",
        "You're doing great! Way to go!",
        "Sweet! That memory trace is locked in!",
        "Nice one! Keep up the momentum!",
    ],
    "hard": [
        "Way to push through! You've got this!",
        "Tough card down! Keep going, you're doing great!",
    ],
    "again": [
        "No worries! Try again, you've got this!",
        "All good! One fresh look and you'll nail it next time!",
        "Shake it off! Keep going, you can do it!",
    ],
    "milestone": [
        "Whoa, {n} in a row! You're on fire!",
        "Yes! {n} straight! You are unstoppable!",
    ],
}


def pick_spoken_line(pack: str, ease: int, combo: int) -> Tuple[str, str, int]:
    """Pick an expressive colloquial phrase, voice name, and rate for macOS `say`."""
    is_zh = pack == "voice_zh"
    bank = _SPOKEN_ZH if is_zh else _SPOKEN_EN
    e = int(ease or 3)
    c = int(combo or 0)
    if e >= 3 and c > 0 and c % 5 == 0:
        line = random.choice(bank["milestone"]).format(n=c)
    elif e == 4:
        line = random.choice(bank["easy"])
    elif e == 3:
        line = random.choice(bank["good"])
    elif e == 2:
        line = random.choice(bank["hard"])
    else:
        line = random.choice(bank["again"])

    if is_zh:
        voice = "Tingting"
        rate = 228 if e >= 3 else 208
    else:
        voice = "Samantha"
        rate = 215 if e >= 3 else 196
    return line, voice, rate


_AUDIO_EXTS = (".mp3", ".wav", ".ogg", ".m4a")


def get_custom_voice_root() -> Optional[str]:
    """Return `<profile>/SynapsePro_Data/custom_praise_voices` if profile is open."""
    try:
        from aqt import mw
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            return os.path.join(mw.pm.profileFolder(), "SynapsePro_Data", "custom_praise_voices")
    except Exception:
        pass
    return None


def open_custom_voice_folder() -> None:
    """Create and open the user's custom praise voice pack folder in the OS file browser."""
    root = get_custom_voice_root()
    if not root:
        return
    try:
        for sub in ("zh", "en"):
            os.makedirs(os.path.join(root, sub), exist_ok=True)
        readme = os.path.join(root, "README.txt")
        if not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(
                    "Place custom .mp3/.wav/.ogg voice clips into zh/ or en/.\n"
                    "Optional filename prefixes: easy_, good_, hard_, again_, milestone_\n"
                )
        if sys.platform == "darwin":
            subprocess.Popen(["open", root], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif os.name == "nt":
            os.startfile(root)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", root], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        print(f"SynapsePro: open custom voice folder failed: {exc}")


def _pick_from_folder(folder: str, prefix: str) -> Optional[str]:
    global _last_clip_path
    if not folder or not os.path.isdir(folder):
        return None
    files = sorted(
        os.path.join(folder, fn)
        for fn in os.listdir(folder)
        if fn.lower().endswith(_AUDIO_EXTS) and not fn.startswith(".")
    )
    if not files:
        return None
    matched = [p for p in files if os.path.basename(p).startswith(prefix)]
    pool = matched or files
    if len(pool) > 1:
        no_rep = [p for p in pool if p != _last_clip_path]
        if no_rep:
            pool = no_rep
    choice = random.choice(pool)
    _last_clip_path = choice
    return choice


def pick_bundled_clip(pack: str, ease: int, combo: int) -> Optional[str]:
    """Pick custom user praise clip (priority) or bundled open-licensed clip."""
    sub = "zh" if pack == "voice_zh" else ("en" if pack == "voice_en" else "")
    if not sub:
        return None
    e = int(ease or 3)
    c = int(combo or 0)
    if e >= 3 and c > 0 and c % 5 == 0:
        prefix = "milestone_"
    elif e == 4:
        prefix = "easy_"
    elif e == 3:
        prefix = "good_"
    elif e == 2:
        prefix = "hard_"
    else:
        prefix = "again_"

    custom_root = get_custom_voice_root()
    if custom_root:
        custom_hit = _pick_from_folder(os.path.join(custom_root, sub), prefix)
        if custom_hit:
            return custom_hit
    return _pick_from_folder(os.path.join(_VOICE_DIR, sub), prefix)


def _play_audio_file(path: str, volume: int) -> None:
    global _active_voice_proc
    try:
        if sys.platform == "darwin":
            vol_float = round(max(0.05, min(1.4, (float(volume) / 100.0) * 1.15)), 2)
            with _voice_lock:
                if _active_voice_proc is not None and _active_voice_proc.poll() is None:
                    try:
                        _active_voice_proc.terminate()
                    except Exception:
                        pass
                _active_voice_proc = subprocess.Popen(
                    ["afplay", "-v", str(vol_float), path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        else:
            from aqt import mw
            def _play_anki():
                try:
                    from aqt.sound import av_player
                    av_player.play_file(path)
                except Exception:
                    pass
            if mw and hasattr(mw, "taskman") and hasattr(mw.taskman, "run_on_main"):
                mw.taskman.run_on_main(_play_anki)
    except Exception as exc:
        print(f"SynapsePro: praise audio play error: {exc}")


def _speak_worker(line: str, voice: str, rate: int, volume: int) -> None:
    try:
        cache_dir = os.path.join(tempfile.gettempdir(), "synapse_praise_voice_v1")
        os.makedirs(cache_dir, exist_ok=True)
        key = hashlib.sha1(f"{voice}|{rate}|{line}".encode("utf-8")).hexdigest()[:16]
        wav_path = os.path.join(cache_dir, f"{key}.aiff")
        if not os.path.isfile(wav_path) or os.path.getsize(wav_path) < 128:
            tmp_path = wav_path + f".{os.getpid()}.tmp.aiff"
            res = subprocess.run(
                ["say", "-v", voice, "-r", str(rate), "-o", tmp_path, line],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
            if res.returncode == 0 and os.path.isfile(tmp_path) and os.path.getsize(tmp_path) >= 128:
                os.replace(tmp_path, wav_path)
            else:
                try:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
                except OSError:
                    pass
                return

        _play_audio_file(wav_path, volume)
    except Exception as exc:
        print(f"SynapsePro: praise voice error: {exc}")


def speak_encouragement(pack: str, ease: int, combo: int, volume: int) -> None:
    """Play custom/open-licensed AI voice clip (or macOS `say` fallback) cleanly."""
    if pack not in ("voice_zh", "voice_en"):
        return
    vol = max(0, min(100, int(volume if volume is not None else 70)))
    if vol <= 0:
        return
    clip = pick_bundled_clip(pack, ease, combo)
    if clip and os.path.isfile(clip):
        threading.Thread(
            target=_play_audio_file,
            args=(clip, vol),
            daemon=True,
            name="SynapsePro-PraiseVoice",
        ).start()
        return
    if sys.platform != "darwin":
        return
    line, voice, rate = pick_spoken_line(pack, ease, combo)
    threading.Thread(
        target=_speak_worker,
        args=(line, voice, rate, vol),
        daemon=True,
        name="SynapsePro-PraiseVoice",
    ).start()


def _parse_hex_rgb(hex_color: str, fallback: tuple[int, int, int] = (97, 153, 113)) -> tuple[int, int, int]:
    if isinstance(hex_color, str):
        m = _HEX_RE.match(hex_color.strip())
        if m:
            raw = m.group(1)
            return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    return fallback


def _safe_hex(hex_color: str, fallback: str) -> str:
    if isinstance(hex_color, str) and _HEX_RE.match(hex_color.strip()):
        return hex_color.strip().upper()
    return fallback


def build_reviewer_head(
    accent_hex: str,
    accent_bright_hex: str,
    settings: Dict[str, Any],
) -> str:
    """Return <style> for Reviewer fireworks canvas, whisper text, and corner pill."""
    accent = _safe_hex(accent_hex, "#619971")
    accent_bright = _safe_hex(accent_bright_hex, "#8FD4A4")
    r, g, b = _parse_hex_rgb(accent)
    br, bg_c, bb = _parse_hex_rgb(accent_bright)

    return f"""<style id="synapse-mygo-fireworks-css">
#mygo-fw-canvas {{
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  pointer-events: none;
  z-index: 9998;
  display: block;
}}
#mygo-encourage-toast {{
  position: fixed;
  bottom: 20px;
  left: 50%;
  transform: translate(-50%, 6px);
  opacity: 0;
  pointer-events: none;
  z-index: 9997;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 6px;
  border: none;
  background: transparent;
  box-shadow: none;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", sans-serif;
  font-size: 12.5px;
  line-height: 1.3;
  font-weight: 500;
  letter-spacing: 0.02em;
  color: rgba(42, 68, 49, 0.78);
  text-shadow: 0 1px 6px rgba(242, 236, 224, 0.92);
  white-space: nowrap;
  will-change: opacity, transform;
}}
html.night-mode #mygo-encourage-toast,
body.nightMode #mygo-encourage-toast,
body.night_mode #mygo-encourage-toast {{
  color: rgba(235, 229, 214, 0.80);
  text-shadow: 0 1px 8px rgba(13, 16, 24, 0.90);
}}
@keyframes mygo-whisper-drift {{
  0% {{
    opacity: 0;
    transform: translate(-50%, 6px);
  }}
  22% {{
    opacity: 0.86;
    transform: translate(-50%, 0);
  }}
  58% {{
    opacity: 0.78;
    transform: translate(-50%, -4px);
  }}
  100% {{
    opacity: 0;
    transform: translate(-50%, -12px);
  }}
}}
#mygo-encourage-toast.whisper {{
  animation: mygo-whisper-drift 1.05s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}}
#mygo-encourage-toast .fw-spark {{
  color: rgba(196, 138, 60, 0.85);
  font-size: 11px;
}}
html.night-mode #mygo-encourage-toast .fw-spark,
body.nightMode #mygo-encourage-toast .fw-spark,
body.night_mode #mygo-encourage-toast .fw-spark {{
  color: rgba(245, 213, 138, 0.88);
}}
#mygo-encourage-toast .fw-combo {{
  font-size: 10.5px;
  font-weight: 600;
  padding: 0 4px;
  opacity: 0.78;
  color: {accent};
  font-variant-numeric: tabular-nums;
}}
html.night-mode #mygo-encourage-toast .fw-combo,
body.nightMode #mygo-encourage-toast .fw-combo,
body.night_mode #mygo-encourage-toast .fw-combo {{
  color: #F5D58A;
}}

/* Unobtrusive Reviewer Fireworks Control Pill */
#mygo-fw-ctl {{
  position: fixed;
  right: 8px;
  bottom: 6px;
  z-index: 9999;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif;
  user-select: none;
}}
#mygo-fw-ctl button {{
  margin: 0 !important;
  min-height: 0 !important;
  box-shadow: none !important;
}}
#mygo-fw-pill {{
  display: inline-flex;
  align-items: stretch;
  height: 26px;
  padding: 0;
  overflow: hidden;
  border-radius: 999px;
  border: 1px solid rgba(165, 158, 142, 0.34);
  background: rgba(253, 252, 249, 0.78);
  backdrop-filter: blur(18px) saturate(155%);
  -webkit-backdrop-filter: blur(18px) saturate(155%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.90), 0 4px 14px -4px rgba(30, 34, 28, 0.16);
  color: #2B2D29;
  font-size: 11px;
  font-weight: 600;
  transition: transform 0.16s ease, border-color 0.18s ease;
}}
html.night-mode #mygo-fw-pill,
body.nightMode #mygo-fw-pill,
body.night_mode #mygo-fw-pill {{
  background: rgba(22, 24, 31, 0.78);
  border-color: rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 6px 18px -4px rgba(0, 0, 0, 0.60);
  color: #ECEBE6;
}}
#mygo-fw-pill:hover {{
  transform: translateY(-1px);
  border-color: rgba({r}, {g}, {b}, 0.52);
}}
.fw-pill-fire,
.fw-pill-gear {{
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  height: 100% !important;
  border: none !important;
  border-radius: 0 !important;
  background: transparent !important;
  color: inherit !important;
  font: inherit !important;
  font-size: 11px !important;
  font-weight: 600 !important;
  cursor: pointer;
  white-space: nowrap !important;
  transition: background-color 0.14s ease, opacity 0.14s ease;
}}
.fw-pill-fire {{
  gap: 5px;
  padding: 0 8px 0 9px !important;
}}
.fw-pill-gear {{
  padding: 0 8px 0 6px !important;
  opacity: 0.72;
}}
.fw-pill-gear svg {{
  display: block;
  transition: transform 0.22s ease;
}}
.fw-pill-fire:hover,
.fw-pill-gear:hover {{
  background: rgba(140, 134, 120, 0.10) !important;
}}
html.night-mode .fw-pill-fire:hover,
body.nightMode .fw-pill-fire:hover,
body.night_mode .fw-pill-fire:hover,
html.night-mode .fw-pill-gear:hover,
body.nightMode .fw-pill-gear:hover,
body.night_mode .fw-pill-gear:hover {{
  background: rgba(255, 255, 255, 0.08) !important;
}}
.fw-pill-gear:hover {{
  opacity: 1;
}}
.fw-pill-gear:hover svg {{
  transform: rotate(28deg);
}}
.fw-pill-sep {{
  width: 1px;
  margin: 5px 0;
  background: rgba(140, 134, 120, 0.24);
  flex-shrink: 0;
}}
html.night-mode .fw-pill-sep,
body.nightMode .fw-pill-sep,
body.night_mode .fw-pill-sep {{
  background: rgba(255, 255, 255, 0.14);
}}
#mygo-fw-pill .fw-dot {{
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #F5D58A;
  box-shadow: 0 0 8px rgba(245, 213, 138, 0.75);
}}
#mygo-fw-pill.off {{
  opacity: 0.62;
  color: #7D7E78;
}}
#mygo-fw-pill.off .fw-dot {{
  background: #8E9088;
  box-shadow: none;
}}
#mygo-fw-pop,
#mygo-fw-pop * {{
  box-sizing: border-box !important;
}}
#mygo-fw-pop button {{
  margin: 0 !important;
  min-height: 0 !important;
}}
#mygo-fw-pop {{
  display: none;
  position: absolute;
  right: 0;
  bottom: 32px;
  width: 178px;
  padding: 9px 10px;
  border-radius: 13px;
  border: 1px solid rgba(165, 158, 142, 0.34);
  background: rgba(253, 252, 249, 0.90);
  backdrop-filter: blur(22px) saturate(165%);
  -webkit-backdrop-filter: blur(22px) saturate(165%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.94), 0 16px 38px -8px rgba(30, 34, 28, 0.24);
  color: #1C1D1B;
}}
html.night-mode #mygo-fw-pop,
body.nightMode #mygo-fw-pop,
body.night_mode #mygo-fw-pop {{
  background: rgba(20, 22, 29, 0.92);
  border-color: rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.13), 0 18px 42px -8px rgba(0, 0, 0, 0.74);
  color: #ECEBE6;
}}
#mygo-fw-pop.open {{
  display: block;
}}
.fw-sec-label {{
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.05em;
  opacity: 0.62;
  margin: 10px 0 6px;
}}
.fw-sec-label:first-child {{
  margin-top: 0;
}}
.fw-top-toggles {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  padding-bottom: 8px;
  margin-bottom: 7px;
  border-bottom: 1px solid rgba(140, 134, 120, 0.16);
}}
html.night-mode .fw-top-toggles,
body.nightMode .fw-top-toggles,
body.night_mode .fw-top-toggles {{
  border-bottom-color: rgba(255, 255, 255, 0.09);
}}
.fw-text-toggle {{
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 4px;
  width: 100% !important;
  height: 22px !important;
  padding: 0 2px !important;
  border: none !important;
  box-shadow: none !important;
  outline: none !important;
  border-radius: 6px !important;
  background: transparent !important;
  font: inherit;
  font-size: 11px !important;
  font-weight: 650;
  white-space: nowrap !important;
  cursor: pointer;
  color: rgba(110, 109, 103, 0.70) !important;
  opacity: 0.56;
  transition: color 0.18s ease, opacity 0.18s ease, background-color 0.14s ease;
}}
html.night-mode .fw-text-toggle,
body.nightMode .fw-text-toggle,
body.night_mode .fw-text-toggle {{
  color: rgba(185, 184, 178, 0.58) !important;
}}
.fw-text-toggle:hover {{
  background: rgba(140, 134, 120, 0.10) !important;
}}
html.night-mode .fw-text-toggle:hover,
body.nightMode .fw-text-toggle:hover,
body.night_mode .fw-text-toggle:hover {{
  background: rgba(255, 255, 255, 0.07) !important;
}}
.fw-text-toggle .fw-t-dot {{
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.65;
  flex-shrink: 0;
  transition: transform 0.18s ease, box-shadow 0.18s ease, opacity 0.18s ease;
}}
.fw-text-toggle.on {{
  color: {accent} !important;
  opacity: 1 !important;
}}
html.night-mode .fw-text-toggle.on,
body.nightMode .fw-text-toggle.on,
body.night_mode .fw-text-toggle.on {{
  color: {accent_bright} !important;
  opacity: 1 !important;
}}
.fw-text-toggle.on .fw-t-dot {{
  opacity: 1;
  box-shadow: 0 0 6px rgba({r}, {g}, {b}, 0.65);
}}
html.night-mode .fw-text-toggle.on .fw-t-dot,
body.nightMode .fw-text-toggle.on .fw-t-dot,
body.night_mode .fw-text-toggle.on .fw-t-dot {{
  box-shadow: 0 0 7px rgba({br}, {bg_c}, {bb}, 0.72);
}}
.fw-voice-grid {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
  margin-bottom: 5px;
}}
.fw-sfx-grid {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 5px;
  margin-bottom: 8px;
}}
.fw-mode-grid {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
  margin-bottom: 6px;
}}
.fw-egg-grid {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
  margin-bottom: 6px;
}}
.fw-btn {{
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  height: 27px !important;
  padding: 0 5px !important;
  line-height: 1 !important;
  border: 1px solid rgba(140, 134, 120, 0.24);
  background: rgba(255, 255, 255, 0.48);
  color: inherit;
  border-radius: 8px !important;
  font: inherit;
  font-size: 11px !important;
  font-weight: 600;
  white-space: nowrap !important;
  width: auto;
  cursor: pointer;
  text-align: center;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}}
.fw-voice-grid .fw-btn,
.fw-sfx-grid .fw-btn,
.fw-mode-grid .fw-btn,
.fw-egg-grid .fw-btn {{
  width: 100% !important;
}}
html.night-mode .fw-btn,
body.nightMode .fw-btn,
body.night_mode .fw-btn {{
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.11);
}}
.fw-btn.on {{
  background: rgba({r}, {g}, {b}, 0.18) !important;
  border-color: {accent} !important;
  color: {accent} !important;
}}
html.night-mode .fw-btn.on,
body.nightMode .fw-btn.on,
body.night_mode .fw-btn.on {{
  background: rgba({br}, {bg_c}, {bb}, 0.20) !important;
  border-color: {accent_bright} !important;
  color: {accent_bright} !important;
}}
.fw-vol-wrap {{
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 3px 0 0;
  font-size: 11px;
}}
.fw-vol-wrap span {{
  white-space: nowrap;
  flex-shrink: 0;
}}
.fw-vol-wrap input[type="range"] {{
  flex: 1;
  min-width: 0;
  accent-color: {accent};
}}
.fw-test-btn {{
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  width: 100% !important;
  height: 30px !important;
  margin: 0 !important;
  padding: 0 10px !important;
  box-sizing: border-box !important;
  border: none;
  border-radius: 9px !important;
  font: inherit;
  font-size: 11.5px;
  font-weight: 650;
  cursor: pointer;
  color: #FFFFFF;
  background: linear-gradient(135deg, {accent}, {accent_bright});
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.30), 0 4px 14px -4px rgba({r}, {g}, {b}, 0.50);
}}
.fw-test-btn:hover {{
  filter: brightness(1.06);
}}
</style>"""


def build_reviewer_script(accent_hex: str, settings: Dict[str, Any]) -> str:
    """Return <script> implementing Reviewer Fireworks, Sound/Voice & Whisper Text."""
    r, g, b = _parse_hex_rgb(accent_hex)
    zh = is_zh_lang(settings)
    if zh:
        labels = {
            "dialogAria": "复习鼓励设置",
            "title": "烟花与鼓励",
            "on": "已开启",
            "off": "已关闭",
            "textLabel": "鼓励文字",
            "textOn": "显示",
            "textOff": "隐藏（仅声音）",
            "soundSec": "选择夸夸语音 / 音效",
            "snd_voice_zh": "中文夸夸",
            "snd_voice_en": "英文夸夸",
            "snd_chime": "风铃",
            "snd_firework": "烟花",
            "snd_mute": "静音",
            "triggerSec": "触发时机",
            "mode_smart": "好 / 简单",
            "mode_all": "每次作答",
            "eggSec": "彩蛋文字（连点3次）",
            "egg_zh": "中文烟花",
            "egg_en": "English",
            "volume": "音量",
            "customVoicesBtn": "自定义语音包目录",
            "pillFireTitle": "点击放烟花 · 连点3次触发文字彩蛋",
            "pillGearTitle": "烟花与鼓励设置",
            "toggleHint": "点击文字切换开启/关闭",
            "pillText": "烟花",
            "streakPrefix": "连胜 ",
            "milestoneTpl": "连胜 {n} 题！你太棒了！",
        }
        phrases = {
            "good": [
                "你太棒了！",
                "太好了！再接再厉！",
                "稳稳拿捏，继续冲！",
                "干得漂亮！",
            ],
            "easy": [
                "你太棒了 · 秒答！",
                "哇，太轻松了！",
                "直接秒杀，太强了！",
            ],
            "hard": [
                "顶住了！你真的很棒",
                "再接再厉，加油！",
            ],
            "again": [
                "没关系，继续加油！",
                "再来一次，你一定行！",
            ],
        }
    else:
        labels = {
            "dialogAria": "Reviewer encouragement settings",
            "title": "Fireworks & Praise",
            "on": "On",
            "off": "Off",
            "textLabel": "Praise Text",
            "textOn": "Show",
            "textOff": "Hidden",
            "soundSec": "Voice / Sound Effect",
            "snd_voice_zh": "CN Voice",
            "snd_voice_en": "EN Voice",
            "snd_chime": "Chime",
            "snd_firework": "Burst",
            "snd_mute": "Mute",
            "triggerSec": "Trigger",
            "mode_smart": "Good / Easy",
            "mode_all": "Every Card",
            "eggSec": "Easter Egg (3x Click)",
            "egg_zh": "中文",
            "egg_en": "English",
            "volume": "Vol",
            "customVoicesBtn": "Custom Voice Folder",
            "pillFireTitle": "Click: firework · 3x click: text easter egg",
            "pillGearTitle": "Fireworks & praise settings",
            "toggleHint": "Click text to toggle on/off",
            "pillText": "Fireworks",
            "streakPrefix": "Streak ",
            "milestoneTpl": "{n} in a row! You're on fire!",
        }
        phrases = {
            "good": [
                "Awesome job!",
                "You're doing great!",
                "Way to go — keep going!",
                "Nice one!",
            ],
            "easy": [
                "You're amazing! Instant recall!",
                "Nailed it!",
                "Boom! Effortless!",
            ],
            "hard": [
                "Way to push through!",
                "You've got this — keep going!",
            ],
            "again": [
                "No worries, keep going!",
                "Try again, you've got this!",
            ],
        }

    cfg = json.dumps({
        "enabled": bool(settings.get("mygo_fireworks_enabled", True)),
        "textEnabled": bool(settings.get("mygo_fireworks_text_enabled", True)),
        "sound": _normalize_sound(settings.get("mygo_fireworks_sound", "chime"), zh),
        "volume": max(0, min(100, int(settings.get("mygo_fireworks_volume", 70)))),
        "mode": str(settings.get("mygo_fireworks_mode", "smart") or "smart"),
        "eggLang": str(settings.get("mygo_fireworks_egg_lang", "zh" if zh else "en") or ("zh" if zh else "en")),
        "rgb": [r, g, b],
        "labels": labels,
        "phrases": phrases,
    }, ensure_ascii=False)

    return f"""<script id="synapse-mygo-fireworks-script">
(function(cfg) {{
  if (window.__mygoFireworksMounted) {{
    if (window.__mygoFireworksSyncCfg) window.__mygoFireworksSyncCfg(cfg);
    return;
  }}
  window.__mygoFireworksMounted = true;

  var VALID_SND = {{ voice_zh: 1, voice_en: 1, chime: 1, firework: 1, mute: 1 }};
  var STORE_KEY = 'mygo_fw_prefs';
  var prefs = {{
    enabled: !!cfg.enabled,
    textEnabled: cfg.textEnabled !== false,
    sound: VALID_SND[cfg.sound] ? cfg.sound : 'chime',
    volume: typeof cfg.volume === 'number' ? cfg.volume : 70,
    mode: cfg.mode || 'smart',
    eggLang: (cfg.eggLang === 'en' || cfg.eggLang === 'zh') ? cfg.eggLang : 'zh'
  }};
  try {{
    var saved = JSON.parse(localStorage.getItem(STORE_KEY) || 'null');
    if (saved && typeof saved === 'object') {{
      if (typeof saved.enabled === 'boolean') prefs.enabled = saved.enabled;
      if (typeof saved.textEnabled === 'boolean') prefs.textEnabled = saved.textEnabled;
      if (saved.sound && VALID_SND[saved.sound]) prefs.sound = saved.sound;
      if (typeof saved.volume === 'number') prefs.volume = saved.volume;
      if (saved.mode === 'smart' || saved.mode === 'all') prefs.mode = saved.mode;
      if (saved.eggLang === 'zh' || saved.eggLang === 'en') prefs.eggLang = saved.eggLang;
    }}
  }} catch (e) {{}}

  function persistPrefs() {{
    try {{ localStorage.setItem(STORE_KEY, JSON.stringify(prefs)); }} catch (e) {{}}
    if (window.pycmd) {{
      try {{
        window.pycmd('pycmd:synapsepro:mygo_fw:' + JSON.stringify(prefs));
      }} catch (e) {{}}
    }}
  }}

  var canvas = document.createElement('canvas');
  canvas.id = 'mygo-fw-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  document.body.appendChild(canvas);
  var ctx = canvas.getContext('2d', {{ alpha: true }});

  var toast = document.createElement('div');
  toast.id = 'mygo-encourage-toast';
  toast.setAttribute('role', 'status');
  toast.setAttribute('aria-live', 'polite');
  document.body.appendChild(toast);

  var L = cfg.labels || {{}};
  var P = cfg.phrases || {{}};

  var ctl = document.createElement('div');
  ctl.id = 'mygo-fw-ctl';
  ctl.innerHTML =
    '<div id="mygo-fw-pop" role="dialog" aria-label="' + (L.dialogAria || 'Fireworks Settings') + '">' +
      '<div class="fw-top-toggles" title="' + (L.toggleHint || 'Click text to toggle') + '">' +
        '<button type="button" class="fw-text-toggle" id="fw-enable-btn"><span class="fw-t-dot"></span><span>' + (L.title || 'Fireworks') + '</span></button>' +
        '<button type="button" class="fw-text-toggle" id="fw-text-btn"><span class="fw-t-dot"></span><span>' + (L.textLabel || 'Praise Text') + '</span></button>' +
      '</div>' +
      '<div class="fw-sec-label">' + (L.soundSec || 'Voice / Sound') + '</div>' +
      '<div class="fw-voice-grid">' +
        '<button type="button" class="fw-btn fw-snd" data-snd="voice_zh">' + (L.snd_voice_zh || 'CN Voice') + '</button>' +
        '<button type="button" class="fw-btn fw-snd" data-snd="voice_en">' + (L.snd_voice_en || 'EN Voice') + '</button>' +
      '</div>' +
      '<div class="fw-sfx-grid">' +
        '<button type="button" class="fw-btn fw-snd" data-snd="chime">' + (L.snd_chime || 'Chime') + '</button>' +
        '<button type="button" class="fw-btn fw-snd" data-snd="firework">' + (L.snd_firework || 'Burst') + '</button>' +
        '<button type="button" class="fw-btn fw-snd" data-snd="mute">' + (L.snd_mute || 'Mute') + '</button>' +
      '</div>' +
      '<div class="fw-sec-label">' + (L.triggerSec || 'Trigger') + '</div>' +
      '<div class="fw-mode-grid">' +
        '<button type="button" class="fw-btn fw-mode" data-mode="smart">' + (L.mode_smart || 'Good / Easy') + '</button>' +
        '<button type="button" class="fw-btn fw-mode" data-mode="all">' + (L.mode_all || 'Every Answer') + '</button>' +
      '</div>' +
      '<div class="fw-sec-label">' + (L.eggSec || 'Easter Egg') + '</div>' +
      '<div class="fw-egg-grid">' +
        '<button type="button" class="fw-btn fw-egg" data-egg="zh">' + (L.egg_zh || '中文') + '</button>' +
        '<button type="button" class="fw-btn fw-egg" data-egg="en">' + (L.egg_en || 'English') + '</button>' +
      '</div>' +
      '<div class="fw-vol-wrap">' +
        '<span style="opacity:0.7;">' + (L.volume || 'Vol') + '</span>' +
        '<input type="range" id="fw-vol-slider" min="0" max="100" value="70">' +
        '<span id="fw-vol-txt" style="min-width:30px;text-align:right;font-variant-numeric:tabular-nums;">70%</span>' +
      '</div>' +
      '<button type="button" class="fw-btn" id="fw-custom-voices-btn" style="width:100% !important;margin-top:6px !important;">' + (L.customVoicesBtn || 'Custom Voice Folder') + '</button>' +
    '</div>' +
    '<div id="mygo-fw-pill">' +
      '<button type="button" class="fw-pill-fire" id="mygo-fw-fire" title="' + (L.pillFireTitle || 'Launch fireworks') + '"><span class="fw-dot"></span><span>' + (L.pillText || 'Fireworks') + '</span></button>' +
      '<span class="fw-pill-sep" aria-hidden="true"></span>' +
      '<button type="button" class="fw-pill-gear" id="mygo-fw-gear" title="' + (L.pillGearTitle || 'Settings') + '" aria-label="' + (L.pillGearTitle || 'Settings') + '">' +
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
          '<circle cx="12" cy="12" r="3"></circle>' +
          '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>' +
        '</svg>' +
      '</button>' +
    '</div>';
  document.body.appendChild(ctl);

  var pill = document.getElementById('mygo-fw-pill');
  var fireBtn = document.getElementById('mygo-fw-fire');
  var gearBtn = document.getElementById('mygo-fw-gear');
  var pop = document.getElementById('mygo-fw-pop');
  var enableBtn = document.getElementById('fw-enable-btn');
  var textBtn = document.getElementById('fw-text-btn');
  var volSlider = document.getElementById('fw-vol-slider');
  var volTxt = document.getElementById('fw-vol-txt');

  function syncUI() {{
    pill.classList.toggle('off', !prefs.enabled);
    enableBtn.classList.toggle('on', prefs.enabled);
    enableBtn.setAttribute('aria-pressed', prefs.enabled ? 'true' : 'false');
    if (textBtn) {{
      textBtn.classList.toggle('on', prefs.textEnabled);
      textBtn.setAttribute('aria-pressed', prefs.textEnabled ? 'true' : 'false');
    }}
    Array.prototype.forEach.call(ctl.querySelectorAll('.fw-snd'), function(b) {{
      b.classList.toggle('on', b.dataset.snd === prefs.sound);
    }});
    Array.prototype.forEach.call(ctl.querySelectorAll('.fw-mode'), function(b) {{
      b.classList.toggle('on', b.dataset.mode === prefs.mode);
    }});
    Array.prototype.forEach.call(ctl.querySelectorAll('.fw-egg'), function(b) {{
      b.classList.toggle('on', b.dataset.egg === prefs.eggLang);
    }});
    volSlider.value = prefs.volume;
    volTxt.textContent = prefs.volume + '%';
  }}
  syncUI();

  window.__mygoFireworksSyncCfg = function(nextCfg) {{
    if (!nextCfg) return;
    prefs.enabled = !!nextCfg.enabled;
    prefs.textEnabled = nextCfg.textEnabled !== false;
    prefs.sound = (nextCfg.sound && VALID_SND[nextCfg.sound]) ? nextCfg.sound : prefs.sound;
    prefs.volume = typeof nextCfg.volume === 'number' ? nextCfg.volume : prefs.volume;
    prefs.mode = nextCfg.mode || prefs.mode;
    if (nextCfg.eggLang === 'zh' || nextCfg.eggLang === 'en') prefs.eggLang = nextCfg.eggLang;
    syncUI();
  }};

  var fireClickCount = 0;
  var fireClickTimer = null;
  var eggSettleTimer = null;
  var spamLocked = false;
  var lastEggAt = 0;
  fireBtn.addEventListener('click', function(e) {{
    e.stopPropagation();
    fireClickCount += 1;
    if (fireClickTimer) clearTimeout(fireClickTimer);
    if (eggSettleTimer) {{
      clearTimeout(eggSettleTimer);
      eggSettleTimer = null;
    }}
    if (fireClickCount >= 4) {{
      spamLocked = true;
    }}
    fireClickTimer = setTimeout(function() {{
      fireClickCount = 0;
      spamLocked = false;
      fireClickTimer = null;
    }}, 1100);

    if (!spamLocked && fireClickCount === 3 && (Date.now() - lastEggAt > 6000)) {{
      eggSettleTimer = setTimeout(function() {{
        eggSettleTimer = null;
        if (!spamLocked && fireClickCount === 3) {{
          fireClickCount = 0;
          lastEggAt = Date.now();
          triggerTextFirework();
        }}
      }}, 300);
    }}
    triggerFirework(4, 5, true);
  }});
  gearBtn.addEventListener('click', function(e) {{
    e.stopPropagation();
    pop.classList.toggle('open');
  }});
  pop.addEventListener('click', function(e) {{ e.stopPropagation(); }});
  document.addEventListener('click', function() {{ pop.classList.remove('open'); }});

  enableBtn.addEventListener('click', function() {{
    prefs.enabled = !prefs.enabled;
    syncUI();
    persistPrefs();
  }});
  if (textBtn) {{
    textBtn.addEventListener('click', function() {{
      prefs.textEnabled = !prefs.textEnabled;
      if (!prefs.textEnabled) {{
        toast.classList.remove('whisper');
        toast.innerHTML = '';
      }}
      syncUI();
      persistPrefs();
    }});
  }}
  Array.prototype.forEach.call(ctl.querySelectorAll('.fw-snd'), function(b) {{
    b.addEventListener('click', function() {{
      prefs.sound = b.dataset.snd;
      syncUI();
      persistPrefs();
      playSound(prefs.sound, 3, 1, true);
    }});
  }});
  Array.prototype.forEach.call(ctl.querySelectorAll('.fw-mode'), function(b) {{
    b.addEventListener('click', function() {{
      prefs.mode = b.dataset.mode;
      syncUI();
      persistPrefs();
    }});
  }});
  Array.prototype.forEach.call(ctl.querySelectorAll('.fw-egg'), function(b) {{
    b.addEventListener('click', function() {{
      prefs.eggLang = b.dataset.egg;
      syncUI();
      persistPrefs();
    }});
  }});
  volSlider.addEventListener('input', function() {{
    prefs.volume = +this.value;
    volTxt.textContent = prefs.volume + '%';
  }});
  volSlider.addEventListener('change', function() {{
    prefs.volume = +this.value;
    persistPrefs();
    playSound(prefs.sound, 3, 1, true);
  }});
  var customVoicesBtn = document.getElementById('fw-custom-voices-btn');
  if (customVoicesBtn) {{
    customVoicesBtn.addEventListener('click', function() {{
      if (window.pycmd) {{
        try {{ window.pycmd('pycmd:synapsepro:mygo_fw_open_voices'); }} catch (e) {{}}
      }}
    }});
  }}

  /* ── Web Audio Sound Synths (Chime & Firework) + Python Spoken Voice Bridge ── */
  var audioCtx = null;
  function getAudioCtx() {{
    if (!audioCtx) {{
      var AC = window.AudioContext || window.webkitAudioContext;
      if (AC) audioCtx = new AC();
    }}
    if (audioCtx && audioCtx.state === 'suspended') {{
      audioCtx.resume().catch(function() {{}});
    }}
    return audioCtx;
  }}

  function playTone(ac, freq, type, startTime, dur, peakGain, endFreq) {{
    var osc = ac.createOscillator();
    var gain = ac.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, startTime);
    if (endFreq) {{
      osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), startTime + dur);
    }}
    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, peakGain), startTime + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);
    osc.connect(gain);
    gain.connect(ac.destination);
    osc.start(startTime);
    osc.stop(startTime + dur + 0.02);
  }}

  function playNoiseBurst(ac, startTime, dur, filterFreq, qVal, peakGain, bandType) {{
    var len = Math.max(1, Math.floor(ac.sampleRate * dur));
    var buf = ac.createBuffer(1, len, ac.sampleRate);
    var data = buf.getChannelData(0);
    for (var i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    var src = ac.createBufferSource();
    src.buffer = buf;
    var flt = ac.createBiquadFilter();
    flt.type = bandType || 'bandpass';
    flt.frequency.setValueAtTime(filterFreq, startTime);
    flt.Q.setValueAtTime(qVal || 1.2, startTime);
    var gain = ac.createGain();
    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, peakGain), startTime + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);
    src.connect(flt);
    flt.connect(gain);
    gain.connect(ac.destination);
    src.start(startTime);
    src.stop(startTime + dur + 0.02);
  }}

  function playSound(pack, ease, combo, fromPreview) {{
    if (pack === 'mute' || prefs.volume <= 0) return;
    if (pack === 'voice_zh' || pack === 'voice_en') {{
      if (fromPreview && window.pycmd) {{
        try {{
          window.pycmd('pycmd:synapsepro:mygo_fw_speak:' + JSON.stringify({{
            sound: pack, ease: ease, combo: combo, volume: prefs.volume
          }}));
        }} catch (e) {{}}
      }}
      return;
    }}
    var ac = getAudioCtx();
    if (!ac) return;
    var vol = (prefs.volume / 100) * 0.24;
    var now = ac.currentTime + 0.01;
    var lift = ease === 4 ? 1.122 : (ease === 1 ? 0.89 : 1.0);

    if (pack === 'chime') {{
      var notes = ease === 1 ? [440, 523.25] : [587.33 * lift, 783.99 * lift, 1046.5 * lift];
      for (var i = 0; i < notes.length; i++) {{
        playTone(ac, notes[i], 'sine', now + i * 0.07, 0.55, vol * 0.8);
        playTone(ac, notes[i] * 2.0, 'triangle', now + i * 0.07, 0.28, vol * 0.18);
      }}
    }} else if (pack === 'firework') {{
      playNoiseBurst(ac, now, 0.22, 950 * lift, 1.5, vol * 0.55, 'bandpass');
      playTone(ac, 140 * lift, 'sine', now + 0.16, 0.28, vol * 0.9, 48);
      playNoiseBurst(ac, now + 0.17, 0.42, 2600, 0.8, vol * 0.75, 'highpass');
      if (ease >= 3 || combo >= 3) {{
        playNoiseBurst(ac, now + 0.30, 0.28, 3400, 1.0, vol * 0.45, 'highpass');
      }}
    }}
  }}

  /* ── Canvas Fireworks Physics (0% CPU when idle) ── */
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var dpr = Math.min(window.devicePixelRatio || 1, 1.5);
  var vw = 1, vh = 1;
  function resize() {{
    vw = Math.max(1, window.innerWidth);
    vh = Math.max(1, window.innerHeight);
    canvas.width = Math.round(vw * dpr);
    canvas.height = Math.round(vh * dpr);
    if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }}
  resize();
  window.addEventListener('resize', resize, {{ passive: true }});

  var rockets = [];
  var particles = [];
  var rings = [];
  var rafId = 0;
  var lastT = 0;

  function isNightMode() {{
    return document.documentElement.classList.contains('night-mode') ||
           document.body.classList.contains('nightMode') ||
           document.body.classList.contains('night_mode');
  }}

  var DAY_PALETTE = [
    '#C68B2C',
    '#C85A4A',
    '#3F875D',
    '#3D6FA6',
    '#9B5EA8',
    'rgb(' + cfg.rgb[0] + ',' + cfg.rgb[1] + ',' + cfg.rgb[2] + ')'
  ];
  var NIGHT_PALETTE = [
    '#F5D58A',
    '#FF70A6',
    '#8FD4A4',
    '#6BC5F0',
    '#FFB35C',
    '#C77DFF'
  ];
  function getPalette() {{
    return isNightMode() ? NIGHT_PALETTE : DAY_PALETTE;
  }}

  function spawnBurst(x, y, count, speedScale) {{
    var pal = getPalette();
    var baseColor = pal[Math.floor(Math.random() * pal.length)];
    var altColor = pal[Math.floor(Math.random() * pal.length)];
    for (var i = 0; i < count; i++) {{
      var ang = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.22;
      var spd = (110 + Math.random() * 190) * speedScale;
      particles.push({{
        x: x, y: y,
        px: x, py: y,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 24,
        r: 1.6 + Math.random() * 1.9,
        life: 1.0,
        decay: 0.72 + Math.random() * 0.45,
        color: i % 3 === 0 ? altColor : baseColor,
        twinkle: Math.random() * Math.PI * 2
      }});
    }}
  }}

  function sampleTextPoints(text) {{
    var off = document.createElement('canvas');
    var octx = off.getContext('2d');
    if (!octx) return [];
    var isZh = /[\u4e00-\u9fff]/.test(text);
    var fontPx = isZh ? 116 : 92;
    var zhFonts = [
      '"Xingkai SC", "STXingkai", "Kaiti SC", "STKaiti", cursive, serif',
      '"Kaiti SC", "STKaiti", "Xingkai SC", "Hiragino Maru Gothic ProN", serif',
      '"Yuanti SC", "Hiragino Maru Gothic ProN", "Xingkai SC", sans-serif'
    ];
    var enFonts = [
      'italic 700 ' + fontPx + 'px "Apple Chancery", "Snell Roundhand", "Brush Script MT", cursive, serif',
      'italic 700 ' + fontPx + 'px "Snell Roundhand", "Apple Chancery", "Georgia", cursive, serif',
      '700 ' + fontPx + 'px "Georgia", "Palatino", "Times New Roman", serif'
    ];
    var fontStr = isZh
      ? ('600 ' + fontPx + 'px ' + pick(zhFonts))
      : pick(enFonts);
    octx.font = fontStr;
    var tw = Math.max(80, Math.ceil(octx.measureText(text).width) + 40);
    var th = Math.ceil(fontPx * 1.48);
    off.width = tw;
    off.height = th;
    octx.font = fontStr;
    octx.fillStyle = '#ffffff';
    octx.textAlign = 'center';
    octx.textBaseline = 'middle';
    octx.fillText(text, tw / 2, th / 2);
    var data = octx.getImageData(0, 0, tw, th).data;
    var step = tw > 760 ? 5 : (tw > 520 ? 4 : 3);
    var scale = Math.min(2.35, (vw * 0.84) / tw, (vh * 0.34) / th);
    var shape = pick(['arch', 'wave', 'tilt', 'smile']);
    var amp = Math.min(88, vh * 0.13);
    var pts = [];
    for (var y = 0; y < th; y += step) {{
      for (var x = 0; x < tw; x += step) {{
        if (data[(y * tw + x) * 4 + 3] > 120) {{
          var nx = x / tw;
          var u = (nx - 0.5) * 2.0;
          var offsetY = 0;
          if (shape === 'arch') {{
            offsetY = -(1.0 - u * u) * amp + amp * 0.42;
          }} else if (shape === 'wave') {{
            offsetY = -Math.sin(u * Math.PI * 1.15) * (amp * 0.58);
          }} else if (shape === 'tilt') {{
            offsetY = -u * (amp * 0.65);
          }} else {{
            offsetY = (1.0 - u * u) * (amp * 0.65) - amp * 0.28;
          }}
          pts.push({{
            dx: (x - tw / 2) * scale,
            dy: (y - th / 2) * scale + offsetY,
            nx: nx
          }});
        }}
      }}
    }}
    return pts;
  }}

  function spawnTextBurst(cx, cy, text) {{
    var basePal = getPalette();
    var night = isNightMode();
    var themes = night ? [
      basePal,
      ['#F5D58A', '#FFB35C', '#FF70A6', '#F5D58A'],
      ['#8FD4A4', '#6BC5F0', '#C77DFF', '#8FD4A4'],
      ['#FF70A6', '#C77DFF', '#6BC5F0', '#F5D58A']
    ] : [
      basePal,
      ['#C68B2C', '#C85A4A', '#B5486A', '#C68B2C'],
      ['#3F875D', '#3D6FA6', '#2B8A8A', '#3F875D'],
      ['#9B5EA8', '#C85A4A', '#C68B2C', '#3D6FA6']
    ];
    var pal = pick(themes);
    var pts = sampleTextPoints(text);
    rings.push({{
      x: cx, y: cy,
      r: 8,
      maxR: Math.min(vw, vh) * 0.34,
      life: 1.0,
      color: pal[0]
    }});
    spawnBurst(cx, cy, 44, 1.15);
    for (var i = 0; i < pts.length; i++) {{
      var pt = pts[i];
      var colIdx = Math.floor(pt.nx * pal.length) % pal.length;
      var col = pal[colIdx];
      var ang = Math.random() * Math.PI * 2;
      var drift = 16 + Math.random() * 28;
      particles.push({{
        x: cx, y: cy,
        px: cx, py: cy,
        cx: cx, cy: cy,
        tx: cx + pt.dx,
        ty: cy + pt.dy,
        vx: Math.cos(ang) * drift,
        vy: Math.sin(ang) * drift - 14,
        r: 1.95 + Math.random() * 1.05,
        life: 1.45 + Math.random() * 0.55,
        hold: 2.85 + pt.nx * 0.55 + Math.random() * 0.35,
        isText: true,
        released: false,
        decay: 0.65 + Math.random() * 0.35,
        color: col,
        twinkle: Math.random() * Math.PI * 2
      }});
    }}
  }}

  function spawnRocket(targetX, targetY, count, speedScale, textMsg) {{
    var pal = getPalette();
    rockets.push({{
      x: targetX + (Math.random() - 0.5) * 50,
      y: vh - 20,
      tx: targetX,
      ty: targetY,
      vx: (Math.random() - 0.5) * 40,
      vy: -(480 + Math.random() * 180),
      count: count,
      speedScale: speedScale,
      textMsg: textMsg || '',
      color: pal[Math.floor(Math.random() * pal.length)]
    }});
  }}

  function tick(now) {{
    var dt = Math.min(0.04, Math.max(0.001, (now - (lastT || now)) / 1000));
    lastT = now;
    if (!ctx) {{ rafId = 0; return; }}
    ctx.clearRect(0, 0, vw, vh);
    var night = isNightMode();
    ctx.save();
    if (night) ctx.globalCompositeOperation = 'lighter';

    for (var rIdx = rockets.length - 1; rIdx >= 0; rIdx--) {{
      var rk = rockets[rIdx];
      var ox = rk.x, oy = rk.y;
      rk.x += (rk.tx - rk.x) * Math.min(1, dt * 4.5);
      rk.y += rk.vy * dt;
      rk.vy += 260 * dt;
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.lineTo(rk.x, rk.y);
      ctx.strokeStyle = rk.color;
      ctx.lineWidth = 2.2;
      ctx.stroke();
      if (rk.y <= rk.ty || rk.vy >= -40) {{
        if (rk.textMsg) spawnTextBurst(rk.x, rk.y, rk.textMsg);
        else spawnBurst(rk.x, rk.y, rk.count, rk.speedScale);
        rockets.splice(rIdx, 1);
      }}
    }}

    for (var rgIdx = rings.length - 1; rgIdx >= 0; rgIdx--) {{
      var rg = rings[rgIdx];
      rg.r += (rg.maxR - rg.r) * Math.min(1, dt * 5.5);
      rg.life -= dt * 1.45;
      if (rg.life <= 0) {{ rings.splice(rgIdx, 1); continue; }}
      ctx.globalAlpha = Math.max(0, rg.life) * 0.42;
      ctx.strokeStyle = rg.color;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.arc(rg.x, rg.y, rg.r, 0, Math.PI * 2);
      ctx.stroke();
    }}

    for (var i = particles.length - 1; i >= 0; i--) {{
      var p = particles[i];
      p.px = p.x; p.py = p.y;
      if (p.isText && p.hold > 0) {{
        p.hold -= dt;
        var easeT = Math.min(1, dt * 9.5);
        p.x += (p.tx - p.x) * easeT + Math.sin(now * 0.009 + p.twinkle) * 0.16;
        p.y += (p.ty - p.y) * easeT + Math.cos(now * 0.009 + p.twinkle) * 0.12;
      }} else if (p.isText) {{
        /* Willow/Kamuro waterfall cascade: outward arc + glowing falling spark trails */
        if (!p.released) {{
          p.released = true;
          p.vx = (p.tx - p.cx) * 0.24 + (Math.random() - 0.5) * 38;
          p.vy = -14 + Math.random() * 28;
        }}
        p.vx *= Math.pow(0.46, dt);
        p.vy *= Math.pow(0.52, dt);
        p.vy += 170 * dt;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.life -= p.decay * dt;
      }} else {{
        p.vx *= Math.pow(0.28, dt);
        p.vy *= Math.pow(0.28, dt);
        p.vy += 175 * dt;
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.life -= p.decay * dt;
      }}
      if (p.life <= 0) {{ particles.splice(i, 1); continue; }}
      var twinkleWave = (p.isText && p.released)
        ? (0.52 + 0.48 * Math.sin(now * 0.034 + p.twinkle))
        : (0.76 + 0.24 * Math.sin(now * 0.02 + p.twinkle));
      var alpha = Math.max(0, Math.min(1, p.life)) * twinkleWave;
      if (p.isText) {{
        if (p.released) {{
          ctx.globalAlpha = alpha * 0.65;
          ctx.strokeStyle = p.color;
          ctx.lineWidth = p.r * 0.95;
          ctx.beginPath();
          ctx.moveTo(p.px, p.py);
          ctx.lineTo(p.x, p.y);
          ctx.stroke();
        }}
        ctx.globalAlpha = alpha * 0.24;
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r * 2.0, 0, Math.PI * 2);
        ctx.fill();
      }} else {{
        ctx.globalAlpha = alpha * 0.55;
        ctx.strokeStyle = p.color;
        ctx.lineWidth = p.r * 0.9;
        ctx.beginPath();
        ctx.moveTo(p.px, p.py);
        ctx.lineTo(p.x, p.y);
        ctx.stroke();
      }}

      ctx.globalAlpha = alpha;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }}
    ctx.restore();
    ctx.globalAlpha = 1.0;

    if (rockets.length > 0 || particles.length > 0 || rings.length > 0) {{
      rafId = requestAnimationFrame(tick);
    }} else {{
      rafId = 0;
      ctx.clearRect(0, 0, vw, vh);
    }}
  }}

  function ensureLoop() {{
    if (!rafId) {{
      lastT = performance.now();
      rafId = requestAnimationFrame(tick);
    }}
  }}

  var PHRASES_GOOD = P.good || ['Awesome job!'];
  var PHRASES_EASY = P.easy || ['You are amazing!'];
  var PHRASES_HARD = P.hard || ['Keep going!'];
  var PHRASES_AGAIN = P.again || ['Try again, you have got this!'];

  var toastTimer = null;
  function showToast(msg, combo, durMs) {{
    if (!prefs.textEnabled) {{
      toast.classList.remove('whisper');
      toast.innerHTML = '';
      return;
    }}
    var comboHtml = combo >= 3 ? '<span class="fw-combo">' + (L.streakPrefix || 'Streak ') + combo + '</span>' : '';
    toast.classList.remove('whisper');
    toast.innerHTML = '<span class="fw-spark">✦</span><span>' + msg + '</span>' + comboHtml;
    void toast.offsetWidth;
    toast.classList.add('whisper');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function() {{
      toast.classList.remove('whisper');
    }}, durMs || 1100);
  }}

  function pick(arr) {{
    return arr[Math.floor(Math.random() * arr.length)];
  }}

  var EGG_ZH = [
    '你比烟花更耀眼',
    '漫天星光 只为你亮',
    '哇！隐藏烟花解锁',
    '连星星都在为你鼓掌',
    '这一刻 属于你的高光',
    '太强了 学习天花板',
    '知识宇宙 为你绽放',
    '今日份心动烟花 ✦'
  ];
  var EGG_EN = [
    'SURPRISE! YOU SHINE',
    'WRITTEN IN THE STARS',
    'SECRET UNLOCKED ★',
    'THE SKY APPLAUDS YOU',
    'BRIGHTER THAN FIREWORKS',
    'MAIN CHARACTER MOMENT',
    'PURE MAGIC ★',
    'UNSTOPPABLE GENIUS'
  ];

  function triggerTextFirework(comboCount, fromReview) {{
    var msg = pick(prefs.eggLang === 'en' ? EGG_EN : EGG_ZH);
    showToast('✦ ' + msg, comboCount || 5, 3200);
    playSound(fromReview ? (prefs.sound === 'mute' ? 'mute' : prefs.sound) : (prefs.sound === 'mute' ? 'mute' : 'firework'), 4, comboCount || 5, !fromReview);
    if (reduced) return;
    spawnRocket(vw * 0.5, vh * 0.36, 48, 1.05, msg);
    setTimeout(function() {{
      spawnRocket(vw * 0.16, vh * 0.22, 30, 0.92);
      spawnRocket(vw * 0.84, vh * 0.22, 30, 0.92);
      ensureLoop();
    }}, 150);
    setTimeout(function() {{
      spawnRocket(vw * 0.22, vh * 0.48, 24, 0.82);
      spawnRocket(vw * 0.78, vh * 0.48, 24, 0.82);
      ensureLoop();
    }}, 420);
    ensureLoop();
  }}

  function triggerFirework(ease, combo, force) {{
    if (!prefs.enabled && !force) return;
    var e = Number(ease) || 3;
    var c = Number(combo) || 0;
    if (!force && c >= 8 && c % 8 === 0) {{
      triggerTextFirework(c, true);
      return;
    }}
    var fullBurst = (prefs.mode === 'all') || (e >= 3) || !!force;

    if (e === 4) showToast(pick(PHRASES_EASY), c);
    else if (e === 3) showToast(c > 0 && c % 5 === 0 ? (L.milestoneTpl || '{{n}} in a row!').replace('{{n}}', String(c)) : pick(PHRASES_GOOD), c);
    else if (e === 2) showToast(pick(PHRASES_HARD), 0);
    else showToast(pick(PHRASES_AGAIN), 0);

    playSound(prefs.sound, e, c, !!force);

    if (reduced) return;
    if (fullBurst) {{
      var bursts = e === 4 ? 3 : (c > 0 && c % 5 === 0 ? 3 : 2);
      for (var b = 0; b < bursts; b++) {{
        (function(idx) {{
          setTimeout(function() {{
            var tx = vw * (0.22 + Math.random() * 0.56);
            var ty = vh * (0.16 + Math.random() * 0.26);
            spawnRocket(tx, ty, e === 4 ? 46 : 36, e === 4 ? 1.08 : 0.95);
            ensureLoop();
          }}, idx * 140);
        }})(b);
      }}
    }} else {{
      spawnBurst(vw * 0.5, vh * 0.72, 14, 0.52);
      ensureLoop();
    }}
  }}

  window.__mygoFirework = function(ease, combo) {{
    triggerFirework(ease, combo, false);
  }};
}})({cfg});
</script>"""


def on_answer_card(reviewer: Any, card: Any, ease: int, settings: Dict[str, Any]) -> None:
    """Trigger celebratory fireworks, whisper text, & spoken praise on Reviewer answer."""
    global _combo_count
    if ease in (3, 4):
        _combo_count += 1
    elif ease == 1:
        _combo_count = 0

    if not settings.get("mygo_stage_enabled", True):
        return
    if not settings.get("mygo_fireworks_enabled", True):
        return

    sound = _normalize_sound(settings.get("mygo_fireworks_sound", "chime"), is_zh_lang(settings))
    if sound in ("voice_zh", "voice_en"):
        speak_encouragement(
            sound,
            int(ease),
            int(_combo_count),
            int(settings.get("mygo_fireworks_volume", 70) or 70),
        )

    web = getattr(reviewer, "web", None)
    if web is None:
        return
    try:
        web.eval(f"window.__mygoFirework && window.__mygoFirework({int(ease)}, {int(_combo_count)});")
    except Exception as exc:
        print(f"SynapsePro: MyGo fireworks eval failed: {exc}")
