# -*- coding: utf-8 -*-
"""
Study Atelier — Concept Tags Navigator (Original Anki 26 / PyQt6 Implementation)
================================================================================

Displays a context-aware hierarchical tag tree (`Concept Tags`) anchored beside
the left sidebar during review, keeping the current note's tag family expanded,
showing hover note previews, and auto-fitting width until the user resizes
manually.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, Dict, List, Optional, Set

try:
    from aqt import gui_hooks, mw
    from aqt.browser import Browser
    from aqt.qt import (
        QAbstractItemView,
        QBrush,
        QColor,
        QDockWidget,
        QEvent,
        QFontMetrics,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSize,
        Qt,
        QTimer,
        QToolTip,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )
    from aqt.utils import tooltip
except Exception:
    gui_hooks = mw = Browser = None  # type: ignore
    QWidget = QDockWidget = object  # type: ignore

SHOW_LEFT_TREE = "show_left_tree"

config: Dict[str, Any] = {
    SHOW_LEFT_TREE: True,
    "note_spacing": 6,
    "note_font_size": 10,
    "note_color": "#737373",
    "tag_blacklist": [],
    "tag_styles": {
        "level1": {"color": "#3B6E8C", "weight": "bold", "size": 12},
        "level2": {"color": "#B85A4A", "weight": "normal", "size": 12},
        "level3": {"color": "#B58435", "weight": "normal", "size": 11},
        "other": {"color": "#5F856B", "weight": "normal", "size": 10},
    },
}

left_tree: Optional["LeftTagTree"] = None
left_dock: Optional["QDockWidget"] = None
_hooks_registered = False
_plugin_initialized = False

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_IMG_TAG_RE = re.compile(r"<img[^>]*>", re.IGNORECASE)
_NAT_SPLIT_RE = re.compile(r"(\d+)")


def _natural_key(s: str):
    return [int(tok) if tok.isdigit() else tok.lower() for tok in _NAT_SPLIT_RE.split(str(s or ""))]


def _is_blacklisted(tag: str) -> bool:
    for pat in config.get("tag_blacklist") or []:
        if not pat:
            continue
        if tag == pat or tag.startswith(pat + "::"):
            return True
    return False


class CustomDockTitle(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 5, 8, 5)
        lay.setSpacing(6)
        self._lbl = QLabel(title, self)
        f = self._lbl.font()
        f.setBold(True)
        f.setPointSize(11)
        self._lbl.setFont(f)
        lay.addWidget(self._lbl, 1)

        btn = QPushButton("↻", self)
        btn.setFixedSize(20, 20)
        btn.setToolTip("Refresh Concept Tags")
        btn.setStyleSheet(
            "QPushButton { border: none; border-radius: 5px; background: transparent; font-size: 13px; }"
            "QPushButton:hover { background: rgba(128,128,128,0.18); }"
        )
        btn.clicked.connect(lambda: update_tag_trees_immediate(getattr(getattr(mw, "reviewer", None), "card", None)))
        lay.addWidget(btn)


class LeftTagTree(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._ideal_width = 220
        self._user_resized = False
        self._programmatic_resizing = False
        self._ignore_resize_until = 0.0
        self._last_mw_width = mw.width() if mw else 0
        self._expanded_states: Dict[str, bool] = {}
        self._current_note_tags: Set[str] = set()
        self._last_note_id: Optional[int] = None

        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.timeout.connect(self.auto_fit_dock_width)

        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget(self)
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(10)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemExpanded.connect(self._on_expanded)
        self.tree.itemCollapsed.connect(self._on_collapsed)
        self.tree.itemDoubleClicked.connect(self._on_double_clicked)
        self.tree.viewport().installEventFilter(self)
        lay.addWidget(self.tree)

    def showEvent(self, event) -> None:
        self._ignore_resize_until = time.monotonic() + 0.35
        self._last_mw_width = mw.width() if mw else 0
        super().showEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        try:
            mw_w = mw.width() if mw else 0
            old_w = event.oldSize().width()
            new_w = event.size().width()
            if (
                not self._user_resized
                and not self._programmatic_resizing
                and self.isVisible()
                and time.monotonic() > self._ignore_resize_until
                and old_w > 0
                and abs(new_w - old_w) >= 2
                and (self._last_mw_width == 0 or mw_w == self._last_mw_width)
            ):
                self._user_resized = True
                self._ideal_width = new_w
                self._fit_timer.stop()
            self._last_mw_width = mw_w
        except Exception:
            pass

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        return QSize(self._ideal_width, base.height())

    def compute_ideal_width(self) -> int:
        if not self.tree:
            return self._ideal_width
        indent = max(11, self.tree.indentation())
        max_w = 165

        def _walk(item: QTreeWidgetItem, depth: int) -> None:
            nonlocal max_w
            txt = item.text(0) or ""
            if txt:
                txt_w = QFontMetrics(item.font(0)).horizontalAdvance(txt)
                rect = self.tree.visualItemRect(item)
                left_x = rect.left() if (not rect.isNull() and rect.left() > 0) else (18 + (depth + 1) * indent)
                row_w = left_x + txt_w + 30
                if row_w > max_w:
                    max_w = row_w
            if item.isExpanded():
                for i in range(item.childCount()):
                    _walk(item.child(i), depth + 1)

        for i in range(self.tree.topLevelItemCount()):
            _walk(self.tree.topLevelItem(i), 0)

        cap_w = min(560, max(280, int(mw.width() * 0.44))) if mw else 480
        return int(max(165, min(cap_w, max_w)))

    def schedule_auto_fit(self, delay_ms: int = 35) -> None:
        if not self._user_resized:
            self._fit_timer.start(delay_ms)

    def auto_fit_dock_width(self) -> None:
        if not self.tree or self._user_resized:
            return
        try:
            target_w = self.compute_ideal_width()
            self._ideal_width = target_w
            self.updateGeometry()
            dock = self.parentWidget() if isinstance(self.parentWidget(), QDockWidget) else left_dock
            if dock is not None and dock.isVisible() and not dock.isFloating() and mw is not None:
                if abs(dock.width() - target_w) >= 8:
                    self._programmatic_resizing = True
                    self._ignore_resize_until = time.monotonic() + 0.30
                    self._last_mw_width = mw.width()
                    try:
                        mw.resizeDocks([dock], [target_w], Qt.Orientation.Horizontal)
                    finally:
                        self._programmatic_resizing = False
        except Exception as exc:
            print(f"Concept Tags auto-fit error: {exc}")

    def eventFilter(self, obj, event):
        if obj is self.tree.viewport() and event.type() == QEvent.Type.ToolTip:
            pos = event.pos()
            item = self.tree.itemAt(pos)
            if item and item.data(0, Qt.ItemDataRole.UserRole + 2) == "note":
                nid = item.data(0, Qt.ItemDataRole.UserRole + 1)
                try:
                    note = mw.col.get_note(nid)
                    parts = []
                    n_col = config.get("note_color", "#737373")
                    n_sz = config.get("note_font_size", 10)
                    for fld in note.fields:
                        cleaned = _IMG_TAG_RE.sub("", fld or "").strip()
                        if cleaned:
                            parts.append(f"<div style='margin-bottom:8px;color:{n_col};font-size:{n_sz}px'>{cleaned}</div>")
                    if parts:
                        QToolTip.showText(self.tree.viewport().mapToGlobal(pos), "<div style='max-width:380px;padding:6px'>" + "".join(parts) + "</div>")
                        return True
                except Exception:
                    pass
            QToolTip.hideText()
            return True
        return super().eventFilter(obj, event)

    def _on_expanded(self, item: QTreeWidgetItem) -> None:
        tag = item.data(0, Qt.ItemDataRole.UserRole)
        kind = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if tag and kind == "tag":
            self._expanded_states[tag] = True
            for i in range(item.childCount()):
                ch = item.child(i)
                if ch.data(0, Qt.ItemDataRole.UserRole + 2) == "tag" and ch.childCount() == 0:
                    self._populate_leaf_notes(ch, ch.data(0, Qt.ItemDataRole.UserRole))
        self.schedule_auto_fit(25)

    def _on_collapsed(self, item: QTreeWidgetItem) -> None:
        tag = item.data(0, Qt.ItemDataRole.UserRole)
        kind = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if tag and kind == "tag":
            self._expanded_states[tag] = False
        self.schedule_auto_fit(25)

    def _on_double_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        tag = item.data(0, Qt.ItemDataRole.UserRole)
        nid = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if not mw:
            return
        browser = Browser(mw)
        query = f'tag:"{tag}"' if tag else (f"nid:{nid}" if nid else "")
        if query:
            if hasattr(browser, "search_for"):
                browser.search_for(query)
            else:
                browser.form.searchEdit.setEditText(query)
                browser.onSearchActivated()
            browser.show()

    def clear(self) -> None:
        if self.tree:
            self.tree.clear()

    def _make_tag_item(self, tag: str, parent=None) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent or self.tree)
        item.setText(0, tag.split("::")[-1])
        item.setData(0, Qt.ItemDataRole.UserRole, tag)
        item.setData(0, Qt.ItemDataRole.UserRole + 2, "tag")
        item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)

        styles = config.get("tag_styles") or {}
        depth = len(tag.split("::"))
        key = f"level{depth}" if depth in (1, 2, 3) else "other"
        st = styles.get(key, {"color": "#5F856B", "weight": "normal", "size": 10})
        font = item.font(0)
        font.setPointSize(int(st.get("size", 10)))
        font.setBold(st.get("weight") == "bold")
        item.setFont(0, font)
        item.setForeground(0, QBrush(QColor(st.get("color", "#5F856B"))))
        return item

    def _populate_leaf_notes(self, parent_item: QTreeWidgetItem, tag: str) -> None:
        if not mw or not mw.col or not tag:
            return
        try:
            nids = mw.col.find_notes(f'tag:"{tag}"')
        except Exception:
            nids = []
        n_col = config.get("note_color", "#737373")
        n_sz = int(config.get("note_font_size", 10))
        for nid in nids[:40]:
            try:
                note = mw.col.get_note(nid)
            except Exception:
                continue
            raw = _HTML_TAG_RE.sub("", (note.fields[0] if note.fields else "") or "")
            raw = " ".join(raw.replace("&nbsp;", " ").split())
            label = (raw[:46] + "...") if len(raw) > 46 else (raw or f"Note {nid}")
            ni = QTreeWidgetItem(parent_item)
            ni.setText(0, label)
            ni.setData(0, Qt.ItemDataRole.UserRole + 1, nid)
            ni.setData(0, Qt.ItemDataRole.UserRole + 2, "note")
            ni.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicator)
            f = ni.font(0)
            f.setItalic(True)
            f.setPointSize(n_sz)
            ni.setFont(0, f)
            ni.setForeground(0, QBrush(QColor(n_col)))

    def update_for_note(self, note) -> None:
        if not mw or not mw.col or note is None:
            return
        note_tags = {t.strip() for t in (getattr(note, "tags", []) or []) if isinstance(t, str) and t.strip()}
        if self._last_note_id == note.id and note_tags == self._current_note_tags:
            return
        self._last_note_id = note.id
        self._current_note_tags = note_tags

        top_levels = {t.split("::")[0] for t in note_tags if not _is_blacklisted(t.split("::")[0])}
        try:
            all_tags = list(mw.col.tags.all())
        except Exception:
            all_tags = list(note_tags)

        # Build trie for matching top-level tags
        groups: Dict[str, Dict[str, Any]] = {}
        for t in all_tags:
            if not isinstance(t, str) or not t.strip() or _is_blacklisted(t):
                continue
            parts = t.split("::")
            if parts[0] not in top_levels:
                continue
            cur = groups
            acc = []
            for p in parts:
                acc.append(p)
                path = "::".join(acc)
                cur = cur.setdefault(path, {})

        self.clear()
        deepest_item: Optional[QTreeWidgetItem] = None
        deepest_len = 0

        def _insert(subtree: Dict[str, Any], parent=None) -> None:
            nonlocal deepest_item, deepest_len
            for path in sorted(subtree.keys(), key=_natural_key):
                item = self._make_tag_item(path, parent)
                is_current = path in note_tags
                is_ancestor = any(nt.startswith(path + "::") for nt in note_tags)
                should_expand = self._expanded_states.get(path, is_ancestor or ("::" not in path))
                item.setExpanded(bool(should_expand))
                if not subtree[path] and should_expand:
                    self._populate_leaf_notes(item, path)
                if is_current and len(path.split("::")) >= deepest_len:
                    deepest_len = len(path.split("::"))
                    deepest_item = item
                _insert(subtree[path], item)

        _insert(groups, None)
        if deepest_item is not None:
            p = deepest_item.parent()
            while p is not None:
                p.setExpanded(True)
                p = p.parent()
            self.tree.scrollToItem(deepest_item, QAbstractItemView.ScrollHint.PositionAtCenter)
        self.schedule_auto_fit(40)


def arrange_schema_dock() -> None:
    if not mw or left_dock is None:
        return
    launcher = mw.findChild(QDockWidget, "MobesaLauncherSidebarDock_v2")
    if launcher is not None:
        mw.splitDockWidget(launcher, left_dock, Qt.Orientation.Horizontal)


def apply_mygo_theme() -> None:
    if not left_dock or not left_tree:
        return
    night = bool(mw and hasattr(mw, "pm") and mw.pm.night_mode())
    try:
        from .theme import palette as _tp
        c = _tp(night)
        bg = "#131418" if night else "#F6F4EF"
        surface = "#18191E" if night else "#FDFCF9"
        border = c["grey_light"]
        text = c["text"]
        accent = c["blue_accent"] if night else c["blue"]
    except Exception:
        bg = "#131418" if night else "#F6F4EF"
        surface = "#18191E" if night else "#FDFCF9"
        border = "#272830" if night else "#E6E2D8"
        text = "#ECEBE6" if night else "#1C1D1B"
        accent = "#8FD4A4" if night else "#619971"

    hx = accent.lstrip("#")
    ar, ag, ab = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)) if len(hx) == 6 else (97, 153, 113)
    spacing = int(config.get("note_spacing", 6))
    left_dock.setStyleSheet(
        f"QDockWidget {{ background: {bg}; color: {text}; border: none; }}"
        f"QDockWidget > QWidget {{ background: {bg}; border-right: 1px solid {border}; }}"
        f"QDockWidget::title {{ background: {surface}; border-bottom: 1px solid {border}; }}"
    )
    if left_tree.tree:
        left_tree.tree.setStyleSheet(
            f"QTreeWidget {{ background: {bg}; color: {text}; border: none; outline: none; padding: 4px 6px; }}"
            f"QTreeWidget::item {{ padding: {spacing}px 6px {spacing}px 4px; border-radius: 7px; margin: 1px 0; }}"
            f"QTreeWidget::item:hover {{ background: rgba({ar},{ag},{ab},{0.10 if night else 0.08}); }}"
            f"QTreeWidget::item:selected {{ background: rgba({ar},{ag},{ab},{0.20 if night else 0.15}); color: {text}; }}"
            "QScrollBar:vertical { width: 4px; background: transparent; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )


def update_tag_trees_immediate(card) -> None:
    if not left_tree or not mw or not mw.col or not card:
        return
    try:
        left_tree._last_note_id = None
        left_tree.update_for_note(card.note())
    except Exception as exc:
        print(f"Concept Tags update error: {exc}")


def update_trees_visibility() -> None:
    if not mw or not left_dock:
        return
    show = mw.state == "review" and bool(config.get(SHOW_LEFT_TREE, True))
    left_dock.setVisible(show)
    if show and left_tree:
        left_tree.schedule_auto_fit(60)


def init_tag_trees() -> None:
    global left_tree, left_dock
    if not mw or left_dock is not None:
        return
    left_tree = LeftTagTree()
    left_dock = QDockWidget("Concept Tags", mw)
    left_dock.setObjectName("LeftTagDock")
    left_dock.setWidget(left_tree)
    left_dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
    left_dock.setMinimumWidth(150)
    left_dock.setMaximumWidth(620)
    left_dock.setTitleBarWidget(CustomDockTitle("Concept Tags", left_dock))
    apply_mygo_theme()
    mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, left_dock)
    arrange_schema_dock()
    left_dock.setVisible(False)


def initialize_plugin() -> None:
    global _plugin_initialized, _hooks_registered
    if _plugin_initialized:
        return
    _plugin_initialized = True
    init_tag_trees()
    if gui_hooks is not None and not _hooks_registered:
        _hooks_registered = True
        gui_hooks.reviewer_did_show_question.append(lambda card: left_tree.update_for_note(card.note()) if (left_tree and card) else None)
        gui_hooks.reviewer_did_show_answer.append(lambda card: left_tree.update_for_note(card.note()) if (left_tree and card) else None)
        gui_hooks.state_did_change.append(lambda _n, _o: update_trees_visibility())


def cleanup_plugin() -> None:
    global left_tree, left_dock, _plugin_initialized
    _plugin_initialized = False
    if left_dock is not None:
        left_dock.setVisible(False)
        left_dock.deleteLater()
        left_dock = None
    left_tree = None


if gui_hooks is not None and mw is not None:
    gui_hooks.profile_did_open.append(lambda: initialize_plugin())
    gui_hooks.profile_will_close.append(lambda: cleanup_plugin())
