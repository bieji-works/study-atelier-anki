"""Public opt-in Study Atelier note template & 1-card demo importer.

Creates a clean standalone note type ("Study Atelier") with the warm paper + sage green
palette, full-width Flow Ruler focus timer divider, 2-level dewdrop tag reveal, left-aligned
hover-zoom images, inline audio placement, and misty auto-fold for long references.

Uses only legal system serif/sans fallback fonts (no bundled commercial .ttf files).
Never modifies or overwrites any existing user note types or cards.
"""

from __future__ import annotations

import re
from typing import Any, List

NOTE_TYPE_NAME = "Study Atelier"
DEMO_DECK_NAME = "Study Atelier Demo"
STYLE_START = "/* bj-style:start */"
STYLE_END = "/* bj-style:end */"

DIVIDER_START = "<!-- bj-divider:start -->"
DIVIDER_END = "<!-- bj-divider:end -->"
SCRIPT_START = "<!-- bj-timer-script:start -->"
SCRIPT_END = "<!-- bj-timer-script:end -->"

FRONT_HORIZON_HTML = f"""{DIVIDER_START}
<div class="bj-horizon bj-horizon-front" title="专注回忆中 · 点击或按 P 暂停并取消自动翻面 · 双击重置">
  <span class="bj-line bj-line-l"></span>
  <span class="bj-dial" role="button" tabindex="0">
    <svg class="bj-ring" viewBox="0 0 18 18" aria-hidden="true">
      <circle class="bj-ring-bg" cx="9" cy="9" r="6.5"/>
      <circle class="bj-ring-fg" cx="9" cy="9" r="6.5"/>
    </svg>
    <span class="bj-phase">Recall</span>
    <span class="bj-time">00:00</span>
  </span>
  <span class="bj-line bj-line-r"></span>
</div>
{DIVIDER_END}"""

BACK_DIVIDER_HTML = f"""{DIVIDER_START}
<div class="bj-horizon bj-horizon-back" title="点击或按 P 暂停 · 双击重置">
  <span class="bj-line bj-line-l"></span>
  <span class="bj-dial" role="button" tabindex="0">
    <svg class="bj-ring" viewBox="0 0 18 18" aria-hidden="true">
      <circle class="bj-ring-bg" cx="9" cy="9" r="6.5"/>
      <circle class="bj-ring-fg" cx="9" cy="9" r="6.5"/>
    </svg>
    <span class="bj-think" hidden></span>
    <span class="bj-sep-dot" hidden>·</span>
    <span class="bj-phase">Focus</span>
    <span class="bj-time">00:00</span>
  </span>
  <span class="bj-line bj-line-r"></span>
</div>
{DIVIDER_END}"""

TIMER_SCRIPT = f"""{SCRIPT_START}
<script>
(() => {{
  const boot = () => {{
    if (window.__bjTimerId) {{
      clearInterval(window.__bjTimerId);
      window.__bjTimerId = null;
    }}
    if (typeof window.__bjTimerCleanup === "function") {{
      window.__bjTimerCleanup();
      window.__bjTimerCleanup = null;
    }}
    const backHorizon = document.querySelector(".bj-horizon-back");
    const frontHorizon = document.querySelector(".bj-horizon-front");
    const active = backHorizon || frontHorizon;
    if (!active) return;

    const isBack = Boolean(backHorizon);
    const side = isBack ? "back" : "front";
    const dial = active.querySelector(".bj-dial");
    const timeEl = active.querySelector(".bj-time");
    const phaseEl = active.querySelector(".bj-phase");
    const thinkEl = active.querySelector(".bj-think");
    const dotEl = active.querySelector(".bj-sep-dot");
    const ringFg = active.querySelector(".bj-ring-fg");
    const CIRC = 2 * Math.PI * 6.5;

    const now = Date.now();
    let thinkSec = null;
    if (!isBack) {{
      window.__bjQStart = now;
    }} else if (typeof window.__bjQStart === "number" && window.__bjQStart > 0) {{
      thinkSec = Math.max(0, Math.round((now - window.__bjQStart) / 1000));
      window.__bjQStart = null;
    }}

    if (isBack && thinkEl && dotEl && thinkSec !== null) {{
      thinkEl.textContent = thinkSec >= 45 ? ("思 " + thinkSec + "s(建议拆卡)") : ("思 " + thinkSec + "s");
      thinkEl.hidden = false;
      dotEl.hidden = false;
    }}

    const cfg = {{ alertSec: 0, revealSec: 0, autoAgainSec: 0, autoAction: "again", autoTag: "", autoSkip: false, autoRevealOnAction: false }};
    let elapsedMs = 0;
    let lastTick = Date.now();
    let paused = false;
    let manualPaused = false;
    let editingPaused = false;
    let hiddenPaused = false;
    let autoCancelled = false;
    let actionTriggered = false;
    let revealTriggered = false;
    let revealDelayId = null;
    let alertPulsed = false;
    let alertSounded = false;

    const getAudioCtx = () => {{
      try {{
        if (!window.__bjAudioCtx) {{
          const AC = window.AudioContext || window.webkitAudioContext;
          if (!AC) return null;
          window.__bjAudioCtx = new AC();
        }}
        if (window.__bjAudioCtx && window.__bjAudioCtx.state === "suspended") {{
          window.__bjAudioCtx.resume().catch(() => {{}});
        }}
        return window.__bjAudioCtx;
      }} catch (_e) {{
        return null;
      }}
    }};

    const playTone = (ac, freq, startTime, dur, peakGain) => {{
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, startTime);
      gain.gain.setValueAtTime(0.0001, startTime);
      gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, peakGain), startTime + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start(startTime);
      osc.stop(startTime + dur + 0.02);
    }};

    const playAlertChime = () => {{
      if (alertSounded) return;
      alertSounded = true;
      try {{
        const ac = getAudioCtx();
        if (!ac) return;
        const t = ac.currentTime;
        // 温润轻柔的 C5-E5 双音提示（约 0.7s，不打断 Anki 原声播放）
        playTone(ac, 523.25, t, 0.62, 0.09);
        playTone(ac, 1046.50, t, 0.34, 0.022);
        playTone(ac, 659.25, t + 0.09, 0.56, 0.055);
      }} catch (_e) {{}}
    }};

    const fireAlertCue = () => {{
      if (!alertPulsed) {{
        alertPulsed = true;
        active.classList.add("is-alert-pulse");
      }}
      playAlertChime();
    }};

    const isEditable = (el) => {{
      if (!el || el.nodeType !== 1) return false;
      const tag = el.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
      return Boolean(el.isContentEditable || (el.closest && el.closest('[contenteditable="true"], [contenteditable=""]')));
    }};

    const syncPausedState = () => {{
      const next = manualPaused || editingPaused || hiddenPaused;
      if (next !== paused) {{
        paused = next;
        lastTick = Date.now();
      }}
    }};

    const applyCfg = (raw) => {{
      if (!raw || typeof raw !== "object") return;
      if (raw.side && raw.side !== side) return;
      cfg.alertSec = Math.max(0, Number(raw.alertSec) || 0);
      cfg.revealSec = Math.max(0, Number(raw.revealSec) || 0);
      cfg.autoAgainSec = Math.max(0, Number(raw.autoAgainSec) || 0);
      cfg.autoAction = String(raw.autoAction || "again").toLowerCase();
      cfg.autoTag = String(raw.autoTag || "");
      cfg.autoSkip = Boolean(raw.autoSkip);
      cfg.autoRevealOnAction = Boolean(raw.autoRevealOnAction);
      render();
    }};

    const isNonAdvancingAction = () => (
      cfg.autoAction === "tag" || cfg.autoAction.startsWith("flag:")
    );

    const effectiveRevealSec = () => {{
      if (cfg.revealSec > 0) return cfg.revealSec;
      if (!isBack && cfg.autoSkip && cfg.autoAgainSec > 0 && isNonAdvancingAction() && cfg.autoRevealOnAction) {{
        return cfg.autoAgainSec;
      }}
      return 0;
    }};

    const hasActiveAuto = () => {{
      if (autoCancelled) return false;
      if (!isBack && !actionTriggered && cfg.autoSkip && cfg.autoAgainSec > 0) return true;
      if (!isBack && !revealTriggered && effectiveRevealSec() > 0) return true;
      if (isBack && !actionTriggered && !cfg.autoSkip && cfg.autoAgainSec > 0) return true;
      return false;
    }};

    const fmt = (sec) => {{
      const m = String(Math.floor(sec / 60)).padStart(2, "0");
      const s = String(sec % 60).padStart(2, "0");
      return m + ":" + s;
    }};

    const togglePause = () => {{
      if (hasActiveAuto()) {{
        autoCancelled = true;
      }}
      if (revealDelayId) {{
        clearTimeout(revealDelayId);
        revealDelayId = null;
      }}
      manualPaused = !manualPaused;
      syncPausedState();
      render();
    }};

    const resetTimer = () => {{
      elapsedMs = 0;
      manualPaused = false;
      autoCancelled = true;
      alertPulsed = false;
      alertSounded = false;
      if (revealDelayId) {{
        clearTimeout(revealDelayId);
        revealDelayId = null;
      }}
      active.classList.remove("is-alert-pulse");
      syncPausedState();
      lastTick = Date.now();
      render();
    }};

    const updatePhase = (sec) => {{
      active.classList.remove("is-fast", "is-focus", "is-alert", "is-long", "is-paused");
      if (paused) {{
        active.classList.add("is-paused");
        phaseEl.textContent = editingPaused ? "Typing" : (hiddenPaused ? "Away" : "Paused");
        return;
      }}
      if (!isBack) {{
        const revSec = effectiveRevealSec();
        if (!autoCancelled && revSec > 0 && cfg.alertSec > 0 && sec >= cfg.alertSec) {{
          active.classList.add("is-alert");
          phaseEl.textContent = "Soon";
          fireAlertCue();
          return;
        }}
        // 保持干净克制的原始文案（不在胶囊里塞旗标/标签名）
        if (sec < 25) {{
          active.classList.add("is-focus");
          if (cfg.alertSec > 0 && sec >= cfg.alertSec) {{
            phaseEl.textContent = "Nudge";
            active.classList.add("is-alert");
            if (!autoCancelled) fireAlertCue();
          }} else {{
            phaseEl.textContent = "Recall";
          }}
        }} else if (sec < 45) {{
          active.classList.add("is-focus");
          phaseEl.textContent = "Deep";
        }} else {{
          active.classList.add("is-long");
          phaseEl.textContent = "Overdue · Split?";
          if (!autoCancelled) fireAlertCue();
        }}
        return;
      }}
      // 背面核对/精读期：不误报拆卡
      if (thinkSec !== null && thinkSec < 3 && sec < 4) {{
        active.classList.add("is-fast");
        phaseEl.textContent = "Fast";
      }} else if (sec < 30) {{
        active.classList.add("is-focus");
        phaseEl.textContent = "Check";
      }} else {{
        active.classList.add("is-focus");
        phaseEl.textContent = "Read";
      }}
    }};

    const maybeAutoFire = (sec) => {{
      if (paused || autoCancelled) return;
      if (typeof pycmd !== "function") return;
      if (!isBack) {{
        const nonAdv = isNonAdvancingAction();
        const revSec = effectiveRevealSec();
        let firedNonAdvNow = false;
        if (!actionTriggered && cfg.autoSkip && cfg.autoAgainSec > 0 && sec >= cfg.autoAgainSec) {{
          actionTriggered = true;
          if (nonAdv) {{
            firedNonAdvNow = true;
            fireAlertCue();
            pycmd("bjfocus:action");
          }} else {{
            pycmd("bjfocus:action");
            return;
          }}
        }}
        if (!revealTriggered && revSec > 0 && sec >= revSec) {{
          revealTriggered = true;
          if (firedNonAdvNow) {{
            revealDelayId = setTimeout(() => {{
              revealDelayId = null;
              if (!paused && !autoCancelled) pycmd("ans");
            }}, 80);
          }} else {{
            pycmd("ans");
          }}
        }}
      }} else if (!actionTriggered && !cfg.autoSkip && cfg.autoAgainSec > 0 && sec >= cfg.autoAgainSec) {{
        actionTriggered = true;
        if (isNonAdvancingAction()) fireAlertCue();
        pycmd("bjfocus:action");
      }}
    }};

    const targetSec = () => {{
      if (!autoCancelled) {{
        if (!isBack) {{
          const revSec = effectiveRevealSec();
          if (revSec > 0) return revSec;
          if (!actionTriggered && cfg.autoSkip && cfg.autoAgainSec > 0) return cfg.autoAgainSec;
        }} else if (!actionTriggered && !cfg.autoSkip && cfg.autoAgainSec > 0) {{
          return cfg.autoAgainSec;
        }}
      }}
      return isBack ? 30 : 45;
    }};

    const render = () => {{
      if (!active.isConnected) {{
        if (window.__bjTimerId) {{
          clearInterval(window.__bjTimerId);
          window.__bjTimerId = null;
        }}
        if (typeof window.__bjTimerCleanup === "function") {{
          window.__bjTimerCleanup();
          window.__bjTimerCleanup = null;
        }}
        return;
      }}
      const cur = Date.now();
      if (!paused) {{
        elapsedMs += cur - lastTick;
      }}
      lastTick = cur;
      const sec = Math.floor(elapsedMs / 1000);
      const goal = targetSec();
      const showGoal = hasActiveAuto() && goal > 0;
      timeEl.textContent = showGoal ? (fmt(sec) + " / " + goal + "s") : fmt(sec);
      const spanMs = Math.max(1000, goal * 1000);
      const ratio = showGoal ? Math.min(1, elapsedMs / spanMs) : Math.min(1, (elapsedMs % spanMs) / spanMs);
      if (ringFg) {{
        ringFg.style.strokeDasharray = CIRC.toFixed(2);
        ringFg.style.strokeDashoffset = (CIRC * (1 - ratio)).toFixed(2);
      }}
      active.style.setProperty("--bj-prog", (Math.min(1, elapsedMs / spanMs) * 100).toFixed(1) + "%");
      updatePhase(sec);
      maybeAutoFire(sec);
    }};

    const onKeyDown = (ev) => {{
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      if (ev.key !== "p" && ev.key !== "P") return;
      if (isEditable(document.activeElement) || isEditable(ev.target)) return;
      ev.preventDefault();
      ev.stopPropagation();
      togglePause();
    }};
    const onVisibility = () => {{
      hiddenPaused = Boolean(document.hidden);
      syncPausedState();
      render();
    }};
    const onBlur = () => {{
      hiddenPaused = true;
      syncPausedState();
      render();
    }};
    const onFocus = () => {{
      hiddenPaused = Boolean(document.hidden);
      syncPausedState();
      render();
    }};
    const onFocusIn = (ev) => {{
      if (isEditable(ev.target)) {{
        if (hasActiveAuto()) autoCancelled = true;
        editingPaused = true;
        syncPausedState();
        render();
      }}
    }};
    const onFocusOut = () => {{
      setTimeout(() => {{
        editingPaused = isEditable(document.activeElement);
        syncPausedState();
        render();
      }}, 0);
    }};

    document.addEventListener("keydown", onKeyDown, true);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", onBlur);
    window.addEventListener("focus", onFocus);
    document.addEventListener("focusin", onFocusIn, true);
    document.addEventListener("focusout", onFocusOut, true);

    window.__bjSetFocusCfg = applyCfg;
    window.__bjPauseTimer = () => {{
      if (hasActiveAuto()) autoCancelled = true;
      manualPaused = true;
      syncPausedState();
      render();
    }};
    window.__bjTimerCleanup = () => {{
      document.removeEventListener("keydown", onKeyDown, true);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("focusin", onFocusIn, true);
      document.removeEventListener("focusout", onFocusOut, true);
      if (window.__bjSetFocusCfg === applyCfg) window.__bjSetFocusCfg = null;
      if (revealDelayId) {{
        clearTimeout(revealDelayId);
        revealDelayId = null;
      }}
      window.__bjPauseTimer = null;
    }};

    if (dial) {{
      dial.addEventListener("click", (ev) => {{
        ev.stopPropagation();
        togglePause();
      }});
      dial.addEventListener("dblclick", (ev) => {{
        ev.stopPropagation();
        resetTimer();
      }});
    }}

    if (window.__bjPendingFocusCfg && window.__bjPendingFocusCfg.side === side) {{
      applyCfg(window.__bjPendingFocusCfg);
    }} else {{
      render();
    }}
    window.__bjTimerId = setInterval(render, 250);
  }};

  const initTagDew = () => {{
    document.querySelectorAll(".mytag, .biaoqian").forEach((el) => {{
      if (el.dataset.bjDewBound) return;
      el.dataset.bjDewBound = "1";

      // 精确测量前两级标签（如 A1Book::书名 / A0Lang::NCE3）的像素宽度，只让第 3 级及以后雾化防泄题
      const rawText = (el.textContent || "").trim();
      const firstToken = rawText.split(/\\s+/)[0] || "";
      const parts = firstToken.split("::");
      if (parts.length > 2) {{
        const prefix = parts.slice(0, 2).join("::");
        const probe = document.createElement("span");
        probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;pointer-events:none;font:inherit;letter-spacing:inherit;";
        probe.textContent = prefix;
        el.appendChild(probe);
        const w = Math.ceil(probe.getBoundingClientRect().width);
        probe.remove();
        if (w > 0) {{
          el.style.setProperty("--bj-tag-clear", w + "px");
          el.style.setProperty("--bj-tag-fade", (w + 64) + "px");
          el.style.setProperty("--bj-tag-end", (w + 110) + "px");
        }}
      }} else {{
        // 只有 1~2 级标签时完全清晰显示，不误遮挡书名/学科
        el.style.setProperty("--bj-tag-clear", "100%");
        el.style.setProperty("--bj-tag-fade", "100%");
        el.style.setProperty("--bj-tag-end", "100%");
      }}

      el.addEventListener("mousemove", (ev) => {{
        const rect = el.getBoundingClientRect();
        el.style.setProperty("--mx", (ev.clientX - rect.left).toFixed(1) + "px");
        el.style.setProperty("--my", (ev.clientY - rect.top).toFixed(1) + "px");
        el.classList.add("is-peeking");
      }});
      el.addEventListener("mouseleave", () => {{
        el.classList.remove("is-peeking");
      }});
    }});
  }};

  const placeInlineAudio = () => {{
    const pairs = [
      [".wr-ref-row", ".wr-ref-text"],
      [".wr-answer-row", ".wr-answer"],
    ];
    pairs.forEach(([rowSel, textSel]) => {{
      document.querySelectorAll(rowSel).forEach((row) => {{
        const btn = row.querySelector(":scope > .audio-button");
        const textBox = row.querySelector(textSel);
        if (!btn || !textBox || !btn.innerHTML.trim()) return;
        const isHiddenMeta = (el) => Boolean(
          el && el.closest && el.closest("script, style, noscript, template, svg, .audio-button")
        );
        const walker = document.createTreeWalker(
          textBox,
          NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT
        );
        let lastText = null;
        let node;
        while ((node = walker.nextNode())) {{
          if (node.nodeType === 1) {{
            if (node.tagName === "IMG" && lastText) break;
            continue;
          }}
          if (isHiddenMeta(node.parentElement)) continue;
          if (node.nodeValue && node.nodeValue.trim().length > 0) {{
            lastText = node;
          }}
        }}
        if (lastText && lastText.parentNode) {{
          btn.setAttribute("contenteditable", "false");
          btn.style.marginLeft = "8px";
          btn.style.verticalAlign = "middle";
          lastText.parentNode.insertBefore(btn, lastText.nextSibling);
        }}
      }});
    }});
  }};

  const initRefFold = () => {{
    const COLLAPSE_TRIGGER_PX = 185;
    document.querySelectorAll(".wr-ref-row").forEach((row) => {{
      if (row.dataset.bjRefFoldBound) return;
      row.dataset.bjRefFoldBound = "1";
      const textBox = row.querySelector(".wr-ref-text");
      if (!textBox) return;

      // 计算不含图片的纯文本量（排除语音按钮）
      let rawText = "";
      let cjkCount = 0;
      const walker = document.createTreeWalker(textBox, NodeFilter.SHOW_TEXT);
      let tnode;
      while ((tnode = walker.nextNode())) {{
        if (tnode.parentElement && tnode.parentElement.closest("script, style, noscript, template, svg, .audio-button")) continue;
        const v = tnode.nodeValue || "";
        rawText += v;
      }}
      const compact = rawText.replace(/\\s+/g, "");
      if (!compact) return;
      const cjkMatches = compact.match(/[\\u4e00-\\u9fff]/g);
      cjkCount = cjkMatches ? cjkMatches.length : 0;
      const asciiLen = Math.max(0, compact.length - cjkCount);
      const weightedLen = cjkCount + asciiLen * 0.55;

      // 含图片且文字本身较短时保持展开（缩略图已限高 200px，无需多点一次）
      const imgs = Array.from(textBox.querySelectorAll("img"));
      if (imgs.length > 0 && weightedLen < 120) return;

      // 同步测量纯文字渲染高度（临时隐藏图片，同一帧内恢复，无闪烁）
      const prevDisplays = imgs.map((im) => im.style.display);
      imgs.forEach((im) => {{ im.style.display = "none"; }});
      const textHeight = textBox.scrollHeight;
      imgs.forEach((im, i) => {{ im.style.display = prevDisplays[i]; }});
      if (textHeight <= COLLAPSE_TRIGGER_PX) return;

      const labelText = cjkCount >= compact.length * 0.25
        ? ("Expand (" + compact.length + " chars)")
        : ("Expand (" + (rawText.trim().split(/\\s+/).filter(Boolean).length) + " words)");

      const bar = document.createElement("div");
      bar.className = "bj-ref-bar";
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "bj-ref-toggle";
      toggleBtn.setAttribute("aria-expanded", "false");
      toggleBtn.textContent = labelText;
      bar.appendChild(toggleBtn);
      row.appendChild(bar);

      // 若包含例句语音且折叠后会藏在视口下方，折叠态将语音按钮移入底栏，展开态归回句末
      const audioBtn = row.querySelector(".audio-button");
      let audioAnchor = null;
      let audioPrevMargin = "";
      let shouldDockAudio = false;

      if (audioBtn) {{
        const boxRect = textBox.getBoundingClientRect();
        const btnRect = audioBtn.getBoundingClientRect();
        if (btnRect.height === 0 || btnRect.bottom > boxRect.top + 116) {{
          shouldDockAudio = true;
          audioAnchor = document.createComment("bj-audio-anchor");
          audioPrevMargin = audioBtn.style.marginLeft;
          if (audioBtn.parentNode) {{
            audioBtn.parentNode.insertBefore(audioAnchor, audioBtn);
          }}
        }}
      }}

      const syncAudio = (collapsed) => {{
        if (!shouldDockAudio || !audioBtn || !audioAnchor) return;
        if (collapsed) {{
          audioBtn.style.marginLeft = "0";
          bar.appendChild(audioBtn);
        }} else if (audioAnchor.parentNode) {{
          audioBtn.style.marginLeft = audioPrevMargin || "8px";
          audioAnchor.parentNode.insertBefore(audioBtn, audioAnchor.nextSibling);
        }}
      }};

      const setCollapsed = (collapsed) => {{
        row.classList.toggle("is-ref-collapsed", collapsed);
        toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
        toggleBtn.textContent = collapsed ? labelText : "Collapse";
        syncAudio(collapsed);
      }};

      setCollapsed(true);

      toggleBtn.addEventListener("click", (ev) => {{
        ev.preventDefault();
        ev.stopPropagation();
        setCollapsed(!row.classList.contains("is-ref-collapsed"));
      }});

      textBox.addEventListener("click", (ev) => {{
        if (!row.classList.contains("is-ref-collapsed")) return;
        const t = ev.target;
        if (t && t.closest && t.closest("a, button, .audio-button, img")) return;
        ev.preventDefault();
        ev.stopPropagation();
        setCollapsed(false);
      }});
    }});
  }};

  const startAll = () => {{
    boot();
    initTagDew();
    placeInlineAudio();
    initRefFold();
  }};

  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", () => requestAnimationFrame(startAll), {{ once: true }});
  }} else {{
    requestAnimationFrame(startAll);
  }}
}})();
</script>
{SCRIPT_END}"""

BIEJI_QFMT = (
    '<div class="wr-card">\n'
    '{{#Tags}}<div class="mytag">{{clickable:Tags}}</div>{{/Tags}}\n'
    '<div class="wr-main linkRender">{{edit:A}}</div>\n'
    + FRONT_HORIZON_HTML
    + "\n"
    + TIMER_SCRIPT
    + "\n</div>"
)

BIEJI_AFMT = (
    '<div class="bj-is-back">\n'
    '{{FrontSide}}\n'
    '{{#B}}' + BACK_DIVIDER_HTML + '{{/B}}'
    '{{^B}}{{#C}}' + BACK_DIVIDER_HTML + '{{/C}}{{/B}}\n'
    '{{#B}}<div class="wr-answer-row"><div class="wr-answer linkRender">{{edit:B}}</div>{{#Audio}}<div class="audio-button">{{Audio}}</div>{{/Audio}}</div>{{/B}}\n'
    '{{^B}}{{#Audio}}<div class="audio-button">{{Audio}}</div>{{/Audio}}{{/B}}\n'
    '{{#C}}<div class="wr-ref myref wr-ref-row"><div class="wr-ref-text">{{edit:C}}</div>{{#AudioSub}}<div class="audio-button">{{AudioSub}}</div>{{/AudioSub}}</div>{{/C}}\n'
    '{{^C}}{{#AudioSub}}<div class="wr-audio-sub">{{AudioSub}}</div>{{/AudioSub}}{{/C}}\n'
    '{{#Related}}<details class="bj-fold"><summary>Related</summary><div class="bj-fold-body">{{edit:Related}}</div></details>{{/Related}}\n'
    '{{#Mnemonic}}<details class="bj-fold"><summary>Mnemonic</summary><div class="bj-fold-body">{{edit:Mnemonic}}</div></details>{{/Mnemonic}}\n'
    '{{#Sentence}}<details class="bj-fold"><summary>Sentence</summary><div class="bj-fold-body">{{edit:Sentence}}</div></details>{{/Sentence}}\n'
    '</div>'
)

BIEJI_REV_QFMT = (
    '{{#Reverse}}<div class="wr-card">\n'
    '{{#Tags}}<div class="mytag">{{clickable:Tags}}</div>{{/Tags}}\n'
    '<div class="wr-main linkRender">{{#B}}{{edit:B}}{{/B}}{{^B}}{{edit:A}}{{/B}}</div>\n'
    + FRONT_HORIZON_HTML
    + "\n"
    + TIMER_SCRIPT
    + "\n</div>{{/Reverse}}"
)

BIEJI_REV_AFMT = (
    '<div class="bj-is-back">\n'
    '{{FrontSide}}\n'
    + BACK_DIVIDER_HTML
    + '\n<div class="wr-answer-row"><div class="wr-answer linkRender">{{edit:A}}</div>{{#Audio}}<div class="audio-button">{{Audio}}</div>{{/Audio}}</div>\n'
    '</div>'
)

STYLE_CSS = STYLE_START + """
/* ===== Global typography: warm paper + legal system serif/humanist stack ===== */
.card {
  font-family: "Songti SC", "STSong", "Noto Serif CJK SC", "Hiragino Mincho ProN", Georgia, "PingFang SC", sans-serif;
  font-size: 18px; line-height: 1.85; letter-spacing: 0.015em; word-spacing: 0;
  color: #2c2823; background: #f6f2ea; text-align: left;
  box-sizing: border-box; width: 100%; max-width: none;
  margin: 0; padding: 26px 36px 44px;
}
.wr-card, .bj-is-back {
  width: 100%;
  font-family: inherit;
}
.nightMode.card, .nightMode .card { color: #e5dfd3; background: #1c1d1b; }
.turtle-hr-container { display: none !important; }

/* ===== 顶部标签：前两级清晰（学科/书名），第 3 级起溶入背景 + 鼠标水珠聚光显形 ===== */
.mytag, .biaoqian {
  --bj-tag-clear: 190px;
  --bj-tag-fade: 254px;
  --bj-tag-end: 300px;
  display: block; width: 100%; box-sizing: border-box;
  font-family: inherit; font-size: 0.90em; font-weight: 400; font-style: normal;
  letter-spacing: 0.02em; line-height: 1.5;
  color: #546b5c; margin: 0 0 22px; padding: 0 0 10px;
  border-bottom: 1px solid rgba(59, 122, 87, 0.13);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  cursor: default;
  -webkit-mask-image: linear-gradient(
    to right,
    rgba(0,0,0,0.92) 0px,
    rgba(0,0,0,0.92) var(--bj-tag-clear),
    rgba(0,0,0,0.14) var(--bj-tag-fade),
    transparent var(--bj-tag-end)
  );
  mask-image: linear-gradient(
    to right,
    rgba(0,0,0,0.92) 0px,
    rgba(0,0,0,0.92) var(--bj-tag-clear),
    rgba(0,0,0,0.14) var(--bj-tag-fade),
    transparent var(--bj-tag-end)
  );
  transition: color 0.25s ease;
}
.mytag.is-peeking, .biaoqian.is-peeking {
  color: #365f47;
  -webkit-mask-image: radial-gradient(
    185px 56px at var(--mx, 25%) var(--my, 50%),
    rgba(0,0,0,1) 0%,
    rgba(0,0,0,0.88) 44%,
    rgba(0,0,0,0.22) 76%,
    rgba(0,0,0,0.05) 100%
  );
  mask-image: radial-gradient(
    185px 56px at var(--mx, 25%) var(--my, 50%),
    rgba(0,0,0,1) 0%,
    rgba(0,0,0,0.88) 44%,
    rgba(0,0,0,0.22) 76%,
    rgba(0,0,0,0.05) 100%
  );
}
.mytag:hover:not(.is-peeking), .biaoqian:hover:not(.is-peeking) {
  -webkit-mask-image: none; mask-image: none;
}
.mytag a, .biaoqian a, .tagLink, .mytag kbd, .biaoqian kbd {
  font-family: inherit !important; font-size: inherit !important;
  color: inherit; text-decoration: none; font-weight: inherit;
  background: none !important; -webkit-background-clip: border-box !important;
  background-clip: border-box !important; -webkit-text-fill-color: currentColor !important;
}
.mytag a:hover, .biaoqian a:hover, .tagLink:hover { color: #3b7a57; }
.nightMode .mytag, .nightMode .biaoqian { color: #8cb99f; border-bottom-color: rgba(116, 184, 145, 0.14); }

/* ===== 正文层级（同一字体家族，靠字号与留白区分主次） ===== */
.wr-main { font-size: 1.06em; color: #26231e; }
.nightMode .wr-main { color: #ebe6dc; }
.wr-answer { font-size: 1.02em; color: #2c2823; }
.nightMode .wr-answer { color: #e5dfd3; }
wr-highlights {
  display: block; font-style: normal; color: #3b362f;
  padding: 4px 0 4px 18px; border-left: 2.5px solid rgba(59, 122, 87, 0.55);
}
.wr-ref wr-highlights, .myref wr-highlights {
  padding: 0; border-left: none; color: inherit;
}
.nightMode wr-highlights { color: #dbd5c8; border-left-color: rgba(116, 184, 145, 0.55); }

/* ===== 流光刻尺 · 专注计时分割线（单一主色，克制沉静） ===== */
.bj-is-back .bj-horizon-front { display: none !important; }
.bj-horizon {
  --bj-accent: #3b7a57;
  --bj-line: rgba(59, 122, 87, 0.22);
  --bj-prog: 0%;
  display: flex; align-items: center; gap: 14px;
  margin: 26px 0 24px; user-select: none;
}
.bj-horizon-front { margin: 28px 0 4px; opacity: 0.85; }
.nightMode .bj-horizon {
  --bj-accent: #74b891;
  --bj-line: rgba(116, 184, 145, 0.20);
}
.bj-horizon.is-alert { --bj-accent: #b07a35; }
.nightMode .bj-horizon.is-alert { --bj-accent: #dfb06d; }
.bj-horizon.is-fast, .bj-horizon.is-long { --bj-accent: #a6624b; }
.nightMode .bj-horizon.is-fast, .nightMode .bj-horizon.is-long { --bj-accent: #d98c74; }
.bj-horizon.is-paused { --bj-accent: #85827a; opacity: 0.78; }
@keyframes bjDialPulse {
  0% { box-shadow: 0 0 0 0 rgba(176, 122, 53, 0.32); }
  70% { box-shadow: 0 0 0 7px rgba(176, 122, 53, 0); }
  100% { box-shadow: 0 0 0 0 rgba(176, 122, 53, 0); }
}
.bj-horizon.is-alert-pulse .bj-dial {
  animation: bjDialPulse 1.1s ease-out 1;
}

.bj-line {
  position: relative; flex: 1; height: 1px; overflow: hidden;
  background: linear-gradient(90deg, transparent, var(--bj-line));
}
.bj-line-r { background: linear-gradient(90deg, var(--bj-line), transparent); }
.bj-line-l::after, .bj-line-r::after {
  content: ""; position: absolute; top: 0; bottom: 0; width: var(--bj-prog);
  background: var(--bj-accent); opacity: 0.55; transition: width 0.25s linear;
}
.bj-line-l::after { right: 0; }
.bj-line-r::after { left: 0; }

.bj-dial {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 12px 4px 9px; border-radius: 999px; cursor: pointer;
  border: 1px solid rgba(59, 122, 87, 0.22);
  background: rgba(252, 250, 245, 0.85);
  box-shadow: 0 1px 4px rgba(40, 70, 52, 0.06);
  font-family: inherit; font-size: 13px; line-height: 1.2; color: #5b635a;
  transition: border-color 0.25s ease, transform 0.15s ease;
}
.bj-dial:hover { border-color: var(--bj-accent); transform: translateY(-0.5px); }
.nightMode .bj-dial {
  border-color: rgba(116, 184, 145, 0.22);
  background: rgba(34, 37, 34, 0.88);
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.35);
  color: #b8c2b7;
}
.bj-ring { width: 15px; height: 15px; transform: rotate(-90deg); flex-shrink: 0; }
.bj-ring-bg { fill: none; stroke: var(--bj-line); stroke-width: 1.8; }
.bj-ring-fg {
  fill: none; stroke: var(--bj-accent); stroke-width: 1.8;
  stroke-linecap: round; stroke-dasharray: 40.84; stroke-dashoffset: 40.84;
  transition: stroke-dashoffset 0.25s linear, stroke 0.25s ease;
}
.bj-phase { color: var(--bj-accent); font-weight: 500; letter-spacing: 0.03em; }
.bj-think { color: #78736a; font-variant-numeric: tabular-nums; }
.nightMode .bj-think { color: #a5a096; }
.bj-sep-dot { opacity: 0.45; }
.bj-time { font-variant-numeric: tabular-nums; font-weight: 500; letter-spacing: 0.02em; }

hr {
  border: 0; height: 1px; margin: 24px 0;
  background: linear-gradient(90deg, rgba(59, 122, 87, 0), rgba(59, 122, 87, 0.32), rgba(59, 122, 87, 0));
}
.nightMode hr {
  background: linear-gradient(90deg, rgba(116, 184, 145, 0), rgba(116, 184, 145, 0.25), rgba(116, 184, 145, 0));
}

/* ===== 答案行与鼠尾草绿音频按钮 ===== */
.wr-answer-row { display: block; }
.wr-answer-row .wr-answer { display: block; }
.audio-button { display: inline-flex; align-items: center; flex-shrink: 0; }
.wr-audio-sub { margin-top: 10px; display: flex; align-items: center; gap: 8px; }
a.replay-button, .replay-button {
  display: inline-flex !important; align-items: center; justify-content: center;
  width: 28px; height: 28px; border-radius: 999px;
  background: rgba(59, 122, 87, 0.10);
  border: 1px solid rgba(59, 122, 87, 0.24);
  color: #3b7a57; text-decoration: none;
  transition: background 0.2s ease, border-color 0.2s ease, transform 0.15s ease;
  content: normal !important; vertical-align: middle;
}
a.replay-button:hover, .replay-button:hover {
  background: rgba(59, 122, 87, 0.20); border-color: #3b7a57; transform: scale(1.06);
}
.replay-button svg { width: 13px; height: 13px; display: block; }
.replay-button svg circle, .replay-button svg rect { fill: transparent !important; stroke: none !important; }
.replay-button svg path, .replay-button svg polygon { fill: #3b7a57 !important; }
.nightMode a.replay-button, .nightMode .replay-button {
  background: rgba(116, 184, 145, 0.12); border-color: rgba(116, 184, 145, 0.26); color: #74b891;
}
.nightMode .replay-button svg path, .nightMode .replay-button svg polygon { fill: #74b891 !important; }

/* ===== 引用 / 出处（通透无厚重色块，与问答同字体同字重，字号克制小一档拉开层级） ===== */
.wr-ref, .myref {
  font-family: inherit; font-style: normal; font-weight: 400;
  font-size: 0.88em; line-height: 1.82; color: #5c574f; margin-top: 22px;
}
.wr-ref {
  padding: 12px 16px; border-radius: 10px;
  border-left: 2.5px solid rgba(59, 122, 87, 0.28);
  background: rgba(59, 122, 87, 0.035);
}
.nightMode .wr-ref { background: rgba(116, 184, 145, 0.05); border-left-color: rgba(116, 184, 145, 0.30); }
.nightMode .wr-ref, .nightMode .myref { color: #a7a196; }
.wr-ref-row { display: block; }
.wr-ref-text { display: block; }
.wr-ref-row.is-ref-collapsed .wr-ref-text {
  max-height: 126px; overflow: hidden; cursor: pointer;
  -webkit-mask-image: linear-gradient(to bottom, #000 0%, #000 56%, transparent 100%);
  mask-image: linear-gradient(to bottom, #000 0%, #000 56%, transparent 100%);
}
.bj-ref-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  margin-top: 6px; padding-top: 4px;
}
.wr-ref-row:not(.is-ref-collapsed) .bj-ref-bar {
  margin-top: 10px; border-top: 1px dashed rgba(59, 122, 87, 0.14); padding-top: 8px;
}
.nightMode .wr-ref-row:not(.is-ref-collapsed) .bj-ref-bar {
  border-top-color: rgba(116, 184, 145, 0.16);
}
.bj-ref-toggle {
  appearance: none; -webkit-appearance: none;
  border: 1px solid rgba(59, 122, 87, 0.20);
  background: rgba(59, 122, 87, 0.08);
  color: #486b56; font-family: inherit; font-size: 0.80em; line-height: 1.3;
  letter-spacing: 0.02em; padding: 3px 12px; border-radius: 999px;
  cursor: pointer; transition: background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
}
.bj-ref-toggle:hover {
  background: rgba(59, 122, 87, 0.16); border-color: rgba(59, 122, 87, 0.36); color: #2c5c40;
}
.nightMode .bj-ref-toggle {
  color: #9ec0ac; background: rgba(116, 184, 145, 0.10); border-color: rgba(116, 184, 145, 0.22);
}
.nightMode .bj-ref-toggle:hover {
  color: #c4e3d0; background: rgba(116, 184, 145, 0.20); border-color: rgba(116, 184, 145, 0.40);
}
.wr-ref a, .myref a { color: inherit; text-decoration: underline; text-decoration-color: rgba(103, 98, 89, 0.40); }
a.wrlinks { color: #3b7a57; text-decoration: none; border-bottom: 1px solid rgba(59, 122, 87, 0.35); padding: 0 2px; border-radius: 3px; }
a.wrlinks:hover { background: rgba(59, 122, 87, 0.12); }
.nightMode a.wrlinks { color: #74b891; border-bottom-color: rgba(116, 184, 145, 0.35); }
yin, rel { font-family: inherit; }

/* ===== 折叠胶囊（统一字体与克制配色） ===== */
details, .bj-fold { margin: 12px 0; }
summary, a.hint {
  display: inline-block; cursor: pointer; list-style: none; outline: none; text-decoration: none;
  font-family: inherit; font-size: 0.78em; letter-spacing: 0.04em;
  color: #54665b; padding: 3px 12px; border-radius: 999px;
  background: rgba(59, 122, 87, 0.09); border: 1px solid rgba(59, 122, 87, 0.16);
}
summary::-webkit-details-marker { display: none; }
details[open] > summary, a.hint:hover { background: rgba(59, 122, 87, 0.18); color: #2c5c40; }
.nightMode summary, .nightMode a.hint {
  color: #9ec0ac; background: rgba(116, 184, 145, 0.10); border-color: rgba(116, 184, 145, 0.18);
}
.nightMode details[open] > summary, .nightMode a.hint:hover { color: #c4e3d0; background: rgba(116, 184, 145, 0.20); }
.bj-fold-body {
  margin-top: 8px; padding: 10px 14px; border-radius: 10px;
  background: rgba(59, 122, 87, 0.035); font-size: 0.84em; line-height: 1.7;
}
.nightMode .bj-fold-body { background: rgba(255, 255, 255, 0.04); }

/* ===== 图片：靠左对齐、精致缩略图、悬浮平滑放大 ===== */
img {
  border-radius: 10px; box-shadow: 0 2px 12px rgba(40, 50, 42, 0.10);
  border: 1px solid rgba(59, 122, 87, 0.12);
  max-width: 100%; height: auto;
}
img.document_image,
.wr-main img, .wr-answer img, .wr-ref img, .bj-fold-body img {
  display: block; margin: 12px 0;
  max-width: 52%; max-height: 200px; width: auto; height: auto; object-fit: contain;
  cursor: zoom-in; transform-origin: left top;
  transition: max-width 0.25s ease, max-height 0.25s ease, box-shadow 0.25s ease;
}
img.document_image:hover,
.wr-main img:hover, .wr-answer img:hover, .wr-ref img:hover, .bj-fold-body img:hover {
  max-width: 88%; max-height: 56vh;
  box-shadow: 0 6px 22px rgba(35, 50, 40, 0.16);
}
.nightMode img { box-shadow: 0 2px 14px rgba(0, 0, 0, 0.45); border-color: rgba(255, 255, 255, 0.10); }
.nightMode img.document_image:hover,
.nightMode .wr-main img:hover, .nightMode .wr-answer img:hover, .nightMode .wr-ref img:hover, .nightMode .bj-fold-body img:hover {
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.65);
}

/* ===== 手机窄屏 ===== */
@media (max-width: 480px) {
  .card { font-size: 17.5px; padding: 20px 18px 32px; }
  .bj-dial { font-size: 12px; padding: 3px 10px 3px 8px; }
  img.document_image, .wr-main img, .wr-answer img, .wr-ref img, .bj-fold-body img {
    max-width: 82%; max-height: 200px;
  }
}
""" + STYLE_END


def _clean_legacy_css_comments(css: str) -> str:
    return (css or "").strip()


def _merged_css(css: str) -> str:
    pattern = re.compile(re.escape(STYLE_START) + r".*?" + re.escape(STYLE_END), re.S)
    css = pattern.sub("", css or "")
    css = _clean_legacy_css_comments(css).strip()
    return (css + "\n\n" if css else "") + STYLE_CSS + "\n"


def _strip_marked(text: str, start: str, end: str) -> str:
    return re.sub(re.escape(start) + r".*?" + re.escape(end), "", text or "", flags=re.S).strip()


def _patch_general_qfmt(qfmt: str) -> str:
    clean = _strip_marked(_strip_marked(qfmt, DIVIDER_START, DIVIDER_END), SCRIPT_START, SCRIPT_END)
    return clean + "\n\n" + FRONT_HORIZON_HTML + "\n" + TIMER_SCRIPT


def _patch_general_afmt(afmt: str) -> str:
    clean = _strip_marked(afmt, SCRIPT_START, SCRIPT_END)
    div_pat = re.compile(re.escape(DIVIDER_START) + r".*?" + re.escape(DIVIDER_END), re.S)
    if div_pat.search(clean):
        clean = div_pat.sub(BACK_DIVIDER_HTML, clean, count=1)
    else:
        clean = re.sub(r"<hr\s*/?>", BACK_DIVIDER_HTML, clean, count=1, flags=re.I)
    return clean + "\n\n" + TIMER_SCRIPT


def apply_styles(col: Any) -> List[str]:
    """Refresh the opt-in Study Atelier note type if present; never alters other note types."""
    changed: List[str] = []
    model, _created = _ensure_study_atelier_model(col) if col.models.by_name(NOTE_TYPE_NAME) else (None, False)
    if model:
        changed.append(NOTE_TYPE_NAME)
    return changed


TEMPLATE_FIELDS = (
    "A",
    "B",
    "C",
    "Related",
    "Mnemonic",
    "Audio",
    "AudioSub",
    "Sentence",
    "Extra",
    "Reverse",
)

SAMPLE_TAG = "A1Book::Thinking_Clearly::Ch01_Demo::Hidden_Spoiler_Tag"
SAMPLE_FIELDS = {
    "A": "Q: Why does a card template with a calm focus rhythm improve recall?",
    "B": "A: Clear visual hierarchy keeps your eyes on the prompt, while a quiet timer nudges you to split oversized cards instead of re-reading them passively.",
    "C": (
        "Ref: Active recall works best when each card tests a single crisp idea and stays easy to judge "
        "in a few seconds. Supporting quotes and book excerpts are valuable for context, yet showing an "
        "entire wall of text right beneath a short answer makes review sessions feel heavy and tempts "
        "your eye to skim instead of reflect. With Study Atelier's misty fold, short citations stay fully "
        "visible while longer passages tuck gracefully behind a soft fade until you click to expand. "
        "Notice the top tag bar too: the first two levels (book/topic) stay legible so you know the domain, "
        "while deeper spoiler chapters melt into the warm paper until you glide your pointer over them. "
        "Press P or click the Flow Ruler pill in the center divider at any time to pause or cancel an "
        "active countdown, and double-click the pill to reset. You can customize deck-specific alert and "
        "auto-flag rules under Deck Gear → Options → Flow Ruler · Focus Pace. When you want inline audio, "
        "place your sound tags in Audio or AudioSub and the play button snaps right beside your sentence "
        "rather than floating awkwardly on a new line. Images placed in any field stay compact and left-"
        "aligned, zooming smoothly inside the viewport only when you hover over them."
    ),
    "Related": "Glide your cursor across the top tag to reveal hidden deeper levels (Ch01_Demo::Hidden_Spoiler_Tag).",
    "Mnemonic": "One calm prompt → recall first → verify concisely → expand context only when needed.",
    "Sentence": "Tip: Open Tools → Note Types → Study Atelier → Styling to add your own local @font-face if desired.",
    "Extra": "",
    "Audio": "",
    "AudioSub": "",
    "Reverse": "",
}


def _ensure_study_atelier_model(col: Any) -> tuple[Any, bool]:
    existing = col.models.by_name(NOTE_TYPE_NAME)
    if existing:
        # Refresh Study Atelier template CSS/HTML only when user explicitly triggers import
        changed = False
        if len(existing["tmpls"]) >= 1:
            t0 = existing["tmpls"][0]
            if (t0["qfmt"], t0["afmt"]) != (BIEJI_QFMT, BIEJI_AFMT):
                t0["qfmt"], t0["afmt"] = BIEJI_QFMT, BIEJI_AFMT
                changed = True
        if len(existing["tmpls"]) >= 2:
            t1 = existing["tmpls"][1]
            if (t1["qfmt"], t1["afmt"]) != (BIEJI_REV_QFMT, BIEJI_REV_AFMT):
                t1["qfmt"], t1["afmt"] = BIEJI_REV_QFMT, BIEJI_REV_AFMT
                changed = True
        new_css = _merged_css(existing.get("css", ""))
        if existing.get("css") != new_css:
            existing["css"] = new_css
            changed = True
        if changed:
            col.models.update_dict(existing)
        return existing, False

    model = col.models.new(NOTE_TYPE_NAME)
    for fname in TEMPLATE_FIELDS:
        col.models.add_field(model, col.models.new_field(fname))

    t_std = col.models.new_template("Standard")
    t_std["qfmt"] = BIEJI_QFMT
    t_std["afmt"] = BIEJI_AFMT
    col.models.add_template(model, t_std)

    t_rev = col.models.new_template("Reverse")
    t_rev["qfmt"] = BIEJI_REV_QFMT
    t_rev["afmt"] = BIEJI_REV_AFMT
    col.models.add_template(model, t_rev)

    model["css"] = "/* Study Atelier Template (Warm Paper · Sage Green · Flow Ruler) */\n\n" + STYLE_CSS + "\n"
    col.models.add(model)
    return col.models.by_name(NOTE_TYPE_NAME), True


def import_sample_template(col: Any) -> dict:
    """Create/refresh the Study Atelier template and ensure 1 sample card exists.

    Idempotent: never creates duplicate sample cards and never touches other note types.
    """
    model, created_model = _ensure_study_atelier_model(col)
    if not model:
        raise RuntimeError(f"Failed to create note type {NOTE_TYPE_NAME!r}")

    existing_nids = col.find_notes(f'note:"{NOTE_TYPE_NAME}"')
    created_card = False
    if not existing_nids:
        did = col.decks.id(DEMO_DECK_NAME)
        note = col.new_note(model)
        field_names = [f["name"] for f in model["flds"]]
        for k, v in SAMPLE_FIELDS.items():
            if k in field_names:
                note.fields[field_names.index(k)] = v
        note.add_tag(SAMPLE_TAG)
        col.add_note(note, did)
        created_card = True

    return {
        "note_type": NOTE_TYPE_NAME,
        "deck": DEMO_DECK_NAME,
        "created_model": created_model,
        "created_card": created_card,
    }
