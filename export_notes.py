# -*- coding: utf-8 -*-
"""Export Notes (HTML & PDF) integrated into Study Atelier.

Supports exporting Anki notes by Deck, Tag (with hierarchical parent tag
expansion & Chinese natural sort), Date, or Study Schedules into clean
book-like HTML and optional headless-Chrome PDF.
"""

from __future__ import annotations

import html
import os
import platform
import random
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from aqt.utils import showInfo, tooltip

try:
    from .mygo_stage import is_zh_lang
except Exception:
    def is_zh_lang(_settings=None) -> bool:  # type: ignore
        return False


DEFAULT_EXPORT_CONFIG: Dict[str, Any] = {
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
    "export_skip_text_patterns": [],
}


def get_export_config(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Read Export Notes configuration from Study Atelier settings."""
    src = settings or {}
    return {
        "include_tags": bool(src.get("export_include_tags", DEFAULT_EXPORT_CONFIG["export_include_tags"])),
        "export_pdf": bool(src.get("export_pdf", DEFAULT_EXPORT_CONFIG["export_pdf"])),
        "apply_active_recall": bool(src.get("export_apply_active_recall", DEFAULT_EXPORT_CONFIG["export_apply_active_recall"])),
        "img_display": str(src.get("export_img_display", DEFAULT_EXPORT_CONFIG["export_img_display"]) or "inline-block"),
        "export_individual_notes": bool(src.get("export_individual_notes", DEFAULT_EXPORT_CONFIG["export_individual_notes"])),
        "skip_link_tts": bool(src.get("export_skip_link_tts", DEFAULT_EXPORT_CONFIG["export_skip_link_tts"])),
        "random_sorts": bool(src.get("export_random_sorts", DEFAULT_EXPORT_CONFIG["export_random_sorts"])),
        "skip_tts_fields": list(src.get("export_skip_tts_fields", DEFAULT_EXPORT_CONFIG["export_skip_tts_fields"])),
        "skip_tags_tts": bool(src.get("export_skip_tags_tts", DEFAULT_EXPORT_CONFIG["export_skip_tags_tts"])),
        "show_field_names": bool(src.get("export_show_field_names", DEFAULT_EXPORT_CONFIG["export_show_field_names"])),
        "skip_text_patterns": list(src.get("export_skip_text_patterns", DEFAULT_EXPORT_CONFIG["export_skip_text_patterns"])),
    }


video_styles = """
.video-container { margin: 10px 0; }
.video-placeholder { position: relative; cursor: pointer; }
.play-button {
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: 68px; height: 48px; background-color: rgba(0, 0, 0, 0.7);
    border-radius: 14px; cursor: pointer;
}
.play-button::before {
    content: ''; position: absolute; top: 50%; left: 55%;
    transform: translate(-50%, -50%);
    border-style: solid; border-width: 12px 0 12px 20px;
    border-color: transparent transparent transparent white;
}
.play-button:hover { background-color: red; }
"""

video_script = """
<script>
document.addEventListener('click', function(e) {
    const container = e.target.closest('.video-container');
    if (!container) return;
    const placeholder = container.querySelector('.video-placeholder');
    if (!placeholder) return;
    const videoId = container.dataset.videoId;
    const startParam = container.dataset.start || '';
    const iframe = document.createElement('iframe');
    iframe.width = '100%';
    iframe.height = '100%';
    iframe.src = `https://www.youtube.com/embed/${videoId}?${startParam.slice(1)}`;
    iframe.title = 'YouTube video player';
    iframe.frameBorder = '0';
    iframe.style.position = 'absolute';
    iframe.style.top = '0';
    iframe.style.left = '0';
    iframe.style.borderRadius = '15px';
    iframe.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share';
    iframe.allowFullscreen = true;
    placeholder.innerHTML = '';
    placeholder.appendChild(iframe);
});
</script>
"""

active_recall = """
u {
  text-decoration-color: black !important;
  color: transparent !important;
}
u:hover {
  all: revert !important;
}
"""


def build_bieji_export_styles(img_display: str, font_url: Optional[str] = None) -> str:
    """Build clean book-like HTML/Print styles for exported notes."""
    font_face = ""
    if font_url:
        font_face = f"@font-face {{ font-family: bieji; src: url('{font_url}'); font-display: swap; }}"

    return (r'''
__FONT_FACE__
:root {
  color-scheme: light;
  --page: #f3f0e9;
  --paper: #fffefa;
  --ink: #20201f;
  --muted: #77736c;
  --line: #ddd6ca;
  --accent: #3b7a57;
  --shadow: 0 8px 28px rgba(72, 58, 41, 0.08);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  color: var(--ink);
  background: var(--page);
  font-family: bieji, "Songti SC", "Noto Serif CJK SC", "PingFang SC", serif;
  font-size: 18px;
  line-height: 2;
  letter-spacing: .04em;
}
a { color: inherit; }
.export-header {
  padding: 56px 28px 42px;
  color: #fff;
  background: linear-gradient(135deg, #28352d, #3b634b);
}
.export-header-inner { max-width: 980px; margin: 0 auto; }
.export-header h1 {
  margin: 0 0 12px;
  font-size: clamp(32px, 5.5vw, 56px);
  line-height: 1.25;
  letter-spacing: .05em;
}
.export-header p { margin: 6px 0 0; color: rgba(255,255,255,.82); line-height: 1.7; }
.export-shell {
  display: grid;
  grid-template-columns: minmax(230px, 290px) minmax(0, 780px);
  gap: 42px;
  max-width: 1160px;
  margin: 36px auto 80px;
  padding: 0 24px;
  align-items: start;
}
.toc {
  position: sticky;
  top: 24px;
  max-height: calc(100vh - 48px);
  overflow: auto;
  padding: 22px 20px;
  background: rgba(255,254,250,.94);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: var(--shadow);
}
.toc h2 { margin: 0 0 16px; font-size: 18px; }
.toc ul { list-style: none; padding: 0; margin: 0; }
.toc li + li { margin-top: 8px; }
.toc a { display: flex; justify-content: space-between; gap: 12px; text-decoration: none; }
.toc a:hover { color: var(--accent); }
.toc small { color: #aaa39a; font-variant-numeric: tabular-nums; }
.toc-tree ul {
  margin: 9px 0 0 10px;
  padding-left: 13px;
  border-left: 2px solid #e7e0d6;
}
.toc-label { display: block; line-height: 1.5; }
.toc-book { font-weight: 800; }
.toc-section { color: #4f4b46; font-size: 14px; font-weight: 700; }
.toc-chapter a { color: #68635d; font-size: 13px; line-height: 1.5; }
main { min-width: 0; }
.book-part { scroll-margin-top: 24px; }
.book-part + .book-part { margin-top: 64px; }
.book-part > h2 {
  margin: 0 0 26px;
  padding-bottom: 12px;
  border-bottom: 2px solid #3d3732;
  font-size: 26px;
  line-height: 1.35;
}
.book-part > h2 span,
.part-group > h3 span,
.chapter > h4 span {
  float: right;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
}
.part-group { margin-top: 44px; scroll-margin-top: 24px; }
.part-group > h3 {
  margin: 0 0 24px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--line);
  color: #4f4b46;
  font-size: 22px;
  line-height: 1.45;
}
.chapter { scroll-margin-top: 24px; }
.chapter + .chapter { margin-top: 44px; }
.chapter > h3 {
  margin: 0 0 18px;
  color: var(--accent);
  font-size: 20px;
  line-height: 1.45;
}
.chapter > h3 span {
  float: right;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
}
.chapter > h4 {
  margin: 0 0 18px;
  color: var(--accent);
  font-size: 20px;
  line-height: 1.45;
}
.anki-note {
  position: relative;
  margin: 0 0 20px;
  padding: 28px 30px;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: var(--shadow);
  overflow-wrap: anywhere;
}
.anki-note hr, .separator {
  height: 0;
  margin: 20px 0;
  border: 0;
  border-top: 1px solid var(--line);
}
.book-intro {
  padding: 34px;
  border-top: 4px solid var(--accent);
}
.book-intro-label {
  margin-bottom: 20px;
  color: var(--accent);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: .18em;
}
.book-intro table { width: 100%; }
.book-intro td { vertical-align: middle; }
.book-intro .field_1 { color: #4f4b46; }
.mytag, .tags {
  display: block;
  width: 95%;
  margin: 0 0 18px;
  overflow: hidden;
  color: transparent;
  background: linear-gradient(to right, #201f1d 0%, #77736c 58%, transparent 96%);
  background-clip: text;
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight: 700;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.myref {
  margin-top: 14px;
  padding: 12px 16px;
  border-radius: 10px;
  border-left: 2.5px solid rgba(59, 122, 87, 0.30);
  background: rgba(59, 122, 87, 0.04);
  color: #5c574f;
  font-size: 0.90em;
  line-height: 1.82;
}
.myref a { color: inherit; text-decoration: underline; }
.wr-ref-row.is-ref-collapsed .wr-ref-text {
  max-height: 126px;
  overflow: hidden;
  cursor: pointer;
  -webkit-mask-image: linear-gradient(to bottom, #000 0%, #000 56%, transparent 100%);
  mask-image: linear-gradient(to bottom, #000 0%, #000 56%, transparent 100%);
}
.bj-ref-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
  padding-top: 4px;
}
.wr-ref-row:not(.is-ref-collapsed) .bj-ref-bar {
  margin-top: 10px;
  border-top: 1px dashed rgba(59, 122, 87, 0.16);
  padding-top: 8px;
}
.bj-ref-toggle {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid rgba(59, 122, 87, 0.22);
  background: rgba(59, 122, 87, 0.09);
  color: #3f664f;
  font-family: inherit;
  font-size: 0.80em;
  line-height: 1.3;
  letter-spacing: 0.02em;
  padding: 3px 12px;
  border-radius: 999px;
  cursor: pointer;
}
.bj-ref-toggle:hover {
  background: rgba(59, 122, 87, 0.18);
  border-color: rgba(59, 122, 87, 0.38);
}
details.bj-fold { margin: 12px 0 0; }
details.bj-fold > summary {
  display: inline-block;
  cursor: pointer;
  list-style: none;
  outline: none;
  font-size: 0.78em;
  letter-spacing: 0.04em;
  color: #54665b;
  padding: 3px 12px;
  border-radius: 999px;
  background: rgba(59, 122, 87, 0.09);
  border: 1px solid rgba(59, 122, 87, 0.16);
}
details.bj-fold > summary::-webkit-details-marker { display: none; }
details.bj-fold[open] > summary { background: rgba(59, 122, 87, 0.18); color: #2c5c40; }
.bj-fold-body {
  margin-top: 8px;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(59, 122, 87, 0.04);
  font-size: 0.86em;
  line-height: 1.75;
}
.field-name { color: var(--accent); font-size: 13px; font-style: normal; }
b, strong {
  padding: 2px 4px;
  color: #fff;
  background: #ea4335;
  border-radius: 5px;
}
i, em:not(.myref) {
  padding: 2px 4px;
  color: #fff;
  background: #34a853;
  border-radius: 5px;
  font-style: normal;
}
u {
  padding: 0 3px 2px;
  color: transparent;
  border-bottom: 2px solid #1d1d1f;
  text-decoration: none;
}
u:hover { color: #4285f4; font-weight: 700; }
img {
  display: __IMG_DISPLAY__;
  max-width: 100%;
  height: auto;
  margin: 12px 0;
  border: 1px solid #ddd6ca;
  border-radius: 10px;
}
.book-intro img { max-width: min(220px, 32vw); border-radius: 4px; }
iframe { max-width: 100%; margin: 20px auto; }
.footer {
  max-width: 780px;
  margin: -42px auto 48px;
  padding: 0 24px;
  color: var(--muted);
  font-size: 13px;
  text-align: right;
}
.footer a { color: var(--accent); text-decoration: none; }
.back-to-top {
  position: fixed;
  right: 22px;
  bottom: 22px;
  width: 42px;
  height: 42px;
  color: #fff;
  background: #28352d;
  border-radius: 50%;
  line-height: 42px;
  text-align: center;
  text-decoration: none;
  box-shadow: var(--shadow);
}
.print-frontmatter { display: none; }
@media (max-width: 860px) {
  .export-header { padding: 38px 22px 30px; }
  .export-shell { display: block; margin-top: 24px; padding: 0 16px; }
  .toc { position: static; max-height: none; margin-bottom: 28px; }
  .anki-note { padding: 22px 20px; }
  .book-intro table, .book-intro tbody, .book-intro tr, .book-intro td { display: block; width: 100%; }
  .book-intro td:first-child { padding: 0 !important; }
  .footer { margin-top: -46px; padding: 0 16px; }
}
@media print {
  @page { size: A4; margin: 12mm; }
  html, body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { background: #fff; font-size: 14px; }
  .export-header { margin: -12mm -12mm 10mm; padding: 18mm 14mm 12mm; }
  .export-header h1 { font-size: 34px; }
  .print-frontmatter { display: block; margin: 0 0 10mm; break-after: page; }
  .print-frontmatter > h2 {
    margin: 0 0 7mm; padding-bottom: 3mm;
    border-bottom: 2px solid #3d3732; font-size: 26px;
  }
  .export-shell { display: block; max-width: none; margin: 0; padding: 0; }
  .toc { display: none; }
  .back-to-top { display: none; }
  .screen-book-intro { display: none; }
  .bj-ref-bar { display: none !important; }
  .wr-ref-row.is-ref-collapsed .wr-ref-text {
    max-height: none !important;
    overflow: visible !important;
    -webkit-mask-image: none !important;
    mask-image: none !important;
  }
  .anki-note { padding: 20px 22px; box-shadow: none; break-inside: avoid; }
  .book-intro { break-inside: auto; }
  .book-intro table { break-inside: avoid; }
  .book-part > h2, .part-group > h3, .chapter > h3, .chapter > h4 { break-after: avoid; }
  .footer { margin: 24px 0 0; }
}
''').replace("__FONT_FACE__", font_face).replace("__IMG_DISPLAY__", img_display)


def prepare_export_font(media_dir: str, images_dir: str, relative_path: str = "") -> Optional[str]:
    """Use system serif/humanist fonts in the public release."""
    return None


def format_tag_segment(segment: str) -> str:
    match = re.match(r'^(\u7b2c[^_]+\u90e8分)_(.+)$', segment)
    if match:
        return f"{match.group(1)}：{match.group(2)}"
    match = re.match(r'^(\u7b2c\d+\u7ae0)_(.+)$', segment)
    if match:
        return f"{match.group(1)}　{match.group(2)}"
    return segment.replace("_", "　")


def _chinese_number_value(token: str) -> int:
    digits = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3,
              "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    units = {"十": 10, "百": 100, "千": 1000}
    if not any(char in units for char in token):
        return int("".join(str(digits[char]) for char in token))
    total = 0
    pending = 0
    for char in token:
        if char in digits:
            pending = digits[char]
        elif char in units:
            unit = units[char]
            total += (pending or 1) * unit
            pending = 0
    return total + pending


def natural_sort_key(value: Any) -> Tuple[Tuple[int, Any], ...]:
    """Natural sort key supporting both Arabic and Chinese numerals."""
    tokens = re.split(r'(\d+|[零〇一二两三四五六七八九十百千]+)', str(value))
    key = []
    for token in tokens:
        if not token:
            continue
        if token.isdigit():
            key.append((1, int(token)))
        elif re.fullmatch(r'[零〇一二两三四五六七八九十百千]+', token):
            key.append((1, _chinese_number_value(token)))
        else:
            key.append((0, token.casefold()))
    return tuple(key)


def choose_hierarchy_prefix(entries: List[Dict[str, Any]]) -> Optional[Tuple[str, str]]:
    scope_entries = [entry for entry in entries if not entry["is_intro"]] or entries
    stats: Dict[Tuple[str, str], Tuple[int, int]] = {}
    for entry in scope_entries:
        per_entry: Dict[Tuple[str, str], int] = {}
        for tag in entry["tags"]:
            parts = tag.split("::")
            if len(parts) < 2:
                continue
            prefix = (parts[0], parts[1])
            per_entry[prefix] = max(per_entry.get(prefix, 0), len(parts))
        for prefix, depth in per_entry.items():
            count, depth_sum = stats.get(prefix, (0, 0))
            stats[prefix] = (count + 1, depth_sum + depth)
    if not stats:
        return None
    return max(
        stats,
        key=lambda prefix: (
            stats[prefix][0],
            stats[prefix][1],
            prefix[0] == "A1Book",
            prefix,
        ),
    )


def format_collection_title(root: str, name: str) -> str:
    if not name:
        return "Notes"
    return f"《{name}》" if root == "A1Book" else name


def derive_export_context(entries: List[Dict[str, Any]]) -> Dict[str, str]:
    if not entries:
        return {"root": "", "book": "", "title": "Notes", "section": "笔记", "chapter": "笔记", "scope": ""}
    hierarchy_prefix = choose_hierarchy_prefix(entries)
    if not hierarchy_prefix:
        return {"root": "", "book": "", "title": "Notes", "section": "笔记", "chapter": "笔记", "scope": ""}

    paths = []
    scope_entries = [entry for entry in entries if not entry["is_intro"]] or entries
    for entry in scope_entries:
        candidates = []
        for tag in entry["tags"]:
            parts = tag.split("::")
            if len(parts) >= 2 and tuple(parts[:2]) == hierarchy_prefix:
                candidates.append(tag)
        if candidates:
            paths.append(max(candidates, key=lambda tag: tag.count("::")).split("::"))

    if not paths:
        return {"root": "", "book": "", "title": "Notes", "section": "笔记", "chapter": "笔记", "scope": ""}

    parts: List[str] = []
    for segments in zip(*paths):
        if len(set(segments)) != 1:
            break
        parts.append(segments[0])
    root = parts[0] if parts else ""
    book = parts[1] if len(parts) > 1 else ""
    section = format_tag_segment(parts[2]) if len(parts) > 2 else "全书"
    chapter = format_tag_segment(parts[3]) if len(parts) > 3 else section
    default_scope = "全书笔记" if root == "A1Book" else ""
    scope = " · ".join(format_tag_segment(part) for part in parts[2:]) or default_scope
    title = format_collection_title(root, book)
    return {"root": root, "book": book, "title": title, "section": section, "chapter": chapter, "scope": scope}


def get_entry_hierarchy(
    entry: Dict[str, Any],
    hierarchy_prefix: Optional[Tuple[str, str]] = None,
    selected_tag: Optional[str] = None,
) -> Dict[str, str]:
    candidates = []
    for tag in entry["tags"]:
        if selected_tag and not tag_within_scope(tag, selected_tag):
            continue
        parts = tag.split("::")
        if len(parts) < 2:
            continue
        if hierarchy_prefix and tuple(part.casefold() for part in parts[:2]) != tuple(part.casefold() for part in hierarchy_prefix):
            continue
        candidates.append(tag)
    if not candidates:
        return {"root": "", "book": "未分类", "section": "未分部分", "chapter": "未分章节"}
    scope_tag = min(candidates, key=lambda tag: tag.count("::")) if entry["is_intro"] else max(candidates, key=lambda tag: tag.count("::"))
    parts = scope_tag.split("::")
    return {
        "root": parts[0] if parts else "",
        "book": parts[1] if len(parts) > 1 else "未分类",
        "section": format_tag_segment(parts[2]) if len(parts) > 2 else "未分部分",
        "chapter": " · ".join(format_tag_segment(part) for part in parts[3:]) if len(parts) > 3 else "",
    }


def make_links_tts_invisible(html_content: str, skip_tts: bool = False) -> str:
    if skip_tts:
        return re.sub(r'<a\s+href="([^"]*)"([^>]*)>', r'<a href="\1" aria-hidden="true"\2>', html_content)
    return html_content


def process_youtube_titles(field_content: str, field_name: str) -> str:
    if field_name == "引用":
        return re.sub(
            r'<yt-title>(.*?)</yt-title>',
            r'<span aria-hidden="true"><yt-title>\1</yt-title></span>',
            field_content,
            flags=re.DOTALL,
        )
    return field_content


def make_field_tts_invisible(field_content: str, field_name: str, skip_tts_fields: List[str]) -> str:
    processed_content = process_youtube_titles(field_content, field_name)
    if field_name in skip_tts_fields:
        return f'<span aria-hidden="true">{processed_content}</span>'
    return processed_content


def process_video_iframes(html_content: str) -> str:
    iframe_pattern = r'<iframe[^>]*src="([^"]*youtube[^"]*)"[^>]*>.*?</iframe>'

    def replace_iframe(match):
        iframe = match.group(0)
        src = match.group(1)
        video_id = re.search(r'embed/([^/?]+)', src)
        start_time = re.search(r'start=(\d+)', src)
        if not video_id:
            return iframe
        vid = video_id.group(1)
        start_param = f"&start={start_time.group(1)}" if start_time else ""
        custom_attrs = {}
        for attr_match in re.finditer(r'(\w+(?:-\w+)*)="([^"]*)"', iframe):
            attr_name, attr_value = attr_match.group(1), attr_match.group(2)
            if attr_name not in ['src', 'width', 'height', 'frameborder', 'style', 'class']:
                custom_attrs[attr_name] = attr_value
        style_match = re.search(r'style="([^"]*)"', iframe)
        original_style = style_match.group(1) if style_match else ''
        class_match = re.search(r'class="([^"]*)"', iframe)
        original_class = class_match.group(1) if class_match else ''
        custom_attrs_str = ' '.join(f'{k}="{v}"' for k, v in custom_attrs.items())
        thumbnail_url = f"https://img.youtube.com/vi/{vid}/maxresdefault.jpg"
        return f'''
        <div class="video-container {original_class}" style="{original_style}" data-video-id="{vid}" data-start="{start_param}" {custom_attrs_str}>
            <div class="video-placeholder" style="position: relative; width: 100%; padding-bottom: 56.25%;">
                <img src="{thumbnail_url}" alt="Video thumbnail for {vid}" style="width: 100%; height: 100%; position: absolute; top: 0; left: 0; border-radius: 15px; cursor: pointer;">
                <div class="play-button"></div>
            </div>
        </div>
        '''

    return re.sub(iframe_pattern, replace_iframe, html_content)


def make_text_tts_invisible(content: str, skip_patterns: List[str]) -> str:
    if not skip_patterns:
        return content
    for pattern in skip_patterns:
        try:
            regex = re.compile(f'({pattern})')
            content = regex.sub(r'<span aria-hidden="true">\1</span>', content)
        except re.error:
            continue
    return content


def sanitize_filename(filename: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', '_', filename)


def copy_images_and_modify_html(html_content: str, media_dir: str, images_dir: str, relative_path: str = "") -> Tuple[str, bool]:
    img_tags = re.findall(r'<img[^>]+src="([^">]+)"', html_content)
    has_local_images = False
    for img_path in img_tags:
        if img_path.startswith(('http://', 'https://', '//')):
            continue
        full_img_path = os.path.join(media_dir, img_path)
        if os.path.exists(full_img_path):
            has_local_images = True
            os.makedirs(images_dir, exist_ok=True)
            shutil.copy2(full_img_path, images_dir)
            new_img_path = os.path.join(relative_path, "images", os.path.basename(img_path)).replace("\\", "/")
            html_content = html_content.replace(img_path, new_img_path)
    return html_content, has_local_images


def add_indentation(html_content: str, level: int = 0) -> str:
    indent = '    ' * level
    return "".join(indent + line.strip() + '\n' for line in html_content.splitlines())


def remove_nid_patterns(text: str) -> str:
    return re.sub(r'\[.*\|nid\d+\]', '', text)


def remove_sound_patterns(text: str) -> str:
    return re.sub(r'\[sound:[^\]]+\]', '', text)


_SKIP_EXPORT_FIELDS = {"音", "音-", "Audio", "AudioSub", "反", "幕布反面", "Reverse"}
_FOLD_EXPORT_FIELDS = {
    "Related": "Related",
    "Mnemonic": "Mnemonic",
    "造": "Sentence",
    "Sentence": "Sentence",
}
_REF_EXPORT_FIELDS = {"C", "引用", "参考资料"}

ref_fold_script = """
<script>
(() => {
  const COLLAPSE_TRIGGER_PX = 185;
  const initRefFold = () => {
    document.querySelectorAll(".wr-ref-row").forEach((row) => {
      if (row.dataset.bjRefFoldBound) return;
      row.dataset.bjRefFoldBound = "1";
      const textBox = row.querySelector(".wr-ref-text");
      if (!textBox) return;
      let rawText = "";
      const walker = document.createTreeWalker(textBox, NodeFilter.SHOW_TEXT);
      let tnode;
      while ((tnode = walker.nextNode())) {
        if (tnode.parentElement && tnode.parentElement.closest("script, style, noscript, template, svg")) continue;
        rawText += (tnode.nodeValue || "");
      }
      const compact = rawText.replace(/\\s+/g, "");
      if (!compact) return;
      const cjkMatches = compact.match(/[\\u4e00-\\u9fff]/g);
      const cjkCount = cjkMatches ? cjkMatches.length : 0;
      const asciiLen = Math.max(0, compact.length - cjkCount);
      const weightedLen = cjkCount + asciiLen * 0.55;
      const imgs = Array.from(textBox.querySelectorAll("img"));
      if (imgs.length > 0 && weightedLen < 120) return;
      const prevDisplays = imgs.map((im) => im.style.display);
      imgs.forEach((im) => { im.style.display = "none"; });
      const textHeight = textBox.scrollHeight;
      imgs.forEach((im, i) => { im.style.display = prevDisplays[i]; });
      if (textHeight <= COLLAPSE_TRIGGER_PX) return;

      const labelText = cjkCount >= compact.length * 0.25
        ? ("展开全文（约 " + compact.length + " 字）")
        : ("展开全文（约 " + (rawText.trim().split(/\\s+/).filter(Boolean).length) + " 词）");

      const bar = document.createElement("div");
      bar.className = "bj-ref-bar";
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "bj-ref-toggle";
      toggleBtn.setAttribute("aria-expanded", "false");
      toggleBtn.textContent = labelText;
      bar.appendChild(toggleBtn);
      row.appendChild(bar);

      const setCollapsed = (collapsed) => {
        row.classList.toggle("is-ref-collapsed", collapsed);
        toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
        toggleBtn.textContent = collapsed ? labelText : "收起";
      };
      setCollapsed(true);

      toggleBtn.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        setCollapsed(!row.classList.contains("is-ref-collapsed"));
      });
      textBox.addEventListener("click", (ev) => {
        if (!row.classList.contains("is-ref-collapsed")) return;
        const t = ev.target;
        if (t && t.closest && t.closest("a, button, img")) return;
        ev.preventDefault();
        ev.stopPropagation();
        setCollapsed(false);
      });
    });
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => requestAnimationFrame(initRefFold), { once: true });
  } else {
    requestAnimationFrame(initRefFold);
  }
})();
</script>
"""


def replace_cloze_patterns(text: str) -> str:
    return re.sub(r'\{\{c\d+::(.*?)(::(.*?))?\}\}', r'\1', text)


def generate_html_content(
    notes: List[int],
    styles: str,
    media_dir: str,
    images_dir: str,
    config: Dict[str, Any],
    col: Any,
    relative_path: str = "",
    selected_tag: Optional[str] = None,
) -> Tuple[str, bool]:
    """Generate book-style HTML for reading, printing, and archiving."""
    random_sorts = config.get("random_sorts", False)
    skip_link_tts = config.get("skip_link_tts", False)
    skip_tts_fields = config.get("skip_tts_fields", [])
    skip_patterns = config.get("skip_text_patterns", [])
    show_field_names = config.get("show_field_names", False)
    include_tags = config.get("include_tags", True)
    skip_tags_tts = config.get("skip_tags_tts", True)

    font_url = prepare_export_font(media_dir, images_dir, relative_path)
    page_styles = build_bieji_export_styles(
        config.get("img_display", "inline-block"),
        font_url=font_url,
    )
    if config.get("apply_active_recall", False):
        page_styles += active_recall
    page_styles += video_styles

    entries = []
    has_images = False
    for note_id in notes:
        note = col.get_note(note_id) if hasattr(col, "get_note") else col.getNote(note_id)
        fields = note.fields
        model = note.note_type() if hasattr(note, "note_type") else note.model()
        field_names = [fld['name'] for fld in model['flds']]
        note_tags = list(note.tags)

        card_contents = []
        for field, field_name in zip(fields, field_names):
            processed_content = replace_cloze_patterns(remove_sound_patterns(remove_nid_patterns(field)))
            processed_content = process_video_iframes(processed_content)
            processed_content = make_links_tts_invisible(processed_content, skip_link_tts)
            processed_content = make_field_tts_invisible(processed_content, field_name, skip_tts_fields)
            processed_content = make_text_tts_invisible(processed_content, skip_patterns)
            processed_content, contains_images = copy_images_and_modify_html(
                processed_content, media_dir, images_dir, relative_path
            )
            has_images = has_images or contains_images
            card_contents.append(processed_content)

        is_intro = (
            any(tag.endswith("::封面") for tag in note_tags)
            or any('data-weread-book-id=' in content for content in card_contents)
        )
        entries.append({
            "note_id": note_id,
            "tags": note_tags,
            "field_names": field_names,
            "contents": card_contents,
            "is_intro": is_intro,
        })

    intro_entries = [entry for entry in entries if entry["is_intro"]]
    note_entries = [entry for entry in entries if not entry["is_intro"]]
    if random_sorts:
        random.shuffle(note_entries)

    context_entries = entries
    if selected_tag:
        context_entries = [
            dict(entry, tags=[tag for tag in entry["tags"] if tag_within_scope(tag, selected_tag)])
            for entry in entries
        ]
    context = derive_export_context(context_entries)
    if selected_tag and "::" not in selected_tag:
        prefixes = {tuple(tag.split("::")[:2]) for entry in context_entries for tag in entry["tags"] if "::" in tag}
        if len(prefixes) > 1:
            context = {"root": "", "book": "", "title": selected_tag,
                       "section": "笔记", "chapter": "笔记", "scope": selected_tag}

    normal_cards = []
    intro_cards = []
    for entry in intro_entries + note_entries:
        card_classes = "anki-note card book-intro" if entry["is_intro"] else "anki-note card note-card"
        card_parts = [f'<article class="{card_classes}" data-note-id="{entry["note_id"]}">']
        if entry["is_intro"]:
            card_parts.append('<div class="book-intro-label">书籍简介</div>')
        elif include_tags and entry["tags"]:
            tags_text = " ".join(entry["tags"])
            escaped_tags = html.escape(tags_text)
            aria = ' aria-hidden="true"' if skip_tags_tts else ""
            card_parts.append(f'<div class="mytag tags" title="{escaped_tags}"{aria}>{escaped_tags}</div>')

        rendered_fields = 0
        for i, (content, field_name) in enumerate(zip(entry["contents"], entry["field_names"])):
            if not content.strip():
                continue
            if not entry["is_intro"] and field_name in _SKIP_EXPORT_FIELDS:
                continue
            if show_field_names:
                clean_content = re.sub(r'^\s+', '', content)
                content_with_lbl = f'<span class="field-name">{html.escape(field_name)}：</span>{clean_content}'
            else:
                content_with_lbl = content
            if not entry["is_intro"] and field_name in _FOLD_EXPORT_FIELDS:
                summary_lbl = html.escape(_FOLD_EXPORT_FIELDS[field_name])
                card_parts.append(
                    f'<details class="bj-fold"><summary>{summary_lbl}</summary>'
                    f'<div class="bj-fold-body">{content_with_lbl}</div></details>'
                )
                rendered_fields += 1
                continue
            if rendered_fields:
                card_parts.append('<hr>')
            if not entry["is_intro"] and (field_name in _REF_EXPORT_FIELDS or i >= 2):
                card_parts.append(
                    f'<div class="field_{i} wr-ref myref wr-ref-row"><div class="wr-ref-text">{content_with_lbl}</div></div>'
                )
            else:
                card_parts.append(f'<div class="field_{i}">{content_with_lbl}</div>')
            rendered_fields += 1

        card_parts.append('</article>')
        card_html = "\n".join(card_parts)
        if entry["is_intro"]:
            intro_cards.append((entry, card_html))
        else:
            normal_cards.append((entry, card_html))

    note_count = len(normal_cards)
    displayed_count = note_count if note_count else len(intro_cards)
    title = html.escape(context["title"])
    scope = html.escape(context["scope"] or "")
    summary = f"{scope}，共 {displayed_count} 条笔记。" if scope else f"共 {displayed_count} 条笔记。"
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    grouped_books: Dict[Tuple[str, str], Dict[str, Any]] = {}
    hierarchy_prefix = (context["root"], context["book"]) if context.get("root") and context.get("book") else None
    for entry, card_html in intro_cards + normal_cards:
        hierarchy = get_entry_hierarchy(entry, hierarchy_prefix, selected_tag)
        collection_key = (hierarchy["root"], hierarchy["book"])
        book_group = grouped_books.setdefault(collection_key, {"intros": [], "parts": {}})
        if entry["is_intro"]:
            book_group["intros"].append(card_html)
            continue
        part_group = book_group["parts"].setdefault(hierarchy["section"], {})
        part_group.setdefault(hierarchy["chapter"], []).append(card_html)

    toc_books = []
    main_books = []
    print_frontmatter = []
    sorted_books = sorted(
        grouped_books.items(),
        key=lambda item: natural_sort_key(format_collection_title(item[0][0], item[0][1])),
    )
    for book_index, ((root_name, book_name), book_group) in enumerate(sorted_books, start=1):
        book_id = f"book-{book_index}"
        escaped_book = html.escape(format_collection_title(root_name, book_name))
        book_note_count = sum(len(cards) for chapters in book_group["parts"].values() for cards in chapters.values())
        book_total = book_note_count + len(book_group["intros"])
        toc_book_children = []
        main_book_children = []

        if book_group["intros"]:
            intro_id = f"{book_id}-intro"
            intro_count = len(book_group["intros"])
            toc_book_children.append(
                f'<li class="toc-chapter"><a href="#{intro_id}"><span>书籍简介</span><small>{intro_count}</small></a></li>'
            )
            print_frontmatter.append(
                '<section class="print-frontmatter"><h2>书籍简介</h2>' + "".join(book_group["intros"]) + '</section>'
            )
            main_book_children.append(
                f'<section class="chapter screen-book-intro" id="{intro_id}">'
                f'<h3>书籍简介 <span>{intro_count} 条</span></h3>{"".join(book_group["intros"])}</section>'
            )

        sorted_parts = sorted(book_group["parts"].items(), key=lambda item: natural_sort_key(item[0]))
        for part_index, (part_name, chapters) in enumerate(sorted_parts, start=1):
            part_id = f"{book_id}-part-{part_index}"
            escaped_part = html.escape(part_name)
            part_count = sum(len(cards) for cards in chapters.values())
            toc_chapters = []
            main_chapters = []
            sorted_chapters = sorted(chapters.items(), key=lambda item: natural_sort_key(item[0]))
            for chapter_index, (chapter_name, cards) in enumerate(sorted_chapters, start=1):
                if not chapter_name:
                    main_chapters.append(f'<div class="cards-container">{"".join(cards)}</div>')
                    continue
                chapter_id = f"{part_id}-chapter-{chapter_index}"
                escaped_chapter = html.escape(chapter_name)
                chapter_count = len(cards)
                toc_chapters.append(
                    f'<li class="toc-chapter"><a href="#{chapter_id}"><span>{escaped_chapter}</span><small>{chapter_count}</small></a></li>'
                )
                main_chapters.append(
                    f'<section class="chapter" id="{chapter_id}">'
                    f'<h4>{escaped_chapter} <span>{chapter_count} 条</span></h4>'
                    f'<div class="cards-container">{"".join(cards)}</div></section>'
                )
            toc_book_children.append(
                f'<li><a class="toc-label toc-section" href="#{part_id}"><span>{escaped_part}</span><small>{part_count}</small></a>'
                f'<ul>{"".join(toc_chapters)}</ul></li>'
            )
            main_book_children.append(
                f'<section class="part-group" id="{part_id}">'
                f'<h3>{escaped_part} <span>{part_count} 条</span></h3>{"".join(main_chapters)}</section>'
            )

        toc_books.append(
            f'<li><a class="toc-label toc-book" href="#{book_id}"><span>{escaped_book}</span><small>{book_total}</small></a>'
            f'<ul>{"".join(toc_book_children)}</ul></li>'
        )
        main_books.append(
            f'<section class="book-part" id="{book_id}">'
            f'<h2>{escaped_book} <span>{book_total} 条</span></h2>{"".join(main_book_children)}</section>'
        )

    toc_html = f'<ul class="toc-tree">{"".join(toc_books)}</ul>'
    main_html = "".join(main_books)
    print_frontmatter_html = "".join(print_frontmatter)

    random_sort_script = ""
    if random_sorts:
        random_sort_script = """
<script>
function shuffleCards() {
  document.querySelectorAll('.cards-container').forEach((container) => {
    const cards = Array.from(container.children);
    cards.sort(() => Math.random() - 0.5);
    cards.forEach(card => container.appendChild(card));
  });
}
window.addEventListener('load', shuffleCards);
</script>
"""

    html_content = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Study Atelier · Export Notes">
<title>{title} | Study Atelier</title>
<style>{page_styles}</style>
{random_sort_script}
</head>
<body id="top">
<header class="export-header">
  <div class="export-header-inner">
    <h1>{title}</h1>
    <p>{summary}</p>
  </div>
</header>
{print_frontmatter_html}
<div class="export-shell">
  <nav class="toc" aria-label="目录">
    <h2>目录</h2>
    {toc_html}
  </nav>
  <main>
    {main_html}
  </main>
</div>
<div class="footer">Exported by Study Atelier · {exported_at}</div>
<a class="back-to-top" href="#top" aria-label="回到顶部">↑</a>
{ref_fold_script}
{video_script}
</body>
</html>
'''
    return html_content, has_images


def open_folder(path: str) -> None:
    os_type = platform.system()
    try:
        if os_type == "Windows":
            os.startfile(path)  # type: ignore[attr-defined]
        elif os_type == "Darwin":
            subprocess.call(["open", path])
        else:
            subprocess.call(["xdg-open", path])
    except Exception as e:
        showInfo(f"无法自动打开文件夹: {e}")


def find_pdf_browser() -> Optional[str]:
    candidates: List[str] = []
    system_name = platform.system()
    if system_name == "Darwin":
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ])
    elif system_name == "Windows":
        for root_name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            root = os.environ.get(root_name)
            if not root:
                continue
            candidates.extend([
                os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"),
                os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"),
            ])
    else:
        for executable in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            path = shutil.which(executable)
            if path:
                candidates.append(path)
    return next((path for path in candidates if os.path.exists(path)), None)


def export_html_to_pdf(html_path: str) -> Tuple[Optional[str], Optional[str]]:
    browser = find_pdf_browser()
    if not browser:
        return None, "未找到 Google Chrome、Microsoft Edge 或 Chromium"
    html_file = Path(html_path).resolve()
    pdf_path = str(html_file.with_suffix(".pdf"))
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--allow-file-access-from-files",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=3000",
        "--no-pdf-header-footer",
        "--generate-pdf-document-outline",
        f"--print-to-pdf={pdf_path}",
        html_file.as_uri(),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    except Exception as error:
        return None, str(error)
    if completed.returncode != 0 or not os.path.exists(pdf_path) or os.path.getsize(pdf_path) == 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "未知错误"
        return None, detail
    return pdf_path, None


def maybe_export_pdf(html_path: str, cfg: Dict[str, Any]) -> Optional[str]:
    if not cfg.get("export_pdf", True):
        return None
    pdf_path, error = export_html_to_pdf(html_path)
    if error:
        tooltip(f"HTML 已导出，PDF 生成失败：{error}", period=5000)
        return None
    return pdf_path


def get_all_deck_names() -> List[str]:
    col = mw.col
    return [col.decks.get(did)["name"] for did in col.decks.all_ids()]


def expand_tag_paths(tags: List[str]) -> List[str]:
    paths = set()
    for tag in tags:
        parts = tag.split("::")
        paths.update("::".join(parts[:i]) for i in range(1, len(parts) + 1))
    return sorted(paths, key=natural_sort_key)


def get_all_tag_names() -> List[str]:
    return expand_tag_paths(mw.col.tags.all())


def tag_within_scope(tag: str, scope: str) -> bool:
    tag_l, scope_l = tag.casefold(), scope.casefold()
    return tag_l == scope_l or tag_l.startswith(scope_l + "::")


def show_fuzzy_match_dialog(title: str, label: str, options: List[str]) -> Tuple[str, bool]:
    dialog = QDialog(mw)
    dialog.setWindowTitle(title)
    dialog.resize(460, 420)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(label, dialog))
    line_edit = QLineEdit(dialog)
    layout.addWidget(line_edit)
    list_widget = QListWidget(dialog)
    layout.addWidget(list_widget)

    def update_completions():
        text = line_edit.text().lower()
        list_widget.clear()
        list_widget.addItems([opt for opt in options if text in opt.lower()])

    line_edit.textEdited.connect(update_completions)
    update_completions()

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
    layout.addWidget(buttons)

    def accept():
        typed = line_edit.text().strip()
        matches = [list_widget.item(i).text() for i in range(list_widget.count())]
        exact = next((item for item in matches if item.casefold() == typed.casefold()), None)
        selected = list_widget.selectedItems()
        if selected:
            dialog.setProperty("chosen_option", selected[0].text())
        elif exact:
            dialog.setProperty("chosen_option", exact)
        elif len(matches) == 1:
            dialog.setProperty("chosen_option", matches[0])
        else:
            tooltip("请选择一项，或输入完整名称。")
            return
        dialog.accept()

    buttons.accepted.connect(accept)
    buttons.rejected.connect(dialog.reject)
    list_widget.itemDoubleClicked.connect(lambda _item: accept())

    if dialog.exec() == QDialog.DialogCode.Accepted:
        chosen = dialog.property("chosen_option")
        return (chosen, True) if chosen else ("", False)
    return "", False


def export_by_deck(settings: Optional[Dict[str, Any]] = None) -> None:
    if not mw or not mw.col:
        return
    cfg = get_export_config(settings)
    col = mw.col
    media_dir = col.media.dir()
    deck_name, ok = show_fuzzy_match_dialog("选择牌组", "请输入或选择牌组名称:", get_all_deck_names())
    if not ok or not deck_name:
        return

    deck_id = col.decks.id_for_name(deck_name) if hasattr(col.decks, "id_for_name") else col.decks.id(deck_name)
    if deck_id is None:
        showInfo(f"牌组 '{deck_name}' 不存在。")
        return

    notes = col.find_notes(f'deck:"{deck_name}"')
    if not notes:
        showInfo(f"牌组 '{deck_name}' 下没有笔记。")
        return

    desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    sanitized = sanitize_filename(deck_name)
    output_dir = os.path.join(desktop_dir, sanitized)
    os.makedirs(output_dir, exist_ok=True)
    images_dir = os.path.join(output_dir, "images")

    combined_html, _has_images = generate_html_content(notes, "", media_dir, images_dir, cfg, col)
    combined_file = os.path.join(output_dir, f"{sanitized}.html")
    with open(combined_file, "w", encoding="utf-8") as f:
        f.write(add_indentation(combined_html, 0))
    maybe_export_pdf(combined_file, cfg)

    if cfg.get("export_individual_notes", False):
        ind_dir = os.path.join(output_dir, "individual_notes")
        os.makedirs(ind_dir, exist_ok=True)
        for nid in notes:
            ind_html, _ = generate_html_content([nid], "", media_dir, images_dir, cfg, col, relative_path="..")
            with open(os.path.join(ind_dir, f"{sanitized}_{nid}.html"), "w", encoding="utf-8") as f:
                f.write(add_indentation(ind_html, 0))

    showInfo(f"牌组「{deck_name}」导出完成，已保存至桌面。")
    open_folder(output_dir)


def export_by_tag(settings: Optional[Dict[str, Any]] = None) -> None:
    if not mw or not mw.col:
        return
    cfg = get_export_config(settings)
    col = mw.col
    media_dir = col.media.dir()
    tag_name, ok = show_fuzzy_match_dialog("选择标签", "请输入或选择标签名称:", get_all_tag_names())
    if not ok or not tag_name:
        return

    escaped_tag = tag_name.replace("\\", "\\\\").replace('"', '\\"')
    notes = col.find_notes(f'tag:"{escaped_tag}"')
    if not notes:
        showInfo(f"标签 '{tag_name}' 下没有卡片。")
        return

    desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    sanitized = sanitize_filename(tag_name)
    output_dir = os.path.join(desktop_dir, sanitized)
    os.makedirs(output_dir, exist_ok=True)
    images_dir = os.path.join(output_dir, "images")

    combined_html, _ = generate_html_content(notes, "", media_dir, images_dir, cfg, col, selected_tag=tag_name)
    combined_file = os.path.join(output_dir, f"{sanitized}.html")
    with open(combined_file, "w", encoding="utf-8") as f:
        f.write(add_indentation(combined_html, 0))
    maybe_export_pdf(combined_file, cfg)

    if cfg.get("export_individual_notes", False):
        ind_dir = os.path.join(output_dir, "individual_notes")
        os.makedirs(ind_dir, exist_ok=True)
        for nid in notes:
            ind_html, _ = generate_html_content(
                [nid], "", media_dir, images_dir, cfg, col, relative_path="..", selected_tag=tag_name
            )
            with open(os.path.join(ind_dir, f"{sanitized}_{nid}.html"), "w", encoding="utf-8") as f:
                f.write(add_indentation(ind_html, 0))

    showInfo(f"标签「{tag_name}」导出完成，已保存至桌面。")
    open_folder(output_dir)


def export_by_date(settings: Optional[Dict[str, Any]] = None) -> None:
    if not mw or not mw.col:
        return
    cfg = get_export_config(settings)
    col = mw.col
    media_dir = col.media.dir()

    dialog = QDialog(mw)
    dialog.setWindowTitle("按日期导出")
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel("请输入要导出的天数范围（1 表示今天，2 表示近 2 天，以此类推）：", dialog))
    spin = QSpinBox(dialog)
    spin.setRange(1, 365)
    spin.setValue(1)
    layout.addWidget(spin)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return

    days = spin.value()
    notes = col.find_notes(f"added:{days}")
    if not notes:
        showInfo(f"在过去 {days} 天内没有添加新的笔记。")
        return

    end_date = datetime.now()
    start_date = end_date - timedelta(days=days - 1)
    date_range = f"{start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}"
    desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    output_dir = os.path.join(desktop_dir, f"Exported_Notes_{end_date.strftime('%Y%m%d')}_{days}days")
    os.makedirs(output_dir, exist_ok=True)
    images_dir = os.path.join(output_dir, "images")

    combined_html, _ = generate_html_content(notes, "", media_dir, images_dir, cfg, col)
    combined_html = combined_html.replace(
        '<div class="export-header-inner">',
        f'<div class="export-header-inner">\n<p>导出范围：{date_range}</p>',
        1,
    )
    combined_file = os.path.join(output_dir, f"Exported_Notes_{days}days.html")
    with open(combined_file, "w", encoding="utf-8") as f:
        f.write(add_indentation(combined_html, 0))
    maybe_export_pdf(combined_file, cfg)

    if cfg.get("export_individual_notes", False):
        ind_dir = os.path.join(output_dir, "individual_notes")
        os.makedirs(ind_dir, exist_ok=True)
        for nid in notes:
            ind_html, _ = generate_html_content([nid], "", media_dir, images_dir, cfg, col, relative_path="..")
            ind_html = ind_html.replace(
                '<div class="export-header-inner">',
                f'<div class="export-header-inner">\n<p>导出范围：{date_range}</p>',
                1,
            )
            with open(os.path.join(ind_dir, f"note_{nid}.html"), "w", encoding="utf-8") as f:
                f.write(add_indentation(ind_html, 0))

    showInfo(f"过去 {days} 天笔记导出完成，已保存至桌面。")
    open_folder(output_dir)


def export_by_schedules(settings: Optional[Dict[str, Any]] = None) -> None:
    if not mw or not mw.col:
        return
    cfg = get_export_config(settings)
    col = mw.col
    media_dir = col.media.dir()
    desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    output_dir = os.path.join(desktop_dir, "By Schedules")
    os.makedirs(output_dir, exist_ok=True)
    images_dir = os.path.join(output_dir, "images")

    queries = [
        ("added:1", "added1"),
        ("added:3", "added3"),
        ("rated:1:1", "rated11"),
        ("rated:7:1 OR rated:3:2", "rated71rated32"),
        ("rated:30:1 OR rated:7:2", "rated301rated72"),
    ]
    exported = 0
    for query, filename in queries:
        notes = col.find_notes(query)
        if not notes:
            continue
        combined_html, _ = generate_html_content(notes, "", media_dir, images_dir, cfg, col)
        combined_html = combined_html.replace(
            '<div class="export-header-inner">',
            f'<div class="export-header-inner">\n<p>筛选条件：{html.escape(query)}</p>',
            1,
        )
        file_path = os.path.join(output_dir, f"{filename}.html")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(add_indentation(combined_html, 0))
        maybe_export_pdf(file_path, cfg)
        exported += 1

    if exported == 0:
        showInfo("当前没有符合排期条件的笔记。")
        return
    showInfo("By Schedules 笔记导出完成，文件保存在桌面的 By Schedules 文件夹中。")
    open_folder(output_dir)


def show_export_notes_dialog(
    settings: Optional[Dict[str, Any]] = None,
    save_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    parent: Any = None,
) -> None:
    """Unified Study Atelier Export Notes dialog."""
    zh = is_zh_lang(settings)
    cfg_src = dict(settings or {})

    dlg = QDialog(parent or mw)
    dlg.setWindowTitle("导出笔记 (HTML / PDF)" if zh else "Export Notes (HTML / PDF)")
    dlg.resize(420, 320)
    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)

    intro = QLabel(
        "选择导出方式，自动生成带目录与自然排序的书籍式 HTML / PDF："
        if zh else
        "Choose an export scope to generate book-style HTML and optional PDF:"
    )
    intro.setWordWrap(True)
    layout.addWidget(intro)

    cb_pdf = QCheckBox("同时导出 PDF（需本机 Chrome / Edge）" if zh else "Also export PDF (requires Chrome / Edge)")
    cb_pdf.setChecked(bool(cfg_src.get("export_pdf", True)))
    cb_tags = QCheckBox("包含卡片标签" if zh else "Include card tags")
    cb_tags.setChecked(bool(cfg_src.get("export_include_tags", True)))
    cb_recall = QCheckBox("启用下划线挖空（主动回忆遮罩）" if zh else "Mask underlines (Active Recall)")
    cb_recall.setChecked(bool(cfg_src.get("export_apply_active_recall", False)))
    cb_ind = QCheckBox("同时为每条笔记生成单独 HTML" if zh else "Also export individual note HTML files")
    cb_ind.setChecked(bool(cfg_src.get("export_individual_notes", False)))

    for cb in (cb_pdf, cb_tags, cb_recall, cb_ind):
        layout.addWidget(cb)

    def _current_settings() -> Dict[str, Any]:
        updated = dict(cfg_src)
        updated["export_pdf"] = cb_pdf.isChecked()
        updated["export_include_tags"] = cb_tags.isChecked()
        updated["export_apply_active_recall"] = cb_recall.isChecked()
        updated["export_individual_notes"] = cb_ind.isChecked()
        if save_cb is not None:
            try:
                save_cb(updated)
            except Exception:
                pass
        return updated

    def _launch(fn: Callable[[Optional[Dict[str, Any]]], None]) -> None:
        s = _current_settings()
        dlg.accept()
        fn(s)

    btn_row1 = QHBoxLayout()
    b_deck = QPushButton("按牌组导出" if zh else "By Deck")
    b_tag = QPushButton("按标签导出" if zh else "By Tag")
    b_deck.clicked.connect(lambda: _launch(export_by_deck))
    b_tag.clicked.connect(lambda: _launch(export_by_tag))
    btn_row1.addWidget(b_deck)
    btn_row1.addWidget(b_tag)
    layout.addLayout(btn_row1)

    btn_row2 = QHBoxLayout()
    b_date = QPushButton("按日期导出" if zh else "By Date")
    b_sched = QPushButton("按排期导出 (Schedules)" if zh else "By Schedules")
    b_date.clicked.connect(lambda: _launch(export_by_date))
    b_sched.clicked.connect(lambda: _launch(export_by_schedules))
    btn_row2.addWidget(b_date)
    btn_row2.addWidget(b_sched)
    layout.addLayout(btn_row2)

    close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dlg)
    close_box.rejected.connect(dlg.reject)
    layout.addWidget(close_box)
    dlg.exec()
