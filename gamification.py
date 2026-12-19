# -*- coding: utf-8 -*-

import json
from html import escape
import random
import os
import time
from datetime import date, datetime, timedelta
import traceback
from typing import Union, List, Dict, Optional, Any, Tuple
from .achievements import BADGES, ReviewHistory, update_achievements

from aqt import mw
from aqt.utils import showInfo, tooltip, askUser, QMessageBox

try:
    from . import constants
    ADDON_FOLDER_NAME = constants.addon_package_name
except (ImportError, AttributeError):
    ADDON_FOLDER_NAME = "SynapsePro1"

try:
    from .locales import _, get_effective_language
except ImportError:
    def _(text):  # type: ignore
        return text
    def get_effective_language() -> str:  # type: ignore
        return "en"

# --- Night Mode Detection ---
is_night_mode = False
try:
    if mw and mw.pm.night_mode():
        is_night_mode = True
except Exception:
    pass

try:
    from .theme import palette as _palette, FONT_FAMILY as _FONT_FAMILY
except ImportError:
    def _palette(night): return {"blue": "#0071D3", "blue_bright": "#098BFF" if night else "#007AFF", "text": "#1D1D1F", "text_muted": "#86868B", "grey_light": "#e9ecef"}  # type: ignore
    _FONT_FAMILY = "sans-serif"

ADDON_NAME = "GamificationPlusDailyWidgets_" + ADDON_FOLDER_NAME
CONFIG_KEY = f"addon_{ADDON_NAME}_data"
CMD_RESET_DATA = f"gamification_reset_data_{ADDON_FOLDER_NAME}"
CMD_CLAIM_CHALLENGE = f"gamification_claim_challenge_{ADDON_FOLDER_NAME}"
CMD_LP_START_PREFIX = f"lp_start"
CMD_LP_PAUSE_PREFIX = f"lp_pause"
IMAGES_SUBFOLDER = "images"

# --- Gamification Balancing ---
XP_PER_MINUTE_STUDIED = 10
XP_FOR_DAILY_CHALLENGE_BASE = 120
XP_FOR_DAILY_CHALLENGE_PER_LEVEL = 5
XP_PER_STREAK_DAY = 20
XP_LEVEL_BASE = 100
XP_LEVEL_FACTOR = 1.065

# --- Rank Structure (.svg) ---
RANKS: List[Dict[str, Any]] = [
    {"level": 0,   "name": "Anki<br>Starter",          "image": "rang1.svg"},
    {"level": 5,   "name": "Card<br>Crawler",       "image": "rang2.svg"},
    {"level": 10,  "name": "Note<br>Nerd",        "image": "rang3.svg"},
    {"level": 15,  "name": "Deck<br>Diver",         "image": "rang4.svg"},
    {"level": 20,  "name": "Review<br>Rookie",      "image": "rang5.svg"},
    {"level": 25,  "name": "Recall<br>Rabbit",     "image": "rang6.svg"},
    {"level": 30,  "name": "Memory<br>Mover",       "image": "rang7.svg"},
    {"level": 35,  "name": "Recall<br>Ranger",      "image": "rang8.svg"},
    {"level": 40,  "name": "Synapse<br>Scout",      "image": "rang9.svg"},
    {"level": 45,  "name": "Fact<br>Ferret",        "image": "rang10.svg"},
    {"level": 50,  "name": "Focus<br>Falcon",       "image": "rang11.svg"},
    {"level": 55,  "name": "Recall<br>Raider",      "image": "rang12.svg"},
    {"level": 60,  "name": "Cognition<br>Crafter", "image": "rang13.svg"},
    {"level": 65,  "name": "Focus<br>Forager",     "image": "rang14.svg"},
    {"level": 70,  "name": "Knowledge<br>Knight",  "image": "rang15.svg"},
    {"level": 75,  "name": "Memory<br>Mage",       "image": "rang16.svg"},
    {"level": 80,  "name": "Review<br>Rocket",       "image": "rang17.svg"},
    {"level": 85,  "name": "Study<br>Samurai",     "image": "rang18.svg"},
    {"level": 90,  "name": "Flashcard<br>Fanatic", "image": "rang19.svg"},
    {"level": 95,  "name": "Neuro<br>Ninja",       "image": "rang20.svg"},
    {"level": 100, "name": "Anki<br>Admiral",      "image": "rang21.svg"}
]
DEFAULT_RANK_INFO = RANKS[0]

# --- Daily Challenges ---
# Every challenge is MEASURABLE from Anki's review log, so completion can be
# verified automatically. "type" selects the metric, "target" the goal.
# Text templates are translated via locales.py; "{}" receives the target.
CHALLENGE_TEXT_TEMPLATES: Dict[str, str] = {
    "reviews":    "Review {} cards today.",
    "new_cards":  "Learn {} new cards today.",
    "study_time": "Study for {} minutes today.",
    "decks":      "Review cards from {} different decks today.",
}

DAILY_CHALLENGES: List[Dict[str, Any]] = [
    {"type": "reviews",    "target": 30},
    {"type": "reviews",    "target": 50},
    {"type": "reviews",    "target": 75},
    {"type": "reviews",    "target": 100},
    {"type": "reviews",    "target": 150},
    {"type": "reviews",    "target": 200},
    {"type": "new_cards",  "target": 5},
    {"type": "new_cards",  "target": 10},
    {"type": "new_cards",  "target": 15},
    {"type": "new_cards",  "target": 20},
    {"type": "study_time", "target": 10},
    {"type": "study_time", "target": 15},
    {"type": "study_time", "target": 30},
    {"type": "study_time", "target": 45},
    {"type": "study_time", "target": 60},
    {"type": "decks",      "target": 2},
    {"type": "decks",      "target": 3},
]


def _anki_today() -> date:
    """Current scheduler day, respecting the collection rollover hour."""
    try:
        rollover = max(0, min(23, int(mw.col.conf.get("rollover", 4))))
    except Exception:
        rollover = 4
    return (datetime.now() - timedelta(hours=rollover)).date()


def _anki_today_int() -> int:
    return int(_anki_today().strftime("%Y%m%d"))

def _tint_hex(color: str, factor: float = 0.45) -> str:
    """Lighten a #rrggbb colour by mixing it towards white (0=no change, 1=white)."""
    try:
        color = color.strip()
        if not color.startswith("#") or len(color) != 7:
            return color
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        mix = lambda ch: int(round(ch + (255 - ch) * factor))
        return f"#{mix(r):02x}{mix(g):02x}{mix(b):02x}"
    except Exception:
        return color


def calculate_streak_from_revlog(rules=None) -> int:
    """
    Berechnet den aktuellen Streak dynamisch aus der revlog-Tabelle.

    Performance: The revlog is read in bounded one-year windows, newest first.
    As soon as the first missing day ends the streak, older history is never
    touched. Long streaks transparently load another window and remain exact.

    WICHTIG (Bugfix): Die Tageszuordnung nutzt SQLites 'localtime'-Modifier,
    der für jeden Zeitstempel die *damals* gültige Zeitzonenregel (Sommer-/
    Winterzeit) anwendet. Die frühere Variante hat den AKTUELLEN DST-Offset
    auf die gesamte Historie angewendet — dadurch verschob sich die Tages-
    grenze für alle Winterdaten um eine Stunde (effektiv Rollover 3 Uhr statt
    4 Uhr), und Reviews zwischen 3 und 4 Uhr nachts rutschten auf den
    Folgetag. Ergebnis: fälschlich gerissene Streaks, z. B. exakt am
    Jahreswechsel bei einer Lernsession in der Silvesternacht.

    Regeln:
    - Konfigurierbare Mindestzahl echter Reviews (ease > 0), kein Rescheduling
    - Optional alternativ eine Mindestzahl erstellter, noch vorhandener Karten
    - Ankis Rollover-Stunde + historisch korrekte lokale Zeitzone
    - Streak = aufeinanderfolgende Lerntage endend bei heute/gestern
    - Wenn letzter Lerntag vorgestern oder früher → Streak = 0
    """
    if not mw or not mw.col:
        return 0
    try:
        from datetime import date as _date

        rules = rules or {}
        minimum = max(1, min(10000, int(rules.get("reviews", 1))))
        creation_minimum = max(1, min(10000, int(rules.get("cards", 1))))
        rollover = int(mw.col.conf.get("rollover", 4))

        # "Today" as an Anki day (datetime.now() is already correct local time).
        today_anki_date = (datetime.now() - timedelta(hours=rollover)).date()
        chunk_days = 370
        chunk_end = today_anki_date + timedelta(days=1)
        chunk_start = chunk_end - timedelta(days=chunk_days)

        def load_days(start_day, end_day):
            # Bounds use local rollover datetimes, while SQL retains the same
            # historical localtime/DST bucketing as the previous implementation.
            start_dt = datetime.combine(start_day, datetime.min.time()) + timedelta(hours=rollover)
            end_dt = datetime.combine(end_day, datetime.min.time()) + timedelta(hours=rollover)
            rows = mw.col.db.all(
                "SELECT strftime('%Y-%m-%d', id / 1000, "
                "'unixepoch', 'localtime', ?) AS d "
                "FROM revlog WHERE ease > 0 AND id >= ? AND id < ? "
                "GROUP BY d HAVING count(*) >= ?",
                f"-{rollover} hours",
                int(start_dt.timestamp() * 1000),
                int(end_dt.timestamp() * 1000),
                minimum,
            )
            if rules.get("allowCards", False):
                rows += mw.col.db.all(
                    "SELECT strftime('%Y-%m-%d', id / 1000, 'unixepoch', 'localtime', ?) AS d "
                    "FROM cards WHERE id >= ? AND id < ? GROUP BY d HAVING count(*) >= ?",
                    f"-{rollover} hours", int(start_dt.timestamp() * 1000),
                    int(end_dt.timestamp() * 1000), creation_minimum,
                )
            return {_date.fromisoformat(r[0]) for r in rows if r and r[0]}

        study_days = load_days(chunk_start, chunk_end)
        if today_anki_date in study_days:
            check_day = today_anki_date
        elif today_anki_date - timedelta(days=1) in study_days:
            check_day = today_anki_date - timedelta(days=1)
        else:
            return 0

        streak = 0
        while True:
            if check_day < chunk_start:
                chunk_end = chunk_start
                chunk_start = chunk_end - timedelta(days=chunk_days)
                study_days = load_days(chunk_start, chunk_end)
            if check_day not in study_days:
                break
            streak += 1
            check_day -= timedelta(days=1)
        return streak

    except Exception as e:
        print(f"SynapsePro: Fehler bei Streak-Berechnung aus revlog: {e}")
        traceback.print_exc()
        return 0


class GamificationManager:
    """Handles all gamification logic: XP, levels, ranks, streaks, challenges."""

    def __init__(self, addon_path: Optional[str]):
        self.data: Dict = {}
        self._addon_dir_path: Optional[str] = addon_path
        self.load_data()
        self._streak_cache: Optional[int] = None
        self._streak_source_key = None
        self._challenge_progress_cache = None
        self._badge_history = ReviewHistory()
        self._todays_challenge: Optional[Dict] = None
        challenge_id = self.data.get("current_challenge_id")
        if challenge_id is not None:
             try: self._todays_challenge = DAILY_CHALLENGES[int(challenge_id)]
             except (IndexError, ValueError, TypeError): self._todays_challenge = None; self.data["current_challenge_id"] = None

    def _default_data(self) -> Dict:
        yest = int((_anki_today() - timedelta(days=1)).strftime("%Y%m%d"))
        return {"level": 1, "xp": 0, "streak": 0, "last_login_day": 0,
                "last_time_xp_check_day": yest, "current_challenge_id": None,
                "challenge_completed_day": 0, "version": 4}

    # ------------------------------------------------------------------
    # JSON backup helpers (resilient against Anki schema upgrades that
    # can wipe mw.col.conf entries)
    # ------------------------------------------------------------------

    def _get_profile_data_path(self) -> Optional[str]:
        """Returns the path to the profile-specific JSON backup file."""
        try:
            profile_folder = mw.pm.profileFolder()
            data_folder = os.path.join(profile_folder, "SynapsePro_Data")
            os.makedirs(data_folder, exist_ok=True)
            return os.path.join(data_folder, "gamification_data.json")
        except Exception:
            return None

    def _load_from_json_backup(self) -> Optional[Dict]:
        """Try to load gamification data from the JSON backup file."""
        try:
            path = self._get_profile_data_path()
            if path and os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    print(f"{ADDON_NAME}: Loaded gamification data from JSON backup.")
                    return data
        except Exception as e:
            print(f"{ADDON_NAME}: Could not read JSON backup: {e}")
        return None

    def _save_to_json_backup(self):
        """Save gamification data to the JSON backup file (profile folder)."""
        tmp_path = None
        try:
            path = self._get_profile_data_path()
            if path:
                # Write beside the destination and replace atomically. If Anki
                # or the computer stops mid-write, the previous valid backup
                # remains intact instead of becoming a truncated JSON file.
                tmp_path = path + ".tmp"
                with open(tmp_path, 'w', encoding='utf-8') as f:
                    json.dump(self.data, f, indent=2)
                os.replace(tmp_path, path)
        except Exception as e:
            print(f"{ADDON_NAME}: Could not write JSON backup: {e}")
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def load_data(self):
        # Defensive: if no collection is loaded yet, fall back to the JSON
        # backup (or defaults) instead of crashing on mw.col being None.
        if not mw or not mw.col:
            base = self._default_data()
            backup = self._load_from_json_backup()
            if isinstance(backup, dict):
                base.update(backup)
            self.data = base
            return
        conf = mw.col.conf.get(CONFIG_KEY)
        defaults = self._default_data()
        loaded_from_col = False

        if conf and isinstance(conf, dict):
            self.data = conf
            loaded_from_col = True
        else:
            # mw.col.conf had no data — this happens after an Anki update that
            # performs a schema migration or resets collection config.
            # Fall back to the JSON backup stored in the profile folder.
            backup = self._load_from_json_backup()
            if backup and isinstance(backup, dict):
                self.data = backup
                # Restore into col.conf so future saves are consistent.
                try:
                    mw.col.conf[CONFIG_KEY] = self.data
                except Exception:
                    pass
                print(f"{ADDON_NAME}: Restored gamification data from JSON backup after col.conf loss.")
            else:
                self.data = defaults

        # Fill in any missing keys from a newer version of the addon.
        updated = False
        for k, v in defaults.items():
            if k not in self.data:
                self.data[k] = v
                updated = True
        if self.data.get("version", 0) < defaults["version"]:
            self.data["version"] = defaults["version"]
            updated = True

        if updated or not loaded_from_col:
            self.save_data()

    def save_data(self):
        if mw.col:
            try:
                mw.col.conf[CONFIG_KEY] = self.data
            except Exception as e:
                print(f"{ADDON_NAME} ERROR saving gamification data to col.conf: {e}")
                traceback.print_exc()
        # Always write the JSON backup so data survives future collection migrations.
        self._save_to_json_backup()

    def get_xp_for_level(self, level: int) -> Union[int, float]:
        if level < 1: return 0
        try:
            needed = round(XP_LEVEL_BASE * (XP_LEVEL_FACTOR ** (level - 1)))
            return max(1, needed)
        except OverflowError:
            return float('inf')

    def get_rank_info_for_level(self, level_to_check: int) -> Dict[str, Any]:
        selected_rank = DEFAULT_RANK_INFO
        for rank_info in reversed(RANKS):
            if level_to_check >= rank_info["level"]:
                selected_rank = rank_info
                break
        return selected_rank

    def get_current_rank_info(self) -> Dict[str, Any]:
        return self.get_rank_info_for_level(self.data.get("level", 1))

    def get_rank_name(self) -> str:
        return self.get_current_rank_info().get("name", DEFAULT_RANK_INFO["name"])

    def get_all_ranks(self) -> List[Dict[str, Any]]:
        return RANKS

    def get_rank_image_path(self, image_filename: Optional[str]) -> Optional[str]:
        if not image_filename or not hasattr(constants, 'icons_folder'):
            return None
        try:
            return os.path.join(constants.icons_folder, image_filename)
        except Exception:
            return None

    def add_xp(self, amount: int, reason: str = "", *, persist: bool = True) -> bool:
        if amount <= 0: return False
        current_xp = self.data.get("xp", 0)
        current_level = self.data.get("level", 1)
        level_before = current_level
        new_total_xp_at_level = current_xp + amount
        needed_for_current_level = self.get_xp_for_level(current_level)
        levels_gained = 0
        old_rank_info = self.get_rank_info_for_level(level_before)
        while needed_for_current_level != float('inf') and new_total_xp_at_level >= needed_for_current_level:
            new_total_xp_at_level -= needed_for_current_level
            current_level += 1
            levels_gained += 1
            needed_for_current_level = self.get_xp_for_level(current_level)
        if levels_gained > 0:
            self.data["level"] = current_level
            # Dashboard celebrations respect the user's per-event preferences.
        self.data["xp"] = int(round(new_total_xp_at_level))
        if persist:
            self.save_data()
        return True

    def credit_study_xp(self, session_start_ms=None) -> int:
        """Credit only the unpaid total since the legacy finalized-day boundary.

        Aggregate rather than use a last-review cursor: late synced reviews can
        have older IDs. Keep a high-water mark so repeated callbacks, restarts
        and review undo cannot pay the same accumulated time twice. Fractions
        carry between sessions. No per-review writes or extra tables required.
        """
        if not mw.col:
            return 0
        from copy import deepcopy
        old_data = deepcopy(self.data)
        self.data = deepcopy(old_data)
        try:
            ledger = self.data.get("study_xp_ledger")
            if ledger is None:
                try:
                    first_day = datetime.strptime(str(self.data.get(
                        "last_time_xp_check_day", 0)), "%Y%m%d").date()
                except (TypeError, ValueError):
                    first_day = _anki_today() - timedelta(days=1)
                if first_day > _anki_today():
                    raise ValueError("Future study XP boundary")
                start = datetime.combine(first_day, datetime.min.time()) + timedelta(
                    hours=self._get_rollover_hour())
                ledger = {"start_ms": int(start.timestamp() * 1000), "paid": 0}
            start_ms, paid = int(ledger["start_ms"]), int(ledger["paid"])
            if start_ms < 0 or paid < 0:
                raise ValueError("Invalid study XP ledger")
            now_ms = int(time.time() * 1000)
            session_ms = int(session_start_ms) if session_start_ms is not None else now_ms + 1
            try:
                from . import addon_settings as _pkg_settings
                from . import math_academy_xp as _ma_xp
                _ma_cfg = _ma_xp.normalize_ma_config(_pkg_settings)
            except Exception:
                _ma_cfg = {"anti_gaming_enabled": True, "min_think_ms": 1200}
            min_think_q = int(_ma_cfg.get("min_think_ms", 1200)) if _ma_cfg.get("anti_gaming_enabled", True) else 0
            row = mw.col.db.first(
                "SELECT COALESCE(SUM(t), 0), "
                "COALESCE(SUM(CASE WHEN id >= ? THEN t ELSE 0 END), 0) "
                "FROM (SELECT id, CASE WHEN time > 45000 THEN 45000 "
                "WHEN time < ? THEN 0 ELSE time END AS t FROM revlog "
                "WHERE ease > 0 AND id >= ? AND id <= ?)",
                session_ms, min_think_q, start_ms, now_ms)
            total_ms, session_time_ms = row
            earned = int(total_ms) * XP_PER_MINUTE_STUDIED // 60000
            gain = max(0, earned - paid)
            ledger = {"start_ms": start_ms, "paid": max(paid, earned)}
            self.data["study_xp_ledger"] = ledger
            if gain:
                self.add_xp(gain, "Study Time", persist=False)
            if self.data != old_data:
                # XP and its receipt are one config value. A failed write must
                # leave both unchanged, allowing a later callback to retry.
                mw.col.conf[CONFIG_KEY] = deepcopy(self.data)
                self._save_to_json_backup()
            if session_start_ms is not None:
                if getattr(self, "_study_session_start", None) != session_ms:
                    self._study_session_start = session_ms
                    self._study_session_xp = 0
                before_session = (int(total_ms) - int(session_time_ms)) * XP_PER_MINUTE_STUDIED // 60000
                self._study_session_xp += min(gain, max(0, earned - before_session))
            return gain
        except Exception as exc:
            self.data = old_data
            print(f"SynapsePro: Study XP not credited; will retry: {exc}")
            return 0

    def _get_study_time_for_day(self, day_int: int) -> float:
        if not mw.col: return 0
        try:
            target_date = datetime.strptime(str(day_int), "%Y%m%d").date()
        except ValueError:
            return 0
        rollover = self._get_rollover_hour()
        start_dt = (datetime.combine(target_date, datetime.min.time())
                    + timedelta(hours=rollover))
        end_dt = start_dt + timedelta(days=1)
        start_ts_ms = int(start_dt.timestamp() * 1000)
        end_ts_ms = int(end_dt.timestamp() * 1000)
        try:
            total_ms = mw.col.db.scalar(
                "SELECT sum(CASE WHEN time > 45000 THEN 45000 "
                "WHEN time < 0 THEN 0 ELSE time END) FROM revlog "
                "WHERE ease > 0 AND id >= ? AND id < ?",
                start_ts_ms, end_ts_ms) or 0
            return total_ms / 1000.0
        except Exception:
            return 0

    def _get_study_time_for_range(self, start_day, end_day) -> float:
        """Return capped review time for ``[start_day, end_day)``.

        A single aggregate query keeps catch-up cheap even when Anki was not
        opened for several days. Both boundaries use Anki's rollover hour, so
        late-night reviews are assigned exactly like the normal daily query.
        """
        if not mw.col or start_day >= end_day:
            return 0
        rollover = self._get_rollover_hour()
        start_dt = (
            datetime.combine(start_day, datetime.min.time())
            + timedelta(hours=rollover)
        )
        end_dt = (
            datetime.combine(end_day, datetime.min.time())
            + timedelta(hours=rollover)
        )
        try:
            total_ms = mw.col.db.scalar(
                "SELECT sum(CASE WHEN time > 45000 THEN 45000 "
                "WHEN time < 0 THEN 0 ELSE time END) FROM revlog "
                "WHERE ease > 0 AND id >= ? AND id < ?",
                int(start_dt.timestamp() * 1000),
                int(end_dt.timestamp() * 1000),
            ) or 0
            return total_ms / 1000.0
        except Exception as exc:
            print(f"SynapsePro: Could not calculate missed study time: {exc}")
            return 0
            
    def _get_rollover_hour(self) -> int:
        """
        Returns Anki's configured day-rollover hour (default 4).
        Reviews before this hour count as the *previous* calendar day in Anki's
        scheduler. We need to account for this when checking streak boundaries.
        """
        try:
            return int(mw.col.conf.get("rollover", 4))
        except Exception:
            return 4

    def _did_user_study_on_day(self, day_int: int) -> bool:
        """
        Prüft, ob an einem bestimmten Tag Lernaktivität stattfand (mind. 1 Review).

        Uses Anki's rollover hour so that late-night sessions (e.g. studying
        until 2 AM when rollover is 4 AM) are correctly attributed to the
        calendar day the user *experienced* as their study day, rather than
        the next calendar day that the wall clock shows.

        The window checked is:
            [day_int 00:00] → [day_int+1 00:00 + rollover_hours]
        This covers both the normal midnight boundary AND the early-morning
        rollover period of the *next* calendar day.
        """
        if not mw.col or day_int == 0: return False
        try:
            target_date = datetime.strptime(str(day_int), "%Y%m%d").date()
            rollover = self._get_rollover_hour()

            # Use the same non-overlapping rollover window as Anki.
            day_start_ts_ms = int(
                (datetime.combine(target_date, datetime.min.time())
                 + timedelta(hours=rollover)).timestamp() * 1000
            )
            day_end_ts_ms = int(
                (datetime.combine(target_date + timedelta(days=1), datetime.min.time())
                 + timedelta(hours=rollover)).timestamp() * 1000
            )

            count = mw.col.db.scalar(
                "SELECT COUNT(*) FROM revlog WHERE ease > 0 AND id >= ? AND id < ?",
                day_start_ts_ms,
                day_end_ts_ms,
            )
            return count > 0
        except (ValueError, Exception):
            return False

    def check_and_update_streak_and_time_xp(self) -> bool:
        today_int = _anki_today_int()
        last_login_day = self.data.get("last_login_day", 0)
        xp_gain_streak = 0
        streak_reason = ""
        data_changed = False

        if today_int > last_login_day:
            data_changed = True

            # Recalculate streak from revlog (not from stored config counter).
            current_streak = calculate_streak_from_revlog(self.data.get("streak_rules"))
            self._streak_cache = current_streak

            # Keep data["streak"] in sync for compatibility.
            self.data["streak"] = current_streak

            if current_streak > 1:
                xp_gain_streak = current_streak * XP_PER_STREAK_DAY
                streak_reason = f"Daily Streak: Day {current_streak} (+{xp_gain_streak} XP)"
                tooltip(_("Streak: {} days!\n+{} XP Bonus").format(current_streak, xp_gain_streak), period=4000)
            else:
                # No active streak: award base daily login XP.
                xp_gain_streak = XP_PER_STREAK_DAY
                streak_reason = f"Daily Login (+{xp_gain_streak} XP)"
                if current_streak == 0:
                    if hasattr(mw, 'learning_plan_manager') and mw.learning_plan_manager:
                        # Startup already performs one final refresh after the
                        # daily maintenance; avoid a nested duplicate refresh.
                        mw.learning_plan_manager.reset_plan_status(refresh=False)

            self.assign_new_daily_challenge()
            self.data["last_login_day"] = today_int
        
        if xp_gain_streak > 0:
            self.add_xp(xp_gain_streak, streak_reason)
        elif data_changed:
            self.save_data()
        # Reconcile today's reviews too; never finalize an unread time range.
        return self.credit_study_xp() > 0 or data_changed

    def assign_new_daily_challenge(self):
        if not DAILY_CHALLENGES: return
        self._challenge_progress_cache = None
        self.data["challenge_completed_day"] = 0
        challenge_index = random.randrange(len(DAILY_CHALLENGES))
        self.data["current_challenge_id"] = challenge_index
        try:
            self._todays_challenge = DAILY_CHALLENGES[challenge_index]
        except IndexError:
            self._todays_challenge = None
            self.data["current_challenge_id"] = None

    def _get_valid_challenge(self) -> Optional[Dict[str, Any]]:
        """Return today's challenge dict, assigning a fresh one if needed."""
        challenge_id = self.data.get("current_challenge_id")
        if isinstance(challenge_id, int) and 0 <= challenge_id < len(DAILY_CHALLENGES):
            return DAILY_CHALLENGES[challenge_id]
        # Missing / legacy / out-of-range id → assign a new measurable one.
        self.assign_new_daily_challenge()
        self.save_data()
        return self._todays_challenge

    @staticmethod
    def _challenge_text(challenge: Optional[Dict[str, Any]]) -> str:
        if not challenge:
            return _("No challenge available.")
        tpl = CHALLENGE_TEXT_TEMPLATES.get(challenge.get("type", ""), "")
        if not tpl:
            return _("No challenge available.")
        return _(tpl).format(challenge.get("target", 0))

    def get_current_challenge(self) -> tuple[str, int]:
        return self._challenge_text(self._get_valid_challenge()), 0

    def _day_start_ms(self) -> int:
        """Epoch ms of the start of the current Anki day (respects rollover)."""
        try:
            cutoff = None
            sched = getattr(mw.col, "sched", None)
            if sched is not None:
                cutoff = getattr(sched, "day_cutoff", None)   # modern Anki
                if cutoff is None:
                    cutoff = getattr(sched, "dayCutoff", None)  # legacy Anki
            if cutoff:
                return (int(cutoff) - 86400) * 1000
        except Exception:
            pass
        # Fallback: derive the configured rollover boundary locally.
        start = (datetime.combine(_anki_today(), datetime.min.time())
                 + timedelta(hours=self._get_rollover_hour()))
        return int(start.timestamp() * 1000)

    def get_challenge_progress(self) -> tuple[int, int]:
        """Return (current, target) for today's challenge, measured from revlog."""
        challenge = self._get_valid_challenge()
        if not challenge or not mw or not mw.col:
            return 0, 1
        ctype  = challenge.get("type", "")
        target = max(1, int(challenge.get("target", 1)))
        start_ms = self._day_start_ms()
        cache_key = (
            self.data.get("current_challenge_id"), ctype, target, start_ms)
        cached = self._challenge_progress_cache
        now = time.monotonic()
        # render_widgets_html() and get_celebration_events() ask for the same
        # value back-to-back during one dashboard render. Coalesce only that
        # tiny burst; review boundaries explicitly invalidate the cache.
        if cached and cached[0] == cache_key and now - cached[1] <= 0.5:
            return cached[2]
        try:
            if ctype == "reviews":
                current = mw.col.db.scalar(
                    "SELECT COUNT(*) FROM revlog WHERE id >= ? AND ease > 0", start_ms) or 0
            elif ctype == "new_cards":
                # Cards that had a learning-step review today (revlog type 0).
                current = mw.col.db.scalar(
                    "SELECT COUNT(DISTINCT cid) FROM revlog WHERE id >= ? AND type = 0",
                    start_ms) or 0
            elif ctype == "study_time":
                total_ms = mw.col.db.scalar(
                    "SELECT SUM(time) FROM revlog WHERE id >= ?", start_ms) or 0
                current = int(total_ms / 60000)
            elif ctype == "decks":
                current = mw.col.db.scalar(
                    "SELECT COUNT(DISTINCT c.did) FROM revlog r "
                    "JOIN cards c ON r.cid = c.id WHERE r.id >= ?", start_ms) or 0
            else:
                current = 0
        except Exception as e:
            print(f"{ADDON_NAME}: challenge progress query error: {e}")
            current = 0
        result = (min(int(current), target), target)
        self._challenge_progress_cache = (cache_key, now, result)
        return result

    def invalidate_dashboard_cache(self, full=False) -> None:
        """Invalidate values that may have changed during a review session."""
        self._streak_cache = None
        self._challenge_progress_cache = None
        self._badge_history.invalidate(full=full)
        try:
            from . import math_academy_xp as _ma_xp
            _ma_xp.invalidate_ma_cache()
        except Exception:
            pass

    def get_achievements(self):
        """Use existing profile persistence and award each tier only once."""
        if not mw or not mw.col:
            return []
        try:
            today = _anki_today()
            counts = self._badge_history.read(mw.col.db, today, self._get_rollover_hour())
            badges, changed = update_achievements(
                self.data, counts, today,
                self.is_challenge_completed_today() or self.is_challenge_achieved(), _)
            if changed:
                self.save_data()
            return badges
        except Exception as exc:
            print(f"SynapsePro: achievement refresh failed: {exc}")
            return []

    def mark_achievement_seen(self, badge_id: str) -> bool:
        """Mark every currently earned tier of one badge as viewed."""
        valid_ids = {badge[0] for badge in BADGES}
        if badge_id not in valid_ids:
            return False
        state = self.data.setdefault("achievements", {"earned": {}, "challenge_days": []})
        earned = state.setdefault("earned", {}).get(badge_id, {})
        seen = state.setdefault("seen", {})
        current = seen.get(badge_id, [])
        viewed = sorted(key for key in earned if str(key).isdigit()) if isinstance(earned, dict) else []
        if current == viewed:
            return False
        seen[badge_id] = viewed
        self.save_data()
        return True

    def toggle_favorite_achievement(self, badge_id: str) -> bool:
        """Select one earned badge as the profile favorite, or clear it."""
        badges = self.get_achievements()
        badge = next((item for item in badges if item.get("id") == badge_id), None)
        if not badge or badge.get("tier", -1) < 0:
            return False
        state = self.data.setdefault("achievements", {"earned": {}, "challenge_days": []})
        state["favorite"] = None if state.get("favorite") == badge_id else badge_id
        self.save_data()
        return True

    def refresh_streak_cache(self, persist: bool = False) -> int:
        """Recalculate the streak once and optionally persist it for restarts."""
        streak = calculate_streak_from_revlog(self.data.get("streak_rules"))
        self._streak_cache = streak
        if self.data.get("streak") != streak:
            self.data["streak"] = streak
            if persist:
                self.save_data()
        return streak

    def is_challenge_achieved(self) -> bool:
        """True if today's challenge goal has actually been reached."""
        current, target = self.get_challenge_progress()
        return current >= target

    def get_daily_challenge_xp(self) -> int:
        return int(XP_FOR_DAILY_CHALLENGE_BASE + (self.get_level() * XP_FOR_DAILY_CHALLENGE_PER_LEVEL))

    def is_challenge_completed_today(self) -> bool:
        return self.data.get("challenge_completed_day", 0) == _anki_today_int()

    def on_complete_challenge(self):
        if self.is_challenge_completed_today():
            tooltip(_("Challenge already completed today!"))
            return
        # Server-side validation: XP can only be claimed once the goal is met.
        self._challenge_progress_cache = None
        current, target = self.get_challenge_progress()
        if current < target:
            tooltip(_("Challenge not completed yet ({}/{}).").format(current, target))
            return
        xp_reward = self.get_daily_challenge_xp()
        today_int = _anki_today_int()
        self.data["challenge_completed_day"] = today_int
        self.get_achievements()
        self.add_xp(xp_reward, "Daily Challenge")
        tooltip(_("Challenge complete! +{} XP").format(xp_reward), period=3500)
        self._force_refresh("on_complete_challenge")

    # ------------------------------------------------------------------
    # Celebration events (deck-browser popup)
    # ------------------------------------------------------------------
    def get_celebration_events(self) -> Dict[str, Any]:
        """New level-up / rank-up / challenge events since the last check.

        Compares the current state against 'celebrated_*' markers stored in
        the gamification data and advances the markers immediately, so every
        event is reported exactly once. Called by the deck-browser render
        hook; returns {} when nothing new happened.
        """
        self.get_achievements()
        events: Dict[str, Any] = {}
        try:
            level = self.get_level()
            rank_now = self.get_rank_info_for_level(level)
            changed = False

            cel_level = self.data.get("celebrated_level")
            cel_rank_img = self.data.get("celebrated_rank_image")
            if cel_level is None or cel_rank_img is None:
                # First run after install/update: initialise silently so the
                # user's existing level/rank doesn't trigger a popup.
                self.data["celebrated_level"] = level
                self.data["celebrated_rank_image"] = rank_now.get("image")
                self.save_data()
                return {}

            # Level-up (a lowered level, e.g. after a reset, just re-syncs).
            if level > int(cel_level):
                events["level"] = {"old": int(cel_level), "new": level}
                self.data["celebrated_level"] = level
                changed = True
            elif level < int(cel_level):
                self.data["celebrated_level"] = level
                changed = True

            # Rank-up — only celebrate an ascent, never a reset.
            if rank_now.get("image") != cel_rank_img:
                old_rank = next(
                    (r for r in RANKS if r.get("image") == cel_rank_img), None)
                if old_rank is None or rank_now["level"] > old_rank["level"]:
                    events["rank"] = {
                        "old_name":  old_rank.get("name") if old_rank else None,
                        "old_image": old_rank.get("image") if old_rank else None,
                        "new_name":  rank_now.get("name"),
                        "new_image": rank_now.get("image"),
                        "level":     level,
                    }
                self.data["celebrated_rank_image"] = rank_now.get("image")
                changed = True

            # Daily challenge achieved (independent of claiming the XP).
            today = _anki_today_int()
            if (self.is_challenge_achieved()
                    and self.data.get("challenge_celebrated_day") != today):
                text, _unused = self.get_current_challenge()
                events["challenge"] = {"text": text,
                                       "claimed": self.is_challenge_completed_today(),
                                       "xp": self.get_daily_challenge_xp()}
                self.data["challenge_celebrated_day"] = today
                changed = True

            if changed:
                self.save_data()
        except Exception as e:
            print(f"SynapsePro: celebration event check failed: {e}")
            return {}
        return events

    def get_level(self) -> int: return self.data.get("level", 1)
    def set_streak_rules(self, rules) -> bool:
        if not isinstance(rules, dict) or type(rules.get("allowCards")) is not bool:
            return False
        if any(type(rules.get(key)) is not int or not 1 <= rules[key] <= 10000
               for key in ("reviews", "cards")):
            return False
        self.data["streak_rules"] = {key: rules[key] for key in ("reviews", "cards", "allowCards")}
        self.refresh_streak_cache()
        self.save_data()
        return True

    def get_streak(self) -> int:
        # Card creation/deletion and day rollover also change eligibility.
        key = (_anki_today_int(),)
        if self.data.get("streak_rules", {}).get("allowCards") and mw and mw.col:
            key += tuple(mw.col.db.first("SELECT count(*), max(id) FROM cards"))
        if getattr(self, "_streak_source_key", None) != key:
            self._streak_cache = None
            self._streak_source_key = key
        if self._streak_cache is None:
            return self.refresh_streak_cache(persist=False)
        return self._streak_cache

    def get_progress_percentage(self) -> int:
        needed = self.get_xp_for_level(self.get_level())
        if needed == float('inf') or needed <= 0:
            return 100 if needed == float('inf') else 0
        return min(100, int((self.data.get("xp", 0) / needed) * 100))

    def get_remaining_xp(self) -> Union[int, float]:
        needed = self.get_xp_for_level(self.get_level())
        if needed == float('inf'): return 0
        return max(0, int(needed - self.data.get("xp", 0)))

    def _force_refresh(self, reason: str = ""):
        try:
            if mw.state == "deckBrowser":
                mw.deckBrowser.refresh()
            elif mw.state == "review":
                # Never yank the user out of an active review (debug helpers
                # used to switch to the deck browser here). The new state is
                # picked up on the next deck-browser visit anyway.
                pass
            else:
                mw.moveToState("deckBrowser")
        except Exception:
            pass

    # --- Debug Methoden ---
    def debug_add_xp(self, amount: int):
        if self.add_xp(amount, "Debug"): self._force_refresh("debug_add_xp")

    def debug_set_level(self, new_level: int):
        if new_level < 1: return
        self.data["level"] = new_level; self.data["xp"] = 0
        self.save_data(); self._force_refresh("debug_set_level")

    def debug_new_challenge(self):
        self.assign_new_daily_challenge(); self.save_data(); self._force_refresh("debug_new_challenge")
        
    def debug_next_daily_fact(self):
        if hasattr(mw, 'daily_widgets') and hasattr(mw.daily_widgets, '_debug_day_offset'):
            mw.daily_widgets._debug_day_offset += 1
            self._force_refresh("debug_next_daily_fact")
            
    def reset_all_data(self) -> bool:
        if not askUser(_("Reset all {} Gamification data?").format(ADDON_NAME)):
            return False
        self.data = self._default_data()
        self._streak_cache = None
        self._challenge_progress_cache = None
        self._todays_challenge = None
        self._badge_history = ReviewHistory()
        lpm = getattr(mw, 'learning_plan_manager', None)
        lpm_json_path = getattr(lpm, '_config_json_path', None) if lpm else None
        delete_json = False
        if lpm_json_path and os.path.exists(lpm_json_path):
             if QMessageBox.question(mw, _("Delete Study Plan?"), _("Also delete Study Plan config?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
                 delete_json = True
        if hasattr(mw, 'daily_widgets') and hasattr(mw.daily_widgets, '_debug_day_offset'):
            mw.daily_widgets._debug_day_offset = 0
        if lpm:
            lpm.reset_plan_status(refresh=False)
        if delete_json and lpm_json_path:
             try: os.remove(lpm_json_path)
             except OSError: pass
        self.save_data()
        self._force_refresh("reset_all_data")
        showInfo(_("{} data reset.").format(ADDON_NAME))
        return True

    def render_widgets_html(self, settings: Optional[Dict[str, Any]] = None) -> str:
        """Render the unified 860px Scholar Ribbon (Level + XP + Streak + On This Day / Daily Goal)."""
        if settings is None:
            try:
                from . import addon_settings as _pkg_settings
                settings = _pkg_settings
            except Exception:
                settings = {}
        lvl = self.get_level()
        rank = _(self.get_rank_name())
        streak = self.get_streak()
        chall_txt, _unused = self.get_current_challenge()
        chall_cur, chall_target = self.get_challenge_progress()
        chall_claimed = self.is_challenge_completed_today()
        chall_achieved = chall_cur >= chall_target
        chall_progress_pct = max(
            0.0,
            min(100.0, (float(chall_cur) / max(1, chall_target)) * 100.0),
        )
        chall_xp = self.get_daily_challenge_xp()
        prog = self.get_progress_percentage()
        rem_xp = self.get_remaining_xp()
        needed = self.get_xp_for_level(lvl)
        xp_current = self.data.get('xp', 0)

        zh = get_effective_language() == "zh"
        rank_inline = rank.replace("<br/>", "" if zh else " ").replace("<br>", "" if zh else " ").strip()
        label_streak = "连续学习" if zh else "STREAK"
        label_days = "天" if zh else _("Days")
        label_daily_goal = "每日目标" if zh else _("Daily Challenge")
        label_max_reached_tpl = _("Max Level Reached ({} XP Total)")

        WIDGET_CONTAINER_MAX_WIDTH = "940px"
        margin_b = "12px"

        _c_light = _palette(False)
        _c_dark = _palette(True)
        css = f"""
        <style>
            :root {{
                --stat-bg: {_c_light["surface"]}; --stat-border: {_c_light["grey_light"]};
                --text-color: {_c_light["text"]}; --text-color-light: {_c_light["text_muted"]};
                --progress-bg: {_c_light["grey_light"]}; --primary-blue: {_c_light["blue"]};
                --level-accent: {_c_light["blue"]};
                --challenge-ready: {_tint_hex(_c_light["blue"], 0.45)};
                --rank-color: var(--level-accent); --level-icon-text: #ffffff;
                --ribbon-sep: rgba(140, 134, 120, 0.18);
            }}
            body.night_mode {{
                --stat-bg: {_c_dark["surface"]}; --stat-border: {_c_dark["grey_mid"]};
                --text-color: {_c_dark["text"]}; --text-color-light: {_c_dark["text_muted"]};
                --progress-bg: {_c_dark["grey_mid"]}; --primary-blue: {_c_dark["blue_bright"]};
                --level-accent: {_c_dark["blue"]};
                --challenge-ready: {_tint_hex(_c_dark["blue_bright"], 0.35)};
                --ribbon-sep: rgba(255, 255, 255, 0.09);
            }}
            #gamification-widgets-container {{ container-type: inline-size; container-name: synapse-gamification; }}
            .sp-scholar-ribbon {{
                background-color: var(--stat-bg);
                border-radius: 18px;
                border: 1px solid var(--stat-border);
                padding: 13px 18px;
                display: flex;
                align-items: center;
                gap: 0;
                box-sizing: border-box;
                width: 100%;
                text-align: left;
            }}
            body.night_mode .sp-scholar-ribbon {{ border: 1px solid {_c_dark["grey_mid"]}; }}
            .sp-rib-rank {{
                flex: 1.05 1 0;
                min-width: 0;
                display: flex;
                align-items: center;
                gap: 11px;
                padding-right: 14px;
            }}
            .sp-rib-streak {{
                flex: 0 0 auto;
                min-width: 104px;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                padding: 0 18px;
                border-left: 1px solid var(--ribbon-sep);
                border-right: 1px solid var(--ribbon-sep);
                text-align: center;
            }}
            .sp-rib-streak .sp-rib-kicker {{
                font-size: 10.5px;
                font-weight: 580;
                letter-spacing: 0.14em;
                padding-left: 0.14em;
                opacity: 0.82;
                margin-bottom: 3px;
            }}
            .sp-rib-goal {{
                flex: 1.58 1 0;
                min-width: 0;
                display: flex;
                align-items: center;
                gap: 10px;
                padding-left: 14px;
            }}
            .sp-rib-rank-top {{
                display: flex;
                justify-content: space-between;
                align-items: baseline;
                gap: 8px;
                min-width: 0;
            }}
            .sp-rib-rank-name {{
                font-size: 14.5px;
                font-weight: 700;
                color: var(--rank-color);
                white-space: nowrap;
                letter-spacing: -0.01em;
            }}
            .sp-rib-xp-cap {{
                font-size: 12px;
                color: var(--text-color-light);
                white-space: nowrap;
                font-variant-numeric: tabular-nums;
            }}
            .sp-rib-kicker {{
                font-size: 12px;
                font-weight: 650;
                letter-spacing: 0.04em;
                color: var(--text-color-light);
                text-transform: uppercase;
                margin-bottom: 2px;
                white-space: nowrap;
                flex-shrink: 0;
            }}
            .sp-rib-streak p {{
                margin: 0 !important;
                font-size: 21px !important;
                font-weight: 660 !important;
                line-height: 1.15 !important;
                letter-spacing: -0.01em;
                display: inline-flex;
                align-items: baseline;
                justify-content: center;
                gap: 3px;
                white-space: nowrap;
                font-variant-numeric: tabular-nums;
                color: var(--primary-blue);
            }}
            .sp-rib-streak p .sp-rib-unit {{
                font-size: 12px;
                font-weight: 560;
                opacity: 0.76;
                margin-left: 0;
            }}
            .sp-rib-goal-top {{
                display: flex;
                align-items: center;
                flex-wrap: nowrap;
                overflow: hidden;
                gap: 7px;
                margin-bottom: 3px;
            }}
            .sp-rib-goal-pill {{
                font-size: 10px;
                font-weight: 700;
                padding: 1px 6px;
                border-radius: 999px;
                background: rgba(140, 134, 120, 0.14);
                color: var(--text-color-light);
                font-variant-numeric: tabular-nums;
                white-space: nowrap;
                flex-shrink: 0;
            }}
            .sp-rib-goal-txt {{
                margin: 0;
                font-size: 12.5px;
                color: var(--text-color);
                line-height: 1.35;
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }}
            .sp-scholar-ribbon--two .sp-rib-rank {{
                flex: 1 1 auto;
                padding-right: 22px;
            }}
            .sp-scholar-ribbon--two .sp-rib-streak {{
                min-width: 120px;
                padding-right: 4px;
                border-right: none;
            }}
            @container synapse-gamification (max-width: 640px) {{
                .sp-scholar-ribbon {{ flex-direction: column; align-items: stretch; gap: 12px; padding: 14px; }}
                .sp-rib-rank {{ padding-right: 0; }}
                .sp-rib-streak {{
                    padding: 10px 0;
                    border-left: none; border-right: none;
                    border-top: 1px solid var(--ribbon-sep);
                    border-bottom: 1px solid var(--ribbon-sep);
                }}
                .sp-rib-goal {{ padding-left: 0; }}
            }}
        </style>
        """

        lvl_icon = (
            f'<div class="level-icon" style="background-color: var(--level-accent); color: var(--level-icon-text); '
            f'border-radius:50%; width:40px; height:40px; display:flex; justify-content:center; align-items:center; '
            f'font-weight:bold; font-size:1.15em; flex-shrink:0;">{lvl}</div>'
        )
        xp_current_str = f"{xp_current:,}"
        needed_str = "MAX" if needed == float('inf') else f"{needed:,}"
        rem_xp_disp = "N/A" if needed == float('inf') else f"{rem_xp:,}"
        if needed == float('inf'):
            xp_caption = label_max_reached_tpl.format(xp_current_str)
            prog_bar_title = xp_caption
        else:
            xp_caption = f"距 Lv.{lvl + 1} · {rem_xp_disp} XP" if zh else f"{rem_xp_disp} XP to Lv.{lvl + 1}"
            prog_bar_title = f"{xp_current_str} / {needed_str} XP"

        rank_title_text = rank_inline
        rank_badge_html = ""
        bar_pct_val = prog
        rank_tooltip_text = rank_inline
        ma_popover_tpl = ""
        ma_popover_assets = ""
        if (settings or {}).get("gami_ma_enabled", True):
            try:
                from . import math_academy_xp as _ma_xp
                ma_sum = _ma_xp.compute_dashboard_xp_summary(
                    mw.col if mw else None, settings or {}, rollover_hour=self._get_rollover_hour()
                )
                ma_pres = _ma_xp.format_ribbon_xp_presentation(
                    ma_sum, zh, rank_inline, lvl, xp_current, needed
                )
                rank_title_text = ma_pres["title"]
                rank_badge_html = ma_pres["badge_html"]
                xp_caption = ma_pres["xp_caption"]
                bar_pct_val = ma_pres["progress_pct"]
                prog_bar_title = ma_pres["bar_title"]
                rank_tooltip_text = ma_pres["tooltip"]
                ma_popover_body = ma_pres.get("popover_body_html", "")
                ma_popover_assets = ma_pres.get("popover_assets_html", "")
                if ma_popover_body:
                    ma_popover_tpl = f'<template class="sp-ma-pop-tpl">{ma_popover_body}</template>'
            except Exception as _ma_exc:
                print(f"SynapsePro: Math Academy XP presentation fallback: {_ma_exc}")

        prog_bar_title_attr = "" if ma_popover_tpl else f' title="{escape(str(prog_bar_title), quote=True)}"'
        prog_bar = (
            f'<div class="progress-bar-outer" style="width:100%; height:6px; background-color: var(--progress-bg); '
            f'border-radius:6px; overflow:visible; margin-top:7px;"{prog_bar_title_attr}>'
            f'<div class="progress-bar-inner" style="height:100%; width:{bar_pct_val}%; background-color: var(--primary-blue); '
            f'border-radius:6px; transition:width 0.3s ease-out;"></div></div>'
        )

        if ma_popover_tpl:
            rank_attrs = ' id="sp-ma-rank-trigger" style="cursor:default;"'
        else:
            rank_attrs = f' title="{escape(str(rank_tooltip_text), quote=True)}"'
        rank_sec = (
            f'<div class="sp-rib-rank"{rank_attrs}>'
            f'{lvl_icon}'
            f'<div style="flex:1 1 auto; min-width:0;">'
            f'<div class="sp-rib-rank-top">'
            f'<span class="sp-rib-rank-name">{escape(rank_title_text)}{rank_badge_html}</span>'
            f'<span class="sp-rib-xp-cap">{escape(xp_caption)}</span>'
            f'</div>'
            f'{prog_bar}'
            f'</div>'
            f'{ma_popover_tpl}'
            f'</div>'
        )

        if zh:
            streak_value_html = f'<span class="sp-rib-unit">第</span>{streak}<span class="sp-rib-unit">{label_days}</span>'
        else:
            streak_value_html = f'<span class="sp-rib-unit">Day</span>{streak}'
        streak_sec = (
            f'<div class="sp-rib-streak streak-widget">'
            f'<span class="sp-rib-kicker">{label_streak}</span>'
            f'<p>{streak_value_html}</p>'
            f'</div>'
        )

        challenge_text = escape(str(chall_txt), quote=True)
        can_claim = bool(chall_achieved and not chall_claimed)
        if chall_claimed:
            circle_bg, check_color = "var(--primary-blue)", "#ffffff"
            status_tip = _("Completed")
        elif can_claim:
            circle_bg, check_color = "var(--challenge-ready)", "#ffffff"
            status_tip = _("Claim +{} XP").format(chall_xp)
        else:
            circle_bg, check_color = "var(--progress-bg)", "var(--text-color)"
            status_tip = f"{chall_cur}/{chall_target}"

        claim_attr = (
            ' style="cursor:pointer;" onclick="window.__mygoHomeFirework && window.__mygoHomeFirework(); '
            'window.pycmd && window.pycmd(\'pycmd:claim_challenge\');"'
            if can_claim
            else ""
        )
        chall_indicator = (
            f'<div title="{escape(str(status_tip), quote=True)}"{claim_attr}>'
            f'<div style="width:24px; height:24px; border-radius:50%; '
            f'background-color: {circle_bg}; display:flex; align-items:center; '
            f'justify-content:center; flex-shrink:0; user-select:none; position:relative;">'
            f'<svg aria-hidden="true" width="28" height="28" viewBox="0 0 28 28" '
            f'style="position:absolute; width:28px; height:28px; left:-2px; top:-2px; '
            f'overflow:visible; pointer-events:none;">'
            f'<circle cx="14" cy="14" r="12" fill="none" '
            f'stroke="var(--stat-border)" stroke-width="1.5" opacity="0.75"/>'
            f'<circle cx="14" cy="14" r="12" fill="none" '
            f'stroke="var(--primary-blue)" stroke-width="1.5" stroke-linecap="round" '
            f'pathLength="100" stroke-dasharray="{chall_progress_pct:.1f} 100" '
            f'transform="rotate(-90 14 14)"/></svg>'
            f'<svg width="11" height="11" viewBox="0 0 24 24" fill="none" '
            f'stroke="{check_color}" style="stroke: {check_color};" stroke-width="3.5" '
            f'stroke-linecap="round" stroke-linejoin="round">'
            f'<polyline points="20 6 9 17 4 12"/></svg>'
            f'</div></div>'
        )

        otd_enabled = bool((settings or {}).get("otd_enabled", True))
        ribbon_mode = str((settings or {}).get("ribbon_right_mode", "on_this_day") or "on_this_day")
        otd_css = ""
        otd_tail_html = ""
        if otd_enabled and ribbon_mode == "on_this_day":
            otd_payload = {}
            try:
                from . import on_this_day
                otd_payload = on_this_day.get_dashboard_payload(
                    mw.col if mw else None, settings or {}, streak=streak
                )
                try:
                    from . import on_this_day_window as _otd_win
                    otd_payload["side_window_open"] = bool(_otd_win.is_side_window_open())
                except Exception:
                    otd_payload["side_window_open"] = False
                if otd_payload.get("flomo_mcp_needs_sync"):
                    from . import flomo_mcp
                    _flomo_cfg = dict(settings or {})
                    _flomo_streak = streak
                    _flomo_zh = zh
                    def _on_flomo_ready(ok: bool, _msg: str) -> None:
                        if not ok:
                            return
                        try:
                            from . import on_this_day_window as _otd_w
                            _otd_w.refresh_side_window_if_open(
                                mw, _flomo_cfg, streak=_flomo_streak, zh=_flomo_zh
                            )
                        except Exception:
                            pass
                        if mw and getattr(mw, "state", "") == "deckBrowser":
                            try:
                                mw.deckBrowser.refresh()
                            except Exception:
                                pass
                    flomo_mcp.sync_on_this_day_async(
                        list(otd_payload.get("flomo_sync_years") or []),
                        str(otd_payload.get("mmdd") or ""),
                        str(otd_payload.get("date") or ""),
                        bill_filter_fn=on_this_day.is_bill_memo_text,
                        on_done=_on_flomo_ready,
                        invalidate_cb=on_this_day.invalidate_cache,
                    )
            except Exception as exc:
                print(f"SynapsePro: On This Day payload error: {exc}")
                otd_payload = {
                    "date_label": "", "years": [], "today_stats": {},
                    "pin": None, "ai_digest": None, "side_window_open": False,
                }
            otd_css, goal_sec, otd_band_html, otd_script_html = _build_otd_ribbon_components(otd_payload, zh)
            gamification_container_style = (
                f"width:100%; max-width: {WIDGET_CONTAINER_MAX_WIDTH}; "
                f"margin: 0 auto {margin_b} auto; padding: 0 10px; box-sizing: border-box;"
            )
            html_out = (
                f'<div id="gamification-widgets-container" style="{gamification_container_style}">'
                f'<div class="gamewidget sp-atelier-shell">'
                f'<div class="sp-scholar-ribbon sp-scholar-ribbon--unified">{rank_sec}{streak_sec}{goal_sec}</div>'
                f'{otd_band_html}'
                f'</div>'
                f'</div>'
            )
            return css + otd_css + html_out + otd_script_html + ma_popover_assets
        else:
            ribbon_extra_cls = ""
            if not otd_enabled and ribbon_mode == "on_this_day":
                goal_sec = ""
                ribbon_extra_cls = " sp-scholar-ribbon--two"
            else:
                goal_sec = (
                    f'<div class="sp-rib-goal">'
                    f'<div style="flex:1 1 auto; min-width:0;">'
                    f'<div class="sp-rib-goal-top">'
                    f'<span class="sp-rib-kicker" style="margin-bottom:0;">{label_daily_goal}</span>'
                    f'<span class="sp-rib-goal-pill">{chall_cur}/{chall_target}</span>'
                    f'</div>'
                    f'<p class="sp-rib-goal-txt" title="{challenge_text}">{challenge_text}</p>'
                    f'</div>'
                    f'{chall_indicator}'
                    f'</div>'
                )

        gamification_container_style = (
            f"width:100%; max-width: {WIDGET_CONTAINER_MAX_WIDTH}; "
            f"margin: 0 auto {margin_b} auto; padding: 0 10px; box-sizing: border-box;"
        )
        html_out = (
            f'<div id="gamification-widgets-container" style="{gamification_container_style}">'
            f'<div class="gamewidget sp-scholar-ribbon{ribbon_extra_cls}">{rank_sec}{streak_sec}{goal_sec}</div>'
            f'</div>'
        )
        return css + otd_css + html_out + otd_tail_html + ma_popover_assets


_OTD_PLAIN_CSS = """
<style id="sp-otd-style">
.sp-atelier-shell {
  background-color: var(--stat-bg);
  border: 1px solid var(--stat-border);
  border-radius: 18px;
  overflow: hidden;
  box-sizing: border-box;
  width: 100%;
  text-align: left;
}
body.night_mode .sp-atelier-shell {
  border-color: var(--stat-border);
}
.sp-scholar-ribbon--unified {
  border: none !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
}
.sp-rib-otd {
  cursor: pointer;
  border-radius: 10px;
  transition: background-color 0.16s ease;
}
.sp-rib-otd .sp-rib-goal-top {
  justify-content: space-between;
  width: 100%;
}
.sp-otd-rib-left {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.sp-rib-otd:hover .sp-otd-open-btn {
  transform: scale(1.06);
  border-color: var(--primary-blue);
  background: rgba(97, 153, 113, 0.20);
}
.sp-otd-year-pill {
  border: 1px solid rgba(97, 153, 113, 0.28);
  background: rgba(97, 153, 113, 0.13);
  color: var(--primary-blue);
  font: inherit;
  font-size: 11.5px;
  font-weight: 750;
  padding: 1px 8px;
  border-radius: 999px;
  cursor: pointer;
  font-variant-numeric: tabular-nums;
  line-height: 1.35;
  white-space: nowrap;
  flex-shrink: 0;
  transition: background-color 0.15s ease, transform 0.12s ease;
}
.sp-otd-year-pill:hover {
  background: rgba(97, 153, 113, 0.24);
  transform: translateY(-0.5px);
}
.sp-otd-inline-stat {
  margin-left: auto;
  flex-shrink: 1;
  min-width: 0;
  text-align: right;
  font-size: 12px;
  font-weight: 560;
  color: var(--text-color-light);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sp-otd-num {
  font-weight: 680;
  color: var(--text-color);
}
.sp-otd-decks-line {
  margin: 0;
  font-size: 12px;
  color: var(--text-color-light);
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
@container synapse-gamification (max-width: 840px) {
  .sp-otd-stat-acc {
    display: none;
  }
}
.sp-otd-open-btn {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: rgba(97, 153, 113, 0.12);
  border: 1px solid rgba(97, 153, 113, 0.30);
  color: var(--primary-blue);
  transition: transform 0.15s ease, border-color 0.15s ease, background-color 0.15s ease;
}

/* Lower Editorial Journal Band inside Unified Atelier Shell */
.sp-otd-journal-band {
  border-top: 1px solid var(--ribbon-sep);
  background: rgba(97, 153, 113, 0.032);
  padding: 10px 18px 11px;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  transition: background-color 0.18s ease;
}
.sp-otd-journal-band:hover {
  background: rgba(97, 153, 113, 0.056);
}
body.night_mode .sp-otd-journal-band,
body.nightMode .sp-otd-journal-band,
html.night-mode .sp-otd-journal-band {
  background: rgba(255, 255, 255, 0.024);
}
body.night_mode .sp-otd-journal-band:hover,
body.nightMode .sp-otd-journal-band:hover,
html.night-mode .sp-otd-journal-band:hover {
  background: rgba(255, 255, 255, 0.045);
}
.sp-otd-quote-mark {
  font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
  font-size: 26px;
  line-height: 0.9;
  color: var(--primary-blue);
  opacity: 0.45;
  flex-shrink: 0;
  user-select: none;
  align-self: flex-start;
  margin-top: 2px;
}
.sp-otd-quote-body {
  flex: 1 1 auto;
  min-width: 0;
}
.sp-otd-quote-text {
  margin: 0;
  font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
  font-size: 14px;
  line-height: 1.62;
  letter-spacing: 0.015em;
  color: var(--text-color);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  transition: opacity 0.18s ease;
}
.sp-otd-quote-text.is-fading {
  opacity: 0.35;
}
.sp-otd-quote-side {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 5px;
}
.sp-otd-quote-colophon {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: nowrap;
}
.sp-otd-quote-meta {
  font-size: 12px;
  font-weight: 560;
  color: var(--text-color-light);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.sp-otd-tag-pill {
  font-size: 11.5px;
  font-weight: 640;
  color: var(--primary-blue);
  background: rgba(97, 153, 113, 0.12);
  border: 1px solid rgba(97, 153, 113, 0.22);
  padding: 1px 7px;
  border-radius: 999px;
  white-space: nowrap;
  max-width: 110px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sp-otd-quote-actions {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.sp-otd-shuffle-btn {
  border: 1px solid rgba(140, 134, 120, 0.24);
  background: rgba(140, 134, 120, 0.07);
  color: var(--text-color-light);
  font: inherit;
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}
.sp-otd-shuffle-btn:hover {
  border-color: var(--primary-blue);
  color: var(--primary-blue);
  background: rgba(97, 153, 113, 0.11);
}
@container synapse-gamification (max-width: 640px) {
  .sp-otd-journal-band {
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
    padding: 10px 14px 11px;
  }
  .sp-otd-quote-mark {
    display: none;
  }
  .sp-otd-quote-side {
    width: 100%;
    flex-direction: row;
    justify-content: space-between;
    align-items: center;
  }
}

/* Floating Full-Text Reading Popover */
#sp-otd-popover.sp-otd-popover {
  position: fixed !important;
  z-index: 10050 !important;
  width: 340px;
  max-width: calc(100vw - 24px);
  border-radius: 16px;
  padding: 14px 16px 13px;
  box-sizing: border-box;
  background: rgba(252, 250, 245, 0.97);
  border: 1px solid rgba(97, 153, 113, 0.24);
  box-shadow: 0 18px 44px rgba(32, 30, 24, 0.14), 0 4px 12px rgba(32, 30, 24, 0.06);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  color: var(--text-color, #2b2a26);
  text-align: left;
  opacity: 0;
  transform: translateY(4px) scale(0.985);
  pointer-events: none;
  transition: opacity 0.18s ease, transform 0.18s ease;
}
#sp-otd-popover.sp-otd-popover.is-open {
  opacity: 1;
  transform: translateY(0) scale(1);
  pointer-events: auto;
}
body.night_mode #sp-otd-popover.sp-otd-popover,
body.nightMode #sp-otd-popover.sp-otd-popover,
html.night-mode #sp-otd-popover.sp-otd-popover {
  background: rgba(22, 26, 25, 0.96);
  border: 1px solid rgba(111, 179, 130, 0.28);
  box-shadow: 0 18px 46px rgba(0, 0, 0, 0.45);
  color: var(--text-color, #eceae4);
}
.sp-otd-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid rgba(140, 134, 120, 0.16);
}
.sp-otd-pop-kicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.03em;
  color: var(--primary-blue, #4d8a60);
}
.sp-otd-pop-stamp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--text-color-light, #77746c);
  font-variant-numeric: tabular-nums;
}
.sp-otd-pop-body {
  font-family: "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", Georgia, "Times New Roman", serif;
  font-size: 13.5px;
  line-height: 1.72;
  letter-spacing: 0.015em;
  border-left: 2px solid rgba(97, 153, 113, 0.36);
  padding-left: 12px;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: min(56vh, 420px);
  overflow-y: auto;
}
.sp-otd-pop-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 11px;
  padding-top: 9px;
  border-top: 1px solid rgba(140, 134, 120, 0.14);
}
.sp-otd-pop-btns {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sp-otd-pop-btn {
  border: 1px solid rgba(140, 134, 120, 0.25);
  background: rgba(140, 134, 120, 0.08);
  color: var(--text-color-light, #6b6860);
  font: inherit;
  font-size: 11px;
  font-weight: 620;
  padding: 3px 10px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}
.sp-otd-pop-btn:hover {
  border-color: var(--primary-blue, #4d8a60);
  color: var(--primary-blue, #4d8a60);
  background: rgba(97, 153, 113, 0.12);
}
.sp-otd-link-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border: 1px solid rgba(97, 153, 113, 0.28);
  background: rgba(97, 153, 113, 0.10);
  color: var(--primary-blue, #4d8a60);
  font: inherit;
  font-size: 11px;
  font-weight: 620;
  padding: 3px 8px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}
.sp-otd-link-btn:hover {
  border-color: var(--primary-blue, #4d8a60);
  background: var(--primary-blue, #4d8a60);
  color: #ffffff;
}
.sp-otd-inline-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--primary-blue, #4d8a60);
  background: rgba(97, 153, 113, 0.11);
  border: 1px solid rgba(97, 153, 113, 0.28);
  border-radius: 999px;
  padding: 0 7px;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif;
  font-size: 11.5px;
  font-weight: 600;
  text-decoration: none;
  line-height: 1.5;
  vertical-align: baseline;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  transition: border-color 0.14s ease, color 0.14s ease, background-color 0.14s ease;
}
.sp-otd-inline-link:hover {
  background: var(--primary-blue, #4d8a60);
  border-color: var(--primary-blue, #4d8a60);
  color: #ffffff;
}
</style>
"""

_OTD_SCRIPT_TPL = """
<script id="sp-otd-script">
(function(DATA, ZH) {
  var oldPop = document.getElementById('sp-otd-popover');
  if (oldPop && oldPop.parentNode) oldPop.parentNode.removeChild(oldPop);

  var idx = Number(DATA.default_index || 0);
  if (idx < 0 || idx >= (DATA.years || []).length) idx = 0;
  var sideOpen = Boolean(DATA.side_window_open);
  var activeNote = null;
  var popEl = null;
  var showTimer = null;
  var hideTimer = null;

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  var LINK_SVG = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>';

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

  function formatPopBodyHtml(text) {
    var src = String(text == null ? '' : text);
    var tokens = [];
    function putToken(url, label) {
      var id = tokens.length;
      var showLbl = label && label !== url ? label : compactHost(url);
      tokens.push(
        '<a href="#" class="sp-otd-inline-link" data-ext-url="' + esc(url) + '" title="' + esc(url) + '">' +
        LINK_SVG + '<span>' + esc(showLbl) + ' ↗</span></a>'
      );
      return '\uE000L' + id + '\uE001';
    }
    src = src.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/gi, function(_, lbl, u) {
      return putToken(cleanUrlTail(u).url, lbl);
    });
    src = src.replace(/(https?:\/\/[^\s<>"'\uE000\uE001]+)/gi, function(u) {
      var cleaned = cleanUrlTail(u);
      return putToken(cleaned.url, '') + cleaned.suffix;
    });
    var escaped = esc(src);
    return escaped.replace(/\uE000L(\d+)\uE001/g, function(_, idxStr) {
      return tokens[Number(idxStr)] || '';
    });
  }

  function fmtMin(v) {
    var n = Math.round(Number(v || 0) * 10) / 10;
    return Math.abs(n - Math.round(n)) < 1e-6 ? String(Math.round(n)) : n.toFixed(1);
  }

  function fmtDecks(anki, sep) {
    var decks = (anki && anki.top_decks) || [];
    if (!decks.length) return '';
    return decks.map(function(d) {
      return String(d.name || '') + (sep === ', ' ? (' (' + Number(d.reviews || 0) + ')') : (' · ' + Number(d.reviews || 0)));
    }).join(sep || '  ·  ');
  }

  function fmtStatHtml(anki) {
    if (!anki) return esc(ZH ? '该年无刷卡记录' : 'No reviews');
    var cards = esc(Number(anki.cards || 0));
    var mins = esc(fmtMin(anki.minutes));
    var acc = esc(Number(anki.accuracy || 0));
    if (ZH) {
      return '复习 <span class="sp-otd-num">' + cards + '</span> 张 · ' +
        '<span class="sp-otd-num">' + mins + '</span> 分钟' +
        '<span class="sp-otd-stat-acc"> · 正确率 <span class="sp-otd-num">' + acc + '%</span></span>';
    }
    return '<span class="sp-otd-num">' + cards + '</span> cards · ' +
      '<span class="sp-otd-num">' + mins + '</span> min' +
      '<span class="sp-otd-stat-acc"> · <span class="sp-otd-num">' + acc + '%</span> acc</span>';
  }

  function fmtStatTip(item) {
    if (!item) return '';
    var a = item.anki;
    if (!a) return ZH ? '该年无刷卡记录' : 'No reviews';
    var mins = fmtMin(a.minutes);
    var cards = Number(a.cards || 0);
    var revs = Number(a.reviews || 0);
    var acc = Number(a.accuracy || 0);
    var decksTxt = fmtDecks(a, ', ');
    if (ZH) {
      return item.year + ' 年今日：学习 ' + mins + ' 分钟 · 复习 ' + cards +
        ' 张卡（共 ' + revs + ' 次）· 正确率 ' + acc + '%' +
        (decksTxt ? ' · 主力牌组：' + decksTxt : '');
    }
    return item.year + ' On This Day: ' + mins + ' min · ' + cards +
      ' cards (' + revs + ' reviews) · ' + acc + '% acc' +
      (decksTxt ? ' · Top decks: ' + decksTxt : '');
  }

  function getPoolForYear(item, tierOnly) {
    if (!item || !Array.isArray(item.personal_snippets)) return [];
    var all = item.personal_snippets;
    if (tierOnly) {
      var t1 = all.filter(function(sn) { return Number(sn.tier) === 1; });
      if (t1.length) return t1;
    }
    return all;
  }

  function buildNoteObj(item, sn) {
    var dateDot = item && item.date ? String(item.date).replace(/-/g, '.') : '';
    if (sn) {
      var stamp = dateDot;
      if (sn.time) stamp = stamp ? (stamp + ' · ' + sn.time) : sn.time;
      return {
        year: item ? item.year : null,
        shortText: sn.text || sn.full || '',
        fullText: sn.full || sn.text || '',
        stamp: stamp,
        tag: sn.tag || '',
        source: sn.source || '',
        url: sn.url || '',
        isSpecial: false
      };
    }
    var ex = item ? (item.active_excerpt || item.excerpt || '') : '';
    return {
      year: item ? item.year : null,
      shortText: ex,
      fullText: ex,
      stamp: dateDot,
      tag: '',
      source: '',
      url: '',
      isSpecial: false
    };
  }

  function pickInitialNote(item) {
    if (DATA.pin && DATA.pin.text) {
      return {
        year: item ? item.year : null,
        shortText: String(DATA.pin.text),
        fullText: String(DATA.pin.text),
        stamp: ZH ? '✦ 置顶感悟' : '✦ Pinned',
        tag: '',
        source: 'Pin',
        url: '',
        isSpecial: true
      };
    }
    var pool = getPoolForYear(item, true);
    if (pool.length) {
      var pick = pool[Math.floor(Math.random() * pool.length)];
      return buildNoteObj(item, pick);
    }
    return buildNoteObj(item, null);
  }

  function ensurePopover() {
    if (popEl && popEl.parentNode) return popEl;
    popEl = document.createElement('div');
    popEl.id = 'sp-otd-popover';
    popEl.className = 'sp-otd-popover';
    popEl.setAttribute('role', 'dialog');
    popEl.style.setProperty('position', 'fixed', 'important');
    popEl.style.setProperty('z-index', '10050', 'important');
    popEl.innerHTML =
      '<div class="sp-otd-pop-head">' +
        '<span class="sp-otd-pop-kicker" id="sp-otd-pop-kicker"></span>' +
        '<span class="sp-otd-pop-stamp"><span id="sp-otd-pop-stamp"></span><span id="sp-otd-pop-tag" class="sp-otd-tag-pill" style="display:none;"></span></span>' +
      '</div>' +
      '<div class="sp-otd-pop-body" id="sp-otd-pop-body"></div>' +
      '<div class="sp-otd-pop-foot">' +
        '<div class="sp-otd-pop-btns">' +
          '<button type="button" class="sp-otd-pop-btn" id="sp-otd-pop-shuffle"></button>' +
          '<button type="button" class="sp-otd-pop-btn" id="sp-otd-pop-origin" style="display:none;"></button>' +
        '</div>' +
        '<button type="button" class="sp-otd-pop-btn" id="sp-otd-pop-side"></button>' +
      '</div>';
    document.body.appendChild(popEl);

    popEl.addEventListener('mouseenter', function() {
      if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
    });
    popEl.addEventListener('mouseleave', scheduleHide);
    popEl.addEventListener('click', function(ev) {
      var linkEl = ev.target && ev.target.closest ? ev.target.closest('[data-ext-url]') : null;
      if (linkEl) {
        ev.preventDefault();
        ev.stopPropagation();
        var url = linkEl.getAttribute('data-ext-url');
        if (url && window.pycmd) {
          window.pycmd('pycmd:on_this_day:open_url:' + encodeURIComponent(url));
        }
      }
    });
    var shufBtn = document.getElementById('sp-otd-pop-shuffle');
    if (shufBtn) shufBtn.onclick = function(ev) { window.__spOtd && window.__spOtd.shuffleNote(ev); };
    var origBtn = document.getElementById('sp-otd-pop-origin');
    if (origBtn) origBtn.onclick = function(ev) {
      if (ev) ev.stopPropagation();
      if (activeNote && activeNote.url && window.pycmd) {
        window.pycmd('pycmd:on_this_day:open_url:' + encodeURIComponent(activeNote.url));
      }
    };
    var sideBtn = document.getElementById('sp-otd-pop-side');
    if (sideBtn) sideBtn.onclick = function(ev) {
      if (ev) ev.stopPropagation();
      hidePopover();
      window.__spOtd && window.__spOtd.openWindow();
    };
    return popEl;
  }

  function renderPopoverContent() {
    var el = ensurePopover();
    if (!activeNote || !activeNote.fullText) return;
    var kEl = document.getElementById('sp-otd-pop-kicker');
    var stEl = document.getElementById('sp-otd-pop-stamp');
    var tagEl = document.getElementById('sp-otd-pop-tag');
    var bEl = document.getElementById('sp-otd-pop-body');
    var shBtn = document.getElementById('sp-otd-pop-shuffle');
    var orgBtn = document.getElementById('sp-otd-pop-origin');
    var sBtn = document.getElementById('sp-otd-pop-side');
    if (kEl) kEl.textContent = ZH ? '那年今日 · 拾光摘录' : 'On This Day · Memory';
    if (stEl) stEl.textContent = activeNote.stamp || '';
    if (tagEl) {
      if (activeNote.tag) {
        tagEl.textContent = activeNote.tag;
        tagEl.style.display = '';
      } else {
        tagEl.textContent = '';
        tagEl.style.display = 'none';
      }
    }
    if (bEl) bEl.innerHTML = formatPopBodyHtml(activeNote.fullText);
    if (shBtn) shBtn.textContent = ZH ? '↻ 换一条' : '↻ Shuffle';
    if (orgBtn) {
      if (activeNote.url) {
        orgBtn.textContent = ZH ? '原卡片 ↗' : 'Original ↗';
        orgBtn.style.display = '';
      } else {
        orgBtn.style.display = 'none';
      }
    }
    if (sBtn) sBtn.textContent = ZH ? '打开侧窗 ◫' : 'Side Window ◫';
    return el;
  }

  function positionPopover() {
    if (!popEl) return;
    var shell = document.querySelector('.sp-atelier-shell');
    var band = document.getElementById('sp-otd-journal-band');
    if (!shell || !band) return;
    var shellRect = shell.getBoundingClientRect();
    var bandRect = band.getBoundingClientRect();
    var vw = window.innerWidth || document.documentElement.clientWidth;
    var vh = window.innerHeight || document.documentElement.clientHeight;
    var rightSpace = vw - shellRect.right;

    var popW;
    var left;
    var top;
    if (!sideOpen && rightSpace >= 250) {
      popW = Math.min(360, Math.max(240, rightSpace - 18));
      left = shellRect.right + 14;
      popEl.style.width = popW + 'px';
      var popH = popEl.offsetHeight || 220;
      top = Math.max(14, Math.min(shellRect.top, vh - popH - 14));
    } else if (!sideOpen) {
      popW = Math.min(420, vw - 24);
      popEl.style.width = popW + 'px';
      left = Math.max(12, Math.min(shellRect.right - popW, vw - popW - 12));
      top = bandRect.bottom + 8;
      var popH2 = popEl.offsetHeight || 220;
      if (top + popH2 > vh - 12) {
        top = Math.max(12, shellRect.top - popH2 - 8);
      }
    } else {
      popW = Math.min(440, vw - 24);
      popEl.style.width = popW + 'px';
      left = Math.max(12, Math.min(shellRect.left + 12, vw - popW - 12));
      top = bandRect.bottom + 8;
      var popH3 = popEl.offsetHeight || 220;
      if (top + popH3 > vh - 12) {
        top = Math.max(12, shellRect.top - popH3 - 8);
      }
    }
    popEl.style.left = Math.round(left) + 'px';
    popEl.style.top = Math.round(top) + 'px';
  }

  function showPopover() {
    if (!activeNote || !activeNote.fullText) return;
    renderPopoverContent();
    positionPopover();
    popEl.classList.add('is-open');
    positionPopover();
  }

  function hidePopover() {
    if (showTimer) { clearTimeout(showTimer); showTimer = null; }
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
    if (popEl) popEl.classList.remove('is-open');
  }

  function scheduleShow() {
    if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
    if (showTimer) clearTimeout(showTimer);
    if (!activeNote || !activeNote.fullText) return;
    showTimer = setTimeout(showPopover, 100);
  }

  function scheduleHide() {
    if (showTimer) { clearTimeout(showTimer); showTimer = null; }
    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(hidePopover, 240);
  }

  function renderJournalBand(item, animate) {
    var qEl = document.getElementById('sp-otd-quote-text');
    var metaEl = document.getElementById('sp-otd-quote-meta');
    var tagEl = document.getElementById('sp-otd-quote-tag');
    var linkEl = document.getElementById('sp-otd-link-btn');
    var shufEl = document.getElementById('sp-otd-shuffle-btn');
    if (!qEl) return;

    var hasNote = Boolean(activeNote && activeNote.shortText);
    var disp = hasNote
      ? activeNote.shortText
      : (item
          ? (ZH ? '这一天暂无日记记录，点击右下「打开侧窗」补充一段当时的回忆' : 'No journal note for this day — click to add a memory')
          : (ZH ? '点击右侧打开独立侧窗，记录今日点滴，明年今日重逢' : 'Open the side window to record today for your future self'));

    if (animate) {
      qEl.classList.add('is-fading');
      setTimeout(function() {
        qEl.textContent = disp;
        qEl.classList.remove('is-fading');
      }, 90);
    } else {
      qEl.textContent = disp;
    }

    if (metaEl) {
      metaEl.textContent = hasNote ? (activeNote.stamp || '') : (item ? String(item.date || '').replace(/-/g, '.') : '');
    }
    if (tagEl) {
      if (hasNote && activeNote.tag) {
        tagEl.textContent = activeNote.tag;
        tagEl.style.display = '';
      } else {
        tagEl.textContent = '';
        tagEl.style.display = 'none';
      }
    }
    if (linkEl) {
      var noteUrls = hasNote ? extractUrls(activeNote.fullText || activeNote.shortText || '') : [];
      if (noteUrls.length > 0) {
        linkEl.setAttribute('data-ext-url', noteUrls[0]);
        linkEl.title = (ZH ? '直达链接: ' : 'Open link: ') + noteUrls[0];
        linkEl.style.display = 'inline-flex';
      } else {
        linkEl.removeAttribute('data-ext-url');
        linkEl.title = '';
        linkEl.style.display = 'none';
      }
    }
    if (shufEl) {
      shufEl.textContent = ZH ? '↻ 换一条' : '↻ Shuffle';
    }
    if (popEl && popEl.classList.contains('is-open')) {
      if (hasNote) {
        renderPopoverContent();
        positionPopover();
      } else {
        hidePopover();
      }
    }
  }

  function updateRibbon(pickNewNote, animate) {
    var years = DATA.years || [];
    var item = years[idx] || null;
    var yBtn = document.getElementById('sp-otd-year-btn');
    var sSpan = document.getElementById('sp-otd-stat-pill');
    var dLine = document.getElementById('sp-otd-decks-line');

    if (yBtn) yBtn.textContent = item ? (item.year + ' ▾') : (ZH ? '往年' : 'Archive');
    if (sSpan) {
      if (item) {
        sSpan.innerHTML = fmtStatHtml(item.anki);
        sSpan.title = fmtStatTip(item);
        sSpan.style.display = '';
      } else {
        sSpan.innerHTML = '';
        sSpan.title = '';
        sSpan.style.display = 'none';
      }
    }
    if (dLine) {
      var line = '';
      if (item && item.anki) {
        var dl = fmtDecks(item.anki, '  ·  ');
        line = dl || (ZH ? ('共复习 ' + Number(item.anki.reviews || 0) + ' 次') : (Number(item.anki.reviews || 0) + ' reviews'));
      } else if (item) {
        line = ZH ? (item.year + ' 年今日暂无 Anki 复习记录') : ('No Anki reviews on ' + item.year);
      } else {
        line = ZH ? '点击右侧开启「那年今日」独立侧窗' : 'Open On This Day side window';
      }
      dLine.textContent = line;
      dLine.title = line;
    }

    if (pickNewNote || !activeNote) {
      activeNote = pickInitialNote(item);
    }
    renderJournalBand(item, animate);
  }

  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') hidePopover();
  });
  document.addEventListener('click', function(e) {
    if (!popEl || !popEl.classList.contains('is-open')) return;
    var band = document.getElementById('sp-otd-journal-band');
    if (popEl.contains(e.target) || (band && band.contains(e.target))) return;
    hidePopover();
  });
  window.addEventListener('resize', function() {
    if (popEl && popEl.classList.contains('is-open')) positionPopover();
  });

  window.__spOtd = {
    onBandEnter: scheduleShow,
    onBandLeave: scheduleHide,
    openWindow: function() {
      hidePopover();
      var item = (DATA.years || [])[idx] || null;
      var yr = item ? String(item.year) : '';
      if (window.pycmd) window.pycmd('pycmd:on_this_day:open_window:' + yr);
    },
    openNoteLink: function(ev) {
      if (ev) {
        ev.preventDefault();
        ev.stopPropagation();
      }
      var noteUrls = activeNote ? extractUrls(activeNote.fullText || activeNote.shortText || '') : [];
      if (noteUrls.length > 0 && window.pycmd) {
        window.pycmd('pycmd:on_this_day:open_url:' + encodeURIComponent(noteUrls[0]));
      }
    },
    cycleYear: function(ev) {
      if (ev) ev.stopPropagation();
      var years = DATA.years || [];
      if (years.length > 1) {
        idx = (idx + 1) % years.length;
        updateRibbon(true, true);
      } else {
        this.openWindow();
      }
    },
    shuffleNote: function(ev) {
      if (ev) ev.stopPropagation();
      var years = DATA.years || [];
      var item = years[idx] || null;
      var curTxt = activeNote ? activeNote.shortText : '';
      var pool = getPoolForYear(item, true).filter(function(sn) { return sn.text !== curTxt; });
      if (!pool.length) {
        pool = getPoolForYear(item, false).filter(function(sn) { return sn.text !== curTxt; });
      }
      if (pool.length) {
        var nextSn = pool[Math.floor(Math.random() * pool.length)];
        activeNote = buildNoteObj(item, nextSn);
        renderJournalBand(item, true);
        return;
      }
      // Fall back across other years if active year has <= 1 note
      var cross = [];
      for (var yi = 0; yi < years.length; yi++) {
        if (yi === idx) continue;
        var yp = getPoolForYear(years[yi], true);
        if (!yp.length) yp = getPoolForYear(years[yi], false);
        for (var si = 0; si < yp.length; si++) {
          cross.push({ yIdx: yi, sn: yp[si] });
        }
      }
      if (cross.length) {
        var cPick = cross[Math.floor(Math.random() * cross.length)];
        idx = cPick.yIdx;
        activeNote = buildNoteObj(years[idx], cPick.sn);
        updateRibbon(false, true);
      } else {
        this.openWindow();
      }
    },
    setSideOpen: function(val) {
      sideOpen = Boolean(val);
      if (popEl && popEl.classList.contains('is-open')) positionPopover();
    }
  };

  updateRibbon(true, false);
})(__OTD_DATA__, __OTD_ZH__);
</script>
"""


def _fmt_otd_minutes(val: Any) -> str:
    try:
        num = round(float(val or 0), 1)
    except Exception:
        return "0"
    if abs(num - round(num)) < 1e-6:
        return str(int(round(num)))
    return f"{num:.1f}"


def _fmt_otd_decks(anki: Optional[Dict[str, Any]], sep: str = "  ·  ") -> str:
    if not anki:
        return ""
    decks = anki.get("top_decks") or []
    if not decks:
        return ""
    parts = []
    for d in decks:
        dname = str(d.get("name", "") or "")
        drevs = int(d.get("reviews", 0) or 0)
        if sep == ", ":
            parts.append(f"{dname} ({drevs})")
        else:
            parts.append(f"{dname} · {drevs}")
    return sep.join(parts)


def _format_otd_stat_html_and_tip(active: Optional[Dict[str, Any]], zh: bool) -> Tuple[str, str]:
    if not active:
        return "", ""
    a = active.get("anki")
    if not a:
        txt = "该年无刷卡记录" if zh else "No reviews"
        return escape(txt), txt
    cards = int(a.get("cards", 0) or 0)
    mins = _fmt_otd_minutes(a.get("minutes", 0))
    acc = int(a.get("accuracy", 0) or 0)
    revs = int(a.get("reviews", 0) or 0)
    yr = active.get("year", "")
    decks_comma = _fmt_otd_decks(a, ", ")
    if zh:
        stat_html = (
            f'复习 <span class="sp-otd-num">{cards}</span> 张 · '
            f'<span class="sp-otd-num">{escape(mins)}</span> 分钟'
            f'<span class="sp-otd-stat-acc"> · 正确率 <span class="sp-otd-num">{acc}%</span></span>'
        )
        deck_part = f" · 主力牌组：{decks_comma}" if decks_comma else ""
        stat_tip = f"{yr} 年今日：学习 {mins} 分钟 · 复习 {cards} 张卡（共 {revs} 次）· 正确率 {acc}%{deck_part}"
    else:
        stat_html = (
            f'<span class="sp-otd-num">{cards}</span> cards · '
            f'<span class="sp-otd-num">{escape(mins)}</span> min'
            f'<span class="sp-otd-stat-acc"> · <span class="sp-otd-num">{acc}%</span> acc</span>'
        )
        deck_part = f" · Top decks: {decks_comma}" if decks_comma else ""
        stat_tip = f"{yr} On This Day: {mins} min · {cards} cards ({revs} reviews) · {acc}% acc{deck_part}"
    return stat_html, stat_tip


def _build_otd_journal_band(otd: Dict[str, Any], active: Optional[Dict[str, Any]], zh: bool) -> str:
    pin = otd.get("pin")
    snippets = (active.get("personal_snippets") or []) if active else []
    tier1 = [s for s in snippets if int(s.get("tier", 2) or 2) == 1]
    pool = tier1 or snippets
    first_sn = pool[0] if pool else None

    date_dot = str(active.get("date", "") or "").replace("-", ".") if active else ""
    tag_txt = ""
    full_txt = ""
    if pin and pin.get("text"):
        quote_txt = str(pin["text"])
        full_txt = quote_txt
        meta_txt = "✦ 置顶感悟" if zh else "✦ Pinned"
    elif first_sn:
        quote_txt = str(first_sn.get("text") or first_sn.get("full") or "")
        full_txt = str(first_sn.get("full") or quote_txt)
        tm = str(first_sn.get("time", "") or "").strip()
        meta_txt = f"{date_dot} · {tm}" if (date_dot and tm) else (tm or date_dot)
        tag_txt = str(first_sn.get("tag", "") or "").strip()
    elif active and (active.get("active_excerpt") or active.get("excerpt")):
        quote_txt = str(active.get("active_excerpt") or active.get("excerpt") or "")
        full_txt = quote_txt
        meta_txt = date_dot
    elif active:
        quote_txt = "这一天暂无日记记录，点击右侧补充一段当时的回忆" if zh else "No journal note for this day — click to add a memory"
        meta_txt = date_dot
    else:
        quote_txt = "点击右侧打开独立侧窗，记录今日点滴，明年今日重逢" if zh else "Open the side window to record today for your future self"
        meta_txt = ""

    tag_style = "" if tag_txt else "display:none;"
    shuffle_txt = "↻ 换一条" if zh else "↻ Shuffle"
    shuffle_tip = "随机换一条那年今日笔记" if zh else "Show another On This Day note"
    chain_svg = (
        '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
        '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>'
    )

    return (
        f'<div id="sp-otd-journal-band" class="sp-otd-journal-band" '
        f'onmouseenter="window.__spOtd && window.__spOtd.onBandEnter()" '
        f'onmouseleave="window.__spOtd && window.__spOtd.onBandLeave()" '
        f'onclick="window.__spOtd && window.__spOtd.openWindow()">'
        f'<span class="sp-otd-quote-mark" aria-hidden="true">“</span>'
        f'<div class="sp-otd-quote-body">'
        f'<p id="sp-otd-quote-text" class="sp-otd-quote-text">{escape(quote_txt)}</p>'
        f'</div>'
        f'<div class="sp-otd-quote-side">'
        f'<div class="sp-otd-quote-colophon">'
        f'<span id="sp-otd-quote-meta" class="sp-otd-quote-meta">{escape(meta_txt)}</span>'
        f'<span id="sp-otd-quote-tag" class="sp-otd-tag-pill" style="{tag_style}">{escape(tag_txt)}</span>'
        f'</div>'
        f'<div class="sp-otd-quote-actions">'
        f'<button type="button" id="sp-otd-link-btn" class="sp-otd-link-btn" style="display:none;" '
        f'onclick="window.__spOtd && window.__spOtd.openNoteLink(event)">{chain_svg}</button>'
        f'<button type="button" id="sp-otd-shuffle-btn" class="sp-otd-shuffle-btn" title="{escape(shuffle_tip, quote=True)}" '
        f'onclick="window.__spOtd && window.__spOtd.shuffleNote(event)">{shuffle_txt}</button>'
        f'</div>'
        f'</div>'
        f'</div>'
    )


def _build_otd_ribbon_components(otd: Dict[str, Any], zh: bool) -> Tuple[str, str, str, str]:
    years = otd.get("years") or []
    def_idx = int(otd.get("default_index", 0) or 0)
    if def_idx < 0 or def_idx >= len(years):
        def_idx = 0
    active = years[def_idx] if years else None

    kicker_txt = "那年今日" if zh else "On This Day"
    year_txt = f"{active['year']} ▾" if active else ("往年" if zh else "Archive")
    stat_html, stat_tip = _format_otd_stat_html_and_tip(active, zh)

    if active and active.get("anki"):
        a = active["anki"]
        dl = _fmt_otd_decks(a, "  ·  ")
        rev_count = int(a.get("reviews", 0) or 0)
        decks_line = dl if dl else (f"共复习 {rev_count} 次" if zh else f"{rev_count} reviews")
    elif active:
        yr_str = active.get("year", "")
        decks_line = f"{yr_str} 年今日暂无 Anki 复习记录" if zh else f"No Anki reviews on {yr_str}"
    else:
        decks_line = "点击右侧开启「那年今日」独立侧窗" if zh else "Open On This Day side window"

    tip_open = "在 Anki 主窗口右侧打开「那年今日」独立侧窗" if zh else "Open On This Day side window docked on right"
    tip_year = "切换年份" if zh else "Switch year"

    slot_html = (
        f'<div class="sp-rib-goal sp-rib-otd" role="button" tabindex="0" title="{escape(tip_open, quote=True)}" '
        f'onclick="window.__spOtd && window.__spOtd.openWindow()">'
        f'<div style="flex:1 1 auto; min-width:0;">'
        f'<div class="sp-rib-goal-top">'
        f'<span class="sp-otd-rib-left">'
        f'<span class="sp-rib-kicker" style="margin-bottom:0;">{kicker_txt}</span>'
        f'<button type="button" id="sp-otd-year-btn" class="sp-otd-year-pill" title="{escape(tip_year, quote=True)}" '
        f'onclick="window.__spOtd && window.__spOtd.cycleYear(event)">{escape(year_txt)}</button>'
        f'</span>'
        f'<span id="sp-otd-stat-pill" class="sp-otd-inline-stat" title="{escape(stat_tip, quote=True)}">{stat_html}</span>'
        f'</div>'
        f'<p id="sp-otd-decks-line" class="sp-otd-decks-line" title="{escape(decks_line, quote=True)}">{escape(decks_line)}</p>'
        f'</div>'
        f'<div class="sp-otd-open-btn" aria-hidden="true">'
        f'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="3" y="4" width="18" height="16" rx="3"/><line x1="15" y1="4" x2="15" y2="20"/></svg>'
        f'</div>'
        f'</div>'
    )

    band_html = _build_otd_journal_band(otd, active, zh)
    safe_json = json.dumps(otd, ensure_ascii=False).replace("</", "<\\/")
    script_html = _OTD_SCRIPT_TPL.replace("__OTD_DATA__", safe_json).replace("__OTD_ZH__", "true" if zh else "false")
    return _OTD_PLAIN_CSS, slot_html, band_html, script_html


def _build_otd_ribbon_slot_and_modal(otd: Dict[str, Any], zh: bool) -> Tuple[str, str, str]:
    otd_css, slot_html, band_html, script_html = _build_otd_ribbon_components(otd, zh)
    return otd_css, slot_html, band_html + script_html
