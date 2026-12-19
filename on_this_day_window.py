# -*- coding: utf-8 -*-
"""
Study Atelier × On This Day Standalone Side Window
===================================================

Renders an independent top-level Qt window docked flush to the right edge of
Anki's main window, strictly separating:
  1. Anki multi-year study stats (switchable across years)
  2. Clean, bill-free Obsidian Diary OR Flomo Notes (`obsidian` | `flomo`, mutually exclusive)
"""

from __future__ import annotations

import json
import math
from typing import Any, Callable, Dict, Optional, Tuple

try:
    from aqt.qt import (
        QApplication,
        QColor,
        QEvent,
        QObject,
        Qt,
        QTimer,
        QVBoxLayout,
        QWidget,
    )
    from aqt.utils import tooltip
    from PyQt6.QtWebEngineCore import (
        QWebEnginePage,
        QWebEngineSettings,
    )
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False
    QApplication = None  # type: ignore
    QColor = None  # type: ignore
    QEvent = None  # type: ignore
    QObject = object  # type: ignore
    Qt = None  # type: ignore
    QTimer = None  # type: ignore
    QVBoxLayout = None  # type: ignore
    QWidget = object  # type: ignore
    QWebEnginePage = object  # type: ignore
    QWebEngineSettings = None  # type: ignore
    QWebEngineView = None  # type: ignore

    def tooltip(*_a: Any, **_kw: Any) -> None:
        return None


try:
    from .locales import _
except Exception:
    def _(text: str) -> str:
        return text


from . import on_this_day

try:
    from . import flomo_mcp
except Exception:
    flomo_mcp = None  # type: ignore


_SIDE_WINDOW_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>On This Day</title>
<style id="otd-win-style">
:root {
  --bg: #f6f3eb;
  --card: rgba(255, 255, 255, 0.88);
  --card-border: rgba(145, 136, 118, 0.22);
  --ink: #242623;
  --muted: #6f6d65;
  --accent: #4c865d;
  --accent-bg: rgba(76, 134, 93, 0.12);
  --accent-bd: rgba(76, 134, 93, 0.30);
  --amber: #b07428;
  --amber-bg: rgba(176, 116, 40, 0.12);
  --chip-bg: rgba(125, 118, 102, 0.11);
  --input-bg: rgba(255, 255, 255, 0.94);
  --shadow: 0 4px 16px rgba(30, 32, 24, 0.05);
}
body.dark {
  --bg: #1b1c20;
  --card: rgba(39, 41, 47, 0.92);
  --card-border: rgba(255, 255, 255, 0.11);
  --ink: #ebeae6;
  --muted: #9c9da6;
  --accent: #68b882;
  --accent-bg: rgba(104, 184, 130, 0.16);
  --accent-bd: rgba(104, 184, 130, 0.36);
  --amber: #e2b46d;
  --amber-bg: rgba(226, 180, 109, 0.14);
  --chip-bg: rgba(255, 255, 255, 0.09);
  --input-bg: rgba(24, 25, 30, 0.92);
  --shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  height: 100%;
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
}
.shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
  overflow: hidden;
}
.head {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 13px 15px 10px 16px;
  border-bottom: 1px solid var(--card-border);
  background: var(--bg);
}
.head-title-wrap {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.head-title {
  font-size: 16px;
  font-weight: 760;
  letter-spacing: -0.02em;
  white-space: nowrap;
}
.head-date {
  font-size: 12px;
  font-weight: 600;
  color: var(--accent);
  white-space: nowrap;
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.icon-btn {
  border: 1px solid var(--card-border);
  background: var(--card);
  color: var(--ink);
  font: inherit;
  font-size: 12px;
  font-weight: 620;
  border-radius: 9px;
  padding: 4px 9px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}
.icon-btn:hover {
  border-color: var(--accent);
  background: var(--accent-bg);
}
.close-btn {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  padding: 0;
  font-size: 16px;
}
.pin-btn {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  padding: 0;
  color: var(--muted);
}
.pin-btn.is-docked {
  color: var(--accent);
  border-color: var(--accent-border);
  background: var(--accent-bg);
}
.top-controls {
  flex-shrink: 0;
  padding: 10px 14px 10px;
  border-bottom: 1px solid var(--card-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.years-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.year-chip {
  border: 1px solid var(--card-border);
  background: var(--card);
  color: var(--muted);
  font: inherit;
  font-size: 11.5px;
  font-weight: 640;
  padding: 4px 10px;
  border-radius: 999px;
  cursor: pointer;
  font-variant-numeric: tabular-nums;
  transition: all 0.14s ease;
}
.year-chip:hover {
  border-color: var(--accent-bd);
  color: var(--ink);
}
.year-chip.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.action-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}
.act-btn {
  border: 1px solid var(--card-border);
  background: var(--card);
  color: var(--ink);
  font: inherit;
  font-size: 11.5px;
  font-weight: 620;
  padding: 5px 11px;
  border-radius: 9px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.14s ease, border-color 0.14s ease;
}
.act-btn:hover {
  border-color: var(--accent);
}
.act-btn.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.act-btn.active {
  background: var(--accent-bg);
  border-color: var(--accent);
  color: var(--accent);
}
.act-btn.ghost {
  background: transparent;
}
.compose-box {
  padding: 10px 11px;
  border-radius: 11px;
  background: var(--card);
  border: 1px solid var(--accent-bd);
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.compose-box[hidden] { display: none; }
.compose-label {
  font-size: 12px;
  font-weight: 720;
  color: var(--accent);
}
.compose-desc {
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.45;
}
.compose-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.compose-area {
  width: 100%;
  min-height: 64px;
  resize: vertical;
  border-radius: 8px;
  border: 1px solid var(--card-border);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 12.5px;
  line-height: 1.5;
  padding: 7px 9px;
  outline: none;
}
.compose-area:focus {
  border-color: var(--accent);
}
.compose-foot {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}
.status-line {
  font-size: 11px;
  color: var(--accent);
  line-height: 1.4;
}
.scroll-body {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 12px 14px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.scroll-body::-webkit-scrollbar { width: 6px; }
.scroll-body::-webkit-scrollbar-thumb {
  background: rgba(140, 134, 120, 0.28);
  border-radius: 999px;
}
.card {
  background: var(--card);
  border: 1px solid var(--card-border);
  border-radius: 14px;
  padding: 12px 13px;
  box-shadow: var(--shadow);
}
.pin-card {
  border-color: var(--accent-bd);
  background: linear-gradient(135deg, var(--accent-bg), var(--card));
}
.pin-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 5px;
  font-size: 11px;
  font-weight: 720;
  color: var(--accent);
}
.pin-body {
  font-size: 12.5px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}
.sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 9px;
}
.sec-title {
  font-size: 12.5px;
  font-weight: 740;
  letter-spacing: 0.01em;
  display: flex;
  align-items: center;
  gap: 6px;
}
.sec-actions {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}
.pill-btn {
  border: 1px solid var(--card-border);
  background: var(--chip-bg);
  color: var(--ink);
  font: inherit;
  font-size: 10.5px;
  font-weight: 640;
  padding: 3px 8px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.14s ease;
}
.pill-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.pill-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.badge {
  font-size: 10px;
  font-weight: 660;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--chip-bg);
  color: var(--muted);
}
.badge.accent {
  background: var(--accent-bg);
  color: var(--accent);
}
.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 7px;
}
.metric {
  padding: 8px 8px;
  border-radius: 10px;
  background: var(--chip-bg);
}
.metric-val {
  font-size: 15px;
  font-weight: 760;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  line-height: 1.25;
}
.metric-sub {
  font-size: 10.5px;
  color: var(--muted);
  margin-top: 2px;
}
.deck-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}
.deck-tag {
  font-size: 10.5px;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--accent-bg);
  color: var(--accent);
  font-weight: 600;
}
.md-body {
  font-size: 13px;
  line-height: 1.66;
  color: var(--ink);
  word-break: break-word;
}
.md-body h3, .md-body h4 {
  margin: 9px 0 4px;
  font-size: 12.5px;
  font-weight: 720;
  color: var(--accent);
}
.md-body h3:first-child, .md-body h4:first-child {
  margin-top: 0;
}
.md-body p {
  margin: 0 0 6px;
}
.md-body blockquote {
  margin: 5px 0;
  padding: 4px 10px;
  border-left: 3px solid var(--accent);
  background: var(--accent-bg);
  border-radius: 0 8px 8px 0;
  font-size: 12px;
}
.md-body ul {
  margin: 4px 0 6px;
  padding-left: 18px;
}
.md-body li {
  margin: 2px 0;
}
.memo-card {
  padding: 9px 10px;
  border-radius: 10px;
  background: var(--chip-bg);
  margin-bottom: 7px;
}
.memo-card:last-child { margin-bottom: 0; }
.memo-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}
.memo-time {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--amber-bg);
  color: var(--amber);
  font-variant-numeric: tabular-nums;
}
.memo-tag {
  display: inline-block;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--accent);
  margin-right: 4px;
}
.memo-fold {
  margin-top: 9px;
  border: 1px dashed var(--card-border);
  border-radius: 11px;
  background: transparent;
}
.memo-fold-sum {
  list-style: none;
  cursor: pointer;
  padding: 8px 11px;
  font-size: 11.5px;
  font-weight: 650;
  color: var(--muted);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  user-select: none;
  transition: color 0.14s ease, background-color 0.14s ease;
}
.memo-fold-sum::-webkit-details-marker { display: none; }
.memo-fold-sum:hover {
  color: var(--accent);
  background: var(--accent-bg);
  border-radius: 10px;
}
.memo-fold[open] .memo-fold-sum {
  color: var(--accent);
  border-bottom: 1px dashed var(--card-border);
}
.memo-fold-chevron {
  display: inline-block;
  transition: transform 0.16s ease;
  font-size: 11px;
}
.memo-fold[open] .memo-fold-chevron {
  transform: rotate(90deg);
}
.memo-fold-list {
  padding: 8px 8px 9px;
}
.empty-hint-sm {
  font-size: 11.5px;
  color: var(--muted);
  padding: 2px 2px 4px;
}
.token-box {
  margin: 0 0 10px;
  padding: 10px 11px;
  border-radius: 11px;
  background: var(--accent-bg);
  border: 1px solid var(--accent-bd);
  text-align: left;
  font-size: 11.5px;
  line-height: 1.5;
}
.token-box-links {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 4px 0 7px;
  flex-wrap: wrap;
}
.token-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.token-inp {
  flex: 1 1 160px;
  min-width: 0;
  border-radius: 8px;
  border: 1px solid var(--card-border);
  background: var(--input-bg);
  color: var(--ink);
  font: inherit;
  font-size: 12px;
  padding: 5px 8px;
  outline: none;
}
.token-inp:focus {
  border-color: var(--accent);
}
.empty-box {
  padding: 12px 10px;
  text-align: center;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}
.link-btn {
  border: none;
  background: none;
  color: var(--accent);
  font: inherit;
  font-size: 11px;
  font-weight: 660;
  cursor: pointer;
  padding: 2px 4px;
  text-decoration: underline;
}
.memo-head-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.memo-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 1px solid var(--accent-bd);
  background: var(--accent-bg);
  color: var(--accent);
  font: inherit;
  font-size: 10px;
  font-weight: 660;
  padding: 1.5px 7px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.14s ease;
}
.memo-link-btn:hover {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.otd-ext-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--accent);
  background: var(--accent-bg);
  border: 1px solid var(--accent-bd);
  border-radius: 999px;
  padding: 0 7px;
  font-size: 11.5px;
  font-weight: 600;
  text-decoration: none;
  vertical-align: baseline;
  line-height: 1.55;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.14s ease, border-color 0.14s ease, color 0.14s ease;
}
.otd-ext-link:hover {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}
.memo-ref-trigger {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 7px;
  padding: 6px 9px;
  border-radius: 9px;
  background: var(--card);
  border: 1px solid var(--card-border);
  cursor: default;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.memo-ref-trigger:hover,
.memo-ref-trigger.is-active {
  border-color: var(--accent-bd);
  background: var(--accent-bg);
}
.memo-ref-badge {
  flex: 0 0 auto;
  font-size: 10.5px;
  font-weight: 680;
  color: var(--accent);
  white-space: nowrap;
}
.memo-ref-preview {
  flex: 1 1 auto;
  min-width: 0;
  font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
  font-size: 11.5px;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.memo-ref-link-hint {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  color: var(--accent);
}
.otd-ref-popover {
  position: fixed;
  z-index: 9999;
  left: 12px;
  right: 12px;
  padding: 13px 15px 12px;
  border-radius: 15px;
  background: rgba(255, 253, 248, 0.98);
  border: 1px solid var(--accent-bd);
  box-shadow: 0 18px 44px rgba(24, 28, 22, 0.18), 0 4px 12px rgba(24, 28, 22, 0.08);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  color: var(--ink);
  opacity: 0;
  transform: translateY(4px);
  pointer-events: none;
  transition: opacity 0.16s ease, transform 0.16s ease;
}
body.dark .otd-ref-popover {
  background: rgba(30, 32, 39, 0.98);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55);
}
.otd-ref-popover.is-open {
  opacity: 1;
  transform: translateY(0);
  pointer-events: auto;
}
.otd-ref-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  margin-bottom: 9px;
  border-bottom: 1px solid var(--card-border);
}
.otd-ref-pop-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 720;
  color: var(--accent);
}
.otd-ref-pop-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.otd-ref-pop-body {
  font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
  font-size: 13.5px;
  line-height: 1.74;
  letter-spacing: 0.012em;
  border-left: 2px solid var(--accent-bd);
  padding-left: 12px;
  max-height: min(62vh, 460px);
  overflow-y: auto;
}
.otd-ref-pop-body::-webkit-scrollbar { width: 5px; }
.otd-ref-pop-body::-webkit-scrollbar-thumb {
  background: rgba(140, 134, 120, 0.30);
  border-radius: 999px;
}
</style>
</head>
<body>
<div class="shell">
  <div class="head">
    <div class="head-title-wrap">
      <span class="head-title" id="otd-title">那年今日</span>
      <span class="head-date" id="otd-date"></span>
    </div>
    <div class="head-actions">
      <button type="button" class="icon-btn pin-btn is-docked" id="otd-snap-btn" title="已贴靠 Anki 右侧（点击重新对齐）" onclick="otdWin.snapRight()"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16h14v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/></svg></button>
      <button type="button" class="icon-btn close-btn" title="关闭" onclick="otdWin.close()">×</button>
    </div>
  </div>

  <div class="top-controls">
    <div class="years-bar" id="otd-years"></div>
    <div class="action-bar">
      <button type="button" class="act-btn" id="otd-btn-write" onclick="otdWin.toggleBox('write')">✍ 写条 Flomo</button>
      <button type="button" class="act-btn" id="otd-btn-ai" onclick="otdWin.toggleBox('ai')">✨ AI 跨年总结</button>
    </div>

    <div class="compose-box" id="otd-box-write" hidden>
      <div class="compose-label" id="otd-lbl-write">写入今日日记</div>
      <textarea class="compose-area" id="otd-inp-write" placeholder="写下今天的学习感悟或一句话记录…"></textarea>
      <div class="compose-foot">
        <button type="button" class="act-btn ghost" id="otd-cancel-write" onclick="otdWin.toggleBox('')">取消</button>
        <button type="button" class="act-btn primary" id="otd-submit-write" onclick="otdWin.submitWrite()">保存</button>
      </div>
    </div>

    <div class="compose-box" id="otd-box-ai" hidden>
      <div class="compose-label" id="otd-lbl-ai">✨ 用 ChatGPT 生成一句话跨年总结并置顶首页</div>
      <div class="compose-desc" id="otd-desc-ai">不花 API 费：先复制历年今日数据发给 ChatGPT，再把它的总结回复贴回首页即可。</div>
      <div class="compose-steps">
        <button type="button" class="act-btn primary" id="otd-btn-gpt" onclick="otdWin.openChatGPT()">① 复制数据并打开 ChatGPT</button>
        <button type="button" class="act-btn" id="otd-btn-clip" onclick="otdWin.pinClipboard()">② 贴回回复并置顶</button>
        <button type="button" class="act-btn ghost" id="otd-btn-api" onclick="otdWin.runApi()" hidden>⚡ API 自动生成</button>
      </div>
      <textarea class="compose-area" id="otd-inp-pin" placeholder="或直接在此手动输入/粘贴任意一句话置顶到 Anki 主页…"></textarea>
      <div class="compose-foot">
        <button type="button" class="act-btn ghost" id="otd-cancel-ai" onclick="otdWin.toggleBox('')">收起</button>
        <button type="button" class="act-btn primary" id="otd-submit-pin" onclick="otdWin.submitPin()">置顶到主页</button>
      </div>
    </div>

    <div class="status-line" id="otd-status" hidden></div>
  </div>

  <div class="scroll-body" id="otd-body"></div>
</div>
<div id="otd-ref-popover" class="otd-ref-popover" role="dialog" aria-hidden="true"></div>

<script>
(function() {
  var state = { payload: null, selectedYear: null, zh: true, dark: false, docked: true, tokenBoxOpen: false };
  var DIARY_TAG_RE = /(?:^|\s)#(?:diary|日记|日志|journal|daily)(?:\/[^\s#]+)?(?=\s|$|[，。,.!?！？])/i;
  var TRUNC_MARKER_RE = /\.\.\.\[\s*此处省略\s*\d+\s*字\s*\]\.\.\./g;
  var QA_START_RE = /^(?:问|Q)\s*[:：]/i;
  var ANS_START_RE = /^(?:答|A)\s*[:：]/i;
  var HL_START_RE = /^(?:划线|高亮|摘录|金句)\s*[:：]/i;
  var REF_START_RE = /^(?:Reference|Ref|引用|原文|来源|出处|陈述笔记|问答笔记|书摘|扩展|延伸|背景|附注|幕[一二三四五六七八九十\d]+|Source|Quote|Excerpt)\s*[:：]/i;
  var LINK_SVG = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>';
  var refStore = [];
  var refShowTimer = null;
  var refHideTimer = null;
  var activeRefTrigger = null;

  function emit(cmd) {
    try {
      console.log('SYNAPSEPRO_OTD:' + cmd);
    } catch (e) {}
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function setStatus(msg) {
    var el = document.getElementById('otd-status');
    if (!el) return;
    if (!msg) {
      el.hidden = true;
      el.textContent = '';
      return;
    }
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(window.__otdStTimer);
    window.__otdStTimer = setTimeout(function() { el.hidden = true; }, 4500);
  }

  function cleanUrlTail(rawUrl) {
    var u = String(rawUrl || '').trim();
    var suffix = '';
    var trailMatch = u.match(/[.,;!?。，；！？）】》」"']+$/);
    if (trailMatch) {
      suffix = trailMatch[0];
      u = u.slice(0, u.length - suffix.length);
    }
    while (u.endsWith(')')) {
      var opens = (u.match(/\(/g) || []).length;
      var closes = (u.match(/\)/g) || []).length;
      if (closes > opens) {
        u = u.slice(0, -1);
        suffix = ')' + suffix;
      } else {
        break;
      }
    }
    return { url: u, suffix: suffix };
  }

  function compactHost(url) {
    try {
      var host = new URL(url).hostname || '';
      return host.replace(/^www\./i, '') || url;
    } catch (e) {
      return url.replace(/^https?:\/\/(?:www\.)?/i, '').split(/[/?#]/)[0] || url;
    }
  }

  function extractUrls(text) {
    var src = String(text || '');
    var found = [];
    var seen = {};
    function pushUrl(raw) {
      var c = cleanUrlTail(raw).url;
      if (c && /^https?:\/\//i.test(c) && !seen[c]) {
        seen[c] = true;
        found.push(c);
      }
    }
    src.replace(/\[[^\]]+\]\((https?:\/\/[^\s)]+)\)/gi, function(_, u) {
      pushUrl(u);
      return '';
    });
    src.replace(/(https?:\/\/[^\s<>"']+)/gi, function(u) {
      pushUrl(u);
      return '';
    });
    return found;
  }

  function makeExtLinkHtml(url, label) {
    var showLbl = label && label !== url ? label : compactHost(url);
    return '<a href="#" class="otd-ext-link" data-ext-url="' + esc(url) + '" title="' + esc(url) + '">' +
      LINK_SVG + '<span>' + esc(showLbl) + ' ↗</span></a>';
  }

  function formatInline(raw) {
    var src = String(raw == null ? '' : raw);
    var tokens = [];
    function putToken(html) {
      var id = tokens.length;
      tokens.push(html);
      return '\uE000L' + id + '\uE001';
    }
    src = src.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/gi, function(_, lbl, u) {
      var cleaned = cleanUrlTail(u);
      return putToken(makeExtLinkHtml(cleaned.url, lbl));
    });
    src = src.replace(/(https?:\/\/[^\s<>"'\uE000\uE001]+)/gi, function(u) {
      var cleaned = cleanUrlTail(u);
      return putToken(makeExtLinkHtml(cleaned.url, '')) + cleaned.suffix;
    });

    var s = esc(src);
    s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
    s = s.replace(/#([A-Za-z0-9_\u4e00-\u9fff\/\-]+)/g, '<span class="memo-tag">#$1</span>');
    s = s.replace(/\uE000L(\d+)\uE001/g, function(_, idxStr) {
      return tokens[Number(idxStr)] || '';
    });
    return s;
  }

  function renderMarkdown(md) {
    if (!md) return '';
    var lines = String(md).split(/\r?\n/);
    var out = [];
    var inList = false;
    function closeList() {
      if (inList) { out.push('</ul>'); inList = false; }
    }
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      var trimmed = line.trim();
      if (!trimmed) { closeList(); continue; }
      if (/^[-*_]{3,}$/.test(trimmed)) { closeList(); continue; }
      var mh = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (mh) {
        closeList();
        var lvl = mh[1].length <= 3 ? 'h3' : 'h4';
        out.push('<' + lvl + '>' + formatInline(mh[2]) + '</' + lvl + '>');
        continue;
      }
      var mbq = trimmed.match(/^>\s*(.+)$/);
      if (mbq) {
        closeList();
        out.push('<blockquote>' + formatInline(mbq[1]) + '</blockquote>');
        continue;
      }
      var mli = trimmed.match(/^(?:[-*+]|\d+\.)\s+(?:\[[ xX]\]\s+)?(.+)$/);
      if (mli) {
        if (!inList) { out.push('<ul>'); inList = true; }
        out.push('<li>' + formatInline(mli[1]) + '</li>');
        continue;
      }
      closeList();
      out.push('<p>' + formatInline(trimmed) + '</p>');
    }
    closeList();
    return out.join('');
  }

  function splitMemoContent(content, isFolded, zh) {
    var clean = String(content || '').replace(/\u200b/g, '').replace(TRUNC_MARKER_RE, '').trim();
    if (!isFolded || !clean) {
      return { lead: clean, ref: '', kicker: '' };
    }
    var lines = clean.split(/\r?\n/).map(function(l) { return l.trimEnd(); }).filter(function(l) { return !!l.trim(); });
    if (lines.length < 2) {
      return { lead: clean, ref: '', kicker: '' };
    }

    // 1. Explicit Reference / 引用 / 陈述笔记 / 问答笔记 / 幕* boundary after line 0
    for (var i = 1; i < lines.length; i++) {
      var tr = lines[i].trim();
      var rm = tr.match(REF_START_RE);
      if (rm) {
        var prefix = rm[0].replace(/[:：\s]+$/, '');
        var kicker = zh ? '引用原文' : 'Reference';
        if (/^(?:陈述笔记|问答笔记)$/i.test(prefix)) {
          kicker = zh ? '关联笔记' : 'Related Notes';
        } else if (/^(?:扩展|延伸|背景|附注)$/i.test(prefix)) {
          kicker = zh ? '延伸参考' : 'Extended Note';
        }
        return {
          lead: lines.slice(0, i).join('\n\n'),
          ref: lines.slice(i).join('\n\n'),
          kicker: kicker
        };
      }
    }

    // 2. Highlight lead (划线: / 摘录: / 高亮:) followed by long context (>= 50 chars)
    var firstTrim = lines[0].trim();
    if (HL_START_RE.test(firstTrim)) {
      var tailTxt = lines.slice(1).join('\n\n');
      if (tailTxt.length >= 50) {
        return {
          lead: lines[0],
          ref: tailTxt,
          kicker: zh ? '引用原文' : 'Source Context'
        };
      }
    }

    // 3. Q&A lead (问: ... 答: ...) followed by non-Q&A tail (>= 60 chars)
    if (QA_START_RE.test(firstTrim)) {
      var sawAns = false;
      var splitAt = -1;
      for (var j = 1; j < lines.length; j++) {
        var t = lines[j].trim();
        if (ANS_START_RE.test(t)) {
          sawAns = true;
          continue;
        }
        if (sawAns && !QA_START_RE.test(t) && !ANS_START_RE.test(t)) {
          splitAt = j;
          break;
        }
      }
      if (splitAt > 0) {
        var qaTail = lines.slice(splitAt).join('\n\n');
        if (qaTail.length >= 60) {
          return {
            lead: lines.slice(0, splitAt).join('\n\n'),
            ref: qaTail,
            kicker: zh ? '扩展引用' : 'Reference'
          };
        }
      }
    }

    // 4. Very long unlabelled folded memo (> 650 chars): keep compact opener + full popover
    if (clean.length > 650 && lines.length >= 2) {
      var leadLines = [lines[0]];
      var acc = lines[0].length;
      for (var k = 1; k < lines.length - 1 && acc < 240; k++) {
        leadLines.push(lines[k]);
        acc += lines[k].length;
      }
      return {
        lead: leadLines.join('\n\n'),
        ref: clean,
        kicker: zh ? '完整全文' : 'Full Note'
      };
    }

    return { lead: clean, ref: '', kicker: '' };
  }

  function refPreviewText(refText) {
    var txt = String(refText || '')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/gi, '$1')
      .replace(/https?:\/\/\S+/gi, '')
      .replace(/\s+/g, ' ')
      .trim();
    txt = txt.replace(REF_START_RE, '').replace(/^>+\s*/, '').trim();
    return txt || String(refText || '').replace(/\s+/g, ' ').trim();
  }

  function buildMemoCardHtml(item, zh, isFolded) {
    var content = String(item.content || '').replace(/\u200b/g, '').replace(TRUNC_MARKER_RE, '').trim();
    var allUrls = extractUrls(content);
    var split = splitMemoContent(content, !!isFolded, zh);
    var bodyHtml = renderMarkdown(split.lead);

    var tBadge = item.time ? ('<span class="memo-time">' + esc(item.time) + '</span>') : '<span></span>';
    var linkBtn = '';
    if (allUrls.length > 0) {
      var tipUrl = allUrls[0];
      var extraCnt = allUrls.length > 1 ? (' +' + (allUrls.length - 1)) : '';
      linkBtn = '<button type="button" class="memo-link-btn" data-ext-url="' + esc(tipUrl) + '" title="' + esc((zh ? '直达链接: ' : 'Open link: ') + tipUrl) + '">' +
        LINK_SVG + (extraCnt ? ('<span>' + extraCnt + '</span>') : '') + '</button>';
    }
    var uBtn = item.url
      ? ('<button type="button" class="link-btn" style="font-size:10.5px;" onclick="otdWin.openMemoUrl(\'' + esc(encodeURIComponent(item.url)) + '\')">' + (zh ? '原卡片 ↗' : 'Open Card ↗') + '</button>')
      : '';
    var headActions = (linkBtn || uBtn) ? ('<div class="memo-head-actions">' + linkBtn + uBtn + '</div>') : '';

    var refHtml = '';
    if (split.ref) {
      var refUrls = extractUrls(split.ref);
      var idx = refStore.length;
      refStore.push({
        kicker: split.kicker || (zh ? '引用原文' : 'Reference'),
        time: item.time || '',
        url: item.url || '',
        urls: refUrls,
        fullContent: split.ref
      });
      var teaser = refPreviewText(split.ref);
      refHtml =
        '<div class="memo-ref-trigger" data-ref-idx="' + idx + '">' +
          '<span class="memo-ref-badge">❝ ' + esc(split.kicker) + '</span>' +
          '<span class="memo-ref-preview">' + esc(teaser) + '</span>' +
          (refUrls.length ? ('<span class="memo-ref-link-hint" title="' + esc(refUrls[0]) + '">' + LINK_SVG + '</span>') : '') +
        '</div>';
    }

    return '<div class="memo-card"><div class="memo-head">' + tBadge + headActions + '</div><div class="md-body">' + bodyHtml + '</div>' + refHtml + '</div>';
  }

  function renderFlomo(raw, memos) {
    var zh = !!state.zh;
    var items = [];
    if (Array.isArray(memos) && memos.length > 0) {
      items = memos.map(function(m) {
        var content = m.content || '';
        var isDiary = (typeof m.is_diary === 'boolean') ? m.is_diary : DIARY_TAG_RE.test(content);
        return { time: m.time || '', content: content, url: m.url || '', is_diary: isDiary };
      });
    } else if (raw) {
      var lines = String(raw).split(/\r?\n/);
      var cur = null;
      var tsLineRe = /^(?:#{1,4}\s+(\d{1,2}:\d{2}(?::\d{2})?)|\[(\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?::\d{2})?|\d{1,2}:\d{2}(?::\d{2})?)\])$/;
      for (var i = 0; i < lines.length; i++) {
        var s = lines[i].trim();
        var match = s.match(tsLineRe);
        if (match) {
          if (cur) items.push(cur);
          cur = { time: match[1] || match[2], body: [] };
        } else {
          if (!cur) cur = { time: '', body: [] };
          cur.body.push(lines[i]);
        }
      }
      if (cur) items.push(cur);
      items = items.map(function(it) {
        var content = (it.body || []).join('\n').trim();
        return { time: it.time || '', content: content, url: '', is_diary: DIARY_TAG_RE.test(content) };
      }).filter(function(it) { return !!it.content; });
    }

    if (!items.length) return raw ? renderMarkdown(raw) : '';

    var diaryMemos = items.filter(function(m) { return !!m.is_diary; });
    var otherMemos = items.filter(function(m) { return !m.is_diary; });

    var parts = [];
    if (diaryMemos.length > 0) {
      parts.push(diaryMemos.map(function(m) { return buildMemoCardHtml(m, zh, false); }).join(''));
    } else if (otherMemos.length > 0) {
      parts.push(
        '<div class="empty-hint-sm">' +
        (zh ? '这一天暂无 #Diary / #日记 标签笔记。' : 'No #Diary / #journal memos on this date.') +
        '</div>'
      );
    }

    if (otherMemos.length > 0) {
      var foldLabel = zh
        ? ('展开当天其余 ' + otherMemos.length + ' 条其他笔记（阅读 / 闪念等）')
        : ('Show ' + otherMemos.length + ' other memos');
      parts.push(
        '<details class="memo-fold">' +
          '<summary class="memo-fold-sum">' +
            '<span>' + esc(foldLabel) + '</span>' +
            '<span class="memo-fold-chevron">▸</span>' +
          '</summary>' +
          '<div class="memo-fold-list">' +
            otherMemos.map(function(m) { return buildMemoCardHtml(m, zh, true); }).join('') +
          '</div>' +
        '</details>'
      );
    }
    return parts.join('');
  }

  function activeItem() {
    var P = state.payload;
    if (!P || !P.years || !P.years.length) return null;
    for (var i = 0; i < P.years.length; i++) {
      if (Number(P.years[i].year) === Number(state.selectedYear)) return P.years[i];
    }
    return P.years[P.default_index || 0] || P.years[0];
  }

  function selectedDateStr() {
    var P = state.payload || {};
    var item = activeItem();
    if (item && item.date) return item.date;
    if (item && item.year && P.mmdd) return String(item.year) + '-' + P.mmdd;
    return P.date || '';
  }

  function renderAnkiCard(item) {
    var zh = !!state.zh;
    var yrLabel = item ? (zh ? (item.year + ' 年今日 ▾') : (item.year + ' On This Day ▾')) : (zh ? '往年' : 'Archive');

    var body = '';
    if (item && item.anki) {
      var a = item.anki;
      var decksHtml = '';
      if (a.top_decks && a.top_decks.length) {
        decksHtml = '<div class="deck-tags">' + a.top_decks.map(function(d) {
          return '<span class="deck-tag">' + esc(d.name) + ' · ' + esc(d.reviews) + '</span>';
        }).join('') + '</div>';
      }
      body = '<div class="metrics">' +
        '<div class="metric"><div class="metric-val">' + esc(a.minutes) + (zh ? ' 分钟' : ' min') + '</div><div class="metric-sub">' + (zh ? '学习时间' : 'Study Time') + '</div></div>' +
        '<div class="metric"><div class="metric-val">' + esc(a.cards) + (zh ? ' 张' : ' cards') + '</div><div class="metric-sub">' + (zh ? ('复习 ' + a.reviews + ' 次') : (a.reviews + ' reviews')) + '</div></div>' +
        '<div class="metric"><div class="metric-val">' + esc(a.accuracy) + '%</div><div class="metric-sub">' + (zh ? '正确率' : 'Accuracy') + '</div></div>' +
      '</div>' + decksHtml;
    } else {
      body = '<div class="empty-box" style="padding:8px 4px;">' +
        (zh ? (esc(item ? item.year : '') + ' 年今日暂无 Anki 复习记录') : 'No Anki reviews logged on this date') + '</div>';
    }

    return '<div class="card">' +
      '<div class="sec-head">' +
        '<div class="sec-title"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:var(--accent);flex-shrink:0;"><path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/></svg> ' + (zh ? 'Anki 学习足迹' : 'Anki Study Log') +
          ' <button type="button" class="pill-btn active" onclick="otdWin.cycleYear()">' + esc(yrLabel) + '</button></div>' +
      '</div>' +
      body +
    '</div>';
  }

  function renderNotesCard(item) {
    var P = state.payload || {};
    var zh = !!state.zh;
    var mode = P.note_source === 'flomo' ? 'flomo' : 'obsidian';
    var dateStr = selectedDateStr();

    if (mode === 'obsidian') {
      var obs = item && item.obsidian ? item.obsidian : null;
      var openBtn = (obs && obs.file_path && obs.file_path.toLowerCase().endsWith('.md'))
        ? '<button type="button" class="link-btn" onclick="otdWin.openObsidian()">' + (zh ? '在 Obsidian 打开 ↗' : 'Open Obsidian ↗') + '</button>'
        : '';
      var obsBody = obs
        ? '<div class="md-body">' + renderMarkdown(obs.content) + '</div>'
        : '<div class="empty-box">' + (zh ? '这一天暂无 Obsidian 正文日记（已自动过滤账单与空白模板）' : 'No Obsidian diary prose on this date') + '</div>';

      return '<div class="card">' +
        '<div class="sec-head">' +
          '<div class="sec-title">📓 Obsidian ' + (zh ? '日记' : 'Diary') +
            ' <span class="badge">' + (zh ? '已过滤账单' : 'No Bills') + '</span></div>' +
          '<div class="sec-actions">' + openBtn + '</div>' +
        '</div>' +
        obsBody +
      '</div>';
    }

    // Strict Flomo-only view (zero Obsidian controls or external Flomo app/web buttons)
    var flomo = item && item.flomo ? item.flomo : null;
    var hasMcp = !!P.flomo_mcp_configured;
    var tokBtnCls = 'pill-btn' + (state.tokenBoxOpen ? ' active' : '');

    var flomoActions = '<div class="sec-actions">' +
      (hasMcp
        ? ('<button type="button" class="pill-btn" onclick="otdWin.syncFlomo()">' + (zh ? '↻ 同步' : '↻ Sync') + '</button>' +
           '<button type="button" class="' + tokBtnCls + '" onclick="otdWin.toggleFlomoTokenBox()">🔑 Token</button>')
        : ('<button type="button" class="' + tokBtnCls + '" onclick="otdWin.toggleFlomoTokenBox()">' + (zh ? '🔑 绑定云端' : '🔑 Connect MCP') + '</button>')) +
    '</div>';

    var showTokenBox = !!state.tokenBoxOpen || (!flomo && !hasMcp);
    var tokenBoxHtml = '';
    if (showTokenBox) {
      tokenBoxHtml = '<div class="token-box" id="otd-flomo-token-box">' +
        '<div><strong>' + (zh ? '官方 Flomo 云端同步（无需导出）' : 'Official Flomo MCP Sync') + '</strong></div>' +
        '<div style="color:var(--muted);margin-top:2px;">' +
          (zh
            ? '填入 Flomo 网页端「设置 → MCP / API → Token 连接」的个人 Token（需 PRO/MAX），即可直接拉取往年今日笔记并跳转原卡片。'
            : 'Paste your Flomo Settings > MCP / API token (PRO/MAX) to fetch exact On This Day memos directly.') +
        '</div>' +
        '<div class="token-box-links">' +
          '<button type="button" class="link-btn" onclick="otdWin.openFlomoWeb()">' + (zh ? '打开 Flomo 获取 Token ↗' : 'Get Token on Flomo Web ↗') + '</button>' +
          '<button type="button" class="link-btn" onclick="otdWin.openUrl(\'https://help.flomoapp.com/advance/mcp/\')">' + (zh ? '官方教程 ↗' : 'MCP Guide ↗') + '</button>' +
        '</div>' +
        '<div class="token-row">' +
          '<input type="password" class="token-inp" id="otd-flomo-token-inp" placeholder="' + (hasMcp ? (zh ? '输入新 Token 以替换…' : 'New token...') : (zh ? '粘贴个人 Token…' : 'Paste personal token...')) + '">' +
          '<button type="button" class="act-btn primary" onclick="otdWin.saveFlomoToken()">' + (zh ? '连接并同步' : 'Connect & Sync') + '</button>' +
          (hasMcp ? ('<button type="button" class="act-btn ghost" onclick="otdWin.clearFlomoToken()">' + (zh ? '清除' : 'Clear') + '</button>') : '') +
        '</div>' +
      '</div>';
    }

    var flomoBody = '';
    if (flomo) {
      flomoBody = renderFlomo(flomo.content, flomo.memos);
    } else if (item && item.flomo_cloud_empty) {
      flomoBody = '<div class="empty-box">' +
        (zh
          ? ('✓ Flomo 云端已校验（' + esc(P.flomo_mcp_synced_at || '') + '）：' + esc(dateStr) + ' 当天没有记录 Flomo 笔记。')
          : ('✓ Flomo Cloud synced: no memos recorded on ' + esc(dateStr) + '.')) +
      '</div>';
    } else if (!showTokenBox) {
      flomoBody = '<div class="empty-box">' +
        (zh
          ? ('绑定官方 Flomo MCP Token 后即可按日期拉取 ' + esc(dateStr) + ' 的云端笔记。')
          : ('Connect Flomo MCP token to fetch ' + esc(dateStr) + ' memos.')) +
      '</div>';
    }

    var statusBadge = hasMcp
      ? (' <span class="badge accent">' + (zh ? '✓ 云端' : '✓ Cloud') + '</span>')
      : '';

    return '<div class="card">' +
      '<div class="sec-head">' +
        '<div class="sec-title">⚡ Flomo ' + (zh ? '笔记' : 'Notes') +
          (flomo && flomo.count ? (' <span class="badge accent">' + flomo.count + (zh ? ' 条' : '') + '</span>') : '') +
          statusBadge +
        '</div>' +
        flomoActions +
      '</div>' +
      tokenBoxHtml + flomoBody +
    '</div>';
  }

  function hideRefPopover() {
    if (refShowTimer) { clearTimeout(refShowTimer); refShowTimer = null; }
    if (refHideTimer) { clearTimeout(refHideTimer); refHideTimer = null; }
    if (activeRefTrigger) {
      activeRefTrigger.classList.remove('is-active');
      activeRefTrigger = null;
    }
    var pop = document.getElementById('otd-ref-popover');
    if (pop) {
      pop.classList.remove('is-open');
      pop.setAttribute('aria-hidden', 'true');
    }
  }

  function scheduleRefHide() {
    if (refShowTimer) { clearTimeout(refShowTimer); refShowTimer = null; }
    if (refHideTimer) clearTimeout(refHideTimer);
    refHideTimer = setTimeout(hideRefPopover, 220);
  }

  function positionRefPopover(triggerEl) {
    var pop = document.getElementById('otd-ref-popover');
    if (!pop || !triggerEl) return;
    var rect = triggerEl.getBoundingClientRect();
    var vh = window.innerHeight || document.documentElement.clientHeight;
    var popH = pop.offsetHeight || 220;
    var spaceBelow = vh - rect.bottom - 12;
    var spaceAbove = rect.top - 12;
    var top;
    if (spaceBelow >= popH || spaceBelow >= spaceAbove) {
      top = Math.min(rect.bottom + 8, vh - popH - 10);
    } else {
      top = Math.max(10, rect.top - popH - 8);
    }
    top = Math.max(10, Math.min(top, vh - popH - 10));
    pop.style.top = Math.round(top) + 'px';
  }

  function showRefPopover(triggerEl, refIdx) {
    var item = refStore[Number(refIdx)];
    var pop = document.getElementById('otd-ref-popover');
    if (!item || !pop) return;
    if (activeRefTrigger && activeRefTrigger !== triggerEl) {
      activeRefTrigger.classList.remove('is-active');
    }
    activeRefTrigger = triggerEl;
    if (activeRefTrigger) activeRefTrigger.classList.add('is-active');

    var zh = !!state.zh;
    var linkBtns = (item.urls || []).slice(0, 2).map(function(u) {
      return '<button type="button" class="memo-link-btn" data-ext-url="' + esc(u) + '" title="' + esc(u) + '">' +
        LINK_SVG + '<span>' + esc(compactHost(u)) + ' ↗</span></button>';
    }).join('');
    var origBtn = item.url
      ? ('<button type="button" class="link-btn" style="font-size:10.5px;" onclick="otdWin.openMemoUrl(\'' + esc(encodeURIComponent(item.url)) + '\')">' + (zh ? '原卡片 ↗' : 'Open Card ↗') + '</button>')
      : '';
    var tStamp = item.time ? ('<span class="memo-time">' + esc(item.time) + '</span>') : '';

    pop.innerHTML =
      '<div class="otd-ref-pop-head">' +
        '<div class="otd-ref-pop-title"><span>❝ ' + esc(item.kicker) + '</span>' + tStamp + '</div>' +
        '<div class="otd-ref-pop-actions">' + linkBtns + origBtn + '</div>' +
      '</div>' +
      '<div class="otd-ref-pop-body md-body">' + renderMarkdown(item.fullContent) + '</div>';

    pop.setAttribute('aria-hidden', 'false');
    positionRefPopover(triggerEl);
    pop.classList.add('is-open');
    positionRefPopover(triggerEl);
  }

  function scheduleRefShow(triggerEl, refIdx) {
    if (refHideTimer) { clearTimeout(refHideTimer); refHideTimer = null; }
    if (refShowTimer) clearTimeout(refShowTimer);
    refShowTimer = setTimeout(function() { showRefPopover(triggerEl, refIdx); }, 90);
  }

  function bindRefTriggers() {
    var bodyEl = document.getElementById('otd-body');
    if (!bodyEl) return;
    var triggers = bodyEl.querySelectorAll('.memo-ref-trigger[data-ref-idx]');
    for (var i = 0; i < triggers.length; i++) {
      (function(el) {
        var idx = el.getAttribute('data-ref-idx');
        el.addEventListener('mouseenter', function() { scheduleRefShow(el, idx); });
        el.addEventListener('mouseleave', scheduleRefHide);
        el.addEventListener('click', function(ev) {
          if (ev.target && ev.target.closest && ev.target.closest('[data-ext-url]')) return;
          ev.stopPropagation();
          var pop = document.getElementById('otd-ref-popover');
          if (pop && pop.classList.contains('is-open') && activeRefTrigger === el) {
            hideRefPopover();
          } else {
            showRefPopover(el, idx);
          }
        });
      })(triggers[i]);
    }
  }

  function renderAll() {
    var P = state.payload;
    if (!P) return;
    hideRefPopover();
    refStore = [];
    var zh = !!state.zh;
    var isFlomo = P.note_source === 'flomo';
    document.body.className = state.dark ? 'dark' : '';

    var titleEl = document.getElementById('otd-title');
    if (titleEl) titleEl.textContent = zh ? '那年今日' : 'On This Day';
    var dateEl = document.getElementById('otd-date');
    if (dateEl) dateEl.textContent = (P.date_label || P.mmdd || '') + (P.streak ? (' · ' + (zh ? ('连续 ' + P.streak + ' 天') : (P.streak + 'd streak'))) : '');
    var snapBtn = document.getElementById('otd-snap-btn');
    if (snapBtn) {
      snapBtn.classList.toggle('is-docked', !!state.docked);
      snapBtn.title = state.docked
        ? (zh ? '已贴靠 Anki 右侧（点击重新对齐）' : 'Docked to Anki right edge (click to realign)')
        : (zh ? '贴靠到 Anki 右侧' : 'Snap to Anki right edge');
    }

    var bWrite = document.getElementById('otd-btn-write');
    var bAi = document.getElementById('otd-btn-ai');
    var lblAi = document.getElementById('otd-lbl-ai');
    var bGpt = document.getElementById('otd-btn-gpt');
    var bClip = document.getElementById('otd-btn-clip');
    var bApi = document.getElementById('otd-btn-api');
    if (bWrite) bWrite.textContent = isFlomo ? (zh ? '✍ 写条 Flomo' : '✍ Write Flomo') : (zh ? '✍ 记今日日记' : '✍ Log Today');
    if (bAi) bAi.textContent = zh ? '✨ AI 跨年总结' : '✨ AI Digest';
    if (lblAi) lblAi.textContent = zh ? '✨ 用 ChatGPT 生成一句话跨年总结并置顶首页' : '✨ Summarize with ChatGPT & pin to Home';
    if (bGpt) bGpt.textContent = zh ? '① 复制数据并打开 ChatGPT' : '① Copy Data & Open ChatGPT';
    if (bClip) bClip.textContent = zh ? '② 贴回回复并置顶' : '② Paste Reply & Pin';
    if (bApi) bApi.hidden = !P.ai_configured;

    var wLbl = document.getElementById('otd-lbl-write');
    var wInp = document.getElementById('otd-inp-write');
    var wSub = document.getElementById('otd-submit-write');
    if (wLbl) {
      wLbl.textContent = isFlomo
        ? (zh ? '发送一条新 Flomo（自动附带今日学习足迹）' : 'Send to Flomo (includes Anki stats)')
        : (zh ? '写入今日 Obsidian 日记（自动附带今日学习足迹）' : 'Write to today\'s Obsidian diary');
    }
    if (wInp) {
      wInp.placeholder = isFlomo
        ? (zh ? '写下今天的闪念…将通过 flomo:// 一键唤起发送' : 'Write a quick Flomo memo...')
        : (zh ? '写下今天的学习感悟或一句话记录…' : 'Write today\'s Anki reflection...');
    }
    if (wSub) {
      wSub.textContent = isFlomo ? (zh ? '发送到 Flomo' : 'Send to Flomo') : (zh ? '保存到日记' : 'Save to Diary');
    }

    var yearsEl = document.getElementById('otd-years');
    if (yearsEl) {
      var list = P.years || [];
      if (!list.length) {
        yearsEl.innerHTML = '<span class="badge">' + (zh ? '今年是新起点' : 'First year baseline') + '</span>';
      } else {
        yearsEl.innerHTML = list.map(function(item) {
          var active = Number(item.year) === Number(state.selectedYear) ? ' active' : '';
          var ago = Number(item.years_ago) === 1 ? (zh ? ' · 去年' : ' · 1y') : (zh ? (' · ' + item.years_ago + '年前') : (' · ' + item.years_ago + 'y'));
          return '<button type="button" class="year-chip' + active + '" onclick="otdWin.selectYear(' + Number(item.year) + ')">' +
            esc(item.year) + ago + '</button>';
        }).join('');
      }
    }

    var item = activeItem();
    var bodyEl = document.getElementById('otd-body');
    if (!bodyEl) return;

    var html = [];
    if (P.pin && P.pin.text) {
      html.push(
        '<div class="card pin-card">' +
          '<div class="pin-head">' +
            '<span>✦ ' + esc(P.pin.source || 'ChatGPT') + (zh ? ' · 已置顶主页' : ' · Pinned') + '</span>' +
            '<button type="button" class="link-btn" onclick="otdWin.clearPin()">' + (zh ? '取消置顶' : 'Unpin') + '</button>' +
          '</div>' +
          '<div class="pin-body">' + esc(P.pin.text) + '</div>' +
        '</div>'
      );
    } else if (P.ai_digest && P.ai_digest.summary) {
      html.push(
        '<div class="card pin-card">' +
          '<div class="pin-head"><span>✦ AI · ' + esc(P.ai_digest.headline || (zh ? '跨年摘要' : 'Digest')) + '</span></div>' +
          '<div class="pin-body">' + esc(P.ai_digest.summary) + '</div>' +
        '</div>'
      );
    }

    html.push(renderAnkiCard(item));
    html.push(renderNotesCard(item));
    bodyEl.innerHTML = html.join('');
    bindRefTriggers();
  }

  window.__otdRender = function(payload, selectedYear, zh, dark, docked) {
    state.payload = payload || {};
    state.zh = zh !== false;
    state.dark = !!dark;
    if (typeof docked === 'boolean') state.docked = docked;

    var years = state.payload.years || [];
    var picked = null;
    if (selectedYear != null && years.some(function(y) { return Number(y.year) === Number(selectedYear); })) {
      picked = Number(selectedYear);
    } else if (years.length) {
      var def = years[state.payload.default_index || 0] || years[0];
      picked = Number(def.year);
    }
    state.selectedYear = picked;
    if (picked != null) emit('select_year:' + picked);
    renderAll();
  };

  window.__otdSetDocked = function(docked) {
    state.docked = !!docked;
    var zh = !!state.zh;
    var snapBtn = document.getElementById('otd-snap-btn');
    if (snapBtn) {
      snapBtn.classList.toggle('is-docked', !!state.docked);
      snapBtn.title = state.docked
        ? (zh ? '已贴靠 Anki 右侧（点击重新对齐）' : 'Docked to Anki right edge (click to realign)')
        : (zh ? '贴靠到 Anki 右侧' : 'Snap to Anki right edge');
    }
  };

  window.__otdStatus = function(msg) { setStatus(msg); };

  window.otdWin = {
    selectYear: function(yr) {
      state.selectedYear = Number(yr);
      emit('select_year:' + state.selectedYear);
      renderAll();
    },
    cycleYear: function() {
      var years = (state.payload || {}).years || [];
      if (years.length <= 1) return;
      var curIdx = 0;
      for (var i = 0; i < years.length; i++) {
        if (Number(years[i].year) === Number(state.selectedYear)) { curIdx = i; break; }
      }
      var nextYr = Number(years[(curIdx + 1) % years.length].year);
      this.selectYear(nextYr);
    },
    openObsidian: function() {
      var item = activeItem();
      var fp = item && item.obsidian && item.obsidian.file_path ? item.obsidian.file_path : '';
      if (fp) emit('open_obsidian:' + encodeURIComponent(fp));
    },
    openFlomoWeb: function() {
      emit('open_flomo_web:' + selectedDateStr());
    },
    toggleFlomoTokenBox: function() {
      state.tokenBoxOpen = !state.tokenBoxOpen;
      renderAll();
      if (state.tokenBoxOpen) {
        var el = document.getElementById('otd-flomo-token-inp');
        if (el) el.focus();
      }
    },
    saveFlomoToken: function() {
      var inp = document.getElementById('otd-flomo-token-inp');
      var tok = inp ? inp.value.trim() : '';
      if (!tok) { setStatus(state.zh ? '请先粘贴 Flomo 个人 Token' : 'Please paste your Flomo token first'); return; }
      state.tokenBoxOpen = false;
      setStatus(state.zh ? '正在连接官方 Flomo MCP 并拉取那年今日…' : 'Connecting Flomo MCP & syncing...');
      emit('save_flomo_token:' + encodeURIComponent(tok));
    },
    clearFlomoToken: function() {
      state.tokenBoxOpen = false;
      emit('clear_flomo_token');
    },
    syncFlomo: function() {
      setStatus(state.zh ? '正在通过官方 Flomo MCP 拉取历年今日…' : 'Syncing Flomo On This Day...');
      emit('sync_flomo_mcp');
    },
    openMemoUrl: function(encUrl) {
      emit('open_memo_url:' + encUrl);
    },
    openUrl: function(url) {
      emit('open_url:' + encodeURIComponent(url));
    },
    toggleBox: function(kind) {
      var bw = document.getElementById('otd-box-write');
      var ba = document.getElementById('otd-box-ai');
      if (!bw || !ba) return;
      var showW = kind === 'write' && bw.hidden;
      var showA = kind === 'ai' && ba.hidden;
      bw.hidden = !showW;
      ba.hidden = !showA;
      if (showW) { var iw = document.getElementById('otd-inp-write'); if (iw) iw.focus(); }
    },
    submitWrite: function() {
      var inp = document.getElementById('otd-inp-write');
      var txt = inp ? inp.value.trim() : '';
      var isFlomo = (state.payload || {}).note_source === 'flomo';
      if (!txt) { setStatus(state.zh ? '请先输入内容' : 'Please enter text first'); return; }
      emit((isFlomo ? 'create_flomo:' : 'append_diary:') + encodeURIComponent(txt));
      if (inp) inp.value = '';
      this.toggleBox('');
      setStatus(
        isFlomo
          ? (state.zh ? '已唤起 Flomo 写入界面 ✓' : 'Opened Flomo composer ✓')
          : (state.zh ? '已写入今日 Obsidian 日记 ✓' : 'Saved to today\'s diary ✓')
      );
    },
    submitPin: function() {
      var inp = document.getElementById('otd-inp-pin');
      var txt = inp ? inp.value.trim() : '';
      if (!txt) { setStatus(state.zh ? '请先输入或粘贴总结内容' : 'Please enter text first'); return; }
      emit('save_pin:' + encodeURIComponent(txt));
      if (inp) inp.value = '';
      this.toggleBox('');
      setStatus(state.zh ? '已置顶到 Anki 主页 ✓' : 'Pinned ✓');
    },
    openChatGPT: function() {
      emit('open_chatgpt');
      setStatus(
        state.zh
          ? '第 ① 步完成：已复制数据并打开 ChatGPT。发送后复制它的回复，再点第 ② 步「贴回回复并置顶」。'
          : 'Step 1 done: data copied & ChatGPT opened. Send, copy the reply, then click Step 2.'
      );
    },
    pinClipboard: function() {
      emit('pin_clipboard');
    },
    clearPin: function() {
      emit('clear_pin');
    },
    runApi: function() {
      emit('run_ai');
    },
    snapRight: function() {
      emit('snap_right');
    },
    close: function() {
      emit('close');
    }
  };

  (function setupPopEvents() {
    var pop = document.getElementById('otd-ref-popover');
    if (pop) {
      pop.addEventListener('mouseenter', function() {
        if (refHideTimer) { clearTimeout(refHideTimer); refHideTimer = null; }
      });
      pop.addEventListener('mouseleave', scheduleRefHide);
    }
    document.addEventListener('click', function(e) {
      var linkTarget = e.target && e.target.closest ? e.target.closest('[data-ext-url]') : null;
      if (linkTarget) {
        var url = linkTarget.getAttribute('data-ext-url');
        if (url) {
          e.preventDefault();
          e.stopPropagation();
          otdWin.openUrl(url);
        }
        return;
      }
      if (pop && pop.classList.contains('is-open')) {
        if (pop.contains(e.target) || (activeRefTrigger && activeRefTrigger.contains(e.target))) return;
        hideRefPopover();
      }
    });
    window.addEventListener('resize', function() {
      if (pop && pop.classList.contains('is-open') && activeRefTrigger) {
        positionRefPopover(activeRefTrigger);
      }
    });
    var scroller = document.getElementById('otd-body');
    if (scroller) {
      scroller.addEventListener('scroll', function() {
        if (pop && pop.classList.contains('is-open')) hideRefPopover();
      });
    }
  })();

  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
      var pop = document.getElementById('otd-ref-popover');
      if (pop && pop.classList.contains('is-open')) {
        hideRefPopover();
      } else {
        emit('close');
      }
    }
  });

  emit('ready');
})();
</script>
</body>
</html>
"""


def build_side_window_html() -> str:
    """Return the side-window HTML document (also used by syntax verification checks)."""
    return _SIDE_WINDOW_HTML


_SIDE_WINDOW_INSTANCE: Optional["OnThisDaySideWindow"] = None


if _QT_AVAILABLE:

    class _OtdWebPage(QWebEnginePage):
        def __init__(self, parent: Any, on_command: Callable[[str], None]) -> None:
            super().__init__(parent)
            self._on_command = on_command

        def javaScriptConsoleMessage(self, _level: Any, message: Any, _line: Any, _source: Any) -> None:
            prefix = "SYNAPSEPRO_OTD:"
            if isinstance(message, str) and message.startswith(prefix):
                try:
                    self._on_command(message[len(prefix) :])
                except Exception as exc:
                    print(f"SynapsePro OTD window console bridge error: {exc}")

    class _MainWindowDockFilter(QObject):
        def __init__(self, side_win: "OnThisDaySideWindow") -> None:
            super().__init__(side_win)
            self._win = side_win

        def eventFilter(self, obj: Any, event: Any) -> bool:
            try:
                etype = event.type()
                if etype in (
                    QEvent.Type.Move,
                    QEvent.Type.Resize,
                    QEvent.Type.WindowStateChange,
                ):
                    if self._win.isVisible() and self._win._docked and not obj.isMinimized():
                        self._win.schedule_reposition()
                elif etype == QEvent.Type.Close:
                    self._win.close()
            except Exception:
                pass
            return False

    class OnThisDaySideWindow(QWidget):
        """Independent top-level side window docked cleanly to Anki's right edge."""

        def __init__(
            self,
            mw_ref: Any,
            settings: Dict[str, Any],
            save_settings_cb: Optional[Callable[[], None]] = None,
        ) -> None:
            super().__init__(None, Qt.WindowType.Window)
            self._mw = mw_ref
            self._settings = settings
            self._save_settings_cb = save_settings_cb
            self._streak = 0
            self._selected_year: Optional[int] = None
            self._zh = True
            self._docked = True
            self._programmatic_move = False
            self._ready = False
            self._dock_filter = _MainWindowDockFilter(self)

            self.setWindowTitle("那年今日 · On This Day" if self._zh else _("On This Day"))
            self.setMinimumSize(320, 420)
            self.resize(430, 740)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)

            self._view = QWebEngineView(self)
            self._page = _OtdWebPage(self._view, self._on_js_command)
            self._view.setPage(self._page)
            try:
                self._view.settings().setAttribute(
                    QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True
                )
            except Exception:
                pass
            layout.addWidget(self._view)

            self._apply_theme_bg()

            self._reposition_timer = QTimer(self)
            self._reposition_timer.setSingleShot(True)
            self._reposition_timer.timeout.connect(self.reposition_docked)

            self._unblock_move_timer = QTimer(self)
            self._unblock_move_timer.setSingleShot(True)
            self._unblock_move_timer.timeout.connect(self._clear_programmatic_flag)

            if self._mw is not None:
                try:
                    self._mw.installEventFilter(self._dock_filter)
                except Exception:
                    pass

            self._view.setHtml(_SIDE_WINDOW_HTML)

        def _is_dark(self) -> bool:
            try:
                from aqt.theme import theme_manager

                return bool(theme_manager.night_mode)
            except Exception:
                return False

        def _apply_theme_bg(self) -> None:
            try:
                self._page.setBackgroundColor(
                    QColor("#1b1c20") if self._is_dark() else QColor("#f6f3eb")
                )
            except Exception:
                pass

        def _clear_programmatic_flag(self) -> None:
            self._programmatic_move = False

        def _expected_dock_geometry(self) -> Tuple[int, int, int, int, int, int]:
            mw_ref = self._mw
            if mw_ref is None:
                return 100, 100, 430, 740, 0, 0
            mw_geo = mw_ref.frameGeometry()
            screen = None
            try:
                screen = mw_ref.screen()
            except Exception:
                screen = None
            if screen is None and QApplication is not None:
                screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else mw_geo

            self_fg = self.frameGeometry()
            self_cg = self.geometry()
            frame_w = max(0, self_fg.width() - self_cg.width()) if self.isVisible() else max(0, mw_geo.width() - mw_ref.geometry().width())
            frame_h = max(0, self_fg.height() - self_cg.height()) if self.isVisible() else max(0, mw_geo.height() - mw_ref.geometry().height())

            right_space = avail.right() - mw_geo.right()
            if right_space >= 320:
                total_w = min(480, right_space)
                x = mw_geo.right() + 1
            else:
                total_w = min(480, max(360, avail.width() - 40))
                x = avail.right() - total_w + 1

            y = max(avail.top(), mw_geo.top())
            total_h = min(mw_geo.height(), avail.bottom() - y + 1)
            return x, y, total_w, total_h, frame_w, frame_h

        def schedule_reposition(self) -> None:
            self._reposition_timer.start(30)

        def reposition_docked(self, force: bool = False) -> None:
            if force:
                self._docked = True
                if self._ready:
                    self._page.runJavaScript("window.__otdSetDocked && window.__otdSetDocked(true);")
            if not self._docked or self._mw is None:
                return
            x, y, total_w, total_h, frame_w, frame_h = self._expected_dock_geometry()
            self._programmatic_move = True
            self.resize(max(320, total_w - frame_w), max(420, total_h - frame_h))
            self.move(x, y)
            self._unblock_move_timer.start(95)

        def moveEvent(self, event: Any) -> None:
            super().moveEvent(event)
            if not self._programmatic_move and self._docked and self.isVisible():
                exp_x, exp_y, *_rest = self._expected_dock_geometry()
                pos = self.frameGeometry().topLeft()
                if math.hypot(pos.x() - exp_x, pos.y() - exp_y) > 28:
                    self._docked = False
                    if self._ready:
                        self._page.runJavaScript("window.__otdSetDocked && window.__otdSetDocked(false);")

        def showEvent(self, event: Any) -> None:
            super().showEvent(event)
            _notify_deck_browser_side_state(self._mw, True)

        def hideEvent(self, event: Any) -> None:
            super().hideEvent(event)
            _notify_deck_browser_side_state(self._mw, False)

        def closeEvent(self, event: Any) -> None:
            _notify_deck_browser_side_state(self._mw, False)
            super().closeEvent(event)

        def update_state(
            self,
            settings: Dict[str, Any],
            streak: int = 0,
            selected_year: Optional[int] = None,
            zh: bool = True,
        ) -> None:
            self._settings = settings
            self._streak = int(streak or 0)
            self._zh = bool(zh)
            self._selected_year = int(selected_year) if selected_year is not None else None
            self.setWindowTitle("那年今日 · On This Day" if self._zh else "On This Day")
            self._apply_theme_bg()
            if self._ready:
                self._push_payload()

        def open_docked(
            self,
            settings: Dict[str, Any],
            streak: int = 0,
            selected_year: Optional[int] = None,
            zh: bool = True,
        ) -> None:
            self.update_state(settings, streak=streak, selected_year=selected_year, zh=zh)
            self._docked = True
            self.reposition_docked(force=True)
            self.show()
            self.raise_()
            self.activateWindow()
            QTimer.singleShot(55, lambda: self.reposition_docked(force=True))

        def _push_payload(self, force_refresh: bool = False) -> None:
            col = getattr(self._mw, "col", None) if self._mw else None
            payload = on_this_day.get_dashboard_payload(
                col, self._settings, streak=self._streak, force_refresh=force_refresh
            )
            safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
            yr_js = "null" if self._selected_year is None else str(int(self._selected_year))
            zh_js = "true" if self._zh else "false"
            dark_js = "true" if self._is_dark() else "false"
            dock_js = "true" if self._docked else "false"
            self._page.runJavaScript(
                f"window.__otdRender && window.__otdRender({safe_json}, {yr_js}, {zh_js}, {dark_js}, {dock_js});"
            )
            if payload.get("flomo_mcp_needs_sync"):
                self._trigger_flomo_sync(payload, force=False)

        def _trigger_flomo_sync(
            self, payload: Optional[Dict[str, Any]] = None, force: bool = False
        ) -> None:
            if flomo_mcp is None:
                return
            col = getattr(self._mw, "col", None) if self._mw else None
            p = payload or on_this_day.get_dashboard_payload(col, self._settings, streak=self._streak)
            years = list(p.get("flomo_sync_years") or [])
            mmdd = str(p.get("mmdd") or "")
            date_iso = str(p.get("date") or "")

            def _on_done(ok: bool, msg: str) -> None:
                if ok:
                    done_msg = "✓ 已同步 Flomo 云端那年今日" if self._zh else "✓ Synced Flomo On This Day"
                    if self._ready:
                        self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(done_msg)});")
                    tooltip(done_msg)
                    self._push_payload(force_refresh=True)
                    self._refresh_deck_browser()
                elif "invalid_token" in msg:
                    err_msg = (
                        "Flomo Token 无效或需要 PRO/MAX 权限，请重新从「设置 → MCP / API」复制"
                        if self._zh
                        else "Invalid Flomo token or PRO/MAX required"
                    )
                    if self._ready:
                        self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(err_msg)});")
                    tooltip(err_msg)
                else:
                    err_msg = f"Flomo 同步失败：{msg[:80]}" if self._zh else f"Flomo sync failed: {msg[:80]}"
                    if self._ready:
                        self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(err_msg)});")
                    tooltip(err_msg)

            started, reason = flomo_mcp.sync_on_this_day_async(
                years,
                mmdd,
                date_iso,
                bill_filter_fn=on_this_day.is_bill_memo_text,
                on_done=_on_done,
                invalidate_cb=on_this_day.invalidate_cache,
                force=force,
            )
            if started and self._ready:
                wait_msg = "正在连接官方 Flomo MCP 拉取历年今日笔记…" if self._zh else "Syncing Flomo On This Day..."
                self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(wait_msg)});")
            elif not started and reason == "no_token" and self._ready:
                msg = "请先绑定 Flomo 个人 Token" if self._zh else "Configure Flomo token first"
                self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(msg)});")

        def _refresh_deck_browser(self) -> None:
            try:
                if self._mw and getattr(self._mw, "state", "") == "deckBrowser":
                    self._mw.deckBrowser.refresh()
            except Exception:
                pass

        def _on_js_command(self, rest: str) -> None:
            import urllib.parse as _up

            action, _sep, arg = rest.partition(":")
            col = getattr(self._mw, "col", None) if self._mw else None
            if action == "ready":
                self._ready = True
                self._push_payload()
                return
            if action == "close":
                self.hide()
                return
            if action == "snap_right":
                self.reposition_docked(force=True)
                return
            if action == "select_year":
                if arg and arg.strip().isdigit():
                    self._selected_year = int(arg.strip())
                return
            if action == "open_obsidian":
                ok = on_this_day.open_obsidian_file(_up.unquote(arg), self._settings)
                if not ok:
                    tooltip(_("Could not open note in Obsidian"))
                return
            if action == "open_flomo_web":
                on_this_day.open_flomo_web("")
                return
            if action == "save_flomo_token":
                tok = _up.unquote(arg).strip()
                if flomo_mcp is not None and flomo_mcp.save_flomo_token(tok):
                    on_this_day.invalidate_cache()
                    self._push_payload(force_refresh=True)
                    self._trigger_flomo_sync(force=True)
                return
            if action == "clear_flomo_token":
                if flomo_mcp is not None:
                    flomo_mcp.save_flomo_token("")
                    on_this_day.invalidate_cache()
                    self._push_payload(force_refresh=True)
                    self._refresh_deck_browser()
                    tooltip("已清除 Flomo Token" if self._zh else "Flomo token cleared")
                return
            if action == "sync_flomo_mcp":
                self._trigger_flomo_sync(force=True)
                return
            if action == "open_memo_url":
                url = _up.unquote(arg).strip()
                if url.startswith("https://v.flomoapp.com/"):
                    on_this_day.open_url(url)
                return
            if action == "open_url":
                on_this_day.open_url(_up.unquote(arg).strip())
                return
            if action == "create_flomo":
                ok, _kind = on_this_day.create_flomo_memo(
                    _up.unquote(arg), col, streak=self._streak
                )
                if ok:
                    tooltip(
                        "已唤起 Flomo 并填入今日学习总结（也已复制到剪贴板）"
                        if self._zh
                        else "Opened Flomo composer (also copied to clipboard)"
                    )
                return
            if action == "append_diary":
                ok, _info = on_this_day.append_to_today_diary(
                    _up.unquote(arg), self._settings, col, streak=self._streak
                )
                if ok:
                    tooltip(_("Saved today's Anki stats & reflection to diary"))
                    self._push_payload(force_refresh=True)
                    self._refresh_deck_browser()
                else:
                    msg = _("Could not locate Obsidian diary folder — check Settings > Dashboard")
                    self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(msg)});")
                    tooltip(msg)
                return
            if action == "save_pin":
                ok, _ = on_this_day.save_pin(_up.unquote(arg), source="ChatGPT")
                if ok:
                    self._push_payload(force_refresh=True)
                    self._refresh_deck_browser()
                return
            if action == "pin_clipboard":
                ok, reason = on_this_day.pin_from_clipboard(source="ChatGPT")
                if ok:
                    msg = _("Pinned clipboard summary to On This Day")
                    self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(msg)});")
                    tooltip(msg)
                    self._push_payload(force_refresh=True)
                    self._refresh_deck_browser()
                elif reason == "still_prompt":
                    msg = (
                        "剪贴板里还是提问词！请先在 ChatGPT 里 ⌘V 发送并复制它的回复，再点第 ② 步"
                        if self._zh
                        else "Clipboard still holds the prompt — send it in ChatGPT and copy the reply first!"
                    )
                    self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(msg)});")
                    tooltip(msg)
                else:
                    msg = (
                        "剪贴板为空，请先复制 ChatGPT 的回复"
                        if self._zh
                        else "Clipboard is empty — copy ChatGPT's reply first"
                    )
                    self._page.runJavaScript(f"window.__otdStatus && window.__otdStatus({json.dumps(msg)});")
                    tooltip(msg)
                return
            if action == "clear_pin":
                on_this_day.clear_pin()
                self._push_payload(force_refresh=True)
                self._refresh_deck_browser()
                return
            if action == "open_chatgpt":
                payload = on_this_day.get_dashboard_payload(col, self._settings, streak=self._streak)
                on_this_day.launch_chatgpt_bridge(payload, zh=self._zh)
                tooltip(
                    "第 ① 步完成：已复制数据并打开 ChatGPT"
                    if self._zh
                    else _("Copied On This Day prompt to clipboard")
                )
                return
            if action == "run_ai":
                def _on_ai(ok: bool, msg: str) -> None:
                    if ok:
                        tooltip(_("On This Day AI digest updated"))
                        self._push_payload(force_refresh=True)
                        self._refresh_deck_browser()
                    else:
                        tooltip(_("AI digest failed: {}").format(msg[:80]))

                started, reason = on_this_day.trigger_ai_digest_async(
                    col, self._settings, streak=self._streak, on_done=_on_ai, force=True
                )
                if not started:
                    tooltip(
                        _("Configure API key in Settings > Dashboard first")
                        if reason in ("ai_disabled", "no_api_key")
                        else reason
                    )


def toggle_or_open_side_window(
    mw_ref: Any,
    settings: Dict[str, Any],
    save_settings_cb: Optional[Callable[[], None]] = None,
    streak: int = 0,
    selected_year: Optional[int] = None,
    zh: bool = True,
) -> None:
    global _SIDE_WINDOW_INSTANCE
    if not _QT_AVAILABLE or mw_ref is None:
        return
    if _SIDE_WINDOW_INSTANCE is None:
        _SIDE_WINDOW_INSTANCE = OnThisDaySideWindow(mw_ref, settings, save_settings_cb)
        _SIDE_WINDOW_INSTANCE.open_docked(settings, streak=streak, selected_year=selected_year, zh=zh)
        return
    if _SIDE_WINDOW_INSTANCE.isVisible():
        if selected_year is not None and _SIDE_WINDOW_INSTANCE._selected_year != int(selected_year):
            _SIDE_WINDOW_INSTANCE.update_state(settings, streak=streak, selected_year=selected_year, zh=zh)
            _SIDE_WINDOW_INSTANCE.raise_()
        else:
            _SIDE_WINDOW_INSTANCE.hide()
        return
    _SIDE_WINDOW_INSTANCE.open_docked(settings, streak=streak, selected_year=selected_year, zh=zh)


def refresh_side_window_if_open(
    mw_ref: Any,
    settings: Dict[str, Any],
    streak: int = 0,
    zh: bool = True,
) -> None:
    if _SIDE_WINDOW_INSTANCE is None:
        return
    try:
        if _SIDE_WINDOW_INSTANCE.isVisible():
            _SIDE_WINDOW_INSTANCE.update_state(settings, streak=streak, zh=zh)
    except Exception:
        pass


def _notify_deck_browser_side_state(mw_ref: Any, is_open: bool) -> None:
    try:
        if mw_ref and getattr(mw_ref, "state", "") == "deckBrowser":
            db = getattr(mw_ref, "deckBrowser", None)
            web = getattr(db, "web", None) if db else None
            if web is not None:
                flag = "true" if is_open else "false"
                web.eval(f"window.__spOtd && window.__spOtd.setSideOpen({flag});")
    except Exception:
        pass


def is_side_window_open() -> bool:
    try:
        return bool(_SIDE_WINDOW_INSTANCE is not None and _SIDE_WINDOW_INSTANCE.isVisible())
    except Exception:
        return False


def close_side_window() -> None:
    global _SIDE_WINDOW_INSTANCE
    if _SIDE_WINDOW_INSTANCE is None:
        return
    try:
        _SIDE_WINDOW_INSTANCE.close()
    except Exception:
        pass
    _SIDE_WINDOW_INSTANCE = None
