# -*- coding: utf-8 -*-
"""Study Plan AI planner, context bridge, and schedule merge utilities.

Pure-Python module: no top-level Qt or heavy module imports so cold import
stays fast and unit tests can import without a running Anki UI.
"""

import copy
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple


def load_current_addon_settings() -> Dict[str, Any]:
    """Return live in-memory addon_settings if loaded, else read addon_settings.json."""
    pkg_name = __package__ or (__name__.rsplit(".", 1)[0] if "." in __name__ else "")
    if pkg_name:
        pkg_mod = sys.modules.get(pkg_name)
        live = getattr(pkg_mod, "addon_settings", None)
        if isinstance(live, dict) and live:
            return dict(live)
    fp = os.path.join(os.path.dirname(__file__), "addon_settings.json")
    try:
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def get_llm_status(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Inspect configured AI provider status without exposing raw API keys."""
    cfg = settings if isinstance(settings, dict) else load_current_addon_settings()
    try:
        from . import ai_mind_studio
        conf = ai_mind_studio.resolve_llm_config(cfg)
    except Exception:
        return {
            "is_ready": False,
            "provider_id": "openai",
            "label_zh": "未配置",
            "label_en": "Not configured",
            "model": "",
            "requires_key": True,
            "has_key": False,
        }
    return {
        "is_ready": bool(conf.get("is_ready")),
        "provider_id": str(conf.get("provider_id") or "openai"),
        "label_zh": str(conf.get("label_zh") or conf.get("provider_id") or "AI"),
        "label_en": str(conf.get("label_en") or conf.get("provider_id") or "AI"),
        "model": str(conf.get("model") or ""),
        "requires_key": bool(conf.get("requires_key", True)),
        "has_key": bool(conf.get("api_key")),
    }


def _parse_iso_date(raw: Optional[str], fallback: date) -> date:
    s = str(raw or "").strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return fallback


def _round_to_5(minutes: float, low: int = 15, high: int = 480) -> int:
    val = int(round(minutes / 5.0) * 5)
    return max(low, min(high, val))


def _fmt_duration_zh(minutes: int) -> str:
    hrs, mins = divmod(max(0, int(minutes)), 60)
    if hrs and mins:
        return f"{hrs}小时{mins}分钟"
    if hrs:
        return f"{hrs}小时"
    return f"{mins}分钟"


def _fmt_duration_en(minutes: int) -> str:
    hrs, mins = divmod(max(0, int(minutes)), 60)
    if hrs and mins:
        return f"{hrs}h {mins}m"
    if hrs:
        return f"{hrs}h"
    return f"{mins}m"


def extract_plan_context(
    current_full_plan: Optional[Dict[str, Any]],
    selected_date_iso: Optional[str] = None,
    deadlines: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Summarize existing study-plan subjects, daily budget, and deadlines."""
    today = date.today()
    sel_d = _parse_iso_date(selected_date_iso, today)
    sel_key = sel_d.strftime("%Y%m%d")

    plan = current_full_plan if isinstance(current_full_plan, dict) else {}
    subject_stats: Dict[str, Dict[str, Any]] = {}
    selected_items: List[Tuple[str, int]] = []
    day_totals_min: List[int] = []
    planned_days = 0

    for dk in sorted(plan.keys()):
        day_obj = plan.get(dk)
        if not isinstance(day_obj, dict) or not day_obj:
            continue
        day_sec = 0
        valid_day = False
        for subj, cfg in day_obj.items():
            name = str(subj or "").strip()
            if not name or not isinstance(cfg, dict):
                continue
            try:
                sec = int(cfg.get("target_seconds", 0) or 0)
            except Exception:
                sec = 0
            if sec <= 0:
                continue
            valid_day = True
            day_sec += sec
            mins = max(1, round(sec / 60.0))
            if dk == sel_key:
                selected_items.append((name, mins))
            key_l = name.lower()
            entry = subject_stats.get(key_l)
            if entry is None:
                subject_stats[key_l] = {
                    "name": name,
                    "count": 1,
                    "last_date": str(dk),
                    "last_min": mins,
                    "total_min": mins,
                }
            else:
                entry["count"] += 1
                entry["total_min"] += mins
                if str(dk) >= entry["last_date"]:
                    entry["name"] = name
                    entry["last_date"] = str(dk)
                    entry["last_min"] = mins
        if valid_day:
            planned_days += 1
            day_totals_min.append(max(1, round(day_sec / 60.0)))

    # Order subjects: selected date items first, then most frequent / recent
    sel_names_l = {n.lower() for n, _ in selected_items}
    ordered_subjects = sorted(
        subject_stats.values(),
        key=lambda item: (
            1 if item["name"].lower() in sel_names_l else 0,
            item["count"],
            item["last_date"],
        ),
        reverse=True,
    )

    if selected_items:
        daily_minutes = _round_to_5(sum(m for _, m in selected_items))
    elif day_totals_min:
        sorted_t = sorted(day_totals_min)
        median_min = sorted_t[len(sorted_t) // 2]
        daily_minutes = _round_to_5(median_min)
    else:
        daily_minutes = 60

    # Parse upcoming deadlines
    upcoming_dl: List[Dict[str, Any]] = []
    for raw_dl in (deadlines or []):
        if not isinstance(raw_dl, dict):
            continue
        dl_name = str(raw_dl.get("name") or "").strip()
        end_s = str(raw_dl.get("end_date") or "").strip()
        if not dl_name or not end_s:
            continue
        try:
            end_d = datetime.strptime(end_s, "%Y-%m-%d").date()
        except Exception:
            continue
        if end_d < today:
            continue
        days_left = (end_d - today).days
        upcoming_dl.append({
            "name": dl_name,
            "start_date": str(raw_dl.get("start_date") or ""),
            "end_date": end_s,
            "end_obj": end_d,
            "days_left": days_left,
        })
    upcoming_dl.sort(key=lambda d: d["end_obj"])

    start_date_str = sel_d.strftime("%Y-%m-%d")
    end_d_default = sel_d + timedelta(days=13)
    if upcoming_dl:
        nearest_end = upcoming_dl[0]["end_obj"]
        if sel_d <= nearest_end <= sel_d + timedelta(days=180):
            end_d_default = nearest_end
    end_date_str = end_d_default.strftime("%Y-%m-%d")

    if ordered_subjects:
        suggested_subjects_text = "、".join(
            f"{item['name']}（{item['last_min']}分钟）" for item in ordered_subjects[:8]
        )
        suggested_subjects_en = ", ".join(
            f"{item['name']} ({item['last_min']}m)" for item in ordered_subjects[:8]
        )
    elif upcoming_dl:
        suggested_subjects_text = "、".join(d["name"] for d in upcoming_dl[:4])
        suggested_subjects_en = ", ".join(d["name"] for d in upcoming_dl[:4])
    else:
        suggested_subjects_text = ""
        suggested_subjects_en = ""

    if selected_items:
        sel_zh = "、".join(f"{n}（{m}分钟）" for n, m in selected_items)
        sel_en = ", ".join(f"{n} ({m}m)" for n, m in selected_items)
        existing_summary_zh = f"当前所选日期 {start_date_str} 已安排：{sel_zh}；全计划共 {planned_days} 天、{len(ordered_subjects)} 个主题。"
        existing_summary_en = f"Selected date {start_date_str} currently has: {sel_en}; total {planned_days} planned day(s) across {len(ordered_subjects)} subject(s)."
    elif ordered_subjects:
        all_zh = "、".join(f"{s['name']}（约{s['last_min']}分钟）" for s in ordered_subjects[:8])
        all_en = ", ".join(f"{s['name']} (~{s['last_min']}m)" for s in ordered_subjects[:8])
        existing_summary_zh = f"已有 {planned_days} 天学习计划，涉及主题：{all_zh}。"
        existing_summary_en = f"Existing plan covers {planned_days} day(s) with subjects: {all_en}."
    else:
        existing_summary_zh = "暂未录入任何现有学习计划。"
        existing_summary_en = "No existing study plan entries yet."

    if upcoming_dl:
        deadlines_summary_zh = "；".join(
            f"{d['name']}（截止 {d['end_date']}，距今 {d['days_left']} 天）"
            for d in upcoming_dl[:5]
        )
        deadlines_summary_en = "; ".join(
            f"{d['name']} (due {d['end_date']}, in {d['days_left']} days)"
            for d in upcoming_dl[:5]
        )
    else:
        deadlines_summary_zh = "暂未设置即将到来的截止日期。"
        deadlines_summary_en = "No upcoming deadlines configured."

    return {
        "start_date": start_date_str,
        "end_date": end_date_str,
        "daily_minutes": daily_minutes,
        "suggested_subjects_text": suggested_subjects_text,
        "suggested_subjects_en": suggested_subjects_en,
        "existing_summary_zh": existing_summary_zh,
        "existing_summary_en": existing_summary_en,
        "deadlines_summary_zh": deadlines_summary_zh,
        "deadlines_summary_en": deadlines_summary_en,
        "subject_count": len(ordered_subjects),
        "planned_days": planned_days,
        "deadline_count": len(upcoming_dl),
        "upcoming_deadlines": [
            {k: v for k, v in d.items() if k != "end_obj"}
            for d in upcoming_dl
        ],
    }


def build_study_plan_prompts(req: Dict[str, Any], zh: bool = True) -> Dict[str, str]:
    """Build system, user, and copyable standalone prompts for LLM study planning."""
    start_date = str(req.get("start_date") or date.today().strftime("%Y-%m-%d")).strip()
    end_date = str(req.get("end_date") or (date.today() + timedelta(days=13)).strftime("%Y-%m-%d")).strip()
    subjects_text = str(req.get("subjects_text") or "").strip()
    daily_minutes = max(15, min(480, int(req.get("daily_minutes") or 60)))
    days_off = str(req.get("days_off") or "").strip()
    strategy = str(req.get("strategy") or "").strip()
    extra_notes = str(req.get("extra_notes") or "").strip()
    existing_summary = str(req.get("existing_summary") or "").strip()
    deadlines_summary = str(req.get("deadlines_summary") or "").strip()

    if zh:
        system_prompt = (
            "你是精通间隔重复与时间管理的学习规划助手。请严格输出合法的 JSON 对象，不要包含任何解释文字或 Markdown 围栏。\n"
            "JSON 结构规范：\n"
            "- 顶层是一个 JSON 对象。\n"
            "- 每个 key 是 8 位日期字符串，格式为 \"YYYYMMDD\"（例如 \"20261217\"）。\n"
            "- 每天对应的值是一个对象，key 为科目或学习主题名称，值为 {\"target_seconds\": 正整数秒数}。\n"
            "- target_seconds 表示当天的计划学习时长（秒），例如 40 分钟填 2400，1 小时填 3600。\n"
            "- 不要输出日期为 0 秒的空条目，每日总时长应围绕用户预算合理分配。"
        )
        lines = [
            f"- 排期起止日期：{start_date} 至 {end_date}",
            f"- 每日可用学习总时长：约 {daily_minutes} 分钟（即 {daily_minutes * 60} 秒）",
            f"- 计划科目 / 主题：{subjects_text or '请根据现有上下文或常见核心科目合理拆分'}",
            f"- 排期策略：{strategy or '均衡推进（兼顾新学与复习）'}",
            f"- 休息日 / 不排课日期：{days_off or '无固定休息日'}",
        ]
        if existing_summary:
            lines.append(f"- 现有计划上下文：{existing_summary}")
        if deadlines_summary:
            lines.append(f"- 已设截止日期：{deadlines_summary}")
        if extra_notes:
            lines.append(f"- 补充要求：{extra_notes}")
        lines.append("")
        lines.append('示例格式：\n{\n  "20261217": { "逻辑学": { "target_seconds": 2400 }, "统计学": { "target_seconds": 1800 } }\n}')
        user_prompt = "请根据以下学习计划参数生成多日排期 JSON：\n" + "\n".join(lines)
        copyable = (
            system_prompt
            + "\n\n---\n"
            + user_prompt
            + "\n\n请仅返回纯 JSON 对象。"
        )
    else:
        system_prompt = (
            "You are an expert study-schedule planner for an Anki student. "
            "Output ONLY a valid JSON object with no commentary or markdown fences.\n"
            "JSON schema:\n"
            "- Root is a JSON object.\n"
            "- Keys are \"YYYYMMDD\" date strings (e.g. \"20261217\").\n"
            "- Each date maps to an object of subject -> {\"target_seconds\": positive integer seconds}.\n"
            "- target_seconds is study duration in seconds (e.g. 40 min = 2400, 1 hr = 3600).\n"
            "- Omit rest days rather than emitting 0-second items, and keep daily totals near the budget."
        )
        lines = [
            f"- Date Range: {start_date} to {end_date}",
            f"- Daily Study Budget: ~{daily_minutes} minutes ({daily_minutes * 60} seconds)",
            f"- Subjects / Topics: {subjects_text or 'Infer sensible core subjects from context'}",
            f"- Strategy: {strategy or 'Balanced steady pacing'}",
            f"- Days Off: {days_off or 'None'}",
        ]
        if existing_summary:
            lines.append(f"- Existing Schedule Context: {existing_summary}")
        if deadlines_summary:
            lines.append(f"- Upcoming Deadlines: {deadlines_summary}")
        if extra_notes:
            lines.append(f"- Extra Preferences: {extra_notes}")
        lines.append("")
        lines.append('Example:\n{\n  "20261217": { "Logic": { "target_seconds": 2400 }, "Statistics": { "target_seconds": 1800 } }\n}')
        user_prompt = "Generate a multi-day study schedule JSON for these requirements:\n" + "\n".join(lines)
        copyable = system_prompt + "\n\n---\n" + user_prompt + "\n\nReturn ONLY the JSON object."

    return {
        "system": system_prompt,
        "user": user_prompt,
        "copyable": copyable,
    }


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse a JSON object from raw LLM output, tolerating fenced blocks and surrounding text."""
    text = str(raw_text or "").strip()
    if not text:
        raise ValueError("Empty input")

    # 1. Try fenced markdown code blocks first
    fences = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.I)
    for block in fences:
        cand = block.strip()
        if cand.startswith("{"):
            try:
                obj = json.loads(cand)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass

    # 2. Try direct JSON parse
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    # 3. Scan for the first balanced {...} substring respecting JSON strings
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escaped = False
        for idx in range(start, len(text)):
            ch = text[idx]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        snippet = text[start : idx + 1]
                        try:
                            obj = json.loads(snippet)
                            if isinstance(obj, dict):
                                return obj
                        except Exception:
                            break
        start = text.find("{", start + 1)

    raise ValueError("Could not locate a valid JSON object {...} in text.")


def sanitize_study_plan(parsed_data: Any) -> Tuple[Dict[str, Dict[str, Dict[str, int]]], List[str]]:
    """Validate and normalize an imported study plan dictionary."""
    if not isinstance(parsed_data, dict):
        raise ValueError(f"Root must be a JSON object, got {type(parsed_data).__name__}.")

    plan: Dict[str, Dict[str, Dict[str, int]]] = {}
    dropped: List[str] = []

    for raw_date, day_value in parsed_data.items():
        if len(plan) >= 366:
            dropped.append(f'"{raw_date}" (exceeds 366-day cap)')
            continue
        date_key = str(raw_date).strip().replace("-", "").replace("/", "")
        if not (len(date_key) == 8 and date_key.isdigit()):
            dropped.append(f'"{raw_date}" (not a YYYYMMDD date)')
            continue
        try:
            datetime.strptime(date_key, "%Y%m%d")
        except ValueError:
            dropped.append(f'"{raw_date}" (invalid calendar date)')
            continue
        if not isinstance(day_value, dict):
            dropped.append(f'"{raw_date}" (day value must be an object)')
            continue

        day_plan: Dict[str, Dict[str, int]] = {}
        for subject, cfg in day_value.items():
            subject_name = str(subject or "").strip()[:120]
            if not subject_name:
                dropped.append(f'"{raw_date}" (empty subject)')
                continue
            if isinstance(cfg, (int, float)) and not isinstance(cfg, bool):
                cfg_dict: Dict[str, Any] = {"target_seconds": cfg}
            elif isinstance(cfg, dict):
                cfg_dict = dict(cfg)
            else:
                dropped.append(f'"{raw_date}" -> "{subject_name}" (must be object or number)')
                continue

            target = cfg_dict.get("target_seconds")
            if target is None and "target_minutes" in cfg_dict:
                raw_min = cfg_dict.get("target_minutes")
                try:
                    target = float(raw_min) * 60.0
                except Exception:
                    target = None
            elif target is None and "minutes" in cfg_dict:
                try:
                    target = float(cfg_dict.get("minutes")) * 60.0
                except Exception:
                    target = None

            if isinstance(target, str):
                try:
                    target = float(target.strip())
                except ValueError:
                    target = None

            if (
                isinstance(target, bool)
                or not isinstance(target, (int, float))
                or target < 60
                or target > 86400
            ):
                dropped.append(f'"{raw_date}" -> "{subject_name}" (target_seconds must be 60..86400)')
                continue

            existing_key = next((k for k in day_plan if k.lower() == subject_name.lower()), subject_name)
            day_plan[existing_key] = {"target_seconds": int(round(target))}

        if day_plan:
            plan[date_key] = day_plan

    return plan, dropped


def merge_study_plans(
    existing_plan: Optional[Dict[str, Any]],
    imported_plan: Dict[str, Dict[str, Dict[str, int]]],
    mode: str = "merge",
) -> Tuple[Dict[str, Dict[str, Dict[str, int]]], Dict[str, int]]:
    """Apply imported_plan over existing_plan via 'merge' (default) or 'replace'."""
    imp = copy.deepcopy(imported_plan or {})
    items_in_import = 0
    sec_in_import = 0
    for day_obj in imp.values():
        if isinstance(day_obj, dict):
            for cfg in day_obj.values():
                if isinstance(cfg, dict):
                    items_in_import += 1
                    sec_in_import += int(cfg.get("target_seconds", 0) or 0)

    if mode == "replace" or not isinstance(existing_plan, dict):
        stats = {
            "days_in_import": len(imp),
            "days_added": len(imp),
            "days_updated": 0,
            "items_in_import": items_in_import,
            "total_minutes_in_import": round(sec_in_import / 60.0),
            "resulting_total_days": len(imp),
        }
        return imp, stats

    merged: Dict[str, Dict[str, Dict[str, int]]] = copy.deepcopy(existing_plan)
    days_added = 0
    days_updated = 0
    for dk, day_obj in imp.items():
        if dk not in merged or not isinstance(merged.get(dk), dict):
            merged[dk] = copy.deepcopy(day_obj)
            days_added += 1
        else:
            days_updated += 1
            for subj, cfg in day_obj.items():
                match_k = next((k for k in merged[dk] if k.lower() == subj.lower()), subj)
                merged[dk][match_k] = copy.deepcopy(cfg)

    stats = {
        "days_in_import": len(imp),
        "days_added": days_added,
        "days_updated": days_updated,
        "items_in_import": items_in_import,
        "total_minutes_in_import": round(sec_in_import / 60.0),
        "resulting_total_days": len(merged),
    }
    return merged, stats


def format_plan_preview(plan: Optional[Dict[str, Any]], zh: bool = True, max_days: int = 14) -> str:
    """Render a compact, readable multi-day preview of a study plan."""
    if not isinstance(plan, dict) or not plan:
        return "暂无可预览的排期内容。" if zh else "No schedule entries to preview."

    keys = sorted(plan.keys())
    total_tasks = 0
    total_sec = 0
    lines: List[str] = []

    for idx, dk in enumerate(keys):
        day_obj = plan.get(dk)
        if not isinstance(day_obj, dict) or not day_obj:
            continue
        pretty_date = f"{dk[:4]}-{dk[4:6]}-{dk[6:8]}" if len(dk) == 8 and dk.isdigit() else dk
        parts: List[str] = []
        day_sec = 0
        for subj, cfg in day_obj.items():
            sec = int((cfg or {}).get("target_seconds", 0) or 0)
            if sec <= 0:
                continue
            mins = max(1, round(sec / 60.0))
            day_sec += sec
            total_sec += sec
            total_tasks += 1
            parts.append(f"{subj} ({_fmt_duration_zh(mins) if zh else _fmt_duration_en(mins)})")
        if idx < max_days and parts:
            day_m = max(1, round(day_sec / 60.0))
            sep = "、" if zh else ", "
            total_tag = _fmt_duration_zh(day_m) if zh else _fmt_duration_en(day_m)
            lines.append(f"• {pretty_date} [{total_tag}]：{sep.join(parts)}" if zh else f"• {pretty_date} [{total_tag}]: {sep.join(parts)}")

    total_hours = total_sec / 3600.0
    if zh:
        header = f"共 {len(keys)} 天 · {total_tasks} 项任务 · 合计 {total_hours:.1f} 小时"
        if len(keys) > max_days:
            lines.append(f"…… 其余 {len(keys) - max_days} 天已省略，完整内容可切换上方「提示词与 JSON」标签查看")
    else:
        header = f"{len(keys)} day(s) · {total_tasks} task(s) · {total_hours:.1f} hrs total"
        if len(keys) > max_days:
            lines.append(f"... {len(keys) - max_days} more day(s) omitted")

    return header + "\n\n" + "\n".join(lines)


def generate_study_plan_via_llm(
    req: Dict[str, Any],
    zh: bool = True,
    settings: Optional[Dict[str, Any]] = None,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Call configured built-in LLM to generate and validate a multi-day study plan."""
    cfg = settings if isinstance(settings, dict) else load_current_addon_settings()
    from . import ai_mind_studio

    conf = ai_mind_studio.resolve_llm_config(cfg, api_key=api_key)
    if not conf.get("is_ready"):
        msg = (
            "未启用或未配置内置大模型，请先在「设置 → 主页 → AI 思维与卡片」开启并保存 API Key。"
            if zh
            else "Built-in LLM is not enabled or configured. Please configure it in Settings > Home."
        )
        raise RuntimeError(msg)

    prompts = build_study_plan_prompts(req, zh=zh)
    raw = ai_mind_studio.call_llm_text(
        cfg,
        api_key,
        prompts["system"],
        prompts["user"],
        max_tokens=2600,
        temperature=0.35,
        timeout=75,
    )
    parsed = extract_json_object(raw)
    plan, dropped = sanitize_study_plan(parsed)
    if not plan:
        err = (
            "模型返回了结果，但未能解析出有效的每日学习时长条目，请检查要求或切换至 JSON 标签查看原文。"
            if zh
            else "The model replied, but no valid daily schedule items were found."
        )
        raise RuntimeError(err)

    provider_label = conf["label_zh"] if zh else conf["label_en"]
    return {
        "raw_text": raw,
        "plan": plan,
        "dropped": dropped,
        "provider_label": provider_label,
        "model": str(conf.get("model") or ""),
    }
