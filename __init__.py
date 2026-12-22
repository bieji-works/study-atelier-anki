# -*- coding: utf-8 -*-

from __future__ import annotations

import os, sys, json, re, traceback, shutil
from typing import Optional, Union, Any, Dict

# --- Import Sub-Modules ---
try:
    from . import constants, study_plan_trigger, locales
    from .locales import _
except ImportError as e:
    print(f"SynapsePro1 CRITICAL ERROR: {e}")
    constants=object(); study_plan_trigger=object()
    # Safety fallbacks so UI strings and language handling don't NameError
    # if the locales module fails to import.
    def _(text): return text
    class _LocalesStub: USER_LANG = "auto"
    locales = _LocalesStub()

# --- Anki Imports ---
mw, gui_hooks = None, None
try:
    import anki
    from anki.utils import int_version
    from aqt import mw, gui_hooks
    from aqt.qt import QDockWidget, QWidget, Qt, QTimer
    from aqt.utils import showWarning, tooltip
    from aqt.webview import WebContent
    from aqt.deckbrowser import DeckBrowser, DeckBrowserContent, DeckBrowserBottomBar
    from aqt.overview import Overview, OverviewBottomBar
    from aqt.reviewer import Reviewer, ReviewerBottomBar
    from aqt.toolbar import TopToolbar
except ImportError:
    print(f"SynapsePro1: ERROR - Failed to import Anki modules.")
    QDockWidget, QWidget, Qt, QTimer = object, object, None, None


_anki_version = getattr(anki, "version", "0") if "anki" in globals() else "0"
_minimum_version = getattr(constants, "MIN_ANKI_VERSION", "25.09.4")
_minimum_point_version = getattr(constants, "MIN_ANKI_POINT_VERSION", 250904)
_anki_point_version = int_version() if "int_version" in globals() else 0
if mw and _anki_point_version < _minimum_point_version:
    _version_error = (
        f"Synapse requires Anki {_minimum_version} or newer "
        f"(installed: {_anki_version})."
    )
    print(_version_error)
    try:
        QTimer.singleShot(0, lambda msg=_version_error: showWarning(msg))
    except Exception:
        pass
    raise RuntimeError(_version_error)

# --- Sound ---
if hasattr(constants, 'sound_available'): constants.sound_available = False
try:
    if mw: from anki.sound import play; constants.sound_available = True; constants.play_sound_function = play
except ImportError: pass

# --- Load Feature Modules ---
modules_loaded = False
try:
    from . import mode
    from .launcher_widget import SidebarWidget
    from .pomodoro import init_pomodoro, cleanup_pomodoro
    from .website_sidebar import cleanup_website_sidebar
    from .background_music import cleanup_music_player
    from .mindmap_sidebar import cleanup_mindmap_sidebar
    from .notebook_sidebar import (
        cleanup_notebook_sidebar, setup_notebook_sidebar,
        toggle_notebook_dock, open_pdf_review_link,
    )
    from . import deck_overview, sidebar_shortcuts
    from . import statistics_widget, daily_widgets, minimal_dashboard, settings_dialog, custom_background
    from .gamification import GamificationManager, CMD_RESET_DATA, CMD_CLAIM_CHALLENGE, CMD_LP_START_PREFIX, CMD_LP_PAUSE_PREFIX
    from .sidebar import GamificationSidebar
    from .learning_plan import LearningPlanManager
    from .deadline_bar import DeadlineManager
    from .configuration import LearningPlanConfigDialog, StudyPlanViewerDialog, DeadlineViewerDialog, DeadlineConfigDialog
    modules_loaded = True
except Exception as e:
    print(f"SynapsePro1: ERROR - Failed to import sub-modules: {e}")
    traceback.print_exc()

# --- Config Paths ---
addon_path = os.path.dirname(__file__)

study_plan_config_json_path = os.path.join(addon_path, "study_plan_config.json")
addon_settings_path = os.path.join(addon_path, "addon_settings.json") 

if hasattr(constants, 'addon_path'):
    constants.addon_path = addon_path
    constants.icons_folder = os.path.join(addon_path, constants.ICONS_SUBFOLDER)

# --- Global State ---
addon_settings: Dict[str, Any] = {}
launcher_dock_widget: Optional[QDockWidget] = None
# Keep these annotations independent from optional feature imports.  If one
# feature cannot be imported, SynapsePro should still fail gracefully instead
# of raising a second NameError while initialising its globals.
sidebar_widget_instance: Optional[Any] = None
gamification_manager: Optional[Any] = None
gamification_sidebar: Optional[Any] = None
learning_plan_manager: Optional[Any] = None
deadline_manager: Optional[Any] = None
_dashboard_rendered_with_models = False
_daily_maintenance_done = False
_top_toolbar_redraw_generation = 0
_profile_generation = 0
_loaded_profile_folder: Optional[str] = None
DATA_FOLDER_NAME = "SynapsePro_Data"

_TOP_TOOLBAR_SIDEBAR_CMD = "synapsepro_toggle_launcher_sidebar"
_TOP_TOOLBAR_SIDEBAR_ID = "synapsepro-sidebar-toggle"
_TOP_TOOLBAR_SIDEBAR_ICON_ID = "synapsepro-sidebar-toggle-icon"

# --- Settings Handling ---
def get_default_settings() -> Dict[str, Any]:
    from .deck_overview_options import DEFAULTS as deck_defaults
    return {
        "onboarding_completed": True,
        "theme_enabled": True,
        "theme_restart_warning_suppressed": False,
        "active_theme": "mygo_partita.css",
        "fact_theme": "Random", 
        "sidebar_visibility_mode": "always_show",
        "launcher_sidebar_open": True,
        "minimal_dashboard_enabled": False,
        "gamification_widgets_enabled": True,
        "study_plan_widget_enabled": True, "daily_fact_widget_enabled": False,
        "deadline_bar_enabled": False, "statistics_widget_enabled": False,
        "deck_overview_enabled": True,
        **deck_defaults,
        "pomodoro_enabled": True,
        "website_viewer_enabled": False, "notebook_enabled": False,
        "workspace_mindmap_tab": True, "workspace_roadmap_tab": True, "mindmap_enabled": True, "gamification_sidebar_enabled": False,
        "study_plan_launcher_enabled": False,
        "schema_weaver_enabled": True,
        "gamification_popups_enabled": True,
        "gamification_popup_rank": True,
        "gamification_popup_level": False,
        "gamification_popup_challenge": True,
        "music_player_enabled": False, "stats_time_range": 7,
        "stats_consistency_days": 30,
        "stats_show_consistency": True,
        "stats_show_efficiency": True,
        "stats_show_retention": True,
        "stats_show_new_cards": True,
        "sidebar_shortcuts": {},
        "language": "auto",  # UI language: "auto", "en", "zh", etc.
        "active_color_theme": "forest",   # Colour theme: "ocean","orchid","forest","deluge","horizon","dusty","custom"
        "custom_theme_colors": {},       # Used when active_color_theme == "custom"
        "custom_bg_light": "#f5f5f7",    # Custom solid background (light mode)
        "custom_bg_dark":  "#1f1f21",    # Custom solid background (dark mode)
        "dashboard_surface_opacity": 100,
        "dashboard_wide_deck_list": True,
        "dashboard_glass_enabled": False,
        "dashboard_glass_strength": 6,
        "dashboard_widget_shadow": 0,
        "custom_background_enabled": False,
        "custom_background_review_enabled": False,
        "custom_background_review_intensity": 20,
        "custom_background_review_blur": 8,
        "custom_background_blur": 0,
        "custom_background_overlay": 0,
        "custom_background_position": "center",
        "custom_background_studied_text": "dark",
        "deck_counter_colors_enabled": False,
        "deck_counter_new_light": "#0071D3",
        "deck_counter_learn_light": "#E60012",
        "deck_counter_due_light": "#00A000",
        "deck_counter_new_dark": "#4FACFE",
        "deck_counter_learn_dark": "#FF6B6B",
        "deck_counter_due_dark": "#63D471",
        "mygo_stage_enabled": True,
        "mygo_stage_mood": "partita",
        "mygo_fog_enabled": True,
        "mygo_sparks_enabled": True,
        "mygo_smoke_enabled": True,
        "mygo_glass_enabled": True,
        "mygo_bass_enabled": True,
        "mygo_fireworks_enabled": True,
        "mygo_fireworks_text_enabled": True,
        "mygo_fireworks_sound": "chime",
        "mygo_fireworks_volume": 70,
        "mygo_fireworks_mode": "smart",
        "enhanced_deck_tree_enabled": True,
        "review_power_tools_enabled": True,
        "pomodoro_endel_sync": True,
        "layout_v2_migrated": True,
        "otd_enabled": True,
        "native_heatmap_enabled": True,
        "heatmap_default_view": "rolling",
        "heatmap_show_future": True,
        "heatmap_color_mode": "atmosphere",
        "export_include_tags": True,
        "export_pdf": True,
        "export_apply_active_recall": False,
        "export_img_display": "inline-block",
        "export_individual_notes": False,
        "export_skip_link_tts": True,
        "export_random_sorts": False,
        "export_skip_tts_fields": ["《》", "参考资料"],
        "export_skip_tags_tts": True,
        "export_show_field_names": False,
        "ribbon_right_mode": "on_this_day",
        "otd_note_source": "obsidian",
        "otd_obsidian_dir": "",
        "otd_extra_notes_dir": "",
        "otd_ai_enabled": False,
        "otd_ai_provider": "openai",
        "otd_ai_api_url": "https://api.openai.com/v1/chat/completions",
        "otd_ai_model": "gpt-6-luna",
        "mind_personal_context_enabled": True,
        "mind_radar_mode": "auto",
        "mind_watch_handles": "@karpathy, @paulg, @naval, @sama",
        "mind_watch_rss": "",
        "mind_rsshub_base_url": "",
        "mind_x_bookmarks_enabled": True,
        "mind_radar_days": 7,
        "mind_radar_auto_prefetch": True,
        "mind_radar_cleanup_days": 7,
        "mind_grok_model": "grok-4.3",
        "gami_ma_enabled": True,
        "gami_reviewer_hud_enabled": True,
        "gami_daily_xp_goal": 30,
        "gami_weekly_days_goal": 6,
        "gami_quality_multiplier_enabled": True,
        "gami_anti_gaming_enabled": True,
        "gami_min_think_ms": 1200,
        "gami_streak_min_reviews": 1,
    }

# --- Custom solid background -------------------------------------------------
_HEX_RE = None

def _is_valid_hex(color: str) -> bool:
    global _HEX_RE
    if _HEX_RE is None:
        import re
        _HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
    return isinstance(color, str) and bool(_HEX_RE.match(color))

def write_custom_solid_css() -> None:
    """(Re)generate theme/user_files/custom_solid.css from the user's colours.

    Uses the layout-preserving flat background template and changes only background colours.
    Safe no-op if the template is missing or the colours are invalid.
    """
    try:
        light = addon_settings.get("custom_bg_light", "#f5f5f7")
        dark = addon_settings.get("custom_bg_dark", "#1f1f21")
        if not _is_valid_hex(light): light = "#f5f5f7"
        if not _is_valid_hex(dark):  dark = "#1f1f21"
        base_dir = os.path.join(addon_path, "theme", "user_files")
        template_path = os.path.join(base_dir, "none.css")
        if not os.path.exists(template_path):
            print("SynapsePro: custom solid template missing, skipping generation.")
            return
        with open(template_path, "r", encoding="utf-8") as f:
            css = f.read()
        css = css.replace("#f5f5f5", light).replace("#2c2c2c", dark)
        css = "/* custom_solid.css — auto-generated, edits will be overwritten */\n" + css
        with open(os.path.join(base_dir, "custom_solid.css"), "w", encoding="utf-8") as f:
            f.write(css)
        print(f"SynapsePro: custom solid background written ({light}/{dark}).")
    except Exception as e:
        print(f"SynapsePro: could not write custom solid css: {e}")

def load_addon_settings():
    global addon_settings
    defaults = get_default_settings()
    try:
        with open(addon_settings_path, 'r', encoding='utf-8') as f:
            saved_settings = json.load(f)
        # Older versions used one switch for both daily widgets.  Preserve its
        # value for each new independent switch during migration.
        legacy_daily_enabled = saved_settings.get("daily_widgets_enabled", True)
        saved_settings.setdefault("study_plan_widget_enabled", legacy_daily_enabled)
        saved_settings.setdefault("daily_fact_widget_enabled", legacy_daily_enabled)
        defaults.update(saved_settings)
    except FileNotFoundError:
        pass  # First run / no settings yet — defaults are correct.
    except json.JSONDecodeError as e:
        print(f"SynapsePro1: settings file corrupt, falling back to defaults: {e}")
    addon_settings = defaults
    if not addon_settings.get("layout_v2_migrated", False):
        addon_settings["daily_fact_widget_enabled"] = False
        addon_settings["dashboard_wide_deck_list"] = True
        addon_settings["pomodoro_endel_sync"] = True
        addon_settings["layout_v2_migrated"] = True
        save_addon_settings()
    if addon_settings.get("minimal_dashboard_enabled", False):
        addon_settings["minimal_dashboard_enabled"] = False
        save_addon_settings()

def save_addon_settings():
    tmp_path = addon_settings_path + ".tmp"
    try:
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(addon_settings, f, indent=4)
        os.replace(tmp_path, addon_settings_path)
    except Exception as e:
        try:
            if os.path.exists(tmp_path): os.remove(tmp_path)
        except OSError: pass
        print(f"SynapsePro1 ERROR: Save settings: {e}")

def _sync_toolbar_review_class(new_state: str):
    """Toggle the 'reviewing' class on the persistent toolbar webviews.

    Solid-colour background themes use this to revert the top/bottom toolbar
    to Anki's default grey while a card is being reviewed — the solid colour
    should only show on the main screens.
    """
    try:
        flag = "true" if new_state == "review" else "false"
        none_flag = "true" if addon_settings.get("active_theme") == "none.css" else "false"
        main_flag = "true" if new_state in ("deckBrowser", "overview") else "false"
        js = (
            f"if(document.body){{document.body.classList.toggle('reviewing', {flag});"
            f"document.body.classList.toggle('synapse-main-background', {main_flag});"
            f"document.body.classList.toggle('synapse-background-none', {none_flag});}}"
        )
        if mw and getattr(mw, "toolbar", None) and getattr(mw.toolbar, "web", None):
            mw.toolbar.web.eval(js)
        if mw and getattr(mw, "bottomWeb", None):
            mw.bottomWeb.eval(js)
    except Exception as e:
        print(f"SynapsePro: toolbar review sync failed: {e}")


def _launcher_sidebar_is_visible() -> bool:
    """Return the live dock visibility without retaining a deleted Qt object."""
    try:
        return bool(launcher_dock_widget and launcher_dock_widget.isVisible())
    except RuntimeError:
        return False


def _launcher_sidebar_icon_url(is_open: bool) -> str:
    """Return the exported URL for the current launcher-sidebar icon."""
    try:
        addon_pkg = mw.addonManager.addonFromModule(__name__) if mw else None
    except Exception:
        addon_pkg = None
    if not addon_pkg:
        addon_pkg = constants.addon_package_name
    state = "open" if is_open else "closed"
    return f"/_addons/{addon_pkg}/media/sidebar_icon_{state}.svg"


def _sync_launcher_toolbar_button(*_args) -> None:
    """Mirror the launcher dock state in the icon inside Anki's web toolbar."""
    try:
        toolbar = getattr(mw, "toolbar", None) if mw else None
        web = getattr(toolbar, "web", None)
        if web is None:
            return
        is_visible = _launcher_sidebar_is_visible()
        visible = "true" if is_visible else "false"
        icon_url = json.dumps(_launcher_sidebar_icon_url(is_visible))
        web.eval(
            "(function(){var b=document.getElementById(" 
            + json.dumps(_TOP_TOOLBAR_SIDEBAR_ID)
            + ");if(!b)return;b.classList.toggle('is-open',"
            + visible
            + ");b.setAttribute('aria-pressed',"
            + visible
            + ");var i=document.getElementById("
            + json.dumps(_TOP_TOOLBAR_SIDEBAR_ICON_ID)
            + ");var n="
            + icon_url
            + ";if(i&&i.getAttribute('src')!==n)i.setAttribute('src',n);})();"
        )
    except (RuntimeError, AttributeError):
        pass
    except Exception as e:
        print(f"SynapsePro: sidebar toolbar state sync failed: {e}")


def toggle_launcher_sidebar() -> None:
    """Show or hide SynapsePro's narrow launcher dock."""
    if not launcher_dock_widget:
        return
    try:
        is_open = not launcher_dock_widget.isVisible()
        launcher_dock_widget.setVisible(is_open)
        # Persist only explicit user toggles. Automatic hiding while reviewing
        # must not overwrite the user's preferred startup state.
        addon_settings["launcher_sidebar_open"] = is_open
        save_addon_settings()
        _sync_launcher_toolbar_button()
    except RuntimeError:
        pass


def _add_launcher_toggle_to_top_toolbar(links, toolbar) -> None:
    """Insert a native toolbar link before Anki's Decks link."""
    try:
        if any(_TOP_TOOLBAR_SIDEBAR_ID in str(link) for link in links):
            return

        tooltip_text = _("Show or hide the launcher sidebar.")
        link = toolbar.create_link(
            _TOP_TOOLBAR_SIDEBAR_CMD,
            "Sidebar",
            toggle_launcher_sidebar,
            tip=tooltip_text,
            id=_TOP_TOOLBAR_SIDEBAR_ID,
        )

        is_visible = _launcher_sidebar_is_visible()
        active_class = " is-open" if is_visible else ""
        pressed = "true" if is_visible else "false"
        icon_url = _launcher_sidebar_icon_url(is_visible)
        icon_html = (
            f' aria-pressed="{pressed}">'
            f'<img id="{_TOP_TOOLBAR_SIDEBAR_ICON_ID}" aria-hidden="true" '
            f'draggable="false" width="14" height="14" src="{icon_url}" '
            'style="width:14px;height:14px;min-width:14px;max-width:14px;'
            'min-height:14px;max-height:14px;object-fit:contain">'
            '</a>'
        )
        link = link.replace(
            "class=hitem",
            f'class="hitem sp-sidebar-toggle{active_class}"',
            1,
        ).replace(
            ">Sidebar</a>",
            icon_html,
            1,
        )

        style = f"""
        <style>
          #{_TOP_TOOLBAR_SIDEBAR_ID}.sp-sidebar-toggle {{
            box-sizing:border-box; padding:5px 7px !important; margin:0 2px 0 0;
            line-height:18px; vertical-align:baseline;
            color:#000 !important; background:transparent !important;
            border-color:transparent !important; border-radius:0; box-shadow:none !important;
            text-decoration:none !important; opacity:1;
          }}
          #{_TOP_TOOLBAR_SIDEBAR_ID}:hover {{
            color:#000 !important; background:transparent !important;
            border-color:transparent !important; box-shadow:none !important; opacity:1;
          }}
          #{_TOP_TOOLBAR_SIDEBAR_ID}:active {{
            color:#000 !important; background:transparent !important;
            border-color:transparent !important; box-shadow:none !important; opacity:1;
          }}
          #{_TOP_TOOLBAR_SIDEBAR_ICON_ID} {{
            box-sizing:border-box; display:inline-block; vertical-align:middle;
            width:14px; height:14px; min-width:14px; max-width:14px;
            min-height:14px; max-height:14px; margin:0; padding:0; object-fit:contain;
            transform:translate(1px,-1px);
          }}
          :root.night-mode #{_TOP_TOOLBAR_SIDEBAR_ICON_ID},
          body.nightMode #{_TOP_TOOLBAR_SIDEBAR_ICON_ID} {{
            filter:brightness(0) invert(1);
          }}
          body.fancy #{_TOP_TOOLBAR_SIDEBAR_ID}.sp-sidebar-toggle {{
            background:transparent !important; border-color:transparent !important;
          }}
        </style>
        """
        links.insert(0, style + link)
    except Exception as e:
        print(f"SynapsePro: could not add sidebar toolbar button: {e}")

# --- State Change Notification (Show/Hide Sidebar) ---
def on_state_will_change(new_state: str, old_state: str):
    _sync_webview_bg_colors(new_state)


def on_state_change(new_state: str, old_state: str):
    global launcher_dock_widget
    _sync_webview_bg_colors(new_state)
    _sync_toolbar_review_class(new_state)
    try:
        custom_background.sync_state(new_state)
    except Exception as e:
        print(f"SynapsePro: custom background state sync failed: {e}")
    try:
        from . import mygo_audio_bass
        mygo_audio_bass.sync_state(new_state, addon_settings)
    except Exception as e:
        print(f"SynapsePro: audio bass sync failed: {e}")

    # Remember when a review session starts — Anki's congrats screen gets a
    # session summary (cards, time, XP) injected afterwards.
    if new_state == "review" and old_state != "review":
        try:
            import time as _time
            mw._sp_session_start_ms = int(_time.time() * 1000)
        except Exception:
            pass

    # Leaving the review: if Anki lands on the congrats page ("Congratulations!
    # You have finished this deck for now."), add the session summary to it.
    # The injected JS verifies the page itself, so these speculative calls are
    # harmless when a different screen is shown. Two attempts cover slow loads.
    if old_state == "review" and new_state != "review":
        # Reviews change every dashboard metric. Refresh the streak once here
        # (and persist it for same-day restarts), then let the next dashboard
        # render reuse that value instead of scanning the full revlog again.
        try:
            statistics_widget.invalidate_statistics_cache()
        except Exception:
            pass
        try:
            if gamification_manager:
                gamification_manager.credit_study_xp(getattr(mw, "_sp_session_start_ms", None))
                gamification_manager.invalidate_dashboard_cache()
                gamification_manager.refresh_streak_cache(persist=True)
                gamification_manager.get_achievements()
                if gamification_sidebar and gamification_sidebar.isVisible():
                    gamification_sidebar.update_display()
        except Exception as e:
            print(f"SynapsePro: dashboard cache refresh failed: {e}")
        try:
            mw.progress.single_shot(450, deck_overview.inject_session_summary_into_congrats)
            mw.progress.single_shot(1400, deck_overview.inject_session_summary_into_congrats)
        except Exception:
            pass
    if not launcher_dock_widget:
        return
    
    try:
        mode = addon_settings.get("sidebar_visibility_mode", "always_show")
        
        if mode == "hide_review":
            if new_state == "review":
                launcher_dock_widget.setVisible(False)
            else:
                launcher_dock_widget.setVisible(
                    bool(addon_settings.get("launcher_sidebar_open", True)))
        _sync_launcher_toolbar_button()

    except RuntimeError:
        pass

# --- Startup & Logic ---
def _apply_saved_settings(new_settings):
    """Persist the returned settings and refresh every affected piece of UI.
    Shared by the HTML settings dialog and the native fallback."""
    otd_api_key = new_settings.pop("otd_ai_api_key", None)
    if isinstance(otd_api_key, str):
        try:
            from . import on_this_day
            if otd_api_key == "__CLEAR__":
                on_this_day.save_ai_api_key("")
            elif otd_api_key.strip():
                on_this_day.save_ai_api_key(otd_api_key.strip())
        except Exception as exc:
            print(f"SynapsePro: save On This Day API key failed: {exc}")
    mind_grok_key = new_settings.pop("mind_grok_api_key", None)
    if isinstance(mind_grok_key, str):
        try:
            from . import on_this_day
            if mind_grok_key == "__CLEAR__":
                on_this_day.save_xai_api_key("")
            elif mind_grok_key.strip():
                on_this_day.save_xai_api_key(mind_grok_key.strip())
        except Exception as exc:
            print(f"SynapsePro: save Grok x_search API key failed: {exc}")
    otd_flomo_token = new_settings.pop("otd_flomo_mcp_token", None)
    if isinstance(otd_flomo_token, str):
        try:
            from . import flomo_mcp
            if otd_flomo_token == "__CLEAR__":
                flomo_mcp.save_flomo_token("")
            elif otd_flomo_token.strip():
                flomo_mcp.save_flomo_token(otd_flomo_token.strip())
        except Exception as exc:
            print(f"SynapsePro: save Flomo MCP token failed: {exc}")
    try:
        from . import on_this_day
        on_this_day.invalidate_cache()
    except Exception:
        pass
    if not new_settings.get("workspace_mindmap_tab", True) and not new_settings.get("workspace_roadmap_tab", True):
        new_settings["workspace_mindmap_tab"] = True
    addon_settings.update(new_settings); save_addon_settings()

    if "gami_streak_min_reviews" in new_settings and gamification_manager:
        try:
            cur_rules = dict(gamification_manager.data.get("streak_rules") or {})
            rev_min = max(1, min(100, int(new_settings.get("gami_streak_min_reviews") or 1)))
            gamification_manager.set_streak_rules({
                "reviews": rev_min,
                "cards": max(1, int(cur_rules.get("cards", 1) or 1)),
                "allowCards": bool(cur_rules.get("allowCards", False)),
            })
        except Exception as exc:
            print(f"SynapsePro: sync streak min reviews failed: {exc}")
    if gamification_manager:
        try:
            gamification_manager.invalidate_dashboard_cache()
        except Exception:
            pass
    try:
        setup_tools_menu()
    except Exception:
        pass

    # Enabling the compact dashboard may require plan/deadline managers even
    # when their large legacy widgets are switched off.
    _init_data_managers()

    # Shortcuts are lightweight QShortcut objects and can be replaced live;
    # no restart is needed after changing only their assignments.
    try:
        sidebar_shortcuts.refresh(addon_settings)
    except Exception as e:
        print(f"SynapsePro: shortcut refresh failed: {e}")

    # Regenerate the custom solid background CSS if it is (still) selected,
    # so colour changes take effect on the next webview render.
    if addon_settings.get("active_theme") == "custom_solid.css":
        write_custom_solid_css()

    # Apply new language setting live so subsequent UI uses it immediately.
    locales.USER_LANG = addon_settings.get("language", "auto")
    try:
        from . import on_this_day_window
        from .mygo_stage import is_zh_lang
        gm = getattr(mw, "gamification_manager", None)
        on_this_day_window.refresh_side_window_if_open(
            mw, addon_settings, streak=(gm.get_streak() if gm else 0), zh=is_zh_lang(addon_settings)
        )
    except Exception:
        pass
    # Apply colour theme immediately so all widgets reflect the change.
    try:
        from .theme import set_active_theme, set_custom_theme_colors
        _theme_name = addon_settings.get("active_color_theme", "ocean")
        if _theme_name == "custom":
            set_custom_theme_colors(addon_settings.get("custom_theme_colors", {}))
        set_active_theme(_theme_name)
    except Exception:
        pass

    try:
        from .mindmap_sidebar import refresh_workspace_settings
        refresh_workspace_settings()
    except Exception as error:
        print(f"SynapsePro: workspace refresh failed: {error}")

    # Refresh the launcher sidebar (always-visible icon bar on the side).
    if sidebar_widget_instance:
        try:
            sidebar_widget_instance.apply_stylesheet()
        except Exception:
            pass

    # Refresh the gamification sidebar in-place (always-visible Qt widget).
    if gamification_sidebar:
        try:
            gamification_sidebar.refresh_style()
        except Exception:
            pass

    # Refresh website sidebar button colours.
    try:
        from .website_sidebar import refresh_website_theme
        refresh_website_theme()
    except Exception:
        pass

    # Refresh music player dialog colour (if open).
    try:
        from .background_music import refresh_music_player_theme
        refresh_music_player_theme()
    except Exception:
        pass

    # Refresh Schema Weaver knowledge tree theme (if initialized).
    try:
        from . import schema_weaver
        if hasattr(schema_weaver, "apply_mygo_theme"):
            schema_weaver.apply_mygo_theme()
    except Exception as error:
        print(f"SynapsePro: Schema Weaver theme refresh failed: {error}")

    try:
        from . import mygo_audio_bass
        mygo_audio_bass.sync_state(getattr(mw, "state", ""), addon_settings)
    except Exception as error:
        print(f"SynapsePro: audio bass refresh failed: {error}")

    deck_overview.update_settings(addon_settings)

    if mw:
        on_state_change(mw.state, mw.state)

    # Redraw the top toolbar so a changed background style applies immediately.
    # (Its HTML is only rendered on demand, unlike the bottom bar.)
    _schedule_top_toolbar_redraw(0)
    _sync_webview_bg_colors()
    try:
        custom_background.setup(addon_settings)
    except Exception as e:
        print(f"SynapsePro: custom background refresh failed: {e}")

    if mw.state == "deckBrowser": mw.deckBrowser.refresh()
    if mw.state == "overview": mw.reset()
    tooltip(_("Settings saved."))


def _redraw_top_toolbar():
    """Re-render the top toolbar webview so our theme CSS gets (re)injected.

    Anki draws the top toolbar once very early during startup — BEFORE this
    add-on has loaded its settings in on_profile_open. At that point the CSS
    injector still falls back to the default theme, so a user-selected
    background (e.g. a solid colour) never reaches the top toolbar. Redrawing
    after settings are available fixes that; the bottom bar doesn't need it
    because it is redrawn on every state change anyway.
    """
    try:
        if not mw:
            return
        from . import embedded_window
        if embedded_window.is_active():
            return
        toolbar = getattr(mw, "toolbar", None)
        if toolbar is not None:
            # Normal theme refreshes must not touch QWidget min/max heights.
            # embedded_window.restore() owns the exceptional geometry-repair
            # path; a regular toolbar draw lets Anki keep its native sizing.
            toolbar.draw()
    except Exception as e:
        print(f"SynapsePro: top toolbar redraw failed: {e}")


def _schedule_top_toolbar_redraw(delay_ms: int = 0) -> None:
    """Debounce toolbar redraw requests into one generation-safe operation."""
    global _top_toolbar_redraw_generation
    _top_toolbar_redraw_generation += 1
    generation = _top_toolbar_redraw_generation

    def run_if_current() -> None:
        if generation == _top_toolbar_redraw_generation:
            _redraw_top_toolbar()

    try:
        QTimer.singleShot(max(0, int(delay_ms)), run_if_current)
    except Exception:
        run_if_current()


def _get_theme_bg_hex(night: bool) -> str:
    """Best-effort background colour of the active theme for Qt surfaces.

    Solid themes declare a plain hex on body.deckbrowser; gradient themes
    fall back to the gradient's edge grey so any exposed strip blends in.
    """
    fallback = "#0E0F12" if night else "#F5F3EE"
    try:
        import re
        css_file = addon_settings.get("active_theme", "medical_theme.css")
        if "/" in css_file or "\\" in css_file:
            return fallback
        path = os.path.join(addon_path, "theme", "user_files", css_file)
        if not os.path.exists(path):
            return fallback
        with open(path, "r", encoding="utf-8") as f:
            css = f.read()
        sel = r"body\.nightMode\.deckbrowser" if night else r"body\.deckbrowser"
        m = re.search(sel + r"[^{]*\{[^}]*?background:\s*(#[0-9a-fA-F]{6})", css)
        if m:
            return m.group(1)
    except Exception:
        pass
    return fallback


def _sync_webview_bg_colors(target_state=None):
    """Match the Qt-level backgrounds to the active theme.

    The main screen and the bottom button bar are two separate web views. At
    certain window sizes / fractional display scaling a ~1px seam between
    them can show through as a dark line (the unpainted native background
    behind the pages). Painting the pages' native background colour AND the
    central widget in the theme colour makes any such seam invisible.
    """
    try:
        if not mw or not addon_settings.get("theme_enabled", True):
            return
        from aqt.qt import QColor, QPalette
        night = False
        try:
            night = bool(mw.pm.night_mode())
        except Exception:
            pass
        state_now = target_state if target_state is not None else getattr(mw, "state", "")
        theme_qc = QColor(_get_theme_bg_hex(night))
        custom_active = bool(
            addon_settings.get("custom_background_enabled", False)
            and custom_background.has_image()
            and state_now in custom_background.ACTIVE_STATES
        )
        qc = QColor(0, 0, 0, 0) if custom_active else theme_qc
        if not qc.isValid():
            return
        for wv in (
            getattr(getattr(mw, "toolbar", None), "web", None),
            getattr(mw, "web", None), getattr(mw, "bottomWeb", None),
        ):
            try:
                if wv is not None and wv.page() is not None:
                    page_color = qc
                    if state_now == "review":
                        if addon_settings.get("mygo_stage_enabled", True):
                            page_color = QColor("#0D1018" if night else "#F2ECE0")
                        elif addon_settings.get("active_theme") == "none.css" and wv is getattr(getattr(mw, "toolbar", None), "web", None):
                            page_color = QColor("#303030" if night else "#ffffff")
                    wv.page().setBackgroundColor(page_color)
                    try:
                        wpal = wv.palette()
                        fill_qc = theme_qc if page_color.alpha() == 0 else page_color
                        wpal.setColor(QPalette.ColorRole.Window, fill_qc)
                        wpal.setColor(QPalette.ColorRole.Base, fill_qc)
                        wv.setPalette(wpal)
                        wv.setStyleSheet(
                            "background: transparent;" if page_color.alpha() == 0
                            else f"background: {page_color.name()};"
                        )
                    except Exception:
                        pass
            except Exception:
                pass
        try:
            cw = mw.centralWidget()
            if cw is not None:
                pal = cw.palette()
                # The native background layer is a child of this widget. Keep
                # an opaque fallback behind it, but never paint that colour in
                # front of the transparent WebEngine pages.
                pal.setColor(cw.backgroundRole(), theme_qc)
                cw.setPalette(pal)
                cw.setAutoFillBackground(True)
        except Exception:
            pass
    except Exception as e:
        print(f"SynapsePro: webview bg sync failed: {e}")


def show_settings_dialog(initial_page=None, initial_section=None):
    try:
        dlg = None
        # Preferred: the modern HTML settings UI. Falls back to the native
        # Qt dialog if WebEngine isn't available.
        try:
            from . import web_settings_dialog
            cand = web_settings_dialog.WebSettingsDialog(addon_settings, mw)
            if cand.is_available():
                dlg = cand
        except Exception as e:
            print(f"SynapsePro: HTML settings unavailable ({e}); using native dialog.")

        if dlg is None:
            from . import settings_dialog
            dlg = settings_dialog.SettingsDialog(addon_settings, mw)

        if initial_page in ("deck", "dashboard"):
            dlg._initial_page = initial_page
            dlg._initial_section = initial_section
            if hasattr(dlg, "_nav"):
                dlg._nav.setCurrentRow(4 if initial_page == "deck" else 3)
                if initial_section == "celebrations":
                    def reveal_celebrations():
                        target = dlg.checkboxes.get("gamification_popups_enabled")
                        if target is not None:
                            dlg._stack.currentWidget().ensureWidgetVisible(target)
                            target.setFocus()
                    QTimer.singleShot(0, reveal_celebrations)
        if dlg.exec():
            settings = dlg.get_new_settings()
            _apply_saved_settings(settings)
            if mw and mw.state == "overview":
                mw.overview.refresh()
    except Exception:
        traceback.print_exc()


def show_statistics_settings_dialog():
    """Open statistics settings after the dashboard web callback returned.

    Creating a second modal QWebEngine dialog directly inside DeckBrowser's
    pycmd handler can leave its renderer waiting on the still-active callback,
    producing a permanently white window on macOS.
    """
    try:
        from .statistics_settings_dialog import StatisticsSettingsDialog
        dialog = StatisticsSettingsDialog(addon_settings, mw)
        if dialog.exec():
            addon_settings.update(dialog.get_new_settings())
            save_addon_settings()
            statistics_widget.invalidate_statistics_cache()
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
    except Exception as e:
        print(f"SynapsePro: statistics settings dialog error: {e}")
        traceback.print_exc()

def _ensure_gamification_sidebar():
    """Create the Chromium-backed sidebar only when the user opens it."""
    global gamification_sidebar
    if gamification_sidebar:
        return gamification_sidebar
    if (not mw or not gamification_manager
            or not (addon_settings.get("gamification_sidebar_enabled", True)
                    or addon_settings.get("minimal_dashboard_enabled", False))):
        return None
    try:
        sidebar = GamificationSidebar(manager=gamification_manager, parent=mw)
        # Keep it hidden while it is attached. It becomes visible below only in
        # direct response to the user's click, never during Anki startup.
        sidebar.setVisible(False)
        from .sidebar_widths import attach
        attach(mw, sidebar, "gamification")
        mw.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, sidebar)
        gamification_sidebar = sidebar
        mw.gamification_sidebar = sidebar
        return sidebar
    except Exception as e:
        print(f"SynapsePro: could not create gamification sidebar: {e}")
        traceback.print_exc()
        return None


def toggle_gamification_sidebar():
    sidebar = _ensure_gamification_sidebar()
    if sidebar:
        if sidebar.isVisible():
            sidebar.hide()
        else:
            sidebar.update_display()
            sidebar.show()
            sidebar.raise_()
    else:
        try:
            from .mygo_stage import is_zh_lang
            msg = (
                "当前已在「设置 → 侧边栏」关闭游戏化侧边栏；如需使用请先在设置里开启。"
                if is_zh_lang(addon_settings)
                else "Gamification Sidebar is disabled in Settings > Sidebar."
            )
            tooltip(msg)
        except Exception:
            pass

def show_configuration_dialog():
    try:
        if LearningPlanConfigDialog(study_plan_config_json_path, mw).exec():
            if learning_plan_manager: learning_plan_manager._initialize_status_for_today()
            if mw.state == "deckBrowser": mw.deckBrowser.refresh()
    except Exception as e: print(f"SynapsePro: configuration dialog error: {e}")

# --- Theme Change Notification ---
def on_theme_changed():
    _sync_webview_bg_colors()
    try:
        from .website_sidebar import refresh_website_theme
        refresh_website_theme()
    except Exception as error:
        print(f"SynapsePro: browser theme refresh failed: {error}")
    try:
        from .mindmap_sidebar import refresh_workspace_theme
        refresh_workspace_theme()
    except Exception as error:
        print(f"SynapsePro: workspace theme refresh failed: {error}")
    try:
        custom_background.setup(addon_settings)
    except Exception:
        pass
    # Anki rebuilds its WebEngine documents after this hook. Refresh once the
    # switch has settled so the transparent root is present in the newly
    # created light/dark documents as well.
    def refresh_custom_background_after_theme() -> None:
        try:
            if not (
                addon_settings.get("custom_background_enabled", False)
                and custom_background.has_image()
            ):
                return
            custom_background.setup(addon_settings)
            _schedule_top_toolbar_redraw(0)
            state = getattr(mw, "state", "")
            if state == "deckBrowser":
                mw.deckBrowser.refresh()
            elif state == "overview":
                mw.reset()
        except Exception as e:
            print(f"SynapsePro: custom background theme refresh failed: {e}")
    try:
        mw.progress.single_shot(120, refresh_custom_background_after_theme)
    except Exception:
        pass
    try:
        from . import schema_weaver
        if hasattr(schema_weaver, "apply_mygo_theme"):
            schema_weaver.apply_mygo_theme()
    except Exception as error:
        print(f"SynapsePro: Schema Weaver theme refresh failed: {error}")
    def show_theme_restart_warning() -> None:
        if addon_settings.get("theme_restart_warning_suppressed", False):
            return
        try:
            if mode.show_restart_warning():
                addon_settings["theme_restart_warning_suppressed"] = True
                save_addon_settings()
        except Exception as e:
            print(f"SynapsePro: theme restart warning failed: {e}")

    if mw:
        mw.progress.single_shot(500, show_theme_restart_warning)


def on_sync_finished(*_args) -> None:
    """Invalidate dashboard snapshots after reviews arrive through AnkiWeb."""
    try:
        statistics_widget.invalidate_statistics_cache()
    except Exception:
        pass
    try:
        if gamification_manager:
            gamification_manager.invalidate_dashboard_cache(full=True)
            gamification_manager.refresh_streak_cache(persist=True)
            gamification_manager.get_achievements()
            if gamification_sidebar and gamification_sidebar.isVisible():
                gamification_sidebar.update_display()
    except Exception as e:
        print(f"SynapsePro: post-sync dashboard refresh failed: {e}")


def _init_data_managers() -> None:
    """Create lightweight dashboard models before Anki's first page render.

    This deliberately does not create any QWebEngineView. It prepares the small
    data models and bounded daily maintenance so the first Deck Browser HTML
    already has its final structure and values.
    """
    global gamification_manager, learning_plan_manager, deadline_manager
    global _daily_maintenance_done
    if not mw or not getattr(mw, "col", None):
        return

    try:
        deck_overview.init_deck_overview()
        deck_overview.update_settings(addon_settings)
    except Exception as e:
        print(f"SynapsePro: deck overview initialization failed: {e}")

    if not gamification_manager:
        try:
            gamification_manager = GamificationManager(
                addon_path=constants.addon_path)
            mw.gamification_manager = gamification_manager
        except Exception as e:
            print(f"SynapsePro: gamification manager initialization failed: {e}")
            traceback.print_exc()

    minimal_dashboard_enabled = addon_settings.get("minimal_dashboard_enabled", False)

    if (minimal_dashboard_enabled or addon_settings.get("deadline_bar_enabled", True)) and not deadline_manager:
        try:
            deadline_manager = DeadlineManager()
            mw.deadline_manager = deadline_manager
        except Exception as e:
            print(f"SynapsePro: deadline manager initialization failed: {e}")

    if (minimal_dashboard_enabled or addon_settings.get("study_plan_widget_enabled", True)) and not learning_plan_manager:
        try:
            learning_plan_manager = LearningPlanManager(
                study_plan_config_json_path)
            mw.learning_plan_manager = learning_plan_manager
        except Exception as e:
            print(f"SynapsePro: learning-plan initialization failed: {e}")

    if gamification_manager and not _daily_maintenance_done:
        try:
            # The streak query is bounded to recent history and all manager
            # state is now ready. Completing maintenance here means the first
            # dashboard render is final and needs no corrective second paint.
            gamification_manager.check_and_update_streak_and_time_xp()
            _daily_maintenance_done = True
        except Exception as e:
            print(f"SynapsePro: daily gamification maintenance failed: {e}")


def _init_launcher_dock() -> None:
    """Install the lightweight 55px launcher before the first dashboard paint."""
    global launcher_dock_widget, sidebar_widget_instance
    if not mw or launcher_dock_widget:
        return

    try:
        # The launcher buttons may be clicked immediately after they appear.
        study_plan_trigger.set_gamification_sidebar_trigger_function(
            toggle_gamification_sidebar)
        study_plan_trigger.set_study_plan_trigger_function(
            show_configuration_dialog)

        launcher_dock_name = "MobesaLauncherSidebarDock_v2"
        existing = mw.findChild(QDockWidget, launcher_dock_name)
        if existing:
            existing.setVisible(False)
            existing.deleteLater()

        dock = QDockWidget("", mw)
        dock.setObjectName(launcher_dock_name)
        content = SidebarWidget(
            parent=dock,
            settings_dialog_trigger=show_settings_dialog,
            settings=addon_settings,
        )
        dock.setWidget(content)
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        dock.setTitleBarWidget(QWidget())
        dock.setFixedWidth(constants.SIDEBAR_WIDTH)
        mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        dock.setVisible(bool(addon_settings.get("launcher_sidebar_open", True)))

        launcher_dock_widget = dock
        sidebar_widget_instance = content
        # Schema Weaver may initialize before or after the launcher.
        from . import schema_weaver
        schema_weaver.arrange_schema_dock()
        if addon_settings.get("pomodoro_enabled", True):
            init_pomodoro(
                mw,
                content.update_timer_ui,
                content.update_timer_label_only,
            )
        try:
            dock.visibilityChanged.connect(_sync_launcher_toolbar_button)
        except (AttributeError, RuntimeError):
            pass

        on_state_change(mw.state, "")
        try:
            sidebar_shortcuts.refresh(addon_settings)
        except Exception as e:
            print(f"SynapsePro: shortcut setup failed: {e}")
    except Exception as e:
        print(f"SynapsePro: launcher initialization failed: {e}")
        traceback.print_exc()


def on_profile_open():
    global study_plan_config_json_path, addon_settings_path, _loaded_profile_folder
    global _dashboard_rendered_with_models, _daily_maintenance_done, _profile_generation

    _profile_generation += 1
    profile_generation = _profile_generation

    try:
        profile_folder = mw.pm.profileFolder()
        data_folder = os.path.join(profile_folder, DATA_FOLDER_NAME)
        if not os.path.exists(data_folder):
            os.makedirs(data_folder)

        new_settings_path = os.path.join(data_folder, "addon_settings.json")
        new_plan_path = os.path.join(data_folder, "study_plan_config.json")

        old_settings = os.path.join(addon_path, "addon_settings.json")
        if os.path.exists(old_settings) and not os.path.exists(new_settings_path):
            try:
                shutil.move(old_settings, new_settings_path)
                print("SynapsePro: Migrated settings to profile folder.")
            except Exception as e: print(f"SynapsePro Migration Error (Settings): {e}")

        old_plan = os.path.join(addon_path, "study_plan_config.json")
        if os.path.exists(old_plan) and not os.path.exists(new_plan_path):
            try:
                shutil.move(old_plan, new_plan_path)
                print("SynapsePro: Migrated study plan to profile folder.")
            except Exception as e: print(f"SynapsePro Migration Error (Plan): {e}")

        addon_settings_path = new_settings_path
        study_plan_config_json_path = new_plan_path

    except Exception as e:
        print(f"SynapsePro: Error determining profile path: {e}")

    load_addon_settings()
    try:
        if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
            _loaded_profile_folder = mw.pm.profileFolder()
    except Exception:
        pass
    # Make sure the custom solid background file exists if it is selected
    # (e.g. after an add-on update wiped generated files).
    if addon_settings.get("active_theme") == "custom_solid.css":
        write_custom_solid_css()
    # Apply language preference from the loaded settings so every later _()
    # call (menus, tooltips, dialogs) uses the correct language.
    locales.USER_LANG = addon_settings.get("language", "auto")
    # Apply colour theme so all subsequent palette() calls use the right tokens.
    try:
        from .theme import set_active_theme, set_custom_theme_colors
        theme_name = addon_settings.get("active_color_theme", "ocean")
        if theme_name == "custom":
            set_custom_theme_colors(addon_settings.get("custom_theme_colors", {}))
        set_active_theme(theme_name)
    except Exception:
        pass
    _dashboard_rendered_with_models = False
    _daily_maintenance_done = False
    try:
        statistics_widget.invalidate_statistics_cache()
    except Exception:
        pass
    if mw:
        if modules_loaded:
            # Structural/lightweight initialization happens before Anki's first
            # dashboard paint, avoiding the visible 300ms sidebar/widget jump.
            _init_data_managers()
            _init_launcher_dock()
            try:
                from . import enhanced_deck_tree
                enhanced_deck_tree.reload_config()
                enhanced_deck_tree.install(lambda: addon_settings)
            except Exception as e:
                print(f"SynapsePro: enhanced deck tree init failed: {e}")
            try:
                from . import review_power_tools
                review_power_tools.reload_config()
                review_power_tools.install(lambda: addon_settings)
            except Exception as e:
                print(f"SynapsePro: review power tools init failed: {e}")
            _sync_webview_bg_colors()
            custom_background.setup(addon_settings)
            _schedule_top_toolbar_redraw(0)
            mw.progress.single_shot(
                300, lambda g=profile_generation: _init_ui_delayed(g))

def _init_ui_delayed(expected_profile_generation=None):
    global launcher_dock_widget, sidebar_widget_instance, gamification_manager, learning_plan_manager, deadline_manager
    global study_plan_config_json_path, _daily_maintenance_done
    
    if (not mw or not modules_loaded or not getattr(mw, "col", None)
            or (expected_profile_generation is not None
                and expected_profile_generation != _profile_generation)):
        return

    # Idempotent fallbacks in case an unusual profile-start order prevented the
    # early lightweight phase from completing.
    _init_data_managers()
    _init_launcher_dock()

    daily_state_changed = False
    if gamification_manager and not _daily_maintenance_done:
        try:
            daily_state_changed = bool(
                gamification_manager.check_and_update_streak_and_time_xp())
            _daily_maintenance_done = True
        except Exception as e:
            print(f"SynapsePro: daily gamification maintenance failed: {e}")

    from .notebook_sidebar import setup_task_calendar
    setup_task_calendar()
    if addon_settings.get("notebook_enabled", True):
        setup_notebook_sidebar()

    if study_plan_trigger:
        study_plan_trigger.set_gamification_sidebar_trigger_function(toggle_gamification_sidebar)
        study_plan_trigger.set_study_plan_trigger_function(show_configuration_dialog)

    # Focus Music: resume playback from the last session (if the user opted in
    # and music was still playing when Anki was closed).
    if addon_settings.get("music_player_enabled", True):
        try:
            from .background_music import maybe_autoresume_music
            current_generation = _profile_generation
            mw.progress.single_shot(
                1500,
                lambda g=current_generation: (
                    maybe_autoresume_music()
                    if g == _profile_generation and getattr(mw, "col", None)
                    else None
                ),
            )
        except Exception as e:
            print(f"SynapsePro: music autoresume error: {e}")

    try:
        from . import mygo_audio_bass
        mygo_audio_bass.sync_state(getattr(mw, "state", ""), addon_settings)
    except Exception as e:
        print(f"SynapsePro: audio bass init failed: {e}")

    if (mw.state == "deckBrowser"
            and (daily_state_changed or not _dashboard_rendered_with_models)):
        mw.deckBrowser.refresh()
    

def on_profile_close():
    global _loaded_profile_folder
    _loaded_profile_folder = None
    from . import dashboard_demo
    dashboard_demo.stop()
    # Diagnostics owns a background writer, never wait for disk IO on the GUI.
    try:
        from . import diagnostics
        diagnostics.stop('profile_closed')
    except Exception:
        pass
    global launcher_dock_widget, sidebar_widget_instance, gamification_manager, gamification_sidebar, learning_plan_manager, deadline_manager
    global _dashboard_rendered_with_models, _daily_maintenance_done
    global _top_toolbar_redraw_generation, _profile_generation, _synapse_tools_menu, _export_tools_action
    _profile_generation += 1
    for subject in list(_plan_timers):
        _plan_timer_cancel(subject)
    if gamification_manager: gamification_manager.save_data()
    if deadline_manager: deadline_manager.save_data()

    try:
        sidebar_shortcuts.cleanup()
    except Exception:
        pass
    
    cleanup_pomodoro(); cleanup_website_sidebar()
    cleanup_music_player()
    cleanup_mindmap_sidebar(); cleanup_notebook_sidebar()
    try:
        from . import on_this_day_window
        on_this_day_window.close_side_window()
    except Exception:
        pass
    try:
        custom_background.cleanup()
    except Exception:
        pass
    try:
        from . import mygo_audio_bass
        mygo_audio_bass.stop()
    except Exception:
        pass
    try:
        from . import enhanced_deck_tree
        enhanced_deck_tree.clear_cache()
    except Exception:
        pass

    # Docks are children of Anki's persistent main window, not of a profile.
    # Remove them explicitly so profile switches cannot retain old web pages,
    # signals or data-bound widgets until the next profile finishes loading.
    for dock in (gamification_sidebar, launcher_dock_widget):
        if dock:
            try:
                mw.removeDockWidget(dock)
                dock.deleteLater()
            except (RuntimeError, AttributeError):
                pass
    gamification_manager = None; gamification_sidebar = None
    learning_plan_manager = None; deadline_manager = None
    sidebar_widget_instance = None; launcher_dock_widget = None
    _dashboard_rendered_with_models = False
    _daily_maintenance_done = False
    _top_toolbar_redraw_generation += 1
    try:
        statistics_widget.invalidate_statistics_cache()
    except Exception:
        pass
    try:
        from . import review_heatmap
        review_heatmap.invalidate_heatmap_cache()
    except Exception:
        pass
    if _synapse_tools_menu is not None:
        try:
            _act = _synapse_tools_menu.menuAction() if hasattr(_synapse_tools_menu, "menuAction") else _synapse_tools_menu
            mw.form.menuTools.removeAction(_act)
        except Exception:
            pass
        _synapse_tools_menu = None
    if _export_tools_action is not None:
        try:
            _exp_act = _export_tools_action.menuAction() if hasattr(_export_tools_action, "menuAction") else _export_tools_action
            mw.form.menuTools.removeAction(_exp_act)
        except Exception:
            pass
        _export_tools_action = None
    
    for attr in ["gamification_manager", "deadline_manager", "learning_plan_manager", "daily_widgets", "gamification_sidebar"]:
        if hasattr(mw, attr): delattr(mw, attr)

def _ensure_profile_settings_loaded() -> None:
    """Eagerly load the active profile's settings/theme/lang before Frame 1 paints.

    During startup Sync or early DeckBrowser render, Qt can paint DeckBrowser
    before `profile_did_open` finishes; loading eagerly here eliminates the
    flash of default English / Ocean-Blue / Daily Fact widgets.
    """
    global _loaded_profile_folder, addon_settings_path, study_plan_config_json_path
    try:
        if not mw or not getattr(mw, "pm", None):
            return
        profile_folder = mw.pm.profileFolder()
        if not profile_folder:
            return
        if _loaded_profile_folder == profile_folder and addon_settings:
            return
        data_dir = os.path.join(profile_folder, DATA_FOLDER_NAME)
        os.makedirs(data_dir, exist_ok=True)
        addon_settings_path = os.path.join(data_dir, "addon_settings.json")
        study_plan_config_json_path = os.path.join(data_dir, "study_plan_config.json")
        _loaded_profile_folder = profile_folder
        load_addon_settings()
        if locales is not None:
            locales.USER_LANG = addon_settings.get("language", "auto")
        try:
            from .theme import set_active_theme, set_custom_theme_colors
            theme_name = addon_settings.get("active_color_theme", "ocean")
            if theme_name == "custom":
                set_custom_theme_colors(addon_settings.get("custom_theme_colors", {}))
            set_active_theme(theme_name)
        except Exception:
            pass
        if modules_loaded and getattr(mw, "col", None):
            _init_data_managers()
            try:
                from . import enhanced_deck_tree
                enhanced_deck_tree.reload_config()
            except Exception:
                pass
            try:
                from . import review_power_tools
                review_power_tools.reload_config()
            except Exception:
                pass
    except Exception as exc:
        print(f"SynapsePro: eager profile settings load failed: {exc}")


# --- Webview & Rendering Hooks ---
def render_all_deck_browser_widgets(deck_browser: DeckBrowser, content: DeckBrowserContent):
    global _dashboard_rendered_with_models
    _ensure_profile_settings_loaded()
    from . import dashboard_demo
    demo = dashboard_demo.current(getattr(mw, "col", None))
    display_settings = dict(addon_settings)
    demo_stats = None
    if demo:
        display_settings.update(statistics_widget_enabled=False, gamification_widgets_enabled=True,
                                daily_fact_widget_enabled=True, daily_widget_content="facts",
                                stats_show_consistency=True, stats_show_efficiency=True,
                                stats_show_retention=True, stats_show_new_cards=True,
                                fact_theme=demo["fact_theme"])
        demo_stats = dashboard_demo.statistics(demo, int(display_settings.get("stats_time_range", 7)),
                                               int(display_settings.get("stats_consistency_days", 30)))
    minimal_enabled = False
    if (not minimal_enabled
            and not display_settings.get("gamification_widgets_enabled", True)
            and not display_settings.get("study_plan_widget_enabled", True)
            and not display_settings.get("daily_fact_widget_enabled", False)
            and not display_settings.get("deadline_bar_enabled", True)):
        _dashboard_rendered_with_models = True
        return
    
    stats_html = gamification_html = daily_html = deadline_html = compact_html = compact_stats_html = ""
    gm = dashboard_demo.DisplayGamification(demo) if demo else getattr(mw, 'gamification_manager', None)
    lpm = getattr(mw, 'learning_plan_manager', None)
    dm = getattr(mw, 'deadline_manager', None)
    if minimal_enabled:
        _dashboard_rendered_with_models = bool(gm and lpm and dm)
        try:
            fact_theme = display_settings.get("fact_theme", "Random")
            tasks_selected = display_settings.get("daily_widget_content", "facts") == "tasks"
            fact_html = "" if tasks_selected else daily_widgets.generate_fact_widget(
                fact_theme, demo["fact_index"] if demo else None, settings=display_settings
            )
            compact_html, compact_stats_html = minimal_dashboard.render_minimal_dashboard_sections(
                gm, lpm, dm, int(display_settings.get("stats_time_range", 7)),
                fact_theme, fact_html, tasks_selected, bool(display_settings.get("daily_fact_widget_enabled", False)),
                statistics_override=demo_stats,
            )
        except Exception as e:
            print(f"SynapsePro: minimal dashboard render error: {e}")
    else:
        _dashboard_rendered_with_models = bool(
            (not display_settings.get("gamification_widgets_enabled", True) or gm)
            and (not display_settings.get("study_plan_widget_enabled", True) or lpm)
            and (not display_settings.get("deadline_bar_enabled", True) or dm)
        )

        if display_settings.get("gamification_widgets_enabled", True) and gm:
            try: gamification_html = gm.render_widgets_html(display_settings)
            except Exception as e: print(f"SynapsePro: gamification widget render error: {e}")
        plan_enabled = display_settings.get("study_plan_widget_enabled", True)
        fact_enabled = display_settings.get("daily_fact_widget_enabled", False)
        if fact_enabled or (plan_enabled and lpm):
            try:
                plan_data = lpm.get_plan_for_display() if plan_enabled and lpm else []
                upgraded_plan = lpm.get_upgraded_plan_state() if (plan_enabled and lpm and not demo) else None
                daily_html = daily_widgets.generate_daily_widgets_html(
                    plan_data, display_settings.get("fact_theme", "Random"),
                    show_study_plan=bool(plan_enabled and lpm),
                    show_daily_fact=bool(fact_enabled),
                    widget_content=display_settings.get("daily_widget_content", "facts"),
                    display_fact_index=demo["fact_index"] if demo else None,
                    upgraded_plan_state=upgraded_plan,
                    settings=display_settings,
                )
            except Exception as e: print(f"SynapsePro: daily widget render error: {e}")
        if display_settings.get("deadline_bar_enabled", True) and dm:
            try: deadline_html = dm.render_deadline_bar_html()
            except Exception as e: print(f"SynapsePro: deadline bar render error: {e}")

    if (
        bool(display_settings.get("daily_fact_widget_enabled", False))
        and display_settings.get("daily_widget_content", "facts") != "tasks"
        and not demo
    ):
        try:
            from . import ai_mind_studio
            from .mygo_stage import is_zh_lang
            zh_mind = is_zh_lang(display_settings)
            topic_mind = display_settings.get("fact_theme", "Random")
            ai_mind_studio.cleanup_radar_inbox_if_due(display_settings)
            def _on_daily_mind(ok: bool, _msg: str) -> None:
                if (ok or topic_mind == "Watchlist") and getattr(mw, "state", "") == "deckBrowser":
                    try:
                        mw.deckBrowser.refresh()
                    except Exception:
                        pass
            if ai_mind_studio.needs_daily_radar_prefetch(display_settings, zh_mind):
                ai_mind_studio.trigger_radar_daily_prefetch_async(
                    display_settings, zh=zh_mind, on_done=_on_daily_mind, force=False
                )
            if topic_mind != "Watchlist" and ai_mind_studio.needs_daily_ai_card(topic_mind, display_settings, zh_mind):
                ai_mind_studio.trigger_ai_card_async(
                    topic_mind, display_settings, zh=zh_mind, on_done=_on_daily_mind, force=False
                )
        except Exception as e:
            print(f"SynapsePro: daily Mind Studio AI check error: {e}")
    
    # Celebration popup (rank-up / level-up / challenge) — deck browser only,
    # so it can never interrupt a review session. Events are consumed from the
    # manager even while popups are disabled, so re-enabling them later
    # doesn't replay old events.
    celebrate_html = ""
    try:
        gm = getattr(mw, 'gamification_manager', None)
        if gm and not demo:
            events = gm.get_celebration_events()
            if events and display_settings.get("gamification_popups_enabled", True):
                from . import celebration_live
                celebrate_html = celebration_live.render_celebration_modal(
                    celebration_live.select_events(events, addon_settings))
    except Exception as e:
        print(f"SynapsePro: celebration popup error: {e}")

    heatmap_html = ""
    if display_settings.get("native_heatmap_enabled", True) and not demo:
        try:
            from . import review_heatmap
            heatmap_html = review_heatmap.render_native_heatmap_html(display_settings)
        except Exception as e:
            print(f"SynapsePro: native heatmap render error: {e}")

    content.stats = compact_stats_html + stats_html + celebrate_html + getattr(content, 'stats', '') + heatmap_html
    content.tree = compact_html + gamification_html + daily_html + deadline_html + getattr(content, 'tree', '')

# --- Study-plan countdown timers ------------------------------------------------
# Fire a "time's up" notification when a subject's timer runs out — even while the
# user is reviewing cards (the deck-browser JS timer is not running then).
_plan_timers: Dict[str, Any] = {}

def _plan_timer_cancel(subject: str):
    t = _plan_timers.pop(subject, None)
    if t is not None:
        try: t.stop(); t.deleteLater()
        except Exception: pass

def _plan_timer_fire(subject: str):
    _plan_timers.pop(subject, None)
    try: tooltip(_("Time's up — finished studying: %s") % subject, period=6000)
    except Exception as e: print(f"SynapsePro plan timer notify error: {e}")

def _plan_timer_start(subject: str, end_ms: int):
    _plan_timer_cancel(subject)
    if QTimer is None or QTimer is object or mw is None: return
    import time as _time
    delay = max(0, min(86400000, int(end_ms - _time.time() * 1000)))
    try:
        t = QTimer(mw); t.setSingleShot(True)
        t.timeout.connect(lambda s=subject: _plan_timer_fire(s))
        t.start(delay)
        _plan_timers[subject] = t
    except Exception as e:
        print(f"SynapsePro plan timer start error: {e}")

def _handle_plan_timer(cmd: str):
    import urllib.parse as _up
    parts = cmd.split(":", 3)  # ["planTimer", action, ...]
    action = parts[1] if len(parts) > 1 else ""
    if action == "start" and len(parts) >= 4:
        _plan_timer_start(_up.unquote(parts[3]), int(parts[2]))
    elif action == "cancel" and len(parts) >= 3:
        _plan_timer_cancel(_up.unquote(parts[2]))

def webview_did_receive_js_message(handled: bool, message: str, context: object) -> Union[bool, object]:
    if isinstance(message, str) and message.startswith("bjfocus_dconf:"):
        try:
            _handle_focus_ruler_dconf_apply(message[len("bjfocus_dconf:"):], context)
        except Exception as e:
            print(f"SynapsePro focus ruler dconf apply error: {e}")
        return (True, None)
    if message == "bjfocus:action" and isinstance(context, Reviewer):
        try:
            _handle_focus_ruler_action(context)
        except Exception as e:
            print(f"SynapsePro focus ruler action error: {e}")
        return (True, None)
    pdf_link_prefix = "pycmd:synapsepro:pdf:"
    if (
        isinstance(message, str)
        and message.startswith(pdf_link_prefix)
        and isinstance(context, Reviewer)
    ):
        try:
            open_pdf_review_link(message[len(pdf_link_prefix):])
        except Exception as e:
            print(f"SynapsePro PDF review link error: {e}")
        return (True, None)
    if not isinstance(message, str) or not message.startswith("pycmd:"): return handled
    if message.startswith("pycmd:synapsepro:mygo_bass:") and isinstance(context, (DeckBrowser, Overview)):
        enabled = message.endswith(":1")
        addon_settings["mygo_bass_enabled"] = enabled
        save_addon_settings()
        try:
            from . import mygo_audio_bass
            mygo_audio_bass.set_enabled(enabled, addon_settings)
        except Exception as e:
            print(f"SynapsePro: audio bass toggle failed: {e}")
        return (True, None)
    if message.startswith("pycmd:synapsepro:mygo_mood:") and isinstance(context, (DeckBrowser, Overview)):
        mood = message.split(":")[-1].strip()
        if mood in ("partita", "forest", "cassette", "still"):
            addon_settings["mygo_stage_mood"] = mood
            save_addon_settings()
        return (True, None)
    if message == "pycmd:synapsepro:mygo_bass_perm" and isinstance(context, (DeckBrowser, Overview)):
        try:
            from . import mygo_audio_bass
            mygo_audio_bass.open_permission_settings()
        except Exception as e:
            print(f"SynapsePro: open audio perm settings failed: {e}")
        return (True, None)
    if message.startswith("pycmd:synapsepro:mygo_fw:") and isinstance(context, Reviewer):
        try:
            payload = json.loads(message[len("pycmd:synapsepro:mygo_fw:"):])
            if isinstance(payload, dict):
                if "enabled" in payload:
                    addon_settings["mygo_fireworks_enabled"] = bool(payload["enabled"])
                if "textEnabled" in payload:
                    addon_settings["mygo_fireworks_text_enabled"] = bool(payload["textEnabled"])
                if payload.get("sound") in ("voice_zh", "voice_en", "chime", "firework", "mute"):
                    addon_settings["mygo_fireworks_sound"] = payload["sound"]
                if "volume" in payload:
                    addon_settings["mygo_fireworks_volume"] = max(0, min(100, int(payload["volume"])))
                if payload.get("mode") in ("smart", "all"):
                    addon_settings["mygo_fireworks_mode"] = payload["mode"]
                save_addon_settings()
        except Exception as e:
            print(f"SynapsePro: fireworks settings save failed: {e}")
        return (True, None)
    if message.startswith("pycmd:synapsepro:mygo_fw_speak:") and isinstance(context, Reviewer):
        try:
            from . import mygo_fireworks
            payload = json.loads(message[len("pycmd:synapsepro:mygo_fw_speak:"):])
            if isinstance(payload, dict):
                mygo_fireworks.speak_encouragement(
                    str(payload.get("sound", "")),
                    int(payload.get("ease", 3) or 3),
                    int(payload.get("combo", 1) or 1),
                    int(payload.get("volume", 70) or 70),
                )
        except Exception as e:
            print(f"SynapsePro: fireworks speak failed: {e}")
        return (True, None)
    if message == "pycmd:synapsepro:mygo_fw_open_voices" and isinstance(context, Reviewer):
        try:
            from . import mygo_fireworks
            mygo_fireworks.open_custom_voice_folder()
        except Exception as e:
            print(f"SynapsePro: open custom voice folder failed: {e}")
        return (True, None)
    # These commands are emitted exclusively by widgets injected into the deck
    # browser.  Reject the same strings from reviewer/card/add-on WebViews.
    if not isinstance(context, DeckBrowser):
        return handled
    cmd = message[6:]
    if cmd.startswith("planTimer:"):
        try: _handle_plan_timer(cmd)
        except Exception as e: print(f"SynapsePro plan timer error: {e}")
        return (True, None)
    if cmd.startswith("planFocus:"):
        import urllib.parse as _up
        lpm = getattr(mw, "learning_plan_manager", None)
        parts = cmd.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        try:
            if action == "add" and len(parts) >= 4 and lpm:
                repeat = parts[2] == "1"
                title = _up.unquote(parts[3])
                lpm.add_focus_item(title, repeat=repeat)
                if mw.state == "deckBrowser":
                    mw.deckBrowser.refresh()
            elif action == "toggle" and len(parts) >= 3 and lpm:
                lpm.toggle_focus_item(_up.unquote(parts[2]))
            elif action == "delete" and len(parts) >= 3 and lpm:
                lpm.delete_focus_item(_up.unquote(parts[2]))
                if mw.state == "deckBrowser":
                    mw.deckBrowser.refresh()
            elif action == "openCalendar":
                QTimer.singleShot(0, show_configuration_dialog)
        except Exception as e:
            print(f"SynapsePro plan focus error: {e}")
        return (True, None)
    if cmd.startswith("on_this_day:"):
        import urllib.parse as _up
        gm = getattr(mw, "gamification_manager", None)
        streak_now = gm.get_streak() if gm else 0
        body = cmd[len("on_this_day:"):]
        action, _sep, arg = body.partition(":")
        try:
            from . import on_this_day
            from . import on_this_day_window
            from .mygo_stage import is_zh_lang
            zh_now = is_zh_lang(addon_settings)
            if action == "open_window":
                yr_val = None
                if arg and arg.strip().isdigit():
                    yr_val = int(arg.strip())
                QTimer.singleShot(
                    0,
                    lambda y=yr_val, s=streak_now, z=zh_now: on_this_day_window.toggle_or_open_side_window(
                        mw, addon_settings, save_addon_settings, streak=s, selected_year=y, zh=z
                    ),
                )
            elif action == "open_obsidian":
                ok = on_this_day.open_obsidian_file(_up.unquote(arg), addon_settings)
                if not ok:
                    tooltip(_("Could not open note in Obsidian"))
            elif action == "open_url":
                on_this_day.open_url(_up.unquote(arg))
            elif action == "append_diary":
                ok, info = on_this_day.append_to_today_diary(
                    _up.unquote(arg), addon_settings, getattr(mw, "col", None), streak=streak_now
                )
                if ok:
                    tooltip(_("Saved today's Anki stats & reflection to diary"))
                    on_this_day_window.refresh_side_window_if_open(mw, addon_settings, streak=streak_now, zh=zh_now)
                    if mw.state == "deckBrowser":
                        mw.deckBrowser.refresh()
                else:
                    tooltip(_("Could not locate Obsidian diary folder — check Settings > Dashboard"))
            elif action == "save_pin":
                ok, _ = on_this_day.save_pin(_up.unquote(arg), source="ChatGPT")
                if ok:
                    on_this_day_window.refresh_side_window_if_open(mw, addon_settings, streak=streak_now, zh=zh_now)
                    if mw.state == "deckBrowser":
                        mw.deckBrowser.refresh()
            elif action == "pin_clipboard":
                ok, reason = on_this_day.pin_from_clipboard(source="ChatGPT")
                if ok:
                    tooltip(_("Pinned clipboard summary to On This Day"))
                    on_this_day_window.refresh_side_window_if_open(mw, addon_settings, streak=streak_now, zh=zh_now)
                    if mw.state == "deckBrowser":
                        mw.deckBrowser.refresh()
                elif reason == "still_prompt":
                    tooltip("剪贴板里还是提问词！请先在 ChatGPT 里发送并复制它的回复" if zh_now else "Clipboard still holds the prompt — copy ChatGPT's reply first")
                else:
                    tooltip(_("Clipboard is empty — copy ChatGPT's reply first"))
            elif action == "clear_pin":
                on_this_day.clear_pin()
                on_this_day_window.refresh_side_window_if_open(mw, addon_settings, streak=streak_now, zh=zh_now)
                if mw.state == "deckBrowser":
                    mw.deckBrowser.refresh()
            elif action == "open_chatgpt":
                payload = on_this_day.get_dashboard_payload(
                    getattr(mw, "col", None), addon_settings, streak=streak_now
                )
                on_this_day.launch_chatgpt_bridge(payload, zh=zh_now)
                tooltip(_("Copied On This Day prompt to clipboard"))
            elif action == "run_ai":
                def _on_ai(ok: bool, msg: str) -> None:
                    if ok:
                        tooltip(_("On This Day AI digest updated"))
                        on_this_day_window.refresh_side_window_if_open(mw, addon_settings, streak=streak_now, zh=zh_now)
                        if mw.state == "deckBrowser":
                            mw.deckBrowser.refresh()
                    else:
                        tooltip(_("AI digest failed: {}").format(msg[:80]))
                started, reason = on_this_day.trigger_ai_digest_async(
                    getattr(mw, "col", None), addon_settings, streak=streak_now, on_done=_on_ai, force=True
                )
                if not started:
                    tooltip(_("Configure API key in Settings > Dashboard first") if reason in ("ai_disabled", "no_api_key") else reason)
        except Exception as e:
            print(f"SynapsePro On This Day handler error: {e}")
        return (True, None)
    if cmd == CMD_RESET_DATA:
        gm = getattr(mw, 'gamification_manager', None)
        if gm and gm.reset_all_data() and gamification_sidebar: gamification_sidebar.update_display()
        return (True, None)
    if cmd == CMD_CLAIM_CHALLENGE:
        gm = getattr(mw, 'gamification_manager', None)
        if gm:
            try:
                gm.on_complete_challenge()
                if gamification_sidebar:
                    gamification_sidebar.update_display()
            except Exception as e:
                print(f"SynapsePro: claim challenge error: {e}")
        return (True, None)
    # ── Multi-deadline navigation & viewer ───────────────────────────────
    if cmd in ("synapsepro:deadline_next", "synapsepro:deadline_viewer", "synapsepro:deadline_settings"):
        dm = getattr(mw, 'deadline_manager', None)
        if cmd == "synapsepro:deadline_next":
            if dm:
                dm.cycle_deadline(+1)
                if mw.state == "deckBrowser":
                    mw.deckBrowser.refresh()
        elif cmd == "synapsepro:deadline_viewer":
            try:
                DeadlineViewerDialog(dm, parent=mw).exec()
            except Exception as e:
                print(f"SynapsePro: DeadlineViewerDialog error: {e}")
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
        elif cmd == "synapsepro:deadline_settings":
            try:
                DeadlineConfigDialog(dm, parent=mw).exec()
            except Exception as e:
                print(f"SynapsePro: DeadlineConfigDialog error: {e}")
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
        return (True, None)
    if cmd.startswith("synapsepro:todo_complete:"):
        from urllib.parse import unquote
        from .notebook_sidebar import complete_dashboard_task
        task_id = unquote(cmd[len("synapsepro:todo_complete:"):])
        QTimer.singleShot(0, lambda: complete_dashboard_task(task_id))
        return (True, None)
    if cmd == "synapsepro:todo_viewer":
        from .notebook_sidebar import toggle_todo_sidebar
        QTimer.singleShot(0, toggle_todo_sidebar)
        return (True, None)
    if cmd == "synapsepro:study_plan_viewer":
        lpm = getattr(mw, 'learning_plan_manager', None)
        try:
            StudyPlanViewerDialog(lpm, study_plan_config_json_path, parent=mw).exec()
        except Exception as e:
            print(f"SynapsePro: StudyPlanViewerDialog error: {e}")
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()
        return (True, None)
    if cmd == "synapsepro:mind_next":
        try:
            from . import ai_mind_studio
            ai_mind_studio.advance_card()
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
        except Exception as e:
            print(f"SynapsePro: mind_next error: {e}")
        return (True, None)
    if cmd == "synapsepro:mind_topic_next":
        try:
            from . import ai_mind_studio
            next_topic = ai_mind_studio.cycle_topic(addon_settings.get("fact_theme", "Random"))
            addon_settings["fact_theme"] = next_topic
            save_addon_settings()
            ai_mind_studio.reset_offset()
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
        except Exception as e:
            print(f"SynapsePro: mind_topic_next error: {e}")
        return (True, None)
    if cmd.startswith("synapsepro:mind_topic:"):
        try:
            from . import ai_mind_studio
            new_topic = ai_mind_studio.normalize_topic(cmd[len("synapsepro:mind_topic:"):])
            addon_settings["fact_theme"] = new_topic
            save_addon_settings()
            ai_mind_studio.reset_offset()
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
        except Exception as e:
            print(f"SynapsePro: mind_topic error: {e}")
        return (True, None)
    if cmd.startswith("synapsepro:mind_open_url:"):
        try:
            import urllib.parse as _up
            from . import on_this_day
            url_target = _up.unquote(cmd[len("synapsepro:mind_open_url:"):]).strip()
            if url_target.startswith(("https://", "http://")):
                on_this_day.open_url(url_target)
        except Exception as e:
            print(f"SynapsePro: mind_open_url error: {e}")
        return (True, None)
    if cmd == "synapsepro:mind_ai_gen":
        try:
            from . import ai_mind_studio
            from .mygo_stage import is_zh_lang
            zh_now = is_zh_lang(addon_settings)
            topic_now = addon_settings.get("fact_theme", "Random")
            conf = ai_mind_studio.resolve_llm_config(addon_settings)
            if topic_now == "Watchlist":
                ready_radar, radar_engine, radar_lbl = ai_mind_studio.resolve_radar_readiness(addon_settings)
                if not ready_radar:
                    if radar_engine == "rss_llm":
                        msg_need = "请先在「设置 → 主页」填写 RSS 链接并开启大模型联动" if zh_now else "Add RSS feeds and enable an LLM in Settings > Dashboard"
                    elif radar_engine == "grok_x_search":
                        msg_need = "请先在「设置 → 主页」填写 xAI API 密钥以启用 Grok x_search" if zh_now else "Add your xAI API key in Settings > Dashboard for Grok x_search"
                    elif radar_engine == "gemini_search":
                        msg_need = "请先在「设置 → 主页」开启 Gemini 大模型并填入 API Key" if zh_now else "Enable Gemini with an API key in Settings > Dashboard"
                    else:
                        msg_need = "请先在「设置 → 主页」开启 Gemini/RSS 或 Grok 雷达数据源" if zh_now else "Configure Gemini, RSS feeds, or Grok x_search in Settings > Dashboard"
                    tooltip(msg_need)
                    QTimer.singleShot(0, lambda: show_settings_dialog("dashboard"))
                    return (True, None)
                tooltip(
                    f"正在通过 {radar_lbl} 抓取并筛选关注动态..."
                    if zh_now
                    else f"Scanning & filtering Watchlist via {radar_lbl}..."
                )
            else:
                if not conf["is_ready"]:
                    tooltip(
                        "请先在「设置 → 主页」开启大模型联动并配置模型"
                        if zh_now
                        else "Enable AI integration and configure your model in Settings > Dashboard first"
                    )
                    QTimer.singleShot(0, lambda: show_settings_dialog("dashboard"))
                    return (True, None)
                tooltip(
                    f"正在用 {conf['model']} 生成 AI 思维卡片..."
                    if zh_now
                    else f"Generating AI Mind Card with {conf['model']}..."
                )
            def _on_mind_ai(ok: bool, msg: str) -> None:
                if ok:
                    if topic_now == "Watchlist":
                        tooltip("关注雷达已预存最新精选 ✨" if zh_now else "Thinker Radar inbox updated ✨")
                    else:
                        tooltip("AI 思维卡片已生成 ✨" if zh_now else "AI Mind Card ready ✨")
                    if getattr(mw, "state", "") == "deckBrowser":
                        try:
                            mw.deckBrowser.refresh()
                        except Exception:
                            pass
                else:
                    tooltip(
                        f"AI 卡片生成失败：{str(msg)[:80]}"
                        if zh_now
                        else f"AI Mind Card failed: {str(msg)[:80]}"
                    )
            started, reason = ai_mind_studio.trigger_ai_card_async(
                topic_now, addon_settings, zh=zh_now, on_done=_on_mind_ai, force=True
            )
            if not started and reason == "in_flight":
                tooltip("AI 卡片正在生成中，请稍候…" if zh_now else "AI Mind Card is already generating...")
        except Exception as e:
            print(f"SynapsePro: mind_ai_gen error: {e}")
        return (True, None)
    if cmd == "synapsepro:gamification_viewer":
        toggle_gamification_sidebar()
        return (True, None)
    # Info button ("i") in the statistics widget — explains every statistic.
    if cmd == "synapsepro:stats_info":
        try:
            statistics_widget.show_statistics_info_dialog(
                parent=mw,
                stats_days=int(addon_settings.get("stats_time_range", 7)),
                chart_days=int(addon_settings.get("stats_consistency_days", 30)),
            )
        except Exception as e:
            print(f"SynapsePro: statistics info dialog error: {e}")
        return (True, None)
    if cmd == "synapsepro:stats_settings":
        try:
            # Return from the QWebEngine pycmd callback before constructing the
            # second web view. This prevents a white modal window on macOS.
            QTimer.singleShot(0, show_statistics_settings_dialog)
        except Exception as e:
            print(f"SynapsePro: could not schedule statistics settings: {e}")
        return (True, None)
    if cmd == "synapsepro:celebration_settings":
        QTimer.singleShot(0, lambda: show_settings_dialog("dashboard", "celebrations"))
        return (True, None)
    # Legacy popup opt-out command remains supported.
    if cmd == "synapsepro:celebrate_optout:1":
        addon_settings["gamification_popups_enabled"] = False
        save_addon_settings()
        return (True, None)
    return handled

# --- Theme Injection (Dynamic) ---
def inject_theme_assets(web_content: WebContent, context: Optional[Any]):
    _ensure_profile_settings_loaded()
    # Only the real learning view, never the editor, previews or answer toolbar.
    from aqt.reviewer import Reviewer
    if isinstance(context, Reviewer):
        try:
            custom_background.inject_reviewer_style(web_content)
        except Exception as error:
            print(f"SynapsePro: study background unavailable: {error}")
    if not addon_settings.get("theme_enabled", True): return
    
    try:
        addon_pkg = mw.addonManager.addonFromModule(__name__)
        if not addon_pkg: return
        
        css_file = addon_settings.get("active_theme", "mygo_partita.css")
        
        if "/" in css_file or "\\" in css_file: 
            css_file = "mygo_partita.css"
        
        local_path = os.path.join(addon_path, 'theme', 'user_files', css_file)
        
        if not os.path.exists(local_path):
            local_path = os.path.join(addon_path, 'theme', 'user_files', 'medical_theme.css')
            css_file = "medical_theme.css"

        if os.path.exists(local_path):
            try:
                _night = bool(mw and mw.pm.night_mode())
            except Exception:
                _night = False
            _custom_bg_on = bool(
                addon_settings.get("custom_background_enabled", False)
                and custom_background.has_image()
                and getattr(mw, "state", "") in custom_background.ACTIVE_STATES
                and not isinstance(context, Reviewer)
            )
            if _custom_bg_on:
                _flash_bg = "transparent"
            elif isinstance(context, Reviewer) and addon_settings.get("mygo_stage_enabled", True):
                _flash_bg = "#0D1018" if _night else "#F2ECE0"
            else:
                _flash_bg = _get_theme_bg_hex(_night)
            _meta_scheme = '<meta name="color-scheme" content="dark">' if _night else ''
            web_content.head = (
                _meta_scheme
                + f"<style id=\"sa-anti-flash\">html,body{{background:{_flash_bg};background-color:{_flash_bg};}}</style>"
                + web_content.head
            )
            web_content.css.append(f"/_addons/{addon_pkg}/theme/user_files/{css_file}?v={int(os.path.getmtime(local_path))}")
            if isinstance(context, DeckBrowser):
                from .dashboard_appearance import dashboard_surface_css, deck_list_width_css
                web_content.head += dashboard_surface_css(
                    addon_settings.get("dashboard_surface_opacity", 100),
                    addon_settings.get("dashboard_glass_enabled", False),
                    addon_settings.get("dashboard_glass_strength", 6),
                    addon_settings.get("dashboard_widget_shadow", 0),
                    enabled=addon_settings.get("dashboard_surface_controls_expanded") is not False,
                )
                web_content.head += deck_list_width_css(addon_settings.get("dashboard_wide_deck_list", True))
                dashboard_class = (
                    ",'synapse-minimal-dashboard'"
                    if addon_settings.get("minimal_dashboard_enabled", False)
                    else ""
                )
                # Prepend so the width-mode class is present before the deck
                # table is parsed and no 860px -> native-width jump is painted.
                web_content.body = (
                    f"<script>document.body.classList.add('deckbrowser'{dashboard_class});</script>"
                    + web_content.body
                )
                if addon_settings.get("deck_counter_colors_enabled", False):
                    counter_defaults = {
                        "new_light": "#0071D3", "learn_light": "#E60012", "due_light": "#00A000",
                        "new_dark": "#4FACFE", "learn_dark": "#FF6B6B", "due_dark": "#63D471",
                    }

                    def counter_color(key: str) -> str:
                        value = addon_settings.get(f"deck_counter_{key}", counter_defaults[key])
                        return value.upper() if _is_valid_hex(value) else counter_defaults[key]

                    # These selectors are deliberately scoped to body.deckbrowser.
                    # The Deck Overview, statistics widget and reviewer therefore
                    # keep their own independent colour semantics.
                    web_content.head += f"""
                    <style id="synapse-deck-counter-colors">
                      body.deckbrowser .new-count {{ color:{counter_color('new_light')} !important; }}
                      body.deckbrowser .learn-count {{ color:{counter_color('learn_light')} !important; }}
                      body.deckbrowser .review-count {{ color:{counter_color('due_light')} !important; }}
                      body.nightMode.deckbrowser .new-count {{ color:{counter_color('new_dark')} !important; }}
                      body.nightMode.deckbrowser .learn-count {{ color:{counter_color('learn_dark')} !important; }}
                      body.nightMode.deckbrowser .review-count {{ color:{counter_color('due_dark')} !important; }}
                    </style>
                    """
            elif isinstance(context, Overview):
                web_content.body = "<script>document.body.classList.add('overview');</script>" + web_content.body
            elif isinstance(context, Reviewer):
                web_content.body = (
                    "<script>document.documentElement.classList.add('mygo-reviewer');"
                    "document.body.classList.add('review');</script>"
                    + web_content.body
                )
            elif isinstance(context, TopToolbar): web_content.body += "<script>document.body.classList.add('top-toolbar');</script>"
            elif isinstance(context, ReviewerBottomBar):
                # 'reviewing' lets solid themes revert this bar to Anki's default
                web_content.body += "<script>document.body.classList.add('bottom-toolbar','reviewing');</script>"
            elif isinstance(context, (DeckBrowserBottomBar, OverviewBottomBar)):
                web_content.body += "<script>document.body.classList.add('bottom-toolbar');</script>"
            # Fallback: some Anki versions pass different context objects for the
            # toolbars, so ALSO detect them from their DOM structure. Inert on
            # every other page.
            web_content.body += (
                "<script>(function(){try{var b=document.body;"
                "if(document.querySelector('.header a#decks, #header a#decks'))"
                "b.classList.add('top-toolbar');"
                "if(document.getElementById('outer')&&!b.classList.contains('deckbrowser')"
                "&&!b.classList.contains('overview'))b.classList.add('bottom-toolbar');"
                + "if(b.classList.contains('top-toolbar')||b.classList.contains('bottom-toolbar')){"
                + "b.classList.toggle('synapse-main-background',"
                + ("true" if not isinstance(context, ReviewerBottomBar) and getattr(mw,"state","") in ("deckBrowser","overview") else "false")
                + ");b.classList.toggle('synapse-background-none',"
                + ("true" if css_file=="none.css" else "false")
                + ");b.classList.toggle('reviewing',"
                + ("true" if isinstance(context, ReviewerBottomBar) or getattr(mw,"state","")=="review" else "false")
                + ");}"
                + "}catch(e){}})();</script>"
            )
            try:
                custom_background.inject_style(
                    web_content,
                    bool(
                        addon_settings.get("custom_background_enabled", False)
                        and custom_background.has_image()
                        and getattr(mw, "state", "") in custom_background.ACTIVE_STATES
                    ),
                )
                if isinstance(context, DeckBrowser):
                    custom_background.inject_glass_backdrop(web_content)
            except Exception as e:
                print(f"SynapsePro: custom background CSS injection failed: {e}")

        if addon_settings.get("mygo_stage_enabled", True):
            try:
                from . import mygo_stage
                from .theme import palette as _mygo_palette
                context_kind = ""
                if isinstance(context, DeckBrowser):
                    context_kind = "deckbrowser"
                elif isinstance(context, Overview):
                    context_kind = "overview"
                elif isinstance(context, Reviewer):
                    context_kind = "review"
                elif isinstance(context, TopToolbar):
                    context_kind = "top_toolbar"
                elif isinstance(context, (ReviewerBottomBar, DeckBrowserBottomBar, OverviewBottomBar)):
                    context_kind = "bottom_toolbar"
                if context_kind:
                    is_night = bool(mw and hasattr(mw, "pm") and mw.pm.night_mode())
                    pal = _mygo_palette(is_night)
                    accent_hex = pal.get("blue_accent", pal.get("blue", "#619971"))
                    accent_bright_hex = pal.get("blue_bright", "#8FD4A4")
                    custom_bg_active = bool(
                        addon_settings.get("custom_background_enabled", False)
                        and custom_background.has_image()
                        and getattr(mw, "state", "") in custom_background.ACTIVE_STATES
                    )
                    web_content.head += mygo_stage.build_stage_head(
                        context_kind, accent_hex, accent_bright_hex, addon_settings, custom_bg_active
                    )
                    stage_script = mygo_stage.build_stage_body_script(
                        context_kind, accent_hex, addon_settings, custom_bg_active
                    )
                    if stage_script:
                        web_content.body += stage_script
                    if context_kind == "review":
                        from . import mygo_fireworks
                        web_content.head += mygo_fireworks.build_reviewer_head(
                            accent_hex, accent_bright_hex, addon_settings
                        )
                        web_content.body += mygo_fireworks.build_reviewer_script(
                            accent_hex, addon_settings
                        )
            except Exception as e:
                print(f"SynapsePro: MyGo Stage injection failed: {e}")

        if isinstance(context, Reviewer) and addon_settings.get("gami_ma_enabled", True) and addon_settings.get("gami_reviewer_hud_enabled", True):
            try:
                from . import reviewer_gamification
                from .theme import palette as _rev_palette
                _rev_night = bool(mw and hasattr(mw, "pm") and mw.pm.night_mode())
                _rev_pal = _rev_palette(_rev_night)
                _rev_acc = _rev_pal.get("blue_accent", _rev_pal.get("blue", "#619971"))
                _rev_acc_b = _rev_pal.get("blue_bright", "#8FD4A4")
                _rev_init = reviewer_gamification.get_initial_hud_payload(
                    mw.col if mw else None, addon_settings, rollover_hour=_rev_rollover_hour()
                )
                web_content.head += reviewer_gamification.build_reviewer_hud_head(
                    _rev_acc, _rev_acc_b, addon_settings
                )
                web_content.body += reviewer_gamification.build_reviewer_hud_script(
                    _rev_init, addon_settings
                )
            except Exception as e:
                print(f"SynapsePro: Reviewer Gamification HUD injection failed: {e}")

    except Exception as e: print(f"SynapsePro: CSS injection error: {e}")

_synapse_tools_menu = None
_export_tools_action = None

_DEFAULT_FLAG_LABELS = {
    "1": "红旗",
    "2": "橙旗",
    "3": "绿旗",
    "4": "蓝旗",
    "5": "粉旗",
    "6": "青旗",
    "7": "紫旗",
}


def _get_flag_label_map() -> dict:
    labels = dict(_DEFAULT_FLAG_LABELS)
    try:
        if mw and getattr(mw, "col", None):
            raw = mw.col.get_config("flagLabels")
            if isinstance(raw, dict):
                for k in ("1", "2", "3", "4", "5", "6", "7"):
                    val = str(raw.get(k, "") or "").strip()
                    if val:
                        labels[k] = val
    except Exception:
        pass
    return labels


def _parse_auto_tags(raw: str) -> list:
    if not raw:
        return []
    seen = set()
    out = []
    for part in re.split(r"[\s,，]+", str(raw).strip()):
        tag = part.strip()
        if tag and tag not in seen:
            seen.add(tag)
            out.append(tag)
    return out


_DECK_OPTIONS_FOCUS_RULER_JS = r"""
(() => {
  if (window.__bjDeckOptBound) return;
  window.__bjDeckOptBound = true;
  if (typeof $deckOptions === "undefined") return;
  const FLAG_ITEMS = Array.isArray(window.__bjFlagItems) ? window.__bjFlagItems : [];
  const DECK_CTX = (window.__bjDeckCtx && typeof window.__bjDeckCtx === "object") ? window.__bjDeckCtx : {};
  const escHtml = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const flagOptionsHtml = FLAG_ITEMS.map((it) => (
    `<option value="flag:${escHtml(it.id)}">Flag · ${escHtml(it.label)}</option>`
  )).join("");
  const deckLabel = DECK_CTX.deckName ? `Deck: ${escHtml(DECK_CTX.deckName)}` : "Saved per deck preset";
  $deckOptions.then((options) => {
    if (!options || !options.addHtmlAddon || !options.auxData) return;
    const auxStore = (typeof options.auxData === "function") ? options.auxData() : options.auxData;
    if (!auxStore || typeof auxStore.subscribe !== "function") return;
    const html = `
      <div id="bj-focus-ruler-opts" class="mt-3 pt-2" style="border-top:1px solid var(--border, rgba(128,128,128,0.22));">
        <div class="d-flex align-items-baseline justify-content-between mb-2">
          <h3 style="font-size:1.05rem;margin:0;font-weight:600;">Flow Ruler · Focus Pace</h3>
          <span style="font-size:0.78rem;opacity:0.7;">${deckLabel}</span>
        </div>
        <div class="row g-2 align-items-center mb-2">
          <label class="col-6 col-form-label" for="bjAutoAlert">Gentle alert chime (sec)</label>
          <div class="col-6">
            <input id="bjAutoAlert" type="number" min="0" max="3600" step="1" class="form-control form-control-sm" />
          </div>
        </div>
        <div class="row g-2 align-items-center mb-2">
          <label class="col-6 col-form-label" for="bjAutoAnswer">Auto-reveal answer (sec)</label>
          <div class="col-6">
            <input id="bjAutoAnswer" type="number" min="0" max="3600" step="1" class="form-control form-control-sm" />
          </div>
        </div>
        <div class="row g-2 align-items-center mb-2">
          <label class="col-6 col-form-label" for="bjAutoAgain">Auto action (sec)</label>
          <div class="col-6">
            <input id="bjAutoAgain" type="number" min="0" max="3600" step="1" class="form-control form-control-sm" />
          </div>
        </div>
        <div class="row g-2 align-items-center mb-2">
          <label class="col-6 col-form-label" for="bjAutoAction">Action</label>
          <div class="col-6">
            <select id="bjAutoAction" class="form-select form-select-sm">
              <option value="again">Again</option>
              <option value="good">Good</option>
              <option value="bury">Bury</option>
              ${flagOptionsHtml}
              <option value="tag">Custom tag…</option>
            </select>
          </div>
        </div>
        <div class="row g-2 align-items-center mb-2" id="bjAutoTagRow" style="display:none;">
          <label class="col-6 col-form-label" for="bjAutoTag">Custom tag(s)</label>
          <div class="col-6">
            <input id="bjAutoTag" type="text" class="form-control form-control-sm" placeholder="Space-separated, e.g. review split" />
          </div>
        </div>
        <div class="form-check mb-1">
          <input id="bjAutoSkip" type="checkbox" class="form-check-input" />
          <label class="form-check-label" for="bjAutoSkip">Trigger on question side (without waiting to flip)</label>
        </div>
        <div class="form-check mb-2" id="bjAutoRevealOnActionRow" style="display:none;">
          <input id="bjAutoRevealOnAction" type="checkbox" class="form-check-input" />
          <label class="form-check-label" for="bjAutoRevealOnAction">Also reveal answer when auto-flag/tag fires</label>
        </div>
        <div class="d-flex flex-wrap gap-2 mt-2 mb-2">
          <button type="button" id="bjApplySubdecks" class="btn btn-sm btn-outline-secondary">Save &amp; apply to deck + subdecks</button>
          <button type="button" id="bjApplyAllPresets" class="btn btn-sm btn-outline-secondary">Apply to all presets</button>
        </div>
        <div id="bjDconfStatus" style="font-size:0.78rem;color:#3b7a57;min-height:1.1em;margin-bottom:4px;"></div>
        <p class="mb-0" style="font-size:0.78rem;opacity:0.72;line-height:1.5;">
          Set 0 to disable. Works out of the box with the built-in <b>Study Atelier</b> template (Settings → General → Import Template &amp; Sample).
        </p>
      </div>
    `;
    options.addHtmlAddon(html, () => {
      const bind = () => {
        const root = document.getElementById("bj-focus-ruler-opts");
        if (!root || root.dataset.bjBound) return;
        const alertEl = document.getElementById("bjAutoAlert");
        const answerEl = document.getElementById("bjAutoAnswer");
        const againEl = document.getElementById("bjAutoAgain");
        const actionEl = document.getElementById("bjAutoAction");
        const tagRowEl = document.getElementById("bjAutoTagRow");
        const tagEl = document.getElementById("bjAutoTag");
        const skipEl = document.getElementById("bjAutoSkip");
        const revealOnActRow = document.getElementById("bjAutoRevealOnActionRow");
        const revealOnActEl = document.getElementById("bjAutoRevealOnAction");
        const subBtn = document.getElementById("bjApplySubdecks");
        const allBtn = document.getElementById("bjApplyAllPresets");
        const statusEl = document.getElementById("bjDconfStatus");
        if (!alertEl || !answerEl || !againEl || !actionEl || !tagRowEl || !tagEl || !skipEl) return;
        root.dataset.bjBound = "1";

        const clampInt = (v) => {
          const n = Math.floor(Number(v));
          if (!Number.isFinite(n) || n < 0) return 0;
          return Math.min(3600, n);
        };
        const currentPayload = () => ({
          autoAlert: clampInt(alertEl.value),
          autoAnswer: clampInt(answerEl.value),
          autoAgain: clampInt(againEl.value),
          autoAction: actionEl.value,
          autoTag: String(tagEl.value || "").trim(),
          autoSkip: Boolean(skipEl.checked),
          autoRevealOnAction: Boolean(revealOnActEl && revealOnActEl.checked),
          deckId: DECK_CTX.deckId || 0,
        });
        const syncTagRow = () => {
          const act = actionEl.value;
          tagRowEl.style.display = act === "tag" ? "" : "none";
          if (revealOnActRow) {
            revealOnActRow.style.display = (act === "tag" || act.startsWith("flag:")) ? "" : "none";
          }
        };
        const ensureOptionExists = (val) => {
          if (!val) return "again";
          const hit = Array.from(actionEl.options).some((o) => o.value === val);
          return hit ? val : "again";
        };
        const syncFromStore = (d) => {
          const obj = d && typeof d === "object" ? d : {};
          const setIfChanged = (el, val) => {
            if (document.activeElement !== el) el.value = String(val);
          };
          setIfChanged(alertEl, clampInt(obj.autoAlert));
          setIfChanged(answerEl, clampInt(obj.autoAnswer));
          setIfChanged(againEl, clampInt(obj.autoAgain));
          actionEl.value = ensureOptionExists(String(obj.autoAction || "again").toLowerCase());
          setIfChanged(tagEl, String(obj.autoTag || ""));
          skipEl.checked = Boolean(obj.autoSkip);
          if (revealOnActEl) revealOnActEl.checked = Boolean(obj.autoRevealOnAction);
          syncTagRow();
        };
        const writeBack = () => {
          syncTagRow();
          const p = currentPayload();
          if (typeof auxStore.update === "function") {
            auxStore.update((d) => ({
              ...(d && typeof d === "object" ? d : {}),
              autoAlert: p.autoAlert,
              autoAnswer: p.autoAnswer,
              autoAgain: p.autoAgain,
              autoAction: p.autoAction,
              autoTag: p.autoTag,
              autoSkip: p.autoSkip,
              autoRevealOnAction: p.autoRevealOnAction,
            }));
          }
        };
        window.__bjDconfDone = (msg) => {
          if (statusEl) statusEl.textContent = String(msg || "");
        };
        const sendScope = (scope) => {
          try { writeBack(); } catch (_e) {}
          if (statusEl) statusEl.textContent = "Saving…";
          if (typeof pycmd === "function") {
            pycmd("bjfocus_dconf:" + scope + ":" + JSON.stringify(currentPayload()));
          } else if (statusEl) {
            statusEl.textContent = "Anki save bridge unavailable";
          }
        };
        if (subBtn) subBtn.addEventListener("click", () => sendScope("subdecks"));
        if (allBtn) allBtn.addEventListener("click", () => sendScope("all"));
        auxStore.subscribe(syncFromStore);
        [alertEl, answerEl, againEl, tagEl].forEach((el) => {
          el.addEventListener("input", writeBack);
          el.addEventListener("change", writeBack);
        });
        actionEl.addEventListener("change", writeBack);
        skipEl.addEventListener("change", writeBack);
        if (revealOnActEl) revealOnActEl.addEventListener("change", writeBack);
      };
      setTimeout(bind, 0);
      setTimeout(bind, 120);
      return bind;
    });
  });
})();
"""


def _apply_focus_ruler_dconf_scope(col, scope: str, payload: dict) -> list:
    def _clamp(v) -> int:
        try:
            return max(0, min(3600, int(v or 0)))
        except Exception:
            return 0

    fields = {
        "autoAlert": _clamp(payload.get("autoAlert")),
        "autoAnswer": _clamp(payload.get("autoAnswer")),
        "autoAgain": _clamp(payload.get("autoAgain")),
        "autoAction": str(payload.get("autoAction", "again") or "again").lower(),
        "autoTag": str(payload.get("autoTag", "") or "").strip(),
        "autoSkip": bool(payload.get("autoSkip", False)),
        "autoRevealOnAction": bool(payload.get("autoRevealOnAction", False)),
    }
    target_ids = set()
    if scope == "all":
        for dc in col.decks.all_config():
            target_ids.add(dc["id"])
    else:
        did = int(payload.get("deckId") or 0)
        root_deck = col.decks.get(did) if did else None
        if root_deck:
            root_name = root_deck["name"]
            for d in col.decks.all_names_and_ids():
                if d.name == root_name or d.name.startswith(root_name + "::"):
                    dk = col.decks.get(d.id)
                    if dk and not dk.get("dyn") and dk.get("conf"):
                        target_ids.add(dk["conf"])
            if not root_deck.get("dyn") and root_deck.get("conf"):
                target_ids.add(root_deck["conf"])
    names = []
    for cid in sorted(target_ids):
        dc = col.decks.get_config(cid)
        if not isinstance(dc, dict):
            continue
        for k, v in fields.items():
            dc[k] = v
        col.decks.save(dc)
        names.append(str(dc.get("name", cid)))
    return names


def _handle_focus_ruler_dconf_apply(rest: str, context) -> None:
    if not mw or not getattr(mw, "col", None):
        return
    scope, _sep, raw_json = rest.partition(":")
    if scope not in ("subdecks", "all") or not raw_json:
        return
    payload = json.loads(raw_json)
    deck = getattr(context, "_deck", None)
    if not payload.get("deckId") and isinstance(deck, dict):
        payload["deckId"] = int(deck.get("id") or 0)
    names = _apply_focus_ruler_dconf_scope(mw.col, scope, payload)
    msg = (
        f"Synced to {len(names)} preset(s): {', '.join(names)}"
        if names
        else "No matching deck presets found"
    )
    tooltip(f"Flow Ruler: {msg}", period=3500)
    web = getattr(context, "web", None)
    if web is not None:
        web.eval(f"window.__bjDconfDone && window.__bjDconfDone({json.dumps(msg, ensure_ascii=False)});")


def _on_deck_options_did_load(deck_options_dialog) -> None:
    web = getattr(deck_options_dialog, "web", None)
    if web is None:
        return
    try:
        labels = _get_flag_label_map()
        items = [{"id": k, "label": labels[k]} for k in ("1", "2", "3", "4", "5", "6", "7")]
        deck = getattr(deck_options_dialog, "_deck", None)
        ctx = {
            "deckId": int(deck.get("id") or 0) if isinstance(deck, dict) else 0,
            "deckName": str(deck.get("name") or "") if isinstance(deck, dict) else "",
        }
        web.eval(
            f"window.__bjFlagItems = {json.dumps(items, ensure_ascii=False)};\n"
            f"window.__bjDeckCtx = {json.dumps(ctx, ensure_ascii=False)};\n"
            f"{_DECK_OPTIONS_FOCUS_RULER_JS}"
        )
    except Exception as e:
        print(f"SynapsePro: deck options focus ruler injection error: {e}")


def _run_export_mode(mode: str):
    try:
        from . import export_notes
        fn = {
            "deck": export_notes.export_by_deck,
            "tag": export_notes.export_by_tag,
            "date": export_notes.export_by_date,
            "schedules": export_notes.export_by_schedules,
        }.get(mode)
        if fn:
            fn(addon_settings)
    except Exception as e:
        print(f"SynapsePro: export notes ({mode}) error: {e}")


def _on_browser_menus_export(browser):
    try:
        notes_menu = getattr(getattr(browser, "form", None), "menu_Notes", None)
        if notes_menu is None:
            return
        notes_menu.addSeparator()
        sub = notes_menu.addMenu("Export Notes")
        sub.addAction("By Deck", lambda: _run_export_mode("deck"))
        sub.addAction("By Tag", lambda: _run_export_mode("tag"))
        sub.addAction("By Date", lambda: _run_export_mode("date"))
        sub.addAction("By Schedules", lambda: _run_export_mode("schedules"))
    except Exception as e:
        print(f"SynapsePro: browser export menu error: {e}")


def _add_menus():
    global _synapse_tools_menu, _export_tools_action
    if not mw or not hasattr(mw, 'form'): return
    # This hook fires on every profile_did_open. mw (and its Tools menu) persist
    # across profile switches, so remove any previously added menu first to
    # avoid a second identical "SynapsePro" entry stacking up.
    if _synapse_tools_menu is not None:
        try:
            _act = _synapse_tools_menu.menuAction() if hasattr(_synapse_tools_menu, "menuAction") else _synapse_tools_menu
            mw.form.menuTools.removeAction(_act)
        except Exception:
            pass
        _synapse_tools_menu = None
    if _export_tools_action is not None:
        try:
            _exp_act = _export_tools_action.menuAction() if hasattr(_export_tools_action, "menuAction") else _export_tools_action
            mw.form.menuTools.removeAction(_exp_act)
        except Exception:
            pass
        _export_tools_action = None
    from . import developer_console
    if developer_console.enabled:
        m = mw.form.menuTools.addMenu("Study Atelier")
        _synapse_tools_menu = m
        m.addAction(_("Settings..."), show_settings_dialog)
        m.addSeparator()
        m.addAction(_("Developer console"), lambda: developer_console.open_console())
    else:
        _synapse_tools_menu = mw.form.menuTools.addAction("Study Atelier", show_settings_dialog)
    exp_menu = mw.form.menuTools.addMenu("Export Notes")
    _export_tools_action = exp_menu
    exp_menu.addAction("By Deck", lambda: _run_export_mode("deck"))
    exp_menu.addAction("By Tag", lambda: _run_export_mode("tag"))
    exp_menu.addAction("By Date", lambda: _run_export_mode("date"))
    exp_menu.addAction("By Schedules", lambda: _run_export_mode("schedules"))

def on_gamification_collection_change(changes, _handler=None):
    """Refresh custom streaks after adding, deleting or importing cards."""
    if not getattr(changes, "card", False) or not gamification_manager:
        return
    if not gamification_manager.data.get("streak_rules", {}).get("allowCards"):
        return
    gamification_manager._streak_cache = None
    if gamification_sidebar and gamification_sidebar.isVisible():
        gamification_sidebar.update_display()


def _rev_rollover_hour() -> int:
    try:
        if gamification_manager and hasattr(gamification_manager, "_get_rollover_hour"):
            return int(gamification_manager._get_rollover_hour())
        if mw and getattr(mw, "col", None):
            return int(mw.col.conf.get("rollover", 4) or 4)
    except Exception:
        pass
    return 4


def _extract_focus_ruler_cfg(card, side: str) -> dict:
    try:
        if not mw or not getattr(mw, "col", None) or not card:
            return {"side": side}
        did = getattr(card, "odid", 0) or getattr(card, "did", 0)
        decks = mw.col.decks
        if hasattr(decks, "config_dict_for_deck_id"):
            dconf = decks.config_dict_for_deck_id(did)
        else:
            dconf = decks.conf_for_did(did)
        if not isinstance(dconf, dict):
            return {"side": side}
        action = str(dconf.get("autoAction", "again") or "again").lower()
        auto_tag = str(dconf.get("autoTag", "") or "").strip()
        return {
            "side": side,
            "alertSec": max(0, int(dconf.get("autoAlert", 0) or 0)),
            "revealSec": max(0, int(dconf.get("autoAnswer", 0) or 0)),
            "autoAgainSec": max(0, int(dconf.get("autoAgain", 0) or 0)),
            "autoAction": action,
            "autoTag": auto_tag,
            "autoSkip": bool(dconf.get("autoSkip", False)),
            "autoRevealOnAction": bool(dconf.get("autoRevealOnAction", False)),
        }
    except Exception:
        return {"side": side}


def _push_focus_ruler_cfg(card, side: str) -> None:
    reviewer = getattr(mw, "reviewer", None)
    web = getattr(reviewer, "web", None) if reviewer else None
    if not web:
        return
    payload = json.dumps(_extract_focus_ruler_cfg(card, side))
    web.eval(
        f"window.__bjPendingFocusCfg = {payload};"
        f"if (window.__bjSetFocusCfg) window.__bjSetFocusCfg({payload});"
    )


def _handle_focus_ruler_action(reviewer) -> None:
    card = getattr(reviewer, "card", None)
    if not card or not mw or not getattr(mw, "col", None):
        return
    cfg = _extract_focus_ruler_cfg(card, "back")
    action = str(cfg.get("autoAction", "again") or "again").lower()
    if action == "again":
        if reviewer.state == "question":
            reviewer._showAnswer()
        reviewer._answerCard(1)
    elif action == "good":
        if reviewer.state == "question":
            reviewer._showAnswer()
        reviewer._answerCard(reviewer._defaultEase())
    elif action == "bury":
        reviewer.onBuryCard()
    elif action.startswith("flag:"):
        try:
            flag_num = int(action.split(":", 1)[1].strip())
        except ValueError:
            return
        if not (1 <= flag_num <= 7):
            return
        if card.user_flag() != flag_num:
            mw.col.set_user_flag_for_cards(flag_num, [card.id])
            card.load()
            if hasattr(reviewer, "_update_flag_icon"):
                reviewer._update_flag_icon()
        lbl = _get_flag_label_map().get(str(flag_num), f"Flag {flag_num}")
        tooltip(f"Flow Ruler: Flagged as {lbl}", period=2200)
    elif action == "tag":
        tags = _parse_auto_tags(cfg.get("autoTag", ""))
        if not tags:
            return
        note = card.note()
        added = []
        for t in tags:
            if not note.has_tag(t):
                note.add_tag(t)
                added.append(t)
        if added:
            mw.col.update_note(note)
            tooltip(f"Flow Ruler: Added tag(s) {' '.join(added)}", period=2200)


def _on_focus_dialog_open(*_args, **_kwargs) -> None:
    reviewer = getattr(mw, "reviewer", None)
    web = getattr(reviewer, "web", None) if reviewer else None
    if web and getattr(mw, "state", "") in ("review", "resetRequired"):
        web.eval("if (window.__bjPauseTimer) window.__bjPauseTimer('dialog');")


def _on_reviewer_show_question(card):
    try:
        from . import reviewer_gamification
        reviewer_gamification.on_show_question(getattr(mw, "reviewer", None), card, addon_settings)
    except Exception as e:
        print(f"SynapsePro: reviewer show question HUD error: {e}")
    try:
        _push_focus_ruler_cfg(card, "front")
    except Exception as e:
        print(f"SynapsePro: focus ruler question push error: {e}")


def _on_reviewer_show_answer(card):
    try:
        _push_focus_ruler_cfg(card, "back")
    except Exception as e:
        print(f"SynapsePro: focus ruler answer push error: {e}")


def _on_mygo_reviewer_answer(reviewer, card, ease):
    rev_event = {}
    try:
        from . import reviewer_gamification
        rev_event = reviewer_gamification.on_answer_card(
            reviewer, card, ease, addon_settings, rollover_hour=_rev_rollover_hour()
        )
    except Exception as e:
        print(f"SynapsePro: reviewer gamification answer error: {e}")
    if rev_event.get("suppress_celebration"):
        return
    try:
        from . import mygo_fireworks
        mygo_fireworks.on_answer_card(reviewer, card, ease, addon_settings)
    except Exception as e:
        print(f"SynapsePro: reviewer fireworks error: {e}")


# --- Init Hooks ---
if modules_loaded and mw and gui_hooks:
    if hasattr(gui_hooks, "operation_did_execute"):
        gui_hooks.operation_did_execute.append(on_gamification_collection_change)
    if hasattr(gui_hooks, "reviewer_did_show_question"):
        gui_hooks.reviewer_did_show_question.append(_on_reviewer_show_question)
    if hasattr(gui_hooks, "reviewer_did_show_answer"):
        gui_hooks.reviewer_did_show_answer.append(_on_reviewer_show_answer)
    if hasattr(gui_hooks, "dialog_manager_did_open_dialog"):
        gui_hooks.dialog_manager_did_open_dialog.append(_on_focus_dialog_open)
    if hasattr(gui_hooks, "deck_options_did_load"):
        gui_hooks.deck_options_did_load.append(_on_deck_options_did_load)
    if hasattr(gui_hooks, "reviewer_did_answer_card"):
        gui_hooks.reviewer_did_answer_card.append(_on_mygo_reviewer_answer)
    if hasattr(gui_hooks, "browser_menus_did_init"):
        gui_hooks.browser_menus_did_init.append(_on_browser_menus_export)
    gui_hooks.profile_did_open.append(on_profile_open)
    gui_hooks.profile_will_close.append(on_profile_close)
    gui_hooks.deck_browser_will_render_content.append(render_all_deck_browser_widgets)
    gui_hooks.webview_did_receive_js_message.append(webview_did_receive_js_message)
    gui_hooks.profile_did_open.append(_add_menus)
    if hasattr(gui_hooks, "state_will_change"):
        gui_hooks.state_will_change.append(on_state_will_change)
    gui_hooks.state_did_change.append(on_state_change)
    try:
        from anki.hooks import wrap as _anki_wrap
        from aqt.webview import AnkiWebView as _AnkiWebView
        def _sa_after_std_html(self, *args, **kwargs):
            if mw and self in (
                getattr(mw, "web", None),
                getattr(mw, "bottomWeb", None),
                getattr(getattr(mw, "toolbar", None), "web", None),
            ):
                _sync_webview_bg_colors()
        _AnkiWebView.stdHtml = _anki_wrap(_AnkiWebView.stdHtml, _sa_after_std_html, "after")
    except Exception:
        pass
    if hasattr(gui_hooks, "top_toolbar_did_init_links"):
        gui_hooks.top_toolbar_did_init_links.append(
            _add_launcher_toggle_to_top_toolbar
        )
    mw.addonManager.setWebExports(__name__, r"(theme/user_files/.+\.css|web_notebook/.+|media/.+)$") # Allow css, notebook AND media files
    gui_hooks.webview_will_set_content.append(inject_theme_assets)
    if hasattr(gui_hooks, "webview_did_inject_style_into_page"):
        gui_hooks.webview_did_inject_style_into_page.append(
            custom_background.on_internal_page_styled
        )
    
    if hasattr(gui_hooks, "theme_did_change"):
        gui_hooks.theme_did_change.append(on_theme_changed)
    if hasattr(gui_hooks, "sync_did_finish"):
        gui_hooks.sync_did_finish.append(on_sync_finished)
    try:
        from . import enhanced_deck_tree
        enhanced_deck_tree.install(lambda: addon_settings)
    except Exception as e:
        print(f"SynapsePro: enhanced deck tree hook failed: {e}")
    try:
        from . import review_power_tools
        review_power_tools.install(lambda: addon_settings)
    except Exception as e:
        print(f"SynapsePro: review power tools hook failed: {e}")

    print(f"SynapsePro1 loaded.")
