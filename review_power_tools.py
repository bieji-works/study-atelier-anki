# -*- coding: utf-8 -*-
"""
SynapsePro / Study Atelier — Integrated Review Power Tools (Anki 26 + PyQt6)
=============================================================================

Integrates four lightweight daily-driver add-ons into Study Atelier cleanly:
1. Clickable Tags        ({{clickable:Tags}} click / double-click to filter in Browser)
2. Quick Colour Changing (Editor keyboard shortcuts to apply font colours)
3. Quick Tagging         (Reviewer `q` / `w` / Shift+* instant tag + bury/suspend shortcuts)
4. Edit Field During Review ({{edit:Field}} right-click inline editing + LTR/RTL wrap)

User preferences live in `<profile>/SynapsePro_Data/review_power_tools.json`.
"""

from __future__ import annotations

import copy
import html
import json
import os
import re
import unicodedata
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

try:
    from anki import hooks as anki_hooks
    from anki.utils import html_to_text_line
except Exception:
    anki_hooks = None
    try:
        from anki.utils import htmlToTextLine as html_to_text_line  # type: ignore
    except Exception:
        def html_to_text_line(s: str) -> str:  # type: ignore
            return re.sub(r"<[^>]+>", "", s or "")

try:
    from anki.errors import NotFoundError
except Exception:
    try:
        from anki.rsbackend import NotFoundError  # type: ignore
    except Exception:
        class NotFoundError(Exception):
            pass

try:
    from aqt import dialogs, gui_hooks, mw
    from aqt.browser import PreviewDialog
    from aqt.clayout import CardLayout
    from aqt.qt import Qt
    from aqt.reviewer import Reviewer
    from aqt.utils import getTag, getText, tooltip
except Exception:
    dialogs = gui_hooks = mw = PreviewDialog = CardLayout = Qt = Reviewer = None  # type: ignore
    def tooltip(msg, *a, **kw): print("Tooltip:", msg)
    def getTag(*a, **kw): return ("", False)
    def getText(*a, **kw): return ("", False)


DATA_DIRNAME = "SynapsePro_Data"
CONFIG_FILENAME = "review_power_tools.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "clickable_tags_enabled": True,
    "quick_colour": {
        "enabled": True,
        "keys": [
            ["blue", "Alt+b"],
            ["red", "Alt+r"],
            ["green", "Alt+g"],
            ["orange", "Alt+o"],
        ],
    },
    "quick_tagging": {
        "enabled": True,
        "add_tag_shortcut": "q",
        "edit_tag_shortcut": "w",
        "quick_tags": {
            "Shift+I": {"tags": "Important"},
            "Shift+D": {"tags": "Difficult"},
            "Shift+R": {"tags": "Review"},
        },
    },
    "edit_field_during_review": {
        "enabled": True,
        "tag": "div",
        "left_to_right_tag": "u",
        "right_to_left_tag": "b",
        "undo": True,
        "debug": False,
    },
}

_config_cache: Optional[Dict[str, Any]] = None
_installed: bool = False
_settings_getter: Callable[[], Dict[str, Any]] = lambda: {}


def _is_enabled() -> bool:
    try:
        return bool(_settings_getter().get("review_power_tools_enabled", True))
    except Exception:
        return True


def _config_path() -> Optional[str]:
    try:
        if mw and hasattr(mw, "pm") and mw.pm and mw.pm.profileFolder():
            folder = os.path.join(mw.pm.profileFolder(), DATA_DIRNAME)
            os.makedirs(folder, exist_ok=True)
            return os.path.join(folder, CONFIG_FILENAME)
    except Exception:
        pass
    return None


def _deep_merge(defaults: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(defaults)
    for k, v in (user or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            # Keep user dicts verbatim for quick_tags; merge keys otherwise
            if k == "quick_tags":
                out[k] = copy.deepcopy(v)
            else:
                out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config() -> Dict[str, Any]:
    global _config_cache
    if _config_cache is not None:
        return _config_cache
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    path = _config_path()
    if path and os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg = _deep_merge(cfg, data)
        except Exception as exc:
            print(f"SynapsePro ReviewPowerTools: config load failed: {exc}")
    _config_cache = cfg
    return cfg


def save_config(cfg: Optional[Dict[str, Any]] = None) -> None:
    global _config_cache
    if cfg is not None:
        _config_cache = cfg
    data = _config_cache if _config_cache is not None else load_config()
    path = _config_path()
    if not path:
        return
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as exc:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        print(f"SynapsePro ReviewPowerTools: config save failed: {exc}")


def reload_config() -> Dict[str, Any]:
    global _config_cache
    _config_cache = None
    return load_config()


# ══════════════════════════════════════════════════════════════════════════════
# 1. Clickable Tags ({{clickable:Tags}})
# ══════════════════════════════════════════════════════════════════════════════

_CLICKABLE_ASSETS = """
<style id="sp-clickable-tags-css">
  kbd.clickable-tag {
    display: inline-block;
    padding: 3px 8px;
    margin: 3px 4px;
    border-radius: 6px;
    border: 1px solid rgba(140, 134, 120, 0.28);
    background: rgba(255, 253, 249, 0.72);
    color: #2B2D29;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif;
    font-size: 13px;
    line-height: 1.35;
    cursor: pointer;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85);
    transition: transform 0.12s ease, border-color 0.14s ease;
  }
  kbd.clickable-tag:hover {
    transform: translateY(-1px);
    border-color: rgba(97, 153, 113, 0.55);
  }
  html.night-mode kbd.clickable-tag,
  body.nightMode kbd.clickable-tag,
  body.night_mode kbd.clickable-tag {
    background: rgba(28, 31, 38, 0.78);
    border-color: rgba(255, 255, 255, 0.14);
    color: #ECEAE4;
    box-shadow: none;
  }
</style>
<script id="sp-clickable-tags-js">
  function ct_click(tag) {
    if (window.pycmd) pycmd("ct_click_" + tag);
  }
  function ct_dblclick(tag, deck) {
    if (window.pycmd) pycmd("ct_dblclick_" + tag + "|" + deck);
  }
  (function() {
    if (typeof numTagLevelsToShow === 'undefined') return;
    var clickableTags = document.getElementsByClassName("clickable-tag");
    for (var i = 0; i < clickableTags.length; i++) {
      var tagElm = clickableTags[i];
      var tag = tagElm.innerHTML;
      if (numTagLevelsToShow != 0) {
        tag = tag.split('::').slice(-numTagLevelsToShow).join("::");
      }
      tagElm.innerHTML = tag;
    }
  })();
</script>
"""


def _open_browser_search(query: str, activate: bool = False) -> None:
    if not dialogs or not mw:
        return
    browser = dialogs.open("Browser", mw)
    if hasattr(browser, "search_for"):
        browser.search_for(query)
    elif hasattr(browser, "setFilter"):
        browser.setFilter(query)
    elif hasattr(browser, "form") and hasattr(browser.form, "searchEdit"):
        browser.form.searchEdit.setEditText(query)
        if hasattr(browser, "onSearchActivated"):
            browser.onSearchActivated()
    if activate and Qt is not None:
        try:
            browser.setWindowState(
                (browser.windowState() & ~Qt.WindowState.WindowMinimized)
                | Qt.WindowState.WindowActive
            )
            browser.raise_()
            browser.activateWindow()
        except Exception:
            pass


def _on_clickable_card_render(output: Any, context: Any) -> None:
    if not _is_enabled() or not load_config().get("clickable_tags_enabled", True):
        return
    if "clickable-tag" in (output.question_text or ""):
        output.question_text += _CLICKABLE_ASSETS
    if "clickable-tag" in (output.answer_text or ""):
        output.answer_text += _CLICKABLE_ASSETS


def _render_clickable_tags(text: str, field: str, flt: str, context: Any) -> str:
    if flt != "clickable" or field != "Tags":
        return text
    if not _is_enabled() or not load_config().get("clickable_tags_enabled", True):
        return text
    fields = context.fields() if hasattr(context, "fields") else {}
    raw_tags = str(fields.get("Tags", "") or "").split()
    deck_name = str(fields.get("Deck", "") or "")
    deck_js = json.dumps(deck_name, ensure_ascii=False)
    parts: List[str] = []
    for tag in raw_tags:
        tag_js = json.dumps(tag, ensure_ascii=False)
        tag_html = html.escape(tag)
        onclick = html.escape(f"ct_click({tag_js})", quote=True)
        ondbl = html.escape(f"ct_dblclick({tag_js}, {deck_js})", quote=True)
        parts.append(
            f'<kbd class="clickable-tag" onclick="{onclick}" ondblclick="{ondbl}">{tag_html}</kbd>'
        )
    return "".join(parts)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Quick Colour Changing (Editor shortcuts)
# ══════════════════════════════════════════════════════════════════════════════

def _update_editor_colour(editor: Any, colour: str) -> None:
    try:
        editor.fcolour = colour
        editor.onColourChanged()
        editor._wrapWithColour(editor.fcolour)
    except Exception as exc:
        print(f"SynapsePro QuickColour error: {exc}")


def _on_setup_editor_shortcuts(cuts: list, editor: Any) -> None:
    if not _is_enabled():
        return
    qc = load_config().get("quick_colour") or {}
    if not qc.get("enabled", True):
        return
    existing = {k for k, _fn in cuts if isinstance(k, str)}
    for pair in qc.get("keys") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        code, key = str(pair[0]), str(pair[1])
        if not code or not key or key in existing:
            continue
        cuts.append((key, lambda c=code, ed=editor: _update_editor_colour(ed, c)))
        existing.add(key)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Quick Tagging (Reviewer shortcuts: q, w, Shift+...)
# ══════════════════════════════════════════════════════════════════════════════

def _note_add_tags(note: Any, tag_string: str) -> None:
    if not mw or not mw.col:
        return
    tag_list = mw.col.tags.split(tag_string)
    for tag in tag_list:
        if hasattr(note, "add_tag"):
            note.add_tag(tag)
        else:
            note.addTag(tag)
    if hasattr(mw.col, "update_note"):
        mw.col.update_note(note)
    else:
        note.flush()


def _prompt_add_tags() -> None:
    if not mw or not mw.col or not mw.reviewer or not mw.reviewer.card:
        return
    mw.checkpoint("Add Tags")
    note = mw.reviewer.card.note()
    tag_string, ok = getTag(mw, mw.col, "Enter tags to add:")
    if not ok or not tag_string:
        return
    _note_add_tags(note, tag_string)
    tooltip(f'Added tag(s) "{tag_string}"')


def _prompt_edit_tags() -> None:
    if not mw or not mw.col or not mw.reviewer or not mw.reviewer.card:
        return
    from aqt.tagedit import TagEdit
    mw.checkpoint("Edit Tags")
    note = mw.reviewer.card.note()
    te = TagEdit(mw)
    te.setCol(mw.col)
    current = (
        note.string_tags() if hasattr(note, "string_tags")
        else (note.stringTags() if hasattr(note, "stringTags") else " ".join(getattr(note, "tags", []) or []))
    )
    te.setText(current)
    tag_string, ok = getText("Edit tags:", mw, edit=te, geomKey="getTag")
    te.hideCompleter()
    if not ok:
        return
    if hasattr(note, "set_tags_from_str"):
        note.set_tags_from_str(tag_string)
    elif hasattr(note, "setTagsFromStr"):
        note.setTagsFromStr(tag_string)
    else:
        note.tags = mw.col.tags.split(tag_string)
    if hasattr(mw.col, "update_note"):
        mw.col.update_note(note)
    else:
        note.flush()
    tooltip(f'Edited tags "{tag_string}"')


def _make_quick_tag_fn(spec: Dict[str, Any]) -> Callable[[], None]:
    def _run() -> None:
        if not mw or not mw.col or not mw.reviewer or not mw.reviewer.card:
            return
        card = mw.reviewer.card
        note = card.note()
        action = str(spec.get("action", "") or "")
        tags_str = str(spec.get("tags", "") or "")
        suffix_ckpt = {
            "bury card": " and Bury Card",
            "bury note": " and Bury Note",
            "suspend card": " and Suspend Card",
        }.get(action, "")
        mw.checkpoint("Add Tags" + suffix_ckpt)
        if tags_str:
            _note_add_tags(note, tags_str)
        sched = mw.col.sched
        if action == "bury card":
            if hasattr(sched, "bury_cards"):
                sched.bury_cards([card.id])
            else:
                sched.buryCards([card.id])
        elif action == "bury note":
            if hasattr(sched, "bury_note"):
                sched.bury_note(note.id)
            elif hasattr(sched, "buryNote"):
                sched.buryNote(note.id)
            else:
                sched.bury_cards([c.id for c in note.cards()])
        elif action == "suspend card":
            if hasattr(sched, "suspend_cards"):
                sched.suspend_cards([card.id])
            else:
                sched.suspendCards([card.id])
        if action:
            mw.reset()
        suffix_tip = {
            "bury card": " and buried card",
            "bury note": " and buried note",
            "suspend card": " and suspended card",
        }.get(action, "")
        tooltip(f'Added tag(s) "{tags_str}"{suffix_tip}')
    return _run


def _on_state_shortcuts_will_change(state: str, shortcuts: list) -> None:
    if state != "review" or not _is_enabled():
        return
    qt_cfg = load_config().get("quick_tagging") or {}
    if not qt_cfg.get("enabled", True):
        return
    existing = {k for k, _fn in shortcuts if isinstance(k, str)}
    add_key = str(qt_cfg.get("add_tag_shortcut", "q") or "q")
    edit_key = str(qt_cfg.get("edit_tag_shortcut", "w") or "w")
    if add_key and add_key not in existing:
        shortcuts.append((add_key, _prompt_add_tags))
        existing.add(add_key)
    if edit_key and edit_key not in existing:
        shortcuts.append((edit_key, _prompt_edit_tags))
        existing.add(edit_key)

    quick_tags = qt_cfg.get("quick_tags") or {}
    if isinstance(quick_tags, dict):
        for key, spec in quick_tags.items():
            if not isinstance(spec, dict):
                continue
            tags_str = str(spec.get("tags", "") or "").strip()
            action_str = str(spec.get("action", "") or "").strip()
            if not tags_str and not action_str:
                continue
            if key and key not in existing:
                shortcuts.append((key, _make_quick_tag_fn(spec)))
                existing.add(key)


# ══════════════════════════════════════════════════════════════════════════════
# 4. Edit Field During Review ({{edit:Field}})
# ══════════════════════════════════════════════════════════════════════════════

_CLOZE_RE = re.compile(r'<span class="?cloze')
_LATEX_RES = (
    re.compile(r"\[latex\](.+?)\[/latex\]", re.DOTALL | re.IGNORECASE),
    re.compile(r"\[\$\](.+?)\[/\$\]", re.DOTALL | re.IGNORECASE),
    re.compile(r"\[\$\$\](.+?)\[/\$\$\]", re.DOTALL | re.IGNORECASE),
)
_MATHJAX_RE = re.compile(r"(?si)(\\[\[\(])(.*?)(\\[\]\)])")


def safe_to_edit(text: str) -> bool:
    if "[sound:" in text:
        return False
    if _CLOZE_RE.search(text):
        return False
    if _MATHJAX_RE.search(text):
        return False
    if any(rx.search(text) for rx in _LATEX_RES):
        return False
    return True


def _render_edit_field(text: str, field: str, flt: str, context: Any) -> str:
    if flt != "edit":
        return text
    if not _is_enabled():
        return text
    ef_cfg = load_config().get("edit_field_during_review") or {}
    if not ef_cfg.get("enabled", True):
        return text
    if not safe_to_edit(text):
        return text

    tag_name = str(ef_cfg.get("tag", "div") or "div")
    if tag_name not in ("div", "span"):
        tag_name = "div"
    ltr_tag = re.sub(r"[^a-zA-Z0-9_-]", "", str(ef_cfg.get("left_to_right_tag", "x") or "x")) or "x"
    rtl_tag = re.sub(r"[^a-zA-Z0-9_-]", "", str(ef_cfg.get("right_to_left_tag", "y") or "y")) or "y"

    card = context.card() if hasattr(context, "card") else None
    nid = card.nid if card is not None else ""

    fld_esc = html.escape(field, quote=True)
    fld_js = json.dumps(field, ensure_ascii=False)
    ltr_js = json.dumps(ltr_tag, ensure_ascii=False)
    rtl_js = json.dumps(rtl_tag, ensure_ascii=False)

    span_bs_guard = ""
    if tag_name == "span":
        span_bs_guard = """
        el.addEventListener('keydown', function(evt) {
            if (evt.key === 'Backspace' && el.getAttribute('contenteditable') === 'true') {
                evt.stopPropagation();
            }
        });"""

    script = f"""<script>
    (function() {{
        var fld = {fld_js};
        var els = document.querySelectorAll('[data-field]');
        for (var i = 0; i < els.length; i++) {{
            (function(el) {{
                if (el.getAttribute('data-field') !== fld || el.dataset.spEditBound) return;
                el.dataset.spEditBound = '1';
                el.addEventListener('contextmenu', function(event) {{
                    event.preventDefault();
                    el.setAttribute('contenteditable', 'true');
                    if (!el.dataset.spBlurBound) {{
                        el.dataset.spBlurBound = '1';
                        el.addEventListener('blur', function() {{
                            if (window.pycmd) {{
                                var clone = el.cloneNode(true);
                                var strip = clone.querySelectorAll('.audio-button, .bj-ref-bar');
                                for (var j = 0; j < strip.length; j++) {{
                                    if (strip[j].parentNode) strip[j].parentNode.removeChild(strip[j]);
                                }}
                                pycmd("ankisave#" + el.getAttribute('data-field') + "#" + el.getAttribute('data-nid') + "#" + clone.innerHTML);
                            }}
                        }});
                    }}
                }});
                {span_bs_guard}
                el.addEventListener('mouseup', function() {{
                    if (el.getAttribute('contenteditable') !== 'true') return;
                    var sel = window.getSelection();
                    if (!sel || sel.rangeCount === 0) return;
                    var range = sel.getRangeAt(0);
                    if (range.collapsed) return;
                    var direction = (sel.anchorOffset < sel.focusOffset) ? 'ltr' : 'rtl';
                    var wrapperTag = direction === 'ltr' ? {ltr_js} : {rtl_js};
                    var selectedText = range.extractContents();
                    var wrapper = document.createElement(wrapperTag);
                    wrapper.appendChild(selectedText);
                    range.insertNode(wrapper);
                    sel.removeAllRanges();
                }});
            }})(els[i]);
        }}
    }})();
    </script>"""
    return f'<{tag_name} data-field="{fld_esc}" data-nid="{nid}">{text}</{tag_name}>{script}'


def _munge_html(txt: str) -> str:
    return "" if txt in ("<br>", "<div><br></div>") else txt


def _save_reviewed_field(note: Any, fld: str, val: str) -> None:
    if not mw or not mw.col:
        return
    if fld == "Tags":
        tags_txt = unicodedata.normalize("NFC", html_to_text_line(val))
        txt: Any = mw.col.tags.canonify(mw.col.tags.split(tags_txt))
        current = note.tags
    else:
        txt = urllib.parse.unquote(val)
        txt = unicodedata.normalize("NFC", txt)
        txt = _munge_html(txt)
        txt = txt.replace("\x00", "")
        if hasattr(mw.col.media, "escape_images"):
            txt = mw.col.media.escape_images(txt, unescape=True)
        else:
            txt = mw.col.media.escapeImages(txt, unescape=True)
        current = note[fld]
    if current == txt:
        return
    ef_cfg = load_config().get("edit_field_during_review") or {}
    if ef_cfg.get("undo", True):
        mw.checkpoint("Edit Field")
    if fld == "Tags":
        note.tags = txt
    else:
        note[fld] = txt
    if hasattr(mw.col, "update_note"):
        mw.col.update_note(note)
    else:
        note.flush()


# ══════════════════════════════════════════════════════════════════════════════
# Unified Field Filter & JS Message Hooks
# ══════════════════════════════════════════════════════════════════════════════

def on_field_filter(text: str, field: str, flt: str, context: Any) -> str:
    if flt == "clickable" and field == "Tags":
        return _render_clickable_tags(text, field, flt, context)
    if flt == "edit":
        return _render_edit_field(text, field, flt, context)
    return text


def on_js_message(handled: tuple, msg: str, context: Any) -> tuple:
    if not isinstance(msg, str) or not _is_enabled():
        return handled

    # Clickable Tags commands
    if CardLayout is not None and isinstance(context, CardLayout) and (
        msg.startswith("ct_click_") or msg.startswith("ct_dblclick_")
    ):
        tooltip("Can't be used in card layout screen.")
        return handled

    is_rev_or_prev = (
        (Reviewer is not None and isinstance(context, Reviewer))
        or (PreviewDialog is not None and isinstance(context, PreviewDialog))
    )
    if is_rev_or_prev:
        if msg.startswith("ct_click_"):
            tag = msg[len("ct_click_"):]
            _open_browser_search(f'"tag:{tag}"', activate=False)
            return (True, None)
        if msg.startswith("ct_dblclick_"):
            rest = msg[len("ct_dblclick_"):]
            tag, _, deck = rest.partition("|")
            _open_browser_search(f'"tag:{tag}" "deck:{deck}"', activate=True)
            return (True, None)

    # Edit Field During Review commands
    if Reviewer is not None and isinstance(context, Reviewer):
        if msg.startswith("ankisave#"):
            parts = msg[len("ankisave#"):].split("#", 2)
            if len(parts) != 3:
                return handled
            fld, nid_str, val = parts
            try:
                nid = int(nid_str)
            except ValueError:
                return handled
            card = getattr(context, "card", None)
            if not card or not mw or not mw.col:
                return handled
            note = card.note()
            try:
                note2 = mw.col.get_note(nid) if hasattr(mw.col, "get_note") else mw.col.getNote(nid)
            except NotFoundError:
                return (True, None)
            except TypeError as e:
                if "NoneType" in str(e):
                    return (True, None)
                raise
            if nid != note.id:
                note = note2
            _save_reviewed_field(note, fld, val)
            if hasattr(card, "question"):
                card.question(reload=True)
            else:
                card.q(reload=True)
            return (True, None)
        if msg.startswith("ankisave!speedfocus#"):
            try:
                mw.reviewer.bottom.web.eval(
                    "clearTimeout(autoAnswerTimeout);"
                    "clearTimeout(autoAlertTimeout);"
                    "clearTimeout(autoAgainTimeout);"
                )
            except Exception:
                pass
            return (True, None)

    return handled


def install(settings_getter: Optional[Callable[[], Dict[str, Any]]] = None) -> None:
    """Register unified hooks once (idempotent)."""
    global _installed, _settings_getter
    if callable(settings_getter):
        _settings_getter = settings_getter
    if _installed:
        return
    _installed = True

    if anki_hooks is not None:
        if hasattr(anki_hooks, "field_filter"):
            anki_hooks.field_filter.append(on_field_filter)
        if hasattr(anki_hooks, "card_did_render"):
            anki_hooks.card_did_render.append(_on_clickable_card_render)

    if gui_hooks is not None:
        if hasattr(gui_hooks, "webview_did_receive_js_message"):
            gui_hooks.webview_did_receive_js_message.append(on_js_message)
        if hasattr(gui_hooks, "editor_did_init_shortcuts"):
            gui_hooks.editor_did_init_shortcuts.append(_on_setup_editor_shortcuts)
        if hasattr(gui_hooks, "state_shortcuts_will_change"):
            gui_hooks.state_shortcuts_will_change.append(_on_state_shortcuts_will_change)
