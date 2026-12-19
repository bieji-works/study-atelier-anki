# -*- coding: utf-8 -*-

import json
import os
import traceback
import copy
import threading
import uuid
from typing import Dict, Optional, List, TYPE_CHECKING
from datetime import date, datetime

from aqt import mw
from aqt.qt import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView, QPushButton, QLineEdit, QSpinBox,
    QLabel, QDialogButtonBox, QMessageBox, QWidget, Qt, QTimer, QShortcut, QKeySequence,
    QCalendarWidget, QDate, QCheckBox, QDateEdit, QFrame,
    QFormLayout, QComboBox, QTabWidget, QRadioButton, QButtonGroup, QObject,
    pyqtSignal as _pyqtSignal,
    QSizePolicy,
    QFont, QColor, QPainter, QPen, QBrush, QRectF, QIcon, QToolButton,
    QTextEdit, QTextCharFormat,
    QApplication,
    QDesktopServices, QUrl
)
from aqt.utils import showInfo, tooltip

# --- Addon Imports ---
try:
    from .learning_plan import PlanItemConfig, LearningPlanManager
except ImportError:
    PlanItemConfig = Dict; LearningPlanManager = None

try:
    from .gamification import ADDON_NAME, GamificationManager
except ImportError:
    ADDON_NAME = "GamificationPlusDailyWidgets_ConfigImportFailed"; GamificationManager = None

try:
    from .deadline_bar import DeadlineManager, DEADLINE_CONFIG_KEY
except ImportError:
    DeadlineManager = None; DEADLINE_CONFIG_KEY = "deadline_import_fail"

is_night_mode = False
try:
    if mw and mw.pm.night_mode():
        is_night_mode = True
except Exception:
    pass


def _is_night_mode() -> bool:
    try:
        if mw and getattr(mw, "pm", None):
            return bool(mw.pm.night_mode())
    except Exception:
        pass
    return bool(is_night_mode)


def _is_zh_ui() -> bool:
    try:
        from .locales import _current_lang
        return str(_current_lang() or "").lower().startswith("zh")
    except Exception:
        return True

# --- Translation ---
try:
    from .locales import _
except ImportError:
    def _(text): return text  # type: ignore

# --- Theme ---
try:
    from .theme import dialog_palette as _palette, FONT_FAMILY as _FONT_FAMILY
except ImportError:
    def _palette(night): return {}  # type: ignore
    _FONT_FAMILY = "sans-serif"

# --- Stylesheets ---

def _build_style(night: bool) -> str:
    c = _palette(night)
    return f"""
    QDialog {{
        background-color: {c['bg']};
        font-family: {_FONT_FAMILY};
        font-size: 13px;
        color: {c['text']};
    }}

    QFrame#CardFrame {{
        background-color: {c['surface']};
        border-radius: 12px;
        border: 1px solid {c['grey_light']};
    }}

    QLabel {{ color: {c['text']}; }}
    QLabel#HeaderLabel {{ font-size: 16px; font-weight: 700; color: {c['text']}; margin-bottom: 4px; }}
    QLabel#SubLabel {{ color: {c['text_muted']}; font-size: 12px; }}

    QLineEdit, QTimeEdit, QSpinBox, QDateEdit, QTextEdit, QComboBox {{
        background-color: {c['surface']}; border: 1px solid {c['grey_mid']}; border-radius: 8px; padding: 6px 8px; color: {c['text']};
    }}
    QLineEdit:focus, QTimeEdit:focus, QSpinBox:focus, QDateEdit:focus, QTextEdit:focus, QComboBox:focus {{ border: 2px solid {c['blue_bright']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QTabWidget::pane {{
        background-color: {c['surface']}; border: 1px solid {c['grey_light']}; border-radius: 10px; top: -1px;
    }}
    QTabBar::tab {{
        background: transparent; color: {c['text_muted']}; padding: 7px 14px; font-weight: 600;
        border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 4px;
    }}
    QTabBar::tab:selected {{
        background-color: {c['surface']}; color: {c['text']};
        border: 1px solid {c['grey_light']}; border-bottom: 2px solid {c['blue']};
    }}
    QRadioButton {{ color: {c['text']}; spacing: 6px; }}

    QPushButton {{
        background-color: {c['blue']}; color: white; border-radius: 8px; padding: 6px 16px; font-weight: 600; border: {c['blue_border']};
    }}
    QPushButton:hover {{ background-color: {c['blue_hover']}; }}
    QPushButton:pressed {{ background-color: {c['blue_pressed']}; }}
    QPushButton:disabled {{ background-color: {c['grey_light']}; color: {c['text_faint']}; border: none; }}

    QPushButton#SecondaryButton {{ background-color: {c['grey_light']}; color: {c['text']}; border: {c['red_border'].replace('A00000','404040') if night else 'none'}; }}
    QPushButton#SecondaryButton:hover {{ background-color: {c['grey_mid']}; }}

    QPushButton#DangerButton {{ background-color: {c['red']}; color: white; border: {c['red_border']}; }}
    QPushButton#DangerButton:hover {{ background-color: {c['red_hover']}; }}

    QTableWidget {{
        background-color: {c['surface']}; border: 1px solid {c['grey_light']}; border-radius: 8px; color: {c['text']};
        selection-background-color: {c['selection_bg']}; selection-color: {c['blue_bright']}; gridline-color: {c['grey_light']};
    }}
    QHeaderView::section {{
        background-color: {c['surface']}; border: none; border-bottom: 1px solid {c['grey_light']};
        padding: 6px; font-weight: bold; color: {c['text_muted']};
    }}

    QCalendarWidget {{ background-color: {c['surface']}; border: none; }}
    QCalendarWidget QWidget {{ alternate-background-color: {c['surface']}; background-color: {c['surface']}; color: {c['text']}; }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{
        background-color: {c['surface']}; border-bottom: 1px solid {c['hover_subtle']};
    }}
    QCalendarWidget QToolButton {{
        color: {c['text']}; background-color: transparent; border: none;
        border-radius: 7px; padding: 3px 7px;
    }}
    QCalendarWidget QToolButton:hover {{ background-color: {c['hover_subtle']}; }}
    QCalendarWidget QToolButton:pressed {{ background-color: {c['grey_light']}; }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth,
    QCalendarWidget QToolButton#qt_calendar_nextmonth {{
        color: {c['text_muted']}; border-radius: 14px; padding: 0;
        font-size: 24px; font-weight: 400;
    }}
    QCalendarWidget QToolButton#qt_calendar_prevmonth:hover,
    QCalendarWidget QToolButton#qt_calendar_nextmonth:hover {{
        color: {c['blue_accent']}; background-color: {c['hover_subtle']};
    }}
    QCalendarWidget QToolButton#qt_calendar_monthbutton,
    QCalendarWidget QToolButton#qt_calendar_yearbutton {{
        color: {c['text']}; font-size: 14px; font-weight: 600;
    }}
    QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
    QCalendarWidget QSpinBox {{
        color: {c['text']}; background: {c['surface']}; border: 1px solid {c['grey_mid']};
        border-radius: 6px; padding: 2px 5px;
        selection-background-color: {c['selection_bg']}; selection-color: {c['text']};
    }}
    QCalendarWidget QAbstractItemView:enabled {{
        color: {c['text']}; background-color: {c['surface']};
        selection-background-color: transparent; selection-color: {c['text']};
        border: none; outline: none;
    }}
    QCalendarWidget QAbstractItemView:disabled {{ color: {c['text_faint']}; }}

    QCheckBox {{ color: {c['text']}; }}
"""

# Styles computed per-instance at widget creation time (not cached here).


class StudyPlanCalendarWidget(QCalendarWidget):
    """Clean, theme-aware calendar without platform-specific Qt chrome.

    QCalendarWidget intentionally exposes ``paintCell()`` for custom day
    rendering.  Keeping the customization there preserves Qt's native date
    model, keyboard navigation and accessibility while avoiding fragile
    delegates or per-cell child widgets.
    """

    _SELECTION_DIAMETER = 32.0
    _PLAN_DOT_DIAMETER = 5.0

    def __init__(self, night: bool, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setLocale(_ui_locale())
        colors = _palette(night)
        # Qt gives weekends a red foreground by default, independently of QSS.
        # Match ordinary dates while preserving native selection/out-of-month styling.
        for weekday in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            weekend_format = QTextCharFormat(self.weekdayTextFormat(weekday))
            weekend_format.setForeground(QBrush(QColor(colors["text"])))
            self.setWeekdayTextFormat(weekday, weekend_format)
        self._surface_color = QColor(colors["surface"])
        self._accent_color = QColor(colors["blue_accent"])
        self._selected_text_color = QColor("#FFFFFF")
        self._plan_dates: set[int] = set()
        self._configure_navigation_buttons()

    def _configure_navigation_buttons(self) -> None:
        """Replace style-dependent native arrows with quiet text chevrons.

        The internal object names have been stable throughout Qt 6.  Missing
        buttons are simply ignored, so a future Qt change falls back to its
        native icons instead of breaking the calendar.
        """
        buttons = (
            ("qt_calendar_prevmonth", "\u2039"),
            ("qt_calendar_nextmonth", "\u203a"),
        )
        for object_name, chevron in buttons:
            button = self.findChild(QToolButton, object_name)
            if button is None:
                continue
            button.setIcon(QIcon())
            button.setText(chevron)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setFixedSize(28, 28)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_plan_dates(self, dates: List[QDate]) -> None:
        """Replace all plan markers atomically and discard invalid dates."""
        updated = {
            value.toJulianDay()
            for value in dates
            if isinstance(value, QDate) and value.isValid()
        }
        if updated == self._plan_dates:
            return
        self._plan_dates = updated
        self.updateCells()

    def _day_circle(self, rect) -> QRectF:
        available = max(18.0, min(float(rect.width()), float(rect.height())) - 8.0)
        diameter = min(self._SELECTION_DIAMETER, available)
        center = rect.center()
        return QRectF(
            center.x() - diameter / 2.0,
            center.y() - diameter / 2.0,
            diameter,
            diameter,
        )

    def paintCell(self, painter: QPainter, rect, cell_date: QDate) -> None:  # noqa: N802 - Qt API
        selected = cell_date == self.selectedDate()
        today = cell_date == QDate.currentDate()
        has_plan = cell_date.toJulianDay() in self._plan_dates

        if not selected:
            super().paintCell(painter, rect, cell_date)

        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            circle = self._day_circle(rect)

            if selected:
                # Fully repaint the selected cell so Qt's platform-specific
                # rectangular selection cannot remain visible underneath.
                painter.fillRect(rect, self._surface_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(self._accent_color))
                painter.drawEllipse(circle)

                font = painter.font()
                font.setWeight(QFont.Weight.DemiBold)
                painter.setFont(font)
                painter.setPen(self._selected_text_color)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(cell_date.day()))
            elif today:
                pen = QPen(self._accent_color)
                pen.setWidthF(1.5)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(circle.adjusted(1.0, 1.0, -1.0, -1.0))

            if has_plan:
                # A compact dot communicates that work is planned without
                # competing with the selected-date circle.
                dot_diameter = self._PLAN_DOT_DIAMETER
                dot_y = min(
                    float(rect.bottom()) - dot_diameter - 2.0,
                    circle.bottom() + 4.0,
                )
                dot = QRectF(
                    float(rect.center().x()) - dot_diameter / 2.0,
                    dot_y,
                    dot_diameter,
                    dot_diameter,
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(self._accent_color))
                painter.drawEllipse(dot)
        finally:
            painter.restore()

class _PlanGenBridge(QObject):
    """Thread-safe signal bridge delivering background LLM plan results to Qt main thread."""
    finished = _pyqtSignal(bool, object, str)


class AIPlanHelperDialog(QDialog):
    """Connected AI study-plan generator + live prompt/JSON fallback dialog."""

    def __init__(
        self,
        parent: QWidget,
        current_plan: Optional[Dict] = None,
        selected_date: Optional[QDate] = None,
        deadlines: Optional[List[Dict]] = None,
    ):
        super().__init__(parent)
        from . import study_plan_ai

        self._zh = _is_zh_ui()
        self._current_plan = copy.deepcopy(current_plan) if isinstance(current_plan, dict) else {}
        self._deadlines = list(deadlines or [])
        sel_iso = selected_date.toString(Qt.DateFormat.ISODate) if isinstance(selected_date, QDate) and selected_date.isValid() else None
        self._ctx = study_plan_ai.extract_plan_context(self._current_plan, sel_iso, self._deadlines)
        self._llm_status = study_plan_ai.get_llm_status()

        self.setWindowTitle(_("AI Study Plan Generator Helper"))
        self.resize(780, 760)
        self.setMinimumSize(600, 560)
        self.setStyleSheet(_build_style(_is_night_mode()))

        self.imported_plan: Optional[Dict] = None
        self.import_mode: str = "merge"
        self._parsed_plan: Optional[Dict] = None
        self._generating: bool = False
        self._closed: bool = False

        self._bridge = _PlanGenBridge(self)
        self._bridge.finished.connect(self._on_llm_finished)
        self._parse_timer = QTimer(self)
        self._parse_timer.setSingleShot(True)
        self._parse_timer.timeout.connect(self._try_parse_json_live)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(18, 16, 18, 16)

        # ── 1. Parameters & Auto-linked Context Card ──────────────────────
        param_frame = QFrame()
        param_frame.setObjectName("CardFrame")
        param_layout = QVBoxLayout(param_frame)
        param_layout.setContentsMargins(16, 14, 16, 14)
        param_layout.setSpacing(10)

        head_row = QHBoxLayout()
        title_lbl = QLabel(_("AI Plan Generator"))
        title_lbl.setObjectName("HeaderLabel")
        head_row.addWidget(title_lbl)
        head_row.addStretch()

        ctx_summary = (
            f"已关联 {self._ctx['subject_count']} 项主题 · {self._ctx['planned_days']} 天计划 · {self._ctx['deadline_count']} 个截止日期"
            if self._zh
            else f"Linked: {self._ctx['subject_count']} subject(s) · {self._ctx['planned_days']} planned day(s) · {self._ctx['deadline_count']} deadline(s)"
        )
        self._ctx_badge = QLabel(ctx_summary)
        self._ctx_badge.setObjectName("SubLabel")
        head_row.addWidget(self._ctx_badge)
        param_layout.addLayout(head_row)

        # Row 1: Start date, End date, Daily budget (min)
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        start_d = QDate.fromString(self._ctx["start_date"], "yyyy-MM-dd")
        end_d = QDate.fromString(self._ctx["end_date"], "yyyy-MM-dd")
        if not start_d.isValid():
            start_d = QDate.currentDate()
        if not end_d.isValid() or end_d < start_d:
            end_d = start_d.addDays(13)

        self.start_date_edit = QDateEdit(start_d)
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.start_date_edit.setFixedWidth(122)

        self.end_date_edit = QDateEdit(end_d)
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.end_date_edit.setFixedWidth(122)

        self.daily_budget_spin = QSpinBox()
        self.daily_budget_spin.setRange(15, 480)
        self.daily_budget_spin.setSingleStep(10)
        self.daily_budget_spin.setValue(int(self._ctx.get("daily_minutes") or 60))
        self.daily_budget_spin.setSuffix(_(" min"))
        self.daily_budget_spin.setFixedWidth(104)

        row1.addWidget(QLabel(_("Start:")))
        row1.addWidget(self.start_date_edit)
        row1.addWidget(QLabel(_("End:")))
        row1.addWidget(self.end_date_edit)
        row1.addStretch()
        row1.addWidget(QLabel(_("Daily Budget:")))
        row1.addWidget(self.daily_budget_spin)
        param_layout.addLayout(row1)

        # Row 2: Subjects / Topics
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(QLabel(_("Subjects:")))
        self.subjects_edit = QLineEdit()
        default_subj_txt = (
            self._ctx["suggested_subjects_text"]
            if self._zh
            else self._ctx["suggested_subjects_en"]
        )
        self.subjects_edit.setText(default_subj_txt)
        self.subjects_edit.setPlaceholderText(
            "例如：逻辑学（40分钟）、统计学（30分钟）" if self._zh else "e.g., Logic (40m), Statistics (30m)"
        )
        row2.addWidget(self.subjects_edit, 1)
        param_layout.addLayout(row2)

        # Row 3: Strategy + Days off
        row3 = QHBoxLayout()
        row3.setSpacing(8)
        row3.addWidget(QLabel(_("Strategy:")))
        self.strategy_combo = QComboBox()
        if self._zh:
            self.strategy_combo.addItems([
                "均衡推进（按日稳步分配）",
                "截止前冲刺（前期打基础、临近截止日期加量）",
                "间隔巩固（新学与回顾交替，预留缓冲日）",
                "轻度保持（每天专注 1~2 项核心任务）",
            ])
        else:
            self.strategy_combo.addItems([
                "Balanced steady pacing",
                "Deadline ramp-up (heavier near deadline)",
                "Spaced consolidation with buffer days",
                "Light consistency (1-2 core items/day)",
            ])
        row3.addWidget(self.strategy_combo, 1)
        row3.addWidget(QLabel(_("Days Off:")))
        self.days_off_edit = QLineEdit()
        self.days_off_edit.setFixedWidth(160)
        self.days_off_edit.setPlaceholderText("例如：周日（可留空）" if self._zh else "e.g., Sundays (optional)")
        row3.addWidget(self.days_off_edit)
        param_layout.addLayout(row3)

        # Row 4: Extra instructions + deadline hint
        row4 = QHBoxLayout()
        row4.setSpacing(8)
        row4.addWidget(QLabel(_("Notes:")))
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText(
            "可选补充要求，例如：周末可多学30分钟；优先安排逻辑学"
            if self._zh
            else "Optional notes, e.g., Extra 30m on weekends; prioritize core subject first"
        )
        row4.addWidget(self.notes_edit, 1)
        param_layout.addLayout(row4)

        if self._ctx["deadline_count"] > 0:
            dl_line = self._ctx["deadlines_summary_zh"] if self._zh else self._ctx["deadlines_summary_en"]
            dl_hint = QLabel((f"已自动参考截止日期：{dl_line}" if self._zh else f"Linked deadlines: {dl_line}"))
            dl_hint.setObjectName("SubLabel")
            dl_hint.setWordWrap(True)
            param_layout.addWidget(dl_hint)

        # Action row inside Param Card: LLM status + Copy Prompt + One-click Generate
        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        if self._llm_status.get("is_ready"):
            lbl_name = self._llm_status["label_zh"] if self._zh else self._llm_status["label_en"]
            model_name = self._llm_status.get("model") or ""
            status_txt = f"● {lbl_name} ({model_name})" if self._zh else f"● {lbl_name} ({model_name})"
            status_color = _palette(_is_night_mode()).get("blue", "#4d8a60")
        else:
            status_txt = (
                "○ 未连接内置大模型（可在「设置 → 主页」开启，或下方复制提示词给外部 AI）"
                if self._zh
                else "○ Built-in AI not configured (set up in Settings > Home, or copy prompt below)"
            )
            status_color = _palette(_is_night_mode()).get("text_muted", "#777")
        self.llm_status_lbl = QLabel(status_txt)
        self.llm_status_lbl.setWordWrap(True)
        self.llm_status_lbl.setStyleSheet(f"color: {status_color}; font-size: 12px; font-weight: 600;")
        act_row.addWidget(self.llm_status_lbl, 1)

        self.copy_prompt_btn = QPushButton(_("Copy Prompt"))
        self.copy_prompt_btn.setObjectName("SecondaryButton")
        self.copy_prompt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_prompt_btn.clicked.connect(self.copy_prompt_to_clipboard)
        act_row.addWidget(self.copy_prompt_btn)

        self.generate_btn = QPushButton(_("Generate with Built-in AI"))
        self.generate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.generate_btn.setEnabled(bool(self._llm_status.get("is_ready")))
        if not self._llm_status.get("is_ready"):
            self.generate_btn.setToolTip(
                "请先在「设置 → 主页 → AI 思维与卡片」填写 API Key 并启用"
                if self._zh
                else "Enable and configure your LLM API key in Settings > Home first."
            )
        self.generate_btn.clicked.connect(self._start_llm_generation)
        act_row.addWidget(self.generate_btn)
        param_layout.addLayout(act_row)

        layout.addWidget(param_frame)

        # ── 2. Preview & Prompt/JSON Tabs ─────────────────────────────────
        self.tabs = QTabWidget()

        # Tab 1: Schedule Preview
        preview_tab = QWidget()
        preview_layout = QVBoxLayout(preview_tab)
        preview_layout.setContentsMargins(12, 12, 12, 12)
        preview_layout.setSpacing(6)
        self.preview_status_lbl = QLabel(
            "点击上方「用内置模型生成」，或在「提示词与 JSON」标签粘贴外部 AI 返回的 JSON。"
            if self._zh
            else "Click 'Generate with Built-in AI' above, or paste external AI JSON in the 'Prompt & JSON' tab."
        )
        self.preview_status_lbl.setObjectName("SubLabel")
        self.preview_status_lbl.setWordWrap(True)
        preview_layout.addWidget(self.preview_status_lbl)

        self.preview_edit = QTextEdit()
        self.preview_edit.setReadOnly(True)
        self.preview_edit.setPlaceholderText(
            "生成的每日学习排期预览将显示在这里……" if self._zh else "Generated schedule preview will appear here..."
        )
        preview_layout.addWidget(self.preview_edit, 1)
        self.tabs.addTab(preview_tab, _("Schedule Preview"))

        # Tab 2: Live Prompt + Manual JSON Fallback
        manual_tab = QWidget()
        manual_layout = QVBoxLayout(manual_tab)
        manual_layout.setContentsMargins(12, 12, 12, 12)
        manual_layout.setSpacing(8)

        prompt_lbl = QLabel(_("Auto-populated Prompt (updates as you edit parameters above):"))
        prompt_lbl.setObjectName("SubLabel")
        manual_layout.addWidget(prompt_lbl)

        self.prompt_text_edit = QTextEdit()
        self.prompt_text_edit.setFixedHeight(145)
        manual_layout.addWidget(self.prompt_text_edit)

        json_head = QHBoxLayout()
        json_lbl = QLabel(_("Step 2: Paste JSON Result"))
        json_lbl.setObjectName("SubLabel")
        json_head.addWidget(json_lbl)
        json_head.addStretch()
        self.parse_btn = QPushButton(_("Parse & Preview"))
        self.parse_btn.setObjectName("SecondaryButton")
        self.parse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.parse_btn.clicked.connect(self._parse_and_show_preview)
        json_head.addWidget(self.parse_btn)
        manual_layout.addLayout(json_head)

        self.json_input_area = QTextEdit()
        self.json_input_area.setPlaceholderText(_("Paste the { ... } JSON code here..."))
        self.json_input_area.setFont(QFont("Courier New", 12))
        manual_layout.addWidget(self.json_input_area, 1)
        self.tabs.addTab(manual_tab, _("Prompt & Manual JSON"))

        layout.addWidget(self.tabs, 1)

        # ── 3. Bottom Import Mode & Buttons ───────────────────────────────
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        self.mode_group = QButtonGroup(self)
        self.merge_radio = QRadioButton(_("Merge into existing plan (keep other dates)"))
        self.replace_radio = QRadioButton(_("Replace entire plan"))
        self.merge_radio.setChecked(True)
        self.mode_group.addButton(self.merge_radio)
        self.mode_group.addButton(self.replace_radio)
        bottom_row.addWidget(self.merge_radio)
        bottom_row.addWidget(self.replace_radio)
        bottom_row.addStretch()

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        from .locales import translate_standard_buttons
        translate_standard_buttons(self.button_box)
        self.import_btn = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        self.import_btn.setText(_("Apply to Study Plan"))
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.setEnabled(False)
        cancel_btn = self.button_box.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        bottom_row.addWidget(self.button_box)

        layout.addLayout(bottom_row)

        # Connect live signals
        for w in (self.start_date_edit, self.end_date_edit):
            w.dateChanged.connect(self._refresh_prompt_preview)
        self.daily_budget_spin.valueChanged.connect(self._refresh_prompt_preview)
        self.subjects_edit.textChanged.connect(self._refresh_prompt_preview)
        self.strategy_combo.currentIndexChanged.connect(self._refresh_prompt_preview)
        self.days_off_edit.textChanged.connect(self._refresh_prompt_preview)
        self.notes_edit.textChanged.connect(self._refresh_prompt_preview)
        self.json_input_area.textChanged.connect(self._on_json_text_changed)

        self._refresh_prompt_preview()

    def _collect_requirements(self) -> Dict:
        return {
            "start_date": self.start_date_edit.date().toString("yyyy-MM-dd"),
            "end_date": self.end_date_edit.date().toString("yyyy-MM-dd"),
            "subjects_text": self.subjects_edit.text().strip(),
            "daily_minutes": int(self.daily_budget_spin.value()),
            "days_off": self.days_off_edit.text().strip(),
            "strategy": self.strategy_combo.currentText().strip(),
            "extra_notes": self.notes_edit.text().strip(),
            "existing_summary": self._ctx["existing_summary_zh"] if self._zh else self._ctx["existing_summary_en"],
            "deadlines_summary": self._ctx["deadlines_summary_zh"] if self._zh else self._ctx["deadlines_summary_en"],
        }

    def _refresh_prompt_preview(self):
        from . import study_plan_ai
        prompts = study_plan_ai.build_study_plan_prompts(self._collect_requirements(), zh=self._zh)
        self.prompt_text_edit.setPlainText(prompts["copyable"])

    def copy_prompt_to_clipboard(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.prompt_text_edit.toPlainText())
        tooltip(_("Prompt copied to clipboard!"), parent=self)

    def _on_json_text_changed(self):
        self._parsed_plan = None
        has_txt = bool(self.json_input_area.toPlainText().strip())
        self.import_btn.setEnabled(has_txt)
        if has_txt:
            self._parse_timer.start(260)
        else:
            self._parse_timer.stop()
            self.preview_edit.clear()

    def _try_parse_json_live(self):
        raw = self.json_input_area.toPlainText().strip()
        if not raw:
            return
        from . import study_plan_ai
        try:
            obj = study_plan_ai.extract_json_object(raw)
            plan, dropped = study_plan_ai.sanitize_study_plan(obj)
            if plan:
                self._parsed_plan = plan
                self.preview_edit.setPlainText(study_plan_ai.format_plan_preview(plan, zh=self._zh))
                warn_tail = (f"（已跳过 {len(dropped)} 条无效项）" if self._zh else f" ({len(dropped)} invalid skipped)") if dropped else ""
                self.preview_status_lbl.setText(
                    ("已解析 JSON，可确认后应用到学习计划" if self._zh else "JSON parsed cleanly and ready to apply") + warn_tail
                )
                self.import_btn.setEnabled(True)
        except Exception:
            pass

    def _parse_and_show_preview(self):
        raw = self.json_input_area.toPlainText().strip()
        if not raw:
            return
        from . import study_plan_ai
        try:
            obj = study_plan_ai.extract_json_object(raw)
            plan, dropped = study_plan_ai.sanitize_study_plan(obj)
            if not plan:
                raise ValueError("No valid YYYYMMDD schedule entries found.")
            self._parsed_plan = plan
            self.preview_edit.setPlainText(study_plan_ai.format_plan_preview(plan, zh=self._zh))
            warn_tail = (f"（已跳过 {len(dropped)} 条无效项）" if self._zh else f" ({len(dropped)} invalid skipped)") if dropped else ""
            self.preview_status_lbl.setText(
                ("已解析 JSON，确认下方模式后点「应用到学习计划」即可。" if self._zh else "Parsed JSON preview ready.") + warn_tail
            )
            self.import_btn.setEnabled(True)
            self.tabs.setCurrentIndex(0)
        except Exception as exc:
            QMessageBox.critical(self, _("Import Error"), f"{_('Invalid JSON.')}\n{exc}")

    def _start_llm_generation(self):
        if self._generating:
            return
        from . import study_plan_ai

        req = self._collect_requirements()
        if self.end_date_edit.date() < self.start_date_edit.date():
            QMessageBox.warning(
                self,
                _("AI Plan Generator"),
                "结束日期不能早于开始日期。" if self._zh else "End date cannot be earlier than start date.",
            )
            return

        settings_snap = study_plan_ai.load_current_addon_settings()
        self._generating = True
        self.generate_btn.setEnabled(False)
        self.generate_btn.setText(_("Generating..."))
        self.preview_status_lbl.setText(
            "正在结合你的科目、时长与截止日期向模型请求排期……" if self._zh else "Generating multi-day schedule from your context..."
        )
        self.tabs.setCurrentIndex(0)

        zh_flag = self._zh

        def _worker():
            try:
                res = study_plan_ai.generate_study_plan_via_llm(req, zh=zh_flag, settings=settings_snap)
                self._bridge.finished.emit(True, res, "")
            except Exception as exc:
                self._bridge.finished.emit(False, None, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_llm_finished(self, ok: bool, payload: object, err: str):
        if self._closed:
            return
        self._generating = False
        self.generate_btn.setEnabled(bool(self._llm_status.get("is_ready")))
        self.generate_btn.setText(_("Generate with Built-in AI"))

        if not ok or not isinstance(payload, dict):
            self.preview_status_lbl.setText(
                (f"生成失败：{err}" if self._zh else f"Generation failed: {err}")
            )
            QMessageBox.warning(
                self,
                _("AI Plan Generator"),
                (f"未能生成学习计划：\n{err}" if self._zh else f"Could not generate plan:\n{err}"),
            )
            return

        from . import study_plan_ai
        plan = payload.get("plan") or {}
        dropped = payload.get("dropped") or []
        provider_label = str(payload.get("provider_label") or "AI")
        model = str(payload.get("model") or "")

        self._parsed_plan = plan
        self.json_input_area.blockSignals(True)
        self.json_input_area.setPlainText(json.dumps(plan, indent=2, ensure_ascii=False))
        self.json_input_area.blockSignals(False)

        self.preview_edit.setPlainText(study_plan_ai.format_plan_preview(plan, zh=self._zh))
        warn_tail = (f"；已跳过 {len(dropped)} 条无效项" if self._zh else f"; skipped {len(dropped)} invalid") if dropped else ""
        self.preview_status_lbl.setText(
            (f"已由 {provider_label} ({model}) 生成排期，请核对后点击右下角「应用到学习计划」{warn_tail}"
             if self._zh
             else f"Generated by {provider_label} ({model}). Review below and click 'Apply to Study Plan'{warn_tail}.")
        )
        self.import_btn.setEnabled(True)
        self.tabs.setCurrentIndex(0)

    def done(self, result: int):
        self._closed = True
        self._parse_timer.stop()
        super().done(result)

    def accept(self):
        from . import study_plan_ai

        plan = self._parsed_plan
        dropped: List[str] = []
        raw_txt = self.json_input_area.toPlainText().strip()
        if plan is None:
            if not raw_txt:
                return
            try:
                parsed = study_plan_ai.extract_json_object(raw_txt)
                plan, dropped = study_plan_ai.sanitize_study_plan(parsed)
                if not plan:
                    raise ValueError("No valid YYYYMMDD entries found.")
            except Exception as exc:
                traceback.print_exc()
                QMessageBox.critical(self, _("Import Error"), f"{_('Invalid JSON.')}\n{exc}")
                return

        if dropped:
            QMessageBox.warning(
                self,
                _("Import Error"),
                f"{len(dropped)} invalid entr{'y was' if len(dropped) == 1 else 'ies were'} skipped:\n"
                + "\n".join(dropped[:8])
                + ("\n…" if len(dropped) > 8 else ""),
            )

        self.imported_plan = plan
        self.import_mode = "replace" if self.replace_radio.isChecked() else "merge"
        super().accept()


class LearningPlanConfigDialog(QDialog):
    """Dialog to configure subjects/times (JSON) and Deadline Bar settings."""

    DATE_FORMAT = "yyyyMMdd"
    DEADLINE_DATE_FORMAT = "%Y-%m-%d"

    def __init__(self, config_json_path: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._zh = _is_zh_ui()
        self.setStyleSheet(_build_style(_is_night_mode()))
        
        if not config_json_path:
            QTimer.singleShot(0, self.reject)
            return

        self.config_json_path = config_json_path
        self.config_changed = False 
        self.deadline_config_changed = False 
        self.current_full_plan: Dict[str, Dict[str, PlanItemConfig]] = {}
        self.selected_date: QDate = QDate.currentDate()

        self.deadline_manager: Optional['DeadlineManager'] = getattr(mw, 'deadline_manager', None)
        if not self.deadline_manager and DeadlineManager is not None:
             try: self.deadline_manager = DeadlineManager()
             except Exception: self.deadline_manager = None

        self.setWindowTitle(_("Configure Study Plan & Deadline"))
        
        self.resize(1000, 720)
        self.setMinimumSize(780, 540)

        main_layout = QHBoxLayout(self)
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(20, 20, 20, 20)

        left_panel = QFrame()
        left_panel.setObjectName("CardFrame")
        left_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(10, 15, 10, 10)

        cal_label = QLabel(_("Select Date"))
        cal_label.setObjectName("HeaderLabel")
        cal_label.setContentsMargins(5, 0, 0, 5)
        left_layout.addWidget(cal_label)

        self.calendar = StudyPlanCalendarWidget(_is_night_mode())
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setGridVisible(False)
        self.calendar.setSelectedDate(self.selected_date)
        self.calendar.selectionChanged.connect(self.on_date_selected)
        
        self.calendar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        left_layout.addWidget(self.calendar)
        
        main_layout.addWidget(left_panel, 1)

        right_panel_layout = QVBoxLayout()
        right_panel_layout.setSpacing(15)

        plan_card = QFrame()
        plan_card.setObjectName("CardFrame")
        
        plan_layout = QVBoxLayout(plan_card)
        plan_layout.setContentsMargins(20, 20, 20, 20)

        date_header_row = QHBoxLayout()
        self.selected_date_label = QLabel(_("Plan for: {}").format(self.selected_date.toString(Qt.DateFormat.ISODate)))
        self.selected_date_label.setObjectName("HeaderLabel")
        date_header_row.addWidget(self.selected_date_label)
        date_header_row.addStretch()
        self.day_total_label = QLabel("")
        self.day_total_label.setObjectName("SubLabel")
        date_header_row.addWidget(self.day_total_label)
        plan_layout.addLayout(date_header_row)

        input_layout = QHBoxLayout()
        self.subject_input = QLineEdit()
        self.subject_input.setPlaceholderText(
            "科目或主题（例如：逻辑学、统计学）" if self._zh else "Subject (e.g., Logic, Statistics)"
        )
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(5, 720)
        self.duration_spin.setSingleStep(5)
        self.duration_spin.setValue(45)
        self.duration_spin.setSuffix(_(" min"))
        self.duration_spin.setFixedWidth(104)
        
        self.add_button = QPushButton(_("Add"))
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self.add_or_update_item_for_selected_date)

        input_layout.addWidget(self.subject_input)
        input_layout.addWidget(QLabel(_("Duration:")))
        input_layout.addWidget(self.duration_spin)
        input_layout.addWidget(self.add_button)
        plan_layout.addLayout(input_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels([_("Subject"), _("Duration")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 110)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.itemSelectionChanged.connect(self.on_table_item_selection_changed)
        self.table.itemDoubleClicked.connect(self.load_selected_item_for_edit)
        plan_layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        self.timeline_button = QPushButton(_("View Timeline"))
        self.timeline_button.setObjectName("SecondaryButton")
        self.timeline_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timeline_button.clicked.connect(self.open_timeline_dialog)
        btn_layout.addWidget(self.timeline_button)
        btn_layout.addStretch()
        self.clear_plan_button = QPushButton(_("Clear All"))
        self.clear_plan_button.setObjectName("SecondaryButton")
        self.clear_plan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_plan_button.clicked.connect(self.clear_all_plan)
        btn_layout.addWidget(self.clear_plan_button)
        self.remove_button = QPushButton(_("Remove Selected"))
        self.remove_button.setObjectName("SecondaryButton")
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_button.clicked.connect(self.remove_item_from_selected_date)
        self.remove_button.setEnabled(False)
        btn_layout.addWidget(self.remove_button)
        plan_layout.addLayout(btn_layout)
        
        right_panel_layout.addWidget(plan_card, 2)

        deadline_card = QFrame()
        deadline_card.setObjectName("CardFrame")
        deadline_layout = QVBoxLayout(deadline_card)
        deadline_layout.setContentsMargins(15, 14, 15, 14)
        deadline_layout.setSpacing(8)

        dl_header_row = QHBoxLayout()
        dl_label = QLabel(_("Deadlines"))
        dl_label.setObjectName("HeaderLabel")
        dl_header_row.addWidget(dl_label)
        dl_header_row.addStretch()
        self.dl_summary_label = QLabel("")
        self.dl_summary_label.setObjectName("SubLabel")
        dl_header_row.addWidget(self.dl_summary_label)
        deadline_layout.addLayout(dl_header_row)

        dl_btn_row = QHBoxLayout()
        self.dl_view_btn = QPushButton(_("View Deadlines"))
        self.dl_view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dl_view_btn.setObjectName("SecondaryButton")
        self.dl_view_btn.clicked.connect(self._open_deadline_viewer)
        self.dl_config_btn = QPushButton(_("Configure Deadlines"))
        self.dl_config_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dl_config_btn.clicked.connect(self._open_deadline_config)
        dl_btn_row.addWidget(self.dl_view_btn)
        dl_btn_row.addStretch()
        dl_btn_row.addWidget(self.dl_config_btn)
        deadline_layout.addLayout(dl_btn_row)

        right_panel_layout.addWidget(deadline_card)

        ai_card = QFrame()
        ai_card.setObjectName("CardFrame")
        ai_layout = QHBoxLayout(ai_card)
        ai_layout.setContentsMargins(15, 14, 15, 14)

        ai_info_layout = QVBoxLayout()
        ai_title = QLabel(_("AI Plan Generator"))
        ai_title.setObjectName("HeaderLabel")
        self.ai_status_label = QLabel("")
        self.ai_status_label.setObjectName("SubLabel")
        self.ai_status_label.setWordWrap(True)
        ai_info_layout.addWidget(ai_title)
        ai_info_layout.addWidget(self.ai_status_label)
        
        self.ai_helper_button = QPushButton(_("Open AI Planner"))
        self.ai_helper_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_helper_button.clicked.connect(self.open_ai_helper_dialog)
        
        ai_layout.addLayout(ai_info_layout, 1)
        ai_layout.addWidget(self.ai_helper_button)
        
        right_panel_layout.addWidget(ai_card)

        action_layout = QHBoxLayout()
        action_layout.addStretch()
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        from .locales import translate_standard_buttons
        translate_standard_buttons(self.button_box)
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setObjectName("SecondaryButton")
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        action_layout.addWidget(self.button_box)
        
        right_panel_layout.addLayout(action_layout)
        main_layout.addLayout(right_panel_layout, 2)

        self.load_full_plan_from_file()
        self.load_deadline_data_into_ui()
        self._refresh_ai_card_status()
        self.on_date_selected()

        self.subject_input.returnPressed.connect(self.add_or_update_item_for_selected_date)

    def _refresh_ai_card_status(self):
        try:
            from . import study_plan_ai
            st = study_plan_ai.get_llm_status()
            if st.get("is_ready"):
                lbl = st["label_zh"] if self._zh else st["label_en"]
                txt = (
                    f"已连接 {lbl}（{st.get('model')}）· 自动带入上方科目、时长与截止日期一键排期"
                    if self._zh
                    else f"Connected: {lbl} ({st.get('model')}) · Auto-links subjects & deadlines"
                )
            else:
                txt = (
                    "自动带入上方科目、时长与截止日期；可在「设置→主页」开启大模型直连或复制给外部 AI"
                    if self._zh
                    else "Auto-links subjects & deadlines; enable LLM in Settings > Home or copy prompt"
                )
            self.ai_status_label.setText(txt)
        except Exception:
            self.ai_status_label.setText(_("Create a full schedule using ChatGPT."))

    def open_ai_helper_dialog(self):
        from . import study_plan_ai
        deadlines = []
        if self.deadline_manager:
            try:
                deadlines = self.deadline_manager.get_all_deadlines() or []
            except Exception:
                deadlines = []

        dialog = AIPlanHelperDialog(
            self,
            current_plan=self.current_full_plan,
            selected_date=self.selected_date,
            deadlines=deadlines,
        )
        if dialog.exec() and dialog.imported_plan is not None:
            mode = getattr(dialog, "import_mode", "merge")
            if mode == "replace" and self.current_full_plan:
                ans = QMessageBox.question(
                    self,
                    _("Confirm Import"),
                    _("Replace plan with AI generated one?"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return
            merged, stats = study_plan_ai.merge_study_plans(
                self.current_full_plan,
                dialog.imported_plan,
                mode=mode,
            )
            self.current_full_plan = merged
            self.config_changed = True
            self.update_calendar_highlights()
            self.load_plan_for_selected_date_into_table()
            self._refresh_ai_card_status()
            msg = (
                f"已应用 {stats['days_in_import']} 天排期（新增 {stats['days_added']} 天 / 更新 {stats['days_updated']} 天）"
                if self._zh
                else f"Applied {stats['days_in_import']} day(s) ({stats['days_added']} new, {stats['days_updated']} updated)"
            )
            tooltip(msg, parent=self)

    def _seconds_to_formatted_string(self, seconds: int) -> str:
        total_min = max(1, round(int(seconds or 0) / 60.0)) if seconds else 0
        hrs, mins = divmod(total_min, 60)
        if self._zh:
            if hrs and mins:
                return f"{hrs}小时 {mins}分钟"
            if hrs:
                return f"{hrs}小时"
            return f"{mins}分钟"
        return f"{hrs}h {mins}m" if hrs > 0 else f"{mins}m"

    def _load_plan_from_file(self) -> Dict:
        if not os.path.exists(self.config_json_path): return {}
        try:
            with open(self.config_json_path, 'r', encoding='utf-8') as f:
                value = json.load(f)
            return value if isinstance(value, dict) else {}
        except Exception as exc:
            print(f"SynapsePro: could not read study plan: {exc}")
            return {}

    def _save_plan_to_file(self):
        tmp_path = self.config_json_path + ".tmp"
        try:
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(self.current_full_plan, f, indent=4, ensure_ascii=False)
            os.replace(tmp_path, self.config_json_path)
        except Exception as e:
            try:
                if os.path.exists(tmp_path): os.remove(tmp_path)
            except OSError: pass
            QMessageBox.critical(self, _("Save Error"), f"{e}")

    def load_full_plan_from_file(self): self.current_full_plan = self._load_plan_from_file(); self.update_calendar_highlights()

    def update_calendar_highlights(self):
        plan_dates: List[QDate] = []
        for raw_date in self.current_full_plan:
            try:
                parsed = QDate.fromString(str(raw_date), self.DATE_FORMAT)
                if parsed.isValid():
                    plan_dates.append(parsed)
            except Exception:
                pass
        self.calendar.set_plan_dates(plan_dates)

    def on_date_selected(self):
        self.selected_date = self.calendar.selectedDate()
        self.selected_date_label.setText(_("Plan for: {}").format(_ui_locale().toString(self.selected_date, _ui_locale().FormatType.LongFormat)))
        self.load_plan_for_selected_date_into_table()
        self.subject_input.clear(); self.duration_spin.setValue(45)
        self.subject_input.setFocus(); self.table.clearSelection(); self.remove_button.setEnabled(False)

    def load_plan_for_selected_date_into_table(self):
        plan = self.current_full_plan.get(self.selected_date.toString("yyyyMMdd"), {})
        if not isinstance(plan, dict): plan = {}
        self.table.setRowCount(0); self.table.setSortingEnabled(False)
        day_total_sec = 0
        for s, c in plan.items():
            if not isinstance(c, dict): continue
            sec = int(c.get("target_seconds", 0) or 0)
            day_total_sec += max(0, sec)
            r = self.table.rowCount(); self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(s))
            i = QTableWidgetItem(self._seconds_to_formatted_string(sec))
            i.setData(Qt.ItemDataRole.UserRole, sec); i.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(r, 1, i)
        self.table.setSortingEnabled(True)
        if hasattr(self, "day_total_label"):
            if day_total_sec > 0:
                tot_txt = self._seconds_to_formatted_string(day_total_sec)
                self.day_total_label.setText(f"当日合计：{tot_txt}" if self._zh else f"Day total: {tot_txt}")
            else:
                self.day_total_label.setText("当日暂无任务" if self._zh else "No tasks")

    def on_table_item_selection_changed(self): self.remove_button.setEnabled(bool(self.table.selectedItems()))

    def load_selected_item_for_edit(self):
        if not (rows := self.table.selectionModel().selectedRows()): return
        self.subject_input.setText(self.table.item(rows[0].row(), 0).text())
        sec = int(self.table.item(rows[0].row(), 1).data(Qt.ItemDataRole.UserRole) or 0)
        self.duration_spin.setValue(max(5, min(720, round(sec / 60))))

    def add_or_update_item_for_selected_date(self):
        sub = self.subject_input.text().strip(); sec = int(self.duration_spin.value()) * 60
        if not sub or sec <= 0: return
        dk = self.selected_date.toString("yyyyMMdd")
        if dk not in self.current_full_plan or not isinstance(self.current_full_plan[dk], dict): self.current_full_plan[dk] = {}
        target = next((k for k in self.current_full_plan[dk] if k.lower() == sub.lower()), sub)
        self.current_full_plan[dk][target] = {"target_seconds": sec}
        self.config_changed = True; self.load_plan_for_selected_date_into_table(); self.update_calendar_highlights()
        self.subject_input.clear(); self.duration_spin.setValue(45)

    def remove_item_from_selected_date(self):
        if not (rows := self.table.selectionModel().selectedRows()): return
        sub = self.table.item(rows[0].row(), 0).text(); dk = self.selected_date.toString("yyyyMMdd")
        if dk in self.current_full_plan and sub in self.current_full_plan[dk]:
            del self.current_full_plan[dk][sub];
            if not self.current_full_plan[dk]: del self.current_full_plan[dk]
            self.config_changed = True; self.load_plan_for_selected_date_into_table(); self.update_calendar_highlights()

    def open_timeline_dialog(self):
        """Open the interactive study plan timeline visualization."""
        dlg = StudyPlanTimelineDialog(self.current_full_plan, parent=self)
        dlg.exec()

    def clear_all_plan(self):
        """Prompt the user and then wipe the entire study plan."""
        if not self.current_full_plan:
            return
        reply = QMessageBox.question(
            self, _("Clear Entire Plan"),
            _("This will permanently delete all scheduled days from your study plan.\n"
              "Are you sure you want to start fresh?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.current_full_plan.clear()
            self.config_changed = True
            self.load_plan_for_selected_date_into_table()
            self.update_calendar_highlights()

    def load_deadline_data_into_ui(self):
        if not hasattr(self, "dl_summary_label"):
            return
        active = None
        if self.deadline_manager:
            try:
                active = self.deadline_manager.get_active_deadline()
            except Exception:
                active = None
        if isinstance(active, dict) and active.get("end_date"):
            name = str(active.get("name") or _("Deadline"))
            end_s = str(active.get("end_date") or "")
            try:
                days_left = (datetime.strptime(end_s, "%Y-%m-%d").date() - date.today()).days
                if days_left >= 0:
                    txt = f"当前：{name} · {end_s}（剩 {days_left} 天）" if self._zh else f"Active: {name} · {end_s} ({days_left}d left)"
                else:
                    txt = f"当前：{name} · {end_s}（已结束）" if self._zh else f"Active: {name} · {end_s} (ended)"
            except Exception:
                txt = f"{name} · {end_s}"
        else:
            txt = "暂未设置截止日期" if self._zh else "No deadlines configured"
        self.dl_summary_label.setText(txt)

    def _open_deadline_viewer(self):
        dm = self.deadline_manager or getattr(mw, 'deadline_manager', None)
        DeadlineViewerDialog(dm, parent=self).exec()
        self.load_deadline_data_into_ui()

    def _open_deadline_config(self):
        dm = self.deadline_manager or getattr(mw, 'deadline_manager', None)
        changed = DeadlineConfigDialog(dm, parent=self).exec()
        self.load_deadline_data_into_ui()
        self._refresh_ai_card_status()
        # Refresh only after the user explicitly committed changes.
        if changed and mw and mw.state == "deckBrowser":
            mw.deckBrowser.refresh()

    def accept(self):
        if self.config_changed:
            self._save_plan_to_file()
            tooltip(_("Configuration saved."), parent=mw)
        super().accept()

def show_study_plan_dialog(config_json_path: Optional[str]): pass


# ─────────────────────────────────────────────────────────────────────────────
# StudyPlanTimelineDialog — pure-Qt timeline (no WebEngine, no close bug)
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# _TimelineWidget — custom QPainter day-strip (no WebEngine required)
# ─────────────────────────────────────────────────────────────────────────────

def _ui_locale():
    from aqt.qt import QLocale
    from .locales import _current_lang
    return QLocale(_current_lang())


def _import_painter_tools():
    """Lazy-import QPainter helpers to avoid touching the global import list."""
    from aqt.qt import QPainter, QPen, QBrush, QPoint, QFontMetrics, QScrollArea
    return QPainter, QPen, QBrush, QPoint, QFontMetrics, QScrollArea


class _TimelineWidget(QWidget):
    """Draws a horizontally-scrollable row of day-circles using QPainter."""

    day_selected = _pyqtSignal(str)   # emits "YYYYMMDD"

    DAY_W    = 64    # column width per day (px)
    CY       = 68    # y of circle centres (from widget top)
    R        = 20    # circle radius
    WIDGET_H = 145   # fixed widget height

    MONTHS_S = ['Jan','Feb','Mar','Apr','May','Jun',
                'Jul','Aug','Sep','Oct','Nov','Dec']
    WDAYS_S  = ['Mo','Tu','We','Th','Fr','Sa','Su']  # weekday() 0=Mon

    def __init__(self, plan_data: dict, today_str: str, parent=None):
        super().__init__(parent)
        self._plan  = plan_data
        self._today = today_str
        self._sel   = None
        self._days  = []
        self._build_days()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # ── build day list ────────────────────────────────────────────────────────

    def _build_days(self):
        from datetime import timedelta
        keys = sorted(self._plan.keys())
        if not keys:
            self._days = []
            self.setFixedSize(300, self.WIDGET_H)
            return
        today_d = date.today()
        first   = date(int(keys[0][:4]),  int(keys[0][4:6]),  int(keys[0][6:8]))
        last    = date(int(keys[-1][:4]), int(keys[-1][4:6]), int(keys[-1][6:8]))
        start   = min(first, today_d - timedelta(days=7))
        end     = max(last,  today_d + timedelta(days=7))
        d = start
        while d <= end:
            self._days.append(d)
            d += timedelta(days=1)
        self.setFixedSize(len(self._days) * self.DAY_W + 64, self.WIDGET_H)

    # ── helpers ───────────────────────────────────────────────────────────────

    def _cx(self, i: int) -> int:
        return 32 + i * self.DAY_W + self.DAY_W // 2

    def _max_sec(self) -> int:
        vals = [sum(v.get('target_seconds', 0) for v in dp.values())
                for dp in self._plan.values() if dp]
        return max(vals, default=1)

    @staticmethod
    def _circ_color(norm: float):
        from aqt.qt import QColor
        if norm < 0.33: return QColor('#28CD41')
        if norm < 0.66: return QColor('#FF9F0A')
        return QColor('#FF3B30')

    # ── painting ──────────────────────────────────────────────────────────────

    def paintEvent(self, _ev):
        QPainter, QPen, QBrush, QPoint, QFontMetrics, _scroll_area = _import_painter_tools()
        from aqt.qt import QColor

        if not self._days:
            return

        p   = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c   = _palette(is_night_mode)
        today  = self._today
        max_s  = self._max_sec()
        cy     = self.CY
        r      = self.R

        # connector line
        p.setOpacity(1.0)
        p.setPen(QPen(QColor(c['grey_light']), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(self._cx(0), cy, self._cx(len(self._days) - 1), cy)

        last_month = -1

        for i, d in enumerate(self._days):
            dk       = d.strftime('%Y%m%d')
            dp       = self._plan.get(dk, {})
            has_plan = bool(dp)
            sec      = sum(v.get('target_seconds', 0) for v in dp.values()) if dp else 0
            norm     = sec / max_s
            is_past  = dk < today
            is_today = dk == today
            is_sel   = dk == self._sel
            cx       = self._cx(i)

            p.setOpacity(0.38 if (is_past and not is_today) else 1.0)

            # month label on first day of each month
            if d.month != last_month:
                last_month = d.month
                f = QFont(_FONT_FAMILY.split(',')[0].strip().strip('"'), 9)
                f.setBold(True)
                p.setFont(f)
                p.setPen(QColor(c['text_muted']))
                p.drawText(cx - r, 2, self.DAY_W * 4, 18,
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           '{} {}'.format(_ui_locale().monthName(d.month, _ui_locale().FormatType.ShortFormat), d.year))

            # circle
            if has_plan:
                col = self._circ_color(norm)
                p.setBrush(QBrush(col))
                p.setPen(Qt.PenStyle.NoPen)
                draw_r = r + 2 if is_sel else r
                p.drawEllipse(QPoint(cx, cy), draw_r, draw_r)
                if is_sel:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor('#007AFF'), 2.5))
                    p.drawEllipse(QPoint(cx, cy), draw_r + 4, draw_r + 4)
            else:
                pen = QPen(QColor(c['text_faint']), 1.5)
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPoint(cx, cy), r, r)

            # date labels
            f2 = QFont(_FONT_FAMILY.split(',')[0].strip().strip('"'), 9)
            f2.setBold(False)
            p.setFont(f2)
            p.setPen(QColor(c['text_muted']))
            lbl_y = cy + r + 6
            p.drawText(cx - 16, lbl_y,      32, 15,
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                       str(d.day))
            p.drawText(cx - 16, lbl_y + 15, 32, 15,
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                       _ui_locale().dayName(d.weekday()+1, _ui_locale().FormatType.ShortFormat))

        # today marker — always full opacity, drawn on top
        today_idx = next(
            (i for i, d in enumerate(self._days) if d.strftime('%Y%m%d') == today),
            None)
        if today_idx is not None:
            p.setOpacity(1.0)
            tx = self._cx(today_idx)

            # vertical line
            p.setPen(QPen(QColor('#007AFF'), 2))
            p.drawLine(tx, 20, tx, cy + r + 2)

            # "TODAY" pill above circles
            fb = QFont(_FONT_FAMILY.split(',')[0].strip().strip('"'), 9)
            fb.setBold(True)
            p.setFont(fb)
            fm   = QFontMetrics(fb)
            lbl  = _('TODAY')
            lw   = fm.horizontalAdvance(lbl)
            pw   = lw + 14; ph = 20
            px   = tx - pw // 2; py = 2
            p.setBrush(QBrush(QColor('#007AFF')))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(px, py, pw, ph, 7, 7)
            p.setPen(QColor('white'))
            p.drawText(px, py, pw, ph, Qt.AlignmentFlag.AlignCenter, lbl)

        p.end()

    # ── interaction ───────────────────────────────────────────────────────────

    def mousePressEvent(self, event):
        if not self._days:
            return
        try:
            pos = event.position(); x, y = int(pos.x()), int(pos.y())
        except AttributeError:
            x, y = event.x(), event.y()
        click_r = self.R + 8
        for i, d in enumerate(self._days):
            cx = self._cx(i)
            if (x - cx) ** 2 + (y - self.CY) ** 2 <= click_r ** 2:
                dk = d.strftime('%Y%m%d')
                self._sel = dk
                self.update()
                self.day_selected.emit(dk)
                return

    def select_day(self, dk: str):
        self._sel = dk
        self.update()

    def scroll_to_today(self, scroll_area):
        idx = next(
            (i for i, d in enumerate(self._days) if d.strftime('%Y%m%d') == self._today),
            None)
        if idx is not None:
            from aqt.qt import QTimer as _QTimer
            def _do():
                bar = scroll_area.horizontalScrollBar()
                bar.setValue(max(0, self._cx(idx) - scroll_area.width() // 2))
            timer = _QTimer(scroll_area)
            timer.setSingleShot(True)
            timer.timeout.connect(_do)
            timer.start(80)


# ─────────────────────────────────────────────────────────────────────────────
# StudyPlanTimelineDialog — pure-Qt dialog (no web engine, no close bug)
# ─────────────────────────────────────────────────────────────────────────────

class StudyPlanTimelineDialog(QDialog):
    """Interactive study-plan timeline built entirely with Qt widgets.

    Works exactly like AIPlanHelperDialog: exec() + parent=self, no WebEngine.
    """

    def __init__(self, plan_data: dict, parent=None):
        super().__init__(parent)
        self._plan  = plan_data
        self._today = date.today().strftime('%Y%m%d')
        self.setWindowTitle(_('Study Plan Timeline'))
        self.resize(1040, 500)
        self.setMinimumSize(700, 380)
        self.setStyleSheet(_build_style(is_night_mode))
        self._build_ui()

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _fmt(sec: int) -> str:
        h = sec // 3600; m = (sec % 3600) // 60
        if h > 0: return '{h}h {m}m'.format(h=h, m=m) if m else '{h}h'.format(h=h)
        return '{m}m'.format(m=m)

    # ── build UI ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        QScrollArea = _import_painter_tools()[-1]

        keys      = sorted(self._plan.keys())
        today     = self._today
        total     = len(keys)
        elapsed   = sum(1 for k in keys if k < today)
        upcoming  = sum(1 for k in keys if k >= today)
        total_sec = sum(
            sum(v.get('target_seconds', 0) for v in dp.values())
            for dp in self._plan.values())
        pct = round(elapsed / total * 100) if total else 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)

        # ── stat header ───────────────────────────────────────────────────────
        hdr = QFrame(); hdr.setObjectName('CardFrame')
        hl  = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 10, 16, 10); hl.setSpacing(12)
        ttl = QLabel(_('Study Plan Timeline')); ttl.setObjectName('HeaderLabel')
        hl.addWidget(ttl); hl.addStretch()
        chip_bg = _palette(is_night_mode)['grey_light']
        chip_fg = _palette(is_night_mode)['text_muted']
        chip_tx = _palette(is_night_mode)['text']
        for label, val in [('Total', _('{} days').format(total)),
                           ('Elapsed',  _('{} days').format(elapsed)),
                           ('Upcoming', _('{} days').format(upcoming)),
                           ('Time',  self._fmt(total_sec))]:
            chip = QLabel()
            chip.setText('<span style="color:{fg}">{lbl}:</span>'
                         ' <b style="color:{tx}">{val}</b>'.format(
                             fg=chip_fg, lbl=_(label), tx=chip_tx, val=val))
            chip.setTextFormat(Qt.TextFormat.RichText)
            chip_border = _palette(is_night_mode)['grey_mid']
            chip.setStyleSheet(
                'background:{bg};padding:5px 13px;'
                'border-radius:16px;font-size:11px;'
                'border:1px solid {bd};'.format(bg=chip_bg, bd=chip_border))
            hl.addWidget(chip)
        outer.addWidget(hdr)

        # ── progress bar ──────────────────────────────────────────────────────
        prog_frame = QFrame(); prog_frame.setObjectName('CardFrame')
        pl = QHBoxLayout(prog_frame)
        pl.setContentsMargins(16, 8, 16, 8); pl.setSpacing(10)
        lbl_l = QLabel(_('{}% schedule elapsed').format(pct)); lbl_l.setObjectName('SubLabel')
        try:
            from aqt.qt import QProgressBar
            bar = QProgressBar()
            bar.setRange(0, 100); bar.setValue(pct)
            bar.setTextVisible(False); bar.setFixedHeight(5)
            bar.setStyleSheet(
                'QProgressBar{{border:none;border-radius:2px;background:{bg};}}'
                'QProgressBar::chunk{{border-radius:2px;'
                'background:qlineargradient(x1:0,y1:0,x2:1,y2:0,'
                'stop:0 #28CD41,stop:1 #007AFF);}}'.format(
                    bg=_palette(is_night_mode)['grey_light']))
        except Exception:
            bar = QWidget()
        lbl_r = QLabel(_('{} of {} scheduled dates are in the past').format(elapsed, total))
        lbl_r.setObjectName('SubLabel')
        pl.addWidget(lbl_l); pl.addWidget(bar, 1); pl.addWidget(lbl_r)
        outer.addWidget(prog_frame)

        # ── timeline card ─────────────────────────────────────────────────────
        tl_card = QFrame(); tl_card.setObjectName('CardFrame')
        tl_layout = QVBoxLayout(tl_card)
        tl_layout.setContentsMargins(0, 8, 0, 8); tl_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(False)

        self._tl = _TimelineWidget(self._plan, self._today)
        self._tl.day_selected.connect(self._on_day_selected)
        scroll.setWidget(self._tl)
        scroll.setFixedHeight(self._tl.WIDGET_H + 18)
        tl_layout.addWidget(scroll)
        outer.addWidget(tl_card)

        # ── detail card ───────────────────────────────────────────────────────
        self._detail = QFrame(); self._detail.setObjectName('CardFrame')
        self._dl = QVBoxLayout(self._detail)
        self._dl.setContentsMargins(16, 12, 16, 12); self._dl.setSpacing(8)
        hint = QLabel(_('Click on any day to see its schedule.'))
        hint.setObjectName('SubLabel')
        self._dl.addWidget(hint)
        outer.addWidget(self._detail, 1)

        # ── legend ────────────────────────────────────────────────────────────
        leg = QFrame(); leg.setObjectName('CardFrame')
        ll  = QHBoxLayout(leg)
        ll.setContentsMargins(14, 8, 14, 8); ll.setSpacing(14)
        ll.addWidget(QLabel(_('Intensity')) if True else None)
        leg.layout().itemAt(0).widget().setObjectName('SubLabel')
        for dot_style, name in [
                ('border:1.5px dashed #AEAEB2;background:transparent;', 'Rest'),
                ('background:#28CD41;',  'Light workload'),
                ('background:#FF9F0A;',  'Moderate'),
                ('background:#FF3B30;',  'Intensive')]:
            dot = QLabel(); dot.setFixedSize(10, 10)
            dot.setStyleSheet('border-radius:5px;' + dot_style)
            txt = QLabel(_(name)); txt.setObjectName('SubLabel')
            ll.addWidget(dot); ll.addWidget(txt)
        ll.addStretch()
        outer.addWidget(leg)

        # ── close button ──────────────────────────────────────────────────────
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        from .locales import translate_standard_buttons
        translate_standard_buttons(bb)
        bb.button(QDialogButtonBox.StandardButton.Close).setObjectName('SecondaryButton')
        bb.button(QDialogButtonBox.StandardButton.Close).setCursor(
            Qt.CursorShape.PointingHandCursor)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

        # scroll to today, auto-select
        self._tl.scroll_to_today(scroll)
        if keys:
            auto = today if (self._plan.get(today) and self._plan[today]) else keys[0]
            self._tl.select_day(auto)
            self._on_day_selected(auto)

    # ── day selection handler ─────────────────────────────────────────────────

    def _on_day_selected(self, dk: str):
        # clear existing widgets
        while self._dl.count():
            item = self._dl.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None); w.deleteLater()

        d        = date(int(dk[:4]), int(dk[4:6]), int(dk[6:8]))
        dp       = self._plan.get(dk, {})
        has_pl   = bool(dp)
        is_today = dk == self._today
        is_past  = dk < self._today

        MONTHS_L = ['January','February','March','April','May','June',
                    'July','August','September','October','November','December']
        WDAYS_L  = ['Monday','Tuesday','Wednesday','Thursday',
                    'Friday','Saturday','Sunday']
        day_str = _ui_locale().toString(QDate(d.year, d.month, d.day), _ui_locale().FormatType.LongFormat)

        # header row
        hdr_row = QHBoxLayout(); hdr_row.setSpacing(8)
        day_lbl_w = QLabel(day_str); day_lbl_w.setObjectName('HeaderLabel')
        hdr_row.addWidget(day_lbl_w)

        if is_today:
            b = QLabel(_('TODAY'))
            b.setStyleSheet('background:#007AFF;color:white;padding:2px 9px;'
                            'border-radius:9px;font-size:10px;font-weight:700;')
            hdr_row.addWidget(b)
        elif is_past and has_pl:
            b = QLabel(_('past')); b.setObjectName('SubLabel')
            hdr_row.addWidget(b)

        if has_pl:
            tot = sum(v.get('target_seconds', 0) for v in dp.values())
            tl  = QLabel(_('Total: {}').format(self._fmt(tot))); tl.setObjectName('SubLabel')
            hdr_row.addStretch(); hdr_row.addWidget(tl)
        else:
            hdr_row.addStretch()

        hc = QWidget(); hc.setLayout(hdr_row)
        self._dl.addWidget(hc)

        if not has_pl:
            rl = QLabel(_('Rest day \u2014 no subjects scheduled'))
            rl.setObjectName('SubLabel')
            self._dl.addWidget(rl)
        else:
            chips_row = QHBoxLayout()
            chips_row.setSpacing(8)
            chips_row.setAlignment(Qt.AlignmentFlag.AlignLeft)
            for sub in sorted(dp.keys()):
                sec  = dp[sub].get('target_seconds', 0)
                chip = QFrame(); chip.setObjectName('CardFrame')
                cl   = QHBoxLayout(chip)
                cl.setContentsMargins(10, 5, 10, 5); cl.setSpacing(8)
                nl = QLabel(sub); nl.setStyleSheet('font-weight:600;font-size:12px;')
                tl = QLabel(self._fmt(sec)); tl.setObjectName('SubLabel')
                cl.addWidget(nl); cl.addWidget(tl)
                chips_row.addWidget(chip)
            chips_row.addStretch()
            cw = QWidget(); cw.setLayout(chips_row)
            self._dl.addWidget(cw)

        self._dl.addStretch()

# ─────────────────────────────────────────────────────────────────────────────
# DeadlineConfigDialog — manage (add / remove / pin) multiple deadlines
# ─────────────────────────────────────────────────────────────────────────────

class DeadlineConfigDialog(QDialog):
    """Popup for adding, removing, and pinning deadlines."""

    def __init__(self, deadline_manager, parent=None):
        super().__init__(parent)
        self.deadline_manager = deadline_manager
        # Edit a detached copy. Add/remove/pin actions therefore remain
        # reversible until the user presses Done, and Cancel/window-close
        # cannot leak partial changes into collection configuration.
        self._working_data = copy.deepcopy(deadline_manager.data) if deadline_manager else {
            "deadlines": [], "pinned_id": None, "enabled": True,
        }
        self.setWindowTitle(_("Configure Deadlines"))
        self.resize(660, 460)
        self.setMinimumSize(520, 360)
        self.setStyleSheet(_build_style(_is_night_mode()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # ── Enable checkbox ──────────────────────────────────────────────
        top_row = QHBoxLayout()
        lbl = QLabel(_("Deadlines"))
        lbl.setObjectName("HeaderLabel")
        self.enabled_cb = QCheckBox(_("Enable deadline bar"))
        self.enabled_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.enabled_cb.setChecked(self._working_data.get("enabled", True))
        top_row.addWidget(lbl)
        top_row.addStretch()
        top_row.addWidget(self.enabled_cb)
        layout.addLayout(top_row)

        # ── Table ────────────────────────────────────────────────────────
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels([_("Name"), _("Start"), _("End"), _("Default")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 100)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 60)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        layout.addWidget(self.table)

        hint_lbl = QLabel(_("If no deadline is set as default, the nearest upcoming one is shown automatically."))
        hint_lbl.setObjectName("SubLabel")
        hint_lbl.setWordWrap(True)
        layout.addWidget(hint_lbl)

        # ── Add row ──────────────────────────────────────────────────────
        add_frame = QFrame()
        add_frame.setObjectName("CardFrame")
        add_layout = QHBoxLayout(add_frame)
        add_layout.setContentsMargins(10, 8, 10, 8)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(_("Name"))
        self.start_edit = QDateEdit(QDate.currentDate())
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDisplayFormat("yyyy-MM-dd")
        self.start_edit.setFixedWidth(105)
        self.end_edit = QDateEdit(QDate.currentDate().addMonths(3))
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDisplayFormat("yyyy-MM-dd")
        self.end_edit.setFixedWidth(105)
        add_btn = QPushButton(_("+ Add"))
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setFixedWidth(64)
        add_btn.clicked.connect(self._add_deadline)
        self.name_input.returnPressed.connect(self._add_deadline)
        add_layout.addWidget(self.name_input)
        add_layout.addWidget(QLabel(_("Start:")))
        add_layout.addWidget(self.start_edit)
        add_layout.addWidget(QLabel(_("End:")))
        add_layout.addWidget(self.end_edit)
        add_layout.addWidget(add_btn)
        layout.addWidget(add_frame)

        # ── Bottom buttons ───────────────────────────────────────────────
        btn_row = QHBoxLayout()
        self.remove_btn = QPushButton(_("Remove Selected"))
        self.remove_btn.setObjectName("SecondaryButton")
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setEnabled(False)
        self.remove_btn.clicked.connect(self._remove_deadline)
        btn_row.addWidget(self.remove_btn)
        btn_row.addStretch()
        cancel_btn = QPushButton(_("Cancel"))
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        close_btn = QPushButton(_("Done"))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self._save_and_close)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.table.itemSelectionChanged.connect(
            lambda: self.remove_btn.setEnabled(bool(self.table.selectionModel().selectedRows()))
        )

        self._refresh_table()

    def _refresh_table(self):
        deadlines = sorted(
            self._working_data.get("deadlines", []),
            key=lambda deadline: deadline.get("end_date", "9999-12-31"),
        )
        pinned_id = self._working_data.get("pinned_id")
        self.table.setRowCount(0)
        for dl in deadlines:
            row = self.table.rowCount()
            self.table.insertRow(row)
            item0 = QTableWidgetItem(dl.get("name", ""))
            item0.setData(Qt.ItemDataRole.UserRole, dl.get("id"))
            self.table.setItem(row, 0, item0)
            self.table.setItem(row, 1, QTableWidgetItem(dl.get("start_date", "")))
            self.table.setItem(row, 2, QTableWidgetItem(dl.get("end_date", "")))
            dl_id = dl.get("id")
            is_pinned = (dl_id == pinned_id)
            pin_cb = QCheckBox()
            pin_cb.setChecked(is_pinned)
            pin_cb.setToolTip(_("Always show this deadline (uncheck = auto-select nearest upcoming)"))
            pin_cb.setCursor(Qt.CursorShape.PointingHandCursor)
            pin_cb.stateChanged.connect(lambda state, did=dl_id: self._toggle_pin(did, state == 0))
            # Center the checkbox in the cell
            cell_widget = QWidget()
            cell_layout = QHBoxLayout(cell_widget)
            cell_layout.addWidget(pin_cb)
            cell_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            self.table.setCellWidget(row, 3, cell_widget)
        self.table.resizeRowsToContents()

    def _toggle_pin(self, deadline_id: str, currently_pinned: bool):
        self._working_data["pinned_id"] = None if currently_pinned else deadline_id
        self._refresh_table()

    def _add_deadline(self):
        name = self.name_input.text().strip()
        if not name:
            return
        if self.start_edit.date() > self.end_edit.date():
            showInfo(_("The start date must not be after the end date."), parent=self)
            return
        self._working_data.setdefault("deadlines", []).append({
            "id": str(uuid.uuid4())[:8],
            "name": name[:120],
            "start_date": self.start_edit.date().toString(Qt.DateFormat.ISODate),
            "end_date": self.end_edit.date().toString(Qt.DateFormat.ISODate),
        })
        self.name_input.clear()
        self._refresh_table()

    def _remove_deadline(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        item = self.table.item(rows[0].row(), 0)
        if item:
            dl_id = item.data(Qt.ItemDataRole.UserRole)
            if dl_id:
                self._working_data["deadlines"] = [
                    deadline for deadline in self._working_data.get("deadlines", [])
                    if deadline.get("id") != dl_id
                ]
                if self._working_data.get("pinned_id") == dl_id:
                    self._working_data["pinned_id"] = None
                self._refresh_table()

    def _save_and_close(self):
        if self.deadline_manager:
            self._working_data["enabled"] = self.enabled_cb.isChecked()
            self.deadline_manager.data = copy.deepcopy(self._working_data)
            self.deadline_manager.save_data()
        self.accept()


# ─────────────────────────────────────────────────────────────────────────────
# StudyPlanViewerDialog — today's subjects with directly editable completion
# ─────────────────────────────────────────────────────────────────────────────

class StudyPlanViewerDialog(QDialog):
    """Compact viewer for today's study-plan subjects and completion state."""

    def __init__(self, learning_plan_manager, config_json_path: str, parent=None):
        super().__init__(parent)
        self.learning_plan_manager = learning_plan_manager
        self.config_json_path = config_json_path
        self.setWindowTitle(_("Study Plan"))
        self.resize(460, 410)
        self.setMinimumSize(360, 280)
        self.setStyleSheet(_build_style(_is_night_mode()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        plan = []
        if learning_plan_manager:
            try:
                plan = learning_plan_manager.get_plan_for_display() or []
            except Exception:
                plan = []
        done_count = sum(1 for item in plan if item.get("state") == "Done")

        header_row = QHBoxLayout()
        header = QLabel(_("Study Plan"))
        header.setObjectName("HeaderLabel")
        header_row.addWidget(header)
        header_row.addStretch()
        self.summary_label = QLabel(f"{done_count}/{len(plan)}")
        self.summary_label.setObjectName("SubLabel")
        header_row.addWidget(self.summary_label)
        layout.addLayout(header_row)

        from aqt.qt import QScrollArea, QProgressBar
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 8, 0)
        inner_layout.setSpacing(8)
        colours = _palette(is_night_mode)

        if not plan:
            empty = QLabel(_("No learning plan configured yet."))
            empty.setObjectName("SubLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            inner_layout.addWidget(empty)
        else:
            for item in plan:
                subject = str(item.get("subject") or _("Unknown Subject"))
                target = max(0, int(item.get("target_seconds") or 0))
                elapsed = max(0, min(target, int(item.get("elapsed_seconds") or 0)))
                progress = int((elapsed / target) * 100) if target else 0

                card = QFrame()
                card.setObjectName("CardFrame")
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(13, 10, 13, 10)
                card_layout.setSpacing(7)

                row = QHBoxLayout()
                checkbox = QCheckBox(subject)
                checkbox.setChecked(item.get("state") == "Done")
                row.addWidget(checkbox, 1)
                minutes = max(1, round(target / 60)) if target else 0
                duration = QLabel(_("{} min").format(minutes) if minutes else "—")
                duration.setObjectName("SubLabel")
                row.addWidget(duration)
                state = item.get("state") or "Not Started"
                if state != "Done":
                    if state == "Running":
                        action_text = _("Pause")
                    elif state == "Paused":
                        action_text = _("Resume")
                    else:
                        action_text = _("Start")
                    action = QPushButton(action_text)
                    if state == "Running":
                        action.setObjectName("SecondaryButton")
                    action.setCursor(Qt.CursorShape.PointingHandCursor)
                    action.clicked.connect(
                        lambda _checked=False, name=subject, running=(state == "Running"):
                            self._toggle_timer(name, running)
                    )
                    row.addWidget(action)
                card_layout.addLayout(row)

                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(progress)
                bar.setTextVisible(False)
                bar.setFixedHeight(7)
                bar.setStyleSheet(
                    f"QProgressBar {{ background: {colours['grey_light']}; border-radius: 3px; border: none; }}"
                    f"QProgressBar::chunk {{ background: {colours['blue']}; border-radius: 3px; }}"
                )
                card_layout.addWidget(bar)

                checkbox.toggled.connect(
                    lambda checked, name=subject, progress_bar=bar: self._set_done(
                        name, checked, progress_bar
                    )
                )
                inner_layout.addWidget(card)

        inner_layout.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll)

        buttons = QHBoxLayout()
        configure = QPushButton(_("Configure Study Plan"))
        configure.setObjectName("SecondaryButton")
        configure.clicked.connect(self._open_config)
        buttons.addWidget(configure)
        buttons.addStretch()
        close = QPushButton(_("Close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _set_done(self, subject: str, checked: bool, progress_bar=None):
        if self.learning_plan_manager:
            self.learning_plan_manager.set_subject_done(subject, checked)
            if progress_bar is not None:
                progress_bar.setValue(100 if checked else 0)
            try:
                plan = self.learning_plan_manager.get_plan_for_display() or []
                done = sum(1 for item in plan if item.get("state") == "Done")
                self.summary_label.setText(f"{done}/{len(plan)}")
            except Exception:
                pass

    def _toggle_timer(self, subject: str, currently_running: bool):
        if not self.learning_plan_manager:
            return
        if currently_running:
            self.learning_plan_manager.pause_timer(subject)
        else:
            # The compact dashboard intentionally has one prominent countdown.
            # Pause any other running subject before starting the selected one.
            for item in self.learning_plan_manager.get_plan_for_display() or []:
                if item.get("state") == "Running" and item.get("subject") != subject:
                    self.learning_plan_manager.pause_timer(str(item.get("subject")))
            self.learning_plan_manager.start_timer(subject)
        self.accept()

    def _open_config(self):
        if LearningPlanConfigDialog(self.config_json_path, self).exec():
            if self.learning_plan_manager:
                self.learning_plan_manager._initialize_status_for_today()
            self.accept()


# ─────────────────────────────────────────────────────────────────────────────
# DeadlineViewerDialog — read-only overview of all deadlines with progress bars
# ─────────────────────────────────────────────────────────────────────────────

class DeadlineViewerDialog(QDialog):
    """Shows all deadlines as progress cards — read-only overview."""

    def __init__(self, deadline_manager, parent=None):
        super().__init__(parent)
        self.deadline_manager = deadline_manager
        self.setWindowTitle(_("Deadlines"))
        self.resize(480, 400)
        self.setMinimumSize(360, 260)
        self.setStyleSheet(_build_style(_is_night_mode()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        header = QLabel(_("Your Deadlines"))
        header.setObjectName("HeaderLabel")
        layout.addWidget(header)

        from aqt.qt import QScrollArea, QProgressBar
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setSpacing(10)
        inner_layout.setContentsMargins(0, 0, 8, 0)

        c = _palette(is_night_mode)

        if deadline_manager:
            from datetime import date as _date, datetime as _dt, timedelta as _td
            DATE_FMT = "%Y-%m-%d"
            deadlines = deadline_manager.get_all_deadlines()
            pinned_id = deadline_manager.data.get("pinned_id")

            if not deadlines:
                lbl = QLabel(_("No deadlines configured yet.\nUse 'Configure Deadlines' to add one."))
                lbl.setObjectName("SubLabel")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                inner_layout.addWidget(lbl)
            else:
                for dl in deadlines:
                    card = QFrame()
                    card.setObjectName("CardFrame")
                    card_layout = QVBoxLayout(card)
                    card_layout.setContentsMargins(14, 12, 14, 12)
                    card_layout.setSpacing(6)

                    # Title row
                    title_row = QHBoxLayout()
                    name_lbl = QLabel(dl.get("name", _("Deadline")))
                    name_lbl.setObjectName("HeaderLabel")
                    name_font = name_lbl.font()
                    name_font.setPointSize(13)
                    name_lbl.setFont(name_font)
                    title_row.addWidget(name_lbl)
                    title_row.addStretch()
                    if dl.get("id") == pinned_id:
                        pin_lbl = QLabel(_("default"))
                        pin_lbl.setStyleSheet(
                            f"color: {c.get('blue_bright','#007AFF')}; font-size: 11px; "
                            f"background: {c.get('hover_subtle','#e8f0fe')}; "
                            f"border-radius: 4px; padding: 2px 6px;"
                        )
                        title_row.addWidget(pin_lbl)
                    card_layout.addLayout(title_row)

                    # Progress calculation
                    try:
                        today = _date.today()
                        start = _dt.strptime(dl["start_date"], DATE_FMT).date()
                        end   = _dt.strptime(dl["end_date"],   DATE_FMT).date()
                        total = (end - start).days
                        elapsed = (today - start).days
                        if today < start:
                            progress = 0
                            days_lbl_txt = _("Starts in {} day(s)").format((start - today).days)
                        elif today > end:
                            progress = 100
                            days_lbl_txt = _("Ended {} day(s) ago").format((today - end).days)
                        else:
                            progress = max(0, min(100, int(max(0, elapsed) / max(1, total) * 100)))
                            days_lbl_txt = _("{} day(s) remaining").format((end - today).days)
                    except Exception:
                        progress = 0
                        days_lbl_txt = _("Invalid date")

                    bar = QProgressBar()
                    bar.setRange(0, 100)
                    bar.setValue(progress)
                    bar.setTextVisible(False)
                    bar.setFixedHeight(10)
                    bar.setStyleSheet(
                        f"QProgressBar {{ background: {c.get('grey_light','#e0e0e0')}; border-radius: 5px; border: none; }}"
                        f"QProgressBar::chunk {{ background: {c.get('blue','#007AFF')}; border-radius: 5px; }}"
                    )
                    card_layout.addWidget(bar)

                    # Dates + days label
                    info_row = QHBoxLayout()
                    date_lbl = QLabel(f"{dl.get('start_date','')}  →  {dl.get('end_date','')}")
                    date_lbl.setObjectName("SubLabel")
                    days_lbl = QLabel(days_lbl_txt)
                    days_lbl.setObjectName("SubLabel")
                    info_row.addWidget(date_lbl)
                    info_row.addStretch()
                    info_row.addWidget(days_lbl)
                    card_layout.addLayout(info_row)

                    inner_layout.addWidget(card)

        inner_layout.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll)

        # Bottom row
        btn_row = QHBoxLayout()
        config_btn = QPushButton(_("Configure Deadlines"))
        config_btn.setObjectName("SecondaryButton")
        config_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        config_btn.clicked.connect(self._open_config)
        btn_row.addWidget(config_btn)
        btn_row.addStretch()
        close_btn = QPushButton(_("Close"))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _open_config(self):
        if DeadlineConfigDialog(self.deadline_manager, parent=self).exec():
            self.accept()  # Close viewer; user can reopen to see updated list
