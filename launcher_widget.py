# -*- coding: utf-8 -*-

import math
import os
import traceback
import webbrowser
from functools import partial
from typing import Optional, TYPE_CHECKING, Callable, Dict, Any
import weakref

# --- Local Imports ---
try:
    from . import constants
    from . import study_plan_trigger
    from .schema_weaver_bridge import toggle_schema_weaver
except ImportError as e:
    print(f"Launcher Widget CRITICAL ERROR: Failed to import constants or study_plan_trigger: {e}")
    class MockConstants:
        icons_folder = "."; SIDEBAR_BG_COLOR_HEX="#FFFFFF"; BUTTON_HOVER_PRESSED_COLOR="#0071D3"; BUTTON_ACTIVE_BG_COLOR="#0071D3"; DEFAULT_TEXT_COLOR="#333333"; SEPARATOR_LINE_COLOR="#888888"; TIMER_LABEL_COLOR="#888888"; TIMER_BUTTON_HOVER_COLOR="#d0d0d0"; TIMER_BUTTON_PRESSED_COLOR="#b0b0b0"; SIDEBAR_WIDTH = 55; BUTTON_ICON_SIZE = 30; TIMER_BUTTON_ICON_SIZE = 18; BUTTON_BORDER_RADIUS = 8; LOGO_FILENAME = "logo.svg"; START_ICON_FILENAME = "start.svg"; PAUSE_ICON_FILENAME = "pause.svg"; RESET_ICON_FILENAME = "reset.svg"; SKIP_ICON_FILENAME = "skip.svg"; WEBSITE_ICON_FILENAME = "website.svg"; NOTEBOOK_ICON_FILENAME = "notes.svg"; MINDMAP_ICON_FILENAME = "mindmap.svg"; GAME_ICON_FILENAME = "game.svg"; STUDY_PLAN_ICON_FILENAME = "study_plan.svg"; TIMER_ICON_FILENAME = "timer.svg"; MUSIC_ICON_FILENAME = "music.svg";
        WEBSITE_DOCK_OBJECT_NAME = "IntegratedWebsiteSidebarDock_v1"; NOTEBOOK_DOCK_OBJECT_NAME = "IntegratedNotebookSidebarDock_v1"; MINDMAP_DOCK_OBJECT_NAME = "IntegratedMindmapSidebarDock_v1"; HOSPITAL_GAME_DOCK_OBJECT_NAME = "hospitalClickerGameDock"; DEFAULT_POMODORO_CONFIG = {"work_minutes": 25}; STATE_IDLE = 0; STATE_WORK = 1; STATE_SHORT_BREAK = 2; STATE_LONG_BREAK = 3; STATE_PAUSED = 4; addon_package_name = "Study Suite Addon"; ADDON_VERSION = "Unknown Version"; INFO_IMAGE_FILENAME = "news-banner.png"; INFO_IMAGE_WIDTH = 200
    constants = MockConstants()
    class MockStudyPlanTrigger:
        trigger_study_plan_action = lambda: print("ERROR: Study Plan Trigger module failed to load.")
        trigger_gamification_sidebar_action = lambda: print("ERROR: Study Plan Trigger module failed to load.")
    study_plan_trigger = MockStudyPlanTrigger()

# --- PyQt Imports ---
QWidget, QVBoxLayout, QPushButton, QSizePolicy, QStyle = object, object, object, object, object
QLabel, QFrame, QDockWidget, QHBoxLayout = object, object, object, object
QIcon, QPixmap, QPalette, QColor, QFont, QMessageBox = object, object, object, object, object, object
QSize, Qt, QTimer, QEvent, QObject = object, object, object, object, object
MouseButton = None
QSvgWidget = object
QSvgRenderer = object
QStackedWidget = object
QByteArray = object
QDialog, QDialogButtonBox = object, object

QPen = QBrush = QRectF = QPointF = QPolygonF = object

try:
    from aqt.qt import (QWidget, QVBoxLayout, QPushButton, QSizePolicy, QStyle, QLabel,
                        QFrame, QDockWidget, QHBoxLayout, QMessageBox, QDialog,
                        QDialogButtonBox, QStackedWidget, QIcon, QPixmap, QPalette,
                        QColor, QFont, QPainter, QPen, QBrush, QRectF, QPointF,
                        QPolygonF, QSize, Qt, QTimer, QEvent, QObject,
                        QByteArray)
    try:
        from PyQt6.QtSvgWidgets import QSvgWidget
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError:
        QSvgWidget = object; QSvgRenderer = object
    MouseButton = Qt.MouseButton
except ImportError:
    pass


# --- Local Component Module Imports ---
try:
    from . import pomodoro, website_sidebar, background_music, mindmap_sidebar, notebook_sidebar, endel_bridge, endel_focus_pod
except ImportError as e:
    pomodoro = website_sidebar = background_music = mindmap_sidebar = notebook_sidebar = endel_bridge = endel_focus_pod = object()

try:
    from .locales import get_effective_language
except ImportError:
    def get_effective_language() -> str:  # type: ignore
        return "en"


class EndelOrbButton(QWidget if QWidget is not object else object):
    """Endel-inspired breathing generative orb button for Pomodoro Focus/Break."""

    def __init__(self, on_click: Optional[Callable] = None, parent=None):
        if QWidget is object:
            return
        super().__init__(parent)
        self._on_click = on_click
        self._active = False
        self._is_break = False
        self._progress = 0.0
        self._phase_rad = 0.0
        self._accent = QColor("#619971")
        self._accent_bright = QColor("#8FD4A4")
        self._is_night = False
        self._hovered = False
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(50)
        qconnect(self._anim_timer.timeout, self._step_anim)

    def _step_anim(self):
        self._phase_rad = (self._phase_rad + 0.14) % (math.tau * 4)
        self.update()

    def set_theme(self, accent_hex: str, bright_hex: str, is_night: bool):
        if QColor is object:
            return
        self._accent = QColor(accent_hex or ("#8FD4A4" if is_night else "#619971"))
        self._accent_bright = QColor(bright_hex or "#8FD4A4")
        self._is_night = bool(is_night)
        self.update()

    def set_state(self, active: bool, is_break: bool, progress: float):
        self._active = bool(active)
        self._is_break = bool(is_break)
        self._progress = max(0.0, min(1.0, float(progress)))
        if QTimer is not object:
            if self._active and not self._anim_timer.isActive():
                self._anim_timer.start()
            elif not self._active and self._anim_timer.isActive():
                self._anim_timer.stop()
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if MouseButton is not None and event.button() == MouseButton.LeftButton:
            if self.rect().contains(event.pos()) and callable(self._on_click):
                self._on_click()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if QPainter is object or QColor is object:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        main_col = QColor("#F5D58A" if self._is_night else "#D49445") if self._is_break else (
            self._accent_bright if self._is_night else self._accent
        )

        # Ambient breathing halo (animated only while timer is active)
        breath = 0.5 + 0.5 * math.sin(self._phase_rad) if self._active else (0.6 if self._hovered else 0.0)
        halo_r = 18.0 + breath * 2.5
        halo_col = QColor(main_col)
        halo_col.setAlpha(int(26 + breath * 46))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(halo_col))
        p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        # Track circle + active sacred-geometry breathing inner ring
        track_col = QColor(255, 255, 255, 28) if self._is_night else QColor(120, 114, 100, 42)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(track_col, 2.2))
        arc_rect = QRectF(cx - 15.0, cy - 15.0, 30.0, 30.0)
        p.drawEllipse(arc_rect)

        if self._progress > 0.005:
            prog_pen = QPen(main_col, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(prog_pen)
            p.drawArc(arc_rect, 90 * 16, -int(round(360 * 16 * self._progress)))

        # Rotating harmonic ellipse inspired by Endel
        wave_col = QColor(main_col)
        wave_col.setAlpha(155 if self._active else 90)
        p.save()
        p.translate(cx, cy)
        p.rotate(math.degrees(self._phase_rad) * 0.45 if self._active else 22.0)
        p.setPen(QPen(wave_col, 1.15))
        p.drawEllipse(QPointF(0.0, 0.0), 10.6 + breath * 1.1, 7.8 - breath * 0.8)
        p.restore()

        # Inner core glyph: Pause bars or Play triangle
        fill_core = QColor(main_col)
        fill_core.setAlpha(46 if self._active or self._hovered else 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fill_core))
        p.drawEllipse(QPointF(cx, cy), 10.5, 10.5)

        glyph_col = QColor("#FFFFFF") if self._is_night else main_col.darker(118)
        p.setBrush(QBrush(glyph_col))
        if self._active:
            p.drawRoundedRect(QRectF(cx - 3.6, cy - 4.2, 2.5, 8.4), 1.0, 1.0)
            p.drawRoundedRect(QRectF(cx + 1.1, cy - 4.2, 2.5, 8.4), 1.0, 1.0)
        else:
            tri = QPolygonF([
                QPointF(cx - 2.6, cy - 4.4),
                QPointF(cx + 4.4, cy),
                QPointF(cx - 2.6, cy + 4.4),
            ])
            p.drawPolygon(tri)
        p.end()

# --- Anki Imports ---
if QWidget is not object:
    try: from aqt import mw; from aqt.utils import qconnect, tooltip, showWarning
    except ImportError: mw = None; qconnect = lambda *a: None; tooltip = lambda *a,**k: None; showWarning = lambda *a,**k: None
else: mw = None; qconnect = lambda *a: None; tooltip = lambda *a,**k: None; showWarning = lambda *a,**k: None

try:
    from .locales import _
except ImportError:
    def _(text):  # type: ignore
        return text

# --- Type Hinting ---
if TYPE_CHECKING:
    from PyQt6.QtWidgets import QPushButton as PushButtonType, QWidget as WidgetType, QLabel as LabelType, QDockWidget as DockWidgetType
    from PyQt6.QtGui import QIcon as IconType
    from PyQt6.QtCore import QEvent as EventType, QObject as ObjectType
    from . import pomodoro, website_sidebar, background_music, mindmap_sidebar, notebook_sidebar
    from .study_plan_trigger import trigger_gamification_sidebar_action, trigger_study_plan_action


class SidebarWidget(QWidget):
    def __init__(self, parent: Optional['QWidget'] = None, settings_dialog_trigger: Optional[Callable] = None, settings: Optional[Dict[str, Any]] = None):
        if QWidget is object: return
        super().__init__(parent)
        
        self.settings = settings or {}
        self.settings_dialog_trigger = settings_dialog_trigger
        
        self.setObjectName("SidebarContent")

        try:
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        except Exception: pass

        if QPalette is not object and QColor is not object:
            try: 
                pal = self.palette()
                bg_color_hex = "#F4F1EA"
                
                if mw and hasattr(mw, 'pm') and mw.pm.night_mode():
                    bg_color_hex = "#131418"
                
                pal.setColor(QPalette.ColorRole.Window, QColor(bg_color_hex))
                self.setPalette(pal)
                self.setAutoFillBackground(True)
            except Exception: self.setAutoFillBackground(True)
        else: self.setAutoFillBackground(True)
        
        self.logo_widget: Optional['QWidget'] = None
        self._logo_stack: Optional['QWidget'] = None
        self._settings_svg_widget: Optional['QWidget'] = None
        self._dock_visibility_connections: dict[str, tuple[Optional[weakref.ReferenceType['DockWidgetType']], object]] = {}
        # dock object name -> weak ref of the launcher icon that toggles it.
        # Lets docks opened *outside* the launcher (e.g. "Search in Sidebar")
        # ask us to re-sync their icon's active state.
        self._dock_button_refs: dict[str, weakref.ReferenceType['PushButtonType']] = {}
        self._timer_widget_container: Optional['WidgetType'] = None; self._timer_time_label: Optional['LabelType'] = None
        self._timer_start_pause_button: Optional['PushButtonType'] = None; self._timer_reset_button: Optional['PushButtonType'] = None; self._timer_skip_button: Optional['PushButtonType'] = None
        self._start_icon: Optional['IconType'] = None; self._pause_icon: Optional['IconType'] = None; self._reset_icon: Optional['IconType'] = None; self._skip_icon: Optional['IconType'] = None
        self.init_ui()
        self.apply_stylesheet()
        
        if mw:
            try:
                from aqt import gui_hooks
                hook = self.apply_stylesheet
                gui_hooks.theme_did_change.append(hook)
                # Remove the hook when this widget is destroyed so old (already
                # deleted) sidebar instances don't accumulate across profile
                # switches and fire on dead C++ objects.
                def _drop_theme_hook(*_a, _h=hook):
                    try:
                        gui_hooks.theme_did_change.remove(_h)
                    except Exception:
                        pass
                try:
                    self.destroyed.connect(_drop_theme_hook)
                except Exception:
                    pass
            except Exception:
                pass

    def _load_timer_icons(self):
        if QIcon is object: return
        self._start_icon = self._create_qicon_helper(constants.START_ICON_FILENAME)
        self._pause_icon = self._create_qicon_helper(constants.PAUSE_ICON_FILENAME)
        self._reset_icon = self._create_qicon_helper(constants.RESET_ICON_FILENAME)
        self._skip_icon = self._create_qicon_helper(constants.SKIP_ICON_FILENAME)

    def _create_qicon_helper(self, filename: str) -> Optional['IconType']:
        if QIcon is object or not hasattr(constants, 'icons_folder'): return None
        path = os.path.join(constants.icons_folder, filename)
        if os.path.exists(path):
            try:
                icon = QIcon(path)
                if not icon.isNull(): return icon
            except Exception: pass
        return None

    def init_ui(self):
        if any(cls is object for cls in [QWidget, QVBoxLayout, QPushButton, QLabel, QFrame, QSize, Qt]): return
        if not mw: return

        main_layout = QVBoxLayout(self); main_layout.setContentsMargins(5, 10, 5, 10); main_layout.setSpacing(8)
        
        logo_path = self._get_logo_path()
        target_width = getattr(constants, 'SIDEBAR_WIDTH', 55) - 15

        if QSvgWidget is not object and QStackedWidget is not object and os.path.exists(logo_path):
            # Page 0 – the theme logo
            _logo_svg = QSvgWidget()
            self._load_theme_logo(_logo_svg)
            _logo_svg.setFixedSize(QSize(target_width, target_width))
            _logo_svg.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

            # Page 1 – the settings gear icon (coloured with theme accent)
            self._settings_svg_widget = QSvgWidget()
            self._settings_svg_widget.setFixedSize(QSize(target_width, target_width))
            self._settings_svg_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._refresh_settings_icon()

            # Stack the two pages
            self._logo_stack = QStackedWidget()
            self._logo_stack.setFixedSize(QSize(target_width, target_width))
            self._logo_stack.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self._logo_stack.addWidget(_logo_svg)                  # index 0 – logo
            self._logo_stack.addWidget(self._settings_svg_widget)  # index 1 – settings
            self._logo_stack.setCurrentIndex(0)
            self.logo_widget = self._logo_stack
        else:
            self.logo_widget = QLabel(_("Logo"))
            self.logo_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.logo_widget.setToolTip(_("Open Add-on Settings"))
        self.logo_widget.installEventFilter(self)
        try:
            self.logo_widget.setCursor(Qt.CursorShape.PointingHandCursor)
        except Exception:
            pass
        main_layout.addWidget(self.logo_widget); main_layout.addSpacing(15); main_layout.addStretch(1)

        feature_map = {
            "schema_weaver.svg": ("schema_weaver_enabled", toggle_schema_weaver, "LeftTagDock"),
            constants.WEBSITE_ICON_FILENAME: ("website_viewer_enabled", getattr(website_sidebar, 'toggle_website_dock', None), constants.WEBSITE_DOCK_OBJECT_NAME),
            constants.NOTEBOOK_ICON_FILENAME: ("notebook_enabled", getattr(notebook_sidebar, 'toggle_notebook_dock', None), constants.NOTEBOOK_DOCK_OBJECT_NAME),
            constants.MINDMAP_ICON_FILENAME: ("mindmap_enabled", getattr(mindmap_sidebar, 'toggle_mindmap_dock', None), constants.MINDMAP_DOCK_OBJECT_NAME),
            constants.GAME_ICON_FILENAME: ("gamification_sidebar_enabled", getattr(study_plan_trigger, 'trigger_gamification_sidebar_action', None), "GamificationSidebar"),
            constants.STUDY_PLAN_ICON_FILENAME: ("study_plan_widget_enabled", getattr(study_plan_trigger, 'trigger_study_plan_action', None), None),
        }
        
        top_icon_definitions = [
            ("schema_weaver.svg", _("Toggle Schema Weaver")),
            (constants.WEBSITE_ICON_FILENAME, _("Show/Hide Website Viewer")),
            (constants.NOTEBOOK_ICON_FILENAME, _("Show/Hide Notebook")), (constants.MINDMAP_ICON_FILENAME, _("Show/Hide MindMap")),
            (constants.GAME_ICON_FILENAME, _("Toggle Gamification Sidebar")),
            (constants.STUDY_PLAN_ICON_FILENAME, _("Configure Study Plan")),
        ]
        buttons_to_connect: dict[weakref.ReferenceType[QPushButton], str] = {}
        for icon_const, tooltip_text in top_icon_definitions:
            if icon_const == constants.STUDY_PLAN_ICON_FILENAME and not self.settings.get("study_plan_launcher_enabled", True):
                continue
            if icon_const not in feature_map: continue
            setting_key, action_func, dock_name = feature_map[icon_const]
            
            if self.settings.get(setting_key, True):
                button = self.create_icon_button(icon_const, tooltip_text)
                if button and callable(action_func):
                    btn_ref = weakref.ref(button)
                    qconnect(button.clicked, partial(self._handle_feature_click, action_func, dock_name, btn_ref))
                    
                    if dock_name:
                        buttons_to_connect[btn_ref] = dock_name
                        self._dock_button_refs[dock_name] = btn_ref
                    
                    if icon_const == constants.STUDY_PLAN_ICON_FILENAME:
                        button.setCheckable(False)

                    button.installEventFilter(self)
                    main_layout.addWidget(button)
                elif button:
                    button.setEnabled(False)
                    main_layout.addWidget(button)

        main_layout.addStretch(1)

        if self.settings.get("pomodoro_enabled", True) and hasattr(pomodoro, 'format_time'):
            self._load_timer_icons()

            self._timer_widget_container = QWidget()
            self._timer_widget_container.setObjectName("timerContainer")
            timer_layout = QVBoxLayout(self._timer_widget_container)
            timer_layout.setContentsMargins(2, 4, 2, 4); timer_layout.setSpacing(3)

            self._endel_orb_btn = EndelOrbButton(getattr(pomodoro, 'start_pause_action', None), self._timer_widget_container)
            self._endel_orb_btn.setToolTip(_("Start/Pause Timer"))
            timer_layout.addWidget(self._endel_orb_btn, 0, Qt.AlignmentFlag.AlignCenter)

            try: time_text = pomodoro.format_time(pomodoro.get_current_phase_duration())
            except Exception: time_text = pomodoro.format_time(constants.DEFAULT_POMODORO_CONFIG.get("work_minutes", 25) * 60)
            self._timer_time_label = QLabel(time_text); self._timer_time_label.setObjectName("timerTimeLabel")
            font = QFont(); font.setBold(True); font.setPointSize(11); self._timer_time_label.setFont(font)
            self._timer_time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            timer_layout.addWidget(self._timer_time_label)

            self._timer_phase_label = QLabel("专注" if get_effective_language() == "zh" else "FOCUS")
            self._timer_phase_label.setObjectName("timerPhaseLabel")
            self._timer_phase_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            timer_layout.addWidget(self._timer_phase_label)

            self._timer_start_pause_button = None
            ctrl_row = QHBoxLayout(); ctrl_row.setContentsMargins(3, 1, 3, 1); ctrl_row.setSpacing(2)
            self._timer_reset_button = self.create_timer_button(self._reset_icon, _("Reset Timer"), getattr(pomodoro, 'reset_action', None))
            self._timer_skip_button = self.create_timer_button(self._skip_icon, _("Skip current phase"), getattr(pomodoro, 'skip_action', None))
            for btn in (self._timer_reset_button, self._timer_skip_button):
                btn.setFixedSize(QSize(21, 21))
                btn.setIconSize(QSize(13, 13))
            ctrl_row.addWidget(self._timer_reset_button); ctrl_row.addWidget(self._timer_skip_button)
            timer_layout.addLayout(ctrl_row)

            self._endel_sync_btn = None
            zh = get_effective_language() == "zh"
            es_btn = QPushButton("Endel")
            es_btn.setObjectName("endelSyncBtn")
            es_btn.setCheckable(False)
            es_btn.setFixedHeight(19)
            es_btn.setFixedWidth(44)
            es_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            has_app = callable(getattr(endel_bridge, "is_installed", None)) and endel_bridge.is_installed()
            es_btn.setToolTip(
                (
                    "左键：打开 Endel 专注声景舱（声景 · 计时预设）" + ("\n右键：打开 Endel 客户端" if has_app else "")
                ) if zh else (
                    "Left-click: Open Endel Focus Pod (Soundscapes & Presets)" + ("\nRight-click: Open Endel app" if has_app else "")
                )
            )
            if callable(getattr(endel_focus_pod, "toggle_pod", None)):
                qconnect(es_btn.clicked, lambda _c=False, b=es_btn: endel_focus_pod.toggle_pod(b))
            if has_app:
                es_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                qconnect(es_btn.customContextMenuRequested, lambda _pt: endel_bridge.open_endel(background=False))
            self._endel_sync_btn = es_btn
            timer_layout.addWidget(es_btn, 0, Qt.AlignmentFlag.AlignCenter)

            main_layout.addWidget(self._timer_widget_container)

            line_bottom = QFrame(); line_bottom.setObjectName("bottomSeparatorLine")
            line_bottom.setFrameShape(QFrame.Shape.HLine); line_bottom.setFrameShadow(QFrame.Shadow.Sunken)
            main_layout.addWidget(line_bottom)
            
            self._timer_icon_button = self.create_icon_button(constants.TIMER_ICON_FILENAME, _("Timer Settings"))
            if self._timer_icon_button:
                self._timer_icon_button.setCheckable(False)
                if hasattr(pomodoro, 'open_pomodoro_config'): qconnect(self._timer_icon_button.clicked, pomodoro.open_pomodoro_config)
                else: self._timer_icon_button.setEnabled(False)
                main_layout.addWidget(self._timer_icon_button)
                self._timer_icon_button.installEventFilter(self)

            self.update_timer_ui()

        if self.settings.get("music_player_enabled", True):
            self._music_button = self.create_icon_button(constants.MUSIC_ICON_FILENAME, _("Play Music"))
            if self._music_button:
                self._music_button.setCheckable(False)
                if hasattr(background_music, 'toggle_music_menu'):
                    btn_ref = weakref.ref(self._music_button)
                    qconnect(self._music_button.clicked, lambda _checked, b=btn_ref: background_music.toggle_music_menu(b()))
                else: self._music_button.setEnabled(False)
                main_layout.addWidget(self._music_button)
                self._music_button.installEventFilter(self)
                # Show the playing track's cover art on this button.
                if hasattr(background_music, 'set_artwork_callback'):
                    _self_ref = weakref.ref(self)
                    _btn_ref = weakref.ref(self._music_button)
                    def _on_music_artwork(path, _s=_self_ref, _b=_btn_ref):
                        s, b = _s(), _b()
                        if s is not None and b is not None:
                            s._set_music_button_artwork(b, path)
                    background_music.set_artwork_callback(_on_music_artwork)
        
        for button_ref, dock_name in buttons_to_connect.items():
            QTimer.singleShot(500, partial(self._setup_dock_visibility_connection, button_weak_ref=button_ref, dock_object_name=dock_name))

    def _handle_feature_click(self, action_func: Callable, dock_name: Optional[str], button_weak_ref: weakref.ReferenceType['PushButtonType']):
        """
        Handles the button click. Executes the module action first (which should lazy-load 
        the widget if it's not created yet), then attempts to connect the visibility listeners.
        """
        try:
            if callable(action_func):
                action_func()
        except Exception as e:
            print(f"Error executing sidebar action: {e}")

        if dock_name:
            self.sync_dock_button(dock_name)

    def _setup_dock_visibility_connection(self, button_weak_ref: weakref.ReferenceType['PushButtonType'], dock_object_name: str):
        button = button_weak_ref() if button_weak_ref else None
        if not mw or not button or not callable(qconnect): return
        try:
            target_dock: Optional['DockWidgetType'] = mw.findChild(QDockWidget, dock_object_name)
            if target_dock:
                connection_slot = partial(self._update_button_active_state_from_ref, button_weak_ref=button_weak_ref)
                self._dock_visibility_connections[dock_object_name] = (weakref.ref(target_dock), connection_slot)
                qconnect(target_dock.visibilityChanged, connection_slot)
                self._update_button_active_state(target_dock.isVisible(), button)
            else:
                self._update_button_active_state(False, button)
        except Exception as e:
            self._update_button_active_state(False, button)

    def _update_button_active_state_from_ref(self, is_visible: bool, button_weak_ref: weakref.ReferenceType['PushButtonType']):
        if button := button_weak_ref(): self._update_button_active_state(is_visible, button)

    def _update_button_active_state(self, is_visible: bool, button: 'PushButtonType'):
        if not button or not button.isCheckable() or not button.property("isMainIconButton"): return
        if button.isChecked() == is_visible: return
        button.setChecked(is_visible)
        normal_icon = button.property("normalIcon"); white_icon = button.property("whiteIcon")
        if isinstance(normal_icon, QIcon) and isinstance(white_icon, QIcon):
            target_icon = white_icon if is_visible else normal_icon
            button.setIcon(target_icon)
        button.update()

    def sync_dock_button(self, dock_object_name: Optional[str]):
        """Public hook so docks opened *outside* their launcher button still
        highlight the matching icon.

        The visibility listener that drives a button's active state is normally
        wired up only when the user clicks that launcher button. When a dock is
        opened by another path instead (e.g. the 'Search in Sidebar' context
        menu), call this so the listener gets connected and the icon is synced
        to the dock's current visibility."""
        if not dock_object_name: return
        btn_ref = self._dock_button_refs.get(dock_object_name)
        if btn_ref is None: return
        # A profile change can replace a lazily created dock. Reconnect to the
        # current object instead of keeping the old dock's visibility listener.
        existing = self._dock_visibility_connections.get(dock_object_name)
        if existing:
            current = mw.findChild(QDockWidget, dock_object_name) if mw else None
            previous = existing[0]() if existing[0] else None
            if previous is not current:
                if previous is not None:
                    try:
                        previous.visibilityChanged.disconnect(existing[1])
                    except (RuntimeError, TypeError):
                        pass
                self._dock_visibility_connections.pop(dock_object_name, None)
        # Not connected yet → wire it up (this also syncs the state once).
        if dock_object_name not in self._dock_visibility_connections:
            self._setup_dock_visibility_connection(btn_ref, dock_object_name)
            return
        # Already connected → just refresh against the dock's current state.
        try:
            dock = mw.findChild(QDockWidget, dock_object_name) if mw else None
            button = btn_ref()
            if dock is not None and button is not None:
                self._update_button_active_state(dock.isVisible(), button)
        except Exception:
            pass

    def create_timer_button(self, icon: 'IconType', tooltip: str, action: Callable) -> 'PushButtonType':
        btn = QPushButton()
        btn.setObjectName("timerControlButton"); btn.setToolTip(tooltip)
        if icon: btn.setIcon(icon)
        btn.setFlat(True)
        btn.setIconSize(QSize(constants.TIMER_BUTTON_ICON_SIZE, constants.TIMER_BUTTON_ICON_SIZE))
        if callable(action): qconnect(btn.clicked, action)
        else: btn.setEnabled(False)
        return btn

    def create_icon_button(self, icon_filename: str, tooltip_text: str) -> Optional['PushButtonType']:
        if any(c is object for c in [QPushButton, QIcon, QSize]): return None
        button = QPushButton(); button.setToolTip(tooltip_text)
        sidebar_width = getattr(constants, 'SIDEBAR_WIDTH', 55)
        button_icon_size = getattr(constants, 'BUTTON_ICON_SIZE', 30)
        button.setFixedSize(QSize(sidebar_width - 10, button_icon_size + 10))
        button.setIconSize(QSize(button_icon_size, button_icon_size))
        button.setFlat(True); button.setProperty("isMainIconButton", True)
        button.setCheckable(True)
        normal_icon = self._create_qicon_helper(icon_filename)
        base, ext = os.path.splitext(icon_filename); white_icon = self._create_qicon_helper(f"{base}_white{ext}")
        empty_icon = QIcon()
        valid_normal_icon = normal_icon if (normal_icon and not normal_icon.isNull()) else empty_icon
        valid_white_icon = white_icon if (white_icon and not white_icon.isNull()) else valid_normal_icon
        button.setProperty("normalIcon", valid_normal_icon)
        button.setProperty("whiteIcon", valid_white_icon)
        if valid_normal_icon is not empty_icon: button.setIcon(valid_normal_icon)
        else: button.setText("?")
        return button

    def _set_music_button_artwork(self, button: 'PushButtonType', path: Optional[str]) -> None:
        """Swap the music button icon: cover art while playing, music icon otherwise."""
        try:
            size = getattr(constants, 'BUTTON_ICON_SIZE', 30)
            if path and os.path.exists(path):
                pix = QPixmap(path)
                if not pix.isNull():
                    pix = pix.scaled(
                        QSize(size, size),
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    # Round the corners like the player artwork (reuse helper).
                    rounder = getattr(background_music, '_rounded_pixmap', None)
                    if callable(rounder):
                        pix = rounder(pix, 7)
                    icon = QIcon(pix)
                    # Same icon for normal/hover so the eventFilter swap keeps the cover.
                    button.setProperty("normalIcon", icon)
                    button.setProperty("whiteIcon", icon)
                    button.setIcon(icon)
                    return
            # No artwork (paused/stopped/SoundCloud) → restore the default icons.
            normal = self._create_qicon_helper(constants.MUSIC_ICON_FILENAME)
            base, ext = os.path.splitext(constants.MUSIC_ICON_FILENAME)
            white = self._create_qicon_helper(f"{base}_white{ext}")
            empty = QIcon()
            valid_normal = normal if (normal and not normal.isNull()) else empty
            valid_white = white if (white and not white.isNull()) else valid_normal
            button.setProperty("normalIcon", valid_normal)
            button.setProperty("whiteIcon", valid_white)
            button.setIcon(valid_normal)
        except RuntimeError:
            pass  # underlying C++ button already deleted
        except Exception as e:
            print(f"Launcher: music artwork update failed: {e}")

    def _show_settings_dialog(self):
        if self.settings_dialog_trigger:
            self.settings_dialog_trigger()
        else:
            showWarning(_("Settings dialog could not be opened."))

    def eventFilter(self, watched: 'ObjectType', event: 'EventType') -> bool:
        if any(c is object for c in [QObject, QEvent, MouseButton, QIcon, QPushButton]): return super().eventFilter(watched, event)
        if isinstance(watched, QPushButton) and watched.property("isMainIconButton"):
            if watched.isEnabled():
                normal_icon = watched.property("normalIcon"); white_icon = watched.property("whiteIcon"); is_checked = watched.isChecked()
                if isinstance(normal_icon, QIcon) and isinstance(white_icon, QIcon):
                    if event.type() == QEvent.Type.Enter: watched.setIcon(white_icon)
                    elif event.type() == QEvent.Type.Leave: watched.setIcon(white_icon if is_checked and watched.isCheckable() else normal_icon)
        elif watched == self.logo_widget:
            if event.type() == QEvent.Type.Enter and self._logo_stack is not None:
                self._logo_stack.setCurrentIndex(1)
            elif event.type() == QEvent.Type.Leave and self._logo_stack is not None:
                self._logo_stack.setCurrentIndex(0)
            elif event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self._show_settings_dialog()
                return True
        return super().eventFilter(watched, event)

    # ── Logo helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _get_logo_path() -> str:
        """Return the SVG path for the currently active colour theme."""
        icons = getattr(constants, 'icons_folder', '.')
        _LOGO_MAP = {
            "ocean":   "logo.svg",
            "orchid":  "logo_orchid.svg",
            "forest":  "logo_forest.svg",
            "deluge":  "logo_deluge.svg",
            "horizon": "logo_horizon.svg",
            "dusty":   "logo_dusty.svg",
            "partita": "logo_partita.svg",
        }
        try:
            from .theme import get_active_theme
            theme_name = get_active_theme()
        except Exception:
            theme_name = "ocean"
        filename = _LOGO_MAP.get(theme_name, "logo.svg")
        path = os.path.join(icons, filename)
        # Graceful fallback: if the theme-specific file is missing, use default
        if not os.path.exists(path):
            path = os.path.join(icons, "logo.svg")
        return path

    def update_logo(self) -> None:
        """Reload the logo SVG to reflect the current colour theme."""
        if self.logo_widget is None or QSvgWidget is object:
            return
        try:
            if self._logo_stack is not None and self._logo_stack.count() > 0:
                first = self._logo_stack.widget(0)
                if isinstance(first, QSvgWidget):
                    self._load_theme_logo(first)
            elif isinstance(self.logo_widget, QSvgWidget):
                self._load_theme_logo(self.logo_widget)
            self._refresh_settings_icon()
        except Exception:
            pass

    @staticmethod
    def _load_theme_logo(widget) -> None:
        """Load the current logo, recolouring only its blue layer for Custom."""
        logo_path = SidebarWidget._get_logo_path()
        try:
            from .theme import get_active_theme, palette
            if get_active_theme() == "custom" and QByteArray is not object:
                from .logo_utils import recoloured_brand_svg_bytes
                accent = palette(False).get("blue", "#0071D3")
                widget.load(QByteArray(recoloured_brand_svg_bytes(logo_path, accent)))
                return
        except Exception:
            pass
        widget.load(logo_path)

    @staticmethod
    def _get_settings_svg_bytes(color: str) -> bytes:
        """Load settings.svg and inject *color* as the fill colour."""
        icons = getattr(constants, 'icons_folder', '.')
        path = os.path.join(icons, "settings.svg")
        if not os.path.exists(path):
            return b""
        try:
            import re
            with open(path, "r", encoding="utf-8") as f:
                svg = f.read()
            # Replace currentColor occurrences
            svg = svg.replace("currentColor", color)
            # If SVG has no explicit fill/stroke at all, inject fill on root <svg>
            if "fill=" not in svg and "stroke=" not in svg:
                svg = re.sub(r"(<svg\b)", rf'\1 fill="{color}"', svg, count=1)
            return svg.encode("utf-8")
        except Exception:
            return b""

    def _refresh_settings_icon(self) -> None:
        """Re-colour the settings SVG with the current theme's primary accent."""
        if self._settings_svg_widget is None or QSvgWidget is object or QByteArray is object:
            return
        try:
            from .theme import palette
            night = mw.pm.night_mode() if mw and hasattr(mw, 'pm') else False
            color = palette(night).get("blue_accent", "#0071D3")
            data = self._get_settings_svg_bytes(color)
            if data:
                self._settings_svg_widget.load(QByteArray(data))
        except Exception:
            pass

    def apply_stylesheet(self):
        if not hasattr(self, 'setStyleSheet'): return

        self.update_logo()

        night = bool(mw and hasattr(mw, 'pm') and mw.pm.night_mode())
        try:
            from .theme import palette as _tp
            c = _tp(night)
            bg          = "#131418" if night else "#F4F1EA"
            border_line = c['grey_light']
            accent_hex  = c['blue_accent'] if night else c['blue']
            timer_text  = c['text_muted']
            timer_hover = c['hover_subtle']
            timer_press = c['grey_mid']
            sep         = c['grey_light']
            accent_bright_hex = c.get('blue_bright', accent_hex)
        except Exception:
            bg          = "#131418" if night else "#F4F1EA"
            border_line = "#272830" if night else "#E6E2D8"
            accent_hex  = "#8FD4A4" if night else "#619971"
            timer_text  = "#9A9BA3" if night else "#6E716B"
            timer_hover = "#23252C" if night else "#EFECE4"
            timer_press = "#363842" if night else "#D4CFC3"
            sep         = border_line
            accent_bright_hex = "#8FD4A4"

        if getattr(self, "_endel_orb_btn", None) is not None:
            try:
                self._endel_orb_btn.set_theme(accent_hex, accent_bright_hex, night)
            except Exception:
                pass
        if callable(getattr(endel_focus_pod, "refresh_theme", None)):
            try:
                endel_focus_pod.refresh_theme()
            except Exception:
                pass

        def _hex_rgb(hx: str) -> tuple[int, int, int]:
            hx = (hx or "").lstrip("#")
            if len(hx) == 6:
                try:
                    return int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
                except ValueError:
                    pass
            return (143, 212, 164) if night else (97, 153, 113)

        ar, ag, ab = _hex_rgb(accent_hex)
        hover_wash = f"rgba({ar}, {ag}, {ab}, {0.16 if night else 0.13})"
        active_wash = f"rgba({ar}, {ag}, {ab}, {0.24 if night else 0.20})"
        active_rim = f"rgba({ar}, {ag}, {ab}, {0.42 if night else 0.36})"
        radius = 10
        stylesheet = f"""
           QWidget#SidebarContent {{ background-color: {bg}; border: none; border-right: 1px solid {border_line}; }}
           QPushButton[isMainIconButton="true"] {{ background-color: transparent; border: 1px solid transparent; border-radius: {radius}px; }}
           QPushButton[isMainIconButton="true"]:!disabled:hover,
           QPushButton[isMainIconButton="true"]:!disabled:pressed {{ background-color: {hover_wash}; border: 1px solid {active_rim}; }}
           QPushButton[isMainIconButton="true"]:checked {{ background-color: {active_wash}; border: 1px solid {active_rim}; }}
           QPushButton[isMainIconButton="true"][checkable="false"]:checked {{ background-color: transparent; border: 1px solid transparent; }}
           QPushButton#timerControlButton {{ background-color: transparent; border: none; border-radius: 6px; }}
           QPushButton#timerControlButton:!disabled:hover {{ background-color: {timer_hover}; }}
           QPushButton#timerControlButton:!disabled:pressed {{ background-color: {timer_press}; }}
           QLabel#timerTimeLabel {{ color: {timer_text}; font-weight: 700; font-size: 11px; font-variant-numeric: tabular-nums; letter-spacing: 0.3px; }}
           QLabel#timerPhaseLabel {{ color: {timer_text}; font-size: 9px; font-weight: 600; opacity: 0.72; letter-spacing: 0.4px; }}
           QPushButton#endelSyncBtn {{ background-color: transparent; color: {timer_text}; border: 1px solid {border_line}; border-radius: 9px; font-size: 9px; font-weight: 650; padding: 0 4px; }}
           QPushButton#endelSyncBtn:hover {{ background-color: {hover_wash}; border-color: {active_rim}; }}
           QPushButton#endelSyncBtn:checked {{ background-color: {active_wash}; color: {accent_hex}; border-color: {active_rim}; }}
           QFrame#bottomSeparatorLine {{ border: none; border-top: 1px solid {sep}; margin: 6px 4px; min-height: 1px; max-height: 1px; }}
           """
        self.setStyleSheet(stylesheet)

    def update_timer_ui(self):
        if not self._timer_time_label or not hasattr(pomodoro, 'current_state'):
            return
        try:
            state = pomodoro.current_state
            is_active = state in [constants.STATE_WORK, constants.STATE_SHORT_BREAK, constants.STATE_LONG_BREAK]
            prev = getattr(pomodoro, 'previous_state', constants.STATE_IDLE)
            intended = getattr(pomodoro, 'intended_next_state', constants.STATE_WORK)
            eff = prev if state == constants.STATE_PAUSED else (intended if state == constants.STATE_IDLE else state)
            is_break = eff in [constants.STATE_SHORT_BREAK, constants.STATE_LONG_BREAK]
            if self._timer_start_pause_button is not None:
                self._timer_start_pause_button.setIcon(self._pause_icon if is_active else self._start_icon)
            if getattr(self, "_endel_orb_btn", None) is not None:
                prog = pomodoro.get_progress_ratio() if hasattr(pomodoro, "get_progress_ratio") else 0.0
                self._endel_orb_btn.set_state(is_active, is_break, prog)
            if getattr(self, "_timer_phase_label", None) is not None:
                zh = get_effective_language() == "zh"
                self._timer_phase_label.setText(("休息" if is_break else "专注") if zh else ("BREAK" if is_break else "FOCUS"))
            self.update_timer_label_only()
        except Exception as e:
            print(f"Error updating timer UI: {e}")

    def update_timer_label_only(self):
        if not self._timer_time_label or not hasattr(pomodoro, 'format_time') or not hasattr(pomodoro, 'time_remaining'):
            return
        try:
            self._timer_time_label.setText(pomodoro.format_time(pomodoro.time_remaining))
            if getattr(self, "_endel_orb_btn", None) is not None:
                state = getattr(pomodoro, 'current_state', constants.STATE_IDLE)
                is_active = state in [constants.STATE_WORK, constants.STATE_SHORT_BREAK, constants.STATE_LONG_BREAK]
                prev = getattr(pomodoro, 'previous_state', constants.STATE_IDLE)
                intended = getattr(pomodoro, 'intended_next_state', constants.STATE_WORK)
                eff = prev if state == constants.STATE_PAUSED else (intended if state == constants.STATE_IDLE else state)
                is_break = eff in [constants.STATE_SHORT_BREAK, constants.STATE_LONG_BREAK]
                prog = pomodoro.get_progress_ratio() if hasattr(pomodoro, "get_progress_ratio") else 0.0
                self._endel_orb_btn.set_state(is_active, is_break, prog)
        except Exception as e:
            print(f"Error updating timer label: {e}")
