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
    from .mygo_stage import is_zh_lang
except Exception:
    def is_zh_lang(_settings=None):  # type: ignore
        return False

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
    "dashboard_wide_deck_list",
    "gamification_widgets_enabled", "study_plan_widget_enabled",
    "daily_fact_widget_enabled", "deadline_bar_enabled",
    "deck_overview_enabled", "mindmap_enabled",
    "gamification_sidebar_enabled", "music_player_enabled", "pomodoro_enabled",
    "website_viewer_enabled", "notebook_enabled",
    "mygo_stage_enabled", "mygo_fog_enabled", "mygo_sparks_enabled",
    "mygo_smoke_enabled", "mygo_glass_enabled", "mygo_bass_enabled",
    "mygo_fireworks_enabled", "mygo_fireworks_text_enabled", "enhanced_deck_tree_enabled",
    "review_power_tools_enabled", "otd_enabled", "native_heatmap_enabled", "heatmap_show_future",
    "export_pdf", "export_include_tags", "export_apply_active_recall", "export_individual_notes",
    "otd_ai_enabled", "mind_personal_context_enabled",
    "mind_radar_auto_prefetch", "mind_x_bookmarks_enabled",
    "gami_ma_enabled", "gami_reviewer_hud_enabled", "gami_quality_multiplier_enabled", "gami_anti_gaming_enabled",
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
                elif action == "configureStudyPlan":
                    QTimer.singleShot(0, self._open_study_plan)
                elif action == "importSampleTemplate":
                    QTimer.singleShot(0, self._import_sample_template)
                elif action == "exportNotes":
                    QTimer.singleShot(0, lambda m=payload: self._run_export_notes(m))
                elif action == "xLogin":
                    QTimer.singleShot(0, self._open_x_login)
                elif action == "xLogout":
                    self._logout_x()
                elif action == "openUrl":
                    if payload:
                        QDesktopServices.openUrl(QUrl(payload))
            except Exception as e:
                print(f"WebSettings: error handling '{action}': {e}")

        def _open_study_plan(self):
            try:
                from . import show_configuration_dialog
                show_configuration_dialog()
            except Exception as e:
                print(f"WebSettings: open study plan error: {e}")

        def _run_export_notes(self, mode: str):
            try:
                from . import _run_export_mode
                _run_export_mode(mode or "deck")
            except Exception as e:
                print(f"WebSettings: export notes error: {e}")

        def _import_sample_template(self):
            try:
                from aqt.utils import showInfo
                from . import sample_template
                if not mw or not getattr(mw, "col", None):
                    showInfo("No Anki collection is currently open.")
                    return
                res = sample_template.import_sample_template(mw.col)
                if getattr(mw, "state", "") == "deckBrowser":
                    mw.deckBrowser.refresh()
                zh = is_zh_lang(self._settings)
                if res.get("created_model") and res.get("created_card"):
                    msg = (
                        f"已导入配套模板「{res['note_type']}」，并在牌组「{res['deck']}」中生成 1 张示例卡。"
                        if zh
                        else f"Imported template '{res['note_type']}' and added 1 sample card in deck '{res['deck']}'."
                    )
                elif res.get("created_card"):
                    msg = (
                        f"模板「{res['note_type']}」已刷新，并在牌组「{res['deck']}」中补上 1 张示例卡。"
                        if zh
                        else f"Refreshed template '{res['note_type']}' and added 1 sample card in deck '{res['deck']}'."
                    )
                else:
                    msg = (
                        f"模板「{res['note_type']}」已刷新为最新样式（示例卡已存在，未重复创建）。"
                        if zh
                        else f"Refreshed template '{res['note_type']}' to the latest style (sample card already exists)."
                    )
                showInfo(msg)
            except Exception as e:
                print(f"WebSettings: import sample template error: {e}")

        def _push_x_auth_status(self):
            try:
                from . import radar_sources
                st = radar_sources.get_x_auth_status()
            except Exception:
                st = {"connected": False, "screen_name": "", "circuit_open": False, "circuit_remaining_secs": 0, "circuit_reason": ""}
            try:
                self._page.runJavaScript(
                    "window.updateXAuthStatus && updateXAuthStatus(%s);" % json.dumps(st)
                )
            except Exception as e:
                print(f"WebSettings: push X status failed: {e}")

        def _open_x_login(self):
            if getattr(self, "_x_login_opening", False):
                return
            self._x_login_opening = True
            zh = is_zh_lang(self.current_config)
            try:
                from . import radar_sources
                res = radar_sources.open_x_login_dialog(
                    parent=self,
                    zh=zh,
                    on_done=lambda _ok, _st: self._push_x_auth_status(),
                )
                if res is None:
                    try:
                        from aqt.utils import showWarning
                        showWarning(
                            "无法打开内置 X 登录窗口（当前环境缺少 QtWebEngine 组件）。"
                            if zh
                            else "Unable to open the built-in X login browser (QtWebEngine unavailable).",
                            parent=self,
                        )
                    except Exception:
                        pass
            except Exception as e:
                print(f"WebSettings: X login failed: {e}")
                try:
                    from aqt.utils import showWarning
                    showWarning(
                        f"打开内置 X 登录窗口失败：{e}" if zh else f"Could not open X login window: {e}",
                        parent=self,
                    )
                except Exception:
                    pass
            finally:
                self._x_login_opening = False
                self._push_x_auth_status()

        def _logout_x(self):
            try:
                from . import radar_sources
                radar_sources.clear_x_auth()
            except Exception as e:
                print(f"WebSettings: X logout failed: {e}")
            self._push_x_auth_status()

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
            self._result["minimal_dashboard_enabled"] = False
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
                xai_has_key = _otd.get_xai_secret_status()
            except Exception:
                detected_obs = ""
                ai_has_key = False
                xai_has_key = False
            try:
                from . import flomo_mcp as _flomo_mcp
                flomo_has_token = _flomo_mcp.has_flomo_token()
            except Exception:
                flomo_has_token = False
            try:
                from . import ai_mind_studio
                ai_provider = ai_mind_studio.infer_provider_id(cfg)
                llm_providers = ai_mind_studio.get_provider_presets_for_ui(is_zh_lang(cfg))
                mind_topic = ai_mind_studio.normalize_topic(cfg.get("fact_theme", "Random"))
            except Exception:
                ai_provider = cfg.get("otd_ai_provider", "openai") or "openai"
                llm_providers = []
                mind_topic = cfg.get("fact_theme", "Random") or "Random"
            active = cfg.get("active_color_theme", "ocean")
            accent, accent_press = self._accent_for(active)
            conf = {
                "language": cfg.get("language", "auto"),
                "fact_theme": mind_topic,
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
                "heatmap_default_view": cfg.get("heatmap_default_view", "rolling") or "rolling",
                "heatmap_color_mode": cfg.get("heatmap_color_mode", "atmosphere") or "atmosphere",
                "otd_note_source": (
                    "flomo" if cfg.get("otd_note_source") == "flomo" else "obsidian"
                ),
                "otd_obsidian_dir": cfg.get("otd_obsidian_dir", ""),
                "otd_extra_notes_dir": cfg.get("otd_extra_notes_dir", ""),
                "otd_ai_provider": ai_provider,
                "otd_ai_api_url": cfg.get("otd_ai_api_url", "https://api.openai.com/v1/chat/completions"),
                "otd_ai_model": cfg.get("otd_ai_model", "gpt-6-luna"),
                "otd_detected_obsidian_dir": detected_obs,
                "otd_ai_has_key": ai_has_key,
                "otd_flomo_mcp_has_token": flomo_has_token,
                "mind_radar_mode": cfg.get("mind_radar_mode", "auto") or "auto",
                "mind_watch_handles": cfg.get("mind_watch_handles", "@karpathy, @paulg, @naval, @sama"),
                "mind_watch_rss": cfg.get("mind_watch_rss", ""),
                "mind_rsshub_base_url": cfg.get("mind_rsshub_base_url", ""),
                "mind_x_auth": (
                    __import__(f"{__package__}.radar_sources", fromlist=["get_x_auth_status"]).get_x_auth_status()
                    if __package__
                    else {"connected": False, "screen_name": "", "circuit_open": False}
                ),
                "mind_radar_days": int(cfg.get("mind_radar_days", 7) or 7),
                "mind_radar_cleanup_days": int(cfg.get("mind_radar_cleanup_days", 7) or 7),
                "mind_grok_model": cfg.get("mind_grok_model", "grok-4.3") or "grok-4.3",
                "mind_grok_has_key": xai_has_key,
                "gami_daily_xp_goal": int(cfg.get("gami_daily_xp_goal", 30) or 30),
                "gami_weekly_days_goal": int(cfg.get("gami_weekly_days_goal", 6) or 6),
                "gami_min_think_ms": int(cfg.get("gami_min_think_ms", 1200) or 1200),
                "gami_streak_min_reviews": (
                    int((getattr(mw, "gamification_manager", None).data.get("streak_rules") or {}).get("reviews") or cfg.get("gami_streak_min_reviews", 1))
                    if mw and getattr(mw, "gamification_manager", None)
                    else int(cfg.get("gami_streak_min_reviews", 1) or 1)
                ),
            }
            for key, fallback in _COUNTER_COLOR_DEFAULTS.items():
                conf[key] = _safe_counter_color(cfg.get(key), fallback)
            for k in _TOGGLE_KEYS:
                default = k not in ("gamification_popup_level", "otd_ai_enabled", "export_apply_active_recall", "export_individual_notes")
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
                    "Quick Actions": "快捷操作",
                    "Export Notes (HTML / PDF)": "导出笔记（HTML / PDF）",
                    "Export notes directly by Deck, Tag, Date, or Schedule (or use Tools → Export Notes).": "直接按牌组、标签、日期或排期导出书籍式 HTML 与 PDF（也可从 Tools → Export Notes 触发）。",
                    "By Deck": "按牌组",
                    "By Tag": "按标签",
                    "By Date": "按日期",
                    "By Schedules": "按排期",
                    "Also Export PDF": "导出时同时生成 PDF",
                    "Generate a printable PDF alongside HTML using Chrome or Edge.": "导出 HTML 后自动调用本机 Chrome / Edge 生成带目录的 PDF。",
                    "Include Card Tags in Export": "导出笔记包含卡片标签",
                    "Show tag breadcrumbs at the top of each exported note card.": "在每张导出卡片顶部显示所属层级标签。",
                    "Active Recall Underline Mask": "启用下划线挖空（主动回忆遮罩）",
                    "Hide underlined text in exported HTML until hovered.": "导出 HTML 时默认隐藏下划线内容，鼠标悬停时显示。",
                    "Export Individual Note Files": "同时导出单条笔记 HTML",
                    "Also save one standalone HTML file per note in individual_notes/.": "在 individual_notes/ 子目录中为每条笔记单独生成一份 HTML。",
                    "Native Review Heatmap": "原生学习热力图（自适应氛围主题）",
                    "Show an atmosphere-adaptive review activity heatmap beneath the deck list.": "在牌组列表下方显示自适应当前光影与主题配色的学习热力图。",
                    "Review Heatmap": "学习热力图",
                    "Default Heatmap Range": "默认展示范围",
                    "Start in Rolling 12 Months or Current Calendar Year (Jan–Dec).": "选择默认显示「近一年滚动视图」或「当前自然年（1–12月）」。",
                    "Rolling 12 Months": "近一年滚动视图",
                    "Current Year (Jan–Dec)": "当前自然年（1–12月）",
                    "Show Future Due Days": "显示未来待复习日",
                    "Display upcoming scheduled review days after today as subtle dashed cells.": "在今天之后以虚线方格预览未来已排期的待复习天数。",
                    "Heatmap Color Palette": "热力图配色方案",
                    "Automatically follow your active Atmosphere mood or pick a fixed color palette.": "默认自动匹配当前舞台氛围配色，也可固定为橄榄绿、钴蓝或暖琥珀。",
                    "Auto (Match Atmosphere)": "自动匹配氛围主题",
                    "Olive Green": "橄榄绿",
                    "Cobalt Blue": "钴蓝色",
                    "Warm Amber": "暖琥珀",
                    "Study Plan": "学习计划",
                    "Configure your study plan goals, deadlines and AI schedule.": "配置学习计划目标、截止日期与 AI 排期。",
                    "Configure Study Plan...": "配置学习计划...",
                    "Flow Ruler Card Template & Demo": "流光刻尺配套模板与示例卡",
                    "Import the standalone Study Atelier note template (Flow Ruler timer, misty ref fold, dewdrop tag reveal) plus 1 sample card into a demo deck. Never alters existing note types.": "导入独立的 Study Atelier 笔记模板（含流光刻尺、长引用雾化折叠、水珠标签），并在示例牌组生成 1 张演示卡。不会改动你现有的任何模板。",
                    "Import Template & Sample": "导入模板与示例卡",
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
                    "Interface language. “Auto” follows your Anki language.": "界面语言；选择「自动」将跟随 Anki 系统语言。",
                    "Shadow intensity for widgets and the deck list. Set to 0 to turn off.": "主页组件与牌组列表的阴影强度；设为 0 可关闭阴影。",
                    "Enable Custom Background": "启用自定义背景图",
                    "Show one optimized image across the dashboard and toolbars.": "在主页与工具栏统一显示一张优化后的背景图片。",
                    "Applied once and cached for smooth performance.": "仅处理一次并本地缓存，保证流畅性能。",
                    "Dark Overlay": "暗色遮罩",
                    "Darkens the image to improve readability.": "压暗背景图片以提升前景文字清晰度。",
                    "Image Position": "图片对齐位置",
                    "Choose which part of the image stays visible when it is cropped.": "裁切适配窗口时优先保留图片的哪个区域。",
                    "Bottom": "底部",
                    "Studied Text": "今日已学文字配色",
                    "Choose a light or dark colour for the studied-today summary.": "为「今日已学」汇总文案选择浅色或深色字体。",
                    "Enable Custom Counter Colors": "启用自定义计数配色",
                    "Customize the New, Learn and Due numbers in the main Deck Browser.": "自定义主页牌组列表中的「新卡 / 学习中 / 待复习」数字颜色。",
                    "Enhanced Deck Columns": "增强牌组列",
                    "Show New (+Unseen), Learning, Due, Suspended, Mature/Young, and Preset columns on the main deck list. Click any column header to customize.": "在主界面牌组列表显示新卡(+未看)、学习中、到期、已暂停、熟卡/巩固与预设组等扩展列，点击列标题即可隐藏或增删列。",
                    "Review Power Tools": "复习效率套件（可点标签 · 标色 · 打标 · 原地编辑）",
                    "Integrated Clickable Tags, Quick Colour Changing, Quick Tagging (q/w/Shift), and right-click Edit Field During Review.": "集成可点击标签、编辑器快捷键改色（Alt+...）、复习快捷打标（q/w/Shift+...）与右键原地改字段。",
                    "On This Day (Time Capsule)": "那年今日 · 跨软件时光胶囊",
                    "Enable On This Day (Time Capsule)": "显示「那年今日 · 跨软件时光胶囊」",
                    "Show or hide the On This Day review history & diary band on the Anki home screen.": "在 Anki 首页开启或完全隐藏「那年今日」往年战绩与日记回顾区块。",
                    "Language, statistics range, sidebar visibility and quick actions.": "语言、统计范围、侧边栏显示与快捷操作。",
                    "Scholar Ribbon Right Slot": "顶部右侧栏位模式",
                    "Show On This Day diary & Anki history, or switch back to Daily Challenge.": "默认展示「那年今日」（融合 Anki 往年战绩与日记），也可随时切回「每日目标」。",
                    "On This Day (Anki × Diary × ChatGPT)": "那年今日（Anki × 日记 × AI）",
                    "On This Day (Anki × Diary × AI)": "那年今日（Anki × 日记 × AI）",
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
                    "AI Model Integration (On This Day & Mind Studio)": "大模型联动（那年今日摘要 · 思维工坊）",
                    "Connect any mainstream LLM API or local Ollama to synthesize On This Day reflections and generate AI-era Mind Cards. API keys stay locally in profile data.": "接入主流大模型 API 或本地 Ollama，为「那年今日」提炼洞察并生成 AI 时代思维卡片；密钥仅保存在本机私密配置目录。",
                    "AI Provider": "大模型平台",
                    "Choose a preset to auto-fill Endpoint & Model, or select Custom.": "选择预设自动填充接口与默认模型；也可选自定义 OpenAI 兼容接口。",
                    "API Endpoint URL": "API 接口地址",
                    "Endpoint URL for chat completions (Anthropic /v1/messages or OpenAI-compatible).": "支持 Anthropic 原生 /v1/messages 与各类 OpenAI 兼容 /chat/completions 接口。",
                    "Model": "模型名称",
                    "Pick a preset suggestion or type any model ID supported by your provider.": "可直接选用建议模型或手动输入该平台支持的任意模型 ID。",
                    "API Key": "API 密钥",
                    "Optional for local Ollama; stored locally with 0600 permissions.": "本地 Ollama 无需密钥；云端 API 密钥将以 0600 权限仅保存在本地。",
                    "No API key required for local Ollama": "本地 Ollama 无需填写 API Key",
                    "Clear Key": "清除密钥",
                    "Auto-detected": "已自动识别",
                    "Mind Studio or Tasks Widget": "思维工坊或任务小组件",
                    "Show AI-era Mind Studio cards or open tasks on your Anki home screen.": "在 Anki 首页展示 AI 时代思维工坊卡片或今日待办任务。",
                    "Show Mind Studio cards (quotes, fallacies, critical thinking) or open tasks.": "选择展示思维工坊卡片（名言、逻辑谬误、批判性思维等）或待办清单。",
                    "AI-Era Mind Cards": "AI 时代思维卡片",
                    "Mind Studio Topic": "思维训练主题",
                    "Focus area for daily curated & AI-generated thinking cards on your home screen.": "选择首页思维工坊卡片的知识训练维度（支持大模型动态出题或离线精选）。",
                    "Age of AI": "别急着AI",
                    "AI-Era Mix (All Topics)": "别急着AI",
                    "Thinker Radar (X / RSS)": "关注雷达 · X / RSS 精选",
                    "Timeless Quotes": "名人名句 · 思想之锚",
                    "Logical Fallacies": "逻辑谬误 · 辨谬训练",
                    "Critical Thinking Drills": "批判性思维 · 追问练习",
                    "Mental Models & First Principles": "思维模型 · 第一性原理",
                    "AI-Age Agency & Inquiry": "AI 时代主动性与驾驭力",
                    "Cognitive Biases & Decisions": "认知偏差与决策校准",
                    "Personalize with Notes & Diary": "联动个人日记、笔记与牌组主题",
                    "Tailor AI Mind Cards & Thinker Radar using recent Flomo diaries & memos (auto-synced via MCP), Obsidian diaries, habits, and active Anki decks (bills filtered out).": "优先结合你近期 14 天的 Flomo 日记与闪念（MCP 自动同步并过滤账单）、Obsidian 日记、日常聚焦和正在学习的 Anki 牌组，使每张卡片贴合你当下的真问题。",
                    "Thinker Radar Source": "关注雷达数据引擎（X / RSS）",
                    "Free Gemini Search or RSS+LLM by default; optional Grok x_search window below.": "默认优先用免费方案（RSS+大模型 或 Gemini 联网搜索），也可下方开启 xAI Grok 原生 x_search。",
                    "Auto (RSS + Gemini Web Search)": "自动（Gemini 联网 + RSS 轮换互补）",
                    "Auto (X Direct / Smart RSS / Gemini)": "自动（X 直连 / 智能 RSS / Gemini 轮换）",
                    "Built-in X Login + Active LLM Filter (Exact Links)": "内置 X 登录直抓 + 当前大模型筛选（精准直链）",
                    "Smart RSS / Bluesky / RSSHub + Active LLM Filter": "智能 RSS / Bluesky / RSSHub + 当前大模型筛选",
                    "Gemini Web Search (Free Grounding)": "Gemini 联网搜索（免抓取费 · 用 Gemini Key）",
                    "RSS Feeds + Active LLM Filter": "RSS 订阅 + 当前大模型筛选（免抓取费）",
                    "xAI Grok Native x_search": "xAI Grok 原生 x_search（实时直抓 X 推文）",
                    "Built-in X Account (Direct Fetch)": "内置 X 账号登录（直抓原帖与书签）",
                    "Sign in via built-in browser once to fetch followed X handles & bookmarks with exact links (0600 local storage, rate-limit protected).": "点击「登录 X」在内置浏览器完成一次登录，自动保存本地凭证（0600 权限，带限流熔断保护），即可直抓关注博主与书签精准单帖。",
                    "Sign in to X": "登录 X",
                    "Re-sign in to X": "重新登录 X",
                    "Sign Out": "退出登录",
                    "X Not Signed In": "未登录 X",
                    "X Connected": "已连接 X",
                    "X Cooldown": "X 冷却中",
                    "Include My X Bookmarks": "同时精选我的 X 书签（Bookmarks）",
                    "Automatically pull your recent X bookmarks alongside followed accounts so saved posts become cards too.": "开启后，关注雷达会连同你最近收藏的 X 书签一起筛选提炼成思维卡片。",
                    "Followed X Handles / People": "关注名单（X 账号 / 人物）",
                    "Comma-separated @handles or names (e.g. @karpathy, @paulg, @naval).": "用逗号分隔 @X账号 或人物名（如 @karpathy, @paulg, @naval, @sama）。",
                    "Smart Sources / RSS / Bluesky (1 per line)": "智能开放信源 / RSS / Bluesky（每行一条）",
                    "Paste blog/Substack homepages (auto-discovers RSS), Bluesky (bsky:@handle), V2EX/HN/GitHub URLs, or rsshub:/route.": "直接粘贴博客/Substack 主页（自动嗅探 RSS）、Bluesky（bsky:@账号）、V2EX/HN/GitHub 地址或 rsshub:/路径，零抓取费。",
                    "RSSHub Instance URL (Optional)": "RSSHub 实例地址（可选 · 支持 rsshub:/ 简写）",
                    "Leave blank to use https://rsshub.app, or point to your own instance (e.g. http://127.0.0.1:1200).": "留空默认使用 https://rsshub.app；也可填写自建或镜像地址（如 http://127.0.0.1:1200），供 rsshub:/ 简写使用。",
                    "RSS Feed URLs (Optional, 1 per line)": "RSS 订阅地址（可选 · 每行一条）",
                    "Blogs, Substack, or RSSHub X feeds. Zero fetch fee and works with any LLM.": "填写博客、Substack 或 RSSHub X 镜像订阅地址，零抓取费用且兼容任意大模型。",
                    "Lookback Window": "动态回溯时间范围",
                    "Last 3 Days": "最近 3 天",
                    "Last 7 Days": "最近 7 天",
                    "Last 14 Days": "最近 14 天",
                    "Last 30 Days": "最近 30 天",
                    "Auto-Prefetch Radar on Startup": "每天启动 Anki 自动预存关注雷达",
                    "Automatically fetch 2-3 high-signal Radar cards into local cache on daily Anki launch so clicking Thinker Radar opens instantly.": "每天首次打开 Anki 时后台自动抓取 2～3 条高信号卡片预存到本地，切到关注雷达和点击换一条时秒开不等待。",
                    "Clean Seen Radar Cards": "已看雷达卡片定期清理周期",
                    "Periodically remove already-shown cards; unseen cards stay forever until you view them.": "到周期后自动清理已显示/看过的卡片；未显示过的卡片会一直保留，直到你刷到为止。",
                    "Every 7 Days (Weekly)": "每 7 天清理一次（每周）",
                    "Every 14 Days (Biweekly)": "每 14 天清理一次（半个月）",
                    "Every 30 Days (Monthly)": "每 30 天清理一次（每月）",
                    "xAI Grok Model (for x_search)": "xAI Grok 模型（专用于 x_search）",
                    "xAI API Key (for x_search)": "xAI API 密钥（专用于 x_search）",
                    "Dedicated key for Grok x_search (0600 local storage); falls back to main key if xAI is active.": "仅保存在本机 0600 私密文件；若上方主模型已选 xAI 可留空。",
                    "Focus XP Mode": "专注 XP 模式（1 XP ≈ 1 专注分钟）",
                    "Calibrated so 1 XP ≈ 1 focused minute instead of raw card counts. Shows today's & weekly effort while keeping mastery progress separate.": "用「1 XP ≈ 1 分钟有效思考」替代纯刷题量；在顶部展示今日与本周专注进度，并与长期掌握进度解耦。",
                    "Reviewer Focus HUD & Anti-Gaming Feedback": "复习界面专注激励条与防刷联动",
                    "Shows a slim top Focus XP bar during reviews, tracks active recall readiness, and suppresses fireworks/praise on rapid-tap farming.": "复习时在顶部显示轻量专注 XP 进度与主动回忆就绪提示；检测到秒按刷分时自动拦截烟花与表扬，防止取巧。",
                    "Daily Focus XP Goal": "每日专注目标（XP / 分钟）",
                    "15 XP (Light · 15 min)": "15 XP（轻量 · 15 分钟）",
                    "20 XP (Steady · 20 min)": "20 XP（日常 · 20 分钟）",
                    "30 XP (Standard · 30 min)": "30 XP（标准推荐 · 30 分钟）",
                    "45 XP (Deep · 45 min)": "45 XP（深度 · 45 分钟）",
                    "60 XP (Intensive · 60 min)": "60 XP（强化 · 60 分钟）",
                    "90 XP (Sprint · 90 min)": "90 XP（冲刺 · 90 分钟）",
                    "Weekly Commitment (Weekly XP Quota)": "每周专注天数（自动换算周 XP 配额）",
                    "5 Days / Week": "每周 5 天",
                    "6 Days / Week (Recommended)": "每周 6 天（推荐）",
                    "7 Days / Week": "每周 7 天（每天）",
                    "Quality-Tiered XP Multiplier (Carrot & Stick)": "质量分级奖惩倍率（高质加分 · 敷衍折减）",
                    "Rewards >=92% pass rate with 1.2x XP bonus; scales down low-accuracy sessions (down to 0.25x) so speed never overrides quality.": "通过率 ≥92% 触发 1.2 倍额外 XP 奖励，质量偏弱时逐级折减（最低 0.25 倍），兼顾学习量与准确度。",
                    "Anti-Gaming Guard (Block Rapid-Tap Farming)": "防钻空子质检（拦截秒按刷分与挂机）",
                    "Excludes rushed answers faster than the think threshold from XP and deducts -1 XP per 3 rushed clicks beyond a 5-click daily grace.": "低于思考阈值的秒按作答不计入有效 XP，并设单卡 45 秒挂机封顶；每日超过 5 次宽限后每 3 次倒扣 1 XP。",
                    "Minimum Think Threshold per Card": "单卡最低思考阈值",
                    "800 ms (0.8s · Fast Recall)": "800 ms（0.8 秒 · 快速反应）",
                    "1200 ms (1.2s · Recommended)": "1200 ms（1.2 秒 · 推荐默认）",
                    "1500 ms (1.5s · Strict)": "1500 ms（1.5 秒 · 严格防秒按）",
                    "2000 ms (2.0s · Deep Thinking)": "2000 ms（2.0 秒 · 深度思考）",
                    "Daily Streak Threshold": "连续学习天数（连胜）每日达标门槛",
                    "Minimum valid reviews per day required to keep your study streak alive.": "每天至少完成多少张有效复习才算延续「连续学习天数」。",
                    "1 Review / Day (Lenient)": "每天至少 1 张（宽松保连胜）",
                    "5 Reviews / Day": "每天至少 5 张",
                    "10 Reviews / Day (Recommended)": "每天至少 10 张（推荐）",
                    "20 Reviews / Day": "每天至少 20 张",
                    "30 Reviews / Day (Strict)": "每天至少 30 张（严格习惯）",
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
                "llmProviders": llm_providers,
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
