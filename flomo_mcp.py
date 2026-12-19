# -*- coding: utf-8 -*-
"""
Study Atelier × Official Flomo MCP Client
=========================================

Stdlib Streamable HTTP MCP client for ``https://flomoapp.com/mcp`` using the
user's personal Flomo PRO/MAX Token (stored securely with 0600 permissions inside
the profile data folder, never in ``addon_settings.json``).
"""

from __future__ import annotations

import datetime
import html as _html_mod
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from aqt import mw
    from aqt.qt import QTimer
except ImportError:
    mw = None  # type: ignore
    QTimer = None  # type: ignore


FLOMO_MCP_URL = "https://flomoapp.com/mcp"
FLOMO_MCP_GUIDE_URL = "https://help.flomoapp.com/advance/mcp/"
_DATA_DIRNAME = "SynapsePro_Data"
_TOKEN_FILE = "on_this_day_flomo.json"
_CACHE_FILE = "on_this_day_flomo_cache.json"
_CACHE_VERSION = 2
_RECENT_CACHE_FILE = "flomo_recent_cache.json"
_RECENT_CACHE_VERSION = 1
_RECENT_TTL_SECONDS = 6 * 3600

_SYNC_LOCK = threading.Lock()
_RECENT_LOCK = threading.Lock()
_WARN_LAST_TS: Dict[str, float] = {}
_IN_FLIGHT: set[str] = set()


def _warn_throttled(key: str, exc: Any) -> None:
    now = time.monotonic()
    with _SYNC_LOCK:
        prev = _WARN_LAST_TS.get(key, 0.0)
        if now - prev < 60.0:
            return
        _WARN_LAST_TS[key] = now
    print(f"StudyAtelier WARN [flomo_mcp:{key}]: {exc}")
_INFORMAL_BILL_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:元|块|rmb|¥)", re.IGNORECASE)
_INFORMAL_BILL_TOKENS = ("支付宝", "微信支付", "账单", "消费", "支出", "¥")


# ── Local Profile Storage ───────────────────────────────────────────────────


def _data_dir() -> str:
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            folder = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
            os.makedirs(folder, exist_ok=True)
            return folder
    except Exception:
        pass
    return ""


def _read_json(path: str, default: Any) -> Any:
    if not path or not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        _warn_throttled(f"read:{os.path.basename(path)}", exc)
        return default


def _write_json(path: str, data: Any, private_perms: bool = False) -> bool:
    if not path:
        return False
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        if private_perms and os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except Exception as exc:
        _warn_throttled(f"write:{os.path.basename(path)}", exc)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _token_path(data_dir: Optional[str] = None) -> str:
    d = data_dir if data_dir is not None else _data_dir()
    return os.path.join(d, _TOKEN_FILE) if d else ""


def _cache_path(data_dir: Optional[str] = None) -> str:
    d = data_dir if data_dir is not None else _data_dir()
    return os.path.join(d, _CACHE_FILE) if d else ""


def _recent_cache_path(data_dir: Optional[str] = None) -> str:
    d = data_dir if data_dir is not None else _data_dir()
    return os.path.join(d, _RECENT_CACHE_FILE) if d else ""


def load_flomo_token(data_dir: Optional[str] = None) -> str:
    data = _read_json(_token_path(data_dir), {})
    if isinstance(data, dict):
        tok = str(data.get("token", "") or "").strip()
        if tok.lower().startswith("bearer "):
            tok = tok[7:].strip()
        return tok
    return ""


def has_flomo_token(data_dir: Optional[str] = None) -> bool:
    return bool(load_flomo_token(data_dir))


def clear_flomo_cache(data_dir: Optional[str] = None) -> None:
    for cp in (_cache_path(data_dir), _recent_cache_path(data_dir)):
        if cp and os.path.isfile(cp):
            try:
                os.remove(cp)
            except OSError:
                pass


def save_flomo_token(token: str) -> bool:
    p = _token_path()
    if not p:
        return False
    clean = str(token or "").strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()
    prev = load_flomo_token()
    ok = _write_json(p, {"token": clean}, private_perms=True)
    if ok and clean != prev:
        clear_flomo_cache()
    return ok


def load_flomo_cache(date_iso: str) -> Optional[Dict[str, Any]]:
    data = _read_json(_cache_path(), {})
    if (
        isinstance(data, dict)
        and int(data.get("cache_version", 1) or 1) >= _CACHE_VERSION
        and data.get("date") == date_iso
        and isinstance(data.get("years"), dict)
    ):
        return data
    return None


# ── Helpers for Cleaning & Date Verification ────────────────────────────────


_TAG_RE = re.compile(r"<[^>]+>")
_HTML_ANCHOR_RE = re.compile(
    r"<a\s+[^>]*href=[\"'](https?://[^\"']+)[\"'][^>]*>(.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_ANGLE_URL_RE = re.compile(r"<(https?://[^<>\s]+)>", re.IGNORECASE)
_MD_ESCAPE_RE = re.compile(r"\\([.\-_>*#()\[\]])")
_TRUNCATED_MARKER_RE = re.compile(r"\.\.\.\[\s*此处省略\s*\d+\s*字\s*\]\.\.\.", re.IGNORECASE)
_YMD_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_HMS_RE = re.compile(r"(?:^|[\sT])(\d{1,2}:\d{2}(?::\d{2})?)")
_DIARY_TAG_RE = re.compile(
    r"(?:^|\s)#(?:diary|日记|日志|journal|daily)(?:/[^\s#]+)?(?=\s|$|[，。,.!?！？])",
    re.IGNORECASE,
)


def _html_to_text(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).replace("\r\n", "\n").replace("\u200b", "")
    # Preserve <a href="...">label</a> and Markdown angle autolinks <https://...> before stripping HTML tags
    if "<" in text and ">" in text:
        def _repl_anchor(match: re.Match) -> str:
            url = match.group(1).strip()
            lbl = _TAG_RE.sub("", match.group(2) or "").strip()
            if lbl and lbl != url:
                return f"[{lbl}]({url})"
            return url

        text = _HTML_ANCHOR_RE.sub(_repl_anchor, text)
        text = _ANGLE_URL_RE.sub(r"\1", text)
        text = re.sub(r"</(?:p|div|li|h[1-6])>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = _TAG_RE.sub("", text)
    text = _html_mod.unescape(text)
    text = _MD_ESCAPE_RE.sub(r"\1", text)
    lines = [ln.rstrip() for ln in text.splitlines()]
    out = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", out)


def _extract_excerpt(text: str, max_len: int = 72) -> str:
    fallback = ""
    for raw_ln in str(text or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if re.match(r"^#{1,6}\s+", ln):
            continue
        if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?$", ln):
            continue
        if re.match(r"^[-*_]{3,}$", ln):
            continue
        if re.match(r"^#[A-Za-z0-9_\u4e00-\u9fff/\-]+(?:\s+#[A-Za-z0-9_\u4e00-\u9fff/\-]+)*$", ln):
            continue
        ln = re.sub(r"^(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+\.\s+|>\s+)", "", ln)
        ln = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", ln)
        ln = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", ln)
        ln = re.sub(r"[`*_~]+", "", ln).strip()
        if not ln:
            continue
        if len(ln) >= 6:
            return (ln[: max_len - 1] + "…") if len(ln) > max_len else ln
        if not fallback and len(ln) >= 2:
            fallback = ln
    return fallback


def _is_allowed_endpoint(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(str(url or "").strip())
        if p.scheme == "https" and p.netloc:
            return True
        if p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1", "::1"):
            return True
    except Exception:
        pass
    return False


# ── Streamable HTTP MCP Client ──────────────────────────────────────────────


def _parse_mcp_response(raw_bytes: bytes, content_type: str, req_id: int) -> Optional[Dict[str, Any]]:
    if not raw_bytes:
        return None
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return None

    is_sse = "text/event-stream" in (content_type or "").lower() or text.startswith(("event:", "data:"))
    if not is_sse:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None

    frames: List[Dict[str, Any]] = []
    data_buf: List[str] = []
    for line in text.splitlines() + [""]:
        s = line.strip()
        if not s:
            if data_buf:
                payload = "\n".join(data_buf).strip()
                data_buf = []
                if payload and payload != "[DONE]":
                    try:
                        parsed = json.loads(payload)
                        if isinstance(parsed, dict):
                            frames.append(parsed)
                    except Exception:
                        pass
            continue
        if s.startswith("data:"):
            data_buf.append(s[5:].lstrip())

    for frame in frames:
        if frame.get("id") == req_id and ("result" in frame or "error" in frame):
            return frame
    for frame in reversed(frames):
        if "result" in frame or "error" in frame:
            return frame
    return frames[-1] if frames else None


class FlomoMcpClient:
    """Minimal stdlib Streamable HTTP MCP client for Flomo."""

    def __init__(self, token: str, endpoint: str = FLOMO_MCP_URL, timeout: int = 22) -> None:
        clean_tok = str(token or "").strip()
        if clean_tok.lower().startswith("bearer "):
            clean_tok = clean_tok[7:].strip()
        if not clean_tok:
            raise RuntimeError("no_token")
        if not _is_allowed_endpoint(endpoint):
            raise RuntimeError("invalid_endpoint")
        self.token = clean_tok
        self.endpoint = endpoint
        self.timeout = timeout
        self._session_id: str = ""
        self._next_id = 1
        self._tools_cache: Optional[List[Dict[str, Any]]] = None

    def _rpc(
        self, method: str, params: Optional[Dict[str, Any]] = None, notification: bool = False
    ) -> Any:
        req_id = 0 if notification else self._next_id
        if not notification:
            self._next_id += 1
        body: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not notification:
            body["id"] = req_id
        if params is not None:
            body["params"] = params

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "StudyAtelier-Anki/1.6",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
                if sid:
                    self._session_id = str(sid).strip()
                raw_bytes = resp.read()
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            if exc.code in (401, 403):
                raise RuntimeError("invalid_token") from exc
            raise RuntimeError(f"HTTP {exc.code}: {err_body[:160] or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"network_error: {exc.reason}") from exc

        if notification:
            return None
        parsed = _parse_mcp_response(raw_bytes, ctype, req_id)
        if not parsed:
            raise RuntimeError("empty_mcp_response")
        if "error" in parsed and parsed["error"]:
            err = parsed["error"]
            if isinstance(err, dict):
                raise RuntimeError(str(err.get("message") or err))
            raise RuntimeError(str(err))
        return parsed.get("result")

    def initialize(self) -> Dict[str, Any]:
        res = self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "StudyAtelier-Anki", "version": "1.6.5"},
            },
        )
        try:
            self._rpc("notifications/initialized", None, notification=True)
        except Exception:
            pass
        return res if isinstance(res, dict) else {}

    def list_tools(self) -> List[Dict[str, Any]]:
        if self._tools_cache is not None:
            return self._tools_cache
        res = self._rpc("tools/list", {})
        tools = res.get("tools") if isinstance(res, dict) else []
        if not isinstance(tools, list):
            tools = []
        self._tools_cache = [t for t in tools if isinstance(t, dict)]
        return self._tools_cache

    @staticmethod
    def _build_search_args(tool_schema: Dict[str, Any], target_ymd: str) -> Dict[str, Any]:
        return FlomoMcpClient._build_range_search_args(tool_schema, target_ymd, target_ymd, limit=20)

    @staticmethod
    def _build_range_search_args(
        tool_schema: Dict[str, Any],
        start_ymd: str,
        end_ymd: str,
        limit: int = 30,
    ) -> Dict[str, Any]:
        schema = tool_schema.get("inputSchema") or {}
        props = schema.get("properties") if isinstance(schema, dict) else {}
        if not isinstance(props, dict):
            props = {}
        args: Dict[str, Any] = {}

        date_pairs = (
            ("start_date", "end_date", start_ymd, end_ymd),
            ("from", "to", start_ymd, end_ymd),
            ("from_date", "to_date", start_ymd, end_ymd),
            ("start_time", "end_time", f"{start_ymd} 00:00:00", f"{end_ymd} 23:59:59"),
            ("created_after", "created_before", f"{start_ymd}T00:00:00", f"{end_ymd}T23:59:59"),
            ("start", "end", start_ymd, end_ymd),
        )
        matched_date = False
        for k1, k2, v1, v2 in date_pairs:
            if k1 in props or k2 in props:
                if k1 in props:
                    args[k1] = v1
                if k2 in props:
                    args[k2] = v2
                matched_date = True
                break
        if not matched_date and "date" in props:
            args["date"] = end_ymd

        for lim_k in ("limit", "page_size", "count", "size"):
            if lim_k in props:
                args[lim_k] = int(limit)
                break

        required = schema.get("required") if isinstance(schema, dict) else []
        if isinstance(required, list):
            for req_k in required:
                if req_k not in args:
                    args[req_k] = end_ymd if "date" in req_k.lower() else ""
        return args

    @staticmethod
    def _extract_memo_dicts(tool_result: Any) -> List[Dict[str, Any]]:
        if not isinstance(tool_result, dict):
            return []

        items: List[Dict[str, Any]] = []

        def _collect_from(obj: Any) -> None:
            if isinstance(obj, list):
                for el in obj:
                    if isinstance(el, dict):
                        items.append(el)
            elif isinstance(obj, dict):
                for key in ("memos", "items", "data", "results", "records", "list"):
                    if isinstance(obj.get(key), list):
                        _collect_from(obj[key])
                        return
                if any(k in obj for k in ("content", "text", "slug", "memo_id", "created_at")):
                    items.append(obj)

        sc = tool_result.get("structuredContent")
        if sc is not None:
            _collect_from(sc)

        if not items and isinstance(tool_result.get("content"), list):
            for block in tool_result["content"]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    txt = block["text"].strip()
                    if txt.startswith(("{", "[")):
                        try:
                            _collect_from(json.loads(txt))
                            continue
                        except Exception:
                            pass
                    if txt and not txt.lower().startswith(("no ", "0 ", "empty")):
                        items.append({"content": txt})
        return items

    def _hydrate_if_needed(self, memos: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        batch_tool = next(
            (t for t in tools if t.get("name") == "memo_batch_get"),
            next((t for t in tools if "batch" in str(t.get("name", "")).lower()), None),
        )
        if not batch_tool:
            return memos

        ids_to_hydrate: List[str] = []
        seen_ids: set[str] = set()
        for m in memos:
            raw_body = str(m.get("content") or m.get("text") or m.get("body") or "").strip()
            is_truncated = bool(m.get("content_truncated")) or bool(_TRUNCATED_MARKER_RE.search(raw_body))
            mid = str(m.get("slug") or m.get("memo_id") or m.get("id") or "").strip()
            if mid and (not raw_body or is_truncated) and mid not in seen_ids:
                seen_ids.add(mid)
                ids_to_hydrate.append(mid)
        if not ids_to_hydrate:
            return memos

        props = ((batch_tool.get("inputSchema") or {}).get("properties") or {})
        param_key = next((k for k in ("ids", "slugs", "memo_ids") if k in props), "ids")
        by_id: Dict[str, Dict[str, Any]] = {}
        for idx in range(0, len(ids_to_hydrate), 20):
            chunk = ids_to_hydrate[idx : idx + 20]
            try:
                res = self._rpc("tools/call", {"name": batch_tool["name"], "arguments": {param_key: chunk}})
                for h in self._extract_memo_dicts(res):
                    hid = str(h.get("slug") or h.get("memo_id") or h.get("id") or "").strip()
                    if hid:
                        by_id[hid] = h
            except Exception:
                continue

        if not by_id:
            return memos

        merged: List[Dict[str, Any]] = []
        for m in memos:
            mid = str(m.get("slug") or m.get("memo_id") or m.get("id") or "").strip()
            if mid and mid in by_id:
                merged.append({**m, **by_id[mid]})
            else:
                merged.append(m)
        return merged

    def fetch_memos_for_date(
        self,
        target_ymd: str,
        bill_filter_fn: Optional[Callable[[str], bool]] = None,
    ) -> List[Dict[str, Any]]:
        tools = self.list_tools()
        search_tool = next(
            (t for t in tools if t.get("name") == "memo_search"),
            next((t for t in tools if "search" in str(t.get("name", "")).lower()), None),
        )
        if not search_tool:
            raise RuntimeError("memo_search tool unavailable on MCP server")

        args = self._build_search_args(search_tool, target_ymd)
        res = self._rpc("tools/call", {"name": search_tool["name"], "arguments": args})
        raw_memos = self._hydrate_if_needed(self._extract_memo_dicts(res), tools)

        cleaned: List[Dict[str, Any]] = []
        for m in raw_memos:
            dt_str = str(
                m.get("created_at")
                or m.get("createdAt")
                or m.get("date")
                or m.get("time")
                or m.get("created")
                or ""
            ).strip()
            ym = _YMD_RE.search(dt_str)
            if ym and ym.group(1) != target_ymd:
                continue

            raw_body = str(m.get("content") or m.get("text") or m.get("body") or "").strip()
            body = _html_to_text(raw_body)
            if not body:
                continue
            if bill_filter_fn is not None and bill_filter_fn(body):
                continue

            # Attach tags if Flomo returned a separate tags array not already inline
            tags = m.get("tags")
            if isinstance(tags, list) and tags:
                tag_str = " ".join(
                    f"#{str(t).lstrip('#').strip()}" for t in tags if str(t).strip()
                )
                if tag_str and bill_filter_fn is not None and bill_filter_fn(tag_str):
                    continue
                if tag_str and not any(f"#{str(t).lstrip('#')}" in body for t in tags):
                    body = f"{body}\n{tag_str}".strip()

            tm = _HMS_RE.search(dt_str)
            time_label = tm.group(1) if tm else ""
            slug = str(m.get("slug") or m.get("memo_id") or m.get("id") or "").strip()
            raw_url = str(m.get("url") or m.get("link") or "").strip()
            if not slug and raw_url:
                um = re.search(r"memo_id=([A-Za-z0-9_-]+)", raw_url)
                if um:
                    slug = um.group(1)
            memo_url = raw_url if raw_url.startswith("https://") else (
                f"https://v.flomoapp.com/mine/?memo_id={urllib.parse.quote(slug)}" if slug else ""
            )

            cleaned.append({
                "time": time_label,
                "content": body,
                "slug": slug,
                "url": memo_url,
                "is_diary": bool(_DIARY_TAG_RE.search(body)),
            })

        return cleaned

    def fetch_recent_memos(
        self,
        days: int = 14,
        bill_filter_fn: Optional[Callable[[str], bool]] = None,
        limit: int = 30,
    ) -> List[Dict[str, Any]]:
        tools = self.list_tools()
        search_tool = next(
            (t for t in tools if t.get("name") == "memo_search"),
            next((t for t in tools if "search" in str(t.get("name", "")).lower()), None),
        )
        if not search_tool:
            raise RuntimeError("memo_search tool unavailable on MCP server")

        end_d = datetime.date.today()
        start_d = end_d - datetime.timedelta(days=max(1, int(days or 14)))
        start_ymd = start_d.isoformat()
        end_ymd = end_d.isoformat()

        args = self._build_range_search_args(search_tool, start_ymd, end_ymd, limit=limit)
        res = self._rpc("tools/call", {"name": search_tool["name"], "arguments": args})
        raw_memos = self._hydrate_if_needed(self._extract_memo_dicts(res), tools)

        cleaned: List[Dict[str, Any]] = []
        for m in raw_memos:
            dt_str = str(
                m.get("created_at")
                or m.get("createdAt")
                or m.get("date")
                or m.get("time")
                or m.get("created")
                or ""
            ).strip()
            ym = _YMD_RE.search(dt_str)
            memo_ymd = ym.group(1) if ym else ""
            if memo_ymd and (memo_ymd < start_ymd or memo_ymd > end_ymd):
                continue

            raw_body = str(m.get("content") or m.get("text") or m.get("body") or "").strip()
            body = _html_to_text(raw_body)
            if not body or len(body) < 6:
                continue
            if "粘贴并发送" in body or "Keep the reply compact" in body:
                continue
            if bill_filter_fn is not None and bill_filter_fn(body):
                continue
            if (
                any(tok in body for tok in _INFORMAL_BILL_TOKENS)
                and _INFORMAL_BILL_RE.search(body)
            ):
                continue

            tags = m.get("tags")
            if isinstance(tags, list) and tags:
                tag_str = " ".join(
                    f"#{str(t).lstrip('#').strip()}" for t in tags if str(t).strip()
                )
                if tag_str and bill_filter_fn is not None and bill_filter_fn(tag_str):
                    continue
                if tag_str and not any(f"#{str(t).lstrip('#')}" in body for t in tags):
                    body = f"{body}\n{tag_str}".strip()

            tm = _HMS_RE.search(dt_str)
            time_label = tm.group(1) if tm else ""
            slug = str(m.get("slug") or m.get("memo_id") or m.get("id") or "").strip()
            raw_url = str(m.get("url") or m.get("link") or "").strip()
            if not slug and raw_url:
                um = re.search(r"memo_id=([A-Za-z0-9_-]+)", raw_url)
                if um:
                    slug = um.group(1)
            memo_url = raw_url if raw_url.startswith("https://") else (
                f"https://v.flomoapp.com/mine/?memo_id={urllib.parse.quote(slug)}" if slug else ""
            )

            cleaned.append({
                "date": memo_ymd or end_ymd,
                "time": time_label,
                "content": body,
                "slug": slug,
                "url": memo_url,
                "is_diary": bool(_DIARY_TAG_RE.search(body)),
            })

        cleaned.sort(
            key=lambda item: (
                1 if item.get("is_diary") else 0,
                str(item.get("date") or ""),
                str(item.get("time") or ""),
            ),
            reverse=True,
        )
        return cleaned


def _read_recent_cache(
    base_dir: str,
    today_iso: str,
    days: int,
    allow_stale: bool = False,
) -> Optional[List[Dict[str, Any]]]:
    cp = _recent_cache_path(base_dir)
    data = _read_json(cp, {})
    if not isinstance(data, dict):
        return None
    memos = data.get("memos")
    if not isinstance(memos, list):
        return None
    valid_memos = [m for m in memos if isinstance(m, dict) and str(m.get("content") or "").strip()]
    if allow_stale:
        return valid_memos
    if (
        int(data.get("cache_version", 0) or 0) >= _RECENT_CACHE_VERSION
        and data.get("date") == today_iso
        and int(data.get("days", 0) or 0) >= int(days)
        and (time.time() - float(data.get("fetched_ts", 0) or 0)) < _RECENT_TTL_SECONDS
    ):
        return valid_memos
    return None


def get_recent_flomo_memos(
    days: int = 14,
    max_items: int = 6,
    force: bool = False,
    bill_filter_fn: Optional[Callable[[str], bool]] = None,
    data_dir: Optional[str] = None,
    endpoint: str = FLOMO_MCP_URL,
    token: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch and locally cache the user's recent N days of Flomo memos (diaries prioritized, bills excluded)."""
    base_dir = data_dir if data_dir is not None else _data_dir()
    today_iso = datetime.date.today().isoformat()
    cap = max(1, int(max_items or 6))

    if not force and base_dir:
        cached = _read_recent_cache(base_dir, today_iso, days, allow_stale=False)
        if cached is not None:
            return cached[:cap]

    tok = token if token is not None else load_flomo_token(base_dir)
    if not tok:
        if base_dir:
            stale = _read_recent_cache(base_dir, today_iso, days, allow_stale=True)
            if stale:
                return stale[:cap]
        return []

    with _RECENT_LOCK:
        if not force and base_dir:
            cached = _read_recent_cache(base_dir, today_iso, days, allow_stale=False)
            if cached is not None:
                return cached[:cap]
        try:
            client = FlomoMcpClient(tok, endpoint=endpoint, timeout=15)
            client.initialize()
            client.list_tools()
            memos = client.fetch_recent_memos(days=days, bill_filter_fn=bill_filter_fn, limit=30)
            if base_dir:
                bounded_memos = []
                for m in memos[:16]:
                    mc = dict(m)
                    mc["content"] = str(mc.get("content") or "")[:800]
                    bounded_memos.append(mc)
                _write_json(
                    _recent_cache_path(base_dir),
                    {
                        "cache_version": _RECENT_CACHE_VERSION,
                        "date": today_iso,
                        "days": int(days),
                        "fetched_ts": time.time(),
                        "synced_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "memos": bounded_memos,
                    },
                )
            return memos[:cap]
        except Exception:
            if base_dir:
                stale = _read_recent_cache(base_dir, today_iso, days, allow_stale=True)
                if stale:
                    return stale[:cap]
            return []


# ── Multi-Year On This Day Sync & Background Runner ─────────────────────────


def _format_memos_markdown(memos: List[Dict[str, Any]]) -> str:
    blocks: List[str] = []
    for m in memos:
        t = m.get("time", "").strip()
        c = m.get("content", "").strip()
        if not c:
            continue
        blocks.append(f"#### {t}\n{c}" if t else c)
    return "\n\n".join(blocks).strip()


def sync_on_this_day(
    years: List[int],
    mmdd: str,
    date_iso: str,
    bill_filter_fn: Optional[Callable[[str], bool]] = None,
    endpoint: str = FLOMO_MCP_URL,
    token: Optional[str] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    tok = token if token is not None else load_flomo_token()
    if not tok:
        return False, "no_token", {}

    unique_years = sorted({int(y) for y in years if 2006 <= int(y) < 2100}, reverse=True)[:6]
    if not unique_years:
        cur_yr = int(date_iso[:4])
        unique_years = [cur_yr - 1, cur_yr - 2, cur_yr - 3]

    try:
        client = FlomoMcpClient(tok, endpoint=endpoint)
        client.initialize()
        client.list_tools()

        years_map: Dict[str, Any] = {}
        for yr in unique_years:
            target_ymd = f"{yr:04d}-{mmdd}"
            memos = client.fetch_memos_for_date(target_ymd, bill_filter_fn=bill_filter_fn)
            md_body = _format_memos_markdown(memos)
            diary_md = _format_memos_markdown([m for m in memos if m.get("is_diary")])
            years_map[str(yr)] = {
                "synced": True,
                "date": target_ymd,
                "count": len(memos),
                "excerpt": _extract_excerpt(diary_md) or _extract_excerpt(md_body),
                "content": md_body[:24000],
                "memos": memos[:30],
            }

        cache_obj = {
            "cache_version": _CACHE_VERSION,
            "date": date_iso,
            "mmdd": mmdd,
            "synced_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "years": years_map,
        }
        cp = _cache_path()
        if cp:
            _write_json(cp, cache_obj)
        return True, "ok", cache_obj
    except Exception as exc:
        return False, str(exc), {}


def sync_on_this_day_async(
    years: List[int],
    mmdd: str,
    date_iso: str,
    bill_filter_fn: Optional[Callable[[str], bool]] = None,
    on_done: Optional[Callable[[bool, str], None]] = None,
    invalidate_cb: Optional[Callable[[], None]] = None,
    force: bool = False,
) -> Tuple[bool, str]:
    tok = load_flomo_token()
    if not tok:
        return False, "no_token"
    if not force and load_flomo_cache(date_iso):
        return False, "already_cached"

    with _SYNC_LOCK:
        if date_iso in _IN_FLIGHT:
            return False, "in_flight"
        _IN_FLIGHT.add(date_iso)

    def _notify(ok: bool, msg: str) -> None:
        if on_done is None:
            return
        taskman = getattr(mw, "taskman", None) if mw is not None else None
        if taskman is not None and hasattr(taskman, "run_on_main"):
            try:
                taskman.run_on_main(lambda: on_done(ok, msg))
                return
            except Exception:
                pass
        if QTimer is not None:
            try:
                QTimer.singleShot(0, lambda: on_done(ok, msg))
                return
            except Exception:
                pass
        on_done(ok, msg)

    def _worker() -> None:
        try:
            ok, msg, _ = sync_on_this_day(
                years, mmdd, date_iso, bill_filter_fn=bill_filter_fn, token=tok
            )
            if ok and callable(invalidate_cb):
                invalidate_cb()
            _notify(ok, msg)
        except Exception as exc:
            _notify(False, str(exc))
        finally:
            with _SYNC_LOCK:
                _IN_FLIGHT.discard(date_iso)

    threading.Thread(target=_worker, daemon=True).start()
    return True, "started"
