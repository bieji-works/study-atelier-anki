# -*- coding: utf-8 -*-
"""
Enhanced Deck Tree (integrated from Enhance Main Window for Anki 26.x / PyQt6)
==============================================================================

Provides customizable multi-column deck statistics, preset name column,
empty/marked deck highlights, column drag-reordering, and header context menu
without the legacy split(':') / PyQt5 exec_() / stale-cache bugs.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from aqt import gui_hooks, mw
    from aqt.deckbrowser import DeckBrowser
    from aqt.qt import QAction, QCursor, QMenu
except Exception:
    gui_hooks = mw = None  # type: ignore
    DeckBrowser = None  # type: ignore
    QAction = QCursor = QMenu = None  # type: ignore

from .locales import _, get_effective_language

QUEUE_SCHED_BURIED = -3
QUEUE_USER_BURIED = -2
QUEUE_SUSPENDED = -1
QUEUE_NEW_CRAM = 0
QUEUE_LRN = 1
QUEUE_REV = 2
QUEUE_DAY_LRN = 3

DEFAULT_COLUMNS: List[Dict[str, Any]] = [
    {"name": "today", "header": "Today", "description": "Total cards to see today (new + learning + due)", "color": "red", "overlay": "New + Learning + Due", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "unseen new", "header": "New", "description": "New cards today followed by remaining unseen cards", "color": None, "overlay": "New today (+remaining unseen)", "present": True, "absolute": True, "percent": False, "subdeck": True},
    {"name": "cards seen today", "header": "Due (Seen)", "description": "Non-new cards to see today", "color": "red", "overlay": "Cards in learning + due reviews today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning card", "header": "Learning", "description": "All cards currently in learning", "color": None, "overlay": "Learning cards (now and later)", "present": True, "absolute": True, "percent": False, "subdeck": True},
    {"name": "review due", "header": "Due", "description": "Review cards due today", "color": "green", "overlay": "Review cards due today", "present": True, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning later", "header": "Learn Later", "description": "Learning cards due later", "color": None, "overlay": "Learning cards due later", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning all", "header": "Learn All", "description": "Learning cards due now and later", "color": None, "overlay": "Learning due now (+later)", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning now", "header": "Learn Now", "description": "Learning cards due right now", "color": None, "overlay": "Learning cards due now", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning today", "header": "Learn Today", "description": "Learning cards due today", "color": None, "overlay": "Learning cards due today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning future", "header": "Learn Future", "description": "Learning cards due on future days", "color": None, "overlay": "Learning cards due future days", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning repetition", "header": "Learn Reps", "description": "Total learning repetitions remaining", "color": None, "overlay": "Remaining learning repetitions", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "learning today repetition", "header": "Today Reps", "description": "Learning repetitions due today", "color": None, "overlay": "Learning repetitions today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "new today", "header": "New Today", "description": "New cards allowed today", "color": None, "overlay": "New cards today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "unseen", "header": "Unseen", "description": "All unseen cards in the deck", "color": None, "overlay": "All unseen cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "unseen later", "header": "Unseen Later", "description": "Unseen cards not shown today", "color": None, "overlay": "Remaining unseen cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "review today", "header": "Due Today", "description": "Review cards to see today", "color": "green", "overlay": "Review cards capped for today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "review", "header": "Due/Later", "description": "Reviews today (+backlog)", "color": "green", "overlay": "Due today (+due backlog)", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "buried", "header": "Buried", "description": "Buried cards", "color": None, "overlay": "Buried cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "suspended", "header": "Suspended", "description": "Suspended cards", "color": None, "overlay": "Suspended cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "buried/suspended", "header": "Suspended", "description": "Buried / Suspended cards", "color": None, "overlay": "Buried / Suspended cards", "present": True, "absolute": True, "percent": False, "subdeck": True},
    {"name": "cards", "header": "Total", "description": "Total cards in the deck", "color": None, "overlay": "Total cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "notes/cards", "header": "Notes/Cards", "description": "Total notes and cards", "color": None, "overlay": "Notes / Cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "notes", "header": "Notes", "description": "Total notes", "color": None, "overlay": "Total notes", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "mature/young", "header": "Mature/Young", "description": "Reviewed cards >=21d / <21d", "color": None, "overlay": "Mature / Young cards", "present": True, "absolute": True, "percent": False, "subdeck": True},
    {"name": "undue", "header": "Undue", "description": "Reviewed cards not yet due", "color": None, "overlay": "Undue cards", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "mature", "header": "Mature", "description": "Cards with interval ≥ 21 days", "color": None, "overlay": "Mature cards (≥ 21 days)", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "young", "header": "Young", "description": "Cards with interval < 21 days", "color": None, "overlay": "Young cards (< 21 days)", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "marked", "header": "Marked", "description": "Marked notes", "color": "purple", "overlay": "Marked notes", "present": False, "absolute": True, "percent": True, "subdeck": True},
    {"name": "leech", "header": "Leech", "description": "Notes with leech tag", "color": "purple", "overlay": "Leech notes", "present": False, "absolute": True, "percent": True, "subdeck": True},
    {"name": "reviewed today", "header": "Reviewed Today", "description": "Cards reviewed today", "color": "magenta", "overlay": "Reviewed today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "repeated today", "header": "Reps Today", "description": "Review actions done today", "color": "magenta", "overlay": "Repetitions done today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "reviewed today/repeated today", "header": "Done Today", "description": "Reviewed / Repeated today", "color": "magenta", "overlay": "Cards reviewed / Reps today", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "repeated", "header": "All Reps", "description": "All-time repetitions", "color": None, "overlay": "Total repetitions", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "bar", "header": "Today Bar", "description": "Today's progress breakdown", "names": ["review today", "learning card", "new today", "reviewed today"], "overlay": None, "present": False, "subdeck": True},
    {"name": "bar", "header": "Total Bar", "description": "Deck card maturity distribution", "names": ["mature", "young", "learning card", "unseen", "buried", "suspended"], "overlay": None, "present": False, "subdeck": True},
    {"name": "due tomorrow", "header": "Tomorrow", "description": "Cards due tomorrow", "color": "green", "overlay": "Cards due tomorrow", "present": False, "absolute": True, "percent": False, "subdeck": True},
    {"name": "flags", "header": "Flags", "description": "Flagged cards 1-4", "color": None, "overlay": "Flags 1 / 2 / 3 / 4", "present": False, "absolute": True, "percent": False, "subdeck": True},
]

DEFAULT_CONFIG: Dict[str, Any] = {
    "columns": copy.deepcopy(DEFAULT_COLUMNS),
    "hide values of parent decks": False,
    "hide values of parent decks when subdecks are shown": False,
    "default column color": "grey",
    "option": True,
    "cap value": None,
    "color empty": "red",
    "color empty descendant": "green",
    "marked background color": "powderblue",
    "ended marked background color": "yellow",
    "end symbol": ";",
    "book symbol": "{",
    "given up symbol": "/",
    "pause symbol": "=",
    "do color marked": True,
    "do color empty": True,
    "dot in numbers": True,
    "color zero": False,
}

_COLOR_MAP: Dict[str, str] = {
    "learning": "#E67E22",
    "unseen": "#7F8C8D",
    "new": "#4E8FC7",
    "suspend": "#95A5A6",
    "young": "#559B6C",
    "mature": "#2F6E44",
    "buried": "#95A5A6",
    "repeated": "#9B59B6",
}

_DEFAULT_HEADERS: Dict[str, str] = {
    "cards seen today": "Due (Seen)",
    "learning card": "Learning",
    "learning later": "Learn Later",
    "learning now": "Learn Now",
    "learning today": "Learn Today",
    "learning all": "Learn All",
    "review due": "Due",
    "due tomorrow": "Tomorrow",
    "review today": "Due Today",
    "review": "Due/Later",
    "unseen": "Unseen",
    "unseen later": "Unseen Later",
    "review later": "Review Later",
    "reviewed today": "Reviewed",
    "reviewed today/repeated today": "Reviewed/Reps",
    "repeated today": "Reps Today",
    "repeated": "Reps",
    "new": "New",
    "unseen new": "New",
    "buried": "Buried",
    "buried/suspended": "Suspended",
    "suspended": "Suspended",
    "cards": "Total",
    "notes/cards": "Notes/Cards",
    "notes": "Notes",
    "new today": "New Today",
    "today": "Today",
    "undue": "Undue",
    "mature": "Mature",
    "mature/young": "Mature/Young",
    "young": "Young",
    "marked": "Marked",
    "leech": "Leech",
    "bar": "Progress",
    "flags": "Flags",
    "all flags": "Flags",
}

_DEFAULT_OVERLAYS: Dict[str, str] = {
    "cards seen today": "Cards seen today (excluding new)",
    "learning card": "Cards currently in learning",
    "learning later": "Learning cards due later",
    "learning now": "Learning cards due now",
    "learning today": "Learning cards due today",
    "learning all": "Learning cards due now (+later)",
    "review due": "Review cards due today",
    "due tomorrow": "Review cards due tomorrow",
    "review today": "Review cards to see today",
    "review": "Review cards due today (+later)",
    "unseen": "Cards never answered",
    "unseen later": "Unseen cards not shown today",
    "review later": "Backlog review cards beyond today's limit",
    "reviewed today": "Cards reviewed today",
    "reviewed today/repeated today": "Cards reviewed / Repetitions today",
    "repeated today": "Repetitions done today",
    "repeated": "All-time repetitions",
    "new": "New cards today",
    "unseen new": "New cards today (+unseen backlog)",
    "buried": "Buried cards",
    "buried/suspended": "Buried / Suspended cards",
    "suspended": "Suspended cards",
    "cards": "Total cards in deck",
    "notes/cards": "Notes / Cards in deck",
    "notes": "Total notes in deck",
    "today": "Total cards to see today",
    "undue": "Reviewed cards not yet due",
    "mature/young": "Mature (>=21d) / Young (<21d)",
    "mature": "Mature cards (interval ≥ 21d)",
    "young": "Young cards (interval < 21d)",
    "marked": "Marked notes",
    "leech": "Notes with leech cards",
    "new today": "New cards allowed today",
    "bar": "",
    "flags": "Flagged cards 1-4",
    "all flags": "All flagged cards 0-4",
}

_CSS = """
th.edt-th {
  padding-left: 12px;
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
  font-size: 11.5px;
  font-weight: 600;
  opacity: 0.72;
}
th.edt-th a { text-decoration: none; color: inherit; }
th.edt-th a:hover { opacity: 1; text-decoration: underline; }
.edt-num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  padding-left: 10px;
}
.edt-tip { position: relative; }
.edt-tip .edt-tiptext {
  visibility: hidden;
  opacity: 0;
  pointer-events: none;
  position: absolute;
  bottom: 105%;
  right: 0;
  z-index: 40;
  min-width: 140px;
  max-width: 240px;
  white-space: normal;
  padding: 6px 10px;
  border-radius: 9px;
  font-size: 11px;
  line-height: 1.35;
  text-align: left;
  color: #1F211E;
  background: rgba(252, 250, 245, 0.94);
  border: 1px solid rgba(154, 146, 130, 0.30);
  box-shadow: 0 8px 20px -6px rgba(30, 34, 28, 0.22);
  transition: opacity 0.14s ease;
}
html.night-mode .edt-tip .edt-tiptext,
body.nightMode .edt-tip .edt-tiptext,
body.night_mode .edt-tip .edt-tiptext {
  color: #ECEBE6;
  background: rgba(24, 27, 36, 0.94);
  border-color: rgba(255, 255, 255, 0.14);
  box-shadow: 0 10px 26px -6px rgba(0, 0, 0, 0.72);
}
.edt-tip:hover .edt-tiptext { visibility: visible; opacity: 1; }
.openDeck .edt-num { visibility: hidden; }
.edt-opt-name {
  font-size: 11.5px;
  opacity: 0.72;
  white-space: nowrap;
  padding-left: 8px;
}
.edt-progress {
  position: relative;
  display: inline-block;
  width: 96px;
  height: 11px;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(140, 134, 120, 0.16);
  vertical-align: middle;
}
.edt-bar { position: absolute; top: 0; height: 100%; }
"""

_JS = """
(function() {
  function initEdtDrag() {
    if (!window.$ || !$.fn || !$.fn.draggable || !$.fn.droppable) return;
    try {
      $('tr.deck').not('.ui-draggable').draggable({
        scroll: false,
        helper: function() { return $(this).clone(false); },
        delay: 200,
        opacity: 0.7
      });
      $('th.edt-th').not('.ui-draggable').draggable({
        scroll: false,
        helper: function() { return $(this).clone(false); },
        delay: 200,
        opacity: 0.7
      });
      $('tr.deck').not('.ui-droppable').droppable({
        drop: function(ev, ui) {
          var d = ui.draggable.attr('id');
          var o = $(this).attr('id') || '';
          if (d) pycmd('drag:' + d + ',' + o);
        },
        hoverClass: 'drag-hover'
      });
      $('th.edt-th').not('.ui-droppable').droppable({
        drop: function(ev, ui) {
          var d = ui.draggable.attr('colpos');
          var o = $(this).attr('colpos') || '';
          if (d !== undefined && o !== '') pycmd('dragColumn:' + d + ',' + o);
        },
        hoverClass: 'drag-hover'
      });
      $('tr.top-level-drag-row').not('.ui-droppable').droppable({
        drop: function(ev, ui) {
          var d = ui.draggable.attr('id');
          var o = $(this).attr('id') || '';
          if (d) pycmd('drag:' + d + ',' + o);
        },
        hoverClass: 'drag-hover'
      });
    } catch (e) {}
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initEdtDrag);
  } else {
    initEdtDrag();
  }
})();
"""

_config: Optional[Dict[str, Any]] = None
_by_name: Optional[Dict[str, Dict[str, Any]]] = None
_values: Dict[str, Dict[int, int]] = {}
_times: Dict[int, Optional[int]] = {}

_installed: bool = False
_hook_attached: bool = False
_settings_getter: Callable[[], Dict[str, Any]] = lambda: {}
_orig_render_deck_tree: Optional[Any] = None
_orig_link_handler: Optional[Any] = None


def _config_path() -> Optional[str]:
    if mw is None or getattr(mw, "pm", None) is None:
        return None
    try:
        folder = mw.pm.profileFolder()
    except Exception:
        return None
    if not folder:
        return None
    return os.path.join(folder, "SynapsePro_Data", "enhanced_deck_tree.json")


def clear_cache() -> None:
    global _config, _by_name, _values, _times
    _config = None
    _by_name = None
    _values = {}
    _times = {}


def reload_config() -> Dict[str, Any]:
    clear_cache()
    return load_config()


def load_config() -> Dict[str, Any]:
    global _config, _by_name
    if _config is not None:
        return _config
    merged = copy.deepcopy(DEFAULT_CONFIG)
    path = _config_path()
    if path and os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k == "columns" and isinstance(v, list):
                        merged["columns"] = copy.deepcopy(v)
                    else:
                        merged[k] = v
        except Exception as exc:
            print(f"SynapsePro: could not read enhanced_deck_tree.json: {exc}")
    _config = merged
    _by_name = {c.get("name", ""): c for c in merged.get("columns", []) if isinstance(c, dict) and "name" in c}
    return _config


def save_config() -> None:
    cfg = load_config()
    path = _config_path()
    if not path:
        return
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as exc:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        print(f"SynapsePro: could not save enhanced_deck_tree.json: {exc}")


def get_option(key: str, default: Any = None) -> Any:
    return load_config().get(key, default)


def _get_col_conf(name: str) -> Optional[Dict[str, Any]]:
    global _by_name
    load_config()
    return (_by_name or {}).get(name)


def _cond_str(cond: Any, text: Optional[Any] = None, parenthesis: bool = False) -> str:
    if not cond:
        return ""
    res = str(text if text is not None else cond)
    return f"(+{res})" if parenthesis else res


def _now_later(first: Any, second: Any = None) -> str:
    return _cond_str(first) + _cond_str(second, parenthesis=True)


_ZH_HEADERS_BY_NAME: Dict[str, str] = {
    "today": "今日",
    "unseen new": "新卡",
    "cards seen today": "今日待复习",
    "learning card": "学习中",
    "review due": "到期",
    "learning later": "稍后学习",
    "learning all": "全部学习",
    "learning now": "即刻学习",
    "learning today": "今日学习",
    "learning future": "后续学习",
    "learning repetition": "学习次数",
    "learning today repetition": "今日学习次",
    "new today": "今日新卡",
    "new": "今日新卡",
    "unseen": "全部未看",
    "unseen later": "剩余未看",
    "review today": "今日到期",
    "review": "到期/积压",
    "review later": "积压待审",
    "buried": "已搁置",
    "suspended": "已暂停",
    "buried/suspended": "搁置/暂停",
    "cards": "总卡片",
    "notes/cards": "笔记/卡片",
    "notes": "总笔记",
    "mature/young": "熟卡/巩固",
    "undue": "未到期",
    "mature": "熟卡",
    "young": "巩固中",
    "marked": "已标记",
    "leech": "难点卡",
    "reviewed today": "今日已复习",
    "repeated today": "今日复习次",
    "reviewed today/repeated today": "今日复习/次",
    "repeated": "总复习次",
    "due tomorrow": "明日到期",
    "flags": "旗标",
    "all flags": "旗标",
    "bar": "进度",
}

_ZH_HEADERS_BY_EN: Dict[str, str] = {
    "today": "今日",
    "new": "新卡",
    "due (seen)": "今日待复习",
    "learning": "学习中",
    "due": "到期",
    "learn later": "稍后学习",
    "learn all": "全部学习",
    "learn now": "即刻学习",
    "learn today": "今日学习",
    "learn future": "后续学习",
    "learn reps": "学习次数",
    "today reps": "今日学习次",
    "new today": "今日新卡",
    "unseen": "全部未看",
    "unseen later": "剩余未看",
    "due today": "今日到期",
    "due/later": "到期/积压",
    "review later": "积压待审",
    "buried": "已搁置",
    "suspended": "搁置/暂停",
    "total": "总卡片",
    "notes/cards": "笔记/卡片",
    "notes": "总笔记",
    "mature/young": "熟卡/巩固",
    "undue": "未到期",
    "mature": "熟卡",
    "young": "巩固中",
    "marked": "已标记",
    "leech": "难点卡",
    "reviewed": "今日已复习",
    "reviewed today": "今日已复习",
    "reps today": "今日复习次",
    "done today": "今日复习/次",
    "reviewed/reps": "今日复习/次",
    "all reps": "总复习次",
    "reps": "总复习次",
    "today bar": "今日进度",
    "today": "今日进度",
    "total bar": "总进度",
    "tomorrow": "明日到期",
    "flags": "旗标",
    "progress": "进度",
}

_ZH_OVERLAYS_BY_NAME: Dict[str, str] = {
    "today": "今日需查看的卡片总数（新卡+学习中+到期）",
    "unseen new": "今日新卡与剩余未学习卡片数",
    "cards seen today": "今日非新卡复习数（学习中+到期）",
    "learning card": "当前正在学习中的卡片（即刻+稍后）",
    "review due": "今日到期的复习卡片（不含学习中）",
    "learning later": "稍后需要再次复习的学习卡",
    "learning all": "当前到期及稍后到期的全部学习卡",
    "learning now": "现在立即要看的学习中卡片",
    "learning today": "今天内到期的学习中卡片",
    "learning future": "未来几天到期的学习中卡片",
    "learning repetition": "学习中卡片剩余总复习次数",
    "learning today repetition": "今天内学习卡的剩余复习次数",
    "new today": "今天安排的新卡片数",
    "unseen": "从未学习过的新卡片总数",
    "unseen later": "今日限额之后剩余的新卡数",
    "review today": "今日限额内的到期复习卡",
    "review": "今日复习卡（+积压待复习卡）",
    "buried": "已搁置的卡片数",
    "suspended": "已暂停的卡片数",
    "buried/suspended": "已搁置 / 已暂停卡片数",
    "cards": "该牌组卡片总数",
    "notes/cards": "笔记总数 / 卡片总数",
    "notes": "该牌组笔记总数",
    "mature/young": "熟卡（间隔 ≥ 21 天）/ 巩固中（< 21 天）",
    "undue": "尚未到期的已复习卡片",
    "mature": "熟卡（复习间隔 ≥ 21 天）",
    "young": "巩固中（复习间隔 < 21 天）",
    "marked": "已标记的笔记数",
    "leech": "含难点标签（leech）的笔记数",
    "reviewed today": "今日已完成复习的卡片数",
    "repeated today": "今日累计复习次数",
    "reviewed today/repeated today": "今日已复习卡数 / 今日总次数",
    "repeated": "历史累计总复习次数",
    "due tomorrow": "明日到期的复习卡片数",
    "flags": "1-4 号旗标卡片分布",
    "all flags": "0-4 号旗标卡片分布",
    "bar": "完成进度比例条",
}


def _is_zh() -> bool:
    try:
        return get_effective_language() == "zh"
    except Exception:
        return False


def _header_for(conf: Dict[str, Any]) -> str:
    name = str(conf.get("name", ""))
    raw_hdr = conf.get("header")
    if _is_zh():
        if raw_hdr is None or not str(raw_hdr).strip():
            return _ZH_HEADERS_BY_NAME.get(name, _DEFAULT_HEADERS.get(name, name))
        hdr_str = str(raw_hdr).strip()
        if hdr_str.lower() in _ZH_HEADERS_BY_EN:
            if name in _ZH_HEADERS_BY_NAME and hdr_str.lower() in ("today", "suspended", "new", "due"):
                return _ZH_HEADERS_BY_NAME[name]
            return _ZH_HEADERS_BY_EN[hdr_str.lower()]
        return hdr_str
    if raw_hdr is not None:
        return str(raw_hdr)
    return _DEFAULT_HEADERS.get(name, name)


def _overlay_for(conf: Dict[str, Any]) -> str:
    name = str(conf.get("name", ""))
    overlay = conf.get("overlay")
    if _is_zh() and name in _ZH_OVERLAYS_BY_NAME:
        return _ZH_OVERLAYS_BY_NAME[name]
    if overlay is None:
        return _DEFAULT_OVERLAYS.get(name, "")
    return str(overlay)


def _color_for(conf: Dict[str, Any]) -> str:
    if conf.get("color"):
        return str(conf["color"])
    name = str(conf.get("name", ""))
    for keyword, color in _COLOR_MAP.items():
        if keyword in name:
            return color
    return str(get_option("default column color", "grey") or "grey")


def compute_values(col: Any) -> None:
    global _values
    _values = {}
    now = int(time.time())
    try:
        collapse_time = int(col.get_config("collapseTime", 1200) or 1200)
    except Exception:
        collapse_time = 1200
    cutoff = now + collapse_time
    today = int(getattr(col.sched, "today", 0) or 0)
    tomorrow = today + 1
    day_cutoff = getattr(col.sched, "day_cutoff", None)
    if day_cutoff is None:
        day_cutoff = getattr(col.sched, "dayCutoff", now)
    yesterday_limit = (int(day_cutoff) - 86400) * 1000

    queries: List[Tuple[str, str, str, str]] = [
        (f"flag {i}", f"(flags & 7) == {i}", "", "") for i in range(5)
    ] + [
        ("due tomorrow", f"queue in ({QUEUE_REV},{QUEUE_DAY_LRN}) and due = {tomorrow}", "", ""),
        ("learning now from today", f"queue = {QUEUE_LRN} and due <= {cutoff}", "", ""),
        ("learning today from past", f"queue = {QUEUE_DAY_LRN} and due <= {today}", "", ""),
        ("learning later today", f"queue = {QUEUE_LRN} and due > {cutoff}", "", ""),
        ("learning future", f"queue = {QUEUE_DAY_LRN} and due > {today}", "", ""),
        ("learning today repetition from today", f"queue = {QUEUE_LRN}", "left/1000", ""),
        ("learning today repetition from past", f"queue = {QUEUE_DAY_LRN}", "left/1000", ""),
        ("learning repetition from today", f"queue = {QUEUE_LRN}", "mod%1000", ""),
        ("learning repetition from past", f"queue = {QUEUE_DAY_LRN}", "mod%1000", ""),
        ("review due", f"queue = {QUEUE_REV} and due <= {today}", "", ""),
        ("reviewed today", f"queue = {QUEUE_REV} and due > 0 and due - ivl = {today}", "", ""),
        ("repeated today", f"revlog.id > {yesterday_limit}", "", "revlog inner join cards on revlog.cid = cards.id"),
        ("repeated", "", "", "revlog inner join cards on revlog.cid = cards.id"),
        ("unseen", f"queue = {QUEUE_NEW_CRAM}", "", ""),
        ("buried", f"queue in ({QUEUE_USER_BURIED},{QUEUE_SCHED_BURIED})", "", ""),
        ("suspended", f"queue = {QUEUE_SUSPENDED}", "", ""),
        ("cards", "", "", ""),
        ("undue", f"queue = {QUEUE_REV} and due > {today}", "", ""),
        ("mature", f"queue = {QUEUE_REV} and ivl >= 21", "", ""),
        ("young", f"queue = {QUEUE_REV} and 0 < ivl and ivl < 21", "", ""),
    ]

    for name, condition, addend, table in queries:
        expr = f"sum({addend})" if addend else "count(*)"
        where = f"where {condition}" if condition else ""
        tbl = table or "cards"
        rows = col.db.all(f"select did, {expr} from {tbl} {where} group by did")
        _values[name] = {int(did): int(val or 0) for did, val in rows}


def compute_times(col: Any) -> None:
    global _times
    _times = {}
    rows = col.db.all(
        f"select did, min(case when queue = {QUEUE_LRN} then due else null end) from cards group by did"
    )
    for did, due in rows:
        _times[int(did)] = int(due) if due is not None else None


class _DeckNode:
    def __init__(
        self,
        col: Any,
        old_node: Any,
        ended_parent: bool = False,
        given_up_parent: bool = False,
        pause_parent: bool = False,
    ) -> None:
        self.col = col
        self.style: Dict[str, str] = {}
        self.ended_parent = ended_parent
        self.given_up_parent = given_up_parent
        self.pause_parent = pause_parent

        if hasattr(old_node, "deck_id"):
            self.name = str(old_node.name)
            self.did = int(old_node.deck_id)
            self.due_rev_cards = int(old_node.review_count)
            self.due_lrn_reps = int(old_node.learn_count)
            self.new_cards_today = int(old_node.new_count)
            self.old_children = list(getattr(old_node, "children", []) or [])
        else:
            self.name, did, due_rev, due_lrn, new_cnt, children = old_node
            self.name = str(self.name)
            self.did = int(did)
            self.due_rev_cards = int(due_rev)
            self.due_lrn_reps = int(due_lrn)
            self.new_cards_today = int(new_cnt)
            self.old_children = list(children or [])

        deck = col.decks.get(self.did)
        self.deck: Dict[str, Any] = deck if isinstance(deck, dict) else {"id": self.did, "name": self.name, "collapsed": False, "dyn": 0}

        self.count: Dict[str, Dict[str, Dict[bool, Dict[str, Any]]]] = {
            mode: {kind: {True: {}, False: {}} for kind in ("deck", "subdeck")}
            for mode in ("absolute", "percent", "both")
        }
        self.note_set: Dict[str, Dict[str, set]] = {"deck": {}, "subdeck": {}}
        self.time_due: Dict[str, int] = {"deck": 0, "subdeck": 0}

        self._init_symbols()
        self.children = [
            _DeckNode(col, ch, self.ended, self.given_up, self.pause)
            for ch in self.old_children
        ]
        self._init_deck_level()
        self._init_subdeck()
        self._from_set_to_count()
        self._set_text()

    def _has_sym(self, key: str) -> bool:
        sym = get_option(key)
        return bool(sym) and (str(sym) in self.name)

    def _init_symbols(self) -> None:
        self.ended = self.ended_parent or self._has_sym("end symbol")
        self.given_up = self.given_up_parent or self._has_sym("given up symbol")
        self.pause = self.pause_parent or self._has_sym("pause symbol")

    def _add_count(self, mode: str, kind: str, is_str: bool, name: str, value: Any) -> None:
        self.count[mode][kind][is_str][name] = value
        if not is_str:
            self.count[mode][kind][True][name] = "{:,}".format(value) if value else ""

    def _deck_sum(self, target: str, k1: str, k2: str, negate: bool = False) -> None:
        v1 = self.count["absolute"]["deck"][False].get(k1, 0)
        v2 = self.count["absolute"]["deck"][False].get(k2, 0)
        self._add_count("absolute", "deck", False, target, v1 - v2 if negate else v1 + v2)

    def _init_deck_level(self) -> None:
        if self.deck.get("dyn"):
            self.is_filtered = True
            self.conf_name = "筛选牌组" if _is_zh() else "Filtered"
        else:
            self.is_filtered = False
            conf = None
            try:
                if hasattr(self.col.decks, "config_dict_for_deck_id"):
                    conf = self.col.decks.config_dict_for_deck_id(self.did)
                elif hasattr(self.col.decks, "conf_for_did"):
                    conf = self.col.decks.conf_for_did(self.did)
                elif hasattr(self.col.decks, "confForDid"):
                    conf = self.col.decks.confForDid(self.did)
            except Exception:
                conf = None
            raw_conf = str((conf or {}).get("name", "Default"))
            if _is_zh() and raw_conf == "Default":
                self.conf_name = "默认"
            else:
                self.conf_name = raw_conf

        for name, by_did in _values.items():
            self._add_count("absolute", "deck", False, name, by_did.get(self.did, 0))

        self.time_due["deck"] = _times.get(self.did) or 0

        for sub_val, name in (
            (self.due_rev_cards, "review today"),
            (self.new_cards_today, "new today"),
            (self.due_lrn_reps, "repetition of today learning"),
        ):
            deck_val = sub_val
            for ch in self.children:
                deck_val -= ch.count["absolute"]["subdeck"][False].get(name, 0)
            self._add_count("absolute", "deck", False, name, deck_val)
            self._add_count("absolute", "subdeck", False, name, sub_val)

        self._deck_sum("learning now", "learning now from today", "learning today from past")
        self._deck_sum("learning later", "learning later today", "learning future")
        self._deck_sum("learning card", "learning now", "learning later")
        self._deck_sum("learning today", "learning later today", "learning now")
        self._deck_sum("learning today repetition", "learning today repetition from today", "learning today repetition from past")
        self._deck_sum("learning repetition", "learning repetition from today", "learning repetition from past")
        self._deck_sum("learning future repetition", "learning repetition", "learning today repetition", negate=True)
        self._deck_sum("review later", "review due", "review today", negate=True)
        self._deck_sum("unseen later", "unseen", "new today", negate=True)
        self._deck_sum("repetition seen today", "repetition of today learning", "review today")
        self._deck_sum("repetition today", "repetition seen today", "new today")
        self._deck_sum("cards seen today", "learning today", "review today")
        self._deck_sum("today", "cards seen today", "new today")

        nids = set(self.col.db.list("select nid from cards where did = ?", self.did))
        self.note_set["deck"]["notes"] = nids
        if nids:
            ids_sql = "(" + ",".join(str(int(n)) for n in nids) + ")"
            self.note_set["deck"]["marked"] = set(self.col.db.list(
                "select id from notes where tags like '%marked%' and not (tags like '%notMain%') and id in " + ids_sql
            ))
            self.note_set["deck"]["leech"] = set(self.col.db.list(
                "select id from notes where tags like '%leech%' and not (tags like '%notMain%') and id in " + ids_sql
            ))
        else:
            self.note_set["deck"]["marked"] = set()
            self.note_set["deck"]["leech"] = set()
        self.some_marked = bool(self.note_set["deck"]["marked"])

    def _init_subdeck(self) -> None:
        self.ended_marked_descendant = bool(self.ended and self.some_marked) or any(
            ch.ended_marked_descendant for ch in self.children
        )
        if self.some_marked and get_option("do color marked", False):
            bg_key = "ended marked background color" if self.ended_marked_descendant else "marked background color"
            bg = get_option(bg_key)
            if bg:
                self.style["background-color"] = str(bg)

        for name in list(self.count["absolute"]["deck"][False].keys()):
            total = self.count["absolute"]["deck"][False][name]
            for ch in self.children:
                total += ch.count["absolute"]["subdeck"][False].get(name, 0)
            self._add_count("absolute", "subdeck", False, name, total)

        for name, d_set in self.note_set["deck"].items():
            merged = set(d_set)
            for ch in self.children:
                merged |= ch.note_set["subdeck"].get(name, set())
            self.note_set["subdeck"][name] = merged

        self.time_due["subdeck"] = self.time_due["deck"]
        for ch in self.children:
            ct = ch.time_due["subdeck"]
            if ct:
                self.time_due["subdeck"] = min(self.time_due["subdeck"], ct) if self.time_due["subdeck"] else ct

        if get_option("do color empty", True):
            self.is_empty = self.count["absolute"]["subdeck"][False].get("unseen", 0) == 0
            self.has_empty_descendant = self.is_empty
            if self.is_empty:
                if not self.ended and not self.given_up and not self.pause:
                    c = get_option("color empty", "red")
                    if c:
                        self.style["color"] = str(c)
            else:
                for ch in self.children:
                    if ch.has_empty_descendant and not ch.ended and not ch.given_up and not ch.pause:
                        self.has_empty_descendant = True
                        c = get_option("color empty descendant", "green")
                        if c:
                            self.style["color"] = str(c)
                        break

        for kind in ("deck", "subdeck"):
            for col_name in list(self.count["absolute"][kind][False].keys()):
                self._compute_pct(kind, col_name, "cards")

    def _compute_pct(self, kind: str, col_name: str, base: str) -> None:
        num = self.count["absolute"][kind][False].get(col_name, 0)
        den = self.count["absolute"][kind][False].get(base, 0)
        if num == 0:
            pct = 0.0
            pct_str = "0%"
        elif den == 0:
            pct = 0.0
            pct_str = f"{num}/0 ?"
        else:
            pct = (100.0 * num) / den
            pct_str = f"{int(pct)}%"
        self._add_count("percent", kind, False, col_name, pct)
        self._add_count("percent", kind, True, col_name, pct_str)
        self._add_count("both", kind, True, col_name, _cond_str(num, f"{num}|{pct_str}"))

    def _from_set_to_count(self) -> None:
        for kind in ("deck", "subdeck"):
            for name, s in self.note_set[kind].items():
                self._add_count("absolute", kind, False, name, len(s))
            for name in self.note_set[kind]:
                self._compute_pct(kind, name, "notes")

    def _set_text(self) -> None:
        now = int(time.time())
        for kind in ("deck", "subdeck"):
            lrn_now = self.count["absolute"][kind][False].get("learning now", 0)
            td = self.time_due[kind]
            if not lrn_now and td:
                rem = td - now
                txt = f"[{rem // 60}m]" if rem >= 60 else f"[{max(0, rem)}s]"
                for mode in self.count:
                    self.count[mode][kind][True]["learning now"] = txt

        for mode in self.count:
            for kind in ("deck", "subdeck"):
                t = self.count[mode][kind][True]
                fut = t.get("learning future", "")
                later = _now_later(t.get("learning later today", ""), fut) if fut else _cond_str(t.get("learning later today", ""), parenthesis=True)
                t["learning all"] = _now_later(t.get("learning now", ""), later)

        flag_colors = {1: "#E05A4E", 2: "#D49445", 3: "#559B6C", 4: "#4E8FC7"}
        for mode in self.count:
            for kind in ("deck", "subdeck"):
                has_flag = any(self.count[mode][kind][False].get(f"flag {i}") for i in range(1, 5))
                joined = "/".join(
                    f"<font color='{flag_colors[i]}'>{self.count[mode][kind][True].get(f'flag {i}', '')}</font>"
                    for i in range(1, 5)
                )
                self.count[mode][kind][True]["flags"] = _cond_str(has_flag, joined)
                all_f = f"{self.count[mode][kind][True].get('flag 0', '')}/{joined}"
                self.count[mode][kind][True]["all flags"] = _cond_str(
                    has_flag or self.count[mode][kind][False].get("flag 0"), all_f
                )

                for first, second in (("mature", "young"), ("notes", "cards"), ("buried", "suspended"), ("reviewed today", "repeated today")):
                    fv = self.count[mode][kind][True].get(first, "")
                    sv = self.count[mode][kind][True].get(second, "")
                    self.count[mode][kind][True][f"{first}/{second}"] = _cond_str(fv or sv, f"{fv}/{sv}")

                for name, left, right in (
                    ("review", "review today", "review later"),
                    ("unseen new", "new today", "unseen later"),
                    ("learning today", "learning now", "learning later today"),
                ):
                    self.count[mode][kind][True][name] = _now_later(
                        self.count[mode][kind][True].get(left, ""),
                        self.count[mode][kind][True].get(right, ""),
                    )

    def _empty_row(self, sibling_cnt: int) -> bool:
        if self.did == 1 and sibling_cnt > 1 and not self.children:
            if not self.count["absolute"]["subdeck"][False].get("cards", 0):
                return True
        for parent in self.col.decks.parents(self.did):
            if parent.get("collapsed"):
                return True
        return False

    def _make_bar(self, kind: str, names: List[str]) -> str:
        total = sum(self.count["absolute"][kind][False].get(n, 0) for n in names)
        if total <= 0:
            return ""
        cum = 0.0
        parts: List[str] = []
        for n in names:
            conf = _get_col_conf(n) or {"name": n}
            color = _color_for(conf)
            num = self.count["absolute"][kind][False].get(n, 0)
            width = num * 100.0 / total
            ov = _overlay_for(conf)
            parts.append(
                f"<div class='edt-tip edt-bar' style='left:{cum:.2f}%;width:{width:.2f}%;background:{color};'>"
                f"<span class='edt-tiptext'>{num}: {ov}</span></div>"
            )
            cum += width
        return f"<div class='edt-progress'>{''.join(parts)}</div>"

    def _number_cells_html(self) -> str:
        buf: List[str] = []
        zero_cfg = get_option("color zero", False)
        for conf in get_option("columns", []):
            if not conf.get("present", True):
                continue
            name = conf.get("name", "")
            if name == "new":
                name = "new today"
            if conf.get("percent", False):
                mode = "both" if conf.get("absolute", False) else "percent"
            else:
                mode = "absolute"
            kind = "subdeck" if conf.get("subdeck", False) else "deck"

            if name == "bar":
                contents: Any = self._make_bar(kind, list(conf.get("names") or []))
            else:
                contents = self.count[mode][kind][True].get(name, "")

            colour = _color_for(conf)
            if contents == "":
                contents = 0
            if contents in (0, "0", "0%", ""):
                if zero_cfg is False:
                    contents = ""
                elif isinstance(zero_cfg, str):
                    colour = zero_cfg

            ov = _overlay_for(conf)
            if ov:
                buf.append(
                    f"<td align='right' class='edt-tip edt-num'>"
                    f"<font color='{colour}'>{contents}</font>"
                    f"<span class='edt-tiptext'>{ov}</span></td>"
                )
            else:
                buf.append(
                    f"<td align='right' class='edt-num'><font color='{colour}'>{contents}</font></td>"
                )
        return "".join(buf)

    def html_row(self, deck_browser: Any, depth: int, sibling_cnt: int) -> str:
        if self._empty_row(sibling_cnt):
            return ""
        self.deck = self.col.decks.get(self.did) or self.deck
        collapsed = bool(self.deck.get("collapsed", False))
        have_sub = bool(self.children)
        show_sub = have_sub and not collapsed

        klasses = ["deck"]
        try:
            if self.did == self.col.get_config("curDeck"):
                klasses.append("current")
        except Exception:
            pass
        if (
            (get_option("hide values of parent decks", False) and have_sub)
            or (get_option("hide values of parent decks when subdecks are shown", False) and show_sub)
        ):
            klasses.append("openDeck")

        prefix = "+" if collapsed else "-"
        if self.children:
            dname_attr = str(self.deck.get("name", self.name)).replace('"', "&quot;")
            collapse_html = (
                f"<a class='collapse' onclick='return pycmd(\"collapse:{self.did}\")' "
                f"id='{dname_attr}' href='#{dname_attr}'>{prefix}</a>"
            )
        else:
            collapse_html = "<span class='collapse'></span>"

        extra_cls = " filtered" if self.deck.get("dyn") else ""
        css_style = "".join(f"{k}:{v};" for k, v in self.style.items())
        indent = "&nbsp;" * 6 * depth

        opt_html = ""
        if get_option("option", True):
            opt_html = f"<td class='edt-opt-name'>{self.conf_name}</td>"

        row_html = (
            f"<tr class='{' '.join(klasses)}' id='{self.did}'>"
            f"<td class='decktd' colspan='5'>{indent}{collapse_html}"
            f"<a class='deck{extra_cls}' href='#' onclick=\"return pycmd('open:{self.did}')\">"
            f"<font style='{css_style}'>{self.name}</font></a></td>"
            f"{self._number_cells_html()}"
            f"<td align='center' class='opts'><a onclick='return pycmd(\"opts:{self.did}\");'>"
            f"<img src='/_anki/imgs/gears.svg' class='gears'></a></td>"
            f"{opt_html}"
            f"</tr>"
        )
        if self.children:
            row_html += _render_deck_tree_impl(deck_browser, self.children, depth + 1)
        return row_html


def _render_deck_tree_impl(self: Any, nodes: Any, depth: int = 0) -> str:
    if not nodes:
        return ""
    col = getattr(self, "mw", mw).col if getattr(self, "mw", mw) else None
    if col is None:
        return _orig_render_deck_tree(self, nodes) if _orig_render_deck_tree else ""

    if depth == 0:
        raw_nodes = nodes if isinstance(nodes, (list, tuple)) else list(getattr(nodes, "children", []) or [])
        if not raw_nodes:
            return ""
        compute_values(col)
        compute_times(col)
        cols = get_option("columns", [])
        headers = "".join(
            f"<th class='count edt-th ui-draggable ui-draggable-handle ui-droppable' colpos='{idx}'>"
            f"<a onclick=\"return pycmd('optsColumn:{idx}');\">{_header_for(conf)}</a></th>"
            for idx, conf in enumerate(cols)
            if conf.get("present", True)
        )
        opt_label = "预设" if _is_zh() else "Preset"
        opt_hdr = f"<th class='edt-th edt-opt-name' style='text-align:left;cursor:default;'>{opt_label}</th>" if get_option("option", True) else ""
        buf: List[str] = [
            f"<style>{_CSS}</style><script>{_JS}</script>",
            f"<tr style='vertical-align:text-top'><th colspan='5' align='left'>{_('Deck')}</th>",
            headers,
            "<th></th>",
            opt_hdr,
            "</tr>",
        ]
        tree_nodes = [_DeckNode(col, n) for n in raw_nodes]
        if hasattr(self, "_topLevelDragRow"):
            buf.append(self._topLevelDragRow())
        for tn in tree_nodes:
            buf.append(tn.html_row(self, depth, len(tree_nodes)))
        if hasattr(self, "_topLevelDragRow"):
            buf.append(self._topLevelDragRow())
        return "".join(buf)

    return "".join(tn.html_row(self, depth, len(nodes)) for tn in nodes)


def _column_options(deck_browser: Any, colpos_str: str) -> None:
    if QMenu is None or QCursor is None:
        return
    try:
        colpos = int(colpos_str)
    except Exception:
        return
    cfg = load_config()
    cols = cfg.get("columns", [])
    if not (0 <= colpos < len(cols)):
        return

    parent_win = getattr(deck_browser, "mw", mw)
    menu = QMenu(parent_win)

    hide_act = QAction(_("Hide this column"), menu)
    def _hide_col() -> None:
        cols[colpos]["present"] = False
        save_config()
        deck_browser.show()
    hide_act.triggered.connect(_hide_col)
    menu.addAction(hide_act)

    sub = menu.addMenu(_("Toggle columns"))
    for idx, c in enumerate(cols):
        title = _header_for(c) or c.get("name", "")
        act = QAction(title, sub)
        act.setCheckable(True)
        act.setChecked(bool(c.get("present", True)))
        def _toggle(_checked: bool, i: int = idx) -> None:
            cols[i]["present"] = not bool(cols[i].get("present", True))
            save_config()
            deck_browser.show()
        act.triggered.connect(_toggle)
        sub.addAction(act)

    menu.addSeparator()
    opt_act = QAction(_("Show deck preset"), menu)
    opt_act.setCheckable(True)
    opt_act.setChecked(bool(cfg.get("option", True)))
    def _toggle_opt() -> None:
        cfg["option"] = not bool(cfg.get("option", True))
        save_config()
        deck_browser.show()
    opt_act.triggered.connect(_toggle_opt)
    menu.addAction(opt_act)

    zero_act = QAction(_("Show zero values"), menu)
    zero_act.setCheckable(True)
    zero_act.setChecked(bool(cfg.get("color zero", False)))
    def _toggle_zero() -> None:
        cfg["color zero"] = False if cfg.get("color zero", False) else True
        save_config()
        deck_browser.show()
    zero_act.triggered.connect(_toggle_zero)
    menu.addAction(zero_act)

    pos = QCursor.pos()
    if hasattr(menu, "exec"):
        menu.exec(pos)
    elif hasattr(menu, "exec_"):
        menu.exec_(pos)


def _drag_column(deck_browser: Any, arg: str) -> None:
    try:
        from_s, to_s = arg.split(",", 1)
        from_pos, to_pos = int(from_s), int(to_s)
    except Exception:
        return
    cols = load_config().get("columns", [])
    if 0 <= from_pos < len(cols) and 0 <= to_pos < len(cols) and from_pos != to_pos:
        cols.insert(to_pos, cols.pop(from_pos))
        save_config()
        deck_browser.show()


def handle_js_message(handled: tuple, message: Any, context: Any) -> tuple:
    if (
        isinstance(message, str)
        and ":" in message
        and DeckBrowser is not None
        and isinstance(context, DeckBrowser)
        and _settings_getter().get("enhanced_deck_tree_enabled", True)
    ):
        cmd, arg = message.split(":", 1)
        if cmd == "dragColumn":
            _drag_column(context, arg)
            return (True, None)
        if cmd == "optsColumn":
            _column_options(context, arg)
            return (True, None)
    return handled


def _link_handler(self: Any, url: str) -> Any:
    if isinstance(url, str) and ":" in url and _settings_getter().get("enhanced_deck_tree_enabled", True):
        cmd, arg = url.split(":", 1)
        if cmd == "dragColumn":
            return _drag_column(self, arg)
        if cmd == "optsColumn":
            return _column_options(self, arg)
    if _orig_link_handler is not None:
        return _orig_link_handler(self, url)
    return None


def _render_deck_tree_wrapper(self: Any, nodes: Any) -> str:
    if not _settings_getter().get("enhanced_deck_tree_enabled", True):
        return _orig_render_deck_tree(self, nodes) if _orig_render_deck_tree is not None else ""
    try:
        return _render_deck_tree_impl(self, nodes, 0)
    except Exception:
        traceback.print_exc()
        return _orig_render_deck_tree(self, nodes) if _orig_render_deck_tree is not None else ""


def install(settings_getter: Callable[[], Dict[str, Any]]) -> None:
    """Install safe Enhanced Deck Tree hooks onto Anki's DeckBrowser (idempotent)."""
    global _installed, _hook_attached, _settings_getter
    global _orig_render_deck_tree, _orig_link_handler
    _settings_getter = settings_getter
    if DeckBrowser is not None and not _installed:
        orig_render = getattr(DeckBrowser, "_renderDeckTree", None)
        if orig_render is not None:
            _orig_render_deck_tree = orig_render
            DeckBrowser._renderDeckTree = _render_deck_tree_wrapper
        orig_link = getattr(DeckBrowser, "_linkHandler", None)
        if orig_link is not None:
            _orig_link_handler = orig_link
            DeckBrowser._linkHandler = _link_handler
        _installed = orig_render is not None
    if gui_hooks is not None and hasattr(gui_hooks, "webview_did_receive_js_message") and not _hook_attached:
        gui_hooks.webview_did_receive_js_message.append(handle_js_message)
        _hook_attached = True
