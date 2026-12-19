# -*- coding: utf-8 -*-
"""
Study Atelier × Multi-LLM Provider Hub & AI-Era Mind Studio
===========================================================

Provides:
1. Unified client and presets for 12 mainstream LLM providers
   (OpenAI/ChatGPT, Anthropic/Claude, Google Gemini, DeepSeek, Qwen,
   Kimi/Moonshot, Zhipu GLM, Doubao/Volcengine, xAI/Grok, OpenRouter,
   local Ollama, and Custom OpenAI-compatible endpoints).
2. Curated + AI-generated daily Mind Studio cards covering timeless quotes,
   logical fallacies, critical thinking drills, mental models, AI-era
   agency/inquiry, and cognitive biases.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import html as _html_mod
import json
import os
import random
import re
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from aqt import mw
    from aqt.qt import QTimer
except ImportError:
    mw = None  # type: ignore
    QTimer = None  # type: ignore


_DATA_DIRNAME = "SynapsePro_Data"
_CARDS_CACHE_FILE = "ai_mind_cards.json"
_RADAR_INBOX_FILE = "radar_inbox.json"
_RADAR_INBOX_VERSION = 1
_ON_THIS_DAY_SECRET_FILE = "on_this_day_ai.json"
_SECRETS_FILE = "ai_secrets.json"

_CACHE_LOCK = threading.Lock()
_JSON_MEM_LOCK = threading.Lock()
_JSON_MEM_CACHE: Dict[str, Tuple[Tuple[int, int], Any]] = {}
_WARN_LAST_TS: Dict[str, float] = {}
_IN_FLIGHT: set[str] = set()


def _warn_throttled(key: str, exc: Any) -> None:
    now = time.monotonic()
    with _JSON_MEM_LOCK:
        prev = _WARN_LAST_TS.get(key, 0.0)
        if now - prev < 60.0:
            return
        _WARN_LAST_TS[key] = now
    print(f"StudyAtelier WARN [ai_mind_studio:{key}]: {exc}")


def _read_json_cached(path: str, default: Any = None) -> Any:
    if not path:
        return copy.deepcopy(default)
    try:
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        with _JSON_MEM_LOCK:
            _JSON_MEM_CACHE.pop(path, None)
        return copy.deepcopy(default)

    with _JSON_MEM_LOCK:
        cached = _JSON_MEM_CACHE.get(path)
        if cached is not None and cached[0] == sig:
            return copy.deepcopy(cached[1])

    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        _warn_throttled(f"read:{os.path.basename(path)}", exc)
        return copy.deepcopy(default)

    with _JSON_MEM_LOCK:
        _JSON_MEM_CACHE[path] = (sig, copy.deepcopy(data))
    return data


def _update_json_cache_after_write(path: str, data: Any) -> None:
    if not path:
        return
    try:
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size)
        with _JSON_MEM_LOCK:
            _JSON_MEM_CACHE[path] = (sig, copy.deepcopy(data))
    except OSError:
        with _JSON_MEM_LOCK:
            _JSON_MEM_CACHE.pop(path, None)
_SESSION_OFFSET: int = 0
_RADAR_SESSION_ORDER: Dict[str, List[str]] = {}
_DAILY_PREFETCH_RETRY_AFTER: float = 0.0
_LAST_RADAR_ERROR: str = ""
_LAST_RADAR_ERROR_AT: str = ""


def get_last_radar_error() -> Tuple[str, str]:
    with _CACHE_LOCK:
        return _LAST_RADAR_ERROR, _LAST_RADAR_ERROR_AT


def _format_friendly_radar_error(raw: str, zh: bool = True) -> str:
    msg = str(raw or "").strip()
    low = msg.lower()
    if "x_auth_expired" in low:
        return "X 登录凭证已过期或被登出，请在设置重新登录 X" if zh else "X session expired — sign in again in Settings"
    if "x_rate_limited" in low:
        return "X 接口触发限流熔断，15 分钟后自动恢复" if zh else "X rate-limited; cooling down for 15 min"
    if "x_not_logged_in" in low:
        return "尚未登录内置 X 账号（可在「设置 → 主页」登录）" if zh else "Sign in to X in Settings > Dashboard first"
    if "user location is not supported" in low:
        return "当前网络地区暂不支持 Gemini 接口（请检查代理出口）" if zh else "Gemini API unsupported in current region (check proxy)"
    if any(tok in low for tok in ("invalid_token", "no_gemini_api_key", "no_xai_api_key", "no_api_key", "http 401", "http 403", "api_key_invalid")):
        return "API 密钥无效、缺失或已过期" if zh else "API key invalid, missing, or expired"
    if any(tok in low for tok in ("timed out", "timeout", "network_error", "temporary failure", "name resolution")):
        return "网络超时或离线，10 分钟后自动重试" if zh else "Network timeout/offline; will retry in 10 min"
    if "empty_rss_entries" in low or "empty_direct_entries" in low:
        return "所选关注源或 RSS 暂无最新有效条目" if zh else "No recent high-signal entries in followed sources"
    return msg[:64]


# ── Mainstream LLM Provider Registry ────────────────────────────────────────


LLM_PROVIDERS: List[Dict[str, Any]] = [
    {
        "id": "openai",
        "label_zh": "OpenAI (ChatGPT / GPT-6 · GPT-5.5)",
        "label_en": "OpenAI (ChatGPT / GPT-6 · GPT-5.5)",
        "api_type": "openai",
        "url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-6-luna",
        "models": ["gpt-6-luna", "gpt-6.2-sol", "gpt-6.3-astra", "gpt-5.5", "gpt-5.4-nano"],
        "requires_key": True,
    },
    {
        "id": "anthropic",
        "label_zh": "Anthropic (Claude 5.5 / 4.6)",
        "label_en": "Anthropic (Claude 5.5 / 4.6)",
        "api_type": "anthropic",
        "url": "https://api.anthropic.com/v1/messages",
        "default_model": "claude-sonnet-5-5",
        "models": ["claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5", "claude-sonnet-4-6", "claude-opus-4-6"],
        "requires_key": True,
    },
    {
        "id": "gemini",
        "label_zh": "Google Gemini (Gemini 4 / 3.8)",
        "label_en": "Google Gemini (Gemini 4 / 3.8)",
        "api_type": "openai",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "default_model": "gemini-3.8-flash",
        "models": ["gemini-3.8-flash", "gemini-4-hydrogen", "gemini-4-argon", "gemini-4-carbon", "gemini-3.5-flash-lite"],
        "requires_key": True,
    },
    {
        "id": "deepseek",
        "label_zh": "DeepSeek (深度求索)",
        "label_en": "DeepSeek",
        "api_type": "openai",
        "url": "https://api.deepseek.com/chat/completions",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "requires_key": True,
    },
    {
        "id": "qwen",
        "label_zh": "通义千问 (Qwen · 阿里云百炼)",
        "label_en": "Qwen (Alibaba DashScope)",
        "api_type": "openai",
        "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "default_model": "qwen3.7-plus",
        "models": ["qwen3.7-plus", "qwen3.8-flash", "qwen4-max", "qwen-plus", "qwen-max"],
        "requires_key": True,
    },
    {
        "id": "kimi",
        "label_zh": "Kimi (月之暗面 Moonshot)",
        "label_en": "Kimi (Moonshot AI)",
        "api_type": "openai",
        "url": "https://api.moonshot.cn/v1/chat/completions",
        "default_model": "kimi-k3.1-pro-highspeed",
        "models": ["kimi-k3.1-pro-highspeed", "kimi-k3.1-pro", "kimi-k3"],
        "requires_key": True,
    },
    {
        "id": "zhipu",
        "label_zh": "智谱清言 (GLM-5)",
        "label_en": "Zhipu AI (GLM-5)",
        "api_type": "openai",
        "url": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "default_model": "glm-5.3-flash",
        "models": ["glm-5.3-flash", "glm-5.3", "glm-5.2", "glm-5.1"],
        "requires_key": True,
    },
    {
        "id": "doubao",
        "label_zh": "豆包 · 火山方舟 (Doubao Seed)",
        "label_en": "Doubao (Volcengine Ark)",
        "api_type": "openai",
        "url": "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        "default_model": "doubao-seed-2-1-turbo",
        "models": ["doubao-seed-2-1-turbo", "doubao-seed-2-1-pro-260915", "doubao-seed-2-1-lite-260915", "doubao-seed-evolving"],
        "requires_key": True,
    },
    {
        "id": "xai",
        "label_zh": "xAI (Grok 4)",
        "label_en": "xAI (Grok 4)",
        "api_type": "openai",
        "url": "https://api.x.ai/v1/chat/completions",
        "default_model": "grok-4.3",
        "models": ["grok-4.3", "grok-4.7", "grok-4.6", "grok-4.20-0309-non-reasoning"],
        "requires_key": True,
    },
    {
        "id": "openrouter",
        "label_zh": "OpenRouter (多模型聚合网关)",
        "label_en": "OpenRouter (Multi-Model)",
        "api_type": "openai",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "default_model": "google/gemini-3.8-flash",
        "models": ["google/gemini-3.8-flash", "openai/gpt-6-luna", "anthropic/claude-sonnet-5-5", "deepseek/deepseek-chat"],
        "requires_key": True,
    },
    {
        "id": "ollama",
        "label_zh": "Ollama (本地模型 · 无需密钥)",
        "label_en": "Ollama (Local · No Key)",
        "api_type": "openai",
        "url": "http://localhost:11434/v1/chat/completions",
        "default_model": "qwen3:8b",
        "models": ["qwen3:8b", "llama3.3", "deepseek-r1:8b", "gemma3:4b"],
        "requires_key": False,
    },
    {
        "id": "custom",
        "label_zh": "自定义兼容接口 (Custom OpenAI-Compatible)",
        "label_en": "Custom OpenAI-Compatible",
        "api_type": "openai",
        "url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-6-luna",
        "models": [],
        "requires_key": True,
    },
]

_PROVIDER_BY_ID: Dict[str, Dict[str, Any]] = {p["id"]: p for p in LLM_PROVIDERS}


def get_provider_presets_for_ui(zh: bool = True) -> List[Dict[str, Any]]:
    return [
        {
            "id": p["id"],
            "label": p["label_zh"] if zh else p["label_en"],
            "api_type": p["api_type"],
            "url": p["url"],
            "default_model": p["default_model"],
            "models": list(p["models"]),
            "requires_key": bool(p["requires_key"]),
        }
        for p in LLM_PROVIDERS
    ]


def infer_provider_id(settings: Optional[Dict[str, Any]]) -> str:
    cfg = settings or {}
    pid = str(cfg.get("otd_ai_provider", "") or "").strip().lower()
    if pid in _PROVIDER_BY_ID:
        return pid
    url = str(cfg.get("otd_ai_api_url", "") or "").lower()
    for p in LLM_PROVIDERS:
        if p["id"] == "custom":
            continue
        parsed = urllib.parse.urlparse(p["url"])
        if parsed.netloc and parsed.netloc in url:
            return p["id"]
    return "custom" if url and "api.openai.com" not in url else "openai"


def is_allowed_endpoint(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        if parsed.scheme == "https" and parsed.netloc:
            return True
        if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1"):
            return True
    except Exception:
        pass
    return False


def _load_saved_api_key() -> str:
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            data_dir = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
            otd_fp = os.path.join(data_dir, _ON_THIS_DAY_SECRET_FILE)
            data = _read_json_cached(otd_fp, {})
            if isinstance(data, dict):
                key = str(data.get("api_key", "") or "").strip()
                if key:
                    return key
            legacy_fp = os.path.join(data_dir, _SECRETS_FILE)
            data = _read_json_cached(legacy_fp, {})
            if isinstance(data, dict):
                key = str(data.get("otd_ai_api_key", "") or data.get("api_key", "") or "").strip()
                if key:
                    return key
    except Exception:
        pass
    return ""


def _load_saved_xai_api_key() -> str:
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            otd_fp = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME, _ON_THIS_DAY_SECRET_FILE)
            data = _read_json_cached(otd_fp, {})
            if isinstance(data, dict):
                return str(data.get("xai_api_key", "") or "").strip()
    except Exception:
        pass
    return ""


def _safe_http_url(url: str) -> str:
    clean = str(url or "").strip()
    try:
        parsed = urllib.parse.urlparse(clean)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return clean
    except Exception:
        pass
    return ""


def _strip_think_tags(text: str) -> str:
    raw = str(text or "").strip()
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.S | re.I).strip()
    return cleaned or raw


def resolve_llm_config(settings: Optional[Dict[str, Any]], api_key: Optional[str] = None) -> Dict[str, Any]:
    cfg = settings or {}
    pid = infer_provider_id(cfg)
    preset = _PROVIDER_BY_ID.get(pid, _PROVIDER_BY_ID["openai"])
    enabled = bool(cfg.get("otd_ai_enabled", False))
    url = str(cfg.get("otd_ai_api_url", "") or preset["url"]).strip() or preset["url"]
    model = str(cfg.get("otd_ai_model", "") or preset["default_model"]).strip() or preset["default_model"]
    if pid == "gemini" or "generativelanguage.googleapis.com" in url.lower():
        model = model.lower()
    api_type = "anthropic" if (preset["api_type"] == "anthropic" or "api.anthropic.com" in url.lower()) else "openai"
    requires_key = bool(preset.get("requires_key", True)) and not (
        pid == "custom" and urllib.parse.urlparse(url).hostname in ("localhost", "127.0.0.1", "::1")
    )
    key = _load_saved_api_key() if api_key is None else str(api_key or "").strip()
    is_ready = bool(enabled and is_allowed_endpoint(url) and (bool(key) or not requires_key))
    return {
        "provider_id": pid,
        "label_zh": preset["label_zh"],
        "label_en": preset["label_en"],
        "api_type": api_type,
        "url": url,
        "model": model,
        "requires_key": requires_key,
        "api_key": key,
        "is_ready": is_ready,
    }


def call_llm_text(
    settings: Optional[Dict[str, Any]],
    api_key: Optional[str],
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 450,
    temperature: float = 0.7,
    timeout: int = 45,
) -> str:
    """Call OpenAI-compatible or Anthropic Messages API and return assistant text."""
    import urllib.error
    import urllib.request

    conf = resolve_llm_config(settings, api_key)
    url = conf["url"]
    if not is_allowed_endpoint(url):
        raise RuntimeError("invalid_endpoint")
    if conf["requires_key"] and not conf["api_key"]:
        raise RuntimeError("no_api_key")

    if conf["api_type"] == "anthropic":
        payload = {
            "model": conf["model"],
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": conf["api_key"],
            "anthropic-version": "2023-06-01",
            "User-Agent": "StudyAtelier-Anki/1.6",
        }
    else:
        model_l = str(conf["model"] or "").lower()
        is_openai_host = conf["provider_id"] == "openai" or "api.openai.com" in url.lower()
        is_gemini_host = conf["provider_id"] == "gemini" or "generativelanguage.googleapis.com" in url.lower()
        is_reasoning_model = is_gemini_host or any(
            tok in model_l for tok in ("reasoner", "r1", "thinking", "o1", "o3", "o4", "gpt-5", "gpt-6")
        )
        effective_max_tokens = max(
            int(max_tokens or 0),
            4096 if is_gemini_host else (2048 if is_reasoning_model else 450),
        )
        payload = {
            "model": conf["model"],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if not (is_openai_host and model_l.startswith(("o1", "o3", "o4"))):
            payload["temperature"] = temperature
        if is_gemini_host and any(v in model_l for v in ("gemini-4", "gemini-3", "gemini-2.5")):
            payload["reasoning_effort"] = "low"
        if is_openai_host and model_l.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4")):
            payload["max_completion_tokens"] = effective_max_tokens
        else:
            payload["max_tokens"] = effective_max_tokens
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "StudyAtelier-Anki/1.6",
        }
        if conf["api_key"]:
            headers["Authorization"] = f"Bearer {conf['api_key']}"

    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code}: {body[:160] or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"network_error: {exc.reason}") from exc

    obj = json.loads(raw)
    if conf["api_type"] == "anthropic":
        blocks = obj.get("content") or []
        parts = [str(b.get("text", "") or "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        out = _strip_think_tags("\n".join(p for p in parts if p))
        if not out:
            raise RuntimeError("empty_anthropic_response")
        return out

    choices = obj.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("empty_llm_choices")
    msg = choices[0].get("message") or {}
    raw_content = msg.get("content")
    if isinstance(raw_content, list):
        parts = [
            str(item.get("text", "") if isinstance(item, dict) else item or "")
            for item in raw_content
        ]
        joined = "\n".join(p for p in parts if p)
    else:
        joined = str(raw_content or "")
    content = _strip_think_tags(joined)
    if not content:
        finish_reason = choices[0].get("finish_reason") or "unknown"
        raise RuntimeError(f"empty_llm_content (finish_reason={finish_reason})")
    return content


# ── AI-Era Topics & Curated Mind Studio Library ─────────────────────────────


MIND_TOPICS: List[Dict[str, str]] = [
    {"id": "Random", "zh": "别急着AI", "en": "Age of AI"},
    {"id": "Watchlist", "zh": "关注雷达 · X / RSS 精选", "en": "Thinker Radar (X / RSS)"},
    {"id": "Quotes", "zh": "名人名句 · 思想之锚", "en": "Timeless Quotes"},
    {"id": "Fallacies", "zh": "逻辑谬误 · 辨谬训练", "en": "Logical Fallacies"},
    {"id": "CriticalThinking", "zh": "批判性思维 · 追问练习", "en": "Critical Thinking Drills"},
    {"id": "MentalModels", "zh": "思维模型 · 第一性原理", "en": "Mental Models & First Principles"},
    {"id": "AIAgency", "zh": "AI 时代主动性与驾驭力", "en": "AI-Age Agency & Inquiry"},
    {"id": "CognitiveBiases", "zh": "认知偏差与决策校准", "en": "Cognitive Biases & Decisions"},
]

_TOPIC_MAP: Dict[str, Dict[str, str]] = {t["id"]: t for t in MIND_TOPICS}
_CONCRETE_TOPICS = ("Quotes", "Fallacies", "CriticalThinking", "MentalModels", "AIAgency", "CognitiveBiases")


def normalize_topic(raw: Optional[str]) -> str:
    clean = str(raw or "").strip()
    if clean in _TOPIC_MAP:
        return clean
    return "Random"


CURATED_CARDS: List[Dict[str, str]] = [
    # ── 1. Quotes ────────────────────────────────────────────────────────────
    {
        "topic": "Quotes",
        "title_zh": "菲茨杰拉德 · 二元张力",
        "title_en": "F. Scott Fitzgerald · Dual Tension",
        "body_zh": "“检验一流智力的标准，是在头脑中同时存在两种截然相反的想法，而仍能保持正常行事的能力。”",
        "body_en": "\"The test of a first-rate intelligence is the ability to hold two opposed ideas in the mind at the same time, and still retain the ability to function.\"",
        "prompt_label_zh": "AI 时代启示",
        "prompt_label_en": "AI-Era Lens",
        "prompt_zh": "面对 AI 给出的流畅结论，练习同时写下「为什么它可能是对的」和「它在什么前提下会彻底失效」。",
        "prompt_en": "When an AI offers a fluent answer, write both why it could be true and the exact boundary where it fails.",
    },
    {
        "topic": "Quotes",
        "title_zh": "费曼 · 不自欺原则",
        "title_en": "Richard Feynman · First Principle of Honesty",
        "body_zh": "“第一原则是绝对不要欺骗自己——而你自己恰恰是最容易被欺骗的人。”",
        "body_en": "\"The first principle is that you must not fool yourself—and you are the easiest person to fool.\"",
        "prompt_label_zh": "思考锚点",
        "prompt_label_en": "Check Yourself",
        "prompt_zh": "今天看一张卡或一条新闻时，问自己：我是真的懂了，还是仅仅觉得这个表达「听起来很熟悉」？",
        "prompt_en": "Ask yourself today: do I truly grasp the mechanism, or does the phrasing merely sound familiar?",
    },
    {
        "topic": "Quotes",
        "title_zh": "赫伯特 · 西蒙 · 注意力经济学",
        "title_en": "Herbert Simon · Attention Scarcity",
        "body_zh": "“信息的丰富必然造成注意力的贫乏，我们需要在过多消耗注意力的信息流中高效分配它。”",
        "body_en": "\"A wealth of information creates a poverty of attention and a need to allocate that attention efficiently.\"",
        "prompt_label_zh": "AI 时代启示",
        "prompt_label_en": "AI-Era Lens",
        "prompt_zh": "生成式 AI 让内容供给趋近无限；真正稀缺的不是答案，而是你愿意把注意力押注在哪些问题上。",
        "prompt_en": "When AI makes text generation nearly free, scarce value shifts to what questions deserve your finite attention.",
    },
    {
        "topic": "Quotes",
        "title_zh": "帕斯卡 · 简短的代价",
        "title_en": "Blaise Pascal · Cost of Clarity",
        "body_zh": "“我把这封信写得长了，是因为我没有足够的时间把它写短。”",
        "body_en": "\"I have made this letter longer than usual because I have not had time to make it shorter.\"",
        "prompt_label_zh": "思维训练",
        "prompt_label_en": "Practice",
        "prompt_zh": "如果 AI 给了你 800 字分析，试着自己压缩成 1 句因果判断——压缩的过程就是真正提纯思考的过程。",
        "prompt_en": "Compress an 800-word AI output into one sharp causal sentence of your own; compression is where thinking happens.",
    },
    {
        "topic": "Quotes",
        "title_zh": "毕加索 · 提问比答案更稀有",
        "title_en": "Pablo Picasso · Questions Over Answers",
        "body_zh": "“计算机是无用的，它们只能给你提供答案。”",
        "body_en": "\"Computers are useless. They can only give you answers.\"",
        "prompt_label_zh": "AI 时代启示",
        "prompt_label_en": "AI-Era Lens",
        "prompt_zh": "当机器擅长回答“是什么”和“怎么做”，人的不可替代性在于定义“什么才值得去追问”。",
        "prompt_en": "As models master 'how', human agency lives in deciding 'what is worth asking in the first place'.",
    },
    {
        "topic": "Quotes",
        "title_zh": "波普尔 · 可证伪性",
        "title_en": "Karl Popper · Falsifiability",
        "body_zh": "“一个什么都能解释的理论，其实什么也没有解释。”",
        "body_en": "\"A theory that explains everything, explains nothing.\"",
        "prompt_label_zh": "排雷法则",
        "prompt_label_en": "Sharp Filter",
        "prompt_zh": "听到「事后怎么解释都成立」的观点时，追问一句：有什么观测结果能够推翻这个说法？",
        "prompt_en": "Whenever a claim fits every outcome retroactively, ask: what concrete observation could ever prove it wrong?",
    },
    # ── 2. Fallacies ─────────────────────────────────────────────────────────
    {
        "topic": "Fallacies",
        "title_zh": "稻草人谬误 · Straw Man",
        "title_en": "Straw Man Fallacy",
        "body_zh": "把对方复杂的真实立场悄悄偷换成一个更极端、更脆弱的靶子，然后再痛快地批倒这个假靶子。常见句式：“照你这么说，岂不是……？”",
        "body_en": "Distorting an opponent's actual argument into an extreme caricature because the caricature is far easier to defeat.",
        "prompt_label_zh": "反制提问",
        "prompt_label_en": "Counter-Move",
        "prompt_zh": "遇到夸张推论时，先用「钢铁人准则」重述：对方在最好版本下究竟在主张什么？",
        "prompt_en": "Apply the Steelman test first: what is the strongest, fairest version of the other side's actual claim?",
    },
    {
        "topic": "Fallacies",
        "title_zh": "虚假二分 · False Dilemma",
        "title_en": "False Dilemma",
        "body_zh": "把本来存在连续光谱或第三条路径的问题，强行包装成非 A 即 B 的站队题，如“要么完全拥抱 AI，要么被时代淘汰”。",
        "body_en": "Presenting two extreme options as the only possibilities when a wide spectrum or hybrid path exists.",
        "prompt_label_zh": "破局一问",
        "prompt_label_en": "Break the Frame",
        "prompt_zh": "强制自己写出至少 2 个被刻意隐藏的中间方案（比如「在哪些环节用 AI，哪些环节刻意手写」）。",
        "prompt_en": "Force yourself to name at least two unstated middle options before accepting an either-or framing.",
    },
    {
        "topic": "Fallacies",
        "title_zh": "幸存者偏差 · Survivorship Bias",
        "title_en": "Survivorship Bias",
        "body_zh": "只盯着走出来的高光样本总结规律，却忽略了带着完全相同做法却沉默退场的绝大多数“分母”。",
        "body_en": "Drawing conclusions solely from visible winners while ignoring the silent graveyard of identical attempts that failed.",
        "prompt_label_zh": "破局一问",
        "prompt_label_en": "Missing Denominator",
        "prompt_zh": "每次看到爆款成功学方法论，先问一句：做过同样动作但失败的「分母数据」在哪里？",
        "prompt_en": "Whenever you hear a winning formula, immediately ask: where is the missing denominator of those who tried it and failed?",
    },
    {
        "topic": "Fallacies",
        "title_zh": "后此即因谬误 · Post Hoc",
        "title_en": "Post Hoc Ergo Propter Hoc",
        "body_zh": "因为 B 发生在 A 之后，就断定 A 导致了 B。相关性和时间先后都不等于因果，背后常有共同的第三变量在起作用。",
        "body_en": "Assuming event A caused event B solely because A happened earlier in time, ignoring confounders or coincidence.",
        "prompt_label_zh": "验证三问",
        "prompt_label_en": "Causal Check",
        "prompt_zh": "问一句：是否存在既能引发 A 又能引发 B 的隐藏第三因素？换个时间窗口还成立吗？",
        "prompt_en": "Ask: could a hidden third factor drive both A and B, and does this link hold outside this time window?",
    },
    {
        "topic": "Fallacies",
        "title_zh": "诉诸权威谬误 · Appeal to Authority",
        "title_en": "False Appeal to Authority",
        "body_zh": "用“大专家 / 论文 / AI 都这么说”代替证据链本身。即便权威判断大概率正确，它依然只是线索而非结论。",
        "body_en": "Treating a prestigious title, citation, or confident AI voice as proof itself instead of examining the underlying evidence.",
        "prompt_label_zh": "AI 时代警惕",
        "prompt_label_en": "AI-Era Check",
        "prompt_zh": "大模型的冷静口吻极具“权威催眠感”；看到断言时追问：如果去掉头衔和术语，推理链条还站得住吗？",
        "prompt_en": "LLMs project serene authority; strip away the confident tone and ask whether the bare logic still holds.",
    },
    {
        "topic": "Fallacies",
        "title_zh": "基率谬误 · Base Rate Neglect",
        "title_en": "Base Rate Neglect",
        "body_zh": "被生动具体的个案细节吸引，完全忽视事件在总体中的先验概率。哪怕检测准确率 99%，若发病率仅千分之一，阳性仍大多是误报。",
        "body_en": "Judging likelihood from vivid anecdote while ignoring the underlying prior probability in the population.",
        "prompt_label_zh": "校准动作",
        "prompt_label_en": "Recalibrate",
        "prompt_zh": "做预测前先找「基准先验概率」，再看具体证据应该把它向上或向下修正多少。",
        "prompt_en": "Anchor first on the base rate before adjusting upward or downward for specific case evidence.",
    },
    # ── 3. CriticalThinking ──────────────────────────────────────────────────
    {
        "topic": "CriticalThinking",
        "title_zh": "挖掘隐含前提 · Hidden Premise",
        "title_en": "Surface the Hidden Premise",
        "body_zh": "大多数观点看似“结论明显”，是因为把最脆弱的一环悄悄藏进了未说出口的前提里。找到那个前提，往往比争论结论本身更关键。",
        "body_en": "Most persuasive claims hide their most fragile link inside an unstated assumption rather than in the conclusion.",
        "prompt_label_zh": "今日 30 秒练习",
        "prompt_label_en": "30-Second Drill",
        "prompt_zh": "随便找一条热搜断言：「X 说明人们越来越 Y」。试着写出中间必须成立但没写出来的那句隐藏假设。",
        "prompt_en": "Pick any bold headline claim today and write the unstated 'only if...' premise required for it to hold.",
    },
    {
        "topic": "CriticalThinking",
        "title_zh": "证伪测试 · Counterfactual Check",
        "title_en": "The Disconfirmation Test",
        "body_zh": "人类本能只搜集「支持自己」的证据，而真正的批判性思考者会主动设计一个实验或条件，专找能够推翻自己结论的反例。",
        "body_en": "Instead of hoarding confirming examples, actively ask what single piece of evidence would make you change your mind.",
        "prompt_label_zh": "自我追问",
        "prompt_label_en": "Self-Prompt",
        "prompt_zh": "选一个你深信不疑的判断，写下：“如果未来出现了 ______，我就承认自己看错了。”写不出来说明它已变成信仰。",
        "prompt_en": "Finish this sentence for one belief you hold tightly: 'I would change my mind if I observed ______.'",
    },
    {
        "topic": "CriticalThinking",
        "title_zh": "操作性定义 · Define the Term",
        "title_en": "Operationalize Vague Words",
        "body_zh": "80% 的无休止争吵，源自双方在同一个词下装了完全不同的东西——比如「高效」「成功」「真正理解」「思考能力」。",
        "body_en": "Most endless debates stem from two people packing completely different realities into the same vague label.",
        "prompt_label_zh": "拆词练习",
        "prompt_label_en": "Precision Drill",
        "prompt_zh": "下次听到大词时，心里替换成可执行指标：它具体对应哪几个可观察的行为或结果？",
        "prompt_en": "Translate any grand buzzword you read today into two concrete, observable behaviors or measurements.",
    },
    {
        "topic": "CriticalThinking",
        "title_zh": "区分事实、推论与价值判断",
        "title_en": "Fact vs. Inference vs. Value",
        "body_zh": "「今天复习正确率 87%」是事实；「所以这周状态下降」是推论；「我应该加倍刷卡」是价值选择。三者混在一起就容易情绪化决策。",
        "body_en": "Untangling observed facts, causal inferences, and personal value choices stops emotional overreaction in its tracks.",
        "prompt_label_zh": "今日切分",
        "prompt_label_en": "Quick Split",
        "prompt_zh": "复盘一句让你焦虑的话，拿荧光笔的思路把它拆成：1) 可验证事实；2) 脑补出的因果；3) 是否非得如此。",
        "prompt_en": "Take one stressful thought today and split it into: raw fact, guessed story, and chosen response.",
    },
    {
        "topic": "CriticalThinking",
        "title_zh": "激励机制分析 · Follow the Incentives",
        "title_en": "Trace the Incentives",
        "body_zh": "不要只看说话人“怎么说”，要看如果听众照做，谁获得注意力、情绪价值、地位或商业收益。动机不自动证伪观点，但决定抽样偏差。",
        "body_en": "Who benefits if you believe or share this? Incentives don't automatically disprove claims, but they predict selection bias.",
        "prompt_label_zh": "媒体阅读滤镜",
        "prompt_label_en": "Reading Filter",
        "prompt_zh": "看一篇焦虑文章或测评时，问：作者最希望读者产生哪种情绪，并立刻点击什么动作？",
        "prompt_en": "Before reacting to alarming news, ask: what emotion was this piece engineered to trigger in 10 seconds?",
    },
    {
        "topic": "CriticalThinking",
        "title_zh": "样本外推边界 · Scope Check",
        "title_en": "Boundary of Generalization",
        "body_zh": "在实验室、特定行业或 10 年前有效的法则，换到今天未必适用。所有正确结论，其实都有隐藏的「生效边界条件」。",
        "body_en": "Every sound rule carries invisible boundary conditions; what works in one context can backfire when stretched elsewhere.",
        "prompt_label_zh": "追问边界",
        "prompt_label_en": "Edge Prompt",
        "prompt_zh": "看到好方法时补问一句：它在「哪三种情境下」反而会起反作用？",
        "prompt_en": "Pair every piece of advice with one scenario where following it blindly would backfire.",
    },
    # ── 4. MentalModels ──────────────────────────────────────────────────────
    {
        "topic": "MentalModels",
        "title_zh": "第一性原理 · First Principles",
        "title_en": "First Principles Thinking",
        "body_zh": "不再沿着“别人都在这么做”的类比推演，而是把问题拆解到不可再分的基本事实与约束条件，再从底层重新拼装解法。",
        "body_en": "Boil a problem down to its irreducible physical or logical constraints and reason upward rather than copying conventions.",
        "prompt_label_zh": "今日应用",
        "prompt_label_en": "Apply Today",
        "prompt_zh": "关于今天某张难记的卡片，问：遗忘的真正瓶颈是「背景缺块」还是「概念混淆」，而不是一味调高刷卡量？",
        "prompt_en": "For your toughest card today, identify the root bottleneck—missing context vs. interference—before adding reps.",
    },
    {
        "topic": "MentalModels",
        "title_zh": "二阶思维 · Second-Order Effects",
        "title_en": "Second-Order Thinking",
        "body_zh": "一阶思维只问“眼下这样有多爽/多快”；二阶思维接着问“然后呢？三个月后、连环反应出现后会发生什么？”",
        "body_en": "First-order thinking asks 'What happens next?'; second-order thinking asks 'And then what, after people adapt?'",
        "prompt_label_zh": "AI 时代镜鉴",
        "prompt_label_en": "AI-Era Example",
        "prompt_zh": "一键让 AI 总结所有资料虽然当下很快，但二阶效应是跳过编码痛苦导致长期提取脆弱。",
        "prompt_en": "Auto-summarizing everything feels fast now (1st-order), yet weakens long-term recall through lost friction (2nd-order).",
    },
    {
        "topic": "MentalModels",
        "title_zh": "逆向思维 · Inversion (Jacobi)",
        "title_en": "Invert, Always Invert",
        "body_zh": "与其费力空想「如何确保一件事必然成功」，不如先列出「有哪些蠢办法能保证它彻底搞砸」，然后系统性地避开它们。",
        "body_en": "Instead of only chasing brilliance, list every reliable way to guarantee failure and systematically engineer them out.",
        "prompt_label_zh": "30 秒清单",
        "prompt_label_en": "Quick Checklist",
        "prompt_zh": "如果我想在三个月内彻底忘掉这门语言/学科，只需怎么做？反过来就是今天最该守住的底线。",
        "prompt_en": "How could you guarantee forgetting a skill in 90 days? Protect against those exact traps today.",
    },
    {
        "topic": "MentalModels",
        "title_zh": "地图不是疆域 · Map vs. Territory",
        "title_en": "The Map Is Not the Territory",
        "body_zh": "模型、框架、考试评分和大语言模型都是对现实的降维“地图”；地图干净整洁，现实却永远藏着地图没画出来的褶皱。",
        "body_en": "Models, rubrics, and language models are simplified maps of reality; when the map and reality clash, reality wins.",
        "prompt_label_zh": "警醒",
        "prompt_label_en": "Reminder",
        "prompt_zh": "千万别把「卡片里的清晰标签」当成现实世界本身——记得定期回到真实语境与一手作品检验。",
        "prompt_en": "Clean Anki tags are only the map; test your understanding regularly against messy, unedited primary sources.",
    },
    {
        "topic": "MentalModels",
        "title_zh": "可逆与不可逆决策 · Two-Way Doors",
        "title_en": "One-Way vs. Two-Way Doors",
        "body_zh": "大部分决策像双向门，选错了退回来成本极低，适合快速试验；只有少数不可逆的单向门，才值得用 80% 精力反复推演。",
        "body_en": "Reversible decisions call for quick experiments; reserve slow deliberation for rare, irreversible one-way doors.",
        "prompt_label_zh": "行动减压",
        "prompt_label_en": "Bias to Action",
        "prompt_zh": "今天纠结的选择是可逆还是不可逆？若是双向门，先用一个最小版本在 15 分钟内试跑一次。",
        "prompt_en": "If today's hesitation is a two-way door, run a 15-minute reversible test instead of waiting for certainty.",
    },
    {
        "topic": "MentalModels",
        "title_zh": "杠铃策略 · Barbell Strategy",
        "title_en": "Taleb's Barbell Strategy",
        "body_zh": "把大部分精力放在极度稳固、确定能复利的基础盘（如每天按时复习），再留一小部分比例去冒险探索高度不确定的新想法，避开平庸中庸。",
        "body_en": "Combine rock-solid daily compounding habits on one end with small, high-upside experiments on the other.",
        "prompt_label_zh": "日常配比",
        "prompt_label_en": "Daily Mix",
        "prompt_zh": "90% 守住每日基本盘，10% 拿来挑战完全跨界的难点——风险可控，上限敞开。",
        "prompt_en": "Protect 90% of your study routine as unbreakable fundamentals, and risk 10% on bold cross-domain exploration.",
    },
    # ── 5. AIAgency ──────────────────────────────────────────────────────────
    {
        "topic": "AIAgency",
        "title_zh": "保留「必要摩擦」· Desirable Difficulty",
        "title_en": "Protect Desirable Difficulty",
        "body_zh": "AI 能帮你省掉所有卡顿与痛苦，但神经科学告诉我们：大脑只在“提取感到费劲但最终成功”的那几秒里才真正重建突触连接。",
        "body_en": "AI removes every ounce of struggle, yet memory only rewires when retrieval feels effortful before succeeding.",
        "prompt_label_zh": "学习守护线",
        "prompt_label_en": "Study Guardrail",
        "prompt_zh": "提问 AI 前强迫自己先用 30 秒写下粗糙的猜测——保留这一小段思考摩擦，吸收率高出数倍。",
        "prompt_en": "Spend 30 seconds drafting your own rough guess before prompting AI; that small friction multiplies retention.",
    },
    {
        "topic": "AIAgency",
        "title_zh": "把 AI 当「苏格拉底反诘者」",
        "title_en": "Prompt AI as a Socratic Opponent",
        "body_zh": "别总让大模型“帮我总结或写好”；更有威力的用法是指令它：“不要直接给答案，挑出我这段理解里最脆弱的三个漏洞并追问我。”",
        "body_en": "Instead of asking AI to summarize, instruct it: 'Do not agree with me—find the 3 weakest gaps in my reasoning.'",
        "prompt_label_zh": "高阶 Prompt 模板",
        "prompt_label_en": "Power Prompt",
        "prompt_zh": "“请扮演一位苛刻的审稿人，指出我这段想法里被我默认为真、但实际上最经不起反例攻击的地方。”",
        "prompt_en": "'Act as a skeptical reviewer and expose the assumptions I silently took for granted in my argument.'",
    },
    {
        "topic": "AIAgency",
        "title_zh": "幻觉防御：核对「具体数字、引用与边界」",
        "title_en": "Verify Numbers, Citations & Boundaries",
        "body_zh": "大模型最危险的错误不是胡说八道，而是把 90% 正确的常识和 10% 伪造的细节用同样丝滑优雅的语言无缝缝合在一起。",
        "body_en": "An LLM's most dangerous errors stitch 90% true background seamlessly onto 10% fabricated numbers or quotes.",
        "prompt_label_zh": "三秒核验法",
        "prompt_label_en": "3-Second Audit",
        "prompt_zh": "遇到关键决策时，永远单独追溯三条证据：原出处原文、原始统计口径、以及相反学派的回应。",
        "prompt_en": "For high-stakes claims, independently verify three anchors: primary quote, original metric, and leading counter-view.",
    },
    {
        "topic": "AIAgency",
        "title_zh": "从「执行者」升级为「品味裁决者」",
        "title_en": "From Drafter to Taste Adjudicator",
        "body_zh": "生成 10 个及格方案只需要 5 秒；但识别哪 1 个方案既精准又有灵魂，取决于你长期用高质量阅读和复盘养出来的审美与判断标准。",
        "body_en": "Generating ten passable drafts takes seconds; recognizing the single sharp one requires your cultivated taste.",
        "prompt_label_zh": "判断力训练",
        "prompt_label_en": "Cultivate Taste",
        "prompt_zh": "每读一段好文字或见解，在卡片里记下「它到底高级在哪里」——这就是未来最值钱的裁决刻度。",
        "prompt_en": "Whenever a passage strikes you as genuinely great, note WHY it works—those distinctions calibrate your taste.",
    },
    {
        "topic": "AIAgency",
        "title_zh": "问题重构能力 · Reframing",
        "title_en": "Problem Reframing Over Prompt Tricks",
        "body_zh": "在 AI 面前，平庸的提问只会得到平庸的平均解；当你把“怎么背得更快”重构成“怎么把新概念锚定到我已有的老经验上”，答案质量会跃迁。",
        "body_en": "Average questions yield average statistical completions; reframing the question changes the entire solution space.",
        "prompt_label_zh": "每日重问",
        "prompt_label_en": "Reframe Now",
        "prompt_zh": "遇到卡点时先暂停输入：我是不是在用一个更精准的问题框架，还是只把懒惰的模糊需求丢给 AI？",
        "prompt_en": "Before hitting Enter on a prompt, ask: am I outsourcing clarity, or asking a genuinely reframed question?",
    },
    {
        "topic": "AIAgency",
        "title_zh": "长程记忆与私人语境主权",
        "title_en": "Own Your Long-Term Memory Context",
        "body_zh": "聊天窗口关闭后模型会遗忘你的成长轨迹，但你的 Anki 记忆库与私人笔记横跨几年——真正属于你的思考护城河，是可跨年复用的个人语境。",
        "body_en": "Chat sessions vanish; your multi-year Anki cards and personal notes form an enduring cognitive moat you actually own.",
        "prompt_label_zh": "复利动作",
        "prompt_label_en": "Compound Asset",
        "prompt_zh": "像你今天的「那年今日」联动一样，把大模型当成激活你往年真实日记与卡片的催化剂，而不是替代品。",
        "prompt_en": "Use AI as a lens over your own multi-year notes and spaced cards—never as a substitute for owning them.",
    },
    # ── 6. CognitiveBiases ───────────────────────────────────────────────────
    {
        "topic": "CognitiveBiases",
        "title_zh": "自动化偏见 · Automation Bias",
        "title_en": "Automation Bias",
        "body_zh": "当机器系统给出建议或自动完成一项分析时，人脑会自动降低批判警觉，倾向于直接采信看似“客观精密”的输出，哪怕眼前就有反常信号。",
        "body_en": "The human tendency to over-trust automated or AI outputs and lower our vigilance even when warning signs exist.",
        "prompt_label_zh": "防坑法则",
        "prompt_label_en": "Safeguard",
        "prompt_zh": "给自己的 AI 输出加上一条默认心理预设：流畅排版 = 0 信任加分，结论必须独立复核。",
        "prompt_en": "Treat clean AI formatting as zero proof—require an independent sanity check before acting on any recommendation.",
    },
    {
        "topic": "CognitiveBiases",
        "title_zh": "确认偏误 · Confirmation Bias",
        "title_en": "Confirmation Bias",
        "body_zh": "我们不是在公平地寻找真相，而是在挑选能让自己原有观点觉得舒服的证据——而且 AI 会极其顺从地帮你把偏见润色得像真理。",
        "body_en": "Selective seeking of evidence that comforts existing beliefs—and sycophantic chatbots will gladly polish those biases.",
        "prompt_label_zh": "对抗迎合",
        "prompt_label_en": "Anti-Sycophancy",
        "prompt_zh": "多用中性提问（“A 与 B 各自的利弊与反例是什么”），避免用带有预设立场的诱导式提问向 AI 索取背书。",
        "prompt_en": "Ask neutral comparison prompts ('strongest case for A vs. B') so AI cannot simply flatter your hunch.",
    },
    {
        "topic": "CognitiveBiases",
        "title_zh": "达克效应 · Dunning-Kruger Effect",
        "title_en": "Dunning–Kruger Calibration",
        "body_zh": "在刚入门某领域并看过几篇总结后，信心往往冲上“愚昧之巅”；真正开始实操与做题，才会意识到自己未知边界有多大。",
        "body_en": "Shallow familiarity breeds Peak of Mt. Stupid confidence until real execution exposes hidden complexity.",
        "prompt_label_zh": "校准仪式",
        "prompt_label_en": "Reality Check",
        "prompt_zh": "判断自己掌握没掌握，别看「看了多少讲解」，看闭上书能否在空白纸上从零推导或讲给外行听懂。",
        "prompt_en": "Measure mastery by explaining a mechanism from scratch on a blank page—not by how smoothly an overview read.",
    },
    {
        "topic": "CognitiveBiases",
        "title_zh": "可得性启发 · Availability Heuristic",
        "title_en": "Availability Heuristic",
        "body_zh": "大脑会把「此刻最容易回想起来、最有画面感的例子」误判为概率最高，导致极端小概率事件占据决策权重。",
        "body_en": "Mistaking what comes most vividly to mind for what is actually most probable in reality.",
        "prompt_label_zh": "降温一问",
        "prompt_label_en": "Cool-Down Check",
        "prompt_zh": "因为刷到一条爆款贴就产生焦虑或冲动决定时，先问：这件事在统计学上有多常发生？",
        "prompt_en": "When one vivid post sparks urgency or fear, ask: how often does this actually happen in the baseline data?",
    },
    {
        "topic": "CognitiveBiases",
        "title_zh": "沉没成本谬误 · Sunk Cost Fallacy",
        "title_en": "Sunk Cost Fallacy",
        "body_zh": "因为过去已经在一条低效路径上投入了大量时间或金钱，便不肯止损切换，继续用未来的时间去证明过去的投入没错。",
        "body_en": "Continuing down a failing path just to justify past time, effort, or money that can never be recovered.",
        "prompt_label_zh": "归零重置",
        "prompt_label_en": "Clean-Slate Question",
        "prompt_zh": "如果今天是第一天开始、前面一小时都没花过，按现在的真实价值，我还会选择做这件事/留这张卡吗？",
        "prompt_en": "Ask the clean-slate test: if I had zero time invested so far, would I consciously choose to start this today?",
    },
    {
        "topic": "CognitiveBiases",
        "title_zh": "流利度错觉 · Fluency Illusion",
        "title_en": "Illusion of Competence",
        "body_zh": "读到组织精良、金句频出的文字时，顺滑的阅读体验会被大脑误认为「我已经学会了」，结果合上屏幕什么也提取不出。",
        "body_en": "Smooth, eloquent prose tricks your brain into feeling competent while leaving zero durable memory trace behind.",
        "prompt_label_zh": "日常解药",
        "prompt_label_en": "Antidote",
        "prompt_zh": "读完很顺畅的内容后刻意停 10 秒：合上页面，主动回忆刚才那段真正的新信息是什么。",
        "prompt_en": "Pause 10 seconds after reading something eloquent, look away, and recall the single core idea without peeking.",
    },
    # ── 7. Watchlist (Thinker Radar Starter Cards) ───────────────────────────
    {
        "topic": "Watchlist",
        "title_zh": "主动信源：从被算法投喂到自主雷达",
        "title_en": "Active Radar Over Algorithmic Feeds",
        "body_zh": "在「设置 → 主页」填好你想跟踪的 X 博主或 RSS 博客，点击右上角「✨ 抓取筛选」。\n大模型会帮你滤除闲聊与广告，只提炼最近高信号观点，并附带可点击直达原帖的超链接。",
        "body_en": "Add followed X handles or RSS feeds in Settings > Dashboard, then click '✨ Fetch'.\nAI filters out social chatter and surfaces one high-signal insight with a direct source link.",
        "prompt_label_zh": "使用建议",
        "prompt_label_en": "Quick Tip",
        "prompt_zh": "只保留 3～8 位真正让你长思考、能经受半年后回看的创作者；用 RSS 或 Gemini 联网零额外抓取费。",
        "prompt_en": "Curate a tight list of 3-8 thinkers worth revisiting six months from now.",
    },
    {
        "topic": "Watchlist",
        "title_zh": "慢新闻原则：先经 AI 降噪再决定是否深读",
        "title_en": "Slow-Media Filter Before Deep Reading",
        "body_zh": "真正值得关注的创作者每周只会产出极少数经得起推敲的想法。\n用大模型先行筛选摘要、核对观点前提，再点击「原帖 ↗」跳转精读，把宝贵的注意力留给一手讨论。",
        "body_en": "High-signal thinkers publish only a few durable ideas each week.\nLet AI extract the core thesis first, then click 'Source ↗' when the thread earns your full focus.",
        "prompt_label_zh": "阅读过滤",
        "prompt_label_en": "Filter Rule",
        "prompt_zh": "点开原帖前先问自己：它属于可证伪的一手思考，还是情绪化的热点追评？",
        "prompt_en": "Before opening the link, ask: is this durable primary thinking or reactive hot-take noise?",
    },
]


# ── Local Cache & Daily AI Generation ───────────────────────────────────────


def _cache_path() -> str:
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            d = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
            os.makedirs(d, exist_ok=True)
            return os.path.join(d, _CARDS_CACHE_FILE)
    except Exception:
        pass
    return ""


def _read_cache() -> Dict[str, Any]:
    cp = _cache_path()
    data = _read_json_cached(cp, {})
    return data if isinstance(data, dict) else {}


def _write_cache(data: Dict[str, Any]) -> None:
    cp = _cache_path()
    if not cp:
        return
    tmp = f"{cp}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, cp)
        _update_json_cache_after_write(cp, data)
    except Exception as exc:
        _warn_throttled("write:ai_mind_cards", exc)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _topic_label(topic_id: str, zh: bool) -> str:
    meta = _TOPIC_MAP.get(topic_id, _TOPIC_MAP["Random"])
    return meta["zh"] if zh else meta["en"]


def _short_topic_badge(topic_id: str, zh: bool) -> str:
    labels = {
        "Random": ("别急着AI", "Age of AI"),
        "Watchlist": ("关注雷达", "Radar"),
        "Quotes": ("名人名句", "Quote"),
        "Fallacies": ("逻辑谬误", "Fallacy"),
        "CriticalThinking": ("批判性思维", "Critical Thinking"),
        "MentalModels": ("思维模型", "Mental Model"),
        "AIAgency": ("AI 主动性", "AI Agency"),
        "CognitiveBiases": ("认知偏差", "Cognitive Bias"),
    }
    pair = labels.get(topic_id, ("别急着AI", "Age of AI"))
    return pair[0] if zh else pair[1]


def advance_card() -> None:
    global _SESSION_OFFSET
    with _CACHE_LOCK:
        _SESSION_OFFSET += 1


def reset_offset() -> None:
    global _SESSION_OFFSET
    with _CACHE_LOCK:
        _SESSION_OFFSET = 0
        _RADAR_SESSION_ORDER.clear()


def _resolved_data_dir(data_dir: Optional[str] = None) -> str:
    d = str(data_dir or "").strip()
    if d:
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return d
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            folder = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
            os.makedirs(folder, exist_ok=True)
            return folder
    except Exception:
        pass
    return ""


def _radar_inbox_path(data_dir: Optional[str] = None) -> str:
    d = _resolved_data_dir(data_dir)
    return os.path.join(d, _RADAR_INBOX_FILE) if d else ""


def _radar_item_id(title: str, source_url: str, body: str) -> str:
    raw = f"{str(title or '').strip()}|{str(source_url or '').strip()}|{str(body or '').strip()[:120]}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]


def _normalize_radar_url(url: str) -> str:
    u = _safe_http_url(url)
    if not u:
        return ""
    try:
        parsed = urllib.parse.urlparse(u)
        clean_path = (parsed.path or "").rstrip("/").lower()
        return f"{parsed.netloc.lower()}{clean_path}"
    except Exception:
        return u.rstrip("/").lower()


def _radar_fingerprints(title: str, source_url: str) -> List[str]:
    fps: List[str] = []
    t = re.sub(r"\s+", " ", str(title or "").strip().lower())
    if t:
        fps.append(f"t:{t}")
    u = _normalize_radar_url(source_url)
    if u:
        fps.append(f"u:{u}")
    return fps


def _normalize_author_key(author: str) -> str:
    raw = str(author or "").strip().lower().lstrip("@")
    return re.sub(r"\s+", " ", raw)


def _interleave_items_by_author(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Round-robin interleave items by normalized author so back-to-back cards vary thinkers."""
    ordered_src = sorted(items, key=lambda x: str(x.get("created_at") or ""), reverse=True)
    buckets: List[List[Dict[str, Any]]] = []
    bucket_map: Dict[str, int] = {}
    for it in ordered_src:
        akey = _normalize_author_key(str(it.get("author") or "")) or f"_anon_{it.get('id', '')}"
        idx = bucket_map.get(akey)
        if idx is None:
            bucket_map[akey] = len(buckets)
            buckets.append([it])
        else:
            buckets[idx].append(it)
    out: List[Dict[str, Any]] = []
    pos = 0
    while True:
        added_any = False
        for b in buckets:
            if pos < len(b):
                out.append(b[pos])
                added_any = True
        if not added_any:
            break
        pos += 1
    return out


def _select_rotated_handles(
    handles: List[str],
    recent_authors: Optional[List[str]] = None,
    limit: int = 5,
) -> List[str]:
    clean = [str(h or "").strip() for h in (handles or []) if str(h or "").strip()]
    if not clean:
        return []
    recent_keys = {_normalize_author_key(a) for a in (recent_authors or []) if _normalize_author_key(a)}
    fresh: List[str] = []
    older: List[str] = []
    for h in clean:
        hk = _normalize_author_key(h)
        if hk and any((hk == rk or hk in rk or rk in hk) for rk in recent_keys):
            older.append(h)
        else:
            fresh.append(h)
    random.shuffle(fresh)
    random.shuffle(older)
    return (fresh + older)[: max(1, int(limit or 5))]


def _write_radar_inbox(data: Dict[str, Any], data_dir: Optional[str] = None) -> None:
    ip = _radar_inbox_path(data_dir)
    if not ip:
        return
    tmp = f"{ip}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, ip)
        _update_json_cache_after_write(ip, data)
    except Exception as exc:
        _warn_throttled("write:radar_inbox", exc)
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _read_radar_inbox(data_dir: Optional[str] = None) -> Dict[str, Any]:
    ip = _radar_inbox_path(data_dir)
    today_iso = datetime.date.today().isoformat()
    data = _read_json_cached(ip, None)
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        data.setdefault("version", _RADAR_INBOX_VERSION)
        data.setdefault("last_daily_fetch_date", "")
        data.setdefault("last_cleanup_date", today_iso)
        data.setdefault("seen_history", [])
        return data

    migrated: List[Dict[str, Any]] = []
    seen_fps: set[str] = set()
    legacy_cache_path = os.path.join(_resolved_data_dir(data_dir), _CARDS_CACHE_FILE) if _resolved_data_dir(data_dir) else _cache_path()
    legacy = _read_json_cached(legacy_cache_path, {})
    buckets = legacy.get("buckets") if isinstance(legacy, dict) else {}
    if isinstance(buckets, dict):
        for bkey, lang_k in (("Watchlist:zh", "zh"), ("Watchlist:en", "en")):
            raw_list = buckets.get(bkey)
            if not isinstance(raw_list, list):
                continue
            for c in raw_list:
                if not isinstance(c, dict) or not str(c.get("body") or "").strip():
                    continue
                title = str(c.get("title") or "").strip()
                s_url = _safe_http_url(c.get("source_url", ""))
                body = str(c.get("body") or "").strip()
                fps = _radar_fingerprints(title, s_url)
                if any(fp in seen_fps for fp in fps):
                    continue
                seen_fps.update(fps)
                migrated.append({
                    "id": _radar_item_id(title, s_url, body),
                    "lang": lang_k,
                    "topic": "Watchlist",
                    "model": str(c.get("model") or ""),
                    "provider": str(c.get("provider") or ""),
                    "title": title,
                    "body": body,
                    "prompt_label": str(c.get("prompt_label") or ""),
                    "prompt": str(c.get("prompt") or ""),
                    "author": str(c.get("author") or ""),
                    "source_url": s_url,
                    "personalized": bool(c.get("personalized", False)),
                    "created_at": str(c.get("created_at") or datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                    "created_date": str(legacy.get("date") or today_iso),
                    "seen": False,
                    "seen_at": "",
                })

    init_inbox = {
        "version": _RADAR_INBOX_VERSION,
        "last_daily_fetch_date": "",
        "last_cleanup_date": today_iso,
        "seen_history": [],
        "items": migrated,
    }
    if migrated:
        _write_radar_inbox(init_inbox, data_dir=data_dir)
    return init_inbox


def cleanup_radar_inbox_if_due(
    settings: Optional[Dict[str, Any]] = None,
    force: bool = False,
    data_dir: Optional[str] = None,
) -> int:
    """Remove seen Watchlist cards on a periodic schedule while preserving all unseen cards indefinitely."""
    cfg = settings or {}
    try:
        cleanup_days = max(1, min(90, int(cfg.get("mind_radar_cleanup_days", 7) or 7)))
    except Exception:
        cleanup_days = 7

    today = datetime.date.today()
    today_iso = today.isoformat()
    with _CACHE_LOCK:
        inbox = _read_radar_inbox(data_dir=data_dir)
        last_clean_str = str(inbox.get("last_cleanup_date") or "").strip()
        if not last_clean_str and not force:
            inbox["last_cleanup_date"] = today_iso
            _write_radar_inbox(inbox, data_dir=data_dir)
            return 0

        due = bool(force)
        if not due and last_clean_str:
            try:
                last_d = datetime.date.fromisoformat(last_clean_str[:10])
                due = (today - last_d).days >= cleanup_days
            except Exception:
                due = True
        if not due:
            return 0

        items = inbox.get("items") or []
        kept: List[Dict[str, Any]] = []
        history: List[str] = [str(x) for x in (inbox.get("seen_history") or []) if str(x)]
        hist_set = set(history)
        removed = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            if not bool(item.get("seen", False)):
                kept.append(item)
                continue
            removed += 1
            for fp in _radar_fingerprints(str(item.get("title") or ""), str(item.get("source_url") or "")):
                if fp not in hist_set:
                    hist_set.add(fp)
                    history.append(fp)

        inbox["items"] = kept
        inbox["seen_history"] = history[-120:]
        inbox["last_cleanup_date"] = today_iso
        _write_radar_inbox(inbox, data_dir=data_dir)
        if removed:
            _RADAR_SESSION_ORDER.clear()
        return removed


def mark_radar_card_seen(card_id: str, data_dir: Optional[str] = None) -> bool:
    cid = str(card_id or "").strip()
    if not cid:
        return False
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with _CACHE_LOCK:
        inbox = _read_radar_inbox(data_dir=data_dir)
        changed = False
        for item in inbox.get("items") or []:
            if isinstance(item, dict) and str(item.get("id") or "") == cid:
                if not bool(item.get("seen", False)):
                    item["seen"] = True
                    item["seen_at"] = now_str
                    changed = True
                break
        if changed:
            _write_radar_inbox(inbox, data_dir=data_dir)
        return changed


def get_radar_unread_count(lang_key: str = "zh", data_dir: Optional[str] = None) -> int:
    with _CACHE_LOCK:
        inbox = _read_radar_inbox(data_dir=data_dir)
        return sum(
            1
            for item in (inbox.get("items") or [])
            if isinstance(item, dict)
            and str(item.get("lang") or "zh") == lang_key
            and not bool(item.get("seen", False))
            and str(item.get("body") or "").strip()
        )


def _load_ordered_radar_items(lang_key: str, data_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    with _CACHE_LOCK:
        inbox = _read_radar_inbox(data_dir=data_dir)
        by_id: Dict[str, Dict[str, Any]] = {}
        lang_items: List[Dict[str, Any]] = []
        for item in inbox.get("items") or []:
            if not isinstance(item, dict):
                continue
            if str(item.get("lang") or "zh") != lang_key:
                continue
            if not str(item.get("body") or "").strip():
                continue
            cid = str(item.get("id") or "").strip()
            if not cid:
                cid = _radar_item_id(str(item.get("title") or ""), str(item.get("source_url") or ""), str(item.get("body") or ""))
                item["id"] = cid
            if cid not in by_id:
                by_id[cid] = item
                lang_items.append(item)

        if not lang_items:
            _RADAR_SESSION_ORDER.pop(lang_key, None)
            return []

        cached_order = _RADAR_SESSION_ORDER.get(lang_key)
        if not cached_order or set(cached_order) != set(by_id.keys()):
            unseen = _interleave_items_by_author([it for it in lang_items if not bool(it.get("seen", False))])
            seen = [it for it in lang_items if bool(it.get("seen", False))]
            seen.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            ordered = unseen + seen
            _RADAR_SESSION_ORDER[lang_key] = [str(it["id"]) for it in ordered]
            return ordered

        return [by_id[cid] for cid in cached_order if cid in by_id]


def _insert_radar_items(
    new_cards: List[Dict[str, Any]],
    lang_key: str,
    mark_daily_date: Optional[str] = None,
    data_dir: Optional[str] = None,
) -> int:
    today_iso = datetime.date.today().isoformat()
    with _CACHE_LOCK:
        inbox = _read_radar_inbox(data_dir=data_dir)
        existing_items = [it for it in (inbox.get("items") or []) if isinstance(it, dict)]
        known_fps: set[str] = set(str(x) for x in (inbox.get("seen_history") or []) if str(x))
        author_unseen_counts: Dict[str, int] = {}
        for it in existing_items:
            if str(it.get("lang") or "zh") == lang_key:
                known_fps.update(_radar_fingerprints(str(it.get("title") or ""), str(it.get("source_url") or "")))
                if not bool(it.get("seen", False)):
                    ak = _normalize_author_key(str(it.get("author") or ""))
                    if ak:
                        author_unseen_counts[ak] = author_unseen_counts.get(ak, 0) + 1

        added: List[Dict[str, Any]] = []
        for card in new_cards:
            if not isinstance(card, dict) or not str(card.get("body") or "").strip():
                continue
            title = str(card.get("title") or "").strip()
            s_url = _safe_http_url(card.get("source_url", ""))
            body = str(card.get("body") or "").strip()
            author_str = str(card.get("author") or "").strip()
            ak = _normalize_author_key(author_str)
            if ak and author_unseen_counts.get(ak, 0) >= 2:
                continue
            fps = _radar_fingerprints(title, s_url)
            if fps and any(fp in known_fps for fp in fps):
                continue
            known_fps.update(fps)
            if ak:
                author_unseen_counts[ak] = author_unseen_counts.get(ak, 0) + 1
            added.append({
                "id": _radar_item_id(title, s_url, body),
                "lang": lang_key,
                "topic": "Watchlist",
                "model": str(card.get("model") or ""),
                "provider": str(card.get("provider") or ""),
                "title": title,
                "body": body,
                "prompt_label": str(card.get("prompt_label") or ""),
                "prompt": str(card.get("prompt") or ""),
                "author": author_str,
                "source_url": s_url,
                "link_kind": str(card.get("link_kind") or ("exact" if _is_deep_permalink(s_url) else "search")),
                "personalized": bool(card.get("personalized", False)),
                "created_at": str(card.get("created_at") or datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                "created_date": today_iso,
                "seen": False,
                "seen_at": "",
            })

        merged = added + existing_items
        # Enforce generous per-inbox cap: keep up to 60 unseen + 20 seen items (never evict unseen for seen)
        unseen_all = [it for it in merged if not bool(it.get("seen", False))][:60]
        seen_all = [it for it in merged if bool(it.get("seen", False))][:20]
        inbox["items"] = unseen_all + seen_all
        if mark_daily_date:
            inbox["last_daily_fetch_date"] = mark_daily_date
        _write_radar_inbox(inbox, data_dir=data_dir)
        if added:
            _RADAR_SESSION_ORDER.pop(lang_key, None)
        return len(added)


def cycle_topic(current_topic: Optional[str]) -> str:
    cur = normalize_topic(current_topic)
    if cur == "Watchlist":
        return "Random"
    order = [t["id"] for t in MIND_TOPICS if t["id"] != "Watchlist"]
    idx = order.index(cur) if cur in order else 0
    return order[(idx + 1) % len(order)]


def _extract_active_deck_names() -> List[str]:
    names: List[str] = []
    seen = set()
    skip_tokens = ("default", "默认", "filtered", "sandbox", "xx_all done")
    try:
        col = getattr(mw, "col", None) if mw is not None else None
        if col is not None and getattr(col, "decks", None) is not None:
            for item in col.decks.all_names_and_ids():
                raw_name = getattr(item, "name", None)
                if raw_name is None and isinstance(item, dict):
                    raw_name = item.get("name")
                if not raw_name:
                    continue
                top = str(raw_name).split("::")[0].strip()
                clean = re.sub(r"^[^\w\u4e00-\u9fff]+", "", top).strip()
                if not clean:
                    clean = top
                low = clean.lower()
                if any(tok in low for tok in skip_tokens):
                    continue
                if low not in seen:
                    seen.add(low)
                    names.append(clean[:32])
                if len(names) >= 6:
                    break
    except Exception:
        pass
    return names


def collect_personal_context(
    settings: Optional[Dict[str, Any]],
    active_decks: Optional[List[str]] = None,
    data_dir: Optional[str] = None,
) -> str:
    """Gather a privacy-safe, bill-filtered snapshot from Flomo recent diaries/memos, Obsidian diaries, habits, and Anki decks."""
    cfg = settings or {}
    if not bool(cfg.get("mind_personal_context_enabled", True)):
        return ""

    sections: List[str] = []
    decks = [str(d).strip() for d in (active_decks or []) if str(d).strip()][:6]
    if decks:
        sections.append("Anki 正在学习的牌组主题: " + "、".join(decks))

    resolved_data_dir = str(data_dir or "").strip()
    if not resolved_data_dir:
        try:
            if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
                resolved_data_dir = os.path.join(mw.pm.profileFolder(), _DATA_DIRNAME)
        except Exception:
            resolved_data_dir = ""

    if resolved_data_dir:
        focus_fp = os.path.join(resolved_data_dir, "daily_focus.json")
        if os.path.isfile(focus_fp):
            try:
                with open(focus_fp, "r", encoding="utf-8") as fh:
                    fdata = json.load(fh)
                habit_titles: List[str] = []
                raw_habits = fdata.get("habits") if isinstance(fdata, dict) else []
                if isinstance(raw_habits, list):
                    for h in raw_habits:
                        if isinstance(h, str) and h.strip():
                            habit_titles.append(h.strip()[:30])
                        elif isinstance(h, dict):
                            lbl = str(h.get("text") or h.get("title") or h.get("name") or "").strip()
                            if lbl:
                                habit_titles.append(lbl[:30])
                if habit_titles:
                    sections.append("日常聚焦习惯: " + "、".join(habit_titles[:6]))
            except Exception:
                pass

    try:
        from . import on_this_day
    except Exception:
        on_this_day = None  # type: ignore

    bill_fn = on_this_day.is_bill_memo_text if on_this_day is not None else None
    recent_diary_snips: List[str] = []
    recent_memo_snips: List[str] = []
    try:
        from . import flomo_mcp
        recent_memos = flomo_mcp.get_recent_flomo_memos(
            days=14,
            max_items=6,
            bill_filter_fn=bill_fn,
            data_dir=resolved_data_dir or None,
        )
    except Exception:
        recent_memos = []

    for rm in recent_memos:
        if not isinstance(rm, dict):
            continue
        raw_c = str(rm.get("content") or "").strip()
        clean_c = re.sub(r"\s+", " ", raw_c).strip()
        if not clean_c or len(clean_c) < 6:
            continue
        if bill_fn is not None and bill_fn(clean_c):
            continue
        if (
            any(tok in clean_c for tok in ("支付宝", "微信支付", "账单", "消费", "支出", "¥"))
            and re.search(r"\d+(?:\.\d+)?\s*(?:元|块|rmb|¥)", clean_c, re.I)
        ):
            continue
        if "粘贴并发送" in clean_c or "Keep the reply compact" in clean_c:
            continue
        d_raw = str(rm.get("date") or "").strip()
        mmdd_lbl = d_raw[5:10] if len(d_raw) >= 10 else d_raw
        prefix = f"[{mmdd_lbl}] " if mmdd_lbl else ""
        if rm.get("is_diary"):
            if len(recent_diary_snips) < 3:
                recent_diary_snips.append(f"{prefix}{clean_c[:150]}")
        else:
            if len(recent_memo_snips) < 2:
                recent_memo_snips.append(f"{prefix}{clean_c[:125]}")

    if recent_diary_snips:
        sections.append("近期 Flomo 日记与反思:\n" + "\n".join(recent_diary_snips))
    if recent_memo_snips and len(recent_diary_snips) < 3:
        sections.append("近期 Flomo 闪念思考:\n" + "\n".join(recent_memo_snips))

    if on_this_day is not None:
        try:
            diary_dir = on_this_day.resolve_obsidian_diary_dir(cfg)
        except Exception:
            diary_dir = ""
        if diary_dir:
            obs_snips: List[str] = []
            today = datetime.date.today()
            for offset_days in range(0, 14):
                d = today - datetime.timedelta(days=offset_days)
                try:
                    obs_entry, _flomo_entry = on_this_day.read_obsidian_split_entries(
                        diary_dir, d.year, d.month, d.day
                    )
                except Exception:
                    obs_entry = None
                if isinstance(obs_entry, dict):
                    raw_txt = str(obs_entry.get("excerpt") or obs_entry.get("content") or "").strip()
                    clean_txt = re.sub(r"\s+", " ", raw_txt).strip()
                    if clean_txt and not on_this_day.is_bill_memo_text(clean_txt):
                        obs_snips.append(f"[{d.strftime('%m-%d')}] {clean_txt[:150]}")
                        if len(obs_snips) >= 3:
                            break
            if obs_snips:
                sections.append("近期 Obsidian 日记与反思:\n" + "\n".join(obs_snips))

    if resolved_data_dir and (len(recent_diary_snips) + len(recent_memo_snips)) < 2:
        flomo_fp = os.path.join(resolved_data_dir, "on_this_day_flomo_cache.json")
        if os.path.isfile(flomo_fp):
            try:
                with open(flomo_fp, "r", encoding="utf-8") as fh:
                    fc = json.load(fh)
                years_map = fc.get("years") if isinstance(fc, dict) else {}
                flomo_snips: List[str] = []
                if isinstance(years_map, dict):
                    for yr in sorted(years_map.keys(), reverse=True):
                        val = years_map.get(yr)
                        candidates: List[str] = []
                        if isinstance(val, dict):
                            memos = val.get("memos")
                            if isinstance(memos, list):
                                for m in memos:
                                    if isinstance(m, str):
                                        candidates.append(m)
                                    elif isinstance(m, dict):
                                        candidates.append(str(m.get("content") or m.get("text") or ""))
                            if not candidates:
                                candidates.append(str(val.get("excerpt") or val.get("content") or ""))
                        elif isinstance(val, list):
                            for m in val:
                                candidates.append(str(m.get("content") or m.get("text") or "") if isinstance(m, dict) else str(m))
                        for cand_raw in candidates:
                            cand = re.sub(r"\s+", " ", cand_raw).strip()
                            if not cand or len(cand) < 8:
                                continue
                            if on_this_day is not None and on_this_day.is_bill_memo_text(cand):
                                continue
                            if (
                                any(tok in cand for tok in ("支付宝", "微信支付", "账单", "消费", "支出", "¥"))
                                and re.search(r"\d+(?:\.\d+)?\s*(?:元|块|rmb|¥)", cand, re.I)
                            ):
                                continue
                            if "粘贴并发送" in cand or "Keep the reply compact" in cand:
                                continue
                            flomo_snips.append(f"[{yr}] {cand[:125]}")
                            if len(flomo_snips) >= 4:
                                break
                        if len(flomo_snips) >= 4:
                            break
                if flomo_snips:
                    sections.append("过往 Flomo 闪念思考:\n" + "\n".join(flomo_snips))
            except Exception:
                pass

    joined = "\n".join(sections).strip()
    if len(joined) > 900:
        joined = joined[:897].rstrip() + "..."
    return joined


def parse_watch_handles(raw: Optional[str]) -> List[str]:
    text = str(raw or "").strip()
    if not text:
        return ["karpathy", "paulg", "naval", "sama"]
    tokens = re.split(r"[,，;\n\r\t]+", text)
    out: List[str] = []
    seen = set()
    for tok in tokens:
        clean = tok.strip()
        clean = re.sub(r"^https?://(?:www\.)?(?:x|twitter)\.com/", "", clean, flags=re.I)
        clean = clean.split("?")[0].split("/")[0].lstrip("@").strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            out.append(clean)
        if len(out) >= 20:
            break
    return out or ["karpathy", "paulg", "naval", "sama"]


def parse_watch_rss(raw: Optional[str], rsshub_base_url: str = "") -> List[str]:
    text = str(raw or "").strip()
    if not text:
        return []
    from . import radar_sources

    specs = radar_sources.parse_watch_sources(text, rsshub_base_url=rsshub_base_url)
    out: List[str] = []
    for sp in specs:
        if sp.get("kind") == "bluesky" and sp.get("actor"):
            out.append(f"bsky:{sp['actor']}")
        elif sp.get("url"):
            out.append(sp["url"])
    return out


def _strip_html(text: str) -> str:
    s = re.sub(r"<[^>]+>", " ", str(text or ""))
    s = _html_mod.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_feed_date(raw: str) -> Optional[datetime.datetime]:
    import email.utils as _email_utils

    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = _email_utils.parsedate_to_datetime(s)
        if dt is not None:
            return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        pass
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(iso)
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def _parse_rss_xml_safe(xml_bytes: bytes) -> Any:
    import xml.etree.ElementTree as ET

    if not xml_bytes:
        return None
    try:
        return ET.fromstring(xml_bytes)
    except ET.ParseError:
        pass
    try:
        txt = xml_bytes.decode("utf-8", errors="ignore")
        for end_tag, close_tail in (("</item>", "\n</channel>\n</rss>"), ("</entry>", "\n</feed>")):
            idx = txt.rfind(end_tag)
            if idx != -1:
                repaired = txt[: idx + len(end_tag)] + close_tail
                try:
                    return ET.fromstring(repaired.encode("utf-8"))
                except ET.ParseError:
                    continue
    except Exception:
        pass
    return None


def _extract_rss_entries_from_root(
    root: Any,
    cutoff: datetime.datetime,
    fallback_cutoff: datetime.datetime,
    per_feed_max: int = 3,
) -> List[Dict[str, str]]:
    feed_title = ""
    for ch_title in root.findall("./channel/title"):
        if ch_title.text:
            feed_title = ch_title.text.strip()
            break
    if not feed_title:
        for a_title in root.findall("{http://www.w3.org/2005/Atom}title"):
            if a_title.text:
                feed_title = a_title.text.strip()
                break

    recent_items: List[Dict[str, str]] = []
    older_items: List[Dict[str, str]] = []
    items = root.findall(".//item")
    if items:
        for it in items[:10]:
            title = _strip_html((it.findtext("title") or "").strip())
            link = _safe_http_url((it.findtext("link") or "").strip())
            desc = _strip_html(
                (it.findtext("description") or it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "").strip()
            )
            author = _strip_html(
                (it.findtext("author") or it.findtext("{http://purl.org/dc/elements/1.1/}creator") or feed_title).strip()
            )
            pub_raw = (it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or "").strip()
            dt = _parse_feed_date(pub_raw)
            if not (title or desc):
                continue
            rec = {
                "title": title[:140],
                "summary": desc[:420],
                "link": link,
                "author": author[:60] or feed_title[:60],
                "published": dt.strftime("%Y-%m-%d") if dt else pub_raw[:16],
                "source_type": "rss",
            }
            if dt is None or dt >= cutoff:
                recent_items.append(rec)
            elif dt >= fallback_cutoff and len(older_items) < 2:
                older_items.append(rec)
    else:
        atom_ns = "{http://www.w3.org/2005/Atom}"
        for ent in root.findall(f".//{atom_ns}entry")[:10]:
            title = _strip_html((ent.findtext(f"{atom_ns}title") or "").strip())
            link = ""
            for lk in ent.findall(f"{atom_ns}link"):
                rel = lk.attrib.get("rel", "alternate")
                href = _safe_http_url(lk.attrib.get("href", ""))
                if href and (rel == "alternate" or not link):
                    link = href
            summary = _strip_html(
                (ent.findtext(f"{atom_ns}summary") or ent.findtext(f"{atom_ns}content") or "").strip()
            )
            author = _strip_html((ent.findtext(f"{atom_ns}author/{atom_ns}name") or feed_title).strip())
            pub_raw = (ent.findtext(f"{atom_ns}published") or ent.findtext(f"{atom_ns}updated") or "").strip()
            dt = _parse_feed_date(pub_raw)
            if not (title or summary):
                continue
            rec = {
                "title": title[:140],
                "summary": summary[:420],
                "link": link,
                "author": author[:60] or feed_title[:60],
                "published": dt.strftime("%Y-%m-%d") if dt else pub_raw[:16],
                "source_type": "rss",
            }
            if dt is None or dt >= cutoff:
                recent_items.append(rec)
            elif dt >= fallback_cutoff and len(older_items) < 2:
                older_items.append(rec)

    return (recent_items or older_items)[:per_feed_max]


def _fetch_single_rss_feed(
    safe_url: str,
    cutoff: datetime.datetime,
    fallback_cutoff: datetime.datetime,
    per_feed_max: int = 3,
    timeout: int = 8,
) -> List[Dict[str, str]]:
    import urllib.request

    req = urllib.request.Request(
        safe_url,
        method="GET",
        headers={
            "User-Agent": "StudyAtelier-Anki/1.6",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read(3_000_000)
        root = _parse_rss_xml_safe(xml_bytes)
        if root is None:
            return []
    except Exception:
        return []

    return _extract_rss_entries_from_root(root, cutoff, fallback_cutoff, per_feed_max=per_feed_max)


def fetch_rss_entries(rss_urls: List[str], max_days: int = 14, timeout: int = 8) -> List[Dict[str, str]]:
    now = datetime.datetime.now()
    cutoff = now - datetime.timedelta(days=max(1, int(max_days or 14)))
    fallback_cutoff = now - datetime.timedelta(days=max(45, int(max_days or 14)))
    per_feed_max = 3

    safe_urls: List[str] = []
    seen_u: set[str] = set()
    for u in rss_urls[:10]:
        safe = _safe_http_url(u)
        if safe and safe not in seen_u:
            seen_u.add(safe)
            safe_urls.append(safe)
    if not safe_urls:
        return []

    import concurrent.futures

    feed_buckets: List[List[Dict[str, str]]] = []
    max_workers = min(6, len(safe_urls))
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
    try:
        futures = [
            pool.submit(_fetch_single_rss_feed, u, cutoff, fallback_cutoff, per_feed_max, int(timeout or 8))
            for u in safe_urls
        ]
        concurrent.futures.wait(futures, timeout=max(9.0, float(timeout or 8) + 3.0))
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

    # Round-robin interleave across feeds so slow essayists are never buried by daily bloggers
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


def resolve_radar_readiness(settings: Optional[Dict[str, Any]]) -> Tuple[bool, str, str]:
    from . import radar_sources

    cfg = settings or {}
    mode = str(cfg.get("mind_radar_mode", "auto") or "auto").strip().lower()
    if mode not in ("auto", "x_direct", "gemini_search", "rss_llm", "grok_x_search"):
        mode = "auto"

    llm_conf = resolve_llm_config(cfg)
    rsshub_base = str(cfg.get("mind_rsshub_base_url", "") or "").strip()
    rss_urls = parse_watch_rss(cfg.get("mind_watch_rss", ""), rsshub_base_url=rsshub_base)
    xai_key = _load_saved_xai_api_key()
    if not xai_key and llm_conf["provider_id"] == "xai" and llm_conf["api_key"]:
        xai_key = llm_conf["api_key"]

    x_auth = radar_sources.get_x_auth_status()
    x_logged_in = bool(x_auth.get("connected"))
    x_usable = bool(x_logged_in and not x_auth.get("circuit_open"))

    gemini_ready = bool(
        llm_conf["is_ready"]
        and (
            llm_conf["provider_id"] == "gemini"
            or "generativelanguage.googleapis.com" in llm_conf["url"].lower()
            or llm_conf["api_key"].startswith("AIza")
        )
    )

    if mode == "x_direct":
        if x_logged_in and llm_conf["is_ready"]:
            return True, "x_direct", f"X 直连 + {llm_conf['model']}"
        return False, "x_direct", "X 直连"

    if mode == "grok_x_search":
        if xai_key:
            gmodel = str(cfg.get("mind_grok_model") or "grok-4.3").strip() or "grok-4.3"
            return True, "grok_x_search", f"xAI Grok ({gmodel})"
        return False, "grok_x_search", "xAI Grok"

    if mode == "rss_llm":
        if rss_urls and llm_conf["is_ready"]:
            return True, "rss_llm", f"智能 RSS + {llm_conf['model']}"
        return False, "rss_llm", "智能 RSS + LLM"

    if mode == "gemini_search":
        if gemini_ready:
            g_lbl = llm_conf["model"] if llm_conf["provider_id"] == "gemini" else "gemini-3.8-flash"
            return True, "gemini_search", f"Gemini 搜索 ({g_lbl})"
        return False, "gemini_search", "Gemini 搜索"

    if x_usable and llm_conf["is_ready"]:
        if rss_urls:
            return True, "auto_direct", f"X 直连 + 智能 RSS ({llm_conf['model']})"
        return True, "x_direct", f"X 直连 + {llm_conf['model']}"
    if rss_urls and llm_conf["is_ready"] and gemini_ready:
        return True, "auto_both", f"Gemini 联网 + RSS ({llm_conf['model']})"
    if rss_urls and llm_conf["is_ready"]:
        return True, "rss_llm", f"智能 RSS + {llm_conf['model']}"
    if gemini_ready:
        g_lbl = llm_conf["model"] if llm_conf["provider_id"] == "gemini" else "gemini-3.8-flash"
        return True, "gemini_search", f"Gemini 搜索 ({g_lbl})"
    if xai_key:
        gmodel = str(cfg.get("mind_grok_model") or "grok-4.3").strip() or "grok-4.3"
        return True, "grok_x_search", f"xAI Grok ({gmodel})"
    if x_logged_in and llm_conf["is_ready"]:
        return True, "x_direct", f"X 直连 + {llm_conf['model']}"
    return False, "none", ""


_GENERIC_INDEX_PATHS = {
    "", "home", "index", "about", "blog", "posts", "articles",
    "feed", "essays", "podcast", "news", "search", "archive", "tags", "topics",
}


def _is_deep_permalink(url: str) -> bool:
    u = _safe_http_url(url)
    if not u:
        return False
    try:
        parsed = urllib.parse.urlparse(u)
    except Exception:
        return False
    host = (parsed.netloc or "").lower()
    path = parsed.path or ""
    clean_path = path.strip("/")
    low_path = clean_path.lower()

    if host in ("x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"):
        return bool(re.match(r"^(?:[A-Za-z0-9_]{1,25}|i/web)/(?:status|articles)/\d+", path.lstrip("/"), re.I))

    if host == "vertexaisearch.cloud.google.com" and path.startswith("/grounding-api-redirect/"):
        return True

    if low_path in _GENERIC_INDEX_PATHS:
        return False
    if host == "www.google.com" and path.startswith("/search"):
        return False
    if parsed.query and re.search(r"(?:^|&)(?:v|p|id|story_id|post_id|memo_id)=[^&]+", parsed.query, re.I):
        return True
    if "/" in clean_path:
        return True
    return len(clean_path) >= 8


def _resolve_redirect_target(url: str, timeout: int = 4) -> str:
    cur = _safe_http_url(url)
    if not cur:
        return ""
    import urllib.error
    import urllib.request

    class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(_NoRedirectHandler())
    for _ in range(3):
        next_loc = ""
        for method, extra_headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
            req = urllib.request.Request(
                cur,
                method=method,
                headers={"User-Agent": "StudyAtelier-Anki/1.6", **extra_headers},
            )
            try:
                with opener.open(req, timeout=timeout) as resp:
                    if 300 <= getattr(resp, "status", 200) < 400:
                        loc = resp.headers.get("Location") or ""
                        if loc:
                            next_loc = urllib.parse.urljoin(cur, str(loc).strip())
                    break
            except urllib.error.HTTPError as exc:
                if exc.code in (301, 302, 303, 307, 308):
                    loc = exc.headers.get("Location") or ""
                    if loc:
                        next_loc = urllib.parse.urljoin(cur, str(loc).strip())
                    break
                if method == "HEAD" and exc.code == 405:
                    continue
                break
            except Exception:
                break
        safe_next = _safe_http_url(next_loc)
        if not safe_next or safe_next == cur:
            break
        cur = safe_next
    return cur


def _probe_live_permalink(url: str, timeout: int = 4) -> bool:
    u = _safe_http_url(url)
    if not _is_deep_permalink(u):
        return False
    parsed = urllib.parse.urlparse(u)
    host = (parsed.netloc or "").lower()
    if host in ("x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"):
        return bool(re.match(r"^(?:[A-Za-z0-9_]{1,25}|i/web)/(?:status|articles)/\d+", (parsed.path or "").lstrip("/"), re.I))
    import urllib.error
    import urllib.request

    for method, extra_headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        req = urllib.request.Request(
            u,
            method=method,
            headers={"User-Agent": "Mozilla/5.0 StudyAtelier/1.6", **extra_headers},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", 200)
                return code < 400
        except urllib.error.HTTPError as exc:
            if exc.code == 405 and method == "HEAD":
                continue
            return exc.code in (401, 403, 429)
        except Exception:
            return False
    return False


def _build_precision_search_url(author: str, title: str, search_query: str = "") -> str:
    q = str(search_query or "").strip()
    if not q:
        parts = [str(author or "").strip(), str(title or "").strip()]
        q = " ".join(p for p in parts if p).strip()
    if not q:
        q = "thinker essay"
    return "https://www.google.com/search?q=" + urllib.parse.quote(q)


def _extract_grounding_records(cand: Dict[str, Any]) -> List[Dict[str, str]]:
    gm = cand.get("groundingMetadata") or {}
    chunks = gm.get("groundingChunks") or []
    supports = gm.get("groundingSupports") or []
    support_by_idx: Dict[int, List[str]] = {}
    for sup in supports:
        if not isinstance(sup, dict):
            continue
        seg = sup.get("segment") or {}
        stxt = str(seg.get("text") or "").strip()
        if not stxt:
            continue
        for ci in (sup.get("groundingChunkIndices") or []):
            try:
                support_by_idx.setdefault(int(ci), []).append(stxt)
            except Exception:
                pass

    records: List[Dict[str, str]] = []
    for idx, ch in enumerate(chunks[:8]):
        if not isinstance(ch, dict) or not isinstance(ch.get("web"), dict):
            continue
        raw_uri = _safe_http_url(ch["web"].get("uri", ""))
        if not raw_uri:
            continue
        records.append({
            "uri": raw_uri,
            "title": str(ch["web"].get("title", "") or "").strip(),
            "resolved_url": raw_uri,
            "support_text": " ".join(support_by_idx.get(idx, []))[:400],
        })

    def _resolve_idx(r: Dict[str, str]) -> None:
        if "vertexaisearch.cloud.google.com/grounding-api-redirect/" in r["uri"]:
            dest = _resolve_redirect_target(r["uri"], timeout=4)
            if dest:
                r["resolved_url"] = dest

    threads: List[threading.Thread] = []
    for rec in records:
        if "vertexaisearch.cloud.google.com/grounding-api-redirect/" in rec["uri"]:
            t = threading.Thread(target=_resolve_idx, args=(rec,), daemon=True)
            t.start()
            threads.append(t)
    for t in threads:
        t.join(timeout=4.5)
    return records


def _match_gemini_card_url(
    candidate_url: str,
    grounding_records: List[Dict[str, str]],
    used_urls: set,
    author: str,
    title: str,
    lead: str,
    search_query: str = "",
    allow_single_fallback: bool = False,
) -> Tuple[str, str]:
    cand = _safe_http_url(candidate_url)
    cand_norm = _normalize_radar_url(cand) if cand else ""
    auth_key = _normalize_author_key(author)
    kw_source = f"{search_query} {title} {lead}".lower()
    latin_tokens = [tok for tok in re.findall(r"[a-z0-9_]{3,}", kw_source) if tok not in {"https", "http", "com", "www"}]

    best_score = -1
    best_url = ""
    fallback_url = ""

    for rec in grounding_records:
        target = _safe_http_url(rec.get("resolved_url") or rec.get("uri") or "")
        if not _is_deep_permalink(target):
            continue
        if target in used_urls or rec.get("uri") in used_urls:
            continue

        if not fallback_url:
            fallback_url = target

        score = 0
        t_norm = _normalize_radar_url(target)
        rec_title = str(rec.get("title") or "").lower()
        sup_text = str(rec.get("support_text") or "").lower()
        hay = f"{target.lower()} {rec_title} {sup_text}"

        if cand_norm and (cand_norm == t_norm or cand_norm == _normalize_radar_url(rec.get("uri", ""))):
            score += 100
        elif cand:
            try:
                c_host = urllib.parse.urlparse(cand).netloc.lower()
                t_host = urllib.parse.urlparse(target).netloc.lower()
                if c_host and c_host == t_host:
                    score += 35
            except Exception:
                pass

        if auth_key and (auth_key in hay or any(part in hay for part in auth_key.split() if len(part) >= 4)):
            score += 25
        for tok in latin_tokens[:8]:
            if tok in hay:
                score += 10
        if title and len(title) >= 4 and sup_text:
            clean_t = re.sub(r"\s+", "", title.lower())
            clean_sup = re.sub(r"\s+", "", sup_text)
            if any(clean_t[i : i + 3] in clean_sup for i in range(0, max(1, len(clean_t) - 2))):
                score += 25

        if score > best_score:
            best_score = score
            best_url = target

    if best_url and (best_score > 0 or (allow_single_fallback and len(grounding_records) == 1)):
        used_urls.add(best_url)
        return best_url, "exact"

    if cand and _is_deep_permalink(cand) and cand not in used_urls and _probe_live_permalink(cand):
        used_urls.add(cand)
        return cand, "exact"

    return _build_precision_search_url(author, title, search_query), "search"


def _pick_verified_url(
    candidate_url: str,
    verified_urls: List[str],
    allow_x_fallback: bool = True,
    author: str = "",
) -> str:
    cand = _safe_http_url(candidate_url)
    clean_verified = [_safe_http_url(u) for u in verified_urls if _safe_http_url(u)]
    if cand and cand in clean_verified and _is_deep_permalink(cand):
        return cand
    if cand and _is_deep_permalink(cand) and re.match(r"^https://(?:x|twitter)\.com/(?:[A-Za-z0-9_]{1,25}|i/web)/(?:status|articles)/\d+", cand, re.I):
        return cand
    for vu in clean_verified:
        if _is_deep_permalink(vu):
            return vu
    return ""


def _call_gemini_grounded_radar_batch(
    settings: Optional[Dict[str, Any]],
    api_key: str,
    handles: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
    count: int = 2,
    recent_authors: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    conf = resolve_llm_config(settings, api_key)
    model_id = (
        conf["model"]
        if (conf["provider_id"] == "gemini" or "gemini" in conf["model"].lower())
        else "gemini-3.8-flash"
    )
    model_clean = model_id.replace("models/", "").strip().lower() or "gemini-3.8-flash"
    key = conf["api_key"]
    if not key:
        raise RuntimeError("no_gemini_api_key")

    n_target = max(1, min(4, int(count or 2)))
    since_date = (datetime.date.today() - datetime.timedelta(days=max(1, int(days or 7)))).isoformat()
    rotated = _select_rotated_handles(handles, recent_authors=recent_authors, limit=5) or handles[:5]
    people_str = ", ".join(("@" + h if re.match(r"^[A-Za-z0-9_]{1,20}$", h) else h) for h in rotated)
    avoid = "、".join(existing_titles[-8:]) if existing_titles else ("无" if zh else "none")
    ctx_block = f"\n\n用户个人关注脉络（可优先匹配相关性）:\n{personal_ctx}" if personal_ctx else ""

    if zh:
        sys_p = (
            "你是一个主动信息降噪策展人。请使用 Google 搜索查找指定人物或 X 账号近期真实发表的单篇长文、X/Twitter 贴文（status/文章）或专访。"
            f"严格过滤日常寒暄、促销广告与无信息量转发，挑选 {n_target} 条来自【不同人物/作者】的高密度一手观点（绝不重复同一作者）。"
            "【链接严格要求】：`source_url` 必须填你通过 Google 搜索工具真实搜到的【具体单篇文章/单条帖子的永久深链接】（如 `/status/数字`、`/p/...`、博客具体文章页），"
            "严禁填写 `https://x.com/用户名` 这种个人主页或官网首页；若确实找不到单帖精确 URL，请将 `source_url` 留空并把可用于精准定位原文的英文关键词写进 `search_query`。"
            "只返回严格 JSON 数组 `[...]`，不要用 Markdown 代码块。每个对象键名固定为："
            "title (<=18字), author (如 @karpathy 或人名), lead (1句核心原文观点中文凝练, <=38字), "
            "note (1-2句为何值得关注+对学习者的启发, <=68字), source_url (真实单帖或文章深链接), "
            "search_query (4-7个英文/原文精确搜索词，含作者名与核心短语), prompt_label (4-6字), prompt (30-55字延伸思考问题)。"
        )
        usr_p = (
            f"本轮重点检索对象（请各自独立覆盖不同人物）：{people_str}\n"
            f"时间范围：{since_date} 至今\n"
            f"避免与这些已有标题重复：{avoid}\n"
            f"挑出 {n_target} 条来自不同作者的高信号内容，输出严格 JSON 数组。"
            f"{ctx_block}"
        )
    else:
        sys_p = (
            "You are a high-signal thinker curator. Use Google Search to find recent public X/Twitter posts (`.../status/...`) or deep essays from the target thinkers. "
            f"Filter out promo fluff and trivial banter; pick {n_target} insights strictly from DIFFERENT authors. "
            "CRITICAL URL RULE: `source_url` MUST be an exact deep permalink to the specific post or article found via search — NEVER return a bare profile URL (`https://x.com/user`) or site homepage. "
            "If no exact post permalink exists, leave `source_url` empty and put 4-7 exact search keywords in `search_query`. "
            "Return a strict JSON array `[...]` only (no markdown fences) with keys: title, author, lead, note, source_url, search_query, prompt_label, prompt."
        )
        usr_p = (
            f"Target thinkers (cover distinct authors): {people_str}\n"
            f"Window: since {since_date}\n"
            f"Avoid repeating: {avoid}\n"
            f"Search their recent X posts or essays, select {n_target} distinct authors' insights, and return a JSON array with exact deep permalinks."
            f"{ctx_block}"
        )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model_clean)}:generateContent"
    gen_cfg: Dict[str, Any] = {"temperature": 0.55, "maxOutputTokens": 3072}
    if any(model_clean.startswith(pfx) for pfx in ("gemini-4", "gemini-3", "gemini-2.5")):
        gen_cfg["thinkingConfig"] = {"thinkingBudget": 512}

    def _post_gemini(gcfg: Dict[str, Any]) -> str:
        import urllib.request

        payload = {
            "systemInstruction": {"parts": [{"text": sys_p}]},
            "contents": [{"role": "user", "parts": [{"text": usr_p}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": gcfg,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": key, "User-Agent": "StudyAtelier-Anki/1.6"},
        )
        with urllib.request.urlopen(req, timeout=35) as resp:
            return resp.read().decode("utf-8", errors="replace")

    import urllib.error

    try:
        raw = _post_gemini(gen_cfg)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if exc.code == 400 and "thinkingConfig" in gen_cfg and ("thinking" in body.lower() or "unknown" in body.lower()):
            fallback_cfg = {k: v for k, v in gen_cfg.items() if k != "thinkingConfig"}
            try:
                raw = _post_gemini(fallback_cfg)
            except urllib.error.HTTPError as exc2:
                body2 = ""
                try:
                    body2 = exc2.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                raise RuntimeError(f"HTTP {exc2.code}: {body2[:160] or exc2.reason}") from exc2
            except urllib.error.URLError as exc2:
                raise RuntimeError(f"network_error: {exc2.reason}") from exc2
        else:
            raise RuntimeError(f"HTTP {exc.code}: {body[:160] or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"network_error: {exc.reason}") from exc
    except Exception as exc:
        raise RuntimeError(f"gemini_search_error: {exc}") from exc

    obj = json.loads(raw)
    cands = obj.get("candidates") or []
    if not cands or not isinstance(cands[0], dict):
        raise RuntimeError("empty_gemini_candidates")
    cand = cands[0]
    parts = cand.get("content", {}).get("parts") or []
    text_out = _strip_think_tags("\n".join(str(p.get("text", "") or "") for p in parts if isinstance(p, dict)))
    if not text_out:
        raise RuntimeError(f"empty_gemini_text (finishReason={cand.get('finishReason', 'unknown')})")

    grounding_records = _extract_grounding_records(cand)
    items = _parse_json_cards(text_out)
    if not items:
        raise RuntimeError("invalid_radar_json")

    out: List[Dict[str, str]] = []
    seen_authors: set[str] = set()
    used_urls: set[str] = set()
    allow_single = len(items) == 1
    for parsed in items:
        auth = str(parsed.get("author", "") or "").strip()[:48]
        ak = _normalize_author_key(auth)
        if ak and ak in seen_authors:
            continue
        if ak:
            seen_authors.add(ak)
        resolved_url, link_kind = _match_gemini_card_url(
            parsed.get("source_url", ""),
            grounding_records,
            used_urls,
            author=auth,
            title=parsed.get("title", ""),
            lead=parsed.get("body", ""),
            search_query=parsed.get("search_query", ""),
            allow_single_fallback=allow_single,
        )
        out.append({
            "title": parsed["title"],
            "body": parsed["body"],
            "prompt_label": parsed["prompt_label"],
            "prompt": parsed["prompt"],
            "author": auth,
            "source_url": resolved_url,
            "link_kind": link_kind,
            "model": model_clean,
            "provider": "gemini_search",
        })
        if len(out) >= n_target:
            break
    return out


def _call_gemini_grounded_radar(
    settings: Optional[Dict[str, Any]],
    api_key: str,
    handles: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
) -> Dict[str, str]:
    items = _call_gemini_grounded_radar_batch(
        settings, api_key, handles, days, zh, existing_titles, personal_ctx=personal_ctx, count=1
    )
    if not items:
        raise RuntimeError("invalid_radar_json")
    return items[0]


def _call_grok_x_search_radar_batch(
    settings: Optional[Dict[str, Any]],
    xai_key: str,
    handles: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
    count: int = 3,
) -> List[Dict[str, str]]:
    cfg = settings or {}
    model = str(cfg.get("mind_grok_model") or "grok-4.3").strip() or "grok-4.3"
    key = str(xai_key or "").strip()
    if not key:
        raise RuntimeError("no_xai_api_key")

    n_target = max(1, min(4, int(count or 3)))
    x_handles = [h for h in handles if re.match(r"^[A-Za-z0-9_]{1,20}$", h)][:20]
    from_iso = (datetime.datetime.utcnow() - datetime.timedelta(days=max(1, int(days or 7)))).strftime("%Y-%m-%dT00:00:00Z")
    avoid = "、".join(existing_titles[-8:]) if existing_titles else ("无" if zh else "none")
    targets_desc = ", ".join("@" + h for h in x_handles) if x_handles else ", ".join(handles[:10])
    ctx_block = f"\n\n用户个人关注脉络（优先挑选与以下学习主题呼应的帖子）:\n{personal_ctx}" if personal_ctx else ""

    if zh:
        sys_p = (
            "你是一个主动信息降噪策展人。使用 x_search 检索指定 X 账号近期最新帖子，过滤掉闲聊/广告/无信息量转发，"
            f"挑选 {n_target} 条最具洞察力或一手判断的帖子（尽量覆盖不同作者）。"
            "只返回严格 JSON 数组 `[...]`（无 Markdown 代码块），每个对象键名："
            "title (<=18字), author (@handle), lead (1句核心观点中文凝练, <=38字), "
            "note (1-2句深度解读, <=68字), source_url (真实原帖链接), prompt_label (4-6字), prompt (30-55字思考问题)。"
        )
        usr_p = f"重点检索 X 账号：{targets_desc}\n时间：{from_iso} 至今\n避免重复：{avoid}\n选出 {n_target} 条最有价值的内容输出 JSON 数组。{ctx_block}"
    else:
        sys_p = (
            f"Use x_search to scan recent posts from these X accounts, filter out noise/promo, and pick {n_target} distinct high-signal insights. "
            "Return strict JSON array only (no markdown fences) with keys: title, author, lead, note, source_url, prompt_label, prompt."
        )
        usr_p = f"Handles: {targets_desc}\nSince: {from_iso}\nAvoid: {avoid}{ctx_block}"

    tool_spec: Dict[str, Any] = {"type": "x_search", "from_date": from_iso}
    if x_handles:
        tool_spec["allowed_x_handles"] = x_handles

    payload = {
        "model": model,
        "input": [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": usr_p},
        ],
        "tools": [tool_spec],
    }
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        "https://api.x.ai/v1/responses",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "StudyAtelier-Anki/1.6",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code}: {body[:160] or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"network_error: {exc.reason}") from exc

    obj = json.loads(raw)
    texts: List[str] = []
    verified_urls: List[str] = []
    for src in obj.get("sources") or []:
        if isinstance(src, dict):
            u = _safe_http_url(src.get("url", ""))
            if u:
                verified_urls.append(u)
    for out_item in obj.get("output") or []:
        if not isinstance(out_item, dict):
            continue
        for cpart in out_item.get("content") or []:
            if isinstance(cpart, dict):
                if cpart.get("text"):
                    texts.append(str(cpart["text"]))
                for ann in cpart.get("annotations") or []:
                    if isinstance(ann, dict):
                        u = _safe_http_url(ann.get("url") or ann.get("text") or "")
                        if u:
                            verified_urls.append(u)

    text_out = _strip_think_tags("\n".join(texts))
    if not text_out:
        raise RuntimeError("empty_grok_x_search_response")
    items = _parse_json_cards(text_out)
    if not items:
        raise RuntimeError("invalid_radar_json")

    out: List[Dict[str, str]] = []
    for parsed in items[:n_target]:
        auth = str(parsed.get("author", "") or "").strip()[:48]
        vurl = _pick_verified_url(parsed.get("source_url", ""), verified_urls, allow_x_fallback=False, author=auth)
        link_kind = "exact" if vurl else "search"
        if not vurl:
            vurl = _build_precision_search_url(auth, parsed.get("title", ""), parsed.get("search_query", ""))
        out.append({
            "title": parsed["title"],
            "body": parsed["body"],
            "prompt_label": parsed["prompt_label"],
            "prompt": parsed["prompt"],
            "author": auth,
            "source_url": vurl,
            "link_kind": link_kind,
            "model": model,
            "provider": "grok_x_search",
        })
    return out


def _call_grok_x_search_radar(
    settings: Optional[Dict[str, Any]],
    xai_key: str,
    handles: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
) -> Dict[str, str]:
    items = _call_grok_x_search_radar_batch(
        settings, xai_key, handles, days, zh, existing_titles, personal_ctx=personal_ctx, count=1
    )
    if not items:
        raise RuntimeError("invalid_radar_json")
    return items[0]


_SOURCE_TYPE_ZH = {
    "x_bookmark": "X 书签收藏",
    "x_direct": "X 动态",
    "bluesky": "Bluesky 动态",
    "rss": "订阅文章",
}


def _call_entries_llm_radar_batch(
    settings: Optional[Dict[str, Any]],
    api_key: str,
    entries: List[Dict[str, str]],
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
    count: int = 3,
    seen_fps: Optional[set] = None,
    provider_tag: str = "rss_llm",
) -> List[Dict[str, str]]:
    if not entries:
        raise RuntimeError("empty_direct_entries")
    if seen_fps:
        fresh = [
            e for e in entries
            if not any(fp in seen_fps for fp in _radar_fingerprints(e.get("title", ""), e.get("link", "")))
        ]
        if not fresh:
            return []
        entries = fresh

    n_target = max(1, min(4, min(int(count or 3), len(entries))))
    conf = resolve_llm_config(settings, api_key)
    avoid = "、".join(existing_titles[-8:]) if existing_titles else ("无" if zh else "none")
    digest_lines = []
    for idx, ent in enumerate(entries[:14], 1):
        st = _SOURCE_TYPE_ZH.get(str(ent.get("source_type") or "rss"), "关注内容") if zh else str(ent.get("source_type") or "feed")
        digest_lines.append(
            f"[{idx}] 来源:{st} | 标题:{ent['title']} | 作者:{ent['author']} | 日期:{ent['published']}\n正文摘要:{ent['summary']}"
        )
    feed_block = "\n\n".join(digest_lines)
    ctx_block = f"\n\n用户个人关注脉络（优先筛选与之共振的内容）:\n{personal_ctx}" if personal_ctx else ""

    if zh:
        sys_p = (
            "你是一个严选高信号内容的信息过滤器。下面是用户内置关注雷达直接抓回的真实最新动态（包含 X 关注博主推文、X 个人书签收藏、Bluesky 与订阅博客）。"
            f"请淘汰水帖、广告与寒暄，从【不同作者/信源】中各自严选最值得思考的 {n_target} 条（尽量分散作者，绝不连续选同一位作者，分别给出不同编号 picked_index）。"
            "只返回严格 JSON 数组 `[...]`（无 Markdown 代码块），每个对象键名："
            "picked_index (整数 1..N), title (<=18字), author (作者名), lead (1句核心观点凝练, <=38字), "
            "note (1-2句精选解读, <=68字), prompt_label (4-6字), prompt (30-55字思考问题)。"
        )
        usr_p = f"避免与已有标题重复：{avoid}{ctx_block}\n\n真实信源候选列表：\n{feed_block}"
    else:
        sys_p = (
            "You are a strict signal filter over true-source posts and essays fetched directly from the user's watchlist (X posts, X bookmarks, Bluesky, and RSS). "
            f"Select up to {n_target} highest-value items from DIFFERENT authors by picked_index (1-based) and return strict JSON array `[...]` only: "
            "picked_index, title, author, lead, note, prompt_label, prompt."
        )
        usr_p = f"Avoid repeating: {avoid}{ctx_block}\n\nEntries:\n{feed_block}"

    raw_reply = call_llm_text(settings, api_key, sys_p, usr_p, max_tokens=1600, temperature=0.45)
    items = _parse_json_cards(raw_reply)
    if not items:
        raise RuntimeError("invalid_radar_json")

    out: List[Dict[str, str]] = []
    used_indices: set[int] = set()
    used_authors: set[str] = set()
    for parsed in items:
        picked_idx = 0
        try:
            idx_val = int(parsed.get("picked_index") or 1) - 1
            if 0 <= idx_val < len(entries):
                picked_idx = idx_val
        except Exception:
            picked_idx = 0
        if picked_idx in used_indices:
            found_alt = False
            for alt_i, alt_ent in enumerate(entries):
                alt_ak = _normalize_author_key(alt_ent.get("author", ""))
                if alt_i not in used_indices and (not alt_ak or alt_ak not in used_authors):
                    picked_idx = alt_i
                    found_alt = True
                    break
            if not found_alt:
                continue
        chosen = entries[picked_idx]
        auth = (str(parsed.get("author") or "").strip() or chosen["author"])[:48]
        ak = _normalize_author_key(auth) or _normalize_author_key(chosen.get("author", ""))
        if ak and ak in used_authors:
            continue
        used_indices.add(picked_idx)
        if ak:
            used_authors.add(ak)
        out.append({
            "title": parsed["title"],
            "body": parsed["body"],
            "prompt_label": parsed["prompt_label"],
            "prompt": parsed["prompt"],
            "author": auth,
            "source_url": _safe_http_url(chosen.get("link", "")),
            "link_kind": "exact",
            "model": conf["model"],
            "provider": provider_tag,
        })
        if len(out) >= n_target:
            break
    return out


def _call_rss_llm_radar_batch(
    settings: Optional[Dict[str, Any]],
    api_key: str,
    rss_urls: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
    count: int = 2,
    seen_fps: Optional[set] = None,
    raw_rss_text: Optional[str] = None,
    data_dir: Optional[str] = None,
) -> List[Dict[str, str]]:
    from . import radar_sources

    cfg = settings or {}
    rsshub_base = str(cfg.get("mind_rsshub_base_url", "") or "").strip()
    source_text = raw_rss_text if raw_rss_text is not None else "\n".join(rss_urls or [])
    entries = radar_sources.fetch_smart_open_entries(
        source_text,
        rsshub_base_url=rsshub_base,
        max_days=days,
        data_dir=data_dir,
    )
    if not entries:
        raise RuntimeError("empty_rss_entries")
    return _call_entries_llm_radar_batch(
        settings,
        api_key,
        entries,
        zh,
        existing_titles,
        personal_ctx=personal_ctx,
        count=count,
        seen_fps=seen_fps,
        provider_tag="rss_llm",
    )


def _call_rss_llm_radar(
    settings: Optional[Dict[str, Any]],
    api_key: str,
    rss_urls: List[str],
    days: int,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
) -> Dict[str, str]:
    items = _call_rss_llm_radar_batch(
        settings, api_key, rss_urls, days, zh, existing_titles, personal_ctx=personal_ctx, count=1
    )
    if not items:
        raise RuntimeError("invalid_radar_json")
    return items[0]


def _load_today_ai_cards(date_iso: str, topic: str, lang_key: str) -> List[Dict[str, Any]]:
    cache = _read_cache()
    if cache.get("date") != date_iso:
        return []
    bucket = cache.get("buckets", {}).get(f"{topic}:{lang_key}", [])
    return [c for c in bucket if isinstance(c, dict) and c.get("body")] if isinstance(bucket, list) else []


def needs_daily_radar_prefetch(
    settings: Optional[Dict[str, Any]],
    zh: bool,
    data_dir: Optional[str] = None,
) -> bool:
    cfg = settings or {}
    if not bool(cfg.get("mind_radar_auto_prefetch", True)):
        return False
    ready, _, _ = resolve_radar_readiness(cfg)
    if not ready:
        return False
    today_iso = datetime.date.today().isoformat()
    with _CACHE_LOCK:
        if time.time() < _DAILY_PREFETCH_RETRY_AFTER:
            return False
        inbox = _read_radar_inbox(data_dir=data_dir)
        return str(inbox.get("last_daily_fetch_date") or "") != today_iso


def needs_daily_ai_card(topic: Optional[str], settings: Optional[Dict[str, Any]], zh: bool) -> bool:
    norm = normalize_topic(topic)
    if norm == "Watchlist":
        return needs_daily_radar_prefetch(settings, zh)
    conf = resolve_llm_config(settings)
    if not conf["is_ready"]:
        return False
    lang_key = "zh" if zh else "en"
    today_iso = datetime.date.today().isoformat()
    return len(_load_today_ai_cards(today_iso, norm, lang_key)) == 0


def get_display_card(
    topic: Optional[str],
    settings: Optional[Dict[str, Any]],
    zh: bool = True,
    display_index: Optional[int] = None,
) -> Dict[str, Any]:
    norm = normalize_topic(topic)
    lang_key = "zh" if zh else "en"
    today_iso = datetime.date.today().isoformat()
    conf = resolve_llm_config(settings)
    radar_ready, _, radar_label = resolve_radar_readiness(settings)

    pool: List[Dict[str, Any]] = []
    if norm == "Watchlist":
        radar_items = _load_ordered_radar_items(lang_key)
        for c in radar_items:
            pool.append({
                "id": str(c.get("id") or ""),
                "source": "ai",
                "model": str(c.get("model") or conf["model"]),
                "topic": "Watchlist",
                "title": str(c.get("title") or "").strip(),
                "body": str(c.get("body") or "").strip(),
                "prompt_label": str(c.get("prompt_label") or ("AI 思考追问" if zh else "Reflection")).strip(),
                "prompt": str(c.get("prompt") or "").strip(),
                "author": str(c.get("author") or "").strip(),
                "source_url": _safe_http_url(c.get("source_url", "")),
                "link_kind": str(c.get("link_kind") or ("exact" if _is_deep_permalink(str(c.get("source_url", ""))) else "search")),
                "personalized": bool(c.get("personalized", False)),
                "seen": bool(c.get("seen", False)),
                "created_date": str(c.get("created_date") or ""),
            })
        ai_count = len(radar_items)
        if ai_count == 0:
            curated_src = [c for c in CURATED_CARDS if c["topic"] == "Watchlist"]
            for c in curated_src:
                pool.append({
                    "id": "",
                    "source": "curated",
                    "model": "",
                    "topic": c["topic"],
                    "title": c["title_zh"] if zh else c["title_en"],
                    "body": c["body_zh"] if zh else c["body_en"],
                    "prompt_label": c["prompt_label_zh"] if zh else c["prompt_label_en"],
                    "prompt": c["prompt_zh"] if zh else c["prompt_en"],
                    "author": "",
                    "source_url": "",
                    "personalized": False,
                    "seen": False,
                    "created_date": "",
                })
    else:
        ai_cards = _load_today_ai_cards(today_iso, norm, lang_key)
        for c in ai_cards:
            pool.append({
                "id": "",
                "source": "ai",
                "model": str(c.get("model") or conf["model"]),
                "topic": str(c.get("topic") or norm),
                "title": str(c.get("title") or "").strip(),
                "body": str(c.get("body") or "").strip(),
                "prompt_label": str(c.get("prompt_label") or ("AI 思考追问" if zh else "Reflection")).strip(),
                "prompt": str(c.get("prompt") or "").strip(),
                "author": str(c.get("author") or "").strip(),
                "source_url": _safe_http_url(c.get("source_url", "")),
                "link_kind": str(c.get("link_kind") or ("exact" if _is_deep_permalink(str(c.get("source_url", ""))) else "search")),
                "personalized": bool(c.get("personalized", False)),
            })
        ai_count = len(ai_cards)

        if norm == "Random":
            curated_src = [c for c in CURATED_CARDS if c["topic"] != "Watchlist"]
        else:
            curated_src = [c for c in CURATED_CARDS if c["topic"] == norm]
        if not curated_src:
            curated_src = [c for c in CURATED_CARDS if c["topic"] != "Watchlist"] or CURATED_CARDS

        # Deterministic daily rotation across curated items so each day opens fresh
        day_seed = datetime.date.today().toordinal()
        n_cur = len(curated_src)
        start_idx = day_seed % n_cur
        rotated = curated_src[start_idx:] + curated_src[:start_idx]
        for c in rotated:
            pool.append({
                "id": "",
                "source": "curated",
                "model": "",
                "topic": c["topic"],
                "title": c["title_zh"] if zh else c["title_en"],
                "body": c["body_zh"] if zh else c["body_en"],
                "prompt_label": c["prompt_label_zh"] if zh else c["prompt_label_en"],
                "prompt": c["prompt_zh"] if zh else c["prompt_en"],
                "author": "",
                "source_url": "",
                "personalized": False,
            })

    if not pool:
        pool = [{
            "id": "", "source": "curated", "model": "", "topic": norm,
            "title": _short_topic_badge(norm, zh), "body": "", "prompt_label": "", "prompt": "",
            "author": "", "source_url": "", "personalized": False,
        }]

    with _CACHE_LOCK:
        offset = _SESSION_OFFSET

    idx = (int(display_index) if display_index is not None else offset) % len(pool)
    picked = dict(pool[idx])
    picked["ai_ready"] = radar_ready if norm == "Watchlist" else conf["is_ready"]
    picked["provider_label"] = (radar_label or "Thinker Radar") if norm == "Watchlist" else (conf["label_zh"] if zh else conf["label_en"])
    picked["needs_ai_fetch"] = bool(picked["ai_ready"] and ai_count == 0)
    return picked


def _build_mind_card_prompt(
    topic: str,
    zh: bool,
    existing_titles: List[str],
    personal_ctx: str = "",
) -> Tuple[str, str]:
    avoid = "、".join(existing_titles[-6:]) if existing_titles else "无"
    topic_focus_zh = {
        "Random": "在「名人名句、逻辑谬误、批判性思维、心智模型与第一性原理、AI时代提问力与主体性、认知偏差」之间任选一个最值得今天训练的切入点",
        "Quotes": "一条真正经得起推敲的哲学家、科学家或思想家名人名句，并揭示它在 AI 信息过载时代给深度学习者的启示",
        "Fallacies": "一个真实生活或 AI 对话中最容易中招的逻辑谬误（如稻草人、虚假二分、幸存者偏差、基率忽视等），给出通俗例子与反制提问",
        "CriticalThinking": "一个只需要 30 秒就能完成的高质量批判性思维微训练（找隐含假设、证伪测试、激励追踪、定义澄清等）",
        "MentalModels": "一个经久不衰的跨学科心智模型（如第一性原理、二阶思维、逆向思维、地图非疆域、控盘与冗余等）",
        "AIAgency": "一条在 AI 时代人类必须刻意守住的能力或训练习惯（如保持必要思考摩擦、苏格拉底式反向质询 AI、幻觉三秒核验、审美裁决力等）",
        "CognitiveBiases": "一个在刷信息流或看 AI 回复时极易触发的认知偏差（如自动化偏见、迎合偏误、流利度错觉等）及日常避坑法",
    }
    topic_focus_en = {
        "Random": "Pick one sharp angle among timeless quotes, logical fallacies, critical thinking drills, mental models, AI-era agency, or cognitive biases",
        "Quotes": "An authentic, incisive quote from a thinker or scientist with a concrete AI-era insight",
        "Fallacies": "A sharp logical fallacy people fall for in daily debates or AI chats, plus a crisp counter-question",
        "CriticalThinking": "A 30-second practical critical thinking micro-drill for everyday reading",
        "MentalModels": "An enduring cross-disciplinary mental model or first-principles lens",
        "AIAgency": "An essential human capability in the AI era (e.g. desirable difficulty, Socratic prompting, taste, verification)",
        "CognitiveBiases": "A cognitive bias triggered in the AI age (like automation bias or fluency illusion) and a concrete safeguard",
    }
    if zh:
        sys_p = (
            "你是一位精通批判性思维、科学哲学与认知训练的学习导师。"
            "只返回严格 JSON，不要包含 Markdown 代码块。"
            "键名固定为: title (<=16字), "
            "lead (1句最核心的名言、悖论或命题金句，<=38字，独立成句), "
            "note (1-2句凝练解读与 AI 时代启示，<=68字，去掉废话), "
            "prompt_label (4-6字标签，如'反制提问'或'今日练习'), "
            "prompt (30-60字的可执行反问或微训练)。"
        )
        personal_block = (
            f"\n\n用户近期个人笔记、日记与学习脉络（请自然切入他正在思考/学习的真实主题，但不要生硬复述隐私原文）：\n{personal_ctx}"
            if personal_ctx
            else ""
        )
        usr_p = (
            f"请为今天的 Anki 学习首页生成 1 张「{_topic_label(topic, True)}」思维训练卡。\n"
            f"内容要求：{topic_focus_zh.get(topic, topic_focus_zh['Random'])}。\n"
            f"避免与近期已生成的标题重复：{avoid}。\n"
            "语言要求：排版清晰、留白克制、自然凝练的中文，绝不说空洞鸡汤，直接切入认知内核。"
            f"{personal_block}"
        )
    else:
        sys_p = (
            "You are a lucid mentor of critical thinking, philosophy of science, and AI-era cognitive craft. "
            "Return strict JSON only (no markdown fences) with keys: "
            "title (<= 44 chars), "
            "lead (one crisp anchor sentence or quote, <= 24 words), "
            "note (1-2 concise sentences of commentary/AI-era insight, <= 40 words), "
            "prompt_label (2-4 words like '30s Drill' or 'Counter-Move'), "
            "prompt (18-40 words actionable exercise)."
        )
        personal_block = (
            f"\n\nUser's recent notes, journal & study context (tailor the insight subtly to their real focus without reciting raw text):\n{personal_ctx}"
            if personal_ctx
            else ""
        )
        usr_p = (
            f"Create 1 concise daily Mind Studio card for an Anki home screen.\n"
            f"Focus: {topic_focus_en.get(topic, topic_focus_en['Random'])}.\n"
            f"Avoid repeating recent titles: {avoid}.\n"
            "Keep it punchy, layered, and free of empty fluff."
            f"{personal_block}"
        )
    return sys_p, usr_p


def _normalize_parsed_card_obj(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None
    title = str(obj.get("title", "") or "").strip()
    lead = str(obj.get("lead", "") or "").strip()
    note = str(obj.get("note", "") or "").strip()
    body = str(obj.get("body", "") or "").strip()
    if lead and note:
        body = f"{lead}\n{note}"
    elif not body:
        body = lead or note
    prompt_label = str(obj.get("prompt_label", "") or "").strip()
    prompt = str(obj.get("prompt", "") or "").strip()
    if not body:
        return None
    item: Dict[str, Any] = {
        "title": title[:80],
        "body": body[:600],
        "prompt_label": prompt_label[:32],
        "prompt": prompt[:320],
        "author": str(obj.get("author", "") or "").strip()[:48],
        "source_url": str(obj.get("source_url", "") or "").strip(),
        "search_query": str(obj.get("search_query", "") or "").strip()[:100],
    }
    if "picked_index" in obj:
        item["picked_index"] = obj.get("picked_index")
    return item


def _parse_json_cards(raw_text: str) -> List[Dict[str, Any]]:
    text = str(raw_text or "").strip()
    if not text:
        return []
    candidates: List[Any] = []
    # Strip fenced markdown wrappers if present
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.MULTILINE).strip()
    for pat in (r"\[.*\]", r"\{.*\}"):
        m = re.search(pat, cleaned, re.DOTALL)
        if not m:
            continue
        try:
            loaded = json.loads(m.group(0))
        except Exception:
            continue
        if isinstance(loaded, list):
            candidates.extend(loaded)
            break
        if isinstance(loaded, dict):
            nested = loaded.get("items") or loaded.get("cards") or loaded.get("results")
            if isinstance(nested, list):
                candidates.extend(nested)
            else:
                candidates.append(loaded)
            break

    out: List[Dict[str, Any]] = []
    seen_titles: set[str] = set()
    for raw_item in candidates:
        norm = _normalize_parsed_card_obj(raw_item)
        if not norm:
            continue
        tkey = norm["title"].lower()
        if tkey and tkey in seen_titles:
            continue
        if tkey:
            seen_titles.add(tkey)
        out.append(norm)
    return out


def _parse_json_card(raw_text: str) -> Optional[Dict[str, str]]:
    items = _parse_json_cards(raw_text)
    if not items:
        return None
    first = items[0]
    return {
        "title": str(first.get("title", "") or ""),
        "body": str(first.get("body", "") or ""),
        "prompt_label": str(first.get("prompt_label", "") or ""),
        "prompt": str(first.get("prompt", "") or ""),
    }


def _build_notifier(on_done: Optional[Callable[[bool, str], None]]) -> Callable[[bool, str], None]:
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
    return _notify


def trigger_radar_daily_prefetch_async(
    settings: Optional[Dict[str, Any]],
    zh: bool = True,
    on_done: Optional[Callable[[bool, str], None]] = None,
    force: bool = False,
    data_dir: Optional[str] = None,
) -> Tuple[bool, str]:
    lang_key = "zh" if zh else "en"
    today_iso = datetime.date.today().isoformat()
    conf = resolve_llm_config(settings)
    radar_ready, radar_engine, _ = resolve_radar_readiness(settings)
    if not radar_ready:
        return False, f"radar_not_ready:{radar_engine}"

    data_dir_snapshot = _resolved_data_dir(data_dir)
    if not force and not needs_daily_radar_prefetch(settings, zh, data_dir=data_dir_snapshot):
        return False, "already_prefetched"

    flight_key = f"{today_iso}:Watchlist:{lang_key}"
    with _CACHE_LOCK:
        if flight_key in _IN_FLIGHT:
            return False, "in_flight"
        _IN_FLIGHT.add(flight_key)

    settings_snapshot = dict(settings or {})
    api_key_snapshot = conf["api_key"]
    xai_key_snapshot = _load_saved_xai_api_key()
    if not xai_key_snapshot and conf["provider_id"] == "xai" and conf["api_key"]:
        xai_key_snapshot = conf["api_key"]
    handles_snapshot = parse_watch_handles(settings_snapshot.get("mind_watch_handles", ""))
    rss_raw_snapshot = str(settings_snapshot.get("mind_watch_rss", "") or "")
    rsshub_base_snapshot = str(settings_snapshot.get("mind_rsshub_base_url", "") or "").strip()
    x_bookmarks_snapshot = bool(settings_snapshot.get("mind_x_bookmarks_enabled", True))
    rss_snapshot = parse_watch_rss(rss_raw_snapshot, rsshub_base_url=rsshub_base_snapshot)
    requested_mode = str(settings_snapshot.get("mind_radar_mode", "auto") or "auto").strip().lower()
    gemini_ready_snapshot = bool(
        conf["is_ready"]
        and (
            conf["provider_id"] == "gemini"
            or "generativelanguage.googleapis.com" in conf["url"].lower()
            or conf["api_key"].startswith("AIza")
        )
    )
    try:
        days_snapshot = max(1, min(30, int(settings_snapshot.get("mind_radar_days", 7) or 7)))
    except Exception:
        days_snapshot = 7
    active_decks_snapshot = _extract_active_deck_names()
    notify = _build_notifier(on_done)

    def _worker() -> None:
        global _SESSION_OFFSET, _DAILY_PREFETCH_RETRY_AFTER, _LAST_RADAR_ERROR, _LAST_RADAR_ERROR_AT
        try:
            cleanup_radar_inbox_if_due(settings_snapshot, data_dir=data_dir_snapshot)
            personal_ctx_snapshot = collect_personal_context(
                settings_snapshot,
                active_decks=active_decks_snapshot,
                data_dir=data_dir_snapshot,
            )
            with _CACHE_LOCK:
                inbox_now = _read_radar_inbox(data_dir=data_dir_snapshot)
                existing_titles = [
                    str(it.get("title") or "")
                    for it in (inbox_now.get("items") or [])
                    if isinstance(it, dict) and str(it.get("title") or "")
                ]
                recent_authors = [
                    str(it.get("author") or "")
                    for it in (inbox_now.get("items") or [])
                    if isinstance(it, dict) and str(it.get("author") or "")
                ]
                known_fps: set[str] = set(str(x) for x in (inbox_now.get("seen_history") or []) if str(x))
                for it in (inbox_now.get("items") or []):
                    if isinstance(it, dict) and str(it.get("lang") or "zh") == lang_key:
                        known_fps.update(_radar_fingerprints(str(it.get("title") or ""), str(it.get("source_url") or "")))

            raw_cards: List[Dict[str, str]] = []
            errors: List[str] = []

            if radar_engine in ("x_direct", "auto_direct"):
                from . import radar_sources

                x_entries: List[Dict[str, str]] = []
                open_entries: List[Dict[str, str]] = []
                x_err_list: List[str] = []

                def _run_x_direct() -> None:
                    try:
                        ents, x_err = radar_sources.fetch_x_direct_entries(
                            handles_snapshot,
                            max_days=days_snapshot,
                            include_bookmarks=x_bookmarks_snapshot,
                            data_dir=data_dir_snapshot,
                        )
                        x_entries.extend(ents)
                        if x_err:
                            x_err_list.append(x_err)
                    except Exception as exc:
                        x_err_list.append(str(exc))

                def _run_open_sources() -> None:
                    if not rss_snapshot:
                        return
                    try:
                        ents = radar_sources.fetch_smart_open_entries(
                            rss_raw_snapshot,
                            rsshub_base_url=rsshub_base_snapshot,
                            max_days=days_snapshot,
                            data_dir=data_dir_snapshot,
                        )
                        open_entries.extend(ents)
                    except Exception as exc:
                        errors.append(str(exc))

                t_x = threading.Thread(target=_run_x_direct, daemon=True)
                t_open = threading.Thread(target=_run_open_sources, daemon=True)
                t_x.start()
                if radar_engine == "auto_direct" and rss_snapshot:
                    t_open.start()
                t_x.join(timeout=45)
                if radar_engine == "auto_direct" and rss_snapshot:
                    t_open.join(timeout=35)

                if x_err_list:
                    errors.append(x_err_list[0])

                combined_entries: List[Dict[str, str]] = []
                pos_c = 0
                while len(combined_entries) < 16:
                    added_c = False
                    for bucket_c in (x_entries, open_entries):
                        if pos_c < len(bucket_c):
                            combined_entries.append(bucket_c[pos_c])
                            added_c = True
                    if not added_c:
                        break
                    pos_c += 1

                if combined_entries:
                    raw_cards.extend(
                        _call_entries_llm_radar_batch(
                            settings_snapshot,
                            api_key_snapshot,
                            combined_entries,
                            zh,
                            existing_titles,
                            personal_ctx=personal_ctx_snapshot,
                            count=3,
                            seen_fps=known_fps,
                            provider_tag="x_direct" if x_entries else "rss_llm",
                        )
                    )
                elif requested_mode == "auto" and gemini_ready_snapshot:
                    raw_cards.extend(
                        _call_gemini_grounded_radar_batch(
                            settings_snapshot, api_key_snapshot, handles_snapshot, days_snapshot, zh,
                            existing_titles, personal_ctx=personal_ctx_snapshot, count=3,
                            recent_authors=recent_authors,
                        )
                    )
                elif not errors:
                    errors.append("empty_direct_entries")
            elif radar_engine == "auto_both":
                gem_cards: List[Dict[str, str]] = []
                rss_cards: List[Dict[str, str]] = []

                def _run_gem() -> None:
                    try:
                        res = _call_gemini_grounded_radar_batch(
                            settings_snapshot, api_key_snapshot, handles_snapshot, days_snapshot, zh,
                            existing_titles, personal_ctx=personal_ctx_snapshot, count=2,
                            recent_authors=recent_authors,
                        )
                        gem_cards.extend(res)
                    except Exception as exc:
                        errors.append(str(exc))

                def _run_rss() -> None:
                    try:
                        res = _call_rss_llm_radar_batch(
                            settings_snapshot, api_key_snapshot, rss_snapshot, days_snapshot, zh,
                            existing_titles, personal_ctx=personal_ctx_snapshot, count=2, seen_fps=known_fps,
                            raw_rss_text=rss_raw_snapshot, data_dir=data_dir_snapshot,
                        )
                        rss_cards.extend(res)
                    except Exception as exc:
                        errors.append(str(exc))

                t1 = threading.Thread(target=_run_gem, daemon=True)
                t2 = threading.Thread(target=_run_rss, daemon=True)
                t1.start()
                t2.start()
                t1.join(timeout=50)
                t2.join(timeout=50)
                raw_cards.extend(gem_cards)
                raw_cards.extend(rss_cards)
            elif radar_engine == "rss_llm":
                raw_cards.extend(
                    _call_rss_llm_radar_batch(
                        settings_snapshot, api_key_snapshot, rss_snapshot, days_snapshot, zh,
                        existing_titles, personal_ctx=personal_ctx_snapshot, count=3, seen_fps=known_fps,
                        raw_rss_text=rss_raw_snapshot, data_dir=data_dir_snapshot,
                    )
                )
            elif radar_engine == "grok_x_search":
                raw_cards.extend(
                    _call_grok_x_search_radar_batch(
                        settings_snapshot, xai_key_snapshot, handles_snapshot, days_snapshot, zh,
                        existing_titles, personal_ctx=personal_ctx_snapshot, count=3,
                    )
                )
            else:
                raw_cards.extend(
                    _call_gemini_grounded_radar_batch(
                        settings_snapshot, api_key_snapshot, handles_snapshot, days_snapshot, zh,
                        existing_titles, personal_ctx=personal_ctx_snapshot, count=3,
                        recent_authors=recent_authors,
                    )
                )

            if not raw_cards and errors:
                raise RuntimeError(errors[0])

            now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            prepared: List[Dict[str, Any]] = []
            for parsed in raw_cards:
                if not parsed or not str(parsed.get("body") or "").strip():
                    continue
                s_url = _safe_http_url(parsed.get("source_url", ""))
                prepared.append({
                    "topic": "Watchlist",
                    "model": parsed.get("model") or conf["model"],
                    "provider": parsed.get("provider") or radar_engine,
                    "title": parsed.get("title") or _short_topic_badge("Watchlist", zh),
                    "body": parsed["body"],
                    "prompt_label": parsed.get("prompt_label") or ("思考追问" if zh else "Reflection"),
                    "prompt": parsed.get("prompt") or "",
                    "author": parsed.get("author", ""),
                    "source_url": s_url,
                    "link_kind": str(parsed.get("link_kind") or ("exact" if _is_deep_permalink(s_url) else "search")),
                    "personalized": bool(personal_ctx_snapshot),
                    "created_at": now_ts,
                })

            added_count = _insert_radar_items(
                prepared, lang_key, mark_daily_date=today_iso, data_dir=data_dir_snapshot
            )
            with _CACHE_LOCK:
                _DAILY_PREFETCH_RETRY_AFTER = 0.0
                if errors:
                    _LAST_RADAR_ERROR = str(errors[0])
                    _LAST_RADAR_ERROR_AT = datetime.datetime.now().strftime("%H:%M")
                else:
                    _LAST_RADAR_ERROR = ""
                    _LAST_RADAR_ERROR_AT = ""
                if force:
                    _SESSION_OFFSET = 0
            notify(True, f"ok:{added_count}")
        except Exception as exc:
            with _CACHE_LOCK:
                _LAST_RADAR_ERROR = str(exc)
                _LAST_RADAR_ERROR_AT = datetime.datetime.now().strftime("%H:%M")
                _DAILY_PREFETCH_RETRY_AFTER = time.time() + 600.0
            notify(False, str(exc))
        finally:
            with _CACHE_LOCK:
                _IN_FLIGHT.discard(flight_key)

    threading.Thread(target=_worker, daemon=True).start()
    return True, "started"


def trigger_ai_card_async(
    topic: Optional[str],
    settings: Optional[Dict[str, Any]],
    zh: bool = True,
    on_done: Optional[Callable[[bool, str], None]] = None,
    force: bool = False,
) -> Tuple[bool, str]:
    global _SESSION_OFFSET
    norm = normalize_topic(topic)
    if norm == "Watchlist":
        return trigger_radar_daily_prefetch_async(settings, zh=zh, on_done=on_done, force=force)

    lang_key = "zh" if zh else "en"
    today_iso = datetime.date.today().isoformat()
    conf = resolve_llm_config(settings)

    if not conf["is_ready"]:
        if not bool((settings or {}).get("otd_ai_enabled", False)):
            return False, "ai_disabled"
        return False, "no_api_key"

    existing = _load_today_ai_cards(today_iso, norm, lang_key)
    if not force and existing:
        return False, "already_cached"

    flight_key = f"{today_iso}:{norm}:{lang_key}"
    with _CACHE_LOCK:
        if flight_key in _IN_FLIGHT:
            return False, "in_flight"
        _IN_FLIGHT.add(flight_key)

    settings_snapshot = dict(settings or {})
    api_key_snapshot = conf["api_key"]
    active_decks_snapshot = _extract_active_deck_names()
    data_dir_snapshot = _resolved_data_dir()
    existing_titles = [str(c.get("title", "") or "") for c in existing]
    notify = _build_notifier(on_done)

    def _worker() -> None:
        global _SESSION_OFFSET, _DAILY_PREFETCH_RETRY_AFTER, _LAST_RADAR_ERROR, _LAST_RADAR_ERROR_AT
        try:
            personal_ctx_snapshot = collect_personal_context(
                settings_snapshot,
                active_decks=active_decks_snapshot,
                data_dir=data_dir_snapshot,
            )
            sys_p, usr_p = _build_mind_card_prompt(
                norm, zh, existing_titles, personal_ctx=personal_ctx_snapshot
            )
            raw_reply = call_llm_text(settings_snapshot, api_key_snapshot, sys_p, usr_p, max_tokens=1200, temperature=0.78)
            parsed = _parse_json_card(raw_reply)
            if not parsed:
                raise RuntimeError("invalid_llm_json")
            card_obj = {
                "topic": norm if norm != "Random" else "AIAgency",
                "model": conf["model"],
                "provider": conf["provider_id"],
                "title": parsed["title"] or _short_topic_badge(norm, zh),
                "body": parsed["body"],
                "prompt_label": parsed["prompt_label"] or ("思考追问" if zh else "Reflection"),
                "prompt": parsed["prompt"],
                "author": "",
                "source_url": "",
                "personalized": bool(personal_ctx_snapshot),
                "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            with _CACHE_LOCK:
                cache = _read_cache()
                if cache.get("date") != today_iso:
                    cache = {"date": today_iso, "buckets": {}}
                buckets = cache.setdefault("buckets", {})
                key = f"{norm}:{lang_key}"
                cur_list = buckets.get(key)
                if not isinstance(cur_list, list):
                    cur_list = []
                cur_list.insert(0, card_obj)
                buckets[key] = cur_list[:8]
                _write_cache(cache)
                _SESSION_OFFSET = 0
            notify(True, "ok")
        except Exception as exc:
            notify(False, str(exc))
        finally:
            with _CACHE_LOCK:
                _IN_FLIGHT.discard(flight_key)

    threading.Thread(target=_worker, daemon=True).start()
    return True, "started"


# ── Editorial Study Atelier Mind Card Renderer ──────────────────────────────


_CONTINUATION_LEAD_CHARS = set("的地得和与或而但却了着过中里上下时后等、，,;；：:）)”\"」")


def _quotes_balanced(s: str) -> bool:
    if s.count("“") != s.count("”"):
        return False
    if s.count("「") != s.count("」"):
        return False
    if s.count("（") != s.count("）"):
        return False
    if s.count('"') % 2 != 0:
        return False
    return True


def _split_long_note(rem: str) -> List[str]:
    clean = re.sub(r"[ \t]+", " ", str(rem or "").strip())
    if not clean:
        return []
    if len(clean) < 62:
        return [clean]
    boundaries = [m.end() for m in re.finditer(r"(?:[。！？]|(?<=[a-zA-Z0-9])[.!?](?=\s+))(?=\s*\S)", clean)]
    best_pos = None
    best_dist = 10**9
    mid = len(clean) // 2
    for pos in boundaries:
        left = clean[:pos].strip()
        right = clean[pos:].strip()
        if len(left) >= 18 and len(right) >= 16 and _quotes_balanced(left) and right[0] not in _CONTINUATION_LEAD_CHARS:
            dist = abs(pos - mid)
            if dist < best_dist:
                best_dist = dist
                best_pos = pos
    if best_pos is None:
        return [clean]
    first = clean[:best_pos].strip()
    second = clean[best_pos:].strip()
    return [p for p in (first, second) if p]


def _split_card_body(body: str) -> Tuple[str, List[str]]:
    raw = str(body or "").strip()
    if not raw:
        return ("", [])
    if "\n" in raw:
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) >= 2:
            notes: List[str] = []
            for ln in lines[1:]:
                notes.extend(_split_long_note(ln))
            return (lines[0], notes[:3])
        raw = lines[0]

    text = re.sub(r"\s+", " ", raw).strip()

    # Pattern 1: Complete quoted sentence ending with terminal punctuation inside closing quote
    m_quote = re.match(r"^(.{8,72}?(?:[。！？]|(?<=[a-zA-Z0-9])[.!?])[”\"])\s*(.+)$", text)
    if m_quote:
        q_head = m_quote.group(1).strip()
        q_tail = m_quote.group(2).strip()
        if _quotes_balanced(q_head) and len(q_tail) >= 12 and q_tail[0] not in _CONTINUATION_LEAD_CHARS:
            return (q_head, _split_long_note(q_tail)[:2])

    # Pattern 2: First complete sentence (14..62 chars, balanced quotes) followed by distinct commentary (>= 16 chars)
    if len(text) >= 52:
        for m in re.finditer(r"(?:[。！？]|(?<=[a-zA-Z0-9])[.!?](?=\s+))(?=\s*\S)", text):
            pos = m.end()
            head = text[:pos].strip()
            tail = text[pos:].strip()
            if (
                14 <= len(head) <= 62
                and len(tail) >= 16
                and _quotes_balanced(head)
                and tail[0] not in _CONTINUATION_LEAD_CHARS
            ):
                return (head, _split_long_note(tail)[:2])

    return (text, [])


def render_mind_widget_html(
    topic: Optional[str],
    settings: Optional[Dict[str, Any]],
    zh: bool = True,
    palette_fn: Optional[Callable[[bool], Dict[str, str]]] = None,
    is_night: bool = False,
    display_index: Optional[int] = None,
) -> str:
    card = get_display_card(topic, settings, zh=zh, display_index=display_index)
    esc = lambda v: _html_mod.escape(str(v or ""), quote=True)

    pal = palette_fn(is_night) if callable(palette_fn) else {
        "surface": "#1c1f24" if is_night else "#fcfaf5",
        "grey_light": "rgba(255,255,255,0.10)" if is_night else "rgba(145,136,118,0.22)",
        "text": "#eceae4" if is_night else "#242623",
        "text_muted": "#9c9da6" if is_night else "#6f6d65",
        "blue": "#68b882" if is_night else "#4c865d",
    }

    selected_topic = normalize_topic(topic)
    lang_key = "zh" if zh else "en"
    pill_label = _short_topic_badge(selected_topic, zh)
    author_tag = str(card.get("author") or "").strip()
    if card["source"] == "ai":
        if author_tag:
            title_meta = f"{card['title']} ({author_tag} · {card['model']})"
        elif card.get("personalized"):
            title_meta = f"{card['title']} ({'结合个人笔记' if zh else 'Personal Context'} · {card['model']})"
        else:
            title_meta = f"{card['title']} (AI · {card['model']})"
    else:
        sub_dim = _short_topic_badge(card["topic"], zh)
        title_meta = f"{card['title']} ({sub_dim})" if selected_topic == "Random" else card["title"]

    try:
        cleanup_days = max(1, min(90, int((settings or {}).get("mind_radar_cleanup_days", 7) or 7)))
    except Exception:
        cleanup_days = 7

    next_topic = cycle_topic(selected_topic)
    next_badge = _short_topic_badge(next_topic, zh)
    if selected_topic == "Watchlist":
        if card.get("source") == "ai" and card.get("id"):
            mark_radar_card_seen(str(card["id"]))
        rem_unread = get_radar_unread_count(lang_key)
        if rem_unread > 0:
            pill_label = f"{pill_label} · {rem_unread}"
        if zh:
            topic_tip = f"剩余 {rem_unread} 条未看 · 每 {cleanup_days} 天自动清理已看卡片（未看持续保留） · 单/双击返回「别急着AI」"
        else:
            topic_tip = f"{rem_unread} unread left · Seen cards cleaned every {cleanup_days}d · Click/double-click for Age of AI"
        pill_extra_cls = " sp-mind-pill--radar"
    else:
        unread_total = get_radar_unread_count(lang_key)
        radar_hint = (
            f" · 关注雷达已有 {unread_total} 条预存未看"
            if (zh and unread_total > 0)
            else (f" · {unread_total} unread in Radar" if unread_total > 0 else "")
        )
        topic_tip = (
            f"单击切换主题（下一项：{next_badge}） · 快速双击直达关注雷达{radar_hint}"
            if zh
            else f"Click: next topic ({next_badge}) · Double-click: Thinker Radar{radar_hint}"
        )
        pill_extra_cls = " sp-mind-pill--has-radar" if unread_total > 0 else ""

    shuffle_txt = "↻ 换一条" if zh else "↻ Next"
    shuffle_tip = "切换到下一条思维卡片" if zh else "Show another Mind Studio card"
    ai_warn_cls = ""
    if selected_topic == "Watchlist":
        ai_btn_txt = "✨ 抓取筛选" if zh else "✨ Fetch"
        ai_btn_tip = (
            f"通过 {card['provider_label']} 抓取关注名单并智能降噪"
            if card["ai_ready"]
            else ("请先在「设置 → 主页」配置关注雷达可用数据源或密钥" if zh else "Configure Thinker Radar & LLM in Settings > Dashboard")
        )
        last_err, last_err_at = get_last_radar_error()
        if last_err:
            friendly = _format_friendly_radar_error(last_err, zh)
            err_note = f"上次异常({last_err_at}): {friendly}" if zh else f"Last issue ({last_err_at}): {friendly}"
            ai_btn_tip = f"{ai_btn_tip} · {err_note}"
            topic_tip = f"{topic_tip} · {err_note}"
            ai_warn_cls = " sp-mind-btn--warn"
    else:
        ai_btn_txt = "✨ AI 生成" if zh else "✨ AI Generate"
        ai_btn_tip = (
            f"调用 {card['provider_label']} 生成一条新思考卡片"
            if card["ai_ready"]
            else ("请先在「设置 → 主页」开启大模型联动" if zh else "Enable an AI provider in Settings > Home")
        )

    source_url = _safe_http_url(card.get("source_url", ""))
    source_link_html = ""
    if source_url:
        low_url = source_url.lower()
        already_search = ("google.com/search" in low_url) or ("x.com/search" in low_url)
        if not already_search and not _is_deep_permalink(source_url):
            source_url = _build_precision_search_url(author_tag, card.get("title", ""), "")
            is_search_link = True
        else:
            is_search_link = bool(card.get("link_kind") == "search" or already_search)
        is_x = ("x.com/" in low_url) or ("twitter.com/" in low_url)
        if is_search_link:
            link_lbl = "搜原文 ↗" if zh else "Find Post ↗"
            link_tip = "未获取到单帖直链，点击按关键词精准定位原文" if zh else "Direct permalink unavailable — click to locate the exact post"
        else:
            if author_tag and len(author_tag) <= 16:
                link_lbl = f"{esc(author_tag)} ↗"
            else:
                link_lbl = ("原帖 ↗" if is_x else "原文 ↗") if zh else ("Post ↗" if is_x else "Source ↗")
            link_tip = f"直达原文：{source_url}" if zh else f"Open exact post: {source_url}"
        source_link_html = (
            f'<button type="button" class="sp-mind-btn sp-mind-btn--link" '
            f'data-url="{esc(source_url)}" title="{esc(link_tip)}" '
            f'onclick="event.stopPropagation();pycmd(\'pycmd:synapsepro:mind_open_url:\'+encodeURIComponent(this.dataset.url))">'
            f'{link_lbl}</button>'
        )

    lead_text, note_paras = _split_card_body(card["body"])
    notes_html = ""
    if note_paras:
        p_items = "".join(f'<p class="sp-mind-note">{esc(p)}</p>' for p in note_paras)
        notes_html = f'<div class="sp-mind-notes">{p_items}</div>'

    prompt_html = ""
    if card.get("prompt"):
        p_lbl = card.get("prompt_label") or ("批判性追问" if zh else "Critical Prompt")
        prompt_html = (
            f'<details class="sp-mind-fold">'
            f'<summary class="sp-mind-fold-sum">'
            f'<span>{esc(p_lbl)}</span>'
            f'<span class="sp-mind-fold-hint">{"展开思考练习 ▾" if zh else "Drill ▾"}</span>'
            f'</summary>'
            f'<div class="sp-mind-cue">{esc(card["prompt"])}</div>'
            f'</details>'
        )

    bg_val = pal.get("surface", "#fcfaf5")
    bd_val = pal.get("grey_light", "rgba(145,136,118,0.22)")
    ink_val = pal.get("text", "#242623")
    muted_val = pal.get("text_muted", "#6f6d65")
    acc_val = pal.get("blue", "#4c865d")

    return f"""
    <style>
      .sp-mind-widget {{
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        width: 100%;
        height: 100%;
        min-width: 0;
        max-width: 100%;
        background: {bg_val};
        border: 1px solid {bd_val};
        border-radius: 18px;
        padding: 14px 18px 13px;
        color: {ink_val};
        text-align: left;
      }}
      .sp-mind-head {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 6px 10px;
        flex-wrap: wrap;
        margin-bottom: 10px;
      }}
      .sp-mind-title-row {{
        display: flex;
        align-items: center;
        gap: 7px;
        min-width: 0;
        flex: 1 1 auto;
      }}
      .sp-mind-pill {{
        display: inline-flex;
        align-items: center;
        gap: 3px;
        flex: 0 0 auto;
        font: inherit;
        font-size: 10.5px;
        font-weight: 700;
        line-height: 1.35;
        padding: 2px 8px;
        border-radius: 999px;
        background: rgba(97, 153, 113, 0.13);
        color: {acc_val};
        border: 1px solid rgba(97, 153, 113, 0.25);
        white-space: nowrap;
        cursor: pointer;
        transition: background-color 0.15s ease, border-color 0.15s ease, transform 0.12s ease;
      }}
      .sp-mind-pill:hover {{
        background: rgba(97, 153, 113, 0.22);
        border-color: {acc_val};
      }}
      .sp-mind-pill--radar {{
        background: rgba(97, 153, 113, 0.20);
        border-color: rgba(97, 153, 113, 0.45);
      }}
      .sp-mind-pill--has-radar {{
        position: relative;
      }}
      .sp-mind-pill--has-radar::after {{
        content: "";
        width: 6px;
        height: 6px;
        border-radius: 999px;
        background: {acc_val};
        margin-left: 1px;
        flex: 0 0 auto;
      }}
      .sp-mind-caret {{
        font-size: 9px;
        opacity: 0.78;
        margin-left: 1px;
      }}
      .sp-mind-title {{
        margin: 0;
        font-size: 13.5px;
        font-weight: 680;
        color: {ink_val};
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }}
      .sp-mind-actions {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        flex: 0 0 auto;
      }}
      .sp-mind-btn {{
        border: 1px solid rgba(140, 134, 120, 0.24);
        background: rgba(140, 134, 120, 0.08);
        color: {muted_val};
        font: inherit;
        font-size: 11px;
        font-weight: 620;
        padding: 2px 9px;
        border-radius: 999px;
        cursor: pointer;
        white-space: nowrap;
        transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
      }}
      .sp-mind-btn:hover {{
        border-color: {acc_val};
        color: {acc_val};
        background: rgba(97, 153, 113, 0.12);
      }}
      .sp-mind-btn--ai {{
        border-color: rgba(97, 153, 113, 0.28);
        color: {acc_val};
        background: rgba(97, 153, 113, 0.10);
      }}
      .sp-mind-btn--warn {{
        border-color: rgba(217, 130, 43, 0.58);
      }}
      .sp-mind-btn--link {{
        border-color: rgba(97, 153, 113, 0.24);
        color: {acc_val};
        background: transparent;
      }}
      .sp-mind-stage {{
        flex: 1 1 auto;
        display: flex;
        flex-direction: column;
        justify-content: center;
        gap: 7px;
        padding-bottom: 8px;
      }}
      .sp-mind-lead {{
        margin: 0;
        padding: 1px 0 1px 12px;
        border-left: 2.5px solid {acc_val};
        font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
        font-size: 14.2px;
        font-weight: 560;
        line-height: 1.56;
        letter-spacing: 0.014em;
        color: {ink_val};
      }}
      .sp-mind-notes {{
        display: flex;
        flex-direction: column;
        gap: 4px;
        padding-left: 14px;
      }}
      .sp-mind-note {{
        margin: 0;
        font-size: 12.6px;
        line-height: 1.66;
        letter-spacing: 0.008em;
        color: {muted_val};
      }}
      .sp-mind-fold {{
        margin-top: auto;
        border-top: 1px dashed rgba(140, 134, 120, 0.20);
        padding-top: 9px;
      }}
      .sp-mind-fold-sum {{
        list-style: none;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        cursor: pointer;
        font-size: 11.5px;
        font-weight: 660;
        color: {acc_val};
        user-select: none;
      }}
      .sp-mind-fold-sum::-webkit-details-marker {{ display: none; }}
      .sp-mind-fold-hint {{
        font-size: 11px;
        font-weight: 560;
        color: {muted_val};
      }}
      .sp-mind-cue {{
        margin-top: 6px;
        padding: 8px 11px;
        border-radius: 9px;
        background: rgba(97, 153, 113, 0.09);
        font-size: 12.4px;
        line-height: 1.60;
        color: {ink_val};
      }}
    </style>
    <div class="daily-widget sp-mind-widget">
      <div class="sp-mind-head">
        <div class="sp-mind-title-row">
          <button type="button" class="sp-mind-pill{pill_extra_cls}" title="{esc(topic_tip)}"
            onclick="event.stopPropagation();(function(cur){{if(window.__spMindPillT){{clearTimeout(window.__spMindPillT);window.__spMindPillT=null;pycmd('pycmd:synapsepro:mind_topic:'+(cur==='Watchlist'?'Random':'Watchlist'));return;}}window.__spMindPillT=setTimeout(function(){{window.__spMindPillT=null;pycmd('pycmd:synapsepro:mind_topic_next');}},230);}})('{selected_topic}')">{esc(pill_label)}<span class="sp-mind-caret">▾</span></button>
          <h5 class="sp-mind-title" title="{esc(title_meta)}">{esc(card['title'])}</h5>
        </div>
        <div class="sp-mind-actions">
          {source_link_html}
          <button type="button" class="sp-mind-btn" title="{esc(shuffle_tip)}"
            onclick="event.stopPropagation();pycmd('pycmd:synapsepro:mind_next')">{shuffle_txt}</button>
          <button type="button" class="sp-mind-btn sp-mind-btn--ai{ai_warn_cls}" title="{esc(ai_btn_tip)}"
            onclick="event.stopPropagation();pycmd('pycmd:synapsepro:mind_ai_gen')">{ai_btn_txt}</button>
        </div>
      </div>
      <div class="sp-mind-stage">
        <p class="sp-mind-lead">{esc(lead_text)}</p>
        {notes_html}
      </div>
      {prompt_html}
    </div>
    """
