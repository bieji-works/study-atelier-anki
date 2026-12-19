# -*- coding: utf-8 -*-
"""
Study Atelier × On This Day (那年今日) Time Capsule
====================================================

Combines Anki's multi-year ``revlog`` history, Obsidian Daily Notes,
optional Flomo / extra diary exports, and optional ChatGPT synthesis
into a zero-clutter Scholar Ribbon slot + Liquid Glass Time Capsule modal.
"""

from __future__ import annotations

import copy
import datetime
import html as _html_mod
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from aqt import mw
    from aqt.qt import QApplication, QDesktopServices, QTimer, QUrl
except ImportError:
    mw = None  # type: ignore
    QApplication = None  # type: ignore
    QDesktopServices = None  # type: ignore
    QTimer = None  # type: ignore
    QUrl = None  # type: ignore

try:
    from . import flomo_mcp
except Exception:
    flomo_mcp = None  # type: ignore

_DATA_DIRNAME = "SynapsePro_Data"
_PINS_FILE = "on_this_day_pins.json"
_CACHE_FILE = "on_this_day_cache.json"
_AI_SECRET_FILE = "on_this_day_ai.json"

_CACHE_LOCK = threading.Lock()
_JSON_FILE_LOCK = threading.Lock()
_JSON_FILE_CACHE: Dict[str, Tuple[Tuple[int, int], Any]] = {}
_WARN_LAST_TS: Dict[str, float] = {}
_OBS_DIR_CACHE: Tuple[float, str] = (0.0, "")
_MEM_PAYLOAD_CACHE: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
_AI_IN_FLIGHT: set[str] = set()


def _warn_throttled(key: str, exc: Any) -> None:
    now = time.monotonic()
    with _JSON_FILE_LOCK:
        prev = _WARN_LAST_TS.get(key, 0.0)
        if now - prev < 60.0:
            return
        _WARN_LAST_TS[key] = now
    print(f"StudyAtelier WARN [on_this_day:{key}]: {exc}")


# ── Profile Storage Paths & Safe JSON Helpers ───────────────────────────────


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
    if not path:
        return copy.deepcopy(default)
    try:
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        with _JSON_FILE_LOCK:
            _JSON_FILE_CACHE.pop(path, None)
        return copy.deepcopy(default)

    with _JSON_FILE_LOCK:
        cached = _JSON_FILE_CACHE.get(path)
        if cached is not None and cached[0] == sig:
            return copy.deepcopy(cached[1])

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        _warn_throttled(f"read:{os.path.basename(path)}", exc)
        return copy.deepcopy(default)

    with _JSON_FILE_LOCK:
        _JSON_FILE_CACHE[path] = (sig, copy.deepcopy(data))
    return data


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
        try:
            st = os.stat(path)
            with _JSON_FILE_LOCK:
                _JSON_FILE_CACHE[path] = ((st.st_mtime_ns, st.st_size), copy.deepcopy(data))
        except OSError:
            with _JSON_FILE_LOCK:
                _JSON_FILE_CACHE.pop(path, None)
        return True
    except Exception as exc:
        _warn_throttled(f"write:{os.path.basename(path)}", exc)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def invalidate_cache() -> None:
    global _OBS_DIR_CACHE
    with _CACHE_LOCK:
        _MEM_PAYLOAD_CACHE.clear()
        _OBS_DIR_CACHE = (0.0, "")
    with _JSON_FILE_LOCK:
        _JSON_FILE_CACHE.clear()


# ── AI Key Storage (isolated from addon_settings.json) ──────────────────────


def _ai_secret_path() -> str:
    d = _data_dir()
    return os.path.join(d, _AI_SECRET_FILE) if d else ""


def load_ai_api_key() -> str:
    data = _read_json(_ai_secret_path(), {})
    if isinstance(data, dict):
        return str(data.get("api_key", "") or "").strip()
    return ""


def get_ai_secret_status() -> bool:
    return bool(load_ai_api_key())


def save_ai_api_key(key: str) -> bool:
    p = _ai_secret_path()
    if not p:
        return False
    cur = _read_json(p, {})
    if not isinstance(cur, dict):
        cur = {}
    cur["api_key"] = str(key or "").strip()
    return _write_json(p, cur, private_perms=True)


def load_xai_api_key() -> str:
    data = _read_json(_ai_secret_path(), {})
    if isinstance(data, dict):
        return str(data.get("xai_api_key", "") or "").strip()
    return ""


def get_xai_secret_status() -> bool:
    return bool(load_xai_api_key())


def save_xai_api_key(key: str) -> bool:
    p = _ai_secret_path()
    if not p:
        return False
    cur = _read_json(p, {})
    if not isinstance(cur, dict):
        cur = {}
    cur["xai_api_key"] = str(key or "").strip()
    return _write_json(p, cur, private_perms=True)


# ── Pinned ChatGPT / Reflection Cards ───────────────────────────────────────


FLOMO_WEB_URL = "https://v.flomoapp.com/mine/"

_SELF_PROMPT_MARKERS = (
    "请调用你在 ChatGPT 里连接的",
    "Please use your connected",
    "Keep the reply compact so I can copy it",
    "请直接输出精炼卡片内容（我复制你的回复后",
    "粘贴并发送给 ChatGPT 后",
)


def _is_self_generated_prompt(text: str) -> bool:
    clean = str(text or "").strip()
    if not clean:
        return False
    return any(marker in clean for marker in _SELF_PROMPT_MARKERS)


def _pins_path() -> str:
    d = _data_dir()
    return os.path.join(d, _PINS_FILE) if d else ""


def _load_pin_for(mmdd: str) -> Optional[Dict[str, str]]:
    data = _read_json(_pins_path(), {})
    if isinstance(data, dict) and isinstance(data.get(mmdd), dict):
        entry = data[mmdd]
        text = str(entry.get("text", "") or "").strip()
        if text and not _is_self_generated_prompt(text):
            return {
                "text": text,
                "source": str(entry.get("source", "ChatGPT") or "ChatGPT"),
                "date": str(entry.get("date", "") or ""),
            }
    return None


def save_pin(text: str, source: str = "ChatGPT", today: Optional[datetime.date] = None) -> Tuple[bool, str]:
    clean = str(text or "").strip()
    if not clean:
        return False, "empty"
    if len(clean) > 4000:
        clean = clean[:4000]
    p = _pins_path()
    if not p:
        return False, "no_profile"
    d = today or datetime.date.today()
    mmdd = d.strftime("%m-%d")
    raw_pins = _read_json(p, {})
    all_pins: Dict[str, Any] = {}
    if isinstance(raw_pins, dict):
        for k, v in raw_pins.items():
            ks = str(k or "").strip()
            if re.match(r"^\d{2}-\d{2}$", ks) and isinstance(v, dict):
                all_pins[ks] = v
    all_pins[mmdd] = {
        "text": clean,
        "source": str(source or "ChatGPT").strip()[:40] or "ChatGPT",
        "date": d.isoformat(),
    }
    if len(all_pins) > 366:
        ordered = sorted(all_pins.items(), key=lambda kv: str(kv[1].get("date") or ""), reverse=True)[:366]
        all_pins = dict(ordered)
    ok = _write_json(p, all_pins)
    invalidate_cache()
    return ok, ("ok" if ok else "write_failed")


def clear_pin(today: Optional[datetime.date] = None) -> bool:
    p = _pins_path()
    if not p:
        return False
    d = today or datetime.date.today()
    mmdd = d.strftime("%m-%d")
    all_pins = _read_json(p, {})
    if isinstance(all_pins, dict) and mmdd in all_pins:
        all_pins.pop(mmdd, None)
        ok = _write_json(p, all_pins)
        invalidate_cache()
        return ok
    return True


# ── Obsidian Auto-Discovery ─────────────────────────────────────────────────


def _obsidian_config_paths() -> List[str]:
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return [os.path.join(home, "Library", "Application Support", "obsidian", "obsidian.json")]
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA", "")
        return [os.path.join(appdata, "obsidian", "obsidian.json")] if appdata else []
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return [os.path.join(xdg, "obsidian", "obsidian.json")]


def _discover_obsidian_vaults() -> List[str]:
    vaults: List[Tuple[int, int, str]] = []
    for cfg_path in _obsidian_config_paths():
        data = _read_json(cfg_path, {})
        if not isinstance(data, dict):
            continue
        raw_vaults = data.get("vaults")
        if not isinstance(raw_vaults, dict):
            continue
        for v in raw_vaults.values():
            if not isinstance(v, dict):
                continue
            vp = str(v.get("path", "") or "").strip()
            if vp and os.path.isdir(vp):
                is_open = 1 if v.get("open") else 0
                ts = int(v.get("ts", 0) or 0)
                vaults.append((is_open, ts, vp))
    vaults.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [vp for _, _, vp in vaults]


def detect_obsidian_diary_dir() -> str:
    """Auto-detect the active Obsidian Daily Notes folder if present on disk (cached 60s)."""
    global _OBS_DIR_CACHE
    now_ts = time.monotonic()
    with _CACHE_LOCK:
        cached_ts, cached_dir = _OBS_DIR_CACHE
        if cached_ts > 0.0 and (now_ts - cached_ts) < 60.0:
            return cached_dir

    detected = ""
    for vault_path in _discover_obsidian_vaults():
        daily_cfg = _read_json(os.path.join(vault_path, ".obsidian", "daily-notes.json"), {})
        candidates: List[str] = []
        if isinstance(daily_cfg, dict) and daily_cfg.get("folder"):
            candidates.append(str(daily_cfg["folder"]).strip())
        periodic_cfg = _read_json(
            os.path.join(vault_path, ".obsidian", "plugins", "periodic-notes", "data.json"), {}
        )
        if isinstance(periodic_cfg, dict):
            daily_sec = periodic_cfg.get("daily")
            if isinstance(daily_sec, dict) and daily_sec.get("folder"):
                candidates.append(str(daily_sec["folder"]).strip())
        candidates.extend(["00日记", "Daily Notes", "Daily", "Journal", "日记", ""])
        for rel in candidates:
            full = os.path.normpath(os.path.join(vault_path, rel)) if rel else vault_path
            if os.path.isdir(full):
                if rel in ("", "00日记", "Daily Notes", "Daily", "Journal", "日记"):
                    try:
                        has_date_md = any(
                            re.match(r"^\d{4}[-_]?\d{2}[-_]?\d{2}\.md$", fn)
                            for fn in os.listdir(full)[:200]
                        )
                        if has_date_md or (isinstance(daily_cfg, dict) and daily_cfg.get("folder") == rel):
                            detected = full
                            break
                    except OSError:
                        continue
                else:
                    detected = full
                    break
        if detected:
            break

    with _CACHE_LOCK:
        _OBS_DIR_CACHE = (now_ts, detected)
    return detected


def resolve_obsidian_diary_dir(settings: Optional[Dict[str, Any]] = None) -> str:
    custom = str((settings or {}).get("otd_obsidian_dir", "") or "").strip()
    if custom:
        expanded = os.path.abspath(os.path.expanduser(custom))
        if os.path.isdir(expanded):
            return expanded
    return detect_obsidian_diary_dir()


# ── Diary & Flomo Parsers ───────────────────────────────────────────────────


_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_DATE_HEADING_RE = re.compile(r"^#{1,6}\s*(?:[^\w\u4e00-\u9fff]*\s*)?\d{4}[年\-/\.]\d{1,2}[月\-/\.]\d{1,2}日?\s*$")
_HEADING_LEVEL_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_BILL_HEADING_RE = re.compile(
    r"(?:收支记录|收支|账单|记账|支出|收入|财务|消费|预算|开销|发票|报销|理财|账目|"
    r"bills?|expenses?|finance|budget|spending|ledger|income|accounting)",
    re.IGNORECASE,
)
_BILL_LINE_RE = re.compile(
    r"^(?:[-*+]\s+|>\s*)?(?:\*\*|__)?(?:今日支出|今日收入|月度预算进度|月度预算|总支出|总收入|今日消费)(?:[\s:：*]|$)",
    re.IGNORECASE,
)
_BILL_TAG_RE = re.compile(
    r"#(?:账单|记账|收支|支出|消费|财务|预算|bill|bills|expense|expenses|finance)\b",
    re.IGNORECASE,
)
_INLINE_BILL_FIELD_RE = re.compile(
    r"\[(?:expense|income|budget|amount|cost|price|spending|bill|payment|"
    r"支出|收入|账单|预算|金额|消费|开销)::[^\]]*\]",
    re.IGNORECASE,
)
_FLOMO_HEADING_RE = re.compile(r"^(#{1,4})\s+.*flomo.*$", re.IGNORECASE)
_FLOMO_MIGRATION_BLOCK_RE = re.compile(
    r"<!--\s*flomo-migration-begin\b[^>]*-->(.*?)<!--\s*flomo-migration-end\s*-->",
    re.DOTALL | re.IGNORECASE,
)
_FLOMO_MEMO_BLOCK_RE = re.compile(
    r"<!--\s*flomo-memo\b[^>]*-->(.*?)<!--\s*/flomo-memo\s*-->",
    re.DOTALL | re.IGNORECASE,
)
_EMPTY_STUB_RE = re.compile(r"^(?:[-*_]{3,}|(?:[-*+]|\d+\.)\s*(?:\[[ xX]\])?\s*)$")


def _clean_markdown_body(raw: str) -> str:
    text = raw.lstrip("\ufeff")
    text = _FRONTMATTER_RE.sub("", text, count=1)
    text = _HTML_COMMENT_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _is_meaningful_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if _EMPTY_STUB_RE.match(s):
        return False
    if _BILL_LINE_RE.match(s) or _INLINE_BILL_FIELD_RE.search(s):
        return False
    return True


def is_bill_memo_text(text: str) -> bool:
    """Return True if a Flomo memo text is primarily a bill/finance entry."""
    clean = str(text or "").strip()
    if not clean:
        return False
    if _BILL_TAG_RE.search(clean) or _INLINE_BILL_FIELD_RE.search(clean):
        return True
    non_bill_lines = [
        ln.strip() for ln in clean.splitlines()
        if ln.strip() and not _BILL_LINE_RE.match(ln.strip())
    ]
    return not non_bill_lines


def _strip_bills_and_empty_sections(md_text: str) -> str:
    """Remove frontmatter, date headings, bill/finance sections, inline Dataview bill fields, and empty template headings."""
    if not md_text:
        return ""
    text = md_text.replace("\r\n", "\n").lstrip("\ufeff")
    text = _FRONTMATTER_RE.sub("", text, count=1)
    text = _HTML_COMMENT_RE.sub("", text)

    filtered_lines: List[str] = []
    skip_bill_level: Optional[int] = None
    for raw_line in text.splitlines():
        s = raw_line.strip()
        if _DATE_HEADING_RE.match(s):
            continue
        m_h = _HEADING_LEVEL_RE.match(s)
        if m_h:
            level = len(m_h.group(1))
            title = m_h.group(2).strip()
            if skip_bill_level is not None:
                if level <= skip_bill_level:
                    skip_bill_level = None
                else:
                    continue
            if _BILL_HEADING_RE.search(title):
                skip_bill_level = level
                continue
        elif skip_bill_level is not None:
            continue

        if _BILL_LINE_RE.match(s) or _INLINE_BILL_FIELD_RE.search(s):
            continue
        filtered_lines.append(raw_line.rstrip())

    # Iteratively prune empty headings (headings whose body before the next
    # sibling/parent heading or EOF contains only blank/hr/empty-list lines).
    lines = filtered_lines
    while True:
        headings: List[Tuple[int, int]] = []
        for idx, ln in enumerate(lines):
            m_h = _HEADING_LEVEL_RE.match(ln.strip())
            if m_h:
                headings.append((idx, len(m_h.group(1))))
        if not headings:
            break
        remove_indices: set[int] = set()
        for h_pos, (line_idx, lvl) in enumerate(headings):
            next_idx = headings[h_pos + 1][0] if h_pos + 1 < len(headings) else len(lines)
            next_lvl = headings[h_pos + 1][1] if h_pos + 1 < len(headings) else 0
            has_content = any(_is_meaningful_line(lines[k]) for k in range(line_idx + 1, next_idx))
            if not has_content and (next_lvl == 0 or next_lvl <= lvl):
                for k in range(line_idx, next_idx):
                    remove_indices.add(k)
        if not remove_indices:
            break
        lines = [ln for idx, ln in enumerate(lines) if idx not in remove_indices]

    # Trim leading/trailing blank & divider lines and collapse duplicate dividers.
    cleaned_lines: List[str] = []
    for ln in lines:
        s = ln.strip()
        if re.match(r"^[-*_]{3,}$", s):
            if not cleaned_lines or re.match(r"^[-*_]{3,}$", cleaned_lines[-1].strip()):
                continue
        cleaned_lines.append(ln)
    while cleaned_lines and (not cleaned_lines[0].strip() or re.match(r"^[-*_]{3,}$", cleaned_lines[0].strip())):
        cleaned_lines.pop(0)
    while cleaned_lines and (not cleaned_lines[-1].strip() or re.match(r"^[-*_]{3,}$", cleaned_lines[-1].strip())):
        cleaned_lines.pop()

    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def _filter_flomo_memos(raw_flomo: str) -> Tuple[str, int]:
    """Parse Flomo memos, strip finance/bill memos, and return cleaned markdown + count."""
    if not raw_flomo or not raw_flomo.strip():
        return "", 0
    raw = raw_flomo.replace("\r\n", "\n").lstrip("\ufeff")
    raw = _FRONTMATTER_RE.sub("", raw, count=1)

    memo_blocks = _FLOMO_MEMO_BLOCK_RE.findall(raw)
    if not memo_blocks:
        # Strip migration wrappers and outer Flomo header before fallback splitting.
        body = _HTML_COMMENT_RE.sub("", raw)
        lines = [
            ln for ln in body.splitlines()
            if not _FLOMO_HEADING_RE.match(ln.strip()) and not _DATE_HEADING_RE.match(ln.strip())
        ]
        joined = "\n".join(lines).strip()
        ts_pat = re.compile(
            r"(?m)^(?=#{1,4}\s+\d{1,2}:\d{2}(?::\d{2})?\s*$|(?:\[\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\]|\[\d{1,2}:\d{2}(?::\d{2})?\])\s*$)"
        )
        parts = [p.strip() for p in ts_pat.split(joined) if p.strip()]
        memo_blocks = parts if parts else ([joined] if joined else [])

    kept: List[str] = []
    for blk in memo_blocks:
        txt = _HTML_COMMENT_RE.sub("", blk).strip()
        if not txt:
            continue
        lines_out: List[str] = []
        for ln in txt.splitlines():
            s = ln.strip()
            if _FLOMO_HEADING_RE.match(s) or _DATE_HEADING_RE.match(s) or _BILL_LINE_RE.match(s) or _INLINE_BILL_FIELD_RE.search(s):
                continue
            lines_out.append(ln.rstrip())
        clean_blk = "\n".join(lines_out).strip()
        clean_blk = re.sub(r"^[-*_]{3,}\s*", "", clean_blk).strip()
        clean_blk = re.sub(r"\s*[-*_]{3,}$", "", clean_blk).strip()
        if not clean_blk or _BILL_TAG_RE.search(clean_blk):
            continue
        # Ensure there is real content beyond timestamp headers & hashtags.
        non_meta = [
            ln.strip()
            for ln in clean_blk.splitlines()
            if ln.strip()
            and not re.match(r"^#{1,4}\s+\d{1,2}:\d{2}(?::\d{2})?$", ln.strip())
            and not re.match(r"^\[\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\]$", ln.strip())
            and not re.match(r"^\[\d{1,2}:\d{2}(?::\d{2})?\]$", ln.strip())
            and not re.match(r"^#[A-Za-z0-9_\u4e00-\u9fff/\-]+(?:\s+#[A-Za-z0-9_\u4e00-\u9fff/\-]+)*$", ln.strip())
        ]
        if not non_meta:
            continue
        kept.append(re.sub(r"\n{3,}", "\n\n", clean_blk))

    return "\n\n".join(kept).strip(), len(kept)


def _extract_excerpt(body: str, max_len: int = 72) -> str:
    if not body:
        return ""
    fallback = ""
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _DATE_HEADING_RE.match(line):
            continue
        if re.match(r"^#{1,6}\s+", line):
            continue
        if re.match(r"^#[A-Za-z0-9_\u4e00-\u9fff/\-]+(?:\s+#[A-Za-z0-9_\u4e00-\u9fff/\-]+)*$", line):
            continue
        if re.match(r"^[-*_]{3,}$", line):
            continue
        if re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", line):
            continue
        if re.match(r"^\[(?:\d{4}-\d{2}-\d{2}\s+)?\d{1,2}:\d{2}(?::\d{2})?\]$", line):
            continue
        if re.match(r"^!\[.*\]\(.*\)$", line) or re.match(r"^!\[\[.*\]\]$", line):
            continue
        if _BILL_LINE_RE.match(line) or _INLINE_BILL_FIELD_RE.search(line):
            continue
        # Strip leading markdown list marker / quote / checkbox
        cleaned = re.sub(r"^(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+\.\s+|>\s+)", "", line)
        cleaned = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", cleaned)
        cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
        cleaned = re.sub(r"[`*_~]+", "", cleaned).strip()
        # Skip empty template prompt lines like "今日支出：" or bare "- "
        if not cleaned or cleaned.endswith((":", "：")) or cleaned in ("今日支出", "今日收入", "总支出"):
            continue
        if len(cleaned) >= 8:
            return (cleaned[: max_len - 1] + "…") if len(cleaned) > max_len else cleaned
        if not fallback and len(cleaned) >= 3:
            fallback = cleaned
    return fallback


_PERSONAL_DIARY_TAG_RE = re.compile(
    r"#(?:diary|日记|日志|journal|daily|随想|复盘|感悟|心情|反思)(?:/[\w\u4e00-\u9fff/\-]+|\b|(?=\s|$))",
    re.IGNORECASE,
)
_PERSONAL_CUE_RE = re.compile(
    r"(?:我|今天|昨晚|刚才|感觉|觉得|发现|突然|终于|希望|决定|其实|最近|开心|焦虑|复盘|思考|生活|自己|\bI\b|\btoday\b|\bfelt\b|\brealized\b)",
    re.IGNORECASE,
)
_EXCERPT_QA_RE = re.compile(
    r"(?m)(?:^(?:问|答|划线|摘录|高亮|引用)\s*[:：]|陈述笔记|问答笔记|书摘|摘录|#(?:Reading|Book|A1Book|读书)(?:/|\b|(?=\s|$)))",
    re.IGNORECASE,
)
_SNIPPET_TAG_RE = re.compile(r"#([\w\u4e00-\u9fff/\-]+)")
_SNIPPET_TS_HEADING_RE = re.compile(r"(?m)^#{1,4}\s+(\d{1,2}:\d{2}(?::\d{2})?)\s*$")


def _clean_snippet_body(raw_text: str) -> Tuple[str, str, str]:
    """Clean a raw memo/note block into (short_text, full_text, primary_tag)."""
    if not raw_text:
        return "", "", ""
    raw_norm = str(raw_text).replace("\r\n", "\n")
    tags = _SNIPPET_TAG_RE.findall(raw_norm)
    primary_tag = ""
    for tg in tags:
        cand = f"#{tg}"
        if _PERSONAL_DIARY_TAG_RE.search(cand):
            primary_tag = cand
            break
    if not primary_tag and tags:
        primary_tag = f"#{tags[0]}"

    full_lines: List[str] = []
    short_lines: List[str] = []
    for raw_ln in raw_norm.splitlines():
        s = raw_ln.strip()
        if not s:
            if full_lines and full_lines[-1] != "":
                full_lines.append("")
            if short_lines and short_lines[-1] != "":
                short_lines.append("")
            continue
        if _DATE_HEADING_RE.match(s):
            continue
        if re.match(r"^#{1,4}\s+\d{1,2}:\d{2}(?::\d{2})?\s*$", s):
            continue
        if re.match(r"^[-*_]{3,}$", s):
            continue
        if re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", s):
            continue
        if re.match(r"^\[(?:\d{4}-\d{2}-\d{2}\s+)?\d{1,2}:\d{2}(?::\d{2})?\]$", s):
            continue
        if re.match(r"^!\[.*\]\(.*\)$", s) or re.match(r"^!\[\[.*\]\]$", s):
            continue
        if re.match(r"^#[A-Za-z0-9_\u4e00-\u9fff/\-]+(?:\s+#[A-Za-z0-9_\u4e00-\u9fff/\-]+)*$", s):
            continue
        if _BILL_LINE_RE.match(s) or _INLINE_BILL_FIELD_RE.search(s):
            continue
        # Strip heading markers while keeping meaningful section text, plus wikilinks/emphasis.
        base_clean = re.sub(r"^#{1,6}\s+", "", s)
        base_clean = re.sub(r"^(?:[-*+]\s+(?:\[[ xX]\]\s+)?|>\s+)", "", base_clean)
        base_clean = re.sub(r"<(https?://[^<>\s]+)>", r"\1", base_clean)
        base_clean = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", base_clean)

        # Preserve links in full_text for hover popover, while stripping markdown emphasis safely
        ln_full = re.sub(r"[`*_~]+", "", base_clean).strip()
        if ln_full and not ln_full.endswith((":", "：")) and ln_full not in ("今日支出", "今日收入", "总支出"):
            full_lines.append(ln_full)

        # Keep 2-line preview quote clean by converting [label](url) -> label and removing bare URL lines
        ln_short = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", base_clean)
        ln_short = re.sub(r"(?:^|\s)(?:URL|Link|链接)\s*[:：]\s*https?://\S+", "", ln_short, flags=re.IGNORECASE)
        ln_short = re.sub(r"https?://\S+", "", ln_short)
        ln_short = re.sub(r"[`*_~]+", "", ln_short).strip()
        if ln_short and not ln_short.endswith((":", "：")) and ln_short not in ("今日支出", "今日收入", "总支出"):
            short_lines.append(ln_short)

    while full_lines and full_lines[0] == "":
        full_lines.pop(0)
    while full_lines and full_lines[-1] == "":
        full_lines.pop()
    while short_lines and short_lines[0] == "":
        short_lines.pop(0)
    while short_lines and short_lines[-1] == "":
        short_lines.pop()

    full_text = "\n".join(full_lines).strip()
    if len(full_text) > 4000:
        full_text = full_text[:3999].rstrip() + "…"

    short_base = "\n".join(short_lines).strip() or full_text
    collapsed = re.sub(r"\s+", " ", short_base).strip()
    if len(collapsed) > 220:
        short_text = collapsed[:219].rstrip() + "…"
    else:
        short_text = collapsed
    return short_text, full_text, primary_tag


def _score_personal_snippet(raw_text: str, short_text: str, is_diary_hint: bool) -> int:
    score = 0
    if is_diary_hint or _PERSONAL_DIARY_TAG_RE.search(raw_text or ""):
        score += 50
    if _PERSONAL_CUE_RE.search(short_text or ""):
        score += 22
    txt_len = len(short_text or "")
    if 20 <= txt_len <= 320:
        score += 10
    if _EXCERPT_QA_RE.search(raw_text or ""):
        score -= 35
    return score


def _extract_personal_snippets(entry: Optional[Dict[str, Any]], source_name: str) -> List[Dict[str, Any]]:
    """Extract and rank personal/diary snippets over reading Q&A excerpts for a day entry."""
    if not entry:
        return []

    candidates: List[Tuple[str, str, str, bool]] = []  # (raw_text, time_label, url, is_diary_hint)
    memos = entry.get("memos")
    if isinstance(memos, list) and memos:
        for m in memos:
            if not isinstance(m, dict):
                continue
            raw_c = str(m.get("content", "") or "").strip()
            if not raw_c:
                continue
            candidates.append((
                raw_c,
                str(m.get("time", "") or "").strip(),
                str(m.get("url", "") or "").strip(),
                bool(m.get("is_diary")),
            ))
    else:
        content = str(entry.get("content", "") or "").strip()
        if content:
            matches = list(_SNIPPET_TS_HEADING_RE.finditer(content))
            if matches:
                lead = content[: matches[0].start()].strip()
                if lead:
                    candidates.append((lead, "", "", False))
                for idx, m in enumerate(matches):
                    end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
                    blk = content[m.end() : end].strip()
                    if blk:
                        candidates.append((blk, m.group(1).strip(), "", False))
            else:
                for blk in re.split(r"\n\s*\n+", content):
                    b_clean = blk.strip()
                    if b_clean:
                        candidates.append((b_clean, "", "", False))

    items: List[Tuple[int, int, Dict[str, Any]]] = []
    seen: set[str] = set()
    for raw_blk, time_lbl, url, is_diary_hint in candidates:
        if _BILL_TAG_RE.search(raw_blk):
            continue
        short_text, full_text, primary_tag = _clean_snippet_body(raw_blk)
        visible_chars = re.sub(r"\s+", "", short_text)
        if len(visible_chars) < 8:
            continue
        dedup_key = short_text[:60]
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        is_diary = bool(is_diary_hint or _PERSONAL_DIARY_TAG_RE.search(raw_blk))
        score = _score_personal_snippet(raw_blk, short_text, is_diary)
        tier = 1 if score >= 15 else 2
        tier_rank = 1 if tier == 1 else 0
        items.append((
            -tier_rank,
            -score,
            {
                "text": short_text,
                "full": full_text,
                "time": time_lbl,
                "tag": primary_tag,
                "is_diary": is_diary,
                "tier": tier,
                "source": source_name,
                "url": url,
            },
        ))

    items.sort(key=lambda row: (row[0], row[1]))
    return [row[2] for row in items[:16]]


def _locate_obsidian_daily_file(diary_dir: str, year: int, month: int, day: int) -> str:
    if not diary_dir or not os.path.isdir(diary_dir):
        return ""
    ymd_dash = f"{year:04d}-{month:02d}-{day:02d}"
    ymd_compact = f"{year:04d}{month:02d}{day:02d}"
    candidates = (
        os.path.join(diary_dir, f"{ymd_dash}.md"),
        os.path.join(diary_dir, f"{year:04d}", f"{ymd_dash}.md"),
        os.path.join(diary_dir, f"{year:04d}", f"{month:02d}", f"{ymd_dash}.md"),
        os.path.join(diary_dir, f"{ymd_compact}.md"),
    )
    return next((p for p in candidates if os.path.isfile(p)), "")


def _parse_obsidian_daily_file(file_path: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Split an Obsidian daily note into pure Obsidian diary and embedded Flomo memos, stripping bills."""
    if not file_path or not os.path.isfile(file_path):
        return None, None
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    except OSError:
        return None, None
    if not raw or not raw.strip():
        return None, None

    raw_norm = raw.replace("\r\n", "\n").lstrip("\ufeff")
    fm_match = _FRONTMATTER_RE.match(raw_norm)
    is_flomo_migration = bool(
        fm_match and re.search(r"(?im)^source:\s*flomo-migration\s*$", fm_match.group(1))
    )
    body = _FRONTMATTER_RE.sub("", raw_norm, count=1)

    flomo_chunks: List[str] = []
    for match in _FLOMO_MIGRATION_BLOCK_RE.finditer(body):
        flomo_chunks.append(match.group(1))
    remaining = _FLOMO_MIGRATION_BLOCK_RE.sub("", body)

    obs_remaining_lines: List[str] = []
    cur_flomo_lines: List[str] = []
    in_flomo_lvl: Optional[int] = None
    for ln in remaining.splitlines():
        s = ln.strip()
        m_h = _HEADING_LEVEL_RE.match(s)
        if m_h:
            lvl = len(m_h.group(1))
            if _FLOMO_HEADING_RE.match(s):
                if cur_flomo_lines:
                    flomo_chunks.append("\n".join(cur_flomo_lines))
                    cur_flomo_lines = []
                in_flomo_lvl = lvl
                continue
            if in_flomo_lvl is not None and lvl <= in_flomo_lvl:
                if cur_flomo_lines:
                    flomo_chunks.append("\n".join(cur_flomo_lines))
                    cur_flomo_lines = []
                in_flomo_lvl = None
        if in_flomo_lvl is not None:
            cur_flomo_lines.append(ln)
        else:
            obs_remaining_lines.append(ln)
    if cur_flomo_lines:
        flomo_chunks.append("\n".join(cur_flomo_lines))

    if is_flomo_migration and not flomo_chunks:
        flomo_chunks.append(body)
        obs_remaining_lines = []

    obsidian_uri = f"obsidian://open?path={urllib.parse.quote(file_path)}"
    obs_clean = _strip_bills_and_empty_sections("\n".join(obs_remaining_lines))
    obs_entry: Optional[Dict[str, Any]] = None
    if obs_clean:
        obs_display = obs_clean[:6000] + (
            "\n\n…（内容较长，点击「在 Obsidian 中打开」查看全文）" if len(obs_clean) > 6000 else ""
        )
        obs_entry = {
            "source": "Obsidian",
            "has_flomo": False,
            "excerpt": _extract_excerpt(obs_clean),
            "content": obs_display,
            "file_path": file_path,
            "obsidian_uri": obsidian_uri,
        }

    flomo_joined, flomo_count = _filter_flomo_memos("\n\n".join(flomo_chunks))
    flomo_entry: Optional[Dict[str, Any]] = None
    if flomo_joined:
        flomo_display = flomo_joined[:6000] + (
            "\n\n…（内容较长，点击「在 Obsidian 中打开」查看全文）" if len(flomo_joined) > 6000 else ""
        )
        flomo_entry = {
            "source": "Flomo",
            "has_flomo": True,
            "count": flomo_count,
            "excerpt": _extract_excerpt(flomo_joined),
            "content": flomo_display,
            "file_path": file_path,
            "obsidian_uri": obsidian_uri,
        }

    return obs_entry, flomo_entry


def read_obsidian_split_entries(
    diary_dir: str, year: int, month: int, day: int
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    target = _locate_obsidian_daily_file(diary_dir, year, month, day)
    if not target:
        return None, None
    return _parse_obsidian_daily_file(target)


def read_obsidian_entry(diary_dir: str, year: int, month: int, day: int) -> Optional[Dict[str, Any]]:
    obs_entry, _flomo_entry = read_obsidian_split_entries(diary_dir, year, month, day)
    return obs_entry


class _FlomoHtmlExtractor(HTMLParser):
    """Lightweight stdlib HTML parser for Flomo Web exports (``index.html``)."""

    def __init__(self, target_date: str) -> None:
        super().__init__()
        self.target_date = target_date
        self.memos: List[str] = []
        self._in_memo = False
        self._memo_depth = 0
        self._in_time = False
        self._in_content = False
        self._cur_time = ""
        self._cur_buf: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_map = dict(attrs)
        cls = str(attr_map.get("class") or "")
        if tag == "div" and "memo" in cls.split():
            self._in_memo = True
            self._memo_depth = 1
            self._cur_time = ""
            self._cur_buf = []
            return
        if not self._in_memo:
            return
        if tag == "div":
            self._memo_depth += 1
        if "time" in cls.split():
            self._in_time = True
        elif "content" in cls.split():
            self._in_content = True
        elif self._in_content and tag in ("p", "br", "li"):
            self._cur_buf.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if not self._in_memo:
            return
        if tag == "div":
            self._memo_depth -= 1
            if self._in_time:
                self._in_time = False
            elif self._in_content and self._memo_depth <= 1:
                self._in_content = False
            if self._memo_depth <= 0:
                if self.target_date in self._cur_time:
                    txt = re.sub(r"\n{3,}", "\n\n", "".join(self._cur_buf).strip())
                    if txt:
                        t_part = self._cur_time.strip()
                        self.memos.append(f"[{t_part}]\n{txt}")
                self._in_memo = False
                self._cur_time = ""
                self._cur_buf = []

    def handle_data(self, data: str) -> None:
        if not self._in_memo:
            return
        if self._in_time:
            self._cur_time += data
        elif self._in_content:
            self._cur_buf.append(_html_mod.unescape(data))


def _scan_extra_dir_for_date(extra_dir: str, year: int, month: int, day: int) -> Optional[Dict[str, Any]]:
    if not extra_dir or not os.path.isdir(extra_dir):
        return None
    ymd_dash = f"{year:04d}-{month:02d}-{day:02d}"
    ymd_compact = f"{year:04d}{month:02d}{day:02d}"

    for root, dirs, files in os.walk(extra_dir):
        rel_depth = os.path.relpath(root, extra_dir).count(os.sep) if root != extra_dir else 0
        if rel_depth >= 3:
            dirs[:] = []
        dirs[:] = [d for d in sorted(dirs) if not d.startswith(".")]
        for fn in sorted(files):
            low = fn.lower()
            if (ymd_dash in fn or ymd_compact in fn) and low.endswith((".md", ".txt")):
                fp = os.path.join(root, fn)
                try:
                    with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                        raw_txt = fh.read()
                    is_flomo_file = "flomo" in fp.lower()
                    if is_flomo_file:
                        body, memo_cnt = _filter_flomo_memos(raw_txt)
                    else:
                        body = _strip_bills_and_empty_sections(raw_txt)
                        memo_cnt = 0
                    if body:
                        return {
                            "source": "Flomo" if is_flomo_file else "Notes",
                            "has_flomo": is_flomo_file,
                            "count": memo_cnt,
                            "excerpt": _extract_excerpt(body),
                            "content": body[:6000],
                            "file_path": fp,
                            "obsidian_uri": "",
                        }
                except OSError:
                    continue

    # Check Flomo HTML export file (e.g., index.html)
    for html_name in ("index.html", "flomo.html"):
        hp = os.path.join(extra_dir, html_name)
        if os.path.isfile(hp):
            try:
                with open(hp, "r", encoding="utf-8", errors="replace") as fh:
                    raw_html = fh.read()
                if ymd_dash in raw_html:
                    parser = _FlomoHtmlExtractor(ymd_dash)
                    parser.feed(raw_html)
                    if parser.memos:
                        joined_raw = "\n\n".join(parser.memos)
                        joined, memo_cnt = _filter_flomo_memos(joined_raw)
                        if joined:
                            return {
                                "source": "Flomo",
                                "has_flomo": True,
                                "count": memo_cnt,
                                "excerpt": _extract_excerpt(joined),
                                "content": joined[:6000],
                                "file_path": hp,
                                "obsidian_uri": "",
                            }
            except Exception:
                pass
    return None


def _discover_extra_years(extra_dir: str, month: int, day: int, max_year: int) -> List[int]:
    if not extra_dir or not os.path.isdir(extra_dir):
        return []
    found: set[int] = set()
    mm_dd = f"{month:02d}-{day:02d}"
    mmdd = f"{month:02d}{day:02d}"
    pat_dash = re.compile(rf"(\d{{4}})-{re.escape(mm_dd)}")
    pat_comp = re.compile(rf"(\d{{4}}){re.escape(mmdd)}")
    for root, dirs, files in os.walk(extra_dir):
        rel_depth = os.path.relpath(root, extra_dir).count(os.sep) if root != extra_dir else 0
        if rel_depth >= 3:
            dirs[:] = []
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            m = pat_dash.search(fn) or pat_comp.search(fn)
            if m:
                yr = int(m.group(1))
                if 2000 <= yr < max_year:
                    found.add(yr)
    for html_name in ("index.html", "flomo.html"):
        hp = os.path.join(extra_dir, html_name)
        if os.path.isfile(hp):
            try:
                raw_html = open(hp, "r", encoding="utf-8", errors="replace").read()
                for m in pat_dash.finditer(raw_html):
                    yr = int(m.group(1))
                    if 2000 <= yr < max_year:
                        found.add(yr)
            except OSError:
                pass
    return sorted(found, reverse=True)


# ── Anki revlog On-This-Day Collector ───────────────────────────────────────


def _db_all(col_or_conn: Any, sql: str, params: Tuple[Any, ...] = ()) -> List[Tuple[Any, ...]]:
    db = getattr(col_or_conn, "db", None)
    if db is not None and hasattr(db, "all"):
        return list(db.all(sql, *params))
    if isinstance(col_or_conn, sqlite3.Connection):
        return list(col_or_conn.execute(sql, params).fetchall())
    return []


def _db_scalar(col_or_conn: Any, sql: str, params: Tuple[Any, ...] = ()) -> Any:
    rows = _db_all(col_or_conn, sql, params)
    return rows[0][0] if rows and rows[0] else None


def _deck_name_map(col_or_conn: Any) -> Dict[int, str]:
    dmap: Dict[int, str] = {}
    decks_mgr = getattr(col_or_conn, "decks", None)
    if decks_mgr is not None and hasattr(decks_mgr, "all_names_and_ids"):
        try:
            for item in decks_mgr.all_names_and_ids():
                did = int(getattr(item, "id", 0) or (item.get("id", 0) if isinstance(item, dict) else 0))
                name = str(getattr(item, "name", "") or (item.get("name", "") if isinstance(item, dict) else ""))
                if did and name:
                    dmap[did] = name
            if dmap:
                return dmap
        except Exception:
            pass
    if isinstance(col_or_conn, sqlite3.Connection):
        try:
            def _unicase_cf(a: str, b: str) -> int:
                al = unicodedata.normalize("NFKC", a).casefold()
                bl = unicodedata.normalize("NFKC", b).casefold()
                return (al > bl) - (al < bl)
            col_or_conn.create_collation("unicase", _unicase_cf)
            for did, name in col_or_conn.execute("SELECT id, name FROM decks").fetchall():
                dmap[int(did)] = str(name)
        except Exception:
            pass
    return dmap


def _short_deck_name(full_name: str) -> str:
    clean = str(full_name or "").replace("\x1f", "::")
    parts = [p for p in clean.split("::") if p]
    if not parts:
        return "Default"
    if len(parts) == 1:
        return parts[0]
    return parts[0] if len(parts) <= 2 else f"{parts[0]}::{parts[-1]}"


def _rollover_hour(col_or_conn: Any) -> int:
    try:
        if hasattr(col_or_conn, "get_config"):
            val = int(col_or_conn.get_config("rollover", 4) or 4)
            return max(0, min(23, val))
    except Exception:
        pass
    return 4


def _day_stats_from_revlog(
    col_or_conn: Any,
    target_date: datetime.date,
    cutoff_hour: int,
    tz: datetime.tzinfo,
    dmap: Dict[int, str],
) -> Optional[Dict[str, Any]]:
    start_dt = datetime.datetime(target_date.year, target_date.month, target_date.day, cutoff_hour, 0, tzinfo=tz)
    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = start_ms + 86400 * 1000
    rows = _db_all(
        col_or_conn,
        "SELECT cid, ease, time FROM revlog WHERE id >= ? AND id < ?",
        (start_ms, end_ms),
    )
    if not rows:
        return None

    reviews = len(rows)
    cids = {int(r[0]) for r in rows}
    total_ms = sum(int(r[2] or 0) for r in rows)
    minutes = round(total_ms / 60000.0, 1)
    answered = [int(r[1] or 0) for r in rows if int(r[1] or 0) in (1, 2, 3, 4)]
    passed = sum(1 for e in answered if e >= 2)
    accuracy = int(round((passed / len(answered)) * 100)) if answered else 0

    # Top decks
    deck_counts: Dict[str, int] = {}
    cid_list = list(cids)
    cid_to_did: Dict[int, int] = {}
    for idx in range(0, len(cid_list), 400):
        chunk = cid_list[idx : idx + 400]
        placeholders = ",".join("?" for _ in chunk)
        for card_id, did in _db_all(
            col_or_conn,
            f"SELECT id, did FROM cards WHERE id IN ({placeholders})",
            tuple(chunk),
        ):
            cid_to_did[int(card_id)] = int(did)

    for cid_val, _ease, _tm in rows:
        did = cid_to_did.get(int(cid_val), 0)
        if did and did in dmap:
            name = _short_deck_name(dmap[did])
            deck_counts[name] = deck_counts.get(name, 0) + 1

    top_decks = [
        {"name": name, "reviews": cnt}
        for name, cnt in sorted(deck_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
    ]

    return {
        "reviews": reviews,
        "cards": len(cids),
        "minutes": minutes,
        "accuracy": accuracy,
        "top_decks": top_decks,
    }


def collect_anki_on_this_day(
    col_or_conn: Any,
    today: Optional[datetime.date] = None,
) -> Tuple[Dict[str, Any], Dict[int, Dict[str, Any]]]:
    tz = datetime.datetime.now().astimezone().tzinfo or datetime.timezone.utc
    now_local = datetime.datetime.now(tz)
    cutoff = _rollover_hour(col_or_conn)
    if today is None:
        if now_local.hour < cutoff:
            today = (now_local - datetime.timedelta(days=1)).date()
        else:
            today = now_local.date()

    empty_today = {"reviews": 0, "cards": 0, "minutes": 0.0, "accuracy": 0, "top_decks": []}
    if col_or_conn is None:
        return empty_today, {}

    try:
        min_id = _db_scalar(col_or_conn, "SELECT MIN(id) FROM revlog")
    except Exception:
        return empty_today, {}

    dmap = _deck_name_map(col_or_conn)
    today_stats = _day_stats_from_revlog(col_or_conn, today, cutoff, tz, dmap) or empty_today

    years: Dict[int, Dict[str, Any]] = {}
    if min_id:
        min_year = datetime.datetime.fromtimestamp(int(min_id) / 1000.0, tz=tz).year
        for yr in range(max(2006, min_year), today.year):
            try:
                hist_date = datetime.date(yr, today.month, today.day)
            except ValueError:
                continue  # Feb 29 in non-leap years
            st = _day_stats_from_revlog(col_or_conn, hist_date, cutoff, tz, dmap)
            if st:
                years[yr] = st

    return today_stats, years


# ── Unified Dashboard Payload Builder ───────────────────────────────────────


def _effective_today(col_or_conn: Any) -> datetime.date:
    tz = datetime.datetime.now().astimezone().tzinfo or datetime.timezone.utc
    now_local = datetime.datetime.now(tz)
    cutoff = _rollover_hour(col_or_conn) if col_or_conn is not None else 4
    if now_local.hour < cutoff:
        return (now_local - datetime.timedelta(days=1)).date()
    return now_local.date()


def _ai_cache_path() -> str:
    d = _data_dir()
    return os.path.join(d, _CACHE_FILE) if d else ""


def _load_ai_digest(date_iso: str) -> Optional[Dict[str, str]]:
    data = _read_json(_ai_cache_path(), {})
    if isinstance(data, dict) and isinstance(data.get("ai_digest"), dict):
        d = data["ai_digest"]
        if d.get("date") == date_iso and (d.get("headline") or d.get("summary")):
            return {
                "date": str(d.get("date", "")),
                "headline": str(d.get("headline", "")),
                "summary": str(d.get("summary", "")),
                "model": str(d.get("model", "")),
                "generated_at": str(d.get("generated_at", "")),
            }
    return None


def get_dashboard_payload(
    col_or_conn: Any,
    settings: Optional[Dict[str, Any]] = None,
    streak: int = 0,
    today: Optional[datetime.date] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    cfg = settings or {}
    d_today = today or _effective_today(col_or_conn)
    date_iso = d_today.isoformat()
    mmdd = d_today.strftime("%m-%d")

    obsidian_dir = resolve_obsidian_diary_dir(cfg)
    extra_dir = str(cfg.get("otd_extra_notes_dir", "") or "").strip()
    if extra_dir:
        extra_dir = os.path.abspath(os.path.expanduser(extra_dir))
        if not os.path.isdir(extra_dir):
            extra_dir = ""

    revlog_total = 0
    if col_or_conn is not None:
        try:
            revlog_total = int(_db_scalar(col_or_conn, "SELECT COUNT(*) FROM revlog") or 0)
        except Exception:
            revlog_total = 0

    pin = _load_pin_for(mmdd)
    ai_digest = _load_ai_digest(date_iso)
    ai_enabled = bool(cfg.get("otd_ai_enabled", False))
    try:
        from . import ai_mind_studio
        ai_configured = bool(ai_mind_studio.resolve_llm_config(cfg, load_ai_api_key())["is_ready"])
    except Exception:
        ai_configured = bool(ai_enabled and get_ai_secret_status())
    note_source = "flomo" if str(cfg.get("otd_note_source", "obsidian") or "obsidian").strip().lower() == "flomo" else "obsidian"
    flomo_mcp_configured = bool(flomo_mcp and flomo_mcp.has_flomo_token())
    flomo_cloud_cache = (
        flomo_mcp.load_flomo_cache(date_iso)
        if (flomo_mcp and note_source == "flomo")
        else None
    )
    flomo_synced_at = str((flomo_cloud_cache or {}).get("synced_at", "") or "")

    cache_key = (
        date_iso,
        obsidian_dir,
        extra_dir,
        revlog_total,
        pin.get("text") if pin else "",
        ai_digest.get("headline") if ai_digest else "",
        ai_configured,
        note_source,
        flomo_mcp_configured,
        flomo_synced_at,
    )
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _MEM_PAYLOAD_CACHE.get(cache_key)
            if cached is not None:
                return cached

    today_stats, anki_years = collect_anki_on_this_day(col_or_conn, today=d_today)

    # Scan candidate historical years across Obsidian & Extra dirs too
    all_years = set(anki_years.keys())
    split_cache: Dict[int, Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]] = {}
    if obsidian_dir:
        for delta in range(1, 15):
            cand_yr = d_today.year - delta
            if cand_yr < 2006:
                break
            obs_e, flomo_e = read_obsidian_split_entries(obsidian_dir, cand_yr, d_today.month, d_today.day)
            if obs_e or flomo_e:
                split_cache[cand_yr] = (obs_e, flomo_e)
                all_years.add(cand_yr)
    for yr in _discover_extra_years(extra_dir, d_today.month, d_today.day, d_today.year):
        all_years.add(yr)
    cloud_years_map = (flomo_cloud_cache or {}).get("years") or {}
    if note_source == "flomo" and isinstance(cloud_years_map, dict):
        for yr_key, cy in cloud_years_map.items():
            try:
                cy_int = int(yr_key)
            except Exception:
                continue
            if cy_int < d_today.year and isinstance(cy, dict) and (cy.get("count", 0) or cy_int == d_today.year - 1):
                all_years.add(cy_int)

    years_list: List[Dict[str, Any]] = []
    for yr in sorted(all_years, reverse=True):
        anki_st = anki_years.get(yr)
        if yr in split_cache:
            obs_entry, flomo_embedded = split_cache[yr]
        elif obsidian_dir:
            obs_entry, flomo_embedded = read_obsidian_split_entries(obsidian_dir, yr, d_today.month, d_today.day)
        else:
            obs_entry, flomo_embedded = None, None
        extra = _scan_extra_dir_for_date(extra_dir, yr, d_today.month, d_today.day) if extra_dir else None

        # Merge embedded Flomo and optional extra folder strictly without mixing into Anki stats.
        flomo_entry = flomo_embedded
        if extra:
            if extra.get("has_flomo") or str(extra.get("source", "")).lower().startswith("flomo"):
                if flomo_entry:
                    merged_content = f"{flomo_entry['content']}\n\n{extra['content']}"
                    flomo_entry = {
                        **flomo_entry,
                        "count": int(flomo_entry.get("count", 0) or 0) + int(extra.get("count", 0) or 0),
                        "content": merged_content[:6000],
                    }
                else:
                    flomo_entry = extra
            else:
                if obs_entry:
                    merged_obs = f"{obs_entry['content']}\n\n--- {extra['source']} ---\n\n{extra['content']}"
                    obs_entry = {**obs_entry, "content": merged_obs[:6000]}
                else:
                    obs_entry = extra

        flomo_cloud_empty = False
        if note_source == "flomo" and isinstance(cloud_years_map, dict):
            cy = cloud_years_map.get(str(yr))
            if isinstance(cy, dict) and cy.get("synced"):
                if cy.get("count", 0) and cy.get("content"):
                    flomo_entry = {
                        "source": "Flomo",
                        "has_flomo": True,
                        "cloud_synced": True,
                        "count": int(cy.get("count", 0) or 0),
                        "excerpt": str(cy.get("excerpt", "") or ""),
                        "content": str(cy.get("content", "") or ""),
                        "memos": cy.get("memos") or [],
                        "file_path": "",
                        "obsidian_uri": "",
                    }
                elif flomo_entry is None:
                    flomo_cloud_empty = True

        if note_source == "obsidian":
            active_excerpt = obs_entry["excerpt"] if obs_entry else ""
            active_content = obs_entry["content"] if obs_entry else ""
        else:
            active_excerpt = flomo_entry["excerpt"] if flomo_entry else ""
            active_content = flomo_entry["content"] if flomo_entry else ""

        sources: List[str] = []
        if anki_st:
            sources.append("Anki")
        if note_source == "obsidian" and obs_entry:
            sources.append("Obsidian")
        elif note_source == "flomo" and flomo_entry:
            sources.append("Flomo")

        primary_note = obs_entry if note_source == "obsidian" else flomo_entry
        primary_source = "Obsidian" if note_source == "obsidian" else "Flomo"
        personal_snippets = _extract_personal_snippets(primary_note, primary_source)
        if personal_snippets and personal_snippets[0].get("tier") == 1:
            active_excerpt = personal_snippets[0]["text"]
        file_path = (primary_note or {}).get("file_path", "")
        obsidian_uri = (primary_note or {}).get("obsidian_uri", "")

        years_list.append({
            "year": yr,
            "years_ago": d_today.year - yr,
            "date": f"{yr:04d}-{d_today.month:02d}-{d_today.day:02d}",
            "anki": anki_st,
            "obsidian": obs_entry if note_source == "obsidian" else None,
            "flomo": flomo_entry if note_source == "flomo" else None,
            "has_obsidian": bool(obs_entry) if note_source == "obsidian" else False,
            "has_flomo": bool(flomo_entry) if note_source == "flomo" else False,
            "flomo_cloud_empty": flomo_cloud_empty,
            "active_excerpt": active_excerpt,
            "excerpt": active_excerpt,
            "personal_snippets": personal_snippets,
            "content": active_content,
            "file_path": file_path,
            "obsidian_uri": obsidian_uri,
            "sources": sources,
            "source_label": " · ".join(sources),
        })

    # Choose default year: prefer latest year matching the selected note source, else latest Anki year
    default_idx = 0
    matched_idx = None
    for idx, item in enumerate(years_list):
        has_note = item["has_flomo"] if note_source == "flomo" else item["has_obsidian"]
        if has_note:
            matched_idx = idx
            break
    if matched_idx is not None:
        default_idx = matched_idx
    else:
        for idx, item in enumerate(years_list):
            if item.get("anki"):
                default_idx = idx
                break

    last_year = d_today.year - 1
    last_year_anki = anki_years.get(last_year)

    flomo_sync_years = sorted(
        set(list(anki_years.keys()) + [d_today.year - k for k in range(1, 6)]),
        reverse=True,
    )[:6]

    payload = {
        "date": date_iso,
        "mmdd": mmdd,
        "date_label": f"{d_today.month}月{d_today.day}日",
        "streak": int(streak or 0),
        "today_stats": today_stats,
        "last_year": last_year,
        "last_year_anki": last_year_anki,
        "note_source": note_source,
        "years": years_list,
        "default_index": default_idx,
        "has_history": bool(years_list),
        "obsidian_dir": obsidian_dir,
        "extra_dir": extra_dir,
        "pin": pin,
        "ai_digest": ai_digest,
        "ai_configured": ai_configured,
        "ai_needs_fetch": bool(ai_configured and not ai_digest),
        "flomo_mcp_configured": flomo_mcp_configured,
        "flomo_mcp_synced_at": flomo_synced_at,
        "flomo_mcp_needs_sync": bool(note_source == "flomo" and flomo_mcp_configured and not flomo_cloud_cache),
        "flomo_sync_years": flomo_sync_years,
    }
    with _CACHE_LOCK:
        _MEM_PAYLOAD_CACHE.clear()
        _MEM_PAYLOAD_CACHE[cache_key] = payload
    return payload


# ── Cross-App Bridges: Obsidian Write / Open & ChatGPT Bridge ──────────────


def _open_external_url(url: str) -> bool:
    clean = str(url or "").strip()
    if not clean:
        return False
    try:
        if QDesktopServices is not None and QUrl is not None:
            if QDesktopServices.openUrl(QUrl(clean)):
                return True
    except Exception:
        pass
    if sys.platform == "darwin":
        try:
            subprocess.Popen(["open", clean])
            return True
        except Exception:
            pass
    return False


def open_url(url: str) -> bool:
    clean = str(url or "").strip()
    if not clean.startswith(("https://", "http://", "flomo://")):
        return False
    return _open_external_url(clean)


def open_obsidian_file(file_path: str, settings: Optional[Dict[str, Any]] = None) -> bool:
    if not file_path or not os.path.isfile(file_path):
        return False
    real_target = os.path.realpath(file_path)
    if not real_target.lower().endswith(".md"):
        return False

    # Validate target belongs inside resolved diary dir or a known Obsidian vault
    allowed_roots: List[str] = []
    diary_dir = resolve_obsidian_diary_dir(settings)
    if diary_dir:
        allowed_roots.append(os.path.realpath(diary_dir))
    for vp in _discover_obsidian_vaults():
        allowed_roots.append(os.path.realpath(vp))

    if not any(real_target == r or real_target.startswith(r + os.sep) for r in allowed_roots):
        return False

    return _open_external_url(f"obsidian://open?path={urllib.parse.quote(real_target)}")


def open_flomo_app(date_str: str = "") -> Tuple[bool, str]:
    clean_date = str(date_str or "").strip()
    if clean_date:
        _copy_to_clipboard(clean_date)
    if sys.platform == "darwin" and os.path.isdir("/Applications/flomo.app"):
        try:
            subprocess.Popen(["open", "-a", "flomo"])
            return True, "app"
        except Exception:
            pass
    return _open_external_url(FLOMO_WEB_URL), "web"


def open_flomo_web(date_str: str = "") -> bool:
    clean_date = str(date_str or "").strip()
    if clean_date:
        _copy_to_clipboard(clean_date)
    return _open_external_url(FLOMO_WEB_URL)


def create_flomo_memo(
    note_text: str,
    col_or_conn: Any,
    streak: int = 0,
    today: Optional[datetime.date] = None,
) -> Tuple[bool, str]:
    clean = str(note_text or "").strip()
    if not clean:
        return False, "empty"
    d_today = today or _effective_today(col_or_conn)
    today_stats, _ = collect_anki_on_this_day(col_or_conn, today=d_today)
    memo_body = (
        f"✨ Anki {d_today.isoformat()} · 复习 {today_stats['reviews']} 次"
        f"（{today_stats['cards']} 卡 · {today_stats['minutes']} 分钟 · 连续 {streak} 天）\n\n"
        f"{clean}\n#Anki"
    )
    _copy_to_clipboard(memo_body)
    uri = f"flomo://create?content={urllib.parse.quote(memo_body)}"
    if _open_external_url(uri):
        return True, "flomo_uri"
    return True, "clipboard"


def append_to_today_diary(
    note_text: str,
    settings: Optional[Dict[str, Any]],
    col_or_conn: Any,
    streak: int = 0,
    today: Optional[datetime.date] = None,
) -> Tuple[bool, str]:
    clean = str(note_text or "").strip()
    if not clean:
        return False, "empty"

    diary_dir = resolve_obsidian_diary_dir(settings)
    if not diary_dir or not os.path.isdir(diary_dir):
        return False, "no_diary_dir"

    d_today = today or _effective_today(col_or_conn)
    ymd = d_today.isoformat()
    target = os.path.realpath(os.path.join(diary_dir, f"{ymd}.md"))
    real_dir = os.path.realpath(diary_dir)
    if not (target.startswith(real_dir + os.sep)):
        return False, "invalid_path"

    today_stats, _ = collect_anki_on_this_day(col_or_conn, today=d_today)
    now_str = datetime.datetime.now().strftime("%H:%M")
    stat_line = (
        f"Anki 今日：复习 {today_stats['reviews']} 次（{today_stats['cards']} 张卡 · "
        f"{today_stats['minutes']} 分钟 · 连续 {streak} 天）"
    )
    block = f"\n\n### ✨ Anki 学习记录 ({now_str})\n> {stat_line}\n\n{clean}\n"

    tmp = f"{target}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        if not os.path.isfile(target):
            header = f"---\ndate: {ymd}\n---\n\n## 📅 {d_today.year}年{d_today.month}月{d_today.day}日\n"
            payload = header + block.lstrip("\n")
        else:
            with open(target, "r", encoding="utf-8") as fh:
                existing = fh.read()
            payload = existing + block
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp, target)
        invalidate_cache()
        return True, target
    except OSError as exc:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False, str(exc)


def build_chatgpt_prompt(payload: Dict[str, Any], zh: bool = True) -> str:
    today_st = payload.get("today_stats") or {}
    mmdd = payload.get("mmdd", "")
    years = payload.get("years") or []
    src = payload.get("note_source", "obsidian")
    src_label_zh = "Flomo" if src == "flomo" else "Obsidian 日记"
    src_label_en = "Flomo" if src == "flomo" else "Obsidian"

    lines: List[str] = []
    if zh:
        lines.append(f"请调用你在 ChatGPT 里连接的 {src_label_zh}、Notion 及个人记忆（Memory）工具，搜索我在往年「{mmdd}（那年今日）」以及今天的日记/笔记，并与下面 Anki 多年同日战绩结合，生成一份温暖、精炼的跨时空回顾：")
        lines.append("")
        lines.append(
            f"【今年今日 ({payload.get('date', '')})】"
            f"已复习 {today_st.get('reviews', 0)} 次 / {today_st.get('cards', 0)} 张卡 / "
            f"{today_st.get('minutes', 0)} 分钟 / 正确率 {today_st.get('accuracy', 0)}% / 当前连续 {payload.get('streak', 0)} 天"
        )
        for item in years[:4]:
            yr = item["year"]
            st = item.get("anki")
            anki_txt = (
                f"复习 {st['reviews']} 次 / {st['cards']} 张卡 / {st['minutes']} 分钟 / 正确率 {st['accuracy']}%"
                if st else "无 Anki 刷卡记录"
            )
            excerpt = item.get("active_excerpt") or item.get("excerpt") or f"（本地无摘录，请从连接的 {src_label_zh} / Memory 中检索）"
            lines.append(f"【{yr}-{mmdd}】Anki：{anki_txt}｜{src_label_zh}：{excerpt}")
        lines.append("")
        lines.append("请直接输出精炼卡片内容（我复制你的回复后，在 Anki 右侧点「📋 贴回回复」就能直接挂在首页）：")
        lines.append("1. 一句跨年对比微标题（35字以内）")
        lines.append(f"2. 100字左右的洞察（结合 {src_label_zh} 里的关注点与 Anki 坚持节奏）")
    else:
        lines.append(f"Please use your connected {src_label_en}, Notion, and ChatGPT Memory tools to search my notes from On This Day ({mmdd}) across years, and synthesize them with my Anki history below:")
        lines.append("")
        lines.append(
            f"Today ({payload.get('date', '')}): {today_st.get('reviews', 0)} reviews / "
            f"{today_st.get('cards', 0)} cards / {today_st.get('minutes', 0)} min / "
            f"{today_st.get('accuracy', 0)}% accuracy / {payload.get('streak', 0)}d streak"
        )
        for item in years[:4]:
            yr = item["year"]
            st = item.get("anki")
            anki_txt = (
                f"{st['reviews']} reviews, {st['cards']} cards, {st['minutes']} min"
                if st else "no Anki log"
            )
            excerpt = item.get("active_excerpt") or item.get("excerpt") or f"(search {src_label_en})"
            lines.append(f"- {yr}-{mmdd}: {anki_txt} | {src_label_en}: {excerpt}")
        lines.append("")
        lines.append("Keep the reply compact so I can copy it and click 'Paste Reply' back inside Anki: (1) a 1-line comparison headline (< 12 words), and (2) a ~70-word insight.")
    return "\n".join(lines)


def _read_from_clipboard() -> str:
    try:
        if QApplication is not None:
            cb = QApplication.clipboard()
            if cb is not None:
                txt = str(cb.text() or "").strip()
                if txt:
                    return txt
    except Exception:
        pass
    if sys.platform == "darwin":
        try:
            res = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout:
                return res.stdout.strip()
        except Exception:
            pass
    return ""


def pin_from_clipboard(source: str = "ChatGPT", today: Optional[datetime.date] = None) -> Tuple[bool, str]:
    txt = _read_from_clipboard()
    if not txt:
        return False, "clipboard_empty"
    if _is_self_generated_prompt(txt):
        return False, "still_prompt"
    return save_pin(txt, source=source, today=today)


def _copy_to_clipboard(text: str) -> None:
    try:
        if QApplication is not None:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(text)
                return
    except Exception:
        pass
    if sys.platform == "darwin":
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=3, check=False)
        except Exception:
            pass


def launch_chatgpt_bridge(payload: Dict[str, Any], zh: bool = True) -> Tuple[bool, str]:
    prompt = build_chatgpt_prompt(payload, zh=zh)
    _copy_to_clipboard(prompt)
    if sys.platform == "darwin" and os.path.isdir("/Applications/ChatGPT.app"):
        try:
            subprocess.Popen(["open", "-a", "ChatGPT"])
            return True, "app"
        except Exception:
            pass
    return _open_external_url("https://chatgpt.com"), "web"


# ── Optional OpenAI-Compatible Auto Digest ──────────────────────────────────


def _is_allowed_ai_endpoint(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        if parsed.scheme == "https" and parsed.netloc:
            return True
        if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1"):
            return True
    except Exception:
        pass
    return False


def trigger_ai_digest_async(
    col_or_conn: Any,
    settings: Optional[Dict[str, Any]],
    streak: int = 0,
    on_done: Optional[Callable[[bool, str], None]] = None,
    force: bool = False,
) -> Tuple[bool, str]:
    from . import ai_mind_studio

    cfg = settings or {}
    if not cfg.get("otd_ai_enabled", False):
        return False, "ai_disabled"
    api_key = load_ai_api_key()
    llm_conf = ai_mind_studio.resolve_llm_config(cfg, api_key)
    if not ai_mind_studio.is_allowed_endpoint(llm_conf["url"]):
        return False, "invalid_endpoint"
    if llm_conf["requires_key"] and not llm_conf["api_key"]:
        return False, "no_api_key"
    model = llm_conf["model"]

    payload = get_dashboard_payload(col_or_conn, cfg, streak=streak)
    date_iso = payload["date"]
    if not force and _load_ai_digest(date_iso):
        return False, "already_cached"

    with _CACHE_LOCK:
        if date_iso in _AI_IN_FLIGHT:
            return False, "in_flight"
        _AI_IN_FLIGHT.add(date_iso)

    prompt = build_chatgpt_prompt(payload, zh=True)
    system_prompt = (
        "You write concise, warm, grounded cross-year study reflections. "
        "Return strict JSON with keys 'headline' (<= 36 chars) and 'summary' (<= 160 chars)."
    )
    cfg_snapshot = dict(cfg)
    cache_file = _ai_cache_path()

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
            content = ai_mind_studio.call_llm_text(
                cfg_snapshot,
                api_key,
                system_prompt,
                prompt,
                max_tokens=360,
                temperature=0.5,
                timeout=22,
            )
            headline = ""
            summary = ""
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                try:
                    parsed = json.loads(json_match.group(0))
                    headline = str(parsed.get("headline", "") or "").strip()
                    summary = str(parsed.get("summary", "") or "").strip()
                except Exception:
                    pass
            if not summary:
                lines = [ln.strip("-* ") for ln in content.splitlines() if ln.strip()]
                headline = (lines[0][:40] if lines else "") or "跨年回顾"
                summary = "\n".join(lines[1:])[:360] if len(lines) > 1 else content[:360]

            if cache_file:
                existing = _read_json(cache_file, {})
                if not isinstance(existing, dict):
                    existing = {}
                existing["ai_digest"] = {
                    "date": date_iso,
                    "headline": headline[:60],
                    "summary": summary[:600],
                    "model": model,
                    "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                _write_json(cache_file, existing)
            invalidate_cache()
            _notify(True, "ok")
        except Exception as exc:
            _notify(False, str(exc))
        finally:
            with _CACHE_LOCK:
                _AI_IN_FLIGHT.discard(date_iso)

    threading.Thread(target=_worker, daemon=True).start()
    return True, "started"
