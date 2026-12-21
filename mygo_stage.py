# -*- coding: utf-8 -*-
"""
Study Atelier × MyGo Stage Engine
==================================

GPU WebGL domain-warped FBM volumetric fog (with guaranteed 2D canvas
fallback), glinting rising dust sparks, Liquid Optical Glass, live
system-audio bass reactivity, and an editorial Day/Night Reviewer Sanctuary.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})$")


def is_zh_lang(settings: Dict[str, Any] | None = None) -> bool:
    """Resolve UI language strictly from the add-on's main language setting."""
    lang = str((settings or {}).get("language", "auto") or "auto").strip().lower()
    if lang == "auto":
        try:
            from . import locales
            eff = str(locales.get_effective_language() or "").strip().lower()
            return eff.startswith("zh")
        except Exception:
            return False
    return lang.startswith("zh")


def _parse_hex_rgb(hex_color: str, fallback: tuple[int, int, int] = (97, 153, 113)) -> tuple[int, int, int]:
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


def build_stage_head(
    context_kind: str,
    accent_hex: str,
    accent_bright_hex: str,
    settings: Dict[str, Any],
    custom_bg_active: bool = False,
) -> str:
    """Return <style> block tailored to *context_kind*."""
    if not settings.get("mygo_stage_enabled", True):
        return ""

    accent = _safe_hex(accent_hex, "#619971")
    accent_bright = _safe_hex(accent_bright_hex, "#8FD4A4")
    r, g, b = _parse_hex_rgb(accent)
    br, bg_c, bb = _parse_hex_rgb(accent_bright)

    glass_enabled = bool(settings.get("mygo_glass_enabled", True))
    smoke_enabled = bool(settings.get("mygo_smoke_enabled", True))

    if context_kind == "review":
        return f"""<style id="synapse-mygo-stage-css">
/* Full-bleed Day/Night Reviewer Sanctuary anchored on html.mygo-reviewer
   (survives Anki reviewer.js resetting document.body.className) */
html.mygo-reviewer {{
  --mygo-accent: {accent};
  --mygo-accent-bright: {accent_bright};
  --mygo-bass: 0;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}}
/* Day Mode: warm eye-friendly Xuan paper filling the entire viewport */
html.mygo-reviewer:not(.night-mode),
html.mygo-reviewer:not(.night-mode):not(:has(body.nightMode)):not(:has(body.night_mode)) {{
  background-color: #F2ECE0 !important;
  color: #1E201C;
}}
/* Night Mode: velvety deep night sky across the whole screen */
html.mygo-reviewer.night-mode,
html.mygo-reviewer:has(body.nightMode),
html.mygo-reviewer:has(body.night_mode) {{
  background-color: #0D1018 !important;
  color: #EDE9DF;
}}
/* Transparent body & .card so card templates never paint a white wall over the full-bleed canvas */
html.mygo-reviewer body,
html.mygo-reviewer body.card {{
  background: transparent !important;
  background-color: transparent !important;
  background-image: none !important;
  margin: 0 !important;
  padding: 40px 36px 40px !important;
  min-height: 100vh;
  box-sizing: border-box;
}}
html.mygo-reviewer:not(.night-mode) body:not(.nightMode):not(.night_mode),
html.mygo-reviewer:not(.night-mode) body.card:not(.nightMode):not(.night_mode) {{
  color: #1E201C;
}}
html.mygo-reviewer.night-mode body,
html.mygo-reviewer.night-mode body.card,
html.mygo-reviewer body.nightMode,
html.mygo-reviewer body.night_mode {{
  color: #EDE9DF;
}}
/* Keep #qa completely full-width, un-shrunk, transparent & borderless */
html.mygo-reviewer #qa {{
  position: relative;
  z-index: 1;
  max-width: none !important;
  width: auto !important;
  margin: 0 !important;
  padding: 0 !important;
  background: transparent !important;
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
}}
/* Full-viewport atmospheric fog / paper texture / starlight canvas behind cards */
#mygo-review-canvas {{
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  pointer-events: none;
  z-index: 0;
  display: block;
}}
html.mygo-reviewer #qa hr,
html.mygo-reviewer #qa hr#answer {{
  border: none !important;
  height: 1px !important;
  margin: 22px 0 !important;
  background: linear-gradient(90deg, transparent 0%, rgba(130, 125, 114, 0.34) 22%, rgba({r}, {g}, {b}, 0.44) 50%, rgba(130, 125, 114, 0.34) 78%, transparent 100%) !important;
}}
html.mygo-reviewer.night-mode #qa hr,
html.mygo-reviewer.night-mode #qa hr#answer,
html.mygo-reviewer body.nightMode #qa hr,
html.mygo-reviewer body.nightMode #qa hr#answer,
html.mygo-reviewer body.night_mode #qa hr,
html.mygo-reviewer body.night_mode #qa hr#answer {{
  background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.14) 22%, rgba({br}, {bg_c}, {bb}, 0.48) 50%, rgba(255, 255, 255, 0.14) 78%, transparent 100%) !important;
}}
@media (max-width: 680px) {{
  html.mygo-reviewer body {{ padding: 30px 16px 28px !important; }}
}}
@media (max-height: 760px) {{
  html.mygo-reviewer body,
  html.mygo-reviewer body.card {{ padding: 20px 26px 26px !important; }}
  html.mygo-reviewer #qa hr,
  html.mygo-reviewer #qa hr#answer {{ margin: 16px 0 !important; }}
}}
html.sp-resizing * {{
  backdrop-filter: none !important;
  -webkit-backdrop-filter: none !important;
  transition: none !important;
}}
</style>"""

    if context_kind == "top_toolbar":
        return f"""<style id="synapse-mygo-stage-css">
:root {{
  --mygo-accent: {accent};
  --mygo-accent-bright: {accent_bright};
}}
html, body {{
  -webkit-font-smoothing: antialiased;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Segoe UI", Roboto, sans-serif;
}}
html:has(body.top-toolbar:not(.nightMode):not(.night_mode)):not(.night-mode),
html:not(.night-mode) body.top-toolbar:not(.nightMode):not(.night_mode) {{
  background: #E4DFD4 !important;
}}
html.night-mode:has(body.top-toolbar),
html:has(body.top-toolbar.nightMode),
html:has(body.top-toolbar.night_mode),
html.night-mode body.top-toolbar,
body.top-toolbar.nightMode,
body.top-toolbar.night_mode {{
  background: #0B0D14 !important;
}}
html:has(body.top-toolbar.reviewing:not(.nightMode):not(.night_mode)):not(.night-mode),
html:not(.night-mode) body.top-toolbar.reviewing:not(.nightMode):not(.night_mode) {{
  background: #F2ECE0 !important;
}}
html.night-mode:has(body.top-toolbar.reviewing),
html:has(body.top-toolbar.reviewing.nightMode),
html:has(body.top-toolbar.reviewing.night_mode),
html.night-mode body.top-toolbar.reviewing,
body.top-toolbar.reviewing.nightMode,
body.top-toolbar.reviewing.night_mode {{
  background: #0D1018 !important;
}}
body.top-toolbar,
body.fancy.top-toolbar {{
  margin-bottom: 0 !important;
  padding: 4px 0 4px !important;
}}
body.top-toolbar .header,
body.fancy.top-toolbar .header,
body.top-toolbar #header {{
  border-bottom: none !important;
  background: transparent !important;
  padding-top: 2px !important;
}}
body.top-toolbar .header .toolbar,
body.fancy.top-toolbar .header .toolbar,
body.fancy:not(.flat).top-toolbar .header .toolbar,
body.top-toolbar .toolbar {{
  background: rgba(252, 250, 245, 0.74) !important;
  backdrop-filter: blur(22px) saturate(165%) !important;
  -webkit-backdrop-filter: blur(22px) saturate(165%) !important;
  border: 1px solid rgba(255, 255, 255, 0.78) !important;
  border-radius: 14px !important;
  padding: 3px 6px !important;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.92),
    0 6px 18px -6px rgba(38, 42, 36, 0.14) !important;
}}
html.night-mode body.top-toolbar .header .toolbar,
html.night-mode body.fancy.top-toolbar .header .toolbar,
body.nightMode.top-toolbar .header .toolbar,
body.night_mode.top-toolbar .header .toolbar,
body.fancy.nightMode.top-toolbar .header .toolbar,
body.fancy:not(.flat).nightMode.top-toolbar .header .toolbar {{
  background: rgba(20, 23, 32, 0.76) !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 8px 24px -6px rgba(0, 0, 0, 0.60) !important;
}}
body.top-toolbar .hitem,
body.fancy.top-toolbar .hitem,
body.fancy:not(.flat).top-toolbar .hitem {{
  -webkit-appearance: none !important;
  appearance: none !important;
  background: transparent !important;
  border: 1px solid transparent !important;
  border-radius: 10px !important;
  padding: 5px 12px !important;
  margin: 0 1px !important;
  font-weight: 600 !important;
  letter-spacing: -0.01em !important;
  text-decoration: none !important;
  color: #2A2C28 !important;
  box-shadow: none !important;
  transition: background-color 0.16s ease, color 0.16s ease, border-color 0.16s ease !important;
}}
html.night-mode body.top-toolbar .hitem,
body.nightMode.top-toolbar .hitem,
body.night_mode.top-toolbar .hitem,
body.fancy.nightMode.top-toolbar .hitem,
body.fancy:not(.flat).nightMode.top-toolbar .hitem {{
  color: #E3E1DA !important;
}}
body.top-toolbar .hitem:hover,
body.fancy.top-toolbar .hitem:hover,
body.fancy:not(.flat).top-toolbar .hitem:hover {{
  background: rgba({r}, {g}, {b}, 0.14) !important;
  border-color: rgba({r}, {g}, {b}, 0.28) !important;
  color: {accent} !important;
  text-decoration: none !important;
}}
html.night-mode body.top-toolbar .hitem:hover,
body.nightMode.top-toolbar .hitem:hover,
body.night_mode.top-toolbar .hitem:hover,
body.fancy.nightMode.top-toolbar .hitem:hover,
body.fancy:not(.flat).nightMode.top-toolbar .hitem:hover {{
  background: rgba({br}, {bg_c}, {bb}, 0.18) !important;
  border-color: rgba({br}, {bg_c}, {bb}, 0.34) !important;
  color: {accent_bright} !important;
}}
</style>"""

    if context_kind == "bottom_toolbar":
        return f"""<style id="synapse-mygo-stage-css">
:root {{
  --mygo-accent: {accent};
  --mygo-accent-bright: {accent_bright};
}}
html, body {{
  -webkit-font-smoothing: antialiased;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Segoe UI", Roboto, sans-serif;
}}
html:has(body.bottom-toolbar:not(.nightMode):not(.night_mode)):not(.night-mode),
html:not(.night-mode) body.bottom-toolbar:not(.nightMode):not(.night_mode) {{
  background: #F2ECE0 !important;
}}
html.night-mode:has(body.bottom-toolbar),
html:has(body.bottom-toolbar.nightMode),
html:has(body.bottom-toolbar.night_mode),
html.night-mode body.bottom-toolbar,
body.bottom-toolbar.nightMode,
body.bottom-toolbar.night_mode {{
  background: #0D1018 !important;
}}
body.bottom-toolbar #outer {{
  background: transparent !important;
  border-top: 1px solid rgba(140, 134, 120, 0.18) !important;
  padding: 4px 12px 6px !important;
}}
html.night-mode body.bottom-toolbar #outer,
body.nightMode.bottom-toolbar #outer,
body.night_mode.bottom-toolbar #outer {{
  border-top: 1px solid rgba(255, 255, 255, 0.08) !important;
}}
body.bottom-toolbar button,
body.bottom-toolbar .btn {{
  -webkit-appearance: none !important;
  appearance: none !important;
  min-width: 72px;
  padding: 6px 15px !important;
  margin: 4px 5px !important;
  border-radius: 11px !important;
  font-family: inherit !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  cursor: pointer;
  background: rgba(248, 245, 238, 0.84) !important;
  color: #1F211E !important;
  border: 1px solid rgba(154, 146, 130, 0.36) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.90), 0 3px 10px -4px rgba(30, 34, 28, 0.16) !important;
  transition: transform 0.14s cubic-bezier(0.22, 1, 0.36, 1), background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease !important;
}}
html.night-mode body.bottom-toolbar button,
html.night-mode body.bottom-toolbar .btn,
body.nightMode.bottom-toolbar button,
body.night_mode.bottom-toolbar button,
body.nightMode.bottom-toolbar .btn,
body.night_mode.bottom-toolbar .btn {{
  background: rgba(24, 27, 36, 0.86) !important;
  color: #ECEBE6 !important;
  border: 1px solid rgba(255, 255, 255, 0.12) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 4px 14px -4px rgba(0, 0, 0, 0.55) !important;
}}
body.bottom-toolbar button:hover,
body.bottom-toolbar .btn:hover {{
  transform: translateY(-1px);
  border-color: rgba({r}, {g}, {b}, 0.55) !important;
}}
body.bottom-toolbar button:active,
body.bottom-toolbar .btn:active {{
  transform: scale(0.96);
}}
body.bottom-toolbar .nobold,
body.bottom-toolbar .stattxt {{
  font-size: 11px !important;
  font-weight: 550 !important;
  font-variant-numeric: tabular-nums !important;
  opacity: 0.76;
  top: -5px !important;
}}
body.bottom-toolbar #ansbut {{
  padding: 8px 34px !important;
  background: linear-gradient(145deg, rgba({r}, {g}, {b}, 0.92), {accent}) !important;
  color: #FFFFFF !important;
  border-color: rgba({r}, {g}, {b}, 0.75) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 8px 20px -6px rgba({r}, {g}, {b}, 0.50) !important;
}}
body.bottom-toolbar #ansbut:hover {{
  filter: brightness(1.06);
}}
body.bottom-toolbar button[data-ease="1"],
body.bottom-toolbar #ease1 {{
  background: rgba(217, 99, 91, 0.14) !important;
  border-color: rgba(217, 99, 91, 0.44) !important;
  color: #B44139 !important;
}}
html.night-mode body.bottom-toolbar button[data-ease="1"],
html.night-mode body.bottom-toolbar #ease1,
body.nightMode.bottom-toolbar button[data-ease="1"],
body.night_mode.bottom-toolbar button[data-ease="1"],
body.nightMode.bottom-toolbar #ease1,
body.night_mode.bottom-toolbar #ease1 {{
  background: rgba(217, 99, 91, 0.18) !important;
  border-color: rgba(235, 118, 108, 0.42) !important;
  color: #F4978E !important;
}}
body.bottom-toolbar button[data-ease="2"],
body.bottom-toolbar #ease2 {{
  background: rgba(212, 148, 69, 0.14) !important;
  border-color: rgba(212, 148, 69, 0.46) !important;
  color: #9A641E !important;
}}
html.night-mode body.bottom-toolbar button[data-ease="2"],
html.night-mode body.bottom-toolbar #ease2,
body.nightMode.bottom-toolbar button[data-ease="2"],
body.night_mode.bottom-toolbar button[data-ease="2"],
body.nightMode.bottom-toolbar #ease2,
body.night_mode.bottom-toolbar #ease2 {{
  background: rgba(212, 148, 69, 0.18) !important;
  border-color: rgba(245, 213, 138, 0.38) !important;
  color: #F5D58A !important;
}}
body.bottom-toolbar button[data-ease="3"],
body.bottom-toolbar #ease3 {{
  background: rgba(85, 155, 108, 0.18) !important;
  border-color: rgba(85, 155, 108, 0.56) !important;
  color: #2F6E44 !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.72), 0 4px 14px -4px rgba(85, 155, 108, 0.30) !important;
}}
html.night-mode body.bottom-toolbar button[data-ease="3"],
html.night-mode body.bottom-toolbar #ease3,
body.nightMode.bottom-toolbar button[data-ease="3"],
body.night_mode.bottom-toolbar button[data-ease="3"],
body.nightMode.bottom-toolbar #ease3,
body.night_mode.bottom-toolbar #ease3 {{
  background: rgba(95, 166, 117, 0.24) !important;
  border-color: rgba(143, 212, 164, 0.55) !important;
  color: #A2E4B6 !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 6px 18px -4px rgba(95, 166, 117, 0.38) !important;
}}
body.bottom-toolbar button[data-ease="4"],
body.bottom-toolbar #ease4 {{
  background: rgba(78, 143, 199, 0.14) !important;
  border-color: rgba(78, 143, 199, 0.44) !important;
  color: #2D6698 !important;
}}
html.night-mode body.bottom-toolbar button[data-ease="4"],
html.night-mode body.bottom-toolbar #ease4,
body.nightMode.bottom-toolbar button[data-ease="4"],
body.night_mode.bottom-toolbar button[data-ease="4"],
body.nightMode.bottom-toolbar #ease4,
body.night_mode.bottom-toolbar #ease4 {{
  background: rgba(78, 143, 199, 0.18) !important;
  border-color: rgba(122, 184, 238, 0.42) !important;
  color: #8FC4F2 !important;
}}
</style>"""

    if context_kind not in ("deckbrowser", "overview"):
        return ""

    glass_blur_css = (
        "backdrop-filter: blur(20px) saturate(155%); -webkit-backdrop-filter: blur(20px) saturate(155%);"
        if glass_enabled
        else ""
    )
    light_surface = "rgba(253, 251, 247, 0.84)" if glass_enabled else "#FDFCF9"
    dark_surface = "rgba(20, 23, 30, 0.84)" if glass_enabled else "#18191E"
    if custom_bg_active and glass_enabled:
        light_surface = "rgba(253, 251, 247, 0.80)"
        dark_surface = "rgba(20, 23, 30, 0.80)"

    smoke_css = ""
    if smoke_enabled:
        smoke_css = f"""
/* Luminous trailing-smoke progress bar */
body.deckbrowser .progress-bar-outer,
#custom-dashboard .progress-outer {{
  position: relative;
  overflow: visible !important;
  background: rgba(140, 134, 120, 0.16) !important;
  border: 1px solid rgba(255, 255, 255, 0.35) !important;
}}
body.nightMode.deckbrowser .progress-bar-outer,
body.night_mode.deckbrowser .progress-bar-outer,
body.nightMode #custom-dashboard .progress-outer,
body.night_mode #custom-dashboard .progress-outer {{
  background: rgba(255, 255, 255, 0.08) !important;
  border: 1px solid rgba(255, 255, 255, 0.10) !important;
}}
body.deckbrowser .progress-bar-inner,
#custom-dashboard .progress-bar-fill {{
  position: relative;
  overflow: visible !important;
  background: linear-gradient(90deg, rgba({r},{g},{b},0.72) 0%, {accent} 62%, {accent_bright} 100%) !important;
  box-shadow: 0 0 14px rgba({r},{g},{b},0.42);
}}
body.deckbrowser .progress-bar-inner::after,
#custom-dashboard .progress-bar-fill::after {{
  content: "";
  position: absolute;
  right: -4px;
  top: 50%;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  transform: translateY(-50%);
  background: radial-gradient(circle, #FFFDF7 0%, {accent_bright} 48%, rgba({br},{bg_c},{bb},0) 78%);
  box-shadow: 0 0 14px 4px rgba({br},{bg_c},{bb},0.65);
  pointer-events: none;
  animation: mygo-smoke-pulse 2.6s ease-in-out infinite;
}}
body.deckbrowser .progress-bar-inner::before,
#custom-dashboard .progress-bar-fill::before {{
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.42) 50%, transparent 100%);
  background-size: 200% 100%;
  animation: mygo-smoke-drift 3.4s ease-in-out infinite;
  pointer-events: none;
}}
.mygo-xp-smoke-canvas {{
  position: absolute;
  left: -4px;
  top: -12px;
  width: calc(100% + 8px);
  height: 32px;
  pointer-events: none;
  z-index: 3;
}}
@keyframes mygo-smoke-pulse {{
  0%, 100% {{ opacity: 0.76; transform: translateY(-50%) scale(0.92); }}
  50% {{ opacity: 1; transform: translateY(-50%) scale(1.22); }}
}}
@keyframes mygo-smoke-drift {{
  0% {{ background-position: 140% 0; opacity: 0.28; }}
  50% {{ opacity: 0.72; }}
  100% {{ background-position: -60% 0; opacity: 0.28; }}
}}
"""

    return f"""<style id="synapse-mygo-stage-css">
:root {{
  --mygo-accent: {accent};
  --mygo-accent-bright: {accent_bright};
  --mygo-glass-light: {light_surface};
  --mygo-glass-dark: {dark_surface};
  --mygo-rim-light: inset 0 1.5px 0 rgba(255, 255, 255, 0.94), inset 0 -1px 0 rgba(120, 110, 90, 0.08), inset 0 0 18px rgba(255, 255, 255, 0.22);
  --mygo-rim-dark: inset 0 1px 0 rgba(255, 255, 255, 0.18), inset 0 -1px 0 rgba(0, 0, 0, 0.42), inset 0 0 18px rgba(255, 255, 255, 0.035);
  --mygo-shadow-light: 0 12px 32px -10px rgba(34, 38, 32, 0.14), 0 2px 8px rgba(34, 38, 32, 0.05);
  --mygo-shadow-dark: 0 18px 42px -12px rgba(0, 0, 0, 0.65), 0 2px 10px rgba(0, 0, 0, 0.34);
}}

html, body.deckbrowser, body.overview {{
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Segoe UI", Roboto, sans-serif;
}}

/* Let #mygo-stage-canvas (z-index: 0) shine cleanly behind Liquid Glass */
body.deckbrowser,
body.overview {{
  background: transparent !important;
  background-color: transparent !important;
  background-image: none !important;
}}

/* Keep interactive content above #mygo-stage-canvas (z-index: 0) */
body.deckbrowser > *:not(#mygo-stage-canvas):not(#mygo-stage-ctl):not(#mygo-home-fw):not(#sp-otd-popover):not(#sp-ma-popover),
body.overview > *:not(#mygo-stage-canvas):not(#mygo-stage-ctl):not(#mygo-home-fw):not(#sp-otd-popover):not(#sp-ma-popover),
body.deckbrowser #gamification-widgets-container,
body.deckbrowser #daily-widgets-container,
body.deckbrowser .stats-widget-container,
body.deckbrowser .deadline-bar-container,
body.deckbrowser .sp-min-wrap,
body.deckbrowser .decks-container,
body.deckbrowser > center,
body.overview #overview-wrapper,
body.overview #custom-dashboard {{
  position: relative;
  z-index: 1;
}}

@keyframes mygo-rise {{
  from {{
    opacity: 0;
    transform: translateY(8px) scale(0.99);
  }}
  to {{
    opacity: 1;
    transform: translateY(0) scale(1);
  }}
}}

/* True Liquid Optical Glass cards */
body.deckbrowser .daily-widget,
body.deckbrowser .gamewidget,
body.deckbrowser .stats-widget-container,
body.deckbrowser .deadline-bar-container,
body.deckbrowser .sp-min-box,
body.deckbrowser .decks-container,
body.deckbrowser > center > table,
body.fancy.deckbrowser > center > table,
#custom-dashboard .white-box {{
  background: var(--mygo-glass-light) !important;
  {glass_blur_css}
  border: 1px solid rgba(255, 255, 255, 0.86) !important;
  border-radius: 18px !important;
  box-shadow: 0 0 0 1px rgba(140, 134, 120, 0.12), var(--mygo-rim-light), var(--mygo-shadow-light) !important;
  transition: transform 0.26s cubic-bezier(0.22, 1, 0.36, 1),
              border-color 0.24s ease,
              box-shadow 0.26s ease,
              background-color 0.24s ease !important;
  animation: mygo-rise 0.40s cubic-bezier(0.22, 1, 0.36, 1) both;
}}

html.night-mode body.deckbrowser .daily-widget,
html.night-mode body.deckbrowser .gamewidget,
html.night-mode body.deckbrowser .decks-container,
html.night-mode body.deckbrowser > center > table,
html.night-mode #custom-dashboard .white-box,
body.nightMode.deckbrowser .daily-widget,
body.night_mode.deckbrowser .daily-widget,
body.nightMode.deckbrowser .gamewidget,
body.night_mode.deckbrowser .gamewidget,
body.nightMode.deckbrowser .stats-widget-container,
body.night_mode.deckbrowser .stats-widget-container,
body.nightMode.deckbrowser .deadline-bar-container,
body.night_mode.deckbrowser .deadline-bar-container,
body.nightMode.deckbrowser .sp-min-box,
body.night_mode.deckbrowser .sp-min-box,
body.nightMode.deckbrowser .decks-container,
body.night_mode.deckbrowser .decks-container,
body.nightMode.deckbrowser > center > table,
body.night_mode.deckbrowser > center > table,
body.fancy.nightMode.deckbrowser > center > table,
body.nightMode #custom-dashboard .white-box,
body.night_mode #custom-dashboard .white-box {{
  background: var(--mygo-glass-dark) !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  box-shadow: var(--mygo-rim-dark), var(--mygo-shadow-dark) !important;
}}

body.deckbrowser .daily-widget:hover,
body.deckbrowser .gamewidget:hover {{
  transform: translateY(-2px);
  border-color: rgba({r}, {g}, {b}, 0.42) !important;
  box-shadow: var(--mygo-rim-light), 0 16px 36px -10px rgba({r}, {g}, {b}, 0.22) !important;
}}
html.night-mode body.deckbrowser .daily-widget:hover,
html.night-mode body.deckbrowser .gamewidget:hover,
body.nightMode.deckbrowser .daily-widget:hover,
body.night_mode.deckbrowser .daily-widget:hover,
body.nightMode.deckbrowser .gamewidget:hover,
body.night_mode.deckbrowser .gamewidget:hover {{
  border-color: rgba({br}, {bg_c}, {bb}, 0.38) !important;
  box-shadow: var(--mygo-rim-dark), 0 18px 42px -10px rgba(0, 0, 0, 0.72), 0 0 26px -6px rgba({br}, {bg_c}, {bb}, 0.22) !important;
}}

/* Heroic Gamification Streak & Level Badge */
body.deckbrowser .level-icon {{
  background: linear-gradient(145deg, {accent_bright} 0%, {accent} 100%) !important;
  box-shadow: 0 6px 16px rgba({r}, {g}, {b}, 0.38), inset 0 1.5px 0 rgba(255, 255, 255, 0.55) !important;
  font-variant-numeric: tabular-nums;
}}
body.deckbrowser .streak-widget p {{
  font-size: 22px !important;
  font-weight: 750 !important;
  line-height: 1.15 !important;
  letter-spacing: -0.025em;
  font-variant-numeric: tabular-nums;
  color: {accent} !important;
  text-shadow: 0 2px 12px rgba({r}, {g}, {b}, 0.18);
}}
html.night-mode body.deckbrowser .streak-widget p,
body.nightMode.deckbrowser .streak-widget p,
body.night_mode.deckbrowser .streak-widget p {{
  color: #F5D58A !important;
  text-shadow: 0 0 18px rgba(245, 213, 138, 0.32);
}}
body.deckbrowser .plan-row-item {{
  border-radius: 12px !important;
  transition: transform 0.16s ease, box-shadow 0.18s ease, border-color 0.18s ease, background-color 0.18s ease;
}}
body.deckbrowser .plan-row-item:hover {{
  transform: translateY(-1px);
  border-color: rgba({r}, {g}, {b}, 0.42) !important;
  box-shadow: 0 6px 14px -6px rgba({r}, {g}, {b}, 0.22);
}}

/* Refined Deck List Library — overriding Anki 26.09 fancy table */
body.deckbrowser .decks-container,
body.deckbrowser > center > table,
body.fancy.deckbrowser > center > table {{
  max-width: 920px !important;
  width: min(920px, calc(100vw - 20px)) !important;
  margin: 0 auto 10px auto !important;
  padding: 10px 14px !important;
}}
body.deckbrowser .decks-container table,
body.fancy.deckbrowser .decks-container table {{
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  border-collapse: separate !important;
  border-spacing: 0 3px !important;
}}
body.deckbrowser th {{
  border-bottom: 1px solid rgba(140, 134, 120, 0.16) !important;
  padding-bottom: 8px !important;
  font-size: 12px !important;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  opacity: 0.7;
}}
html.night-mode body.deckbrowser th,
body.nightMode.deckbrowser th,
body.night_mode.deckbrowser th {{
  border-bottom: 1px solid rgba(255, 255, 255, 0.09) !important;
}}
body.deckbrowser tr.deck td,
body.fancy.deckbrowser tr.deck td {{
  font-size: 13.5px;
  padding: 9px 12px !important;
  border-bottom: 1px solid rgba(140, 134, 120, 0.10) !important;
  transition: background-color 0.16s ease;
}}
html.night-mode body.deckbrowser tr.deck td,
body.nightMode.deckbrowser tr.deck td,
body.night_mode.deckbrowser tr.deck td,
body.fancy.nightMode.deckbrowser tr.deck td {{
  border-bottom: 1px solid rgba(255, 255, 255, 0.055) !important;
}}
body.deckbrowser tr.deck:last-child td {{
  border-bottom: none !important;
}}
body.deckbrowser tr.deck.current td,
body.deckbrowser tr.deck:hover:not(.top-level-drag-row) td,
body.fancy.deckbrowser tr.deck:hover:not(.top-level-drag-row) td {{
  background-color: rgba({r}, {g}, {b}, 0.095) !important;
}}
html.night-mode body.deckbrowser tr.deck.current td,
html.night-mode body.deckbrowser tr.deck:hover:not(.top-level-drag-row) td,
body.nightMode.deckbrowser tr.deck.current td,
body.night_mode.deckbrowser tr.deck.current td,
body.nightMode.deckbrowser tr.deck:hover:not(.top-level-drag-row) td,
body.night_mode.deckbrowser tr.deck:hover:not(.top-level-drag-row) td {{
  background-color: rgba({br}, {bg_c}, {bb}, 0.13) !important;
}}
body.deckbrowser tr.deck td:first-child {{
  position: relative;
}}
body.deckbrowser tr.deck:hover:not(.top-level-drag-row) td:first-child {{
  border-top-left-radius: 12px !important;
  border-bottom-left-radius: 12px !important;
  box-shadow: inset 3px 0 0 {accent};
}}
html.night-mode body.deckbrowser tr.deck:hover:not(.top-level-drag-row) td:first-child,
body.nightMode.deckbrowser tr.deck:hover:not(.top-level-drag-row) td:first-child,
body.night_mode.deckbrowser tr.deck:hover:not(.top-level-drag-row) td:first-child {{
  box-shadow: inset 3px 0 0 {accent_bright};
}}
body.deckbrowser tr.deck:hover:not(.top-level-drag-row) td:last-child {{
  border-top-right-radius: 12px !important;
  border-bottom-right-radius: 12px !important;
}}
body.deckbrowser a.deck {{
  font-weight: 560 !important;
  letter-spacing: -0.005em;
}}
body.deckbrowser td.count-fg,
body.deckbrowser td.count,
body.deckbrowser span.new-count,
body.deckbrowser span.learn-count,
body.deckbrowser span.review-count {{
  font-variant-numeric: tabular-nums !important;
  font-weight: 650 !important;
}}
body.deckbrowser span.new-count:not(.zero-count),
body.deckbrowser span.learn-count:not(.zero-count),
body.deckbrowser span.review-count:not(.zero-count) {{
  display: inline-block;
  min-width: 26px;
  padding: 2px 8px;
  border-radius: 999px;
  text-align: center;
  font-size: 12px;
  line-height: 1.35;
}}
body.deckbrowser span.new-count:not(.zero-count) {{
  background: rgba(78, 143, 199, 0.14);
  color: #2B6BA3 !important;
}}
html.night-mode body.deckbrowser span.new-count:not(.zero-count),
body.nightMode.deckbrowser span.new-count:not(.zero-count),
body.night_mode.deckbrowser span.new-count:not(.zero-count) {{
  background: rgba(110, 178, 236, 0.16);
  color: #8FC4F2 !important;
}}
body.deckbrowser span.learn-count:not(.zero-count) {{
  background: rgba(217, 99, 91, 0.14);
  color: #B44139 !important;
}}
html.night-mode body.deckbrowser span.learn-count:not(.zero-count),
body.nightMode.deckbrowser span.learn-count:not(.zero-count),
body.night_mode.deckbrowser span.learn-count:not(.zero-count) {{
  background: rgba(235, 118, 108, 0.16);
  color: #F4978E !important;
}}
body.deckbrowser span.review-count:not(.zero-count) {{
  background: rgba(85, 155, 108, 0.14);
  color: #2F6E44 !important;
}}
html.night-mode body.deckbrowser span.review-count:not(.zero-count),
body.nightMode.deckbrowser span.review-count:not(.zero-count),
body.night_mode.deckbrowser span.review-count:not(.zero-count) {{
  background: rgba(143, 212, 164, 0.16);
  color: #A2E4B6 !important;
}}
body.deckbrowser .zero-count {{
  opacity: 0.36;
  font-weight: 500 !important;
}}
body.deckbrowser .gears {{
  opacity: 0.35;
  transition: opacity 0.15s ease, transform 0.2s ease;
}}
body.deckbrowser tr.deck:hover .gears {{
  opacity: 0.88;
}}

/* Floating MyGo Stage Controller Pill */
#mygo-home-fw {{
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  z-index: 9998;
  pointer-events: none;
  display: block;
}}
#mygo-stage-ctl {{
  position: fixed;
  right: 16px;
  bottom: 14px;
  z-index: 9999;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif;
  user-select: none;
}}
#mygo-stage-pill {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 11px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.68);
  background: rgba(253, 252, 249, 0.72);
  backdrop-filter: blur(18px) saturate(160%);
  -webkit-backdrop-filter: blur(18px) saturate(160%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 6px 18px -4px rgba(30, 34, 28, 0.18);
  color: #2C2E2A;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.16s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}}
html.night-mode #mygo-stage-pill,
body.nightMode #mygo-stage-pill,
body.night_mode #mygo-stage-pill {{
  background: rgba(20, 23, 32, 0.74);
  border-color: rgba(255, 255, 255, 0.15);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 8px 24px -4px rgba(0, 0, 0, 0.6);
  color: #ECEBE6;
}}
#mygo-stage-pill:hover {{
  transform: translateY(-1px);
  border-color: rgba({r}, {g}, {b}, 0.55);
}}
.mygo-eq {{
  display: inline-flex;
  align-items: flex-end;
  gap: 2px;
  height: 11px;
}}
.mygo-eq i {{
  display: block;
  width: 2.5px;
  height: 4px;
  border-radius: 2px;
  background: linear-gradient(180deg, #F5D58A, {accent_bright});
  transition: height 0.06s ease-out;
}}
#mygo-stage-pop,
#mygo-stage-pop * {{
  box-sizing: border-box;
}}
#mygo-stage-pop {{
  display: none;
  position: absolute;
  right: 0;
  bottom: 38px;
  width: 226px;
  padding: 12px;
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.72);
  background: rgba(253, 252, 249, 0.88);
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92), 0 14px 36px -8px rgba(30, 34, 28, 0.24);
  color: #1C1D1B;
}}
html.night-mode #mygo-stage-pop,
body.nightMode #mygo-stage-pop,
body.night_mode #mygo-stage-pop {{
  background: rgba(20, 22, 29, 0.90);
  border-color: rgba(255, 255, 255, 0.14);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 18px 42px -8px rgba(0, 0, 0, 0.72);
  color: #ECEBE6;
}}
#mygo-stage-pop.open {{
  display: block;
}}
.mygo-pop-title {{
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  opacity: 0.62;
  margin-bottom: 7px;
}}
.mygo-mood-grid {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px;
  margin-bottom: 10px;
}}
.mygo-mood-btn {{
  border: 1px solid rgba(140, 134, 120, 0.22);
  background: rgba(255, 255, 255, 0.42);
  color: inherit;
  border-radius: 9px;
  padding: 5px 7px;
  font: inherit;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  text-align: left;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}}
html.night-mode .mygo-mood-btn,
body.nightMode .mygo-mood-btn,
body.night_mode .mygo-mood-btn {{
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.10);
}}
.mygo-mood-btn.on {{
  background: rgba({r}, {g}, {b}, 0.18) !important;
  border-color: {accent} !important;
  color: {accent} !important;
}}
html.night-mode .mygo-mood-btn.on,
body.nightMode .mygo-mood-btn.on,
body.night_mode .mygo-mood-btn.on {{
  background: rgba({br}, {bg_c}, {bb}, 0.20) !important;
  border-color: {accent_bright} !important;
  color: {accent_bright} !important;
}}
.mygo-fx-row {{
  display: flex;
  gap: 5px;
}}
.mygo-fx-btn {{
  flex: 1;
  border: 1px solid rgba(140, 134, 120, 0.22);
  background: rgba(255, 255, 255, 0.36);
  color: inherit;
  border-radius: 8px;
  padding: 4px 0;
  font: inherit;
  font-size: 10.5px;
  font-weight: 600;
  cursor: pointer;
  opacity: 0.65;
}}
html.night-mode .mygo-fx-btn,
body.nightMode .mygo-fx-btn,
body.night_mode .mygo-fx-btn {{
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(255, 255, 255, 0.10);
}}
.mygo-fx-btn.on {{
  opacity: 1;
  border-color: rgba({r}, {g}, {b}, 0.55);
  background: rgba({r}, {g}, {b}, 0.14);
}}
.mygo-fw-home-btn {{
  display: block;
  box-sizing: border-box !important;
  margin-top: 8px;
  width: 100%;
  border: 1px solid rgba({r}, {g}, {b}, 0.36);
  background: rgba({r}, {g}, {b}, 0.13);
  color: inherit;
  border-radius: 9px;
  padding: 5px 8px;
  font: inherit;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}}
.mygo-fw-home-btn:hover {{
  background: rgba({r}, {g}, {b}, 0.22);
}}
#mygo-bass-hint {{
  display: none;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(140, 134, 120, 0.22);
  font-size: 10.5px;
  line-height: 1.45;
  opacity: 0.9;
}}
#mygo-bass-hint.show {{
  display: block;
}}
#mygo-bass-perm-btn {{
  margin-top: 5px;
  width: 100%;
  border: 1px solid rgba({r}, {g}, {b}, 0.48);
  background: rgba({r}, {g}, {b}, 0.16);
  color: inherit;
  border-radius: 8px;
  padding: 4px 8px;
  font: inherit;
  font-size: 10.5px;
  font-weight: 600;
  cursor: pointer;
}}
#mygo-bass-perm-btn:hover {{
  background: rgba({r}, {g}, {b}, 0.26);
}}

{smoke_css}

/* Responsive Laptop & Narrow-Viewport Adaptation */
body.deckbrowser {{
  min-height: 100vh;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  justify-content: safe center;
  margin: 0 !important;
  padding: 8px 0 10px 0 !important;
  overflow-x: hidden;
}}
body.deckbrowser > center {{
  width: 100%;
  margin: auto 0;
}}
body.deckbrowser > center > br {{
  display: none !important;
}}
body.deckbrowser #studiedToday {{
  margin: 8px 0 4px !important;
  font-size: 13px;
}}
body.deckbrowser tr.top-level-drag-row td {{
  height: 2px !important;
  padding: 0 !important;
  font-size: 0 !important;
  line-height: 0 !important;
  border: none !important;
}}
body.deckbrowser .rh-container {{
  max-width: calc(100vw - 20px) !important;
  margin: 2px auto 0 !important;
  overflow-x: auto !important;
}}
body.deckbrowser .rh-container .heatmap-controls > div[style*="clear"] {{
  height: 0 !important;
  line-height: 0 !important;
  font-size: 0 !important;
  overflow: hidden !important;
}}
body.overview #overview-wrapper,
body.overview #custom-dashboard {{
  max-width: min(920px, calc(100vw - 20px)) !important;
  box-sizing: border-box !important;
}}

@media (max-height: 860px) {{
  body.deckbrowser {{
    padding: 4px 0 6px 0 !important;
  }}
  body.deckbrowser #gamification-widgets-container {{
    margin-bottom: 7px !important;
  }}
  body.deckbrowser .sp-scholar-ribbon {{
    padding: 8px 14px !important;
    border-radius: 15px !important;
  }}
  body.deckbrowser .sp-scholar-ribbon .level-icon {{
    width: 34px !important;
    height: 34px !important;
    font-size: 1em !important;
  }}
  body.deckbrowser .sp-rib-streak p {{
    font-size: 18px !important;
  }}
  body.deckbrowser #daily-widgets-container {{
    margin-bottom: 10px !important;
  }}
  body.deckbrowser .sp2-plan-widget .plan-widget-header {{
    padding: 10px 14px 6px 14px !important;
  }}
  body.deckbrowser .sp2-body {{
    padding: 0 13px 10px 13px !important;
    gap: 6px !important;
  }}
  body.deckbrowser .sp2-decks {{
    gap: 5px !important;
  }}
  body.deckbrowser .sp2-deck-row {{
    padding: 5px 9px !important;
  }}
  body.deckbrowser .sp2-kicker,
  body.deckbrowser .sp2-kicker-row {{
    margin-bottom: 4px !important;
  }}
  body.deckbrowser .decks-container,
  body.deckbrowser > center > table,
  body.fancy.deckbrowser > center > table {{
    margin-top: 0 !important;
    margin-bottom: 8px !important;
    padding: 8px 12px !important;
    border-radius: 18px !important;
  }}
  body.deckbrowser .decks-container table,
  body.fancy.deckbrowser .decks-container table,
  body.deckbrowser > center > table {{
    border-spacing: 0 1px !important;
  }}
  body.deckbrowser th {{
    padding-bottom: 4px !important;
    font-size: 10.5px !important;
  }}
  body.deckbrowser tr.deck td,
  body.fancy.deckbrowser tr.deck td {{
    padding: 5px 10px !important;
  }}
  body.deckbrowser #studiedToday {{
    margin: 5px 0 2px !important;
    font-size: 12.5px !important;
  }}
  body.deckbrowser .rh-container .heatmap-controls {{
    margin-bottom: 0 !important;
  }}
  body.deckbrowser .rh-container .streak {{
    margin-top: 3px !important;
    font-size: 12px !important;
  }}
}}

@media (max-height: 700px) {{
  body.deckbrowser .sp-scholar-ribbon {{
    padding: 6px 12px !important;
  }}
  body.deckbrowser .sp-scholar-ribbon .level-icon {{
    width: 30px !important;
    height: 30px !important;
  }}
  body.deckbrowser .sp2-plan-widget .plan-widget-header {{
    padding: 6px 12px 3px 12px !important;
  }}
  body.deckbrowser .sp2-body {{
    padding: 0 10px 6px 10px !important;
  }}
  body.deckbrowser tr.deck td,
  body.fancy.deckbrowser tr.deck td {{
    padding: 3.5px 8px !important;
    font-size: 13px !important;
  }}
  body.deckbrowser #cal-heatmap {{
    zoom: 0.90;
  }}
}}

@media (max-width: 860px) {{
  body.deckbrowser .decktd {{
    min-width: 110px !important;
    max-width: none !important;
  }}
  body.deckbrowser td.count-fg,
  body.deckbrowser th.count-label,
  body.deckbrowser .count {{
    width: auto !important;
    min-width: 34px !important;
    max-width: none !important;
  }}
  body.deckbrowser th.edt-th {{
    padding-left: 6px !important;
    font-size: 10.5px !important;
  }}
  body.deckbrowser .edt-num {{
    padding-left: 6px !important;
    font-size: 12.5px !important;
  }}
  body.deckbrowser tr.deck td,
  body.fancy.deckbrowser tr.deck td {{
    padding-left: 7px !important;
    padding-right: 7px !important;
  }}
  body.deckbrowser .edt-opt-name {{
    max-width: 82px;
    overflow: hidden;
    text-overflow: ellipsis;
    padding-left: 5px !important;
  }}
  body.deckbrowser .sp-rib-rank {{
    padding-right: 12px !important;
    gap: 9px !important;
  }}
  body.deckbrowser .sp-rib-streak {{
    min-width: 86px !important;
    padding: 0 12px !important;
  }}
  body.deckbrowser .sp-rib-goal {{
    padding-left: 12px !important;
    gap: 9px !important;
  }}
}}

@media (max-width: 680px) {{
  body.deckbrowser .edt-opt-name {{
    display: none !important;
  }}
  #mygo-stage-ctl {{
    right: 10px;
    bottom: 8px;
  }}
}}

@media (prefers-reduced-motion: reduce) {{
  body.deckbrowser .daily-widget,
  body.deckbrowser .gamewidget,
  body.deckbrowser .stats-widget-container,
  body.deckbrowser .deadline-bar-container,
  body.deckbrowser .sp-min-box,
  body.deckbrowser .decks-container,
  body.deckbrowser > center > table,
  #custom-dashboard .white-box {{
    animation: none !important;
    transition: none !important;
  }}
  body.deckbrowser .progress-bar-inner::after,
  body.deckbrowser .progress-bar-inner::before,
  #custom-dashboard .progress-bar-fill::after,
  #custom-dashboard .progress-bar-fill::before {{
    animation: none !important;
  }}
}}
html.sp-resizing * {{
  backdrop-filter: none !important;
  -webkit-backdrop-filter: none !important;
  transition: none !important;
}}
</style>"""


def build_stage_body_script(
    context_kind: str,
    accent_hex: str,
    settings: Dict[str, Any],
    custom_bg_active: bool = False,
) -> str:
    """Return WebGL FBM Fog + 2D Fallback + Sparks + Bass + Stage Pill script."""
    if not settings.get("mygo_stage_enabled", True):
        return ""

    if context_kind == "review":
        r, g, b = _parse_hex_rgb(accent_hex)
        rev_cfg = json.dumps({
            "rgb": [r, g, b],
            "fog": bool(settings.get("mygo_fog_enabled", True)),
            "sparks": bool(settings.get("mygo_sparks_enabled", True)),
            "bass": bool(settings.get("mygo_bass_enabled", True)),
        }, ensure_ascii=False)
        return f"""<script id="synapse-mygo-review-stage">
(function(rc) {{
  if (window.__mygoReviewStageMounted) return;
  window.__mygoReviewStageMounted = true;

  var canvas = document.getElementById('mygo-review-canvas');
  if (!canvas) {{
    canvas = document.createElement('canvas');
    canvas.id = 'mygo-review-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    document.body.prepend(canvas);
  }}
  var ctx = canvas.getContext('2d', {{ alpha: true }});

  var reduced = false;
  try {{
    reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }} catch (e) {{}}

  function isNight() {{
    return document.documentElement.classList.contains('night-mode') ||
           document.body.classList.contains('nightMode') ||
           document.body.classList.contains('night_mode');
  }}

  var targetBass = 0.0, targetPunch = 0.0;
  var smoothBass = 0.0, smoothPunch = 0.0;
  var risePhase = 0.0;

  window.__mygoSetBass = function(bass, punch, status) {{
    if (!rc.bass) {{
      targetBass = 0.0;
      targetPunch = 0.0;
    }} else {{
      targetBass = Math.max(0.0, Math.min(1.0, Number(bass) || 0.0));
      targetPunch = Math.max(0.0, Math.min(1.0, Number(punch) || 0.0));
    }}
    document.documentElement.style.setProperty('--mygo-bass', targetBass.toFixed(3));
  }};

  var paperTile = null;
  function getPaperPattern() {{
    if (paperTile !== null) return paperTile;
    try {{
      var t = document.createElement('canvas');
      t.width = 96;
      t.height = 96;
      var tc = t.getContext('2d');
      var img = tc.createImageData(96, 96);
      var d = img.data;
      var seed = 1337;
      for (var i = 0; i < d.length; i += 4) {{
        seed = (seed * 1664525 + 1013904223) >>> 0;
        var n = (seed >>> 24) & 255;
        d[i] = 158;
        d[i + 1] = 148;
        d[i + 2] = 128;
        d[i + 3] = n > 195 ? 7 : (n < 55 ? 4 : 0);
      }}
      tc.putImageData(img, 0, 0);
      paperTile = ctx ? ctx.createPattern(t, 'repeat') : false;
    }} catch (e) {{
      paperTile = false;
    }}
    return paperTile;
  }}

  var sparks = [];
  for (var i = 0; i < 24; i++) {{
    sparks.push({{
      x: Math.random(),
      y: Math.random(),
      vy: 0.014 + Math.random() * 0.024,
      vx: (Math.random() - 0.5) * 0.008,
      r: 0.9 + Math.random() * 1.4,
      phase: Math.random() * Math.PI * 2,
      warm: i % 3 === 0
    }});
  }}

  var vw = 0, vh = 0, dpr = 1;
  var resizePending = true, resizeTimer = 0;
  var raf = 0, lastT = performance.now();
  function applyResize() {{
    var w = Math.max(window.innerWidth || 0, document.documentElement.clientWidth || 0, 1);
    var h = Math.max(window.innerHeight || 0, document.documentElement.clientHeight || 0, 1);
    var rScale = Math.min(window.devicePixelRatio || 1, 2);
    if (w !== vw || h !== vh || rScale !== dpr) {{
      vw = w; vh = h; dpr = rScale;
      canvas.width = Math.max(2, Math.floor(vw * dpr));
      canvas.height = Math.max(2, Math.floor(vh * dpr));
    }}
  }}
  function scheduleResize() {{
    document.documentElement.classList.add('sp-resizing');
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function() {{
      resizeTimer = 0;
      document.documentElement.classList.remove('sp-resizing');
      resizePending = true;
      if (!raf) draw(performance.now());
    }}, 140);
  }}
  applyResize();
  resizePending = false;
  if (typeof ResizeObserver !== 'undefined') {{
    try {{ new ResizeObserver(scheduleResize).observe(document.documentElement); }} catch (e) {{}}
  }}
  window.addEventListener('resize', scheduleResize, {{ passive: true }});

  function draw(now) {{
    if (document.hidden) {{ raf = 0; return; }}
    if (resizePending || canvas.width <= 2 || canvas.height <= 2) {{
      resizePending = false;
      applyResize();
    }}
    if (!ctx) {{ raf = 0; return; }}
    var dt = Math.min(0.05, Math.max(0.001, (now - lastT) / 1000));
    lastT = now;

    smoothBass += (targetBass - smoothBass) * Math.min(1, dt * 11.0);
    smoothPunch += (targetPunch - smoothPunch) * Math.min(1, dt * 15.0);
    risePhase += dt * (1.0 + smoothBass * 1.45 + smoothPunch * 0.75);

    var night = isNight();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, vw, vh);

    if (!night) {{
      var pat = getPaperPattern();
      if (pat) {{
        ctx.fillStyle = pat;
        ctx.fillRect(0, 0, vw, vh);
      }}
    }}

    if (rc.fog) {{
      var ar = rc.rgb[0], ag = rc.rgb[1], ab = rc.rgb[2];
      var amp = 1.0 + smoothBass * 0.42 + smoothPunch * 0.25;
      var t = reduced ? 0 : now * 0.00022 + risePhase * 0.14;
      var lobes = night ? [
        {{ fx: 0.24 + Math.sin(t * 0.9) * 0.08, fy: 0.24 + Math.cos(t * 0.7) * 0.06, rad: 0.56 * amp, c: [ar, ag, ab, 0.14 + smoothBass * 0.10] }},
        {{ fx: 0.76 + Math.cos(t * 0.8) * 0.08, fy: 0.30 + Math.sin(t * 0.9) * 0.07, rad: 0.52 * amp, c: [96, 125, 198, 0.13 + smoothBass * 0.09] }},
        {{ fx: 0.52 + Math.sin(t * 0.6 + 1.4) * 0.10, fy: 0.80 + Math.cos(t * 0.5) * 0.06, rad: 0.60 * amp, c: [212, 165, 92, 0.09 + smoothBass * 0.08] }},
        {{ fx: 0.18 + Math.cos(t * 0.5 + 2.1) * 0.07, fy: 0.76 + Math.sin(t * 0.7) * 0.05, rad: 0.48 * amp, c: [168, 118, 214, 0.09 + smoothBass * 0.07] }}
      ] : [
        {{ fx: 0.22 + Math.sin(t * 0.85) * 0.08, fy: 0.18 + Math.cos(t * 0.65) * 0.05, rad: 0.58 * amp, c: [255, 252, 244, 0.42 + smoothBass * 0.12] }},
        {{ fx: 0.80 + Math.cos(t * 0.75) * 0.07, fy: 0.28 + Math.sin(t * 0.8) * 0.06, rad: 0.54 * amp, c: [ar, ag, ab, 0.10 + smoothBass * 0.09] }},
        {{ fx: 0.50 + Math.sin(t * 0.55 + 1.2) * 0.09, fy: 0.82 + Math.cos(t * 0.6) * 0.05, rad: 0.62 * amp, c: [214, 174, 108, 0.11 + smoothBass * 0.08] }},
        {{ fx: 0.16 + Math.cos(t * 0.6 + 2.0) * 0.07, fy: 0.74 + Math.sin(t * 0.7) * 0.05, rad: 0.50 * amp, c: [152, 178, 160, 0.09 + smoothBass * 0.07] }}
      ];
      var baseDim = Math.max(vw, vh);
      for (var j = 0; j < lobes.length; j++) {{
        var lb = lobes[j];
        var cx = vw * lb.fx, cy = vh * lb.fy, cr = baseDim * lb.rad;
        var grd = ctx.createRadialGradient(cx, cy, 0, cx, cy, cr);
        grd.addColorStop(0, 'rgba(' + lb.c[0] + ',' + lb.c[1] + ',' + lb.c[2] + ',' + lb.c[3].toFixed(3) + ')');
        grd.addColorStop(0.55, 'rgba(' + lb.c[0] + ',' + lb.c[1] + ',' + lb.c[2] + ',' + (lb.c[3] * 0.36).toFixed(3) + ')');
        grd.addColorStop(1, 'rgba(' + lb.c[0] + ',' + lb.c[1] + ',' + lb.c[2] + ',0)');
        ctx.fillStyle = grd;
        ctx.fillRect(0, 0, vw, vh);
      }}
    }}

    if (rc.sparks && !reduced) {{
      for (var k = 0; k < sparks.length; k++) {{
        var sp = sparks[k];
        sp.y -= sp.vy * dt * (1.0 + smoothBass * 1.1);
        sp.x += sp.vx * dt;
        if (sp.y < -0.02) {{ sp.y = 1.02; sp.x = Math.random(); }}
        if (sp.x < -0.02) sp.x = 1.02;
        if (sp.x > 1.02) sp.x = -0.02;
        var tw = 0.45 + 0.55 * Math.sin(now * 0.002 + sp.phase);
        var al = (night ? 0.42 : 0.22) * tw * (0.75 + smoothBass * 0.55);
        ctx.fillStyle = night
          ? (sp.warm ? 'rgba(245,213,138,' + al.toFixed(3) + ')' : 'rgba(218,232,255,' + al.toFixed(3) + ')')
          : (sp.warm ? 'rgba(198,142,58,' + al.toFixed(3) + ')' : 'rgba(' + rc.rgb[0] + ',' + rc.rgb[1] + ',' + rc.rgb[2] + ',' + al.toFixed(3) + ')');
        ctx.beginPath();
        ctx.arc(sp.x * vw, sp.y * vh, sp.r * (1.0 + smoothBass * 0.25), 0, Math.PI * 2);
        ctx.fill();
      }}
    }}

    if (!reduced) raf = requestAnimationFrame(draw);
  }}

  draw(performance.now());
  document.addEventListener('visibilitychange', function() {{
    if (!document.hidden && !raf) {{
      lastT = performance.now();
      raf = requestAnimationFrame(draw);
    }}
  }});
}})({rev_cfg});
</script>"""

    if context_kind not in ("deckbrowser", "overview"):
        return ""

    fog_on = bool(settings.get("mygo_fog_enabled", True))
    sparks_on = bool(settings.get("mygo_sparks_enabled", True))
    smoke_on = bool(settings.get("mygo_smoke_enabled", True))
    bass_on = bool(settings.get("mygo_bass_enabled", True))
    zh = is_zh_lang(settings)

    mood_init = str(settings.get("mygo_stage_mood", "partita") or "partita")
    if mood_init not in ("partita", "forest", "cassette", "still"):
        mood_init = "partita"

    labels = (
        {
            "title": "光影氛围",
            "partita": "帕蒂塔",
            "forest": "青林雾",
            "cassette": "夜灯带",
            "still": "极简纸",
            "fog": "雾光",
            "sparks": "尘光",
            "smoke": "烟轨",
            "bass": "律动",
            "celebrate": "✦ 放朵烟花",
            "permText": "需要 macOS「系统音频录制」权限，烟雾才能随音乐低音起伏。",
            "permBtn": "前往授权系统音频",
            "pillTip": "切换光影氛围",
        }
        if zh
        else {
            "title": "Atmosphere",
            "partita": "Partita",
            "forest": "Forest",
            "cassette": "Cassette",
            "still": "Still",
            "fog": "Fog",
            "sparks": "Sparks",
            "smoke": "Smoke",
            "bass": "Bass",
            "celebrate": "✦ Fireworks",
            "permText": "Allow macOS System Audio Recording so fog reacts to music bass.",
            "permBtn": "Open Audio Privacy",
            "pillTip": "Atmosphere & Mood",
        }
    )

    r, g, b = _parse_hex_rgb(accent_hex)
    cfg = json.dumps({
        "rgb": [r, g, b],
        "mood": mood_init,
        "fog": fog_on,
        "sparks": sparks_on,
        "smoke": smoke_on,
        "bass": bass_on,
        "fogScale": 0.42 if custom_bg_active else 1.0,
        "labels": labels,
    }, ensure_ascii=False)

    return f"""<script id="synapse-mygo-stage-script">
(function(cfg) {{
  if (window.__mygoStageMounted) return;
  window.__mygoStageMounted = true;

  var L = cfg.labels;
  var STORE_FOG = 'mygo_stage_fog';
  var STORE_SPARKS = 'mygo_stage_sparks';
  var STORE_SMOKE = 'mygo_stage_smoke';

  function readBool(key, defVal) {{
    try {{
      var v = localStorage.getItem(key);
      if (v === '1') return true;
      if (v === '0') return false;
    }} catch (e) {{}}
    return defVal;
  }}

  var state = {{
    mood: cfg.mood || 'partita',
    fog: cfg.fog && readBool(STORE_FOG, true),
    sparks: cfg.sparks && readBool(STORE_SPARKS, true),
    smoke: cfg.smoke && readBool(STORE_SMOKE, true),
    bass: !!cfg.bass
  }};
  var targetBass = 0.0;
  var targetPunch = 0.0;
  var smoothBass = 0.0;
  var smoothPunch = 0.0;
  var bassStatus = 'idle';
  var risePhase = 0.0;
  var sparkPhase = 0.0;
  var eqBars = [];
  var bassHintEl = null;

  window.__mygoSetBass = function(bass, punch, status) {{
    if (!state.bass) {{
      targetBass = 0.0;
      targetPunch = 0.0;
    }} else {{
      targetBass = Math.max(0.0, Math.min(1.0, Number(bass) || 0.0));
      targetPunch = Math.max(0.0, Math.min(1.0, Number(punch) || 0.0));
    }}
    bassStatus = status || 'idle';
    if (bassHintEl) {{
      bassHintEl.classList.toggle('show', state.bass && bassStatus === 'permission');
    }}
  }};

  function isDark() {{
    var b = document.body, d = document.documentElement;
    return (b && (b.classList.contains('nightMode') || b.classList.contains('night_mode') || b.classList.contains('night-mode'))) ||
           (d && (d.classList.contains('nightMode') || d.classList.contains('night_mode') || d.classList.contains('night-mode')));
  }}

  var MOODS = {{
    partita: {{
      label: L.partita,
      dark:  {{ deep: [0.043, 0.047, 0.075], fogA: [0.34, 0.64, 0.49], fogB: [0.91, 0.62, 0.44], fogC: [0.70, 0.48, 0.88], spark: [0.97, 0.84, 0.56], strength: 1.0 }},
      light: {{ deep: [0.918, 0.900, 0.858], fogA: [0.60, 0.78, 0.66], fogB: [0.91, 0.72, 0.54], fogC: [0.77, 0.69, 0.86], spark: [0.56, 0.42, 0.22], strength: 0.98 }}
    }},
    forest: {{
      label: L.forest,
      dark:  {{ deep: [0.035, 0.062, 0.048], fogA: [0.30, 0.68, 0.48], fogB: [0.88, 0.75, 0.46], fogC: [0.24, 0.52, 0.56], spark: [0.94, 0.85, 0.56], strength: 1.0 }},
      light: {{ deep: [0.905, 0.928, 0.902], fogA: [0.54, 0.77, 0.62], fogB: [0.88, 0.79, 0.52], fogC: [0.62, 0.79, 0.77], spark: [0.26, 0.50, 0.34], strength: 0.98 }}
    }},
    cassette: {{
      label: L.cassette,
      dark:  {{ deep: [0.066, 0.055, 0.048], fogA: [0.90, 0.58, 0.36], fogB: [0.36, 0.48, 0.72], fogC: [0.78, 0.44, 0.46], spark: [0.98, 0.82, 0.52], strength: 1.0 }},
      light: {{ deep: [0.925, 0.896, 0.844], fogA: [0.88, 0.68, 0.50], fogB: [0.58, 0.70, 0.84], fogC: [0.84, 0.64, 0.62], spark: [0.64, 0.40, 0.20], strength: 0.98 }}
    }},
    still: {{
      label: L.still,
      dark:  {{ deep: [0.055, 0.059, 0.072], fogA: [0.22, 0.32, 0.28], fogB: [0.35, 0.32, 0.26], fogC: [0.24, 0.26, 0.34], spark: [0.90, 0.84, 0.70], strength: 0.35 }},
      light: {{ deep: [0.938, 0.928, 0.906], fogA: [0.82, 0.86, 0.82], fogB: [0.91, 0.87, 0.79], fogC: [0.85, 0.87, 0.89], spark: [0.50, 0.50, 0.46], strength: 0.35 }}
    }}
  }};

  var canvas = document.createElement('canvas');
  canvas.id = 'mygo-stage-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  Object.assign(canvas.style, {{
    position: 'fixed',
    inset: '0',
    width: '100%',
    height: '100%',
    zIndex: '0',
    pointerEvents: 'none',
    display: 'block'
  }});
  document.body.prepend(canvas);

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var vw = 0, vh = 0;

  var vsSrc = 'attribute vec2 a_pos; void main(){{ gl_Position = vec4(a_pos, 0.0, 1.0); }}';
  var fsSrc = [
    'precision mediump float;',
    'uniform vec2 u_res;',
    'uniform float u_time;',
    'uniform float u_rise;',
    'uniform float u_sparkRise;',
    'uniform float u_bass;',
    'uniform float u_punch;',
    'uniform float u_fogScale;',
    'uniform float u_sparksOn;',
    'uniform float u_dark;',
    'uniform vec3 u_deep;',
    'uniform vec3 u_fogA;',
    'uniform vec3 u_fogB;',
    'uniform vec3 u_fogC;',
    'uniform vec3 u_spark;',
    'float hash(vec2 p){{ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }}',
    'float noise(vec2 p){{',
    '  vec2 i = floor(p); vec2 f = fract(p);',
    '  vec2 u = f * f * (3.0 - 2.0 * f);',
    '  float a = hash(i); float b = hash(i + vec2(1.0, 0.0));',
    '  float c = hash(i + vec2(0.0, 1.0)); float d = hash(i + vec2(1.0, 1.0));',
    '  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);',
    '}}',
    'float fbm(vec2 p){{',
    '  float v = 0.0; float a = 0.5;',
    '  mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);',
    '  for(int i = 0; i < 4; i++){{ v += a * noise(p); p = rot * p * 2.03 + vec2(13.1, 7.7); a *= 0.5; }}',
    '  return v;',
    '}}',
    'void main(){{',
    '  vec2 uv = gl_FragCoord.xy / max(u_res, vec2(1.0));',
    '  float aspect = u_res.x / max(u_res.y, 1.0);',
    '  vec2 p = vec2((uv.x - 0.5) * aspect, uv.y - 0.5) * (2.15 - 0.18 * u_bass);',
    '  float t = u_time;',
    '  vec3 col = u_deep;',
    '  if(u_fogScale > 0.01){{',
    '    vec2 rise = vec2(0.0, -u_rise);',
    '    vec2 q = vec2(fbm(p + rise + vec2(0.0, t * 0.036 + u_punch * 0.10)), fbm(p + rise + vec2(5.2, 1.3) - vec2(t * 0.042, 0.0)));',
    '    float f = fbm(p + rise + (0.92 + 0.22 * u_bass) * q);',
    '    float bank = fbm(p * 0.45 + rise * 0.6 + vec2(3.7, 0.0));',
    '    float cloud = smoothstep(0.28 - 0.16 * u_bass, 0.78, f) * (0.45 + 0.88 * smoothstep(0.28, 0.66, bank));',
    '    vec3 fogMix = mix(u_fogA, u_fogB, clamp(q.x * (1.15 + 0.24 * u_punch), 0.0, 1.0));',
    '    fogMix = mix(fogMix, u_fogC, clamp(smoothstep(0.32, 0.78, q.y) * (0.68 + 0.22 * u_bass), 0.0, 1.0));',
    '    float mixAmt = clamp(cloud * u_fogScale * (u_dark > 0.5 ? (0.76 + 0.48 * u_bass) : (0.72 + 0.44 * u_bass)), 0.0, 0.96);',
    '    col = mix(u_deep, fogMix, mixAmt);',
    '    float g = length((uv - vec2(0.5, 0.58)) * vec2(1.0, 1.25));',
    '    if(u_dark > 0.5){{ col *= (1.06 + 0.20 * u_bass - 0.42 * smoothstep(0.22, 0.88, g)); }}',
    '    else {{ col = mix(col, u_deep * 0.94, (0.24 - 0.10 * u_bass) * smoothstep(0.32, 0.92, g)); }}',
    '  }}',
    '  if(u_sparksOn > 0.5){{',
    '    float cell = max(14.0, u_res.y / 22.0);',
    '    vec2 sp = (gl_FragCoord.xy - vec2(0.0, u_sparkRise * cell)) / cell;',
    '    vec2 gid = floor(sp); vec2 fsp = fract(sp) - 0.5;',
    '    float h1 = hash(gid); float h2 = hash(gid + vec2(19.3, 47.1));',
    '    if(h1 > 0.76){{',
    '      vec2 off = vec2(sin(t * (0.6 + h2) + h1 * 12.0) * 0.22, (h2 - 0.5) * 0.35);',
    '      float d = length(fsp - off);',
    '      float r = (0.055 + 0.06 * fract(h1 * 31.7)) * (1.0 + 0.65 * u_punch);',
    '      float glint = 0.28 + 0.72 * (0.5 + 0.5 * sin(t * (1.8 + h2 * 2.5) + h1 * 20.0));',
    '      float glow = smoothstep(r * 2.7, 0.0, d) * glint * (1.0 + 0.55 * u_bass);',
    '      col = mix(col, u_spark, clamp(glow * (u_dark > 0.5 ? 0.90 : 0.58), 0.0, 0.96));',
    '    }}',
    '  }}',
    '  gl_FragColor = vec4(col, 1.0);',
    '}}'
  ].join('\\n');

  /* Probe WebGL on a separate offscreen canvas so failed shaders never lock #mygo-stage-canvas */
  function probeWebGL() {{
    try {{
      var pCanvas = document.createElement('canvas');
      var glOpts = {{ alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' }};
      var pgl = pCanvas.getContext('webgl', glOpts) || pCanvas.getContext('experimental-webgl', glOpts);
      if (!pgl) return false;
      function comp(type, s) {{
        var sh = pgl.createShader(type);
        pgl.shaderSource(sh, s);
        pgl.compileShader(sh);
        return pgl.getShaderParameter(sh, pgl.COMPILE_STATUS);
      }}
      return comp(pgl.VERTEX_SHADER, vsSrc) && comp(pgl.FRAGMENT_SHADER, fsSrc);
    }} catch (e) {{
      return false;
    }}
  }}

  var gl = null;
  var glState = null;
  if (probeWebGL()) {{
    try {{
      var glAttrs = {{ alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' }};
      gl = canvas.getContext('webgl', glAttrs) ||
           canvas.getContext('experimental-webgl', glAttrs);
      if (gl) {{
        function compile(type, src) {{
          var sh = gl.createShader(type);
          gl.shaderSource(sh, src);
          gl.compileShader(sh);
          return gl.getShaderParameter(sh, gl.COMPILE_STATUS) ? sh : null;
        }}
        var vs = compile(gl.VERTEX_SHADER, vsSrc);
        var fs = compile(gl.FRAGMENT_SHADER, fsSrc);
        if (vs && fs) {{
          var prog = gl.createProgram();
          gl.attachShader(prog, vs);
          gl.attachShader(prog, fs);
          gl.linkProgram(prog);
          if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {{
            var buf = gl.createBuffer();
            gl.bindBuffer(gl.ARRAY_BUFFER, buf);
            gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
            var locPos = gl.getAttribLocation(prog, 'a_pos');
            gl.enableVertexAttribArray(locPos);
            gl.vertexAttribPointer(locPos, 2, gl.FLOAT, false, 0, 0);
            glState = {{
              prog: prog,
              uRes: gl.getUniformLocation(prog, 'u_res'),
              uTime: gl.getUniformLocation(prog, 'u_time'),
              uRise: gl.getUniformLocation(prog, 'u_rise'),
              uSparkRise: gl.getUniformLocation(prog, 'u_sparkRise'),
              uBass: gl.getUniformLocation(prog, 'u_bass'),
              uPunch: gl.getUniformLocation(prog, 'u_punch'),
              uFogScale: gl.getUniformLocation(prog, 'u_fogScale'),
              uSparksOn: gl.getUniformLocation(prog, 'u_sparksOn'),
              uDark: gl.getUniformLocation(prog, 'u_dark'),
              uDeep: gl.getUniformLocation(prog, 'u_deep'),
              uFogA: gl.getUniformLocation(prog, 'u_fogA'),
              uFogB: gl.getUniformLocation(prog, 'u_fogB'),
              uFogC: gl.getUniformLocation(prog, 'u_fogC'),
              uSpark: gl.getUniformLocation(prog, 'u_spark')
            }};
          }}
        }}
      }}
    }} catch (e) {{
      glState = null;
    }}
  }}

  var ctx2d = !glState ? canvas.getContext('2d', {{ alpha: false }}) : null;
  var sparks2d = [];
  if (ctx2d) {{
    for (var s = 0; s < 40; s++) {{
      sparks2d.push({{ x: Math.random(), y: Math.random(), r: 1.0 + Math.random() * 1.8, vy: 0.012 + Math.random() * 0.02, ph: Math.random() * Math.PI * 2 }});
    }}
  }}

  var resizePending = true;
  var resizeTimer = 0;
  var prevDraw = 0;
  function applyResize() {{
    var nw = Math.max(1, window.innerWidth || document.documentElement.clientWidth || 1);
    var nh = Math.max(1, window.innerHeight || document.documentElement.clientHeight || 1);
    if (nw === vw && nh === vh && canvas.width > 2 && canvas.height > 2) return;
    vw = nw;
    vh = nh;
    if (glState) {{
      var scale = 0.65;
      canvas.width = Math.max(2, Math.round(vw * scale));
      canvas.height = Math.max(2, Math.round(vh * scale));
      gl.viewport(0, 0, canvas.width, canvas.height);
    }} else if (ctx2d) {{
      var dpr = Math.min(window.devicePixelRatio || 1, 1.25);
      canvas.width = Math.max(2, Math.round(vw * dpr));
      canvas.height = Math.max(2, Math.round(vh * dpr));
      ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
    }}
  }}
  function scheduleResize() {{
    document.documentElement.classList.add('sp-resizing');
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function() {{
      resizeTimer = 0;
      document.documentElement.classList.remove('sp-resizing');
      resizePending = true;
      prevDraw = 0;
      drawFrame(performance.now());
    }}, 140);
  }}
  applyResize();
  resizePending = false;
  window.addEventListener('resize', scheduleResize, {{ passive: true }});
  if (window.ResizeObserver) {{
    try {{ new ResizeObserver(scheduleResize).observe(document.documentElement); }} catch (e) {{}}
  }}

  /* ── Live Trailing Smoke Ribbon on Gamification XP Progress Bar ── */
  var smokePuffs = [];
  var smokeCanvas = null;
  var smokeCtx = null;
  function ensureSmokeCanvas() {{
    if (!state.smoke) {{
      if (smokeCanvas) smokeCanvas.style.display = 'none';
      return null;
    }}
    var outer = document.querySelector('#gamification-widgets-container .progress-bar-outer');
    if (!outer) return null;
    if (!smokeCanvas || !smokeCanvas.isConnected) {{
      smokeCanvas = document.createElement('canvas');
      smokeCanvas.className = 'mygo-xp-smoke-canvas';
      smokeCanvas.setAttribute('aria-hidden', 'true');
      outer.appendChild(smokeCanvas);
      smokeCtx = smokeCanvas.getContext('2d', {{ alpha: true }});
    }}
    smokeCanvas.style.display = 'block';
    if (!resizeTimer) {{
      var w = Math.max(40, outer.clientWidth + 8);
      if (smokeCanvas.width !== w) {{
        smokeCanvas.width = w;
        smokeCanvas.height = 32;
      }}
    }}
    return {{ outer: outer, w: Math.max(40, smokeCanvas.width), ctx: smokeCtx }};
  }}

  function drawXpSmoke(dt) {{
    var info = ensureSmokeCanvas();
    if (!info || !info.ctx) return;
    var inner = info.outer.querySelector('.progress-bar-inner');
    var pct = 0;
    if (inner) {{
      var m = /([0-9.]+)%/.exec(inner.style.width || '');
      pct = m ? Math.max(0, Math.min(100, parseFloat(m[1]))) : (inner.offsetWidth / Math.max(1, info.outer.clientWidth)) * 100;
    }}
    var sctx = info.ctx;
    var sw = info.w;
    sctx.clearRect(0, 0, sw, 32);
    var tipX = 4 + (pct / 100) * Math.max(1, sw - 8);
    var tipY = 16;
    var spawnProb = 0.48 + 0.52 * smoothBass + 0.36 * smoothPunch;
    if (!reducedMotion && Math.random() < spawnProb) {{
      smokePuffs.push({{
        x: tipX, y: tipY + (Math.random() - 0.5) * (3 + 5 * smoothBass),
        vx: -14 - Math.random() * 18 - 26 * smoothBass, vy: -3 - Math.random() * 7 - 11 * smoothPunch,
        r: 2.2 + Math.random() * 2.8 + 2.4 * smoothBass, life: 1.0
      }});
      if (smokePuffs.length > 34) smokePuffs.shift();
    }}
    var ar = cfg.rgb[0], ag = cfg.rgb[1], ab = cfg.rgb[2];
    for (var i = smokePuffs.length - 1; i >= 0; i--) {{
      var p = smokePuffs[i];
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.r += dt * 4.2;
      p.life -= dt * 1.38;
      if (p.life <= 0) {{ smokePuffs.splice(i, 1); continue; }}
      var sg = sctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
      sg.addColorStop(0, 'rgba(' + ar + ',' + ag + ',' + ab + ',' + (p.life * (0.42 + 0.25 * smoothBass)).toFixed(3) + ')');
      sg.addColorStop(1, 'rgba(' + ar + ',' + ag + ',' + ab + ',0)');
      sctx.fillStyle = sg;
      sctx.beginPath();
      sctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      sctx.fill();
    }}
  }}

  var startMs = performance.now();
  var lastMs = startMs;

  function drawFrame(now) {{
    if (resizePending || canvas.width <= 2 || canvas.height <= 2) {{
      resizePending = false;
      applyResize();
    }}
    var dt = Math.min(0.08, Math.max(0.001, (now - lastMs) / 1000));
    lastMs = now;
    var t = (now - startMs) / 1000;
    var dark = isDark();
    var mDef = (MOODS[state.mood] || MOODS.partita)[dark ? 'dark' : 'light'];
    var fogScale = state.fog ? (mDef.strength * cfg.fogScale) : 0.0;

    if (!state.bass) {{
      targetBass = 0.0;
      targetPunch = 0.0;
    }}
    smoothBass += (targetBass - smoothBass) * (targetBass > smoothBass ? 0.36 : 0.12);
    smoothPunch += (targetPunch - smoothPunch) * (targetPunch > smoothPunch ? 0.50 : 0.14);
    if (!reducedMotion) {{
      risePhase += dt * (0.045 + 0.36 * smoothBass + 0.24 * smoothPunch);
      sparkPhase += dt * (0.85 + 2.20 * smoothBass + 1.40 * smoothPunch);
    }}
    if (eqBars.length === 3) {{
      var h0 = 3 + smoothBass * 7 + Math.sin(t * 6.0) * (0.8 + smoothBass * 1.5);
      var h1 = 4 + smoothPunch * 8 + smoothBass * 5;
      var h2 = 3 + smoothBass * 6.5 + Math.cos(t * 5.2) * (0.8 + smoothBass * 1.5);
      eqBars[0].style.height = Math.max(2.5, Math.min(11, h0)).toFixed(1) + 'px';
      eqBars[1].style.height = Math.max(3, Math.min(11, h1)).toFixed(1) + 'px';
      eqBars[2].style.height = Math.max(2.5, Math.min(11, h2)).toFixed(1) + 'px';
    }}

    if (glState) {{
      gl.useProgram(glState.prog);
      gl.uniform2f(glState.uRes, canvas.width, canvas.height);
      gl.uniform1f(glState.uTime, t);
      gl.uniform1f(glState.uRise, risePhase);
      gl.uniform1f(glState.uSparkRise, sparkPhase);
      gl.uniform1f(glState.uBass, smoothBass);
      gl.uniform1f(glState.uPunch, smoothPunch);
      gl.uniform1f(glState.uFogScale, fogScale);
      gl.uniform1f(glState.uSparksOn, state.sparks ? 1.0 : 0.0);
      gl.uniform1f(glState.uDark, dark ? 1.0 : 0.0);
      gl.uniform3fv(glState.uDeep, mDef.deep);
      gl.uniform3fv(glState.uFogA, mDef.fogA);
      gl.uniform3fv(glState.uFogB, mDef.fogB);
      gl.uniform3fv(glState.uFogC, mDef.fogC);
      gl.uniform3fv(glState.uSpark, mDef.spark);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }} else if (ctx2d) {{
      var deepRgb = mDef.deep.map(function(v) {{ return Math.round(v * 255); }});
      ctx2d.fillStyle = 'rgb(' + deepRgb.join(',') + ')';
      ctx2d.fillRect(0, 0, vw, vh);
      if (fogScale > 0.01) {{
        var rgbA = mDef.fogA.map(function(v) {{ return Math.round(v * 255); }});
        var rgbB = mDef.fogB.map(function(v) {{ return Math.round(v * 255); }});
        var rgbC = mDef.fogC.map(function(v) {{ return Math.round(v * 255); }});
        var boost = 1.0 + 0.65 * smoothBass;
        var driftY = Math.sin(risePhase * 1.4) * 0.12;
        var g1 = ctx2d.createRadialGradient(vw * (0.26 + Math.sin(t * 0.18) * 0.10), vh * (0.38 + driftY), 0, vw * 0.28, vh * 0.38, Math.max(vw, vh) * (0.68 + 0.12 * smoothBass));
        g1.addColorStop(0, 'rgba(' + rgbA.join(',') + ',' + Math.min(0.88, 0.52 * fogScale * boost).toFixed(3) + ')');
        g1.addColorStop(1, 'rgba(' + rgbA.join(',') + ',0)');
        ctx2d.fillStyle = g1;
        ctx2d.fillRect(0, 0, vw, vh);
        var g2 = ctx2d.createRadialGradient(vw * (0.74 + Math.cos(t * 0.15) * 0.09), vh * (0.44 - driftY), 0, vw * 0.72, vh * 0.44, Math.max(vw, vh) * (0.62 + 0.12 * smoothPunch));
        g2.addColorStop(0, 'rgba(' + rgbB.join(',') + ',' + Math.min(0.85, 0.45 * fogScale * boost).toFixed(3) + ')');
        g2.addColorStop(1, 'rgba(' + rgbB.join(',') + ',0)');
        ctx2d.fillStyle = g2;
        ctx2d.fillRect(0, 0, vw, vh);
        var g3 = ctx2d.createRadialGradient(vw * 0.50, vh * (0.76 + Math.cos(risePhase) * 0.08), 0, vw * 0.50, vh * 0.76, Math.max(vw, vh) * (0.55 + 0.10 * smoothBass));
        g3.addColorStop(0, 'rgba(' + rgbC.join(',') + ',' + Math.min(0.75, 0.34 * fogScale * boost).toFixed(3) + ')');
        g3.addColorStop(1, 'rgba(' + rgbC.join(',') + ',0)');
        ctx2d.fillStyle = g3;
        ctx2d.fillRect(0, 0, vw, vh);
      }}
      if (state.sparks) {{
        var spRgb = mDef.spark.map(function(v) {{ return Math.round(v * 255); }});
        for (var i = 0; i < sparks2d.length; i++) {{
          var p = sparks2d[i];
          if (!reducedMotion) {{
            p.y -= p.vy * dt * (1.0 + 2.4 * smoothBass + 1.4 * smoothPunch);
            if (p.y < -0.04) {{ p.y = 1.04; p.x = Math.random(); }}
          }}
          var a = Math.min(1.0, (0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 1.8 + p.ph))) * (0.70 + 0.40 * smoothBass));
          ctx2d.beginPath();
          ctx2d.arc((p.x + Math.sin(t * 0.4 + p.ph) * 0.015) * vw, p.y * vh, p.r * (1.0 + 0.55 * smoothPunch), 0, Math.PI * 2);
          ctx2d.fillStyle = 'rgba(' + spRgb.join(',') + ',' + a.toFixed(3) + ')';
          ctx2d.fill();
        }}
      }}
    }}

    drawXpSmoke(dt);
  }}

  function loop(now) {{
    requestAnimationFrame(loop);
    if (document.hidden) return;
    if (now - prevDraw < 33) return;
    prevDraw = now;
    drawFrame(now);
  }}
  drawFrame(performance.now());
  if (!reducedMotion) requestAnimationFrame(loop);

  /* ── Optional Home Screen Fireworks Celebration ── */
  var fwCanvas = document.createElement('canvas');
  fwCanvas.id = 'mygo-home-fw';
  fwCanvas.setAttribute('aria-hidden', 'true');
  document.body.appendChild(fwCanvas);
  var fwCtx = fwCanvas.getContext('2d', {{ alpha: true }});
  var fwParts = [];
  var fwRaf = 0;
  var fwLast = 0;
  function launchHomeFireworks() {{
    if (!fwCtx) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    var w = Math.max(1, window.innerWidth || 800);
    var h = Math.max(1, window.innerHeight || 600);
    fwCanvas.width = Math.round(w * dpr);
    fwCanvas.height = Math.round(h * dpr);
    fwCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var pal = isDark() ? ['#F5D58A', '#FF70A6', '#8FD4A4', '#6BC5F0', '#C77DFF'] : ['#C68B2C', '#C85A4A', '#3F875D', '#3D6FA6', '#9B5EA8'];
    for (var b = 0; b < 3; b++) {{
      (function(idx) {{
        setTimeout(function() {{
          var cx = w * (0.22 + Math.random() * 0.56);
          var cy = h * (0.18 + Math.random() * 0.28);
          var col = pal[Math.floor(Math.random() * pal.length)];
          for (var i = 0; i < 38; i++) {{
            var ang = (Math.PI * 2 * i) / 38 + (Math.random() - 0.5) * 0.2;
            var spd = 110 + Math.random() * 170;
            fwParts.push({{ x: cx, y: cy, vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd - 20, r: 1.8 + Math.random() * 1.8, life: 1.0, col: col }});
          }}
          if (!fwRaf) {{
            fwLast = performance.now();
            fwRaf = requestAnimationFrame(fwTick);
          }}
        }}, idx * 140);
      }})(b);
    }}
  }}
  window.__mygoHomeFirework = launchHomeFireworks;
  function fwTick(now) {{
    var dt = Math.min(0.04, Math.max(0.001, (now - fwLast) / 1000));
    fwLast = now;
    var w = Math.max(1, window.innerWidth || 800);
    var h = Math.max(1, window.innerHeight || 600);
    fwCtx.clearRect(0, 0, w, h);
    for (var i = fwParts.length - 1; i >= 0; i--) {{
      var p = fwParts[i];
      p.vx *= Math.pow(0.30, dt);
      p.vy *= Math.pow(0.30, dt);
      p.vy += 170 * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.life -= dt * 0.9;
      if (p.life <= 0) {{ fwParts.splice(i, 1); continue; }}
      fwCtx.globalAlpha = Math.max(0, p.life);
      fwCtx.fillStyle = p.col;
      fwCtx.beginPath();
      fwCtx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      fwCtx.fill();
    }}
    fwCtx.globalAlpha = 1.0;
    if (fwParts.length > 0) fwRaf = requestAnimationFrame(fwTick);
    else {{ fwRaf = 0; fwCtx.clearRect(0, 0, w, h); }}
  }}

  /* ── Floating Liquid-Glass Stage Pill Control ── */
  var ctl = document.createElement('div');
  ctl.id = 'mygo-stage-ctl';
  ctl.innerHTML =
    '<div id="mygo-stage-pop" role="dialog" aria-label="Atmosphere">' +
      '<div class="mygo-pop-title">' + L.title + '</div>' +
      '<div class="mygo-mood-grid">' +
        '<button type="button" class="mygo-mood-btn" data-mood="partita">' + L.partita + '</button>' +
        '<button type="button" class="mygo-mood-btn" data-mood="forest">' + L.forest + '</button>' +
        '<button type="button" class="mygo-mood-btn" data-mood="cassette">' + L.cassette + '</button>' +
        '<button type="button" class="mygo-mood-btn" data-mood="still">' + L.still + '</button>' +
      '</div>' +
      '<div class="mygo-fx-row">' +
        '<button type="button" class="mygo-fx-btn" data-fx="fog">' + L.fog + '</button>' +
        '<button type="button" class="mygo-fx-btn" data-fx="sparks">' + L.sparks + '</button>' +
        '<button type="button" class="mygo-fx-btn" data-fx="smoke">' + L.smoke + '</button>' +
        '<button type="button" class="mygo-fx-btn" data-fx="bass">' + L.bass + '</button>' +
      '</div>' +
      '<button type="button" class="mygo-fw-home-btn" id="mygo-home-fw-btn">' + L.celebrate + '</button>' +
      '<div id="mygo-bass-hint">' + L.permText + '<button type="button" id="mygo-bass-perm-btn">' + L.permBtn + '</button></div>' +
    '</div>' +
    '<button type="button" id="mygo-stage-pill" title="' + L.pillTip + '"><span class="mygo-eq"><i></i><i></i><i></i></span><span id="mygo-stage-name">' + L.partita + '</span></button>';
  document.body.appendChild(ctl);

  var pill = document.getElementById('mygo-stage-pill');
  var pop = document.getElementById('mygo-stage-pop');
  var nameEl = document.getElementById('mygo-stage-name');
  eqBars = Array.prototype.slice.call(pill.querySelectorAll('.mygo-eq i'));
  bassHintEl = document.getElementById('mygo-bass-hint');
  var permBtn = document.getElementById('mygo-bass-perm-btn');
  if (permBtn) {{
    permBtn.addEventListener('click', function() {{
      if (window.pycmd) window.pycmd('pycmd:synapsepro:mygo_bass_perm');
    }});
  }}
  var homeFwBtn = document.getElementById('mygo-home-fw-btn');
  if (homeFwBtn) {{
    homeFwBtn.addEventListener('click', function() {{
      launchHomeFireworks();
    }});
  }}

  var MOOD_HM_ACCENT = {{
    partita:  {{ light: '#619971', dark: '#8FD4A4' }},
    forest:   {{ light: '#4E8C6E', dark: '#72C99A' }},
    cassette: {{ light: '#C87A42', dark: '#E59B5E' }},
    still:    {{ light: '#646A65', dark: '#9CA49E' }}
  }};

  function syncHeatmapAccent() {{
    var hm = document.getElementById('sp-native-heatmap');
    if (!hm) return;
    var pair = MOOD_HM_ACCENT[state.mood] || MOOD_HM_ACCENT.partita;
    hm.style.setProperty('--hm-accent', isDark() ? pair.dark : pair.light);
  }}

  function syncCtl() {{
    nameEl.textContent = (MOODS[state.mood] || MOODS.partita).label;
    Array.prototype.forEach.call(ctl.querySelectorAll('.mygo-mood-btn'), function(b) {{
      b.classList.toggle('on', b.dataset.mood === state.mood);
    }});
    Array.prototype.forEach.call(ctl.querySelectorAll('.mygo-fx-btn'), function(b) {{
      b.classList.toggle('on', !!state[b.dataset.fx]);
    }});
    syncHeatmapAccent();
  }}
  syncCtl();

  pill.addEventListener('click', function(e) {{
    e.stopPropagation();
    pop.classList.toggle('open');
  }});
  pop.addEventListener('click', function(e) {{ e.stopPropagation(); }});
  document.addEventListener('click', function() {{ pop.classList.remove('open'); }});

  Array.prototype.forEach.call(ctl.querySelectorAll('.mygo-mood-btn'), function(b) {{
    b.addEventListener('click', function() {{
      state.mood = b.dataset.mood;
      if (window.pycmd) window.pycmd('pycmd:synapsepro:mygo_mood:' + state.mood);
      syncCtl();
      drawFrame(performance.now());
    }});
  }});
  Array.prototype.forEach.call(ctl.querySelectorAll('.mygo-fx-btn'), function(b) {{
    b.addEventListener('click', function() {{
      var fx = b.dataset.fx;
      state[fx] = !state[fx];
      if (fx === 'bass') {{
        if (!state.bass) {{
          targetBass = 0.0;
          targetPunch = 0.0;
        }}
        if (bassHintEl) {{
          bassHintEl.classList.toggle('show', state.bass && bassStatus === 'permission');
        }}
        if (window.pycmd) window.pycmd('pycmd:synapsepro:mygo_bass:' + (state.bass ? '1' : '0'));
      }} else {{
        var map = {{ fog: STORE_FOG, sparks: STORE_SPARKS, smoke: STORE_SMOKE }};
        try {{ localStorage.setItem(map[fx], state[fx] ? '1' : '0'); }} catch (e) {{}}
      }}
      syncCtl();
      drawFrame(performance.now());
    }});
  }});
}})({cfg});
</script>"""
