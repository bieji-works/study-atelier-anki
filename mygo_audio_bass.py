# -*- coding: utf-8 -*-
"""
SynapsePro × MyGo Audio Bass Bridge
===================================

Streams real-time macOS system-audio sub-bass energy (from ``bin/mygo_bass_tap``)
to the DeckBrowser / Overview WebGL fog & trailing-smoke shaders while staying
completely inactive during card Review.
"""

from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import threading
from typing import Any, Dict, Optional

try:
    from aqt import mw
    from aqt.qt import QTimer
except ImportError:
    mw = None  # type: ignore
    QTimer = None  # type: ignore

ACTIVE_STATES = ("deckBrowser", "overview", "review")
_BIN_PATH = os.path.join(os.path.dirname(__file__), "bin", "mygo_bass_tap")
_SWIFT_PATH = os.path.join(os.path.dirname(__file__), "mygo_bass_tap.swift")
_CACHE_BIN_PATH = os.path.expanduser("~/Library/Caches/StudyAtelier/mygo_bass_tap")

_lock = threading.Lock()
_proc: Optional[subprocess.Popen] = None
_reader_thread: Optional[threading.Thread] = None
_timer: Optional[Any] = None
_latest_bass: float = 0.0
_latest_punch: float = 0.0
_latest_status: str = "idle"
_permission_blocked: bool = False
_enabled: bool = True
_current_state: str = ""
_compile_attempted: bool = False


def _is_enabled(settings: Optional[Dict[str, Any]]) -> bool:
    if not settings:
        return True
    return bool(settings.get("mygo_stage_enabled", True) and settings.get("mygo_bass_enabled", True))


def _read_stdout(proc: subprocess.Popen) -> None:
    global _latest_bass, _latest_punch, _latest_status, _permission_blocked
    try:
        stdout = proc.stdout
        if stdout is None:
            return
        for raw in stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except Exception:
                continue
            b = max(0.0, min(1.0, float(data.get("b", 0.0) or 0.0)))
            p = max(0.0, min(1.0, float(data.get("p", 0.0) or 0.0)))
            st = str(data.get("s", "idle") or "idle")
            with _lock:
                if _proc is not proc:
                    break
                _latest_bass = b
                _latest_punch = p
                _latest_status = st
                if st == "permission":
                    _permission_blocked = True
    except Exception:
        pass


def _ensure_timer() -> None:
    global _timer
    if QTimer is None or mw is None:
        return
    if _timer is None:
        _timer = QTimer(mw)
        _timer.setInterval(33)
        _timer.timeout.connect(_push_to_webview)
    if not _timer.isActive():
        _timer.start()


def _stop_timer() -> None:
    global _timer
    if _timer is not None:
        try:
            _timer.stop()
        except Exception:
            pass


def _resolve_bin_path() -> Optional[str]:
    """Return an executable bass-tap binary path (bundled or locally compiled cache)."""
    if os.path.isfile(_BIN_PATH) and os.access(_BIN_PATH, os.X_OK):
        return _BIN_PATH
    if os.path.isfile(_CACHE_BIN_PATH) and os.access(_CACHE_BIN_PATH, os.X_OK):
        try:
            if not os.path.isfile(_SWIFT_PATH) or (
                os.path.getmtime(_CACHE_BIN_PATH) >= os.path.getmtime(_SWIFT_PATH)
            ):
                return _CACHE_BIN_PATH
        except OSError:
            return _CACHE_BIN_PATH
    return None


def _find_real_swiftc() -> Optional[str]:
    """Locate a real Xcode/CLT swiftc without invoking /usr/bin/swiftc (avoids CLT popup)."""
    if sys.platform != "darwin":
        return None
    try:
        res = subprocess.run(
            ["xcode-select", "-p"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode != 0:
            return None
        dev_dir = (res.stdout or "").strip()
        if not dev_dir or not os.path.isdir(dev_dir):
            return None
        candidates = (
            os.path.join(dev_dir, "usr", "bin", "swiftc"),
            os.path.join(dev_dir, "Toolchains", "XcodeDefault.xctoolchain", "usr", "bin", "swiftc"),
        )
        for cand in candidates:
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
    except Exception:
        pass
    return None


def _ensure_compiled_async() -> None:
    """Compile ``mygo_bass_tap.swift`` into ``_CACHE_BIN_PATH`` once in the background if CLT is present."""
    global _compile_attempted
    if sys.platform != "darwin" or not os.path.isfile(_SWIFT_PATH):
        return
    with _lock:
        if _compile_attempted:
            return
        _compile_attempted = True

    def _compile_worker() -> None:
        swiftc = _find_real_swiftc()
        if not swiftc:
            return
        cache_dir = os.path.dirname(_CACHE_BIN_PATH)
        tmp_path = f"{_CACHE_BIN_PATH}.tmp.{os.getpid()}"
        try:
            os.makedirs(cache_dir, exist_ok=True)
            res = subprocess.run(
                [
                    swiftc,
                    "-O",
                    "-framework", "CoreAudio",
                    "-framework", "AudioToolbox",
                    _SWIFT_PATH,
                    "-o", tmp_path,
                ],
                capture_output=True,
                text=True,
                timeout=45,
            )
            if res.returncode == 0 and os.path.isfile(tmp_path):
                os.chmod(tmp_path, 0o755)
                os.replace(tmp_path, _CACHE_BIN_PATH)
                if _enabled and _current_state in ACTIVE_STATES:
                    _start_proc()
            else:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass

    threading.Thread(target=_compile_worker, daemon=True).start()


def _start_proc() -> None:
    global _proc, _reader_thread, _latest_bass, _latest_punch, _latest_status
    if sys.platform != "darwin":
        return
    bin_path = _resolve_bin_path()
    if bin_path is None:
        _ensure_compiled_async()
        return
    with _lock:
        if _permission_blocked:
            return
        if _proc is not None and _proc.poll() is None:
            return
        _latest_bass = 0.0
        _latest_punch = 0.0
        _latest_status = "idle"
        try:
            proc = subprocess.Popen(
                [bin_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            _proc = proc
            t = threading.Thread(target=_read_stdout, args=(proc,), daemon=True)
            t.start()
            _reader_thread = t
        except Exception as exc:
            print(f"SynapsePro: mygo_bass_tap launch failed: {exc}")
            _proc = None


def _stop_proc() -> None:
    global _proc, _latest_bass, _latest_punch, _latest_status
    with _lock:
        proc = _proc
        _proc = None
        _latest_bass = 0.0
        _latest_punch = 0.0
        if not _permission_blocked:
            _latest_status = "idle"
    if proc is not None:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=0.4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def _push_to_webview() -> None:
    if not mw or not _enabled:
        return
    state = getattr(mw, "state", "")
    if state not in ACTIVE_STATES:
        return
    try:
        if not mw.isVisible() or mw.isMinimized():
            return
    except Exception:
        return

    web = getattr(mw, "web", None)
    if web is None:
        return

    with _lock:
        b = _latest_bass
        p = _latest_punch
        st = _latest_status

    try:
        web.eval(f"window.__mygoSetBass && window.__mygoSetBass({b:.3f}, {p:.3f}, {json.dumps(st)});")
    except Exception:
        pass


def sync_state(state: str, settings: Optional[Dict[str, Any]] = None) -> None:
    """Start or stop audio bass capture based on Anki state and settings."""
    global _enabled, _current_state
    _current_state = state or ""
    _enabled = _is_enabled(settings)

    if _enabled and _current_state in ACTIVE_STATES and sys.platform == "darwin":
        _start_proc()
        _ensure_timer()
    else:
        _stop_timer()
        _stop_proc()
        # Reset JS state cleanly if still on an active view when disabled
        if not _enabled and _current_state in ACTIVE_STATES and mw and getattr(mw, "web", None):
            try:
                mw.web.eval("window.__mygoSetBass && window.__mygoSetBass(0, 0, 'off');")
            except Exception:
                pass


def set_enabled(enabled: bool, settings: Optional[Dict[str, Any]] = None) -> None:
    """Toggle audio bass reactivity and reset any transient permission block on retry."""
    global _permission_blocked
    if enabled:
        _permission_blocked = False
    state = getattr(mw, "state", _current_state) if mw else _current_state
    sync_state(state, settings)


def open_permission_settings() -> None:
    """Open macOS System Settings -> Privacy -> System Audio Recording."""
    global _permission_blocked
    _permission_blocked = False
    if sys.platform != "darwin":
        return
    try:
        subprocess.Popen([
            "open",
            "x-apple.systempreferences:com.apple.preference.security?Privacy_AudioCapture",
        ])
    except Exception as exc:
        print(f"SynapsePro: could not open audio privacy settings: {exc}")


def stop() -> None:
    """Stop timer and terminate helper subprocess cleanly."""
    _stop_timer()
    _stop_proc()


atexit.register(stop)
