# -*- coding: utf-8 -*-
"""Lightweight native Review Heatmap for Study Atelier.

Replaces the external Review Heatmap add-on with a zero-dependency,
atmosphere-adaptive inline SVG/HTML calendar heatmap rendered directly
beneath the Deck Browser summary.
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta
from html import escape
from typing import Any, Dict, List, Optional, Tuple

from aqt import mw

try:
    from . import statistics_widget
except Exception:
    statistics_widget = None  # type: ignore

try:
    from .theme import palette as _palette
except Exception:
    def _palette(night: bool) -> Dict[str, str]:  # type: ignore
        return {
            "blue": "#4FACFE" if night else "#3B7A57",
            "blue_bright": "#63D471" if night else "#4E9A6F",
            "text": "#ECEBE6" if night else "#2C2823",
            "text_muted": "#9A9BA3" if night else "#6E716B",
            "surface": "#18191E" if night else "#FDFCF9",
            "grey_light": "#272830" if night else "#E6E2D8",
            "grey_mid": "#363842" if night else "#D4CFC3",
        }

try:
    from .mygo_stage import is_zh_lang
except Exception:
    def is_zh_lang(_settings=None) -> bool:  # type: ignore
        return False


_HEATMAP_CACHE_TTL = 2.0
_heatmap_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def invalidate_heatmap_cache() -> None:
    _heatmap_cache.clear()


def _is_night_mode() -> bool:
    try:
        return bool(mw and mw.pm and mw.pm.night_mode())
    except Exception:
        return False


def _anki_today() -> date:
    if statistics_widget is not None:
        try:
            return statistics_widget.anki_today()
        except Exception:
            pass
    try:
        rollover = int(mw.col.get_config("rollover", 4) or 4) if (mw and mw.col) else 4
    except Exception:
        rollover = 4
    return (datetime.now() - timedelta(hours=rollover)).date()


def _fetch_heatmap_data() -> Dict[str, Any]:
    now = time.monotonic()
    cached = _heatmap_cache.get("data")
    if cached and (now - cached[0]) <= _HEATMAP_CACHE_TTL:
        return cached[1]

    today = _anki_today()
    counts: Dict[str, int] = {}
    if statistics_widget is not None:
        try:
            counts = statistics_widget.get_daily_review_counts(since_days=None) or {}
        except Exception:
            counts = {}

    future: Dict[str, int] = {}
    if mw and mw.col:
        try:
            sched_today = int(getattr(mw.col.sched, "today", 0) or 0)
            if sched_today > 0:
                rows = mw.col.db.all(
                    "SELECT due, COUNT(*) FROM cards "
                    "WHERE queue IN (2, 3) AND due > ? AND due <= ? GROUP BY due",
                    sched_today,
                    sched_today + 120,
                )
                for due_val, cnt in rows:
                    delta = int(due_val) - sched_today
                    if 1 <= delta <= 120:
                        d_str = (today + timedelta(days=delta)).isoformat()
                        future[d_str] = int(cnt or 0)
        except Exception:
            future = {}

    active_dates = sorted(
        date.fromisoformat(k) for k, v in counts.items() if int(v or 0) > 0
    )
    total_reviews = sum(int(v or 0) for v in counts.values())
    longest_streak = 0
    current_streak = 0
    if active_dates:
        run = 1
        longest_streak = 1
        for i in range(1, len(active_dates)):
            if (active_dates[i] - active_dates[i - 1]).days == 1:
                run += 1
                if run > longest_streak:
                    longest_streak = run
            else:
                run = 1

        last_d = active_dates[-1]
        if (today - last_d).days <= 1:
            current_streak = 1
            for i in range(len(active_dates) - 2, -1, -1):
                if (active_dates[i + 1] - active_dates[i]).days == 1:
                    current_streak += 1
                else:
                    break

    first_day = active_dates[0] if active_dates else today
    span_days = max(1, (today - first_day).days + 1)
    days_learned_pct = round(min(100.0, (len(active_dates) / span_days) * 100.0))
    daily_avg = round(total_reviews / span_days) if active_dates else 0

    years = sorted({d.year for d in active_dates} | {today.year})
    payload = {
        "today": today.isoformat(),
        "counts": {k: int(v) for k, v in counts.items() if int(v or 0) > 0},
        "future": future,
        "years": years,
        "stats": {
            "dailyAvg": daily_avg,
            "daysLearned": days_learned_pct,
            "longestStreak": longest_streak,
            "currentStreak": current_streak,
        },
    }
    _heatmap_cache["data"] = (now, payload)
    return payload


def _accent_for_settings(settings: Optional[Dict[str, Any]], night: bool) -> str:
    cfg = settings or {}
    color_mode = str(cfg.get("heatmap_color_mode", "atmosphere") or "atmosphere")
    fixed_accents = {
        "olive": ("#4F7E3D", "#78B362"),
        "cobalt": ("#0071D3", "#4FACFE"),
        "amber": ("#B56947", "#D99473"),
    }
    if color_mode in fixed_accents:
        return fixed_accents[color_mode][1 if night else 0]
    mood = str(cfg.get("mygo_stage_mood", "partita") or "partita")
    mood_accents = {
        "partita": ("#3B7A57", "#74B891"),
        "forest": ("#4A8664", "#72B88E"),
        "cassette": ("#B56947", "#D99473"),
        "still": ("#4E7D63", "#7AB896"),
    }
    if bool(cfg.get("mygo_stage_enabled", True)) and mood in mood_accents:
        return mood_accents[mood][1 if night else 0]
    pal = _palette(night)
    return pal.get("blue_bright" if night else "blue", "#3B7A57")


def render_native_heatmap_html(
    settings: Optional[Dict[str, Any]] = None,
    payload_override: Optional[Dict[str, Any]] = None,
) -> str:
    """Render the lightweight atmosphere-adaptive Review Heatmap HTML block."""
    cfg = settings or {}
    zh = is_zh_lang(cfg)
    night = _is_night_mode()
    accent = _accent_for_settings(cfg, night)
    pal = _palette(night)
    payload = payload_override if payload_override is not None else _fetch_heatmap_data()
    stats = payload.get("stats") or {}

    lbl_avg = f'日均复习 <b>{int(stats.get("dailyAvg", 0))}</b> 张' if zh else f'Daily average: <b>{int(stats.get("dailyAvg", 0))} cards</b>'
    lbl_pct = f'学习天数占比 <b>{int(stats.get("daysLearned", 0))}%</b>' if zh else f'Days learned: <b>{int(stats.get("daysLearned", 0))}%</b>'
    lbl_long = f'最长连续 <b>{int(stats.get("longestStreak", 0))}</b> 天' if zh else f'Longest streak: <b>{int(stats.get("longestStreak", 0))} days</b>'
    lbl_cur = f'当前连续 <b>{int(stats.get("currentStreak", 0))}</b> 天' if zh else f'Current streak: <b>{int(stats.get("currentStreak", 0))} days</b>'

    months_json = json.dumps(
        ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"]
        if zh else
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        ensure_ascii=False,
    )
    weekdays_json = json.dumps(
        ["一", "", "三", "", "五", "", "日"] if zh else ["M", "", "W", "", "F", "", "S"],
        ensure_ascii=False,
    )
    default_view = str(cfg.get("heatmap_default_view", "rolling") or "rolling")
    if default_view not in ("rolling", "year"):
        default_view = "rolling"
    show_future = bool(cfg.get("heatmap_show_future", True))

    i18n_json = json.dumps({
        "zh": zh,
        "defaultView": default_view,
        "showFuture": show_future,
        "rolling": "近一年" if zh else "Rolling 12m",
        "cards": "张" if zh else "cards",
        "reviewed": "复习" if zh else "Reviewed",
        "due": "预计待复习" if zh else "Due",
        "noReview": "无复习记录" if zh else "No reviews",
        "today": "今天" if zh else "Today",
        "prev": "上一年" if zh else "Previous year",
        "next": "下一年" if zh else "Next year",
        "reset": "回到最近一年" if zh else "Reset to current",
    }, ensure_ascii=False)
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    border_col = pal.get("grey_light", "rgba(0,0,0,0.08)")
    muted_col = pal.get("text_muted", "#6e716b")

    return f"""
<style id="sp-native-heatmap-style">
#sp-native-heatmap {{
  --hm-accent: {accent};
  --hm-empty: rgba(120, 125, 120, 0.13);
  --hm-l1: color-mix(in srgb, var(--hm-accent) 26%, transparent);
  --hm-l2: color-mix(in srgb, var(--hm-accent) 48%, transparent);
  --hm-l3: color-mix(in srgb, var(--hm-accent) 72%, transparent);
  --hm-l4: var(--hm-accent);
  --hm-future: rgba(120, 125, 120, 0.22);
  --hm-border: {border_col};
  --hm-muted: {muted_col};
  max-width: 920px;
  margin: 8px auto 6px;
  padding: 6px 12px 4px;
  box-sizing: border-box;
  text-align: center;
  user-select: none;
  font-family: inherit;
}}
body.night_mode #sp-native-heatmap,
body.nightMode #sp-native-heatmap {{
  --hm-empty: rgba(255, 255, 255, 0.08);
  --hm-future: rgba(255, 255, 255, 0.16);
}}
.sp-hm-top {{
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-bottom: 6px;
  font-size: 12px;
  color: var(--hm-muted);
}}
.sp-hm-btn {{
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid transparent;
  background: transparent;
  color: var(--hm-muted);
  width: 22px;
  height: 22px;
  border-radius: 999px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  line-height: 1;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}}
.sp-hm-btn:hover:not(:disabled) {{
  background: rgba(125, 130, 125, 0.14);
  color: var(--text-color, inherit);
}}
.sp-hm-btn:disabled {{
  opacity: 0.32;
  cursor: default;
}}
.sp-hm-year-pill {{
  font-size: 11.5px;
  font-weight: 560;
  color: var(--text-color, inherit);
  opacity: 0.78;
  min-width: 58px;
  text-align: center;
  letter-spacing: 0.02em;
}}
.sp-hm-scroll {{
  overflow-x: auto;
  overflow-y: hidden;
  padding: 2px 0 4px;
}}
.sp-hm-grid-wrap {{
  display: inline-flex;
  align-items: flex-start;
  gap: 6px;
}}
.sp-hm-wk {{
  display: grid;
  grid-template-rows: repeat(7, 10px);
  gap: 2.5px;
  padding-top: 1px;
  font-size: 9px;
  line-height: 10px;
  color: var(--hm-muted);
  opacity: 0.8;
  text-align: right;
  min-width: 12px;
}}
.sp-hm-months {{
  display: flex;
  align-items: flex-start;
  gap: 6px;
}}
.sp-hm-month {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}}
.sp-hm-cols {{
  display: flex;
  gap: 2.5px;
}}
.sp-hm-col {{
  display: grid;
  grid-template-rows: repeat(7, 10px);
  gap: 2.5px;
}}
.sp-hm-cell {{
  width: 10px;
  height: 10px;
  border-radius: 2.2px;
  box-sizing: border-box;
  background: var(--hm-empty);
  transition: transform 0.1s ease, outline-color 0.1s ease;
}}
.sp-hm-cell.is-pad {{
  background: transparent !important;
  pointer-events: none;
}}
.sp-hm-cell.lvl-1 {{ background: var(--hm-l1); }}
.sp-hm-cell.lvl-2 {{ background: var(--hm-l2); }}
.sp-hm-cell.lvl-3 {{ background: var(--hm-l3); }}
.sp-hm-cell.lvl-4 {{ background: var(--hm-l4); }}
.sp-hm-cell.is-future {{
  background: transparent;
  border: 1px dashed var(--hm-future);
}}
.sp-hm-cell.is-future.has-due {{
  background: color-mix(in srgb, var(--hm-accent) 16%, transparent);
  border: 1px solid color-mix(in srgb, var(--hm-accent) 36%, transparent);
}}
.sp-hm-cell.is-today {{
  outline: 1.5px solid var(--text-color, #2c2823);
  outline-offset: 0.5px;
}}
.sp-hm-cell:not(.is-pad):hover {{
  transform: scale(1.22);
  outline: 1.5px solid var(--hm-accent);
  outline-offset: 0.5px;
}}
.sp-hm-mlabel {{
  font-size: 10px;
  color: var(--hm-muted);
  opacity: 0.85;
  line-height: 1.2;
}}
.sp-hm-stats {{
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px 16px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--hm-muted);
}}
.sp-hm-stats b {{
  color: var(--hm-accent);
  font-weight: 600;
}}
#sp-hm-tip {{
  position: fixed;
  z-index: 99999;
  pointer-events: none;
  padding: 5px 9px;
  border-radius: 7px;
  font-size: 11.5px;
  line-height: 1.35;
  color: #f6f4ef;
  background: rgba(28, 29, 27, 0.92);
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22);
  white-space: nowrap;
  opacity: 0;
  transform: translate(-50%, -100%);
  transition: opacity 0.1s ease;
}}
body.night_mode #sp-hm-tip,
body.nightMode #sp-hm-tip {{
  color: #1c1d1b;
  background: rgba(236, 235, 230, 0.95);
}}
@media (max-height: 700px) {{
  #sp-native-heatmap {{ zoom: 0.90; }}
}}
</style>
<div id="sp-native-heatmap" aria-label="Review Heatmap">
  <div class="sp-hm-top">
    <button type="button" class="sp-hm-btn" id="sp-hm-prev" title="{escape('上一年' if zh else 'Previous year')}">&#8249;</button>
    <button type="button" class="sp-hm-btn" id="sp-hm-reset" title="{escape('回到最近一年' if zh else 'Current view')}">&#9675;</button>
    <button type="button" class="sp-hm-btn" id="sp-hm-next" title="{escape('下一年' if zh else 'Next year')}">&#8250;</button>
    <span class="sp-hm-year-pill" id="sp-hm-year-lbl"></span>
  </div>
  <div class="sp-hm-scroll">
    <div class="sp-hm-grid-wrap">
      <div class="sp-hm-wk" id="sp-hm-wk"></div>
      <div class="sp-hm-months" id="sp-hm-months"></div>
    </div>
  </div>
  <div class="sp-hm-stats">
    <span>{lbl_avg}</span>
    <span>{lbl_pct}</span>
    <span>{lbl_long}</span>
    <span>{lbl_cur}</span>
  </div>
</div>
<div id="sp-hm-tip"></div>
<script>
(() => {{
  const DATA = {data_json};
  const MONTHS = {months_json};
  const WK = {weekdays_json};
  const I18N = {i18n_json};

  const root = document.getElementById("sp-native-heatmap");
  if (!root) return;
  const monthsEl = document.getElementById("sp-hm-months");
  const wkEl = document.getElementById("sp-hm-wk");
  const yearLbl = document.getElementById("sp-hm-year-lbl");
  const prevBtn = document.getElementById("sp-hm-prev");
  const nextBtn = document.getElementById("sp-hm-next");
  const resetBtn = document.getElementById("sp-hm-reset");
  const tipEl = document.getElementById("sp-hm-tip");

  wkEl.innerHTML = WK.map((w) => `<span>${{w}}</span>`).join("");

  const todayIso = DATA.today;
  const [tY, tM, tD] = todayIso.split("-").map(Number);
  const years = Array.isArray(DATA.years) && DATA.years.length ? DATA.years : [tY];
  let mode = I18N.defaultView === "year" ? "year" : "rolling";
  let selectedYear = tY;

  const iso = (d) => {{
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${{y}}-${{m}}-${{day}}`;
  }};

  const mondayIndex = (d) => (d.getDay() + 6) % 7;

  const computeThresholds = (vals) => {{
    const pos = vals.filter((v) => v > 0).sort((a, b) => a - b);
    if (!pos.length) return [1, 10, 30, 60];
    const q = (p) => pos[Math.min(pos.length - 1, Math.floor(pos.length * p))];
    return [1, Math.max(2, q(0.25)), Math.max(4, q(0.55)), Math.max(8, q(0.82))];
  }};

  const levelFor = (cnt, th) => {{
    if (!cnt || cnt <= 0) return 0;
    if (cnt >= th[3]) return 4;
    if (cnt >= th[2]) return 3;
    if (cnt >= th[1]) return 2;
    return 1;
  }};

  const monthBlocksForRange = () => {{
    const blocks = [];
    if (mode === "rolling") {{
      const endOffset = I18N.showFuture ? 3 : 0;
      const startOffset = endOffset - 12;
      for (let off = startOffset; off <= endOffset; off++) {{
        const first = new Date(tY, tM - 1 + off, 1);
        blocks.push({{ year: first.getFullYear(), month: first.getMonth() }});
      }}
      yearLbl.textContent = I18N.rolling;
    }} else {{
      for (let m = 0; m < 12; m++) {{
        blocks.push({{ year: selectedYear, month: m }});
      }}
      yearLbl.textContent = String(selectedYear);
    }}
    return blocks;
  }};

  const render = () => {{
    const th = computeThresholds(Object.values(DATA.counts || {{}}));
    const blocks = monthBlocksForRange();
    monthsEl.innerHTML = "";

    blocks.forEach((blk) => {{
      const first = new Date(blk.year, blk.month, 1);
      const last = new Date(blk.year, blk.month + 1, 0);
      const lead = mondayIndex(first);
      const totalDays = last.getDate();
      const totalSlots = lead + totalDays;
      const numCols = Math.ceil(totalSlots / 7);

      const mDiv = document.createElement("div");
      mDiv.className = "sp-hm-month";
      const colsDiv = document.createElement("div");
      colsDiv.className = "sp-hm-cols";

      for (let c = 0; c < numCols; c++) {{
        const colDiv = document.createElement("div");
        colDiv.className = "sp-hm-col";
        for (let r = 0; r < 7; r++) {{
          const idx = c * 7 + r;
          const dayNum = idx - lead + 1;
          const cell = document.createElement("div");
          cell.className = "sp-hm-cell";
          if (dayNum < 1 || dayNum > totalDays) {{
            cell.classList.add("is-pad");
          }} else {{
            const dObj = new Date(blk.year, blk.month, dayNum);
            const key = iso(dObj);
            const cnt = Number((DATA.counts && DATA.counts[key]) || 0);
            const due = Number((DATA.future && DATA.future[key]) || 0);
            const isFuture = key > todayIso;
            if (isFuture) {{
              if (I18N.showFuture) {{
                cell.classList.add("is-future");
                if (due > 0) cell.classList.add("has-due");
              }} else {{
                cell.classList.add("is-pad");
              }}
            }} else {{
              const lv = levelFor(cnt, th);
              if (lv > 0) cell.classList.add("lvl-" + lv);
            }}
            if (key === todayIso) cell.classList.add("is-today");
            cell.dataset.date = key;
            cell.dataset.cnt = String(cnt);
            cell.dataset.due = String(due);
            cell.dataset.future = isFuture ? "1" : "0";
          }}
          colDiv.appendChild(cell);
        }}
        colsDiv.appendChild(colDiv);
      }}

      const lbl = document.createElement("div");
      lbl.className = "sp-hm-mlabel";
      const mName = MONTHS[blk.month];
      const yrShort = String(blk.year).slice(-2);
      lbl.textContent = (blk.month === 0 || blk === blocks[0]) ? `${{mName}} '${{yrShort}}` : mName;

      mDiv.appendChild(colsDiv);
      mDiv.appendChild(lbl);
      monthsEl.appendChild(mDiv);
    }});

    const minYear = years[0];
    const maxYear = Math.max(tY, years[years.length - 1]);
    prevBtn.disabled = (mode === "year" && selectedYear <= minYear);
    nextBtn.disabled = (mode === "rolling" || selectedYear >= maxYear);
  }};

  prevBtn.addEventListener("click", () => {{
    if (mode === "rolling") {{
      mode = "year";
      selectedYear = tY;
    }} else if (selectedYear > years[0]) {{
      selectedYear -= 1;
    }}
    render();
  }});

  nextBtn.addEventListener("click", () => {{
    if (mode === "year") {{
      if (selectedYear < Math.max(tY, years[years.length - 1])) {{
        selectedYear += 1;
      }} else {{
        mode = "rolling";
      }}
      render();
    }}
  }});

  resetBtn.addEventListener("click", () => {{
    mode = "rolling";
    selectedYear = tY;
    render();
  }});

  monthsEl.addEventListener("mousemove", (ev) => {{
    const cell = ev.target && ev.target.closest ? ev.target.closest(".sp-hm-cell:not(.is-pad)") : null;
    if (!cell) {{
      tipEl.style.opacity = "0";
      return;
    }}
    const d = cell.dataset.date || "";
    const cnt = Number(cell.dataset.cnt || 0);
    const due = Number(cell.dataset.due || 0);
    const isFut = cell.dataset.future === "1";
    let msg = "";
    if (isFut) {{
      msg = due > 0 ? `${{d}} · ${{I18N.due}} ${{due}} ${{I18N.cards}}` : `${{d}} · ${{I18N.noReview}}`;
    }} else if (cnt > 0) {{
      msg = `${{d}} · ${{I18N.reviewed}} ${{cnt}} ${{I18N.cards}}`;
    }} else {{
      msg = `${{d}} · ${{I18N.noReview}}`;
    }}
    if (d === todayIso) msg += ` (${{I18N.today}})`;
    tipEl.textContent = msg;
    const r = cell.getBoundingClientRect();
    tipEl.style.left = `${{r.left + r.width / 2}}px`;
    tipEl.style.top = `${{r.top - 6}}px`;
    tipEl.style.opacity = "1";
  }});

  monthsEl.addEventListener("mouseleave", () => {{
    tipEl.style.opacity = "0";
  }});

  render();
}})();
</script>
"""
