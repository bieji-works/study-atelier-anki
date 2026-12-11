# -*- coding: utf-8 -*-
"""
Endel Focus Pod
===============

Floating, persistent Focus & Generative Soundscape Pod synchronized with Anki's
Pomodoro timer and (optionally) the native macOS `/Applications/Endel.app` client.

Closing the Pod hides it without tearing down the QWebEngineView so the built-in
Web Audio soundscape keeps playing uninterrupted while the user reviews cards.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, Optional

from . import constants, endel_bridge

_pod_window: Optional["EndelFocusPodDialog"] = None
_latest_state: Dict[str, Any] = {
    "state": constants.STATE_IDLE,
    "time_remaining": constants.DEFAULT_POMODORO_CONFIG["work_minutes"] * 60,
    "total_duration": constants.DEFAULT_POMODORO_CONFIG["work_minutes"] * 60,
    "is_active": False,
    "is_break": False,
    "work_minutes": constants.DEFAULT_POMODORO_CONFIG["work_minutes"],
}

_has_webengine = False
try:
    from aqt import mw
    from aqt.qt import QDialog, QVBoxLayout, QLabel, QUrl, Qt, QPoint, QColor, QGuiApplication
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    _has_webengine = True
except ImportError:
    mw = None
    QDialog = object
    QWebEngineView = QWebEnginePage = QWebEngineProfile = QWebEngineSettings = object  # type: ignore

try:
    from .theme import dialog_palette as _palette
except ImportError:
    def _palette(night): return {}  # type: ignore

try:
    from .locales import get_effective_language
except ImportError:
    def get_effective_language() -> str: return "en"


POD_HTML_FILENAME = "endel_focus_pod.html"
POD_PREFIX = "SYNAPSEPRO_POD:"


def _is_night() -> bool:
    try:
        return bool(mw and hasattr(mw, "pm") and mw.pm.night_mode())
    except Exception:
        return False


def _theme_payload() -> Dict[str, Any]:
    night = _is_night()
    c = _palette(night) or {}
    accent = (c.get("blue_accent") if night else c.get("blue")) or ("#8FD4A4" if night else "#619971")
    accent_bright = c.get("blue_bright") or accent
    hx = accent.lstrip("#")
    try:
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    except Exception:
        r, g, b = (143, 212, 164) if night else (97, 153, 113)
    return {
        "isDark": night,
        "bg": "#14161B" if night else "#F6F3EB",
        "surface": "#1C1F26" if night else "#FFFDF8",
        "text": c.get("text") or ("#ECECE8" if night else "#222521"),
        "text_muted": c.get("text_muted") or ("#9A9BA3" if night else "#6C7068"),
        "border": "rgba(255, 255, 255, 0.11)" if night else "rgba(140, 134, 120, 0.22)",
        "accent": accent,
        "accentBright": accent_bright,
        "accentSoft": f"rgba({r}, {g}, {b}, {0.18 if night else 0.14})",
    }


def _get_pkg():
    return sys.modules.get(__package__)


def _read_sound_prefs() -> Dict[str, Any]:
    mode = "focus"
    vol = 55
    follow = True
    try:
        pkg = _get_pkg()
        st = getattr(pkg, "addon_settings", None)
        if isinstance(st, dict):
            mode = str(st.get("endel_sound_mode", "focus") or "focus")
            vol = int(st.get("endel_sound_volume", 55))
            follow = bool(st.get("endel_sound_follow", True))
    except Exception:
        pass
    if mode not in ("focus", "study", "deep", "relax"):
        mode = "focus"
    vol = max(0, min(100, vol))
    return {"mode": mode, "volume": vol, "follow": follow}


def _save_sound_prefs(mode: Optional[str] = None, volume: Optional[int] = None, follow: Optional[bool] = None) -> None:
    try:
        pkg = _get_pkg()
        st = getattr(pkg, "addon_settings", None)
        if not isinstance(st, dict):
            return
        if mode is not None and mode in ("focus", "study", "deep", "relax"):
            st["endel_sound_mode"] = mode
        if volume is not None:
            st["endel_sound_volume"] = max(0, min(100, int(volume)))
        if follow is not None:
            st["endel_sound_follow"] = bool(follow)
        if callable(getattr(pkg, "save_addon_settings", None)):
            pkg.save_addon_settings()
    except Exception as exc:
        print(f"SynapsePro Pod prefs save error: {exc}")


def _build_payload() -> Dict[str, Any]:
    from . import pomodoro
    prefs = _read_sound_prefs()
    rem = max(0, int(_latest_state.get("time_remaining", 1500)))
    tot = max(1, int(_latest_state.get("total_duration", 1500)))
    mins, secs = divmod(rem, 60)
    st = _latest_state.get("state", constants.STATE_IDLE)
    prog = max(0.0, min(1.0, (tot - min(tot, rem)) / float(tot)))
    return {
        "lang": "zh" if get_effective_language() == "zh" else "en",
        "isActive": bool(_latest_state.get("is_active", False)),
        "isBreak": bool(_latest_state.get("is_break", False)),
        "isPaused": st == constants.STATE_PAUSED,
        "progress": round(prog, 4),
        "timeText": f"{mins:02d}:{secs:02d}",
        "workMinutes": int(_latest_state.get("work_minutes", 25)),
        "endelSync": bool(getattr(pomodoro, "is_endel_sync_enabled", lambda: True)()),
        "soundMode": prefs["mode"],
        "soundVolume": prefs["volume"],
        "soundFollow": prefs["follow"],
        "endel": endel_bridge.get_status(),
        "theme": _theme_payload(),
    }


if _has_webengine:
    class _PodBridgePage(QWebEnginePage):
        def __init__(self, profile, parent, on_message):
            super().__init__(profile, parent)
            self._on_message = on_message

        def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
            if isinstance(message, str) and message.startswith(POD_PREFIX):
                raw = message[len(POD_PREFIX):]
                try:
                    data = json.loads(raw)
                except Exception:
                    return
                if callable(self._on_message):
                    self._on_message(data)
                return
            super().javaScriptConsoleMessage(level, message, lineNumber, sourceID)


class EndelFocusPodDialog(QDialog if _has_webengine else object):
    def __init__(self, parent=None):
        if not _has_webengine:
            return
        super().__init__(parent)
        self._allow_close = False
        self._ready = False
        self.setFixedSize(326, 488)
        self._update_window_title()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        prof = QWebEngineProfile.defaultProfile()
        self._view = QWebEngineView(self)
        self._page = _PodBridgePage(prof, self._view, self._handle_js_cmd)
        self._page.setBackgroundColor(QColor(_theme_payload()["bg"]))
        self._view.setPage(self._page)

        s = self._page.settings()
        for attr_name in ("LocalContentCanAccessFileUrls", "LocalContentCanAccessRemoteUrls", "PlaybackRequiresUserGesture"):
            attr = getattr(QWebEngineSettings.WebAttribute, attr_name, None)
            if attr is not None:
                val = False if attr_name == "PlaybackRequiresUserGesture" else True
                s.setAttribute(attr, val)

        html_path = os.path.join(constants.addon_path, POD_HTML_FILENAME)
        if os.path.isfile(html_path):
            self._view.setUrl(QUrl.fromLocalFile(html_path))
        else:
            lay.addWidget(QLabel("endel_focus_pod.html not found"))
            return
        lay.addWidget(self._view, 1)

    def _update_window_title(self):
        zh = get_effective_language() == "zh"
        self.setWindowTitle("Endel 专注声景舱" if zh else "Endel Focus Pod")

    def _handle_js_cmd(self, data: Dict[str, Any]) -> None:
        from . import pomodoro
        cmd = data.get("cmd")
        if cmd == "ready":
            self._ready = True
            self.push_state()
        elif cmd == "toggle_timer":
            pomodoro.start_pause_action()
        elif cmd == "reset_timer":
            pomodoro.reset_action()
        elif cmd == "skip_timer":
            pomodoro.skip_action()
        elif cmd == "set_minutes":
            mins = int(data.get("minutes", 25) or 25)
            if hasattr(pomodoro, "set_work_minutes_quick"):
                pomodoro.set_work_minutes_quick(mins)
        elif cmd == "toggle_endel_sync":
            enabled = bool(data.get("enabled", True))
            if hasattr(pomodoro, "set_endel_sync_enabled"):
                pomodoro.set_endel_sync_enabled(enabled)
        elif cmd == "open_endel":
            endel_bridge.open_endel(background=False)
        elif cmd == "open_accessibility":
            endel_bridge.open_accessibility_settings()
        elif cmd == "set_prefs":
            _save_sound_prefs(
                mode=data.get("mode"),
                volume=data.get("volume"),
                follow=data.get("follow"),
            )

    def push_state(self) -> None:
        if not self._ready or not hasattr(self, "_page"):
            return
        try:
            js = f"window.podUpdate && window.podUpdate({json.dumps(_build_payload())});"
            self._page.runJavaScript(js)
        except Exception as exc:
            print(f"SynapsePro Pod push_state error: {exc}")

    def push_theme(self) -> None:
        if not self._ready or not hasattr(self, "_page"):
            return
        try:
            self._update_window_title()
            t = _theme_payload()
            self._page.setBackgroundColor(QColor(t["bg"]))
            self._page.runJavaScript(f"window.applyTheme && window.applyTheme({json.dumps(t)});")
        except Exception:
            pass

    def closeEvent(self, event):
        if self._allow_close:
            try:
                if hasattr(self, "_page"):
                    self._page.runJavaScript("window.podStopAudio && window.podStopAudio();")
            except Exception:
                pass
            event.accept()
            return
        event.ignore()
        self.hide()


def _position_beside_anchor(win: "EndelFocusPodDialog", anchor_widget) -> None:
    if not anchor_widget or not mw:
        return
    try:
        global_pos = anchor_widget.mapToGlobal(QPoint(anchor_widget.width() + 10, -win.height() + anchor_widget.height() + 24))
        screen = anchor_widget.screen() or mw.screen() or QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = max(avail.left() + 8, min(global_pos.x(), avail.right() - win.width() - 8))
            y = max(avail.top() + 8, min(global_pos.y(), avail.bottom() - win.height() - 8))
            win.move(x, y)
    except Exception:
        pass


def toggle_pod(anchor_widget=None) -> None:
    global _pod_window
    if not _has_webengine or not mw:
        if endel_bridge.is_installed():
            endel_bridge.open_endel(background=False)
        return
    if _pod_window is None:
        _pod_window = EndelFocusPodDialog(mw)
    if _pod_window.isVisible():
        _pod_window.hide()
        return
    _position_beside_anchor(_pod_window, anchor_widget)
    _pod_window.show()
    _pod_window.raise_()
    _pod_window.activateWindow()
    _pod_window.push_theme()
    _pod_window.push_state()


def sync_pomodoro_state(
    state: str,
    time_remaining: int,
    total_duration: int,
    is_active: bool,
    is_break: bool,
    work_minutes: int,
) -> None:
    _latest_state.update({
        "state": state,
        "time_remaining": int(time_remaining),
        "total_duration": max(1, int(total_duration)),
        "is_active": bool(is_active),
        "is_break": bool(is_break),
        "work_minutes": int(work_minutes),
    })
    if _pod_window is not None:
        _pod_window.push_state()


def refresh_theme() -> None:
    if _pod_window is not None:
        _pod_window.push_theme()


def refresh_endel_status() -> None:
    if _pod_window is not None:
        _pod_window.push_state()


def cleanup() -> None:
    global _pod_window
    if _pod_window is not None:
        try:
            _pod_window._allow_close = True
            _pod_window.close()
            _pod_window.deleteLater()
        except Exception:
            pass
        _pod_window = None
