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

_SYNC_LOCK = threading.Lock()
_IN_FLIGHT: set[str] = set()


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
    except Exception:
        return default


def _write_json(path: str, data: Any, private_perms: bool = False) -> bool:
    if not path:
        return False
    tmp = f"{path}.tmp.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        if private_perms and os.name == "posix":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _token_path() -> str:
    d = _data_dir()
    return os.path.join(d, _TOKEN_FILE) if d else ""


def _cache_path() -> str:
    d = _data_dir()
    return os.path.join(d, _CACHE_FILE) if d else ""


def load_flomo_token() -> str:
    data = _read_json(_token_path(), {})
    if isinstance(data, dict):
        tok = str(data.get("token", "") or "").strip()
        if tok.lower().startswith("bearer "):
            tok = tok[7:].strip()
        return tok
    return ""


def has_flomo_token() -> bool:
    return bool(load_flomo_token())


def clear_flomo_cache() -> None:
    cp = _cache_path()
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
    if isinstance(data, dict) and data.get("date") == date_iso and isinstance(data.get("years"), dict):
        return data
    return None


# ── Helpers for Cleaning & Date Verification ────────────────────────────────


_TAG_RE = re.compile(r"<[^>]+>")
_YMD_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_HMS_RE = re.compile(r"(?:^|[\sT])(\d{1,2}:\d{2}(?::\d{2})?)")
_DIARY_TAG_RE = re.compile(
    r"(?:^|\s)#(?:diary|日记|日志|journal|daily)(?:/[^\s#]+)?(?=\s|$|[，。,.!?！？])",
    re.IGNORECASE,
)


def _html_to_text(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).replace("\r\n", "\n")
    if "<" in text and ">" in text:
        text = re.sub(r"</(?:p|div|li|h[1-6])>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = _TAG_RE.sub("", text)
    text = _html_mod.unescape(text)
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
        schema = tool_schema.get("inputSchema") or {}
        props = schema.get("properties") if isinstance(schema, dict) else {}
        if not isinstance(props, dict):
            props = {}
        args: Dict[str, Any] = {}

        date_pairs = (
            ("start_date", "end_date", target_ymd, target_ymd),
            ("from", "to", target_ymd, target_ymd),
            ("from_date", "to_date", target_ymd, target_ymd),
            ("start_time", "end_time", f"{target_ymd} 00:00:00", f"{target_ymd} 23:59:59"),
            ("created_after", "created_before", f"{target_ymd}T00:00:00", f"{target_ymd}T23:59:59"),
            ("start", "end", target_ymd, target_ymd),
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
            args["date"] = target_ymd

        for lim_k in ("limit", "page_size", "count", "size"):
            if lim_k in props:
                args[lim_k] = 20
                break

        required = schema.get("required") if isinstance(schema, dict) else []
        if isinstance(required, list):
            for req_k in required:
                if req_k not in args:
                    args[req_k] = target_ymd if "date" in req_k.lower() else ""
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

        missing_ids: List[str] = []
        for m in memos:
            has_body = bool(str(m.get("content") or m.get("text") or "").strip())
            mid = str(m.get("slug") or m.get("memo_id") or m.get("id") or "").strip()
            if not has_body and mid:
                missing_ids.append(mid)
        if not missing_ids:
            return memos

        props = ((batch_tool.get("inputSchema") or {}).get("properties") or {})
        param_key = next((k for k in ("ids", "slugs", "memo_ids") if k in props), "ids")
        res = self._rpc("tools/call", {"name": batch_tool["name"], "arguments": {param_key: missing_ids}})
        hydrated = self._extract_memo_dicts(res)
        by_id: Dict[str, Dict[str, Any]] = {}
        for h in hydrated:
            hid = str(h.get("slug") or h.get("memo_id") or h.get("id") or "").strip()
            if hid:
                by_id[hid] = h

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
                "content": md_body[:6000],
                "memos": memos[:30],
            }

        cache_obj = {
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
        if QTimer is not None and mw is not None:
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
