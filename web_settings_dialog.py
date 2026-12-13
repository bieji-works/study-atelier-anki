# -*- coding: utf-8 -*-
"""
SynapsePro — Web-based Settings Dialog
======================================
A QWebEngineView-hosted settings UI (settings_web/settings.html) that mirrors
the same console.log bridge used by the onboarding dialog.

Bridge protocol (JS -> Python), every message is a console.log of the form
``SYNAPSEPRO_SETTINGS:<action>[:<payload>]``:

    ready                -> Python injects the current config via initSettings(...)
    save:<json>          -> store the new settings and accept() the dialog
    cancel               -> reject() the dialog
    editTheme            -> open the native colour editor, push the result back
    editShortcut:<key>   -> record a native Qt shortcut for one sidebar tool
    selectExampleBackground:<key> -> stage one bundled example wallpaper
    openUrl:<url>        -> open the url in the system browser

Public API (matches the native SettingsDialog so __init__.show_settings_dialog
can use either):
    dlg = WebSettingsDialog(addon_settings, mw)
    if dlg.is_available() and dlg.exec():
        new = dlg.get_new_settings()
"""

import os
import json
import base64
import sys
import threading
import time
import re
from typing import Any, Dict, Optional

try:
    from . import constants
except Exception:
    class _C:  # pragma: no cover - safety fallback
        addon_path = "."; icons_folder = "."; ADDON_DISPLAY_NAME = "Synapse"; ADDON_VERSION = ""
    constants = _C()  # type: ignore

try:
    from .web_i18n import translations as _web_translations
except Exception:
    def _web_translations(_surface): return {}  # type: ignore

try:
    from . import sidebar_shortcuts
except Exception:
    sidebar_shortcuts = None  # type: ignore

try:
    from .locales import _
except Exception:
    def _(text):  # type: ignore
        return text

try:
    from aqt import mw
except Exception:
    mw = None  # type: ignore

# ── Qt 6 imports ───────────────────────────────────────────────────────────────
_QT_AVAILABLE = False
try:
    from aqt.qt import (
        QDialog, QDialogButtonBox, QKeySequence, QKeySequenceEdit, QLabel,
        QPushButton, QVBoxLayout, QDesktopServices, QUrl, Qt, pyqtSignal,
        QBuffer, QIODevice, QSize, QTimer,
    )
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    from PyQt6.QtGui import QColor, QImageReader
    _QT_AVAILABLE = True
except ImportError:
    pass


# Accent (blue) + pressed colour for each preset — kept in sync with the HTML.
_PRESET_ACCENTS = {
    "ocean":   ("#0071D3", "#004990"),
    "orchid":  ("#E95ACC", "#CB51B3"),
    "forest":  ("#619971", "#477154"),
    "deluge":  ("#7961A9", "#65508D"),
    "horizon": ("#6183A9", "#4B6683"),
    "dusty":   ("#5A9491", "#4E8280"),
    "partita": ("#C65D4F", "#963E33"),
}
_THEME_LOGOS = {
    "ocean":   "logo.svg",
    "orchid":  "logo_orchid.svg",
    "forest":  "logo_forest.svg",
    "deluge":  "logo_deluge.svg",
    "horizon": "logo_horizon.svg",
    "dusty":   "logo_dusty.svg",
    "partita": "logo_partita.svg",
}

_COUNTER_COLOR_DEFAULTS = {
    "deck_counter_new_light": "#0071D3",
    "deck_counter_learn_light": "#E60012",
    "deck_counter_due_light": "#00A000",
    "deck_counter_new_dark": "#4FACFE",
    "deck_counter_learn_dark": "#FF6B6B",
    "deck_counter_due_dark": "#63D471",
}
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _safe_counter_color(value: Any, fallback: str) -> str:
    return value.upper() if isinstance(value, str) and _HEX_COLOR_RE.fullmatch(value) else fallback

EXAMPLE_WALLPAPER_DIR = "example_wallpapers"
EXAMPLE_WALLPAPERS = (
    ("light", "synapsepro_starter_light.webp", "Light Wallpaper",
     "A bright wallpaper designed for Light Mode."),
    ("dark", "synapsepro_starter_dark.webp", "Dark Wallpaper",
     "A dark wallpaper designed for Dark Mode."),
    ("abstract", "synapsepro_starter_abstract.webp", "Abstract Wallpaper",
     "A colorful abstract wallpaper suitable for either mode."),
)
_EXAMPLE_PREVIEW_CACHE: Dict[tuple, str] = {}

# Config keys that are simple on/off toggles.
_TOGGLE_KEYS = [
    "workspace_mindmap_tab", "workspace_roadmap_tab",
    "gamification_popups_enabled", "gamification_popup_rank",
    "gamification_popup_level", "gamification_popup_challenge",
    "minimal_dashboard_enabled", "dashboard_wide_deck_list",
    "gamification_widgets_enabled", "study_plan_widget_enabled",
    "daily_fact_widget_enabled", "deadline_bar_enabled",
    "statistics_widget_enabled", "deck_overview_enabled", "mindmap_enabled",
    "gamification_sidebar_enabled", "music_player_enabled", "pomodoro_enabled",
    "website_viewer_enabled", "notebook_enabled",
    "mygo_stage_enabled", "mygo_fog_enabled", "mygo_sparks_enabled",
    "mygo_smoke_enabled", "mygo_glass_enabled", "mygo_bass_enabled",
    "mygo_fireworks_enabled", "mygo_fireworks_text_enabled", "enhanced_deck_tree_enabled",
    "review_power_tools_enabled", "otd_ai_enabled",
]


def _html_path() -> str:
    base = getattr(constants, "addon_path", "") or os.path.dirname(__file__)
    return os.path.join(base, "settings_web", "settings.html")


if _QT_AVAILABLE:

    class _SettingsPage(QWebEnginePage):
        """Intercepts the console.log bridge messages from the page."""
        message = pyqtSignal(str)

        def javaScriptConsoleMessage(self, level, message, line, source):
            PREFIX = "SYNAPSEPRO_SETTINGS:"
            if isinstance(message, str) and message.startswith(PREFIX):
                try:
                    self.message.emit(message[len(PREFIX):])
                except Exception as e:
                    print(f"WebSettings: bridge emit failed: {e}")

    class WebSettingsDialog(QDialog):
        def __init__(self, current_config: Dict, parent=None):
            super().__init__(parent)
            self.current_config = dict(current_config or {})
            self._custom_theme_colors = dict(self.current_config.get("custom_theme_colors", {}))
            self._shortcut_values = (
                sidebar_shortcuts.normalise_shortcut_map(
                    self.current_config.get("sidebar_shortcuts", {})
                )
                if sidebar_shortcuts else {}
            )
            self._result: Optional[Dict] = None
            self._injected = False
            self._background_action: Optional[str] = None
            try:
                from . import custom_background
                custom_background.discard_pending()
                self.rejected.connect(custom_background.discard_pending)
            except Exception:
                pass

            html = _html_path()
            self._available = os.path.exists(html)
            if not self._available:
                print(f"WebSettings: not available (html exists={os.path.exists(html)})")
                return

            self.setWindowTitle(f"{getattr(constants, 'ADDON_DISPLAY_NAME', 'Study Atelier')} - {_('Settings')}")
            self.resize(900, 640)
            self.setMinimumSize(640, 460)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            self._view = QWebEngineView(self)
            self._page = _SettingsPage(self._view)
            self._view.setPage(self._page)
            self._page.message.connect(self._on_message)
            self._view.loadFinished.connect(self._on_load_finished)
            layout.addWidget(self._view)

            try:
                self._view.settings().setAttribute(
                    QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,
                    True,
                )
            except Exception as e:
                print(f"WebSettings: could not enable optional web permissions: {e}")

            # Match the page background to the theme BEFORE anything paints —
            # otherwise the view flashes white in dark mode while loading.
            try:
                self._page.setBackgroundColor(
                    QColor("#2c2c2c") if self._is_night() else QColor("#ffffff"))
            except Exception:
                pass

            self._view.setUrl(QUrl.fromLocalFile(html))

        # -- public API ------------------------------------------------------
        def is_available(self) -> bool:
            return bool(self._available)

        def get_new_settings(self) -> Dict:
            s = dict(self._result or {})
            from .deck_overview_options import normalize
            s.update(normalize(s))
            # custom colours are managed natively (see _edit_theme), not in JS.
            s["custom_theme_colors"] = self._custom_theme_colors
            try:
                s["stats_time_range"] = int(s.get("stats_time_range", 7))
            except Exception:
                s["stats_time_range"] = 7
            if sidebar_shortcuts:
                s["sidebar_shortcuts"] = sidebar_shortcuts.normalise_shortcut_map(
                    s.get("sidebar_shortcuts", self._shortcut_values)
                )
            else:
                s["sidebar_shortcuts"] = dict(self._shortcut_values)
            s["deck_counter_colors_enabled"] = bool(s.get("deck_counter_colors_enabled", False))
            for key, fallback in _COUNTER_COLOR_DEFAULTS.items():
                s[key] = _safe_counter_color(s.get(key), fallback)
            if s.get("mygo_stage_mood") not in ("partita", "forest", "cassette", "still"):
                s["mygo_stage_mood"] = "partita"
            if s.get("mygo_fireworks_sound") in ("piano", "woodblock"):
                s["mygo_fireworks_sound"] = "voice_zh" if is_zh_lang(s) else "voice_en"
            elif s.get("mygo_fireworks_sound") not in ("voice_zh", "voice_en", "chime", "firework", "mute"):
                s["mygo_fireworks_sound"] = "chime"
            if s.get("mygo_fireworks_mode") not in ("smart", "all"):
                s["mygo_fireworks_mode"] = "smart"
            try:
                s["mygo_fireworks_volume"] = max(0, min(100, int(s.get("mygo_fireworks_volume", 70))))
            except Exception:
                s["mygo_fireworks_volume"] = 70
            if s.get("otd_note_source") not in ("obsidian", "flomo"):
                s["otd_note_source"] = "obsidian"
            return s

        # -- bridge ----------------------------------------------------------
        def _on_load_finished(self, ok: bool):
            if ok:
                self._inject()

        def _on_message(self, rest: str):
            action, _sep, payload = rest.partition(":")
            try:
                if action == "ready":
                    self._inject()
                elif action == "save":
                    self._on_save(payload)
                elif action == "cancel":
                    self.reject()
                elif action == "developerUnlock":
                    if not getattr(self, '_developer_opening', False):
                        self._developer_opening = True
                        # Leave the WebEngine console callback before opening
                        # another dialog with its own event loop.
                        QTimer.singleShot(0, self._open_developer_console)
                elif action == "editTheme":
                    self._edit_theme()
                elif action == "editShortcut":
                    self._edit_shortcut(payload)
                elif action == "selectBackground":
                    self._select_background()
                elif action == "selectExampleBackground":
                    self._select_example_background(payload)
                elif action == "removeBackground":
                    self._remove_background()
                elif action == "openAudioPerm":
                    from . import mygo_audio_bass
                    mygo_audio_bass.open_permission_settings()
                elif action == "openUrl":
                    if payload:
                        QDesktopServices.openUrl(QUrl(payload))
            except Exception as e:
                print(f"WebSettings: error handling '{action}': {e}")

        def _open_developer_console(self):
            try:
                from . import developer_console
                developer_console.unlock()
                message = _("Developer console unlocked")
                self._page.runJavaScript(
                    "window.developerConsoleStatus && developerConsoleStatus(%s, true);" % json.dumps(message))
                developer_console.open_console(self)
            except Exception as exc:
                from aqt.utils import showWarning
                message = _("Could not open the developer console: {}" ).format(str(exc))
                self._page.runJavaScript(
                    "window.developerConsoleStatus && developerConsoleStatus(%s, true);" % json.dumps(message))
                showWarning(message, parent=self)
            finally:
                self._developer_opening = False

        def _inject(self):
            if self._injected:
                return
            self._injected = True
            try:
                payload = json.dumps(self._build_payload())
                self._page.runJavaScript(f"window.initSettings && initSettings({payload});")
            except Exception as e:
                print(f"WebSettings: inject failed: {e}")

        def _on_save(self, payload: str):
            try:
                self._result = json.loads(payload) if payload else {}
            except Exception as e:
                print(f"WebSettings: bad save payload: {e}")
                self._result = {}
            try:
                from . import custom_background
                if self._background_action == "replace":
                    custom_background.commit_pending()
                elif self._background_action == "remove":
                    custom_background.remove_image()
                custom_background.discard_pending()
            except Exception as e:
                print(f"WebSettings: could not commit background change: {e}")
            self.accept()

        def _edit_theme(self):
            try:
                from . import theme_editor_dialog
                from .theme import COLOR_THEMES
                active = self.current_config.get("active_color_theme", "ocean")
                if self._custom_theme_colors:
                    initial = dict(self._custom_theme_colors)
                else:
                    preset = active if active in COLOR_THEMES else "ocean"
                    raw = COLOR_THEMES[preset][False]
                    initial = {k: raw[k] for k in ("blue", "blue_hover", "blue_pressed", "blue_bright")}
                dlg = theme_editor_dialog.ThemeEditorDialog(initial, self)
                if dlg.exec():
                    self._custom_theme_colors = dlg.get_colors()
                    c = self._custom_theme_colors
                    accent = c.get("blue", "#0071D3")
                    press = c.get("blue_pressed", c.get("blue_hover", "#004990"))
                    data = json.dumps({
                        "accent": accent,
                        "accentPress": press,
                        "logo": self._logo_uri("logo.svg", accent),
                    })
                    self._page.runJavaScript(f"window.applyCustomTheme && applyCustomTheme({data});")
            except Exception as e:
                print(f"WebSettings: theme editor error: {e}")

        def _push_background_state(self):
            try:
                from . import custom_background
                staged = custom_background.pending_image_path()
                if self._background_action == "replace":
                    has_image = os.path.isfile(staged)
                    preview = custom_background.data_uri_for(staged)
                elif self._background_action == "remove":
                    has_image = False
                    preview = ""
                else:
                    has_image = custom_background.has_image()
                    preview = custom_background.preview_data_uri()
                data = {
                    "hasImage": has_image,
                    "preview": preview,
                    "qualityWarning": (
                        custom_background.would_upscale_strongly(staged)
                        if self._background_action == "replace" and has_image
                        else custom_background.would_upscale_strongly()
                        if has_image else False
                    ),
                }
                self._page.runJavaScript(
                    "window.updateCustomBackground && updateCustomBackground(%s);"
                    % json.dumps(data)
                )
            except Exception as e:
                print(f"WebSettings: background preview update failed: {e}")

        def _select_background(self):
            try:
                from . import custom_background
                # Keep an already staged image until the user confirms a valid
                # replacement. Cancelling the picker must not discard it.
                if custom_background.import_image(
                    self, custom_background.pending_image_path()
                ):
                    self._background_action = "replace"
                    self._push_background_state()
            except Exception as e:
                print(f"WebSettings: background import failed: {e}")

        @staticmethod
        def _example_wallpaper_path(key: str) -> str:
            filename = next(
                (item[1] for item in EXAMPLE_WALLPAPERS if item[0] == key), ""
            )
            return os.path.join(constants.icons_folder, EXAMPLE_WALLPAPER_DIR, filename) if filename else ""

        def _select_example_background(self, key: str):
            try:
                from . import custom_background
                path = self._example_wallpaper_path(key)
                if not path or not os.path.isfile(path):
                    return
                # import_image_file() replaces the staged image atomically on
                # success; keep the previous preview intact if decoding fails.
                if custom_background.import_image_file(
                    path, parent=self, target_path=custom_background.pending_image_path()
                ):
                    self._background_action = "replace"
                    self._push_background_state()
            except Exception as e:
                print(f"WebSettings: example background import failed: {e}")

        def _remove_background(self):
            try:
                from . import custom_background
                custom_background.discard_pending()
                self._background_action = "remove"
                self._push_background_state()
            except Exception as e:
                print(f"WebSettings: background removal failed: {e}")

        def _edit_shortcut(self, feature_key: str):
            """Record one native Qt key chord and return it to the web UI."""
            if (
                not sidebar_shortcuts
                or feature_key not in constants.SIDEBAR_SHORTCUT_KEYS
            ):
                return
            try:
                feature = _(sidebar_shortcuts.FEATURE_LABELS.get(feature_key, "Sidebar"))
                dlg = QDialog(self)
                dlg.setWindowTitle(_("Keyboard Shortcut") + f" — {feature}")
                dlg.setModal(True)
                dlg.setMinimumWidth(390)

                layout = QVBoxLayout(dlg)
                prompt = QLabel(_("Press the desired key combination."))
                prompt.setWordWrap(True)
                layout.addWidget(prompt)

                edit = QKeySequenceEdit(dlg)
                try:
                    edit.setMaximumSequenceLength(1)
                    edit.setClearButtonEnabled(True)
                except (AttributeError, TypeError):
                    pass
                current = self._shortcut_values.get(feature_key, "")
                if current:
                    edit.setKeySequence(QKeySequence.fromString(
                        current, QKeySequence.SequenceFormat.PortableText
                    ))
                layout.addWidget(edit)

                hint = QLabel(_("Use Ctrl, Alt, Command or a function key."))
                hint.setWordWrap(True)
                hint.setStyleSheet("color:#8e8e93;font-size:11px;")
                layout.addWidget(hint)

                error = QLabel("")
                error.setWordWrap(True)
                error.setStyleSheet("color:#d93025;font-size:11px;")
                layout.addWidget(error)

                buttons = QDialogButtonBox(
                    QDialogButtonBox.StandardButton.Save
                    | QDialogButtonBox.StandardButton.Cancel,
                    parent=dlg,
                )
                from .locales import translate_standard_buttons
                translate_standard_buttons(buttons)
                clear_button = buttons.addButton(
                    _("Clear Shortcut"), QDialogButtonBox.ButtonRole.ResetRole
                )
                layout.addWidget(buttons)

                def clear_value():
                    edit.clear()
                    error.clear()

                def save_value():
                    raw = edit.keySequence().toString(
                        QKeySequence.SequenceFormat.PortableText
                    )
                    portable = sidebar_shortcuts.normalise_sequence(raw)
                    if raw and not sidebar_shortcuts.is_safe_sequence(raw):
                        error.setText(_("Use Ctrl, Alt, Command or a function key."))
                        return
                    for other_key, other_value in self._shortcut_values.items():
                        if other_key != feature_key and portable and other_value == portable:
                            other = _(sidebar_shortcuts.FEATURE_LABELS.get(other_key, "Sidebar"))
                            error.setText(
                                _("This shortcut is already assigned to {feature}.").format(
                                    feature=other
                                )
                            )
                            return
                    conflict = sidebar_shortcuts.find_existing_conflict(portable, mw)
                    if portable and conflict:
                        error.setText(
                            _("This shortcut is already used by Anki: {action}.").format(
                                action=conflict
                            )
                        )
                        return

                    if portable:
                        self._shortcut_values[feature_key] = portable
                    else:
                        self._shortcut_values.pop(feature_key, None)
                    data = {
                        "key": feature_key,
                        "value": portable,
                        "display": sidebar_shortcuts.display_sequence(portable),
                    }
                    self._page.runJavaScript(
                        "window.setSidebarShortcut && setSidebarShortcut(%s);"
                        % json.dumps(data)
                    )
                    dlg.accept()

                clear_button.clicked.connect(clear_value)
                buttons.accepted.connect(save_value)
                buttons.rejected.connect(dlg.reject)
                dlg.exec()
            except Exception as e:
                print(f"WebSettings: shortcut editor error: {e}")

        # -- payload helpers -------------------------------------------------
        def _is_night(self) -> bool:
            try:
                return bool(mw and hasattr(mw, "pm") and mw.pm.night_mode())
            except Exception:
                return False

        def _accent_for(self, key: str):
            if key == "custom" and self._custom_theme_colors:
                c = self._custom_theme_colors
                return c.get("blue", "#0071D3"), c.get("blue_pressed", c.get("blue_hover", "#004990"))
            return _PRESET_ACCENTS.get(key, _PRESET_ACCENTS["ocean"])

        def _logo_uri(self, filename: str, accent: Optional[str] = None) -> str:
            try:
                path = os.path.join(constants.icons_folder, filename)
                if not os.path.exists(path):
                    path = os.path.join(constants.icons_folder, "logo.svg")
                if accent:
                    from .logo_utils import recoloured_brand_svg_bytes
                    raw = recoloured_brand_svg_bytes(path, accent)
                else:
                    with open(path, "rb") as fh:
                        raw = fh.read()
                return "data:image/svg+xml;base64," + base64.b64encode(raw).decode("ascii")
            except Exception:
                return ""

        def _logos(self) -> Dict[str, str]:
            out = {k: self._logo_uri(f) for k, f in _THEME_LOGOS.items()}
            accent, _pressed = self._accent_for("custom")
            out["custom"] = self._logo_uri("logo.svg", accent)
            return out

        def _background_themes(self):
            items = []
            try:
                theme_path = os.path.join(getattr(constants, "addon_path", "."), "theme", "user_files")
                files = sorted(f for f in os.listdir(theme_path) if f.endswith(".css")) if os.path.exists(theme_path) else []
            except Exception:
                files = []
            if not files:
                files = ["medical_theme.css"]
            for f in files:
                if f == "none.css":
                    continue
                if f == "custom_solid.css":
                    continue  # represented by the dedicated "Custom Color…" entry
                if f.startswith("solid_"):
                    continue  # solid presets retired — use the free colour picker
                if f == "medical_theme.css":
                    label = _("Default")
                else:
                    label = f.replace(".css", "").replace("_", " ").title()
                items.append({"value": f, "label": label, "group": "gradient"})
            items.sort(key=lambda i: i["label"])
            return [{"value":"none.css", "label":_("None"), "group":"none"}, {"value":"custom_solid.css", "label":_("Pick Solid Color"), "group":"solid"}] + items

        def _build_payload(self) -> Dict[str, Any]:
            cfg = self.current_config
            from .deck_overview_options import payload as deck_payload
            from .dashboard_appearance import surface_effects_css
            from .mygo_stage import is_zh_lang
            try:
                from . import on_this_day as _otd
                detected_obs = _otd.detect_obsidian_diary_dir()
                ai_has_key = _otd.get_ai_secret_status()
            except Exception:
                detected_obs = ""
                ai_has_key = False
            try:
                from . import flomo_mcp as _flomo_mcp
                flomo_has_token = _flomo_mcp.has_flomo_token()
            except Exception:
                flomo_has_token = False
            active = cfg.get("active_color_theme", "ocean")
            accent, accent_press = self._accent_for(active)
            conf = {
                "language": cfg.get("language", "auto"),
                "fact_theme": cfg.get("fact_theme", "Medical"),
                "daily_widget_content": cfg.get("daily_widget_content", "facts"),
                "stats_time_range": int(cfg.get("stats_time_range", 7) or 7),
                "sidebar_visibility_mode": cfg.get("sidebar_visibility_mode", "always_show"),
                "active_theme": cfg.get("active_theme", "medical_theme.css"),
                "active_color_theme": active,
                "custom_bg_light": cfg.get("custom_bg_light", "#f5f5f7"),
                "custom_bg_dark": cfg.get("custom_bg_dark", "#1f1f21"),
                "dashboard_surface_controls_expanded": cfg.get("dashboard_surface_controls_expanded"),
                "dashboard_surface_opacity": cfg.get("dashboard_surface_opacity", 100),
                "dashboard_glass_enabled": cfg.get("dashboard_glass_enabled", False) is True,
                "dashboard_glass_strength": cfg.get("dashboard_glass_strength", 6),
                "dashboard_widget_shadow": cfg.get("dashboard_widget_shadow", 0),
                "surface_effects_css": surface_effects_css(),
                "custom_background_enabled": bool(cfg.get("custom_background_enabled", False)),
                "custom_background_review_enabled": bool(cfg.get("custom_background_review_enabled", False)),
                "custom_background_review_intensity": cfg.get("custom_background_review_intensity", 20),
                "custom_background_review_blur": cfg.get("custom_background_review_blur", 8),
                "custom_background_blur": int(cfg.get("custom_background_blur", 0) or 0),
                "custom_background_overlay": int(cfg.get("custom_background_overlay", 0) or 0),
                "custom_background_position": (
                    cfg.get("custom_background_position")
                    if cfg.get("custom_background_position") in ("top", "center", "bottom")
                    else "center"
                ),
                "custom_background_studied_text": (
                    "light" if cfg.get("custom_background_studied_text") == "light"
                    else "dark"
                ),
                "deck_counter_colors_enabled": bool(cfg.get("deck_counter_colors_enabled", False)),
                "sidebar_shortcuts": dict(self._shortcut_values),
                "mygo_stage_mood": cfg.get("mygo_stage_mood", "partita"),
                "mygo_fireworks_sound": (
                    ("voice_zh" if is_zh_lang(cfg) else "voice_en")
                    if cfg.get("mygo_fireworks_sound") in ("piano", "woodblock")
                    else (
                        cfg.get("mygo_fireworks_sound")
                        if cfg.get("mygo_fireworks_sound") in ("voice_zh", "voice_en", "chime", "firework", "mute")
                        else "chime"
                    )
                ),
                "mygo_fireworks_mode": cfg.get("mygo_fireworks_mode", "smart"),
                "mygo_fireworks_volume": int(cfg.get("mygo_fireworks_volume", 70) or 70),
                "ribbon_right_mode": cfg.get("ribbon_right_mode", "on_this_day"),
                "otd_note_source": (
                    "flomo" if cfg.get("otd_note_source") == "flomo" else "obsidian"
                ),
                "otd_obsidian_dir": cfg.get("otd_obsidian_dir", ""),
                "otd_extra_notes_dir": cfg.get("otd_extra_notes_dir", ""),
                "otd_ai_api_url": cfg.get("otd_ai_api_url", "https://api.openai.com/v1/chat/completions"),
                "otd_ai_model": cfg.get("otd_ai_model", "gpt-4o-mini"),
                "otd_detected_obsidian_dir": detected_obs,
                "otd_ai_has_key": ai_has_key,
                "otd_flomo_mcp_has_token": flomo_has_token,
            }
            for key, fallback in _COUNTER_COLOR_DEFAULTS.items():
                conf[key] = _safe_counter_color(cfg.get(key), fallback)
            for k in _TOGGLE_KEYS:
                default = k not in ("minimal_dashboard_enabled", "gamification_popup_level", "otd_ai_enabled")
                conf[k] = bool(cfg.get(k, default))
            trans = dict(_web_translations("settings"))
            if is_zh_lang(cfg):
                trans.update({
                    "Atmosphere": "氛围与烟花",
                    "Atmosphere & Fireworks": "氛围、律动与烟花",
                    "Visual fog, system-audio bass pulse, Day & Night review sanctuaries, and celebratory fireworks.": "控制主页背景烟雾、低音音频律动、昼夜复习护眼书桌以及答对烟花鼓励。",
                    "Visual Stage & Bass Rhythm": "光影氛围与低音律动",
                    "Atmosphere Stage": "光影氛围",
                    "Ambient fog, rising sparks, Day paper / Night sky review desk, and glass surfaces.": "启用主页与复习界面背景烟雾、星火与昼夜护眼书桌。",
                    "Stage Mood": "舞台意境预设",
                    "Partita (Warm Ink)": "帕蒂塔 · 暖墨",
                    "Forest (Celadon Mist)": "青林雾 · 翠岚",
                    "Cassette (Night Lamp)": "夜灯带 · 琥珀",
                    "Still (Quiet Paper)": "极简纸 · 留白",
                    "Volumetric Fog": "背景流动烟雾",
                    "Soft drifting shader haze behind decks and reviewer.": "在牌组主页和复习背面呈现温和流动的烟雾氛围。",
                    "Rising Sparks": "微光浮尘",
                    "Fine drifting embers rising gently through the stage.": "细腻的金色微尘在空气中缓缓上浮。",
                    "Bass-Reactive Rhythm": "低音音频律动",
                    "Sync fog breathing, embers, and review aura to macOS computer audio bass.": "随电脑正在播放音乐的低音节奏同步起伏呼吸（支持所有音乐软件）。",
                    "Trailing Smoke & Progress Glow": "流光拖尾与进度光晕",
                    "Liquid Glass Cards": "光学液态玻璃卡片",
                    "Translucent frost panels that keep card text crisp.": "半透明磨砂卡片容器，兼顾美感与清晰度。",
                    "macOS Audio Capture Permission": "macOS 音频捕获权限",
                    "If the bass visualizer stays idle while music plays, grant Screen & System Audio Recording access.": "若播放音乐时低音律动无反应，请点击右侧打开系统音频录制权限设置。",
                    "Open Audio Settings": "打开权限设置",
                    "Reviewer Fireworks & Praise": "复习烟花与暖心鼓励",
                    "Celebratory Fireworks": "开启复习烟花与声音反馈",
                    "Launch fireworks and warm encouragement banners when answering cards.": "在复习卡片作答时燃放轻盈烟花，并搭配渐隐鼓励或语音反馈。",
                    "Show Praise Text": "显示渐隐鼓励文字",
                    "Show brief fade-in encouragement text while answering. Turn off for audio-only praise.": "关闭后仅保留语音/音效鼓励，不显示任何文字，复习零干扰。",
                    "Firework Sound Pack": "夸夸语音与音效选择",
                    "Chinese Hype Voice": "中文夸夸语音（你太棒了！）",
                    "English Hype Voice": "英文夸夸语音（You're amazing!）",
                    "Wind Chime": "风铃 · Chime",
                    "Firework Burst": "烟花 · Burst",
                    "Mute": "静音 · Mute",
                    "Trigger Mode": "触发时机",
                    "Good & Easy only": "仅「良好 / 简单」放烟花",
                    "Every card answered": "每次作答都放烟花",
                    "Sound Volume": "语音 / 提示音量",
                    "Atmospheric tone for fog tint and lighting.": "控制舞台烟雾色调与光影意境。",
                    "Spoken CN/EN encouragement voices or Web Audio chimes when answering cards.": "支持中文/英文热情口语夸夸语音，或轻柔风铃/烟花音效。",
                    "Choose when full fireworks launch in Reviewer.": "选择复习界面在什么情况下燃放完整烟花。",
                    "Volume of synthesized firework and chime audio.": "调节烟花与提示音的合成音量。",
                    "Soft luminous bloom along progress and XP gauges.": "在经验条与进度条边缘呈现柔和的流光拖尾。",
                    "Atmospheric workspace & lifelong study environment.": "沉浸式学习工坊与终身学习专注空间。",
                    "Enhanced Deck Columns": "增强牌组列",
                    "Show New (+Unseen), Learning, Due, Suspended, Mature/Young, and Preset columns on the main deck list. Click any column header to customize.": "在主界面牌组列表显示新卡(+未看)、学习中、到期、已暂停、熟卡/巩固与预设组等扩展列，点击列标题即可隐藏或增删列。",
                    "Review Power Tools": "复习效率套件（可点标签 · 标色 · 打标 · 原地编辑）",
                    "Integrated Clickable Tags, Quick Colour Changing, Quick Tagging (q/w/Shift), and right-click Edit Field During Review.": "集成可点击标签、编辑器快捷键改色（Alt+...）、复习快捷打标（q/w/Shift+...）与右键原地改字段。",
                    "On This Day (Time Capsule)": "那年今日 · 跨软件时光胶囊",
                    "Scholar Ribbon Right Slot": "顶部右侧栏位模式",
                    "Show On This Day diary & Anki history, or switch back to Daily Challenge.": "默认展示「那年今日」（融合 Anki 往年战绩与日记），也可随时切回「每日目标」。",
                    "On This Day (Anki × Diary × ChatGPT)": "那年今日（Anki × 日记 × ChatGPT）",
                    "Daily Challenge": "每日目标（Daily Challenge）",
                    "Diary & Notes Source": "日记与笔记来源（自动过滤账单）",
                    "Choose whether the right-edge On This Day window displays Obsidian diaries or Flomo notes alongside Anki stats. They will not appear together.": "选择右侧窗口展示 Obsidian 日记或 Flomo 笔记（两者互斥不混排，均自动过滤账单并与 Anki 战绩分离）。",
                    "Obsidian Diary Only": "仅显示 Obsidian 日记",
                    "Flomo Notes Only": "仅显示 Flomo 笔记",
                    "Flomo MCP Token (Optional, Direct Cloud Sync)": "Flomo 官方 MCP 个人 Token（按日期同步云端）",
                    "Paste your personal token from Flomo Settings > MCP / API (PRO/MAX) to fetch exact On This Day memos directly. Stored locally with 0600 permissions.": "在 Flomo 网页版「设置 → MCP / API → Token 连接」复制个人 Token（需 PRO/MAX），即可直接按日期拉取那年今日笔记；仅保存在本机私密目录。",
                    "Clear Token": "清除 Token",
                    "Obsidian Diary Folder": "Obsidian 日记目录",
                    "Leave blank to use auto-detected folder. Reads YYYY-MM-DD.md & appends today's log.": "留空则自动识别本机 Obsidian 日记目录；支持读取往年今日与追加今日战绩。",
                    "Extra Notes / Flomo Folder": "附加笔记 / Flomo 导出目录（通常留空）",
                    "Usually leave blank — Flomo entries already migrated into Obsidian are auto-detected. Only needed for standalone Flomo HTML exports or extra journal folders.": "通常留空即可：若 Obsidian 日记里已迁入 Flomo 记录会自动读取；仅在有额外的独立 Flomo 导出包或其它日记目录时填写。",
                    "ChatGPT API Auto-Digest (Optional)": "启用 ChatGPT API 自动提炼摘要（可选）",
                    "Synthesize a 1-sentence cross-year reflection on your dashboard ribbon. Stored securely in profile data.": "自动对比多年同日记录并提炼一句话展示在首页；API 密钥仅保存在本地个人配置目录中。",
                    "API Endpoint URL": "API 接口地址",
                    "OpenAI-compatible /v1/chat/completions URL.": "兼容 OpenAI Chat Completions 格式的接口地址。",
                    "Model": "模型名称",
                    "API Key": "API 密钥",
                    "Clear Key": "清除密钥",
                    "Auto-detected": "已自动识别",
                })
            return {
                "deckOverview": deck_payload(cfg, _),
                "initialPage": getattr(self, "_initial_page", None),
                "initialSection": getattr(self, "_initial_section", None),
                "displayName": getattr(constants, "ADDON_DISPLAY_NAME", "Study Atelier"),
                "version": getattr(constants, "ADDON_VERSION", ""),
                "developerLabels": {
                    "opening": _("Opening developer console..."),
                    "open": _("Open developer console"),
                },
                "isDark": self._is_night(),
                "isMac": sys.platform == "darwin",
                "translations": trans,
                "accent": accent,
                "accentPress": accent_press,
                "logos": self._logos(),
                "backgroundThemes": self._background_themes(),
                "shortcutDisplays": {
                    key: sidebar_shortcuts.display_sequence(value)
                    for key, value in self._shortcut_values.items()
                } if sidebar_shortcuts else dict(self._shortcut_values),
                "customBackground": self._custom_background_payload(),
                "config": conf,
            }

        @staticmethod
        def _example_preview_uri(path: str) -> str:
            """Return one bounded cached JPEG preview, never the full wallpaper."""
            try:
                stat = os.stat(path)
                cache_key = (path, stat.st_mtime_ns, stat.st_size)
                cached = _EXAMPLE_PREVIEW_CACHE.get(cache_key)
                if cached:
                    return cached
                reader = QImageReader(path)
                reader.setAutoTransform(True)
                source = reader.size()
                if source.width() < 1 or source.height() < 1:
                    return ""
                scale = min(1.0, 720 / source.width(), 405 / source.height())
                if scale < 1.0:
                    reader.setScaledSize(QSize(
                        max(1, round(source.width() * scale)),
                        max(1, round(source.height() * scale)),
                    ))
                image = reader.read()
                if image.isNull():
                    return ""
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                if not image.save(buffer, "JPEG", 76):
                    return ""
                uri = "data:image/jpeg;base64," + base64.b64encode(bytes(buffer.data())).decode("ascii")
                _EXAMPLE_PREVIEW_CACHE[cache_key] = uri
                if len(_EXAMPLE_PREVIEW_CACHE) > 6:
                    _EXAMPLE_PREVIEW_CACHE.pop(next(iter(_EXAMPLE_PREVIEW_CACHE)))
                return uri
            except Exception:
                return ""

        def _custom_background_payload(self) -> Dict[str, Any]:
            try:
                from . import custom_background
                return {
                    "hasImage": custom_background.has_image(),
                    "preview": custom_background.preview_data_uri(),
                    "qualityWarning": custom_background.would_upscale_strongly(),
                    "maxFileMB": custom_background.MAX_FILE_BYTES // (1024 * 1024),
                    "maxMegapixels": custom_background.MAX_PIXELS // 1_000_000,
                    "examples": [
                        {
                            "key": key,
                            "title": _(title),
                            "description": _(description),
                            "available": os.path.isfile(self._example_wallpaper_path(key)),
                            "preview": self._example_preview_uri(self._example_wallpaper_path(key))
                            if os.path.isfile(self._example_wallpaper_path(key)) else "",
                        }
                        for key, _filename, title, description in EXAMPLE_WALLPAPERS
                    ],
                }
            except Exception:
                return {
                    "hasImage": False, "preview": "", "qualityWarning": False,
                    "maxFileMB": 20, "maxMegapixels": 40, "examples": [],
                }

else:  # pragma: no cover - WebEngine unavailable

    class WebSettingsDialog:  # type: ignore
        def __init__(self, current_config=None, parent=None):
            self._available = False

        def is_available(self) -> bool:
            return False

        def exec(self) -> int:
            return 0

        def get_new_settings(self) -> Dict:
            return {}
