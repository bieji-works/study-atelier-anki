# -*- coding: utf-8 -*-
"""
Study Atelier × Reviewer Anti-Gaming Focus HUD
==============================================

Integrates Math Academy (Ch. 22) principles directly into Anki's Reviewer:
1. Active Recall Readiness indicator: gently shows whether the learner has crossed
   the minimum thinking threshold before flipping/rating.
2. Live Effort XP & Quality Tier pill: top-center slim frosted capsule inside
   the 34px reviewer margin (with 1-click Zen compact mode).
3. Anti-Gaming Enforcement: rapid-tap answers below `min_think_ms` earn 0 XP
   (or -1 XP penalty past daily grace), reset focus streak, show a calm coaching
   prompt, and suppress celebratory fireworks/voice praise.
4. Effort Honesty: honest `Again` answers after genuine thinking still earn
   valid effort XP and positive encoding feedback.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
import re
import threading
import time
from typing import Any, Dict, Optional

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})$")


def _parse_hex_rgb(hex_color: str, fallback: tuple[int, int, int] = (77, 138, 96)) -> tuple[int, int, int]:
    if isinstance(hex_color, str):
        m = _HEX_RE.match(hex_color.strip())
        if m:
            raw = m.group(1)
            return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    return fallback


def _safe_hex(hex_color: str, fallback: str) -> str:
    if isinstance(hex_color, str) and _HEX_RE.match(hex_color.strip()):
        return hex_color.strip().upper()
    return fallback


def _is_zh_lang(settings: Optional[Dict[str, Any]]) -> bool:
    lang = str((settings or {}).get("language", "auto") or "auto").lower()
    if lang.startswith("zh"):
        return True
    if lang != "auto":
        return False
    try:
        from .locales import get_effective_language
        return str(get_effective_language() or "").lower().startswith("zh")
    except Exception:
        return True


def _today_str(rollover_hour: int = 4) -> str:
    rh = max(0, min(23, int(rollover_hour or 0)))
    return (datetime.now() - timedelta(hours=rh)).date().isoformat()


def _fmt_xp_num(v: float) -> str:
    if abs(v - round(v)) < 0.05:
        return str(int(round(v)))
    return f"{v:.1f}"


class ReviewerSessionTracker:
    """Thread-safe tracker for per-session focus quality and anti-gaming state."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.day_iso: str = ""
        self.goal_celebrated_day: str = ""
        self.last_card_id: int = 0
        self.last_shown_mono: float = 0.0
        self.last_card_type: int = 1
        self.session_valid: int = 0
        self.session_rushed: int = 0
        self.session_passed: int = 0
        self.session_new: int = 0
        self.session_rev: int = 0
        self.valid_streak: int = 0
        self.rushed_streak: int = 0
        self.prev_final_xp: Optional[float] = None
        self.prev_penalty_xp: Optional[float] = None

    def reset_if_new_day(self, today_iso: str) -> None:
        with self._lock:
            self._reset_if_new_day_unlocked(today_iso)

    def _reset_if_new_day_unlocked(self, today_iso: str) -> None:
        if self.day_iso == today_iso:
            return
        self.day_iso = today_iso
        self.session_valid = 0
        self.session_rushed = 0
        self.session_passed = 0
        self.session_new = 0
        self.session_rev = 0
        self.valid_streak = 0
        self.rushed_streak = 0
        self.prev_final_xp = None
        self.prev_penalty_xp = None
        if self.goal_celebrated_day != today_iso:
            self.goal_celebrated_day = ""

    def sync_baseline(self, summary: Dict[str, Any], today_iso: Optional[str] = None) -> Dict[str, Any]:
        t_iso = today_iso or date.today().isoformat()
        with self._lock:
            self._reset_if_new_day_unlocked(t_iso)
            cur_xp = float(summary.get("final_xp") or 0.0)
            cur_pen = float(summary.get("penalty_xp") or 0.0)
            daily_goal = int(summary.get("daily_goal") or 30)
            if self.prev_final_xp is None:
                self.prev_final_xp = cur_xp
            if self.prev_penalty_xp is None:
                self.prev_penalty_xp = cur_pen
            if cur_xp >= daily_goal and not self.goal_celebrated_day:
                self.goal_celebrated_day = t_iso
            return self._snapshot_unlocked(summary)

    def mark_question_shown(
        self,
        card_id: int,
        now_mono: Optional[float] = None,
        card_type: int = 1,
    ) -> None:
        with self._lock:
            self.last_card_id = int(card_id or 0)
            self.last_shown_mono = time.monotonic() if now_mono is None else float(now_mono)
            self.last_card_type = int(card_type or 0)

    def fallback_elapsed_ms(self, card_id: int, now_mono: Optional[float] = None) -> Optional[int]:
        with self._lock:
            if self.last_card_id != int(card_id or 0) or self.last_shown_mono <= 0.0:
                return None
            cur = time.monotonic() if now_mono is None else float(now_mono)
            return max(0, int(round((cur - self.last_shown_mono) * 1000.0)))

    def _snapshot_unlocked(self, summary: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "final_xp": round(float(summary.get("final_xp") or 0.0), 1),
            "daily_goal": int(summary.get("daily_goal") or 30),
            "daily_pct": round(float(summary.get("daily_pct") or 0.0), 1),
            "weekly_xp": round(float(summary.get("weekly_xp") or 0.0), 1),
            "weekly_goal": int(summary.get("weekly_goal") or 180),
            "weekly_pct": round(float(summary.get("weekly_pct") or 0.0), 1),
            "multiplier": float(summary.get("multiplier") or 1.0),
            "tier": str(summary.get("tier") or "warmup"),
            "penalty_xp": round(float(summary.get("penalty_xp") or 0.0), 1),
            "retention_pct": round(float(summary.get("retention_pct") or 0.0), 1),
            "valid_minutes": round(float(summary.get("valid_minutes") or 0.0), 1),
            "valid_reviews": int(summary.get("valid_reviews") or 0),
            "rushed_count": int(summary.get("rushed_count") or 0),
            "new_learn_count": int(summary.get("new_learn_count") or 0),
            "review_count": int(summary.get("review_count") or 0),
            "new_ratio_pct": int(summary.get("new_ratio_pct") or 0),
            "min_think_ms": int(summary.get("min_think_ms") or 1200),
            "anti_gaming_enabled": bool(summary.get("anti_gaming_enabled", True)),
            "session_valid": self.session_valid,
            "session_rushed": self.session_rushed,
            "session_passed": self.session_passed,
            "session_new": self.session_new,
            "session_rev": self.session_rev,
            "valid_streak": self.valid_streak,
            "rushed_streak": self.rushed_streak,
        }

    def record_answer(
        self,
        ease: int,
        time_ms: int,
        summary_after: Dict[str, Any],
        cfg: Optional[Dict[str, Any]] = None,
        card_type: int = 1,
        today_iso: Optional[str] = None,
    ) -> Dict[str, Any]:
        from . import math_academy_xp as maxp

        t_iso = today_iso or date.today().isoformat()
        norm = maxp.normalize_ma_config(cfg)
        min_think_ms = int(norm["min_think_ms"])
        max_card_ms = int(norm["max_card_ms"])
        anti_gaming = bool(norm["anti_gaming_enabled"])
        daily_goal = int(summary_after.get("daily_goal") or norm["daily_xp_goal"])
        today_xp = float(summary_after.get("final_xp") or 0.0)
        penalty_after = float(summary_after.get("penalty_xp") or 0.0)
        rushed_total = int(summary_after.get("rushed_count") or 0)
        mult = float(summary_after.get("multiplier") or 1.0)
        tier = str(summary_after.get("tier") or "warmup")
        ease_i = int(ease or 0)
        t_ms = max(0, int(time_ms or 0))
        ctype = int(card_type if card_type is not None else 1)

        with self._lock:
            self._reset_if_new_day_unlocked(t_iso)

            is_rushed = bool(anti_gaming and 0 <= t_ms < min_think_ms)
            is_idle_capped = bool(t_ms > max_card_ms)
            card_eff_ms = 0 if is_rushed else max(0, min(max_card_ms, t_ms))

            prev_xp = float(self.prev_final_xp) if self.prev_final_xp is not None else max(0.0, today_xp)
            prev_pen = float(self.prev_penalty_xp) if self.prev_penalty_xp is not None else penalty_after

            if ctype == 0:
                self.session_new += 1
            else:
                self.session_rev += 1

            goal_just_reached = False
            suppress_celebration = False

            if is_rushed:
                self.rushed_streak += 1
                self.valid_streak = 0
                self.session_rushed += 1
                suppress_celebration = True
                if penalty_after > prev_pen:
                    feedback_kind = "rushed_penalty"
                    card_xp_delta = -1.0
                    feedback_zh = "-1 XP · 过快作答扣分，先回忆再翻面"
                    feedback_en = "-1 XP · Rapid tap penalized — recall first"
                else:
                    feedback_kind = "rushed_warn"
                    card_xp_delta = 0.0
                    if self.rushed_streak >= 3:
                        feedback_zh = "0 XP · 连续秒按，放慢节奏先主动回忆"
                        feedback_en = "0 XP · Rapid taps detected — slow down"
                    else:
                        feedback_zh = f"0 XP · 过快未计入（宽限 {rushed_total}/{maxp.DAILY_RUSHED_GRACE}）"
                        feedback_en = f"0 XP · Too fast (grace {rushed_total}/{maxp.DAILY_RUSHED_GRACE})"
            else:
                self.rushed_streak = 0
                self.session_valid += 1
                if ease_i >= 2:
                    self.session_passed += 1
                if ease_i >= 3:
                    self.valid_streak += 1
                elif ease_i == 1:
                    self.valid_streak = 0

                card_xp_delta = round((card_eff_ms / 60000.0) * mult, 2)
                delta_str = f"{card_xp_delta:.2f}"

                if prev_xp < daily_goal <= today_xp and self.goal_celebrated_day != t_iso:
                    self.goal_celebrated_day = t_iso
                    goal_just_reached = True
                    feedback_kind = "goal_hit"
                    xp_disp = _fmt_xp_num(today_xp)
                    feedback_zh = f"✦ 今日专注目标达成 {xp_disp}/{daily_goal} XP！"
                    feedback_en = f"✦ Daily Focus Goal reached: {xp_disp}/{daily_goal} XP!"
                elif ease_i == 1:
                    feedback_kind = "honest_effort"
                    feedback_zh = f"+{delta_str} XP · 诚实纠错（有效编码）"
                    feedback_en = f"+{delta_str} XP · Honest review logged"
                elif ease_i >= 3 and tier == "perfect":
                    feedback_kind = "perfect_recall"
                    feedback_zh = f"+{delta_str} XP · 1.2× 卓越专注"
                    feedback_en = f"+{delta_str} XP · 1.2× Excellent focus"
                else:
                    feedback_kind = "valid_recall"
                    if is_idle_capped:
                        feedback_zh = f"+{delta_str} XP · 单卡45s封顶"
                        feedback_en = f"+{delta_str} XP · Capped at 45s focus"
                    else:
                        feedback_zh = f"+{delta_str} XP"
                        feedback_en = f"+{delta_str} XP"

            self.prev_final_xp = today_xp
            self.prev_penalty_xp = penalty_after

            snap = self._snapshot_unlocked(summary_after)
            snap.update({
                "card_xp_delta": card_xp_delta,
                "card_time_ms": t_ms,
                "card_eff_ms": card_eff_ms,
                "ease": ease_i,
                "is_rushed": is_rushed,
                "is_idle_capped": is_idle_capped,
                "suppress_celebration": suppress_celebration,
                "goal_just_reached": goal_just_reached,
                "feedback_kind": feedback_kind,
                "feedback_zh": feedback_zh,
                "feedback_en": feedback_en,
            })
            return snap


_SESSION = ReviewerSessionTracker()


def get_initial_hud_payload(
    col: Any,
    settings: Optional[Dict[str, Any]],
    rollover_hour: int = 4,
) -> Dict[str, Any]:
    from . import math_academy_xp as maxp

    summary = maxp.compute_dashboard_xp_summary(col, settings or {}, rollover_hour=rollover_hour)
    return _SESSION.sync_baseline(summary, today_iso=_today_str(rollover_hour))


def _resolve_card_timing_and_type(col: Any, card: Any) -> tuple[int, int]:
    cid = int(getattr(card, "id", 0) or 0)
    ctype = 1 if int(getattr(card, "type", 1) or 0) != 0 else 0
    if col is not None and getattr(col, "db", None) is not None and cid:
        try:
            row = col.db.first(
                "SELECT cid, time, type FROM revlog WHERE cid = ? ORDER BY id DESC LIMIT 1",
                cid,
            )
            if isinstance(row, (tuple, list)) and len(row) >= 3 and int(row[0] or 0) == cid:
                return max(0, int(row[1] or 0)), int(row[2] if row[2] is not None else ctype)
        except Exception:
            pass

    if card is not None and callable(getattr(card, "time_taken", None)):
        try:
            t_taken = int(card.time_taken() or 0)
            if t_taken > 0:
                return t_taken, ctype
        except Exception:
            pass

    fb = _SESSION.fallback_elapsed_ms(cid)
    return (fb if fb is not None else 5000), ctype


def on_show_question(reviewer: Any, card: Any, settings: Optional[Dict[str, Any]]) -> None:
    cfg = settings or {}
    if not cfg.get("gami_ma_enabled", True):
        return
    cid = int(getattr(card, "id", 0) or 0)
    ctype = 1 if int(getattr(card, "type", 1) or 0) != 0 else 0
    _SESSION.mark_question_shown(cid, card_type=ctype)
    if not cfg.get("gami_reviewer_hud_enabled", True):
        return
    web = getattr(reviewer, "web", None)
    if web is None:
        return
    from . import math_academy_xp as maxp
    norm = maxp.normalize_ma_config(cfg)
    try:
        is_new_js = "true" if ctype == 0 else "false"
        web.eval(f"window.__spRevStartCard && window.__spRevStartCard({int(norm['min_think_ms'])}, {is_new_js});")
    except Exception:
        pass


def on_answer_card(
    reviewer: Any,
    card: Any,
    ease: int,
    settings: Optional[Dict[str, Any]],
    rollover_hour: int = 4,
) -> Dict[str, Any]:
    cfg = settings or {}
    if not cfg.get("gami_ma_enabled", True):
        return {"suppress_celebration": False}

    from . import math_academy_xp as maxp

    col = None
    try:
        from aqt import mw
        col = mw.col if mw else None
    except Exception:
        col = None

    time_ms, rev_type = _resolve_card_timing_and_type(col, card)
    maxp.invalidate_ma_cache()
    summary = maxp.compute_dashboard_xp_summary(col, cfg, rollover_hour=rollover_hour)
    payload = _SESSION.record_answer(
        ease=int(ease or 0),
        time_ms=time_ms,
        summary_after=summary,
        cfg=cfg,
        card_type=rev_type,
        today_iso=_today_str(rollover_hour),
    )

    if cfg.get("gami_reviewer_hud_enabled", True):
        web = getattr(reviewer, "web", None)
        if web is not None:
            try:
                web.eval(
                    f"window.__spRevUpdate && window.__spRevUpdate({json.dumps(payload, ensure_ascii=False)});"
                )
            except Exception as exc:
                print(f"SynapsePro: Reviewer HUD update error: {exc}")

    return payload


def build_reviewer_hud_head(
    accent_hex: str,
    accent_bright_hex: str,
    settings: Optional[Dict[str, Any]],
) -> str:
    cfg = settings or {}
    if not (cfg.get("gami_ma_enabled", True) and cfg.get("gami_reviewer_hud_enabled", True)):
        return ""

    accent = _safe_hex(accent_hex, "#4D8A60")
    accent_bright = _safe_hex(accent_bright_hex, "#7AC992")
    r, g, b = _parse_hex_rgb(accent)

    return f"""<style id="sp-reviewer-hud-css">
#sp-rev-hud,
#sp-rev-hud *,
#sp-rev-detail,
#sp-rev-detail *,
#sp-rev-delta {{
  box-sizing: border-box !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Segoe UI", sans-serif !important;
  letter-spacing: 0 !important;
  text-indent: 0 !important;
  text-shadow: none !important;
}}
#sp-rev-hud {{
  position: fixed !important;
  top: 6px !important;
  right: 8px !important;
  left: auto !important;
  transform: none !important;
  z-index: 9990 !important;
  height: 26px !important;
  min-height: 26px !important;
  max-width: calc(100vw - 24px) !important;
  margin: 0 !important;
  padding: 0 9px !important;
  border-radius: 999px !important;
  display: inline-flex !important;
  align-items: center !important;
  gap: 6px !important;
  background: rgba(253, 252, 249, 0.78) !important;
  border: 1px solid rgba(165, 158, 142, 0.34) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.90), 0 4px 14px -4px rgba(30, 34, 28, 0.16) !important;
  backdrop-filter: blur(18px) saturate(155%);
  -webkit-backdrop-filter: blur(18px) saturate(155%);
  color: #2B2D29 !important;
  font-size: 11px !important;
  line-height: 1 !important;
  font-weight: 600 !important;
  font-variant-numeric: tabular-nums !important;
  white-space: nowrap !important;
  cursor: pointer !important;
  user-select: none !important;
  transition: right 0.18s ease, border-color 0.2s ease, opacity 0.2s ease, padding 0.2s ease;
}}
#_flag {{
  top: 6px !important;
  right: 8px !important;
  left: auto !important;
  font-size: 22px !important;
  line-height: 1 !important;
  z-index: 9993 !important;
}}
body.sp-has-flag #sp-rev-hud,
body.sp-has-flag #sp-rev-delta,
body.sp-has-flag #sp-rev-detail {{
  right: 40px !important;
}}
#sp-rev-hud:hover {{
  border-color: rgba({r}, {g}, {b}, 0.52) !important;
}}
#sp-rev-hud.is-compact {{
  padding: 0 9px !important;
  gap: 6px !important;
  opacity: 0.90 !important;
}}
#sp-rev-hud.is-compact .sp-rev-tier,
#sp-rev-hud.is-compact .sp-rev-meta,
#sp-rev-hud.is-compact .sp-rev-bar {{
  display: none !important;
}}
html.night-mode #sp-rev-hud,
body.nightMode #sp-rev-hud,
body.night_mode #sp-rev-hud {{
  background: rgba(22, 24, 31, 0.78) !important;
  border-color: rgba(255, 255, 255, 0.13) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 6px 18px -4px rgba(0, 0, 0, 0.60) !important;
  color: #ECEBE6 !important;
}}
.sp-rev-dot {{
  width: 7px !important;
  height: 7px !important;
  min-width: 7px !important;
  min-height: 7px !important;
  margin: 0 !important;
  padding: 0 !important;
  border-radius: 999px !important;
  flex: 0 0 7px !important;
  display: inline-block !important;
  background: rgba(140, 134, 120, 0.42) !important;
  transition: background-color 0.28s ease, box-shadow 0.28s ease, transform 0.22s ease;
}}
.sp-rev-dot.is-ready {{
  background: {accent} !important;
  box-shadow: 0 0 0 3px rgba({r}, {g}, {b}, 0.18) !important;
}}
.sp-rev-xp {{
  display: inline-flex !important;
  align-items: center !important;
  gap: 6px !important;
  margin: 0 !important;
  padding: 0 !important;
  line-height: 1 !important;
}}
#sp-rev-xp-txt {{
  display: inline-block !important;
  margin: 0 !important;
  padding: 0 !important;
  line-height: 1 !important;
  font-size: 11px !important;
  font-weight: 640 !important;
}}
.sp-rev-bar {{
  width: 34px !important;
  height: 4px !important;
  margin: 0 !important;
  padding: 0 !important;
  border-radius: 999px !important;
  background: rgba(140, 134, 120, 0.22) !important;
  overflow: hidden !important;
  display: inline-block !important;
  vertical-align: middle !important;
}}
.sp-rev-bar-fill {{
  display: block !important;
  height: 100% !important;
  width: 0%;
  margin: 0 !important;
  padding: 0 !important;
  border-radius: 999px !important;
  background: linear-gradient(90deg, {accent}, {accent_bright}) !important;
  transition: width 0.32s ease;
}}
.sp-rev-tier {{
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  height: 17px !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 6px !important;
  border-radius: 999px !important;
  font-size: 10px !important;
  line-height: 1 !important;
  font-weight: 700 !important;
  background: rgba({r}, {g}, {b}, 0.14) !important;
  color: {accent} !important;
}}
.sp-rev-tier.is-warn {{
  background: rgba(217, 130, 43, 0.16) !important;
  color: #C46A14 !important;
}}
html.night-mode .sp-rev-tier,
body.nightMode .sp-rev-tier,
body.night_mode .sp-rev-tier {{
  color: {accent_bright} !important;
  background: rgba(143, 212, 164, 0.18) !important;
}}
html.night-mode .sp-rev-tier.is-warn,
body.nightMode .sp-rev-tier.is-warn,
body.night_mode .sp-rev-tier.is-warn {{
  color: #F2AD63 !important;
  background: rgba(217, 130, 43, 0.22) !important;
}}
.sp-rev-meta {{
  display: inline-block !important;
  margin: 0 !important;
  padding: 0 !important;
  font-size: 10.5px !important;
  line-height: 1 !important;
  opacity: 0.78 !important;
}}
#sp-rev-delta {{
  position: fixed !important;
  top: 38px !important;
  right: 14px !important;
  left: auto !important;
  transform: translateY(-4px) !important;
  z-index: 9991 !important;
  margin: 0 !important;
  padding: 4px 10px !important;
  border-radius: 999px !important;
  font-size: 11px !important;
  line-height: 1.25 !important;
  font-weight: 650 !important;
  white-space: nowrap !important;
  pointer-events: none !important;
  opacity: 0;
  background: rgba(252, 250, 245, 0.94) !important;
  border: 1px solid rgba({r}, {g}, {b}, 0.28) !important;
  color: {accent} !important;
  box-shadow: 0 8px 22px rgba(28, 26, 22, 0.12) !important;
  transition: opacity 0.20s ease, transform 0.20s ease;
}}
#sp-rev-delta.is-show {{
  opacity: 1 !important;
  transform: translateY(0) !important;
}}
#sp-rev-delta.is-warn,
#sp-rev-delta.is-penalty {{
  color: #B85D0D !important;
  border-color: rgba(217, 130, 43, 0.44) !important;
  background: rgba(255, 248, 240, 0.96) !important;
}}
#sp-rev-delta.is-goal {{
  color: #FFFFFF !important;
  background: linear-gradient(135deg, {accent}, {accent_bright}) !important;
  border-color: transparent !important;
}}
html.night-mode #sp-rev-delta,
body.nightMode #sp-rev-delta,
body.night_mode #sp-rev-delta {{
  background: rgba(22, 26, 28, 0.94) !important;
  color: {accent_bright} !important;
}}
html.night-mode #sp-rev-delta.is-warn,
html.night-mode #sp-rev-delta.is-penalty,
body.nightMode #sp-rev-delta.is-warn,
body.nightMode #sp-rev-delta.is-penalty,
body.night_mode #sp-rev-delta.is-warn,
body.night_mode #sp-rev-delta.is-penalty {{
  background: rgba(44, 29, 18, 0.95) !important;
  color: #F4B067 !important;
}}
#sp-rev-detail {{
  position: fixed !important;
  top: 38px !important;
  right: 8px !important;
  left: auto !important;
  transform: translateY(4px) scale(0.985) !important;
  z-index: 9992 !important;
  width: 196px !important;
  max-width: calc(100vw - 16px) !important;
  margin: 0 !important;
  border-radius: 13px !important;
  padding: 9px 10px !important;
  background: rgba(253, 252, 249, 0.90) !important;
  border: 1px solid rgba(165, 158, 142, 0.34) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.90), 0 14px 36px -6px rgba(30, 34, 28, 0.18) !important;
  backdrop-filter: blur(18px) saturate(155%);
  -webkit-backdrop-filter: blur(18px) saturate(155%);
  color: #2B2D29 !important;
  text-align: left !important;
  font-size: 11px !important;
  line-height: 1.38 !important;
  font-variant-numeric: tabular-nums !important;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.16s ease, transform 0.16s ease;
}}
#sp-rev-detail.is-open {{
  opacity: 1 !important;
  transform: translateY(0) scale(1) !important;
  pointer-events: auto !important;
}}
html.night-mode #sp-rev-detail,
body.nightMode #sp-rev-detail,
body.night_mode #sp-rev-detail {{
  background: rgba(22, 24, 31, 0.88) !important;
  border-color: rgba(255, 255, 255, 0.13) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 16px 40px -6px rgba(0, 0, 0, 0.62) !important;
  color: #ECEBE6 !important;
}}
.sp-rev-d-head {{
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 6px !important;
  padding: 0 0 6px 0 !important;
  margin: 0 0 7px 0 !important;
  border-bottom: 1px solid rgba(140, 134, 120, 0.16) !important;
}}
.sp-rev-d-title {{
  font-weight: 680 !important;
  font-size: 11px !important;
  line-height: 1.2 !important;
  color: {accent} !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}}
html.night-mode .sp-rev-d-title,
body.nightMode .sp-rev-d-title,
body.night_mode .sp-rev-d-title {{
  color: {accent_bright} !important;
}}
.sp-rev-d-toggle {{
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 4px !important;
  flex: 0 0 auto !important;
  min-width: 0 !important;
  min-height: 0 !important;
  height: 20px !important;
  margin: 0 !important;
  padding: 0 4px !important;
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
  color: inherit !important;
  opacity: 0.68 !important;
  font-size: 10.5px !important;
  line-height: 1 !important;
  font-weight: 620 !important;
  border-radius: 5px !important;
  white-space: nowrap !important;
  cursor: pointer !important;
  user-select: none !important;
  transition: opacity 0.14s ease, color 0.14s ease, background-color 0.14s ease;
}}
.sp-rev-d-toggle:hover {{
  opacity: 1 !important;
  background: rgba(140, 134, 120, 0.10) !important;
  color: {accent} !important;
}}
html.night-mode .sp-rev-d-toggle:hover,
body.nightMode .sp-rev-d-toggle:hover,
body.night_mode .sp-rev-d-toggle:hover {{
  background: rgba(255, 255, 255, 0.08) !important;
  color: {accent_bright} !important;
}}
.sp-rev-d-row {{
  display: flex !important;
  justify-content: space-between !important;
  align-items: baseline !important;
  gap: 6px !important;
  margin: 0 0 5px 0 !important;
  padding: 0 !important;
  line-height: 1.35 !important;
}}
.sp-rev-d-lbl {{
  opacity: 0.70 !important;
  font-size: 10.5px !important;
  white-space: nowrap !important;
}}
.sp-rev-d-val {{
  font-weight: 620 !important;
  font-size: 10.5px !important;
  text-align: right !important;
  white-space: nowrap !important;
}}
.sp-rev-d-bar-track {{
  width: 100% !important;
  height: 4px !important;
  margin: 0 0 7px 0 !important;
  padding: 0 !important;
  border-radius: 999px !important;
  background: rgba(140, 134, 120, 0.16) !important;
  overflow: hidden !important;
}}
.sp-rev-d-bar-fill {{
  height: 100% !important;
  border-radius: 999px !important;
  background: linear-gradient(90deg, {accent}, {accent_bright}) !important;
}}
.sp-rev-d-foot {{
  margin: 7px 0 0 0 !important;
  padding: 6px 0 0 0 !important;
  border-top: 1px solid rgba(140, 134, 120, 0.14) !important;
  font-size: 9.5px !important;
  opacity: 0.62 !important;
  line-height: 1.45 !important;
  text-align: left !important;
}}
</style>"""


def build_reviewer_hud_script(
    init_payload: Dict[str, Any],
    settings: Optional[Dict[str, Any]],
) -> str:
    cfg = settings or {}
    if not (cfg.get("gami_ma_enabled", True) and cfg.get("gami_reviewer_hud_enabled", True)):
        return ""

    zh = _is_zh_lang(cfg)
    payload_json = json.dumps(
        {
            "init": init_payload,
            "zh": zh,
            "grace": 5,
        },
        ensure_ascii=False,
    )

    return f"""<script id="sp-reviewer-hud-js">
(function(BOOT) {{
  if (window.__spRevHudMounted) {{
    if (window.__spRevUpdate && BOOT && BOOT.init) {{
      window.__spRevUpdate(BOOT.init, true);
    }}
    return;
  }}
  window.__spRevHudMounted = true;

  var ZH = !!(BOOT && BOOT.zh);
  var COMPACT_KEY = 'sp_rev_hud_compact';
  var curState = (BOOT && BOOT.init) ? BOOT.init : {{}};
  var readyTimer = null;
  var deltaTimer = null;

  var hud = document.createElement('div');
  hud.id = 'sp-rev-hud';
  hud.setAttribute('role', 'button');
  hud.setAttribute('tabindex', '0');
  hud.innerHTML =
    '<span class="sp-rev-dot" id="sp-rev-dot"></span>' +
    '<span class="sp-rev-xp">' +
      '<span id="sp-rev-xp-txt">0 / 30 XP</span>' +
      '<span class="sp-rev-bar"><i class="sp-rev-bar-fill" id="sp-rev-bar-fill"></i></span>' +
    '</span>' +
    '<span class="sp-rev-tier" id="sp-rev-tier">1.0×</span>' +
    '<span class="sp-rev-meta" id="sp-rev-meta"></span>';

  var deltaEl = document.createElement('div');
  deltaEl.id = 'sp-rev-delta';

  var detailEl = document.createElement('div');
  detailEl.id = 'sp-rev-detail';
  detailEl.setAttribute('role', 'dialog');

  function syncFlagOffset() {{
    if (!document.body) return;
    var flagEl = document.getElementById('_flag');
    var hasFlag = !!(flagEl && !flagEl.hasAttribute('hidden'));
    document.body.classList.toggle('sp-has-flag', hasFlag);
  }}
  var flagObs = null;
  var observedFlag = null;
  function bindFlagObserver() {{
    if (!window.MutationObserver) return;
    var flagEl = document.getElementById('_flag');
    if (flagEl && flagEl !== observedFlag) {{
      if (flagObs) flagObs.disconnect();
      observedFlag = flagEl;
      flagObs = new MutationObserver(syncFlagOffset);
      flagObs.observe(flagEl, {{ attributes: true, attributeFilter: ['hidden', 'style', 'class'] }});
    }}
    syncFlagOffset();
  }}

  function ensureMounted() {{
    if (!document.body) return false;
    if (!hud.parentNode) document.body.appendChild(hud);
    if (!deltaEl.parentNode) document.body.appendChild(deltaEl);
    if (!detailEl.parentNode) document.body.appendChild(detailEl);
    bindFlagObserver();
    return true;
  }}
  ensureMounted();

  try {{
    if (localStorage.getItem(COMPACT_KEY) === '1') {{
      hud.classList.add('is-compact');
    }}
  }} catch (e) {{}}

  function fmtXp(v) {{
    var n = Number(v) || 0;
    return Math.abs(n - Math.round(n)) < 0.05 ? String(Math.round(n)) : n.toFixed(1);
  }}

  function renderHud(d) {{
    if (!d) return;
    curState = d;
    ensureMounted();
    var xpTxt = fmtXp(d.final_xp) + ' / ' + (d.daily_goal || 30) + ' XP';
    var xpEl = document.getElementById('sp-rev-xp-txt');
    if (xpEl) xpEl.textContent = xpTxt;

    var pct = Math.max(0, Math.min(100, Number(d.daily_pct) || 0));
    var fillEl = document.getElementById('sp-rev-bar-fill');
    if (fillEl) fillEl.style.width = pct.toFixed(1) + '%';

    var tierEl = document.getElementById('sp-rev-tier');
    var pen = Number(d.penalty_xp) || 0;
    var mult = Number(d.multiplier) || 1;
    var tier = String(d.tier || 'warmup');
    if (tierEl) {{
      if (pen > 0) {{
        tierEl.textContent = '-' + fmtXp(pen) + ' XP';
        tierEl.className = 'sp-rev-tier is-warn';
      }} else if (tier === 'weak' || tier === 'poor') {{
        tierEl.textContent = mult + '×';
        tierEl.className = 'sp-rev-tier is-warn';
      }} else {{
        tierEl.textContent = (tier === 'perfect' ? '1.2×' : mult + '×');
        tierEl.className = 'sp-rev-tier';
      }}
    }}

    var metaParts = [];
    if ((d.valid_reviews || 0) > 0) {{
      metaParts.push(Math.round(Number(d.retention_pct) || 0) + '%');
    }}
    if ((d.valid_streak || 0) >= 2) {{
      metaParts.push('🔥 ' + d.valid_streak);
    }}
    var metaEl = document.getElementById('sp-rev-meta');
    if (metaEl) metaEl.textContent = metaParts.join(' · ');

    if (detailEl.classList.contains('is-open')) {{
      renderDetail(d);
    }}
  }}

  function renderDetail(d) {{
    var isCompact = hud.classList.contains('is-compact');
    var titleTxt = ZH ? '专注复习' : 'Focus Mode';
    var toggleTxt = isCompact ? (ZH ? '展开完整' : 'Full Bar') : (ZH ? '极简模式' : 'Compact');
    var minSec = ((Number(d.min_think_ms) || 1200) / 1000).toFixed(1) + 's';
    var wkPct = Math.max(0, Math.min(100, Number(d.weekly_pct) || 0));
    var rushedLine = (d.rushed_count || 0) > 0
      ? ((d.rushed_count || 0) + (ZH ? ' 次 (宽限' : ' (grace ') + BOOT.grace + (ZH ? ')' : ')'))
      : (ZH ? '0 次' : '0');
    detailEl.innerHTML =
      '<div class="sp-rev-d-head">' +
        '<span class="sp-rev-d-title">✦ ' + titleTxt + '</span>' +
        '<span role="button" tabindex="0" class="sp-rev-d-toggle" id="sp-rev-d-compact-btn">' + toggleTxt + '</span>' +
      '</div>' +
      '<div class="sp-rev-d-row"><span class="sp-rev-d-lbl">' + (ZH ? '今日专注' : 'Today') + '</span><span class="sp-rev-d-val">' + fmtXp(d.final_xp) + '/' + (d.daily_goal || 30) + ' (' + Math.round(Number(d.daily_pct) || 0) + '%)</span></div>' +
      '<div class="sp-rev-d-row"><span class="sp-rev-d-lbl">' + (ZH ? '本周配额' : 'Weekly') + '</span><span class="sp-rev-d-val">' + fmtXp(d.weekly_xp) + '/' + (d.weekly_goal || 180) + ' (' + Math.round(wkPct) + '%)</span></div>' +
      '<div class="sp-rev-d-bar-track"><div class="sp-rev-d-bar-fill" style="width:' + wkPct.toFixed(1) + '%;"></div></div>' +
      '<div class="sp-rev-d-row"><span class="sp-rev-d-lbl">' + (ZH ? '本次有效' : 'Valid') + '</span><span class="sp-rev-d-val">' + (d.session_valid || 0) + (ZH ? ' 题 · 连胜 ' : ' · ') + (d.valid_streak || 0) + '</span></div>' +
      '<div class="sp-rev-d-row"><span class="sp-rev-d-lbl">' + (ZH ? '过快拦截' : 'Guarded') + '</span><span class="sp-rev-d-val">' + rushedLine + '</span></div>' +
      '<div class="sp-rev-d-foot">' +
        (ZH
          ? '1 XP ≈ 1 分钟有效思考（单卡 45s 封顶）；低于 ' + minSec + ' 秒按不计 XP 且不触发烟花，诚实按「重来」仍计入有效努力。'
          : '1 XP ≈ 1 min focused thinking (45s/card cap). Taps under ' + minSec + ' earn 0 XP and block fireworks; honest Again still counts.') +
      '</div>';

    var btn = document.getElementById('sp-rev-d-compact-btn');
    if (btn) {{
      btn.onclick = function(ev) {{
        ev.stopPropagation();
        var next = !hud.classList.contains('is-compact');
        hud.classList.toggle('is-compact', next);
        try {{ localStorage.setItem(COMPACT_KEY, next ? '1' : '0'); }} catch (e) {{}}
        renderDetail(curState);
      }};
    }}
  }}

  function showDeltaToast(d) {{
    var msg = ZH ? d.feedback_zh : d.feedback_en;
    if (!msg) return;
    ensureMounted();
    deltaEl.textContent = msg;
    var kind = String(d.feedback_kind || 'valid_recall');
    deltaEl.className = '';
    if (kind === 'rushed_penalty') deltaEl.classList.add('is-penalty');
    else if (kind === 'rushed_warn') deltaEl.classList.add('is-warn');
    else if (kind === 'goal_hit') deltaEl.classList.add('is-goal');
    void deltaEl.offsetWidth;
    deltaEl.classList.add('is-show');
    if (deltaTimer) clearTimeout(deltaTimer);
    deltaTimer = setTimeout(function() {{
      deltaEl.classList.remove('is-show');
    }}, (kind === 'goal_hit' || kind === 'rushed_penalty') ? 2100 : 1450);
  }}

  window.__spRevStartCard = function(minThinkMs, isNew) {{
    ensureMounted();
    var dot = document.getElementById('sp-rev-dot');
    if (!dot) return;
    dot.classList.remove('is-ready');
    var waitMs = Math.max(400, Number(minThinkMs) || 1200);
    dot.title = ZH
      ? ('主动回忆阈值 ' + (waitMs / 1000).toFixed(1) + 's' + (isNew ? ' · 新卡学习' : ''))
      : ('Active recall threshold ' + (waitMs / 1000).toFixed(1) + 's');
    if (readyTimer) clearTimeout(readyTimer);
    readyTimer = setTimeout(function() {{
      dot.classList.add('is-ready');
    }}, waitMs);
  }};

  window.__spRevUpdate = function(payload, silent) {{
    if (!payload) return;
    renderHud(payload);
    if (!silent) {{
      showDeltaToast(payload);
    }}
  }};

  hud.addEventListener('click', function(ev) {{
    ev.stopPropagation();
    var open = !detailEl.classList.contains('is-open');
    if (open) {{
      renderDetail(curState);
      detailEl.classList.add('is-open');
    }} else {{
      detailEl.classList.remove('is-open');
    }}
  }});

  document.addEventListener('click', function(ev) {{
    if (!detailEl.classList.contains('is-open')) return;
    if (!hud.contains(ev.target) && !detailEl.contains(ev.target)) {{
      detailEl.classList.remove('is-open');
    }}
  }});

  document.addEventListener('keydown', function(ev) {{
    if (ev.key === 'Escape') {{
      detailEl.classList.remove('is-open');
    }}
  }});

  renderHud(curState);
}})({payload_json});
</script>"""
