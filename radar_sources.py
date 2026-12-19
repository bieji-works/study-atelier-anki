# -*- coding: utf-8 -*-
"""
Study Atelier × Watchlist Radar Sources (Sip-Inspired True-Source Engine)
==========================================================================

Provides lightweight, lazy-imported true-source acquisition for Watchlist Radar:
1. Built-in QtWebEngine X login (captures `auth_token` + `ct0` cookies without
   touching system browsers, persists locally with 0600 permissions, verifies
   against X account settings, and enforces rate-limit / auth circuit breaking).
2. Sequential X GraphQL timeline + Bookmarks fetcher (with live queryId sync
   from twitter-openapi placeholder.json, 24h local cache, user-id cache, and
   exact tweet permalinks `https://x.com/<handle>/status/<id>`).
3. Smart open-source resolver: HTML `<link rel="alternate">` RSS/Atom
   autodiscovery (cached 7d), zero-auth Bluesky public XRPC feeds, V2EX/HN/GitHub/
   Substack URL normalization, and custom RSSHub shorthand (`rsshub:/...`).
"""

from __future__ import annotations

import copy
import datetime
import html as _html_mod
import json
import os
import random
import re
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple


_DATA_DIRNAME = "SynapsePro_Data"
_X_AUTH_FILE = "on_this_day_x_auth.json"
_X_GQL_CACHE_FILE = "x_gql_ops_cache.json"
_X_UID_CACHE_FILE = "x_user_id_cache.json"
_RSS_DISCOVER_CACHE_FILE = "rss_autodiscover_cache.json"

_X_WEB_BEARER = (
    "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
    "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)
_TWITTER_OPENAPI_PLACEHOLDER_URL = (
    "https://raw.githubusercontent.com/fa0311/twitter-openapi/refs/heads/main/src/config/placeholder.json"
)
_BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_LOCK = threading.Lock()
_JSON_CACHE: Dict[str, Tuple[Optional[Tuple[int, int]], Any]] = {}
_WARN_LAST_TS: Dict[str, float] = {}


_DEFAULT_TIMELINE_FEATURES: Dict[str, bool] = {
    "rweb_video_screen_enabled": False,
    "payments_enabled": False,
    "profile_label_improvements_pcf_label_in_post_enabled": True,
    "responsive_web_profile_redirect_enabled": False,
    "rweb_tipjar_consumption_enabled": True,
    "verified_phone_label_enabled": False,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "premium_content_api_read_enabled": False,
    "communities_web_enable_tweet_community_results_fetch": True,
    "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "responsive_web_grok_analyze_button_fetch_trends_enabled": False,
    "responsive_web_grok_analyze_post_followups_enabled": True,
    "responsive_web_jetfuel_frame": True,
    "responsive_web_grok_share_attachment_enabled": True,
    "articles_preview_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True,
    "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "tweet_awards_web_tipping_enabled": False,
    "responsive_web_grok_show_grok_translated_post": False,
    "responsive_web_grok_analysis_button_from_backend": True,
    "creator_subscriptions_quote_tweet_preview_enabled": False,
    "freedom_of_speech_not_reach_fetch_enabled": True,
    "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True,
    "longform_notetweets_inline_media_enabled": True,
    "responsive_web_grok_image_annotation_enabled": True,
    "responsive_web_enhance_cards_enabled": False,
}

_DEFAULT_USER_FEATURES: Dict[str, bool] = {
    "hidden_profile_subscriptions_enabled": True,
    "profile_label_improvements_pcf_label_in_post_enabled": True,
    "responsive_web_profile_redirect_enabled": False,
    "rweb_tipjar_consumption_enabled": True,
    "verified_phone_label_enabled": False,
    "subscriptions_verification_info_is_identity_verified_enabled": True,
    "subscriptions_verification_info_verified_since_enabled": True,
    "highlights_tweets_tab_ui_enabled": True,
    "responsive_web_twitter_article_notes_tab_enabled": True,
    "subscriptions_feature_can_gift_premium": True,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "responsive_web_graphql_timeline_navigation_enabled": True,
}

_FALLBACK_X_GQL_OPS: Dict[str, Dict[str, Any]] = {
    "UserByScreenName": {
        "queryId": "AMIBMjtxEEATh4z8V9GtRg",
        "features": dict(_DEFAULT_USER_FEATURES),
        "fieldToggles": {"withPayments": False, "withAuxiliaryUserLabels": True},
    },
    "UserTweets": {
        "queryId": "7_KBXBpG0zBPRN6UCIV0-w",
        "features": dict(_DEFAULT_TIMELINE_FEATURES),
        "fieldToggles": {"withArticlePlainText": False},
    },
    "Bookmarks": {
        "queryId": "fjf5b5Lu82lYMSBRhppK2g",
        "features": dict(_DEFAULT_TIMELINE_FEATURES),
        "fieldToggles": {},
    },
}


def _warn_throttled(key: str, exc: Any) -> None:
    now = time.monotonic()
    with _LOCK:
        prev = _WARN_LAST_TS.get(key, 0.0)
        if now - prev < 60.0:
            return
        _WARN_LAST_TS[key] = now
    print(f"StudyAtelier WARN [radar_sources:{key}]: {exc}")


def _resolved_data_dir(data_dir: Optional[str] = None) -> str:
    if data_dir:
        return data_dir
    try:
        from aqt import mw

        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            return os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
    except Exception:
        pass
    addon_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(addon_dir, "user_files")


def _safe_http_url(url: str) -> str:
    clean = str(url or "").strip()
    if not clean:
        return ""
    try:
        parsed = urllib.parse.urlparse(clean)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return clean
    except Exception:
        pass
    return ""


def _read_json_cached(path: str, default: Any = None) -> Any:
    if not path:
        return copy.deepcopy(default)
    try:
        st = os.stat(path)
        sig: Optional[Tuple[int, int]] = (st.st_mtime_ns, st.st_size)
    except OSError:
        with _LOCK:
            _JSON_CACHE.pop(path, None)
        return copy.deepcopy(default)

    with _LOCK:
        cached = _JSON_CACHE.get(path)
        if cached is not None and cached[0] == sig:
            return copy.deepcopy(cached[1])

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        _warn_throttled(f"read:{os.path.basename(path)}", exc)
        return copy.deepcopy(default)

    with _LOCK:
        _JSON_CACHE[path] = (sig, copy.deepcopy(data))
    return data


def _write_json_atomic(path: str, payload: Any, mode: Optional[int] = None) -> bool:
    if not path:
        return False
    parent = os.path.dirname(path)
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        if mode is not None:
            try:
                os.chmod(tmp, mode)
            except Exception:
                pass
        os.replace(tmp, path)
        try:
            st = os.stat(path)
            sig = (st.st_mtime_ns, st.st_size)
            with _LOCK:
                _JSON_CACHE[path] = (sig, copy.deepcopy(payload))
        except OSError:
            with _LOCK:
                _JSON_CACHE.pop(path, None)
        return True
    except Exception as exc:
        _warn_throttled(f"write:{os.path.basename(path)}", exc)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _x_auth_path(data_dir: Optional[str] = None) -> str:
    return os.path.join(_resolved_data_dir(data_dir), _X_AUTH_FILE)


def _read_x_auth(data_dir: Optional[str] = None) -> Dict[str, Any]:
    raw = _read_json_cached(_x_auth_path(data_dir), {})
    return raw if isinstance(raw, dict) else {}


def save_x_auth(
    auth_token: str,
    ct0: str,
    screen_name: str = "",
    data_dir: Optional[str] = None,
) -> bool:
    tok = str(auth_token or "").strip()
    csrf = str(ct0 or "").strip()
    if not tok or not csrf:
        return False
    handle = str(screen_name or "").strip().lstrip("@")
    payload = {
        "auth_token": tok,
        "ct0": csrf,
        "screen_name": handle,
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "circuit_open_until": 0.0,
        "circuit_reason": "",
    }
    return _write_json_atomic(_x_auth_path(data_dir), payload, mode=0o600)


def clear_x_auth(data_dir: Optional[str] = None) -> bool:
    fp = _x_auth_path(data_dir)
    with _LOCK:
        _JSON_CACHE.pop(fp, None)
    try:
        if os.path.exists(fp):
            os.remove(fp)
        return True
    except Exception as exc:
        _warn_throttled("clear_x_auth", exc)
        return _write_json_atomic(fp, {}, mode=0o600)


def set_x_circuit_open(
    reason: str,
    cooldown_secs: int = 900,
    data_dir: Optional[str] = None,
) -> None:
    fp = _x_auth_path(data_dir)
    cur = _read_x_auth(data_dir=data_dir)
    if not cur.get("auth_token"):
        return
    cur["circuit_open_until"] = time.time() + max(60, int(cooldown_secs or 900))
    cur["circuit_reason"] = str(reason or "x_rate_limited")
    _write_json_atomic(fp, cur, mode=0o600)


def get_x_auth_status(data_dir: Optional[str] = None) -> Dict[str, Any]:
    raw = _read_x_auth(data_dir=data_dir)
    tok = str(raw.get("auth_token") or "").strip()
    csrf = str(raw.get("ct0") or "").strip()
    connected = bool(tok and csrf)
    screen_name = str(raw.get("screen_name") or "").strip().lstrip("@")
    try:
        until = float(raw.get("circuit_open_until") or 0.0)
    except Exception:
        until = 0.0
    rem = int(max(0.0, until - time.time()))
    circuit_open = bool(connected and rem > 0)
    return {
        "connected": connected,
        "screen_name": screen_name,
        "updated_at": str(raw.get("updated_at") or ""),
        "circuit_open": circuit_open,
        "circuit_remaining_secs": rem if circuit_open else 0,
        "circuit_reason": str(raw.get("circuit_reason") or "") if circuit_open else "",
    }


def _x_headers(auth_token: str, ct0: str, include_referer: bool = True, same_origin: bool = True) -> Dict[str, str]:
    headers = {
        "User-Agent": _BROWSER_UA,
        "Authorization": _X_WEB_BEARER,
        "x-csrf-token": ct0,
        "x-twitter-auth-type": "OAuth2Session",
        "x-twitter-active-user": "yes",
        "x-twitter-client-language": "en",
        "Cookie": f"auth_token={auth_token}; ct0={ct0}",
        "Accept": "application/json, text/plain, */*",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin" if same_origin else "same-site",
    }
    if include_referer:
        headers["Referer"] = "https://x.com/home"
        headers["Origin"] = "https://x.com"
    return headers


def verify_x_auth(auth_token: str, ct0: str, timeout: int = 8) -> Tuple[bool, str]:
    tok = str(auth_token or "").strip()
    csrf = str(ct0 or "").strip()
    if not tok or not csrf:
        return False, "x_not_logged_in"

    import urllib.error
    import urllib.request

    candidates = (
        ("https://x.com/i/api/1.1/account/settings.json", True),
        ("https://x.com/i/api/1.1/account/verify_credentials.json", True),
        ("https://api.x.com/1.1/account/verify_credentials.json", False),
    )
    last_err = "http_404"
    for url, same_orig in candidates:
        req = urllib.request.Request(
            url,
            method="GET",
            headers=_x_headers(tok, csrf, include_referer=True, same_origin=same_orig),
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(200_000)
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
            screen_name = str(obj.get("screen_name") or "").strip().lstrip("@")
            return True, screen_name
        except urllib.error.HTTPError as exc:
            code = int(getattr(exc, "code", 0) or 0)
            if code == 401:
                return False, "x_auth_expired"
            if code == 429:
                return False, "x_rate_limited"
            last_err = "x_auth_expired" if code == 403 else f"http_{code}"
            if code in (404, 403):
                continue
            return False, last_err
        except Exception as exc:
            last_err = str(exc)

    # Final GraphQL auth probe using fallback Bookmarks queryId
    try:
        bm_op = _FALLBACK_X_GQL_OPS["Bookmarks"]
        obj = _gql_get(
            bm_op["queryId"],
            "Bookmarks",
            {"count": 1, "includePromotedContent": False},
            bm_op["features"],
            bm_op.get("fieldToggles"),
            tok,
            csrf,
            timeout=timeout,
        )
        if isinstance(obj, dict) and "data" in obj:
            return True, ""
    except RuntimeError as exc:
        err_s = str(exc)
        if err_s in ("x_auth_expired", "x_rate_limited"):
            return False, err_s
        last_err = err_s
    except Exception as exc:
        last_err = str(exc)

    return False, last_err


# ── Built-in QtWebEngine X Login Dialog + Cookie Paste Fallback ────────────


def parse_x_cookies_from_text(raw: str) -> Tuple[str, str]:
    """Extract (auth_token, ct0) from Cookie header, Chrome Copy-as-cURL, key=val, or JSON."""
    text = str(raw or "").strip()
    if not text:
        return "", ""
    tok = ""
    csrf = ""
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                tok = str(obj.get("auth_token") or "").strip().strip("'\"")
                csrf = str(obj.get("ct0") or "").strip().strip("'\"")
                if len(tok) >= 12 and len(csrf) >= 12:
                    return tok, csrf
        except Exception:
            pass

    for key, var in (("auth_token", "tok"), ("ct0", "csrf")):
        # Match key=value; or key: value or "key": "value"
        m = re.search(
            r"""(?:^|[\s;'"{,])['"]?""" + key + r"""['"]?\s*(?:=|:)\s*['"]?([A-Za-z0-9_.\-%]{12,240})""",
            text,
            re.I,
        )
        if m:
            val = m.group(1).strip().strip(";,\"'")
            if var == "tok" and not tok:
                tok = val
            elif var == "csrf" and not csrf:
                csrf = val
    return tok, csrf


def open_x_login_dialog(
    parent: Any = None,
    zh: bool = True,
    on_done: Optional[Callable[[bool, Dict[str, Any]], None]] = None,
    data_dir: Optional[str] = None,
) -> Optional[bool]:
    """Open an embedded Chromium login sheet for X and capture auth cookies (plus paste fallback for Google/Apple SSO)."""
    try:
        from aqt.qt import (
            QDesktopServices,
            QDialog,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QObject,
            QPushButton,
            QTimer,
            QUrl,
            QVBoxLayout,
            QWidget,
            pyqtSignal,
        )
    except Exception:
        from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtWidgets import (
            QDialog,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QVBoxLayout,
            QWidget,
        )
    try:
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
        from PyQt6.QtWebEngineWidgets import QWebEngineView
    except Exception as exc:
        _warn_throttled("qt_webengine_import", exc)
        return None

    dlg = QDialog(parent)
    dlg.setWindowTitle("登录 X 账号 · 关注雷达直连" if zh else "Sign in to X · Watchlist Radar")
    dlg.resize(560, 760)
    dlg.setModal(True)

    root = QVBoxLayout(dlg)
    root.setContentsMargins(12, 12, 12, 12)
    root.setSpacing(8)

    tip = QLabel(
        "可直接用 X 用户名/邮箱 + 密码登录；Google 禁止在内置浏览器弹出谷歌登录。"
        "若你的 X 仅通过 Google/Apple 登录，请点右侧「粘贴浏览器凭证」。"
        if zh
        else "Sign in with X username/password below. Google blocks OAuth popups in embedded browsers; if your X uses Google/Apple SSO, click 'Paste Cookies'."
    )
    tip.setWordWrap(True)
    tip.setStyleSheet("font-size:12px;color:#555;padding:2px;")
    root.addWidget(tip)

    status_lbl = QLabel("等待登录 X…" if zh else "Waiting for X login…")
    status_lbl.setStyleSheet("font-size:12px;font-weight:600;color:#4c865d;")

    btn_row = QHBoxLayout()
    btn_row.addWidget(status_lbl, 1)

    paste_toggle_btn = QPushButton("粘贴浏览器凭证" if zh else "Paste Cookies")
    verify_btn = QPushButton("已完成，立即保存" if zh else "Verify & Save")
    verify_btn.setEnabled(False)
    cancel_btn = QPushButton("取消" if zh else "Cancel")
    btn_row.addWidget(paste_toggle_btn)
    btn_row.addWidget(verify_btn)
    btn_row.addWidget(cancel_btn)
    root.addLayout(btn_row)

    # Collapsible manual cookie import panel (supports Google/Apple SSO accounts cleanly)
    manual_panel = QWidget(dlg)
    manual_panel.setVisible(False)
    manual_panel.setStyleSheet(
        "QWidget#spManualCookieBox{background:rgba(97,153,113,0.08);border:1px solid rgba(97,153,113,0.28);border-radius:8px;}"
    )
    manual_panel.setObjectName("spManualCookieBox")
    mp_lay = QVBoxLayout(manual_panel)
    mp_lay.setContentsMargins(10, 8, 10, 8)
    mp_lay.setSpacing(6)

    mp_help_row = QHBoxLayout()
    mp_help = QLabel(
        "步骤：在 Chrome/Safari 登录 x.com → 按 F12 / ⌥⌘I → Application → Cookies → https://x.com，复制 auth_token 与 ct0 填入下方（也可直接把整段 Cookie 或 Copy as cURL 贴入第一栏）："
        if zh
        else "In Chrome/Safari signed into x.com: DevTools → Application → Cookies → https://x.com, paste auth_token & ct0 (or paste full Cookie / cURL in first box):"
    )
    mp_help.setWordWrap(True)
    mp_help.setStyleSheet("font-size:11px;color:#444;border:none;background:transparent;")
    open_ext_btn = QPushButton("打开 x.com" if zh else "Open x.com")
    mp_help_row.addWidget(mp_help, 1)
    mp_help_row.addWidget(open_ext_btn)
    mp_lay.addLayout(mp_help_row)

    mp_fields_row = QHBoxLayout()
    tok_input = QLineEdit(manual_panel)
    tok_input.setPlaceholderText("auth_token（或整段 Cookie / cURL）" if zh else "auth_token (or full Cookie / cURL)")
    ct0_input = QLineEdit(manual_panel)
    ct0_input.setPlaceholderText("ct0（若第一栏贴入整段可留空）" if zh else "ct0 (optional if pasted full string)")
    paste_save_btn = QPushButton("验证并保存" if zh else "Verify & Save")
    mp_fields_row.addWidget(tok_input, 2)
    mp_fields_row.addWidget(ct0_input, 2)
    mp_fields_row.addWidget(paste_save_btn)
    mp_lay.addLayout(mp_fields_row)
    root.addWidget(manual_panel)

    # Unparented off-the-record QWebEngineProfile, explicitly deleted after page teardown
    profile = QWebEngineProfile()
    try:
        profile.setHttpUserAgent(_BROWSER_UA)
    except Exception:
        pass
    popups: List[QDialog] = []

    class _XLoginPage(QWebEnginePage):
        def createWindow(self, _win_type: Any) -> Any:
            pop = QDialog(dlg)
            pop.setWindowTitle("X 验证窗口" if zh else "X Verification")
            pop.resize(480, 660)
            p_lay = QVBoxLayout(pop)
            p_lay.setContentsMargins(0, 0, 0, 0)
            p_view = QWebEngineView(pop)
            p_page = _XLoginPage(profile, p_view)
            p_view.setPage(p_page)
            p_lay.addWidget(p_view)
            popups.append(pop)
            pop.show()
            return p_page

    view = QWebEngineView(dlg)
    page = _XLoginPage(profile, view)
    view.setPage(page)
    root.addWidget(view, 1)

    state: Dict[str, Any] = {
        "auth_token": "",
        "ct0": "",
        "verifying": False,
        "done": False,
    }
    debounce_timer = QTimer(dlg)
    debounce_timer.setSingleShot(True)

    def _finish_success(handle: str) -> None:
        if state["done"]:
            return
        save_x_auth(state["auth_token"], state["ct0"], screen_name=handle, data_dir=data_dir)
        state["done"] = True
        st = get_x_auth_status(data_dir=data_dir)
        if callable(on_done):
            try:
                on_done(True, st)
            except Exception:
                pass
        try:
            dlg.accept()
        except Exception:
            pass

    class _VerifyBridge(QObject):
        done = pyqtSignal(bool, str)

    verify_bridge = _VerifyBridge(dlg)

    def _apply_verify_result(ok: bool, info: str, force_fallback: bool) -> None:
        if state["done"]:
            return
        state["verifying"] = False
        paste_save_btn.setEnabled(True)
        dom_h = str(state.get("dom_handle") or "").strip().lstrip("@")
        if ok:
            _finish_success(info or dom_h)
        elif (
            (force_fallback or (state.get("on_home") and "http_404" in info))
            and info not in ("x_auth_expired", "x_not_logged_in", "x_rate_limited")
            and len(state.get("auth_token", "")) >= 16
            and len(state.get("ct0", "")) >= 16
        ):
            # Browser already reached x.com/home with valid auth_token + ct0 cookies
            _finish_success(dom_h)
        else:
            verify_btn.setEnabled(True)
            status_lbl.setText(
                f"校验未通过（{info}），请检查凭证后重试"
                if zh
                else f"Verification failed ({info}); check cookies and retry"
            )

    def _on_verify_signal(ok: bool, info: str) -> None:
        _apply_verify_result(ok, info, bool(state.get("force_fallback", False)))

    verify_bridge.done.connect(_on_verify_signal)

    def _try_verify(force_fallback: bool = False, from_browser: bool = True) -> None:
        if state["done"] or state["verifying"]:
            return

        def _kick_worker() -> None:
            if state["done"] or state["verifying"]:
                return
            tok = state.get("auth_token", "")
            csrf = state.get("ct0", "")
            if not (tok and csrf):
                return
            state["verifying"] = True
            state["force_fallback"] = bool(force_fallback)
            verify_btn.setEnabled(False)
            paste_save_btn.setEnabled(False)
            status_lbl.setText("正在验证 X 登录凭证…" if zh else "Verifying X session…")

            def _worker() -> None:
                try:
                    ok, info = verify_x_auth(tok, csrf, timeout=8)
                except Exception as exc:
                    ok, info = False, str(exc)
                if state["done"]:
                    return
                try:
                    verify_bridge.done.emit(bool(ok), str(info or ""))
                except RuntimeError:
                    pass

            threading.Thread(target=_worker, daemon=True).start()

        if from_browser:
            try:
                def _on_js_probe(res: Any) -> None:
                    if isinstance(res, (list, tuple)) and len(res) >= 3:
                        cookie_str = str(res[0] or "")
                        prof_href = str(res[1] or "")
                        loc_href = str(res[2] or "").lower()
                        if "ct0=" in cookie_str:
                            for part in cookie_str.split(";"):
                                k, _s, v = part.strip().partition("=")
                                if k == "ct0" and len(v.strip()) >= 12:
                                    state["ct0"] = v.strip()
                                    break
                        if prof_href.startswith("/") and len(prof_href) > 1 and "/" not in prof_href.strip("/"):
                            cand_h = prof_href.strip("/")
                            if cand_h.lower() not in ("home", "explore", "notifications", "messages", "i", "compose"):
                                state["dom_handle"] = cand_h
                        if "x.com/home" in loc_href or "twitter.com/home" in loc_href:
                            state["on_home"] = True
                    _kick_worker()

                probe_js = (
                    "(function(){var a=document.querySelector('a[data-testid=\"AppTabBar_Profile_Link\"]');"
                    "return [document.cookie||'', a?(a.getAttribute('href')||''):'', location.href||''];})()"
                )
                page.runJavaScript(probe_js, _on_js_probe)
                return
            except Exception:
                pass
        _kick_worker()

    def _on_toggle_paste() -> None:
        vis = not manual_panel.isVisible()
        manual_panel.setVisible(vis)
        if vis:
            tok_input.setFocus()

    def _on_manual_save() -> None:
        raw_t = tok_input.text().strip()
        raw_c = ct0_input.text().strip()
        p_tok, p_ct0 = parse_x_cookies_from_text(raw_t + "\n" + raw_c)
        tok = p_tok or (raw_t.strip("'\"") if "=" not in raw_t and ":" not in raw_t else "")
        csrf = p_ct0 or (raw_c.strip("'\"") if "=" not in raw_c and ":" not in raw_c else "")
        if len(tok) < 12 or len(csrf) < 12:
            status_lbl.setText(
                "未识别到完整 auth_token 和 ct0，请检查后重试"
                if zh
                else "Missing valid auth_token or ct0; please verify input"
            )
            return
        state["auth_token"] = tok
        state["ct0"] = csrf
        _try_verify(force_fallback=False, from_browser=False)

    paste_toggle_btn.clicked.connect(_on_toggle_paste)
    open_ext_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://x.com/home")))
    paste_save_btn.clicked.connect(_on_manual_save)
    debounce_timer.timeout.connect(lambda: _try_verify(force_fallback=False))
    verify_btn.clicked.connect(lambda: _try_verify(force_fallback=True))
    cancel_btn.clicked.connect(dlg.reject)

    def _on_cookie_added(cookie: Any) -> None:
        if state["done"]:
            return
        try:
            domain = str(cookie.domain() or "").lower().lstrip(".")
            if not (domain == "x.com" or domain.endswith(".x.com") or domain == "twitter.com" or domain.endswith(".twitter.com")):
                return
            name = bytes(cookie.name()).decode("utf-8", errors="ignore")
            val = bytes(cookie.value()).decode("utf-8", errors="ignore")
        except Exception:
            return
        if name == "auth_token" and val:
            state["auth_token"] = val
        elif name == "ct0" and val:
            state["ct0"] = val
        else:
            return

        if state["auth_token"] and state["ct0"]:
            verify_btn.setEnabled(True)
            status_lbl.setText("已捕获 X 凭证，正在确认登录状态…" if zh else "X cookies captured, confirming…")
            debounce_timer.start(1300)

    def _on_url_changed(qurl: Any) -> None:
        if state["done"]:
            return
        url_str = str(qurl.toString() if hasattr(qurl, "toString") else qurl).lower()
        if ("x.com/home" in url_str or "twitter.com/home" in url_str) and state["auth_token"] and state["ct0"]:
            debounce_timer.start(800)

    try:
        store = profile.cookieStore()
        store.cookieAdded.connect(_on_cookie_added)
        store.loadAllCookies()
    except Exception as exc:
        _warn_throttled("x_cookie_store", exc)

    view.urlChanged.connect(_on_url_changed)
    view.setUrl(QUrl("https://x.com/i/flow/login"))

    def _on_closed(_res: int) -> None:
        state["done"] = True
        try:
            debounce_timer.stop()
        except Exception:
            pass

    dlg.finished.connect(_on_closed)
    try:
        res = dlg.exec()
    finally:
        state["done"] = True
        try:
            debounce_timer.stop()
        except Exception:
            pass
        for pop in popups:
            try:
                pop.close()
                pop.deleteLater()
            except Exception:
                pass
        try:
            view.stop()
        except Exception:
            pass
        try:
            store = profile.cookieStore()
            store.cookieAdded.disconnect(_on_cookie_added)
        except Exception:
            pass
        try:
            page.deleteLater()
        except Exception:
            pass
        try:
            dlg.deleteLater()
        except Exception:
            pass
        try:
            QTimer.singleShot(400, lambda p=profile: p.deleteLater())
        except Exception:
            pass
    return bool(res)


# ── X GraphQL Fetcher (UserByScreenName, UserTweets, Bookmarks) ───────────


def _load_x_gql_ops(data_dir: Optional[str] = None) -> Dict[str, Any]:
    fp = os.path.join(_resolved_data_dir(data_dir), _X_GQL_CACHE_FILE)
    cached = _read_json_cached(fp, {})
    now = time.time()
    if isinstance(cached, dict) and (now - float(cached.get("fetched_at") or 0.0)) < 86400.0:
        ops = cached.get("ops")
        if isinstance(ops, dict) and all(k in ops for k in ("UserByScreenName", "UserTweets", "Bookmarks")):
            return ops

    ops_out: Dict[str, Any] = copy.deepcopy(_FALLBACK_X_GQL_OPS)
    try:
        import urllib.request

        req = urllib.request.Request(
            _TWITTER_OPENAPI_PLACEHOLDER_URL,
            method="GET",
            headers={"User-Agent": "StudyAtelier-Anki/1.6"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read(500_000)
        parsed = json.loads(raw.decode("utf-8", errors="ignore"))
        if isinstance(parsed, dict):
            updated = False
            for op_name in ("UserByScreenName", "UserTweets", "Bookmarks"):
                entry = parsed.get(op_name)
                if isinstance(entry, dict) and entry.get("queryId"):
                    ops_out[op_name] = {
                        "queryId": str(entry["queryId"]),
                        "features": entry.get("features") if isinstance(entry.get("features"), dict) else ops_out[op_name]["features"],
                        "fieldToggles": entry.get("fieldToggles") if isinstance(entry.get("fieldToggles"), dict) else ops_out[op_name]["fieldToggles"],
                    }
                    updated = True
            if updated:
                _write_json_atomic(fp, {"fetched_at": now, "ops": ops_out})
    except Exception:
        pass
    return ops_out


def _gql_get(
    query_id: str,
    op_name: str,
    variables: Dict[str, Any],
    features: Dict[str, Any],
    field_toggles: Optional[Dict[str, Any]],
    auth_token: str,
    ct0: str,
    timeout: int = 10,
) -> Dict[str, Any]:
    import urllib.error
    import urllib.request

    params: Dict[str, str] = {
        "variables": json.dumps(variables, separators=(",", ":")),
        "features": json.dumps(features, separators=(",", ":")),
    }
    if field_toggles:
        params["fieldToggles"] = json.dumps(field_toggles, separators=(",", ":"))
    qs = urllib.parse.urlencode(params)
    endpoints = (
        (f"https://x.com/i/api/graphql/{query_id}/{op_name}?{qs}", True),
        (f"https://api.x.com/graphql/{query_id}/{op_name}?{qs}", False),
    )
    last_code = 0
    for url, same_orig in endpoints:
        req = urllib.request.Request(
            url,
            method="GET",
            headers=_x_headers(auth_token, ct0, include_referer=True, same_origin=same_orig),
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(2_500_000)
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
            return obj if isinstance(obj, dict) else {}
        except urllib.error.HTTPError as exc:
            last_code = int(getattr(exc, "code", 0) or 0)
            if last_code in (401, 403):
                raise RuntimeError("x_auth_expired") from exc
            if last_code == 429:
                raise RuntimeError("x_rate_limited") from exc
            if last_code == 404:
                continue
            raise RuntimeError(f"x_http_{last_code}") from exc
    raise RuntimeError(f"x_http_{last_code or 404}")


def _resolve_x_user_id(
    handle: str,
    ops: Dict[str, Any],
    auth_token: str,
    ct0: str,
    data_dir: Optional[str] = None,
    timeout: int = 10,
) -> str:
    clean = str(handle or "").strip().lstrip("@")
    if not clean:
        return ""
    key = clean.lower()
    cache_fp = os.path.join(_resolved_data_dir(data_dir), _X_UID_CACHE_FILE)
    cache = _read_json_cached(cache_fp, {})
    if not isinstance(cache, dict):
        cache = {}
    now = time.time()
    hit = cache.get(key)
    if isinstance(hit, dict) and hit.get("rest_id") and (now - float(hit.get("ts") or 0.0)) < 30 * 86400.0:
        return str(hit["rest_id"])

    op = ops["UserByScreenName"]
    data = _gql_get(
        op["queryId"],
        "UserByScreenName",
        {"screen_name": clean, "withGrokTranslatedBio": False},
        op.get("features") or _DEFAULT_USER_FEATURES,
        op.get("fieldToggles") or {"withPayments": False, "withAuxiliaryUserLabels": True},
        auth_token,
        ct0,
        timeout=timeout,
    )
    user_res = (((data.get("data") or {}).get("user") or {}).get("result") or {})
    rest_id = str(user_res.get("rest_id") or "").strip()
    if rest_id:
        cache[key] = {"rest_id": rest_id, "ts": now}
        # Trim oldest if huge
        if len(cache) > 200:
            sorted_keys = sorted(cache.keys(), key=lambda k: float((cache.get(k) or {}).get("ts") or 0.0), reverse=True)
            cache = {k: cache[k] for k in sorted_keys[:150]}
        _write_json_atomic(cache_fp, cache)
    return rest_id


def _parse_x_date(raw: str) -> Optional[datetime.datetime]:
    import email.utils as _email_utils

    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = _email_utils.parsedate_to_datetime(s)
        if dt is not None:
            return dt.astimezone(datetime.timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        pass
    return None


def _clean_tweet_text(text: str) -> str:
    s = _html_mod.unescape(str(text or ""))
    s = re.sub(r"https?://t\.co/[A-Za-z0-9]+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _extract_tweet_node(item_content: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    res = ((item_content.get("tweet_results") or {}).get("result") or {})
    if not isinstance(res, dict) or not res:
        return None
    if res.get("__typename") == "TweetWithVisibilityResults" and isinstance(res.get("tweet"), dict):
        res = res["tweet"]
    if not res.get("rest_id"):
        return None
    return res


def _parse_x_timeline_tweets(
    payload: Dict[str, Any],
    default_handle: str = "",
    max_days: int = 7,
    source_type: str = "x_direct",
) -> List[Dict[str, str]]:
    data = payload.get("data") if isinstance(payload, dict) else {}
    if not isinstance(data, dict):
        return []

    instructions: List[Any] = []
    # UserTweets shapes
    user_res = ((data.get("user") or {}).get("result") or {})
    for tl_key in ("timeline_v2", "timeline"):
        tl_obj = user_res.get(tl_key) or {}
        if isinstance(tl_obj, dict):
            ins = ((tl_obj.get("timeline") or {}).get("instructions") or [])
            if isinstance(ins, list) and ins:
                instructions = ins
                break
    # Bookmarks shapes
    if not instructions:
        for bm_key in ("bookmark_timeline_v2", "bookmark_timeline"):
            bm_obj = data.get(bm_key) or {}
            if isinstance(bm_obj, dict):
                ins = ((bm_obj.get("timeline") or {}).get("instructions") or [])
                if isinstance(ins, list) and ins:
                    instructions = ins
                    break

    raw_nodes: List[Dict[str, Any]] = []
    for ins in instructions:
        if not isinstance(ins, dict):
            continue
        ins_type = ins.get("type")
        if ins_type == "TimelineAddEntries":
            for ent in ins.get("entries") or []:
                if not isinstance(ent, dict):
                    continue
                content = ent.get("content") or {}
                if content.get("entryType") == "TimelineTimelineItem":
                    node = _extract_tweet_node(content.get("itemContent") or {})
                    if node:
                        raw_nodes.append(node)
                elif content.get("entryType") == "TimelineTimelineModule":
                    for sub in content.get("items") or []:
                        ic = ((sub.get("item") or {}).get("itemContent") or {}) if isinstance(sub, dict) else {}
                        node = _extract_tweet_node(ic)
                        if node:
                            raw_nodes.append(node)
        elif ins_type == "TimelinePinEntry":
            content = (ins.get("entry") or {}).get("content") or {}
            node = _extract_tweet_node(content.get("itemContent") or {})
            if node:
                raw_nodes.append(node)

    now = datetime.datetime.utcnow()
    cutoff = now - datetime.timedelta(days=max(1, int(max_days or 7)))
    fallback_cutoff = now - datetime.timedelta(days=max(45, int(max_days or 7)))

    recent_recs: List[Tuple[int, Dict[str, str]]] = []
    older_recs: List[Tuple[int, Dict[str, str]]] = []
    seen_ids: set[str] = set()

    for node in raw_nodes:
        rest_id = str(node.get("rest_id") or "").strip()
        if not rest_id or rest_id in seen_ids:
            continue
        seen_ids.add(rest_id)

        legacy = node.get("legacy") or {}
        if not isinstance(legacy, dict):
            continue
        # Skip pure un-commented retweets so signal density stays high
        full_text = str(legacy.get("full_text") or "")
        if legacy.get("retweeted_status_result") and full_text.startswith("RT @"):
            continue

        note_text = str(
            (((node.get("note_tweet") or {}).get("note_tweet_results") or {}).get("result") or {}).get("text") or ""
        )
        body_text = _clean_tweet_text(note_text or full_text)
        if len(body_text) < 20:
            continue

        user_node = ((node.get("core") or {}).get("user_results") or {}).get("result") or {}
        handle = (
            str(((user_node.get("legacy") or {}).get("screen_name")) or "")
            or str(((user_node.get("core") or {}).get("screen_name")) or "")
            or str(default_handle or "").lstrip("@")
        ).strip()
        if not handle:
            continue

        # Append quoted tweet snippet if present
        qt = ((node.get("quoted_status_result") or {}).get("result") or {})
        if qt.get("__typename") == "TweetWithVisibilityResults" and isinstance(qt.get("tweet"), dict):
            qt = qt["tweet"]
        qt_text = _clean_tweet_text(((qt.get("legacy") or {}).get("full_text") or "")) if isinstance(qt, dict) else ""
        summary = body_text[:460]
        if qt_text and len(summary) < 360:
            summary = f"{summary} [引用观点: {qt_text[:140]}]"

        pub_raw = str(legacy.get("created_at") or "")
        dt = _parse_x_date(pub_raw)
        try:
            favs = int(legacy.get("favorite_count") or 0)
            rts = int(legacy.get("retweet_count") or 0)
            bms = int(legacy.get("bookmark_count") or 0)
        except Exception:
            favs = rts = bms = 0
        score = favs + 2 * rts + 3 * bms

        rec = {
            "title": body_text[:90],
            "summary": summary[:520],
            "link": f"https://x.com/{handle}/status/{rest_id}",
            "author": f"@{handle}",
            "published": dt.strftime("%Y-%m-%d") if dt else pub_raw[:16],
            "source_type": source_type,
        }
        if source_type == "x_bookmark" or dt is None or dt >= cutoff:
            recent_recs.append((score, rec))
        elif dt >= fallback_cutoff:
            older_recs.append((score, rec))

    recent_recs.sort(key=lambda pair: pair[0], reverse=True)
    older_recs.sort(key=lambda pair: pair[0], reverse=True)
    chosen = recent_recs if recent_recs else older_recs[:2]
    return [pair[1] for pair in chosen[:4]]


def fetch_x_direct_entries(
    handles: List[str],
    max_days: int = 7,
    include_bookmarks: bool = True,
    max_handles: int = 6,
    data_dir: Optional[str] = None,
    timeout: int = 10,
) -> Tuple[List[Dict[str, str]], str]:
    status = get_x_auth_status(data_dir=data_dir)
    if not status["connected"]:
        return [], "x_not_logged_in"
    if status["circuit_open"]:
        return [], status["circuit_reason"] or "x_rate_limited"

    raw = _read_x_auth(data_dir=data_dir)
    tok = str(raw.get("auth_token") or "").strip()
    csrf = str(raw.get("ct0") or "").strip()
    ops = _load_x_gql_ops(data_dir=data_dir)

    clean_handles = [str(h or "").strip().lstrip("@") for h in handles if str(h or "").strip()]
    if len(clean_handles) > max_handles and max_handles > 0:
        # Daily rotation so a 10+ handle watchlist covers everyone without bursting X
        offset = datetime.date.today().toordinal() % len(clean_handles)
        rotated = clean_handles[offset:] + clean_handles[:offset]
        selected_handles = rotated[:max_handles]
    else:
        selected_handles = clean_handles[:max(1, max_handles)]

    buckets: List[List[Dict[str, str]]] = []
    err_reason = ""

    # 1. Optional X Bookmarks (often the user's highest-signal saved posts)
    if include_bookmarks:
        try:
            bm_op = ops["Bookmarks"]
            bm_payload = _gql_get(
                bm_op["queryId"],
                "Bookmarks",
                {"count": 15, "includePromotedContent": False},
                bm_op.get("features") or _DEFAULT_TIMELINE_FEATURES,
                bm_op.get("fieldToggles"),
                tok,
                csrf,
                timeout=timeout,
            )
            bm_items = _parse_x_timeline_tweets(
                bm_payload, default_handle="", max_days=max_days, source_type="x_bookmark"
            )
            if bm_items:
                buckets.append(bm_items[:3])
        except RuntimeError as exc:
            code_str = str(exc)
            if code_str == "x_auth_expired":
                set_x_circuit_open("x_auth_expired", 1800, data_dir=data_dir)
                return [], "x_auth_expired"
            if code_str == "x_rate_limited":
                set_x_circuit_open("x_rate_limited", 900, data_dir=data_dir)
                return [], "x_rate_limited"
            err_reason = code_str
        except Exception as exc:
            err_reason = str(exc)

    # 2. Sequential per-handle fetch with random jitter to protect account health
    ut_op = ops["UserTweets"]
    for idx, handle in enumerate(selected_handles):
        if idx > 0 or include_bookmarks:
            time.sleep(random.uniform(0.40, 0.80))
        try:
            uid = _resolve_x_user_id(handle, ops, tok, csrf, data_dir=data_dir, timeout=timeout)
            if not uid:
                continue
            ut_payload = _gql_get(
                ut_op["queryId"],
                "UserTweets",
                {
                    "userId": uid,
                    "count": 15,
                    "includePromotedContent": False,
                    "withQuickPromoteEligibilityTweetFields": False,
                    "withVoice": True,
                },
                ut_op.get("features") or _DEFAULT_TIMELINE_FEATURES,
                ut_op.get("fieldToggles") or {"withArticlePlainText": False},
                tok,
                csrf,
                timeout=timeout,
            )
            items = _parse_x_timeline_tweets(
                ut_payload, default_handle=handle, max_days=max_days, source_type="x_direct"
            )
            if items:
                buckets.append(items[:3])
        except RuntimeError as exc:
            code_str = str(exc)
            if code_str == "x_auth_expired":
                set_x_circuit_open("x_auth_expired", 1800, data_dir=data_dir)
                err_reason = "x_auth_expired"
                break
            if code_str == "x_rate_limited":
                set_x_circuit_open("x_rate_limited", 900, data_dir=data_dir)
                err_reason = "x_rate_limited"
                break
            err_reason = code_str
        except Exception as exc:
            err_reason = str(exc)

    # Interleave across bookmarks + followed handles
    entries: List[Dict[str, str]] = []
    pos = 0
    while len(entries) < 16:
        added = False
        for b in buckets:
            if pos < len(b):
                entries.append(b[pos])
                added = True
                if len(entries) >= 16:
                    break
        if not added:
            break
        pos += 1
    return entries, ("" if entries else err_reason)


# ── Smart Open Source Resolver (RSS Autodiscovery + Bluesky + RSSHub) ────────


def normalize_source_line(raw: str, rsshub_base_url: str = "") -> Optional[Dict[str, str]]:
    tok = str(raw or "").strip()
    if not tok or tok.startswith("#"):
        return None
    low = tok.lower()

    # Bluesky shorthands or profile URLs
    if low.startswith("bsky:"):
        actor = tok[5:].strip().lstrip("@")
        if actor:
            return {"kind": "bluesky", "actor": actor}
        return None
    if low.startswith("https://bsky.app/profile/") or low.startswith("http://bsky.app/profile/"):
        m = re.match(r"^https?://bsky\.app/profile/([^/?#]+)", tok, re.I)
        if m:
            return {"kind": "bluesky", "actor": m.group(1).strip().lstrip("@")}
    if tok.startswith("@") and ".bsky." in low and " " not in tok:
        return {"kind": "bluesky", "actor": tok.lstrip("@")}

    # RSSHub shorthand
    if low.startswith("rsshub:"):
        sub = tok[7:].strip().lstrip("/")
        base = _safe_http_url(rsshub_base_url) or "https://rsshub.app"
        base = base.rstrip("/")
        if sub:
            u = _safe_http_url(f"{base}/{sub}")
            return {"kind": "rss", "url": u} if u else None
        return None

    # Hacker News frontpage
    if low in ("hn:frontpage", "https://news.ycombinator.com", "https://news.ycombinator.com/"):
        return {"kind": "rss", "url": "https://hnrss.org/frontpage?points=100"}

    # V2EX node page -> XML feed
    m_v2 = re.match(r"^https?://(?:www\.)?v2ex\.com/go/([A-Za-z0-9_-]+)/?$", tok, re.I)
    if m_v2:
        return {"kind": "rss", "url": f"https://www.v2ex.com/feed/{m_v2.group(1)}.xml"}

    # GitHub repo root -> releases.atom
    m_gh = re.match(r"^https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$", tok, re.I)
    if m_gh:
        return {"kind": "rss", "url": f"https://github.com/{m_gh.group(1)}/{m_gh.group(2)}/releases.atom"}

    # Substack root -> /feed
    m_sub = re.match(r"^https?://([A-Za-z0-9_-]+\.substack\.com)/?$", tok, re.I)
    if m_sub:
        return {"kind": "rss", "url": f"https://{m_sub.group(1)}/feed"}

    safe = _safe_http_url(tok)
    if safe:
        return {"kind": "rss", "url": safe}
    return None


def parse_watch_sources(raw: Optional[str], rsshub_base_url: str = "") -> List[Dict[str, str]]:
    text = str(raw or "").strip()
    if not text:
        return []
    tokens = re.split(r"[\n\r,;]+", text)
    out: List[Dict[str, str]] = []
    seen: set[str] = set()
    for tok in tokens:
        spec = normalize_source_line(tok, rsshub_base_url=rsshub_base_url)
        if not spec:
            continue
        key = f"{spec['kind']}:{spec.get('url') or spec.get('actor')}"
        if key not in seen:
            seen.add(key)
            out.append(spec)
        if len(out) >= 14:
            break
    return out


def discover_feed_url_from_html(page_url: str, html_bytes: bytes) -> str:
    if not html_bytes:
        return ""
    snippet = html_bytes[:160_000].decode("utf-8", errors="ignore")
    for m in re.finditer(r"<link\b[^>]{1,600}>", snippet, re.I):
        tag = m.group(0)
        low = tag.lower()
        if "alternate" not in low:
            continue
        if not any(t in low for t in ("application/rss+xml", "application/atom+xml", "application/feed+json")):
            if "rss" not in low and "atom" not in low:
                continue
        href_m = re.search(r"""href\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", tag, re.I)
        if not href_m:
            continue
        href = next((g for g in href_m.groups() if g), "").strip()
        if not href:
            continue
        resolved = urllib.parse.urljoin(page_url, _html_mod.unescape(href))
        safe = _safe_http_url(resolved)
        if safe:
            return safe
    return ""


def _parse_iso_dt(raw: str) -> Optional[datetime.datetime]:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(iso)
        return dt.astimezone(datetime.timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def fetch_bluesky_entries(
    actor: str,
    max_days: int = 14,
    per_feed_max: int = 3,
    timeout: int = 8,
) -> List[Dict[str, str]]:
    clean_actor = str(actor or "").strip().lstrip("@")
    if not clean_actor:
        return []

    import urllib.request

    qs = urllib.parse.urlencode({"actor": clean_actor, "limit": 10, "filter": "posts_no_replies"})
    url = f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?{qs}"
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "StudyAtelier-Anki/1.6"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            obj = json.loads(resp.read(400_000).decode("utf-8", errors="ignore"))
    except Exception:
        return []

    now = datetime.datetime.utcnow()
    cutoff = now - datetime.timedelta(days=max(1, int(max_days or 14)))
    fallback_cutoff = now - datetime.timedelta(days=max(45, int(max_days or 14)))
    recent_items: List[Dict[str, str]] = []
    older_items: List[Dict[str, str]] = []

    for item in (obj.get("feed") or [])[:10]:
        if not isinstance(item, dict) or item.get("reason"):
            # Skip reposts
            continue
        post = item.get("post") or {}
        record = post.get("record") or {}
        author_obj = post.get("author") or {}
        text = re.sub(r"\s+", " ", str(record.get("text") or "")).strip()
        if len(text) < 20:
            continue
        handle = str(author_obj.get("handle") or clean_actor).strip()
        display_name = str(author_obj.get("displayName") or handle).strip()
        uri = str(post.get("uri") or "")
        rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
        permalink = f"https://bsky.app/profile/{handle}/post/{rkey}" if rkey else f"https://bsky.app/profile/{handle}"
        dt = _parse_iso_dt(str(record.get("createdAt") or ""))
        rec = {
            "title": text[:90],
            "summary": text[:460],
            "link": permalink,
            "author": f"{display_name} (@{handle})"[:48],
            "published": dt.strftime("%Y-%m-%d") if dt else "",
            "source_type": "bluesky",
        }
        if dt is None or dt >= cutoff:
            recent_items.append(rec)
        elif dt >= fallback_cutoff and len(older_items) < 2:
            older_items.append(rec)

    return (recent_items or older_items)[:per_feed_max]


def _default_rss_bytes_fetcher(safe_url: str, timeout: int = 8) -> Tuple[str, bytes]:
    import urllib.request

    req = urllib.request.Request(
        safe_url,
        method="GET",
        headers={
            "User-Agent": "StudyAtelier-Anki/1.6",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_url = str(resp.geturl() or safe_url)
        return final_url, resp.read(3_000_000)


def fetch_smart_open_entries(
    raw_rss: str,
    rsshub_base_url: str = "",
    max_days: int = 14,
    timeout: int = 8,
    data_dir: Optional[str] = None,
    rss_bytes_fetcher: Optional[Callable[[str, int], Tuple[str, bytes]]] = None,
    bluesky_fetcher: Optional[Callable[[str, int, int, int], List[Dict[str, str]]]] = None,
) -> List[Dict[str, str]]:
    from . import ai_mind_studio

    specs = parse_watch_sources(raw_rss, rsshub_base_url=rsshub_base_url)
    if not specs:
        return []

    now = datetime.datetime.now()
    cutoff = now - datetime.timedelta(days=max(1, int(max_days or 14)))
    fallback_cutoff = now - datetime.timedelta(days=max(45, int(max_days or 14)))
    per_feed_max = 3

    disc_fp = os.path.join(_resolved_data_dir(data_dir), _RSS_DISCOVER_CACHE_FILE)
    disc_cache = _read_json_cached(disc_fp, {})
    if not isinstance(disc_cache, dict):
        disc_cache = {}
    disc_updates: Dict[str, Dict[str, Any]] = {}
    disc_lock = threading.Lock()

    bytes_fn = rss_bytes_fetcher or _default_rss_bytes_fetcher
    bsky_fn = bluesky_fetcher or fetch_bluesky_entries

    def _fetch_one(spec: Dict[str, str]) -> List[Dict[str, str]]:
        if spec["kind"] == "bluesky":
            return bsky_fn(spec["actor"], max_days, per_feed_max, timeout)

        orig_url = spec["url"]
        target_url = orig_url
        with disc_lock:
            hit = disc_cache.get(orig_url)
            if isinstance(hit, dict) and hit.get("feed_url") and (time.time() - float(hit.get("ts") or 0.0)) < 7 * 86400.0:
                target_url = str(hit["feed_url"])

        try:
            final_url, raw_bytes = bytes_fn(target_url, timeout)
        except Exception:
            return []

        root = ai_mind_studio._parse_rss_xml_safe(raw_bytes)
        if root is None and b"<html" in raw_bytes[:4096].lower():
            # Homepage URL submitted instead of direct XML feed -> autodiscover once
            discovered = discover_feed_url_from_html(final_url or target_url, raw_bytes)
            if not discovered:
                parsed_p = urllib.parse.urlparse(final_url or target_url)
                if parsed_p.path in ("", "/"):
                    discovered = f"{parsed_p.scheme}://{parsed_p.netloc}/feed"
            if discovered and discovered != target_url:
                try:
                    _u2, raw2 = bytes_fn(discovered, timeout)
                    root = ai_mind_studio._parse_rss_xml_safe(raw2)
                    if root is not None:
                        with disc_lock:
                            disc_updates[orig_url] = {"feed_url": discovered, "ts": time.time()}
                except Exception:
                    root = None

        if root is None:
            return []
        return ai_mind_studio._extract_rss_entries_from_root(
            root, cutoff, fallback_cutoff, per_feed_max=per_feed_max
        )

    import concurrent.futures

    feed_buckets: List[List[Dict[str, str]]] = []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(specs)))
    try:
        futures = [pool.submit(_fetch_one, sp) for sp in specs]
        concurrent.futures.wait(futures, timeout=max(10.0, float(timeout or 8) + 4.0))
        for fut in futures:
            if not fut.done():
                continue
            try:
                bucket = fut.result(timeout=0)
                if bucket:
                    feed_buckets.append(bucket)
            except Exception:
                continue
    finally:
        pool.shutdown(wait=False)

    if disc_updates:
        merged = dict(disc_cache)
        merged.update(disc_updates)
        if len(merged) > 120:
            keys_sorted = sorted(merged.keys(), key=lambda k: float((merged.get(k) or {}).get("ts") or 0.0), reverse=True)
            merged = {k: merged[k] for k in keys_sorted[:100]}
        _write_json_atomic(disc_fp, merged)

    entries: List[Dict[str, str]] = []
    pos = 0
    while len(entries) < 16:
        added_any = False
        for b in feed_buckets:
            if pos < len(b):
                entries.append(b[pos])
                added_any = True
                if len(entries) >= 16:
                    break
        if not added_any:
            break
        pos += 1
    return entries
