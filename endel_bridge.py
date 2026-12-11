# -*- coding: utf-8 -*-
"""
macOS Endel Client Bridge
=========================

Controls the native `/Applications/Endel.app` desktop client in sync with
Pomodoro Focus / Break transitions, without blocking the Anki UI thread.
Includes readiness polling, Accessibility permission detection, and status reporting.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional

_APP_PATHS = (
    "/Applications/Endel.app",
    os.path.expanduser("~/Applications/Endel.app"),
)

_lock = threading.Lock()
_permission_needed: bool = False
_last_error: str = ""
_permission_notified: bool = False


def is_installed() -> bool:
    if sys.platform != "darwin":
        return False
    return any(os.path.isdir(p) for p in _APP_PATHS)


def is_running() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        res = subprocess.run(
            ["pgrep", "-x", "Endel"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        return res.returncode == 0
    except Exception:
        return False


def open_endel(background: bool = False) -> None:
    if not is_installed():
        return
    try:
        cmd = ["open"]
        if background:
            cmd.append("-g")
        cmd.extend(["-a", "Endel"])
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        print(f"SynapsePro Endel open error: {exc}")


def open_accessibility_settings() -> None:
    """Open macOS System Settings -> Privacy & Security -> Accessibility."""
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen(
            ["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:
        print(f"SynapsePro Endel accessibility settings error: {exc}")


def get_status() -> Dict[str, Any]:
    with _lock:
        perm = _permission_needed
        err = _last_error
    return {
        "installed": is_installed(),
        "running": is_running(),
        "permission_needed": perm,
        "last_error": err,
    }


def _playback_applescript(target_item: str) -> str:
    """Idempotent AppleScript clicking Endel's Playback -> Play or Pause menu item."""
    safe_item = "Play" if target_item == "Play" else "Pause"
    other_item = "Pause" if safe_item == "Play" else "Play"
    return (
        'tell application "System Events"\n'
        '  if not (exists process "Endel") then return "NOT_RUNNING"\n'
        '  tell process "Endel"\n'
        '    if not (exists menu bar 1) then return "NO_MENU"\n'
        '    if not (exists menu bar item "Playback" of menu bar 1) then return "NO_MENU"\n'
        '    tell menu 1 of menu bar item "Playback" of menu bar 1\n'
        f'      if exists menu item "{safe_item}" then\n'
        f'        click menu item "{safe_item}"\n'
        '        return "OK"\n'
        f'      else if exists menu item "{other_item}" then\n'
        '        return "ALREADY"\n'
        '      else\n'
        '        return "NO_MENU"\n'
        '      end if\n'
        '    end tell\n'
        '  end tell\n'
        'end tell'
    )


def _is_accessibility_error(stderr_text: str) -> bool:
    low = (stderr_text or "").lower()
    return any(tok in low for tok in ("-1719", "-25211", "1002", "assistive", "not allowed", "accessibility"))


def _exec_script(script: str) -> tuple[str, str]:
    res = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
        timeout=4,
    )
    out = (res.stdout or "").strip()
    err = (res.stderr or "").strip()
    return out, err


def _run_sync(
    should_play: bool,
    on_permission_needed: Optional[Callable[[], None]] = None,
    on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> None:
    global _permission_needed, _last_error, _permission_notified
    notify_perm = False
    try:
        if should_play:
            if not is_running():
                open_endel(background=True)
            script = _playback_applescript("Play")
            max_attempts = 16
            out = ""
            err = ""
            for attempt in range(max_attempts):
                out, err = _exec_script(script)
                if _is_accessibility_error(err):
                    break
                if out in ("OK", "ALREADY"):
                    break
                if attempt < max_attempts - 1:
                    time.sleep(0.5)
        else:
            if not is_running():
                with _lock:
                    _last_error = ""
                if callable(on_done):
                    on_done(get_status())
                return
            script = _playback_applescript("Pause")
            out, err = _exec_script(script)

        if _is_accessibility_error(err):
            with _lock:
                _permission_needed = True
                _last_error = "accessibility"
                if not _permission_notified:
                    _permission_notified = True
                    notify_perm = True
        else:
            with _lock:
                _permission_needed = False
                _last_error = "" if out in ("OK", "ALREADY", "") else out
    except Exception as exc:
        with _lock:
            _last_error = str(exc)
        print(f"SynapsePro Endel sync error: {exc}")

    if notify_perm and callable(on_permission_needed):
        try:
            on_permission_needed()
        except Exception as exc:
            print(f"SynapsePro Endel permission callback error: {exc}")

    if callable(on_done):
        try:
            on_done(get_status())
        except Exception as exc:
            print(f"SynapsePro Endel done callback error: {exc}")


def sync_playback(
    should_play: bool,
    enabled: Optional[bool] = True,
    on_permission_needed: Optional[Callable[[], None]] = None,
    on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> None:
    """Asynchronously Play or Pause Endel.app when enabled and installed."""
    if not enabled or not is_installed():
        if callable(on_done):
            try:
                on_done(get_status())
            except Exception:
                pass
        return
    threading.Thread(
        target=_run_sync,
        args=(bool(should_play), on_permission_needed, on_done),
        daemon=True,
        name="SynapsePro-EndelSync",
    ).start()
