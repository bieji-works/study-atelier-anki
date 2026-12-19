# -*- coding: utf-8 -*-
"""
Study Atelier × Math Academy Gamification Engine (Ch. 22 Principles)
====================================================================

Implements practical, anti-gaming learning motivation modeled after
*The Math Academy Way* (Chapter 22):
1. 1 XP ≈ 1 minute of focused, valid study (45s/card idle cap).
2. Carrot & Stick quality multipliers based on accuracy & focus discipline.
3. Anti-gaming protection: rapid-tap answers below minimum think threshold earn
   0 time XP and deduct penalty XP beyond a small daily grace allowance.
4. Separation of daily/weekly XP effort from Mastery / New-vs-Review progress.
"""

from __future__ import annotations

import copy
from datetime import date, datetime, timedelta
import html as _html_mod
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple


DEFAULT_DAILY_XP_GOAL = 30
DEFAULT_WEEKLY_DAYS_GOAL = 6
DEFAULT_MIN_THINK_MS = 1200
MAX_CARD_FOCUS_MS = 45000
DAILY_RUSHED_GRACE = 5
RUSHED_PENALTY_STEP = 3

_CACHE_LOCK = threading.Lock()
_SUMMARY_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}


def invalidate_ma_cache() -> None:
    with _CACHE_LOCK:
        _SUMMARY_CACHE.clear()


def normalize_ma_config(settings: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = settings or {}
    try:
        daily_goal = max(10, min(240, int(cfg.get("gami_daily_xp_goal", DEFAULT_DAILY_XP_GOAL) or DEFAULT_DAILY_XP_GOAL)))
    except Exception:
        daily_goal = DEFAULT_DAILY_XP_GOAL
    try:
        weekly_days = max(3, min(7, int(cfg.get("gami_weekly_days_goal", DEFAULT_WEEKLY_DAYS_GOAL) or DEFAULT_WEEKLY_DAYS_GOAL)))
    except Exception:
        weekly_days = DEFAULT_WEEKLY_DAYS_GOAL
    try:
        min_think_ms = max(400, min(5000, int(cfg.get("gami_min_think_ms", DEFAULT_MIN_THINK_MS) or DEFAULT_MIN_THINK_MS)))
    except Exception:
        min_think_ms = DEFAULT_MIN_THINK_MS

    return {
        "enabled": bool(cfg.get("gami_ma_enabled", True)),
        "daily_xp_goal": daily_goal,
        "weekly_days_goal": weekly_days,
        "weekly_xp_goal": daily_goal * weekly_days,
        "quality_multiplier_enabled": bool(cfg.get("gami_quality_multiplier_enabled", True)),
        "anti_gaming_enabled": bool(cfg.get("gami_anti_gaming_enabled", True)),
        "min_think_ms": min_think_ms,
        "max_card_ms": MAX_CARD_FOCUS_MS,
    }


def score_review_rows(
    rows: Iterable[Tuple[Any, ...]],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Score `(ease, time_ms, rev_type)` review tuples under Ch. 22 rules."""
    norm = cfg if (isinstance(cfg, dict) and "min_think_ms" in cfg) else normalize_ma_config(cfg)
    anti_gaming = bool(norm["anti_gaming_enabled"])
    quality_enabled = bool(norm["quality_multiplier_enabled"])
    min_think_ms = int(norm["min_think_ms"])
    max_card_ms = int(norm["max_card_ms"])

    valid_focus_ms = 0
    valid_reviews = 0
    passed_reviews = 0
    rushed_count = 0
    cur_rushed_run = 0
    max_rushed_run = 0
    new_learn_count = 0
    review_count = 0

    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) < 2:
            continue
        try:
            ease = int(row[0] or 0)
            time_ms = int(row[1] or 0)
            rev_type = int(row[2]) if len(row) > 2 and row[2] is not None else 1
        except Exception:
            continue
        if ease <= 0:
            continue

        if rev_type == 0:
            new_learn_count += 1
        elif rev_type in (1, 2):
            review_count += 1

        if anti_gaming and 0 <= time_ms < min_think_ms:
            rushed_count += 1
            cur_rushed_run += 1
            if cur_rushed_run > max_rushed_run:
                max_rushed_run = cur_rushed_run
            continue

        cur_rushed_run = 0
        eff_ms = max(0, min(max_card_ms, time_ms))
        valid_focus_ms += eff_ms
        valid_reviews += 1
        if ease >= 2:
            passed_reviews += 1

    total_reviews = valid_reviews + rushed_count
    retention_pct = (float(passed_reviews) / valid_reviews * 100.0) if valid_reviews > 0 else 0.0
    valid_minutes = valid_focus_ms / 60000.0
    base_xp = valid_minutes

    if quality_enabled and valid_reviews >= 10:
        if retention_pct >= 92.0 and rushed_count <= 2:
            multiplier = 1.20
            tier = "perfect"
        elif retention_pct >= 85.0:
            multiplier = 1.00
            tier = "full"
        elif retention_pct >= 75.0:
            multiplier = 0.85
            tier = "good"
        elif retention_pct >= 60.0:
            multiplier = 0.60
            tier = "weak"
        else:
            multiplier = 0.25
            tier = "poor"
    else:
        multiplier = 1.00
        tier = "warmup"

    penalty_xp = 0.0
    if anti_gaming and rushed_count > DAILY_RUSHED_GRACE:
        penalty_xp = float((rushed_count - DAILY_RUSHED_GRACE + RUSHED_PENALTY_STEP - 1) // RUSHED_PENALTY_STEP)

    final_xp = round(max(0.0, base_xp * multiplier - penalty_xp), 1)
    return {
        "base_xp": round(base_xp, 1),
        "multiplier": multiplier,
        "tier": tier,
        "penalty_xp": round(penalty_xp, 1),
        "final_xp": final_xp,
        "valid_minutes": round(valid_minutes, 1),
        "valid_reviews": valid_reviews,
        "total_reviews": total_reviews,
        "rushed_count": rushed_count,
        "max_rushed_run": max_rushed_run,
        "retention_pct": round(retention_pct, 1),
        "new_learn_count": new_learn_count,
        "review_count": review_count,
    }


def _day_start_epoch_ms(day: date, rollover_hour: int) -> int:
    dt = datetime.combine(day, datetime.min.time()) + timedelta(hours=int(rollover_hour))
    return int(dt.timestamp() * 1000)


def compute_dashboard_xp_summary(
    col: Any,
    settings: Optional[Dict[str, Any]],
    rollover_hour: int = 4,
    today_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Compute Today + Weekly + Last-Week Math Academy XP from Anki revlog."""
    norm = normalize_ma_config(settings)
    rh = max(0, min(23, int(rollover_hour or 0)))
    if today_date is None:
        today_date = (datetime.now() - timedelta(hours=rh)).date()

    today_start_ms = _day_start_epoch_ms(today_date, rh)
    cache_key = (
        id(col) if col is not None else 0,
        today_start_ms,
        norm["daily_xp_goal"],
        norm["weekly_days_goal"],
        norm["quality_multiplier_enabled"],
        norm["anti_gaming_enabled"],
        norm["min_think_ms"],
    )
    now_mono = time.monotonic()
    with _CACHE_LOCK:
        hit = _SUMMARY_CACHE.get(cache_key)
        if hit is not None and (now_mono - hit[0]) < 10.0:
            return copy.deepcopy(hit[1])

    window_start_day = today_date - timedelta(days=13)
    window_start_ms = _day_start_epoch_ms(window_start_day, rh)
    day_bounds: List[Tuple[int, int]] = []
    for offset in range(13, -1, -1):
        d = today_date - timedelta(days=offset)
        day_bounds.append((_day_start_epoch_ms(d, rh), _day_start_epoch_ms(d + timedelta(days=1), rh)))

    buckets: List[List[Tuple[int, int, int]]] = [[] for _ in range(14)]
    if col is not None and getattr(col, "db", None) is not None:
        try:
            rows = col.db.all(
                "SELECT id, ease, time, type FROM revlog WHERE ease > 0 AND id >= ?",
                window_start_ms,
            )
            for r in rows or ():
                if not isinstance(r, (tuple, list)) or len(r) < 3:
                    continue
                rid = int(r[0] or 0)
                ease = int(r[1] or 0)
                tms = int(r[2] or 0)
                rtype = int(r[3]) if len(r) > 3 and r[3] is not None else 1
                for idx, (lo, hi) in enumerate(day_bounds):
                    if lo <= rid < hi:
                        buckets[idx].append((ease, tms, rtype))
                        break
        except Exception:
            pass

    prev_week_xp = 0.0
    this_week_xp = 0.0
    today_score = score_review_rows([], norm)

    for idx, day_rows in enumerate(buckets):
        day_sc = score_review_rows(day_rows, norm)
        if idx < 7:
            prev_week_xp += day_sc["final_xp"]
        else:
            this_week_xp += day_sc["final_xp"]
        if idx == 13:
            today_score = day_sc

    this_week_xp = round(this_week_xp, 1)
    prev_week_xp = round(prev_week_xp, 1)
    daily_goal = int(norm["daily_xp_goal"])
    weekly_goal = int(norm["weekly_xp_goal"])
    today_xp = float(today_score["final_xp"])
    daily_pct = round(max(0.0, min(100.0, (today_xp / max(1, daily_goal)) * 100.0)), 1)
    weekly_pct = round(max(0.0, min(100.0, (this_week_xp / max(1, weekly_goal)) * 100.0)), 1)

    if prev_week_xp > 0.5:
        week_delta_pct = int(round(((this_week_xp - prev_week_xp) / prev_week_xp) * 100.0))
    else:
        week_delta_pct = 0

    total_typed = int(today_score["new_learn_count"]) + int(today_score["review_count"])
    new_ratio_pct = int(round((today_score["new_learn_count"] / total_typed) * 100.0)) if total_typed > 0 else 0

    summary = {
        **today_score,
        "daily_goal": daily_goal,
        "weekly_xp": this_week_xp,
        "prev_weekly_xp": prev_week_xp,
        "weekly_goal": weekly_goal,
        "weekly_days_goal": int(norm["weekly_days_goal"]),
        "daily_pct": daily_pct,
        "weekly_pct": weekly_pct,
        "week_delta_pct": week_delta_pct,
        "new_ratio_pct": new_ratio_pct,
        "min_think_ms": int(norm["min_think_ms"]),
        "anti_gaming_enabled": bool(norm["anti_gaming_enabled"]),
        "quality_multiplier_enabled": bool(norm["quality_multiplier_enabled"]),
    }

    with _CACHE_LOCK:
        if len(_SUMMARY_CACHE) > 24:
            _SUMMARY_CACHE.clear()
        _SUMMARY_CACHE[cache_key] = (now_mono, copy.deepcopy(summary))
    return summary


_TIER_LABELS_ZH = {
    "perfect": "卓越质量 +20%",
    "full": "高质量 100%",
    "good": "稳健质量 ×0.85",
    "weak": "质量偏低 ×0.60",
    "poor": "低质警示 ×0.25",
    "warmup": "热身 / 标准倍率 ×1.0",
}

_TIER_LABELS_EN = {
    "perfect": "Excellent +20% XP",
    "full": "Full Quality ×1.00",
    "good": "Solid ×0.85",
    "weak": "Low Quality ×0.60",
    "poor": "Poor Quality ×0.25",
    "warmup": "Warm-up / Standard ×1.00",
}


def _fmt_xp(v: float) -> str:
    if abs(v - round(v)) < 0.05:
        return str(int(round(v)))
    return f"{v:.1f}"


def format_ribbon_xp_presentation(
    summary: Dict[str, Any],
    zh: bool,
    rank_inline: str,
    level: int,
    total_xp: int,
    needed_xp: Any,
) -> Dict[str, str]:
    """Build compact left-slot ribbon text + rich Math Academy hover tooltip."""
    today_xp = float(summary.get("final_xp") or 0.0)
    daily_goal = int(summary.get("daily_goal") or DEFAULT_DAILY_XP_GOAL)
    weekly_xp = float(summary.get("weekly_xp") or 0.0)
    weekly_goal = int(summary.get("weekly_goal") or daily_goal * DEFAULT_WEEKLY_DAYS_GOAL)
    tier = str(summary.get("tier") or "warmup")
    mult = float(summary.get("multiplier") or 1.0)
    penalty = float(summary.get("penalty_xp") or 0.0)
    valid_min = float(summary.get("valid_minutes") or 0.0)
    rushed = int(summary.get("rushed_count") or 0)
    ret_pct = float(summary.get("retention_pct") or 0.0)
    valid_rev = int(summary.get("valid_reviews") or 0)
    new_cnt = int(summary.get("new_learn_count") or 0)
    rev_cnt = int(summary.get("review_count") or 0)
    new_ratio = int(summary.get("new_ratio_pct") or 0)
    delta = int(summary.get("week_delta_pct") or 0)

    xp_cap = f"{_fmt_xp(today_xp)} / {daily_goal} XP"

    badge = ""
    if penalty > 0:
        badge = f"-{_fmt_xp(penalty)} XP"
    elif tier == "perfect":
        badge = "1.2×"
    elif tier in ("weak", "poor"):
        badge = f"{mult:.2g}×"

    tier_txt = (_TIER_LABELS_ZH if zh else _TIER_LABELS_EN).get(tier, tier)
    delta_txt = (f"+{delta}%" if delta >= 0 else f"{delta}%") if float(summary.get("prev_weekly_xp") or 0.0) > 0.5 else ("首周基准" if zh else "Baseline")
    needed_txt = "MAX" if needed_xp == float("inf") else str(needed_xp)

    if zh:
        lines = [
            f"今日专注：{xp_cap}（1 XP ≈ 1 分钟有效思考）",
            f"有效专注：{valid_min:.1f} 分钟 · {valid_rev} 次有效作答 · 通过率 {ret_pct:.0f}%",
            f"质量档位：{tier_txt}",
            f"本周进度：{_fmt_xp(weekly_xp)} / {weekly_goal} XP（{summary.get('weekly_pct', 0):.0f}% · 较上周 {delta_txt}）",
            f"新学 vs 复习：新学 {new_cnt} 张 / 复习 {rev_cnt} 张（新知占比 {new_ratio}%）",
        ]
        if penalty > 0:
            lines.append(f"防刷警告：检测到 {rushed} 次过快点击，已扣除 {_fmt_xp(penalty)} XP")
        elif rushed > 0:
            lines.append(f"质检提示：{rushed} 次过快点击未计入时间（容忍上限 {DAILY_RUSHED_GRACE} 次/天）")
        lines.append(f"长期档案：Lv.{level} {rank_inline} · 累计升级进度 {total_xp} / {needed_txt} XP")
        title = f"今日专注"
        bar_title = f"今日 {summary.get('daily_pct', 0):.0f}% · 本周 {_fmt_xp(weekly_xp)}/{weekly_goal} XP"
    else:
        lines = [
            f"Today Focus: {xp_cap} (1 XP ≈ 1 focused min)",
            f"Focused Study: {valid_min:.1f} min · {valid_rev} valid reviews · {ret_pct:.0f}% pass rate",
            f"Quality Tier: {tier_txt}",
            f"Weekly Quota: {_fmt_xp(weekly_xp)} / {weekly_goal} XP ({summary.get('weekly_pct', 0):.0f}% · {delta_txt} vs last wk)",
            f"New vs Review: {new_cnt} new / {rev_cnt} review ({new_ratio}% new focus)",
        ]
        if penalty > 0:
            lines.append(f"Anti-Gaming: {rushed} rushed taps flagged (-{_fmt_xp(penalty)} XP)")
        elif rushed > 0:
            lines.append(f"Quality Guard: {rushed} fast taps excluded from XP (grace {DAILY_RUSHED_GRACE}/day)")
        lines.append(f"Career Rank: Lv.{level} {rank_inline} · {total_xp} / {needed_txt} XP")
        title = "Focus XP"
        bar_title = f"Today {summary.get('daily_pct', 0):.0f}% · Week {_fmt_xp(weekly_xp)}/{weekly_goal} XP"

    is_warn = (penalty > 0 or tier in ("weak", "poor"))
    badge_html = ""
    if badge:
        warn_style = "background:rgba(217,130,43,0.14);color:#c76a14;" if is_warn else "background:rgba(97,153,113,0.16);color:#3b7a52;"
        badge_html = (
            f'<span class="sp-rib-ma-pill" style="font-size:10px;font-weight:700;padding:1px 6px;'
            f'border-radius:999px;margin-left:5px;white-space:nowrap;{warn_style}">'
            f'{_html_mod.escape(badge)}</span>'
        )

    daily_pct_val = max(0.0, min(100.0, float(summary.get("daily_pct") or 0.0)))
    weekly_pct_val = max(0.0, min(100.0, float(summary.get("weekly_pct") or 0.0)))
    weekly_pct_raw = float(summary.get("weekly_pct") or 0.0)
    tier_cls = "sp-ma-pop-tier is-warn" if is_warn else "sp-ma-pop-tier"
    if zh:
        kicker_txt = "今日专注 · 1 XP ≈ 1 分钟有效思考"
        focus_lbl = "有效专注"
        focus_val = f"{valid_min:.1f} 分钟 · {valid_rev} 次有效作答 · 通过率 {ret_pct:.0f}%"
        week_lbl = "本周配额"
        week_val = f"{_fmt_xp(weekly_xp)} / {weekly_goal} XP ({weekly_pct_raw:.0f}% · 较上周 {delta_txt})"
        split_lbl = "新学 / 复习"
        split_val = f"新学 {new_cnt} 张 · 复习 {rev_cnt} 张（新知 {new_ratio}%）"
        foot_txt = f"长期档案 · Lv.{level} {rank_inline} · {total_xp} / {needed_txt} XP"
        if penalty > 0:
            guard_txt = f"防刷提醒：检测到 {rushed} 次过快点击，已扣除 {_fmt_xp(penalty)} XP"
        elif rushed > 0:
            guard_txt = f"质检提示：{rushed} 次过快点击未计入时间（容忍 {DAILY_RUSHED_GRACE} 次/天）"
        else:
            guard_txt = ""
    else:
        kicker_txt = "Focus XP · 1 XP ≈ 1 focused min"
        focus_lbl = "Focused"
        focus_val = f"{valid_min:.1f} min · {valid_rev} valid · {ret_pct:.0f}% pass"
        week_lbl = "Weekly"
        week_val = f"{_fmt_xp(weekly_xp)} / {weekly_goal} XP ({weekly_pct_raw:.0f}% · {delta_txt})"
        split_lbl = "Mix"
        split_val = f"{new_cnt} new · {rev_cnt} review ({new_ratio}% new)"
        foot_txt = f"Career · Lv.{level} {rank_inline} · {total_xp} / {needed_txt} XP"
        if penalty > 0:
            guard_txt = f"Anti-Gaming: {rushed} rushed taps flagged (-{_fmt_xp(penalty)} XP)"
        elif rushed > 0:
            guard_txt = f"Quality Guard: {rushed} fast taps excluded (grace {DAILY_RUSHED_GRACE}/day)"
        else:
            guard_txt = ""

    guard_html = (
        f'<div class="sp-ma-pop-warn">{_html_mod.escape(guard_txt)}</div>'
        if guard_txt else ""
    )
    popover_body_html = (
        f'<div class="sp-ma-pop-head">'
        f'<span class="sp-ma-pop-kicker">{_html_mod.escape(kicker_txt)}</span>'
        f'<span class="{tier_cls}">{_html_mod.escape(tier_txt)}</span>'
        f'</div>'
        f'<div class="sp-ma-pop-hero">'
        f'<span class="sp-ma-pop-xp">{_html_mod.escape(xp_cap)}</span>'
        f'<span class="sp-ma-pop-pct">{daily_pct_val:.0f}%</span>'
        f'</div>'
        f'<div class="sp-ma-pop-rows">'
        f'<div class="sp-ma-pop-row"><span class="sp-ma-pop-lbl">{_html_mod.escape(focus_lbl)}</span>'
        f'<span class="sp-ma-pop-val">{_html_mod.escape(focus_val)}</span></div>'
        f'<div class="sp-ma-pop-row sp-ma-pop-row-week">'
        f'<div class="sp-ma-pop-row-top"><span class="sp-ma-pop-lbl">{_html_mod.escape(week_lbl)}</span>'
        f'<span class="sp-ma-pop-val">{_html_mod.escape(week_val)}</span></div>'
        f'<div class="sp-ma-pop-bar-track"><div class="sp-ma-pop-bar-fill" style="width:{weekly_pct_val:.1f}%;"></div></div>'
        f'</div>'
        f'<div class="sp-ma-pop-row"><span class="sp-ma-pop-lbl">{_html_mod.escape(split_lbl)}</span>'
        f'<span class="sp-ma-pop-val">{_html_mod.escape(split_val)}</span></div>'
        f'</div>'
        f'{guard_html}'
        f'<div class="sp-ma-pop-foot">{_html_mod.escape(foot_txt)}</div>'
    )

    popover_assets_html = _MA_POPOVER_ASSETS_HTML

    return {
        "title": title,
        "badge_html": badge_html,
        "xp_caption": xp_cap,
        "progress_pct": f"{float(summary.get('daily_pct') or 0.0):.1f}",
        "tooltip": "\n".join(lines),
        "bar_title": bar_title,
        "popover_body_html": popover_body_html,
        "popover_assets_html": popover_assets_html,
    }


_MA_POPOVER_ASSETS_HTML = """
<style id="sp-ma-popover-style">
#sp-ma-popover.sp-ma-popover {
  position: fixed !important;
  z-index: 10060 !important;
  width: 326px;
  max-width: calc(100vw - 24px);
  border-radius: 16px;
  padding: 14px 16px 12px;
  box-sizing: border-box;
  background: rgba(252, 250, 245, 0.97);
  border: 1px solid rgba(97, 153, 113, 0.24);
  box-shadow: 0 18px 44px rgba(32, 30, 24, 0.14), 0 4px 12px rgba(32, 30, 24, 0.06);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  color: var(--text-color, #2b2a26);
  text-align: left;
  opacity: 0;
  transform: translateY(4px) scale(0.985);
  pointer-events: none;
  transition: opacity 0.16s ease, transform 0.16s ease;
  font-variant-numeric: tabular-nums;
}
#sp-ma-popover.sp-ma-popover.is-open {
  opacity: 1;
  transform: translateY(0) scale(1);
  pointer-events: auto;
}
body.night_mode #sp-ma-popover.sp-ma-popover,
body.nightMode #sp-ma-popover.sp-ma-popover,
html.night-mode #sp-ma-popover.sp-ma-popover {
  background: rgba(22, 26, 25, 0.96);
  border: 1px solid rgba(111, 179, 130, 0.28);
  box-shadow: 0 18px 46px rgba(0, 0, 0, 0.45);
  color: var(--text-color, #eceae4);
}
.sp-ma-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  margin-bottom: 9px;
  border-bottom: 1px solid rgba(140, 134, 120, 0.16);
}
.sp-ma-pop-kicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--primary-blue, #4d8a60);
}
.sp-ma-pop-tier {
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  white-space: nowrap;
  background: rgba(97, 153, 113, 0.15);
  color: #3b7a52;
}
.sp-ma-pop-tier.is-warn {
  background: rgba(217, 130, 43, 0.15);
  color: #c76a14;
}
body.night_mode .sp-ma-pop-tier,
body.nightMode .sp-ma-pop-tier,
html.night-mode .sp-ma-pop-tier {
  color: #7ac992;
  background: rgba(111, 179, 130, 0.18);
}
body.night_mode .sp-ma-pop-tier.is-warn,
body.nightMode .sp-ma-pop-tier.is-warn,
html.night-mode .sp-ma-pop-tier.is-warn {
  color: #f0a85b;
  background: rgba(217, 130, 43, 0.22);
}
.sp-ma-pop-hero {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 9px;
}
.sp-ma-pop-xp {
  font-size: 17px;
  font-weight: 750;
  letter-spacing: -0.01em;
}
.sp-ma-pop-pct {
  font-size: 12px;
  font-weight: 700;
  color: var(--primary-blue, #4d8a60);
}
.sp-ma-pop-rows {
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12px;
  line-height: 1.45;
}
.sp-ma-pop-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}
.sp-ma-pop-row-week {
  flex-direction: column;
  align-items: stretch;
  gap: 4px;
}
.sp-ma-pop-row-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}
.sp-ma-pop-lbl {
  flex: 0 0 auto;
  color: var(--text-color-light, #77746c);
  font-size: 11.5px;
}
.sp-ma-pop-val {
  text-align: right;
  font-weight: 560;
}
.sp-ma-pop-bar-track {
  width: 100%;
  height: 5px;
  border-radius: 5px;
  background: rgba(140, 134, 120, 0.16);
  overflow: hidden;
}
.sp-ma-pop-bar-fill {
  height: 100%;
  border-radius: 5px;
  background: var(--primary-blue, #4d8a60);
  transition: width 0.25s ease;
}
.sp-ma-pop-warn {
  margin-top: 8px;
  padding: 6px 9px;
  border-radius: 8px;
  font-size: 11.5px;
  font-weight: 600;
  background: rgba(217, 130, 43, 0.13);
  color: #b85d0d;
}
body.night_mode .sp-ma-pop-warn,
body.nightMode .sp-ma-pop-warn,
html.night-mode .sp-ma-pop-warn {
  color: #f0a85b;
  background: rgba(217, 130, 43, 0.2);
}
.sp-ma-pop-foot {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(140, 134, 120, 0.14);
  font-size: 11.5px;
  color: var(--text-color-light, #77746c);
}
</style>
<script id="sp-ma-popover-script">
(function () {
  var trigger = document.getElementById('sp-ma-rank-trigger');
  if (!trigger) return;

  var pop = document.getElementById('sp-ma-popover');
  if (!pop) {
    pop = document.createElement('div');
    pop.id = 'sp-ma-popover';
    pop.className = 'sp-ma-popover';
    pop.setAttribute('role', 'tooltip');
    document.body.appendChild(pop);
  }
  pop.classList.remove('is-open');

  var state = window.__spMaPopoverState || { openTimer: null, closeTimer: null };
  window.__spMaPopoverState = state;

  function clearTimers() {
    if (state.openTimer) { clearTimeout(state.openTimer); state.openTimer = null; }
    if (state.closeTimer) { clearTimeout(state.closeTimer); state.closeTimer = null; }
  }

  function positionPopover(anchor) {
    var rect = anchor.getBoundingClientRect();
    var vw = window.innerWidth || document.documentElement.clientWidth || 1000;
    var vh = window.innerHeight || document.documentElement.clientHeight || 800;
    var popW = Math.min(326, vw - 24);
    var popH = pop.offsetHeight || 220;
    var left = rect.left;
    if (left + popW > vw - 12) left = vw - popW - 12;
    if (left < 12) left = 12;
    var top = rect.bottom + 8;
    if (top + popH > vh - 12 && rect.top - popH - 8 > 12) {
      top = rect.top - popH - 8;
    }
    pop.style.left = Math.round(left) + 'px';
    pop.style.top = Math.round(top) + 'px';
  }

  function showForTrigger() {
    var tpl = trigger.querySelector('.sp-ma-pop-tpl');
    if (!tpl) return;
    pop.innerHTML = tpl.innerHTML;
    positionPopover(trigger);
    pop.classList.add('is-open');
  }

  function scheduleClose() {
    clearTimers();
    state.closeTimer = setTimeout(function () {
      pop.classList.remove('is-open');
    }, 160);
  }

  if (!pop.getAttribute('data-ma-pop-bound')) {
    pop.setAttribute('data-ma-pop-bound', '1');
    pop.addEventListener('mouseenter', function () {
      clearTimers();
    });
    pop.addEventListener('mouseleave', scheduleClose);
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        clearTimers();
        pop.classList.remove('is-open');
      }
    });
  }

  if (!trigger.getAttribute('data-ma-bound')) {
    trigger.setAttribute('data-ma-bound', '1');
    trigger.addEventListener('mouseenter', function () {
      clearTimers();
      state.openTimer = setTimeout(showForTrigger, 90);
    });
    trigger.addEventListener('mouseleave', scheduleClose);
  }
})();
</script>
"""
