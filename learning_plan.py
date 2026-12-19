# -*- coding: utf-8 -*-

import time
import json
import traceback
import os
import threading
import uuid
from typing import Any, Dict, List, Optional, Tuple, TypedDict, Literal
from datetime import date, datetime, timedelta

from aqt import mw
from aqt.utils import tooltip

try:
    from .locales import _
except ImportError:
    def _(text):  # type: ignore
        return text

ADDON_NAME_LP = "GamificationPlusDailyWidgets_StatusManager"


def _anki_today_key() -> str:
    """Return today's plan key using Anki's scheduler rollover."""
    try:
        cutoff = getattr(mw.col.sched, "day_cutoff", None)
        if cutoff is None:
            cutoff = getattr(mw.col.sched, "dayCutoff", None)
        if cutoff:
            return datetime.fromtimestamp(int(cutoff) - 86400).strftime("%Y%m%d")
        rollover = max(0, min(23, int(mw.col.conf.get("rollover", 4))))
        return (datetime.now() - timedelta(hours=rollover)).strftime("%Y%m%d")
    except Exception:
        return date.today().strftime("%Y%m%d")


PlanItemState = Literal["Not Started", "Running", "Paused", "Done"]

class PlanItemConfig(TypedDict):
    target_seconds: int

class PlanItemStatus(TypedDict):
    state: PlanItemState
    elapsed_seconds: float
    start_timestamp: Optional[float]

class LearningPlanManager:
    """
    Manages the *runtime status* (timers, progress) for the daily learning plan.
    Reads the plan *configuration* (subjects, target times) from a dedicated JSON file.
    """

    DATE_FORMAT = "%Y%m%d"

    def __init__(self, config_json_path: Optional[str]):
        """
        Initializes the status manager.

        :param config_json_path: Full path to the study_plan_config.json file.
        """
        self._config_json_path = config_json_path
        self._status: Dict[str, PlanItemStatus] = {}
        self._config_cache_key = None
        self._config_cache: Dict[str, Dict[str, PlanItemConfig]] = {}

        print(f"{ADDON_NAME_LP}: Initializing Status Manager...")
        if not self._config_json_path:
            print(f"{ADDON_NAME_LP}: ERROR - Configuration JSON path not provided during initialization.")
        else:
            self._initialize_status_for_today()
        print(f"{ADDON_NAME_LP}: Status initialized for today. Subjects: {list(self._status.keys())}")

    def _default_status(self) -> PlanItemStatus:
        """Returns the default status for a new or reset item."""
        return { "state": "Not Started", "elapsed_seconds": 0.0, "start_timestamp": None }

    def _read_config_file(self) -> Dict[str, Dict[str, PlanItemConfig]]:
        """Reads the entire configuration from the JSON file."""
        if not self._config_json_path or not os.path.exists(self._config_json_path):
            self._config_cache_key = None
            self._config_cache = {}
            return {}
        try:
            stat = os.stat(self._config_json_path)
            cache_key = (stat.st_mtime_ns, stat.st_size)
            if cache_key == self._config_cache_key:
                return self._config_cache
            with open(self._config_json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                print(f"{ADDON_NAME_LP}: WARNING - Invalid format in JSON config file (expected dict). Returning empty.")
                return {}
            self._config_cache_key = cache_key
            self._config_cache = data
            return data
        except json.JSONDecodeError as e:
            print(f"{ADDON_NAME_LP}: ERROR decoding JSON config file '{self._config_json_path}': {e}")
            return {}
        except Exception as e:
            print(f"{ADDON_NAME_LP}: ERROR reading JSON config file '{self._config_json_path}': {e}")
            traceback.print_exc()
            return {}

    def _get_config_for_day(self, date_str: str) -> Dict[str, PlanItemConfig]:
        """Reads the config file and returns the plan for a specific date string.

        Defensive: the file may contain hand-edited or imported data with an
        unexpected shape. Non-dict day values / subject configs are skipped and
        target_seconds is coerced to a number, so downstream code (widgets,
        timers) can never crash on malformed config data.
        """
        full_config = self._read_config_file()
        day_config = full_config.get(date_str, {})
        if not isinstance(day_config, dict):
            print(f"{ADDON_NAME_LP}: WARNING - Plan for {date_str} has invalid format ({type(day_config).__name__}), ignoring it.")
            return {}
        clean: Dict[str, PlanItemConfig] = {}
        for subject, cfg in day_config.items():
            if not isinstance(cfg, dict):
                print(f"{ADDON_NAME_LP}: WARNING - Skipping subject '{subject}' on {date_str}: config must be an object, got {type(cfg).__name__}.")
                continue
            target = cfg.get("target_seconds", 0)
            if isinstance(target, str):
                try: target = float(target)
                except ValueError: target = 0
            if (isinstance(target, bool) or not isinstance(target, (int, float))
                    or target <= 0 or target > 86400):
                continue
            cfg = dict(cfg)
            cfg["target_seconds"] = int(target)
            subject_name = str(subject).strip()[:120]
            if subject_name:
                clean[subject_name] = cfg
        return clean

    def _initialize_status_for_today(self):
        """Initializes the status dict based on the plan for *today* read from the JSON file."""
        if not self._config_json_path:
             print(f"{ADDON_NAME_LP}: Cannot initialize status, config path missing.")
             self._status = {}
             return

        today_str = _anki_today_key()
        print(f"{ADDON_NAME_LP}: Initializing status for date: {today_str} from JSON: {self._config_json_path}")

        todays_plan_config = self._get_config_for_day(today_str)
        print(f"{ADDON_NAME_LP}: Config read for today: {todays_plan_config}")

        new_status: Dict[str, PlanItemStatus] = {}
        for subject in todays_plan_config.keys():
            print(f"{ADDON_NAME_LP}:   -> Setting default status for subject: {subject}")
            new_status[subject] = self._default_status()

        self._status = new_status
        print(f"{ADDON_NAME_LP}: Status initialized for {len(self._status)} subjects today. Status keys: {list(self._status.keys())}")

    def get_plan_for_display(self) -> List[Dict]:
        """
        Prepares the learning plan data *for the current day* for display.
        Reads the configuration from the JSON file and merges it with the current runtime status.
        """
        if not self._config_json_path:
             print(f"{ADDON_NAME_LP} WARN: Cannot get plan for display, config path missing.")
             return []

        today_str = _anki_today_key()
        

        todays_plan_config = self._get_config_for_day(today_str)
        
        display_list = []
        sorted_subjects = sorted(todays_plan_config.keys())

        for subject in sorted_subjects:
            config = todays_plan_config.get(subject)
            status = self._status.get(subject)

            if not config:
                 continue

            target_seconds = config.get("target_seconds", 0)

            if not status:
                 status = self._default_status()

            current_elapsed = status["elapsed_seconds"]
            if status["state"] == "Running" and status["start_timestamp"]:
                 try:
                    max_reasonable_elapsed_since_start = 24 * 3600
                    elapsed_since_start = min(time.time() - status["start_timestamp"], max_reasonable_elapsed_since_start)
                    if elapsed_since_start > 0:
                        current_elapsed += elapsed_since_start
                 except TypeError:
                      print(f"{ADDON_NAME_LP}: WARN - TypeError calculating elapsed time for '{subject}'. Start timestamp might be None.")

            effective_state = status["state"]
            if effective_state != "Done" and target_seconds > 0 and current_elapsed >= target_seconds:
                effective_state = "Done"
                current_elapsed = float(target_seconds)
                if status["state"] != "Done":
                    self._update_subject_status(subject, {
                        "state": "Done",
                        "elapsed_seconds": current_elapsed,
                        "start_timestamp": None
                    })

            item_to_display = {
                "subject": subject,
                "target_seconds": target_seconds,
                "state": effective_state,
                "elapsed_seconds": current_elapsed,
                "start_timestamp": status["start_timestamp"]
            }
            display_list.append(item_to_display)
        
        return display_list

    def _update_subject_status(self, subject: str, updates: Dict):
        """Updates the in-memory status for a given subject."""
        if subject not in self._status:
            print(f"{ADDON_NAME_LP}: WARN - Subject '{subject}' not found in today's status during update. Initializing default.")
            self._status[subject] = self._default_status()

        current_status = self._status[subject]
        new_status_data = current_status.copy()
        new_status_data.update(updates)

        if "elapsed_seconds" in new_status_data:
            try:
                new_status_data["elapsed_seconds"] = float(new_status_data["elapsed_seconds"])
            except (ValueError, TypeError):
                print(f"{ADDON_NAME_LP}: ERROR converting elapsed_seconds to float for '{subject}'. Keeping old value.")
                new_status_data["elapsed_seconds"] = current_status["elapsed_seconds"]

        self._status[subject] = new_status_data

    def start_timer(self, subject: str):
        """Starts the timer for a subject by updating its status."""
        today_str = _anki_today_key()
        todays_plan_config = self._get_config_for_day(today_str)
        if subject not in todays_plan_config:
            print(f"{ADDON_NAME_LP}: ERROR - Cannot start timer for subject '{subject}', not in today's plan (JSON).")
            tooltip(_("Cannot start timer: '{}' not planned for today.").format(subject))
            return

        status = self._status.get(subject, self._default_status())
        if status["state"] not in ["Done", "Running"]:
            print(f"{ADDON_NAME_LP}: Starting timer for '{subject}' (Today)")
            self._update_subject_status(subject, {"state": "Running", "start_timestamp": time.time()})
        elif status["state"] == "Done":
             tooltip(_("'{}' is already completed.").format(subject))
        elif status["state"] == "Running":
             tooltip(_("Timer for '{}' is already running.").format(subject))


    def pause_timer(self, subject: str):
        """Pauses the timer for a subject by updating its status."""
        today_str = _anki_today_key()
        todays_plan_config = self._get_config_for_day(today_str)
        if subject not in todays_plan_config:
            print(f"{ADDON_NAME_LP}: ERROR - Cannot pause timer for subject '{subject}', not in today's plan (JSON).")
            tooltip(_("Cannot pause timer: '{}' not planned for today.").format(subject))
            return

        status = self._status.get(subject)
        if not status:
            print(f"{ADDON_NAME_LP}: ERROR - Cannot pause timer for subject '{subject}', status not found.")
            tooltip(_("Error: Status for '{}' not found.").format(subject))
            return

        if status["state"] == "Running" and status["start_timestamp"]:
            print(f"{ADDON_NAME_LP}: Pausing timer for '{subject}' (Today)")
            elapsed_since_start = time.time() - status["start_timestamp"]
            new_total_elapsed = status["elapsed_seconds"] + max(0, elapsed_since_start)
            target_seconds = todays_plan_config[subject].get("target_seconds", 0)
            new_state: PlanItemState = "Paused"
            if target_seconds > 0 and new_total_elapsed >= target_seconds:
                new_state = "Done"
                new_total_elapsed = float(target_seconds)
                print(f"{ADDON_NAME_LP}: Subject '{subject}' marked as Done upon pausing (Today).")

            self._update_subject_status(subject, {
                "state": new_state,
                "elapsed_seconds": new_total_elapsed,
                "start_timestamp": None
            })
        elif status["state"] == "Paused":
            tooltip(_("Timer for '{}' is already paused.").format(subject))
        elif status["state"] == "Done":
            tooltip(_("'{}' is already completed.").format(subject))
        else:
            tooltip(_("Timer for '{}' has not been started yet.").format(subject))


    def mark_done(self, subject: str):
         """Marks a subject as done manually."""
         today_str = _anki_today_key()
         todays_plan_config = self._get_config_for_day(today_str)
         if subject not in todays_plan_config:
             print(f"{ADDON_NAME_LP}: ERROR - Cannot mark done subject '{subject}', not in today's plan (JSON).")
             tooltip(_("Cannot mark done: '{}' not planned for today.").format(subject))
             return

         status = self._status.get(subject, self._default_status())
         if status["state"] != "Done":
             print(f"{ADDON_NAME_LP}: Marking '{subject}' as done manually (Today).")
             target_seconds = todays_plan_config[subject].get("target_seconds", 0)
             self._update_subject_status(subject, {
                 "state": "Done",
                 "elapsed_seconds": float(target_seconds),
                 "start_timestamp": None
             })
         else:
             tooltip(_("'{}' is already marked as done.").format(subject))

    def set_subject_done(self, subject: str, done: bool):
        """Set or clear the completed state for one subject in today's plan."""
        today_str = _anki_today_key()
        todays_plan_config = self._get_config_for_day(today_str)
        if subject not in todays_plan_config:
            tooltip(_("Cannot mark done: '{}' not planned for today.").format(subject))
            return
        if done:
            target_seconds = todays_plan_config[subject].get("target_seconds", 0)
            self._update_subject_status(subject, {
                "state": "Done",
                "elapsed_seconds": float(target_seconds),
                "start_timestamp": None,
            })
        else:
            self._update_subject_status(subject, self._default_status())


    def reset_plan_status(self, refresh: bool = True):
        """Resets the status *only for today's planned items* based on the JSON config."""
        print(f"{ADDON_NAME_LP}: Resetting status for today's plan items (reading from JSON).")
        self._initialize_status_for_today()
        if refresh and hasattr(mw, 'gamification_manager') and mw.gamification_manager:
             mw.gamification_manager._force_refresh("lpm_reset_plan_status")

    # ── Study Plan 2.0: Daily Focus Habits & Auto Deck Rhythm ──────────────────
    def _focus_json_path(self) -> Optional[str]:
        if self._config_json_path:
            return os.path.join(os.path.dirname(self._config_json_path), "daily_focus.json")
        try:
            if mw and getattr(mw, "pm", None) and mw.pm.profileFolder():
                return os.path.join(mw.pm.profileFolder(), "SynapsePro_Data", "daily_focus.json")
        except Exception:
            pass
        return None

    def _load_focus_data(self) -> Dict[str, Any]:
        path = self._focus_json_path()
        if not path or not os.path.isfile(path):
            return {"habits": []}
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict) and isinstance(raw.get("habits"), list):
                return {"habits": [h for h in raw["habits"] if isinstance(h, dict)]}
        except Exception as exc:
            print(f"{ADDON_NAME_LP}: failed reading daily_focus.json: {exc}")
        return {"habits": []}

    def _save_focus_data(self, data: Dict[str, Any]) -> None:
        path = self._focus_json_path()
        if not path:
            return
        tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception as exc:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            print(f"{ADDON_NAME_LP}: failed saving daily_focus.json: {exc}")

    @staticmethod
    def _compute_habit_streak(done_dates: List[str], today_key: str) -> int:
        if not done_dates:
            return 0
        done_set = {str(d) for d in done_dates if d}
        try:
            cur = datetime.strptime(today_key, "%Y%m%d").date()
        except Exception:
            cur = date.today()
        if cur.strftime("%Y%m%d") not in done_set:
            cur = cur - timedelta(days=1)
        streak = 0
        while cur.strftime("%Y%m%d") in done_set:
            streak += 1
            cur = cur - timedelta(days=1)
        return streak

    def add_focus_item(self, title: str, repeat: bool = True) -> Optional[Dict[str, Any]]:
        clean = str(title or "").strip()[:80]
        if not clean:
            return None
        today_key = _anki_today_key()
        data = self._load_focus_data()
        item: Dict[str, Any] = {
            "id": "h_" + uuid.uuid4().hex[:10],
            "title": clean,
            "repeat": bool(repeat),
            "created_date": today_key,
            "done_dates": [],
        }
        data["habits"].append(item)
        self._save_focus_data(data)
        return item

    def toggle_focus_item(self, item_id: str) -> Optional[bool]:
        today_key = _anki_today_key()
        data = self._load_focus_data()
        for item in data["habits"]:
            if item.get("id") == item_id:
                dates = [str(d) for d in (item.get("done_dates") or []) if d]
                if today_key in dates:
                    dates = [d for d in dates if d != today_key]
                    completed = False
                else:
                    dates.append(today_key)
                    dates = sorted(set(dates))[-90:]
                    completed = True
                item["done_dates"] = dates
                self._save_focus_data(data)
                return completed
        return None

    def delete_focus_item(self, item_id: str) -> bool:
        data = self._load_focus_data()
        before = len(data["habits"])
        data["habits"] = [h for h in data["habits"] if h.get("id") != item_id]
        if len(data["habits"]) != before:
            self._save_focus_data(data)
            return True
        return False

    def get_today_deck_rhythm(self, limit: int = 4) -> Tuple[List[Dict[str, Any]], int, int]:
        """Collect live per-top-level-deck progress and real study minutes from Anki."""
        if mw is None or getattr(mw, "col", None) is None:
            return [], 0, 0
        col = mw.col
        try:
            cutoff = getattr(col.sched, "day_cutoff", None)
            if cutoff is None:
                cutoff = getattr(col.sched, "dayCutoff", None)
            yesterday_ms = (int(cutoff) - 86400) * 1000 if cutoff else (int(time.time()) - 86400) * 1000

            rev_rows = col.db.all(
                "select cards.did, count(distinct revlog.cid), count(*), coalesce(sum(revlog.time), 0) "
                "from revlog inner join cards on revlog.cid = cards.id "
                "where revlog.id > ? group by cards.did",
                yesterday_ms,
            )
            by_did: Dict[int, Tuple[int, int, int]] = {}
            total_revs = 0
            total_ms = 0
            for did, uniq_cards, reps, ms in rev_rows:
                d_id = int(did)
                u_cnt = int(uniq_cards or 0)
                r_cnt = int(reps or 0)
                m_cnt = int(ms or 0)
                by_did[d_id] = (u_cnt, r_cnt, m_cnt)
                total_revs += r_cnt
                total_ms += m_cnt

            tree = col.sched.deck_due_tree()
            top_nodes = list(getattr(tree, "children", []) or [])

            def _collect_dids(node: Any) -> List[int]:
                d_id = int(getattr(node, "deck_id", 0) or 0)
                out = [d_id] if d_id else []
                for ch in getattr(node, "children", []) or []:
                    out.extend(_collect_dids(ch))
                return out

            decks_out: List[Dict[str, Any]] = []
            for top in top_nodes:
                top_did = int(getattr(top, "deck_id", 0) or 0)
                if not top_did:
                    continue
                d_info = col.decks.get(top_did)
                if isinstance(d_info, dict) and d_info.get("dyn"):
                    continue
                remaining = (
                    int(getattr(top, "review_count", 0) or 0)
                    + int(getattr(top, "learn_count", 0) or 0)
                    + int(getattr(top, "new_count", 0) or 0)
                )
                sub_dids = _collect_dids(top)
                reviewed_cards = sum(by_did.get(d, (0, 0, 0))[0] for d in sub_dids)
                study_ms = sum(by_did.get(d, (0, 0, 0))[2] for d in sub_dids)
                if reviewed_cards == 0 and remaining == 0:
                    continue
                all_done = remaining == 0 and reviewed_cards > 0
                if all_done:
                    pct = 100
                elif reviewed_cards <= 0:
                    pct = 0
                else:
                    pct = max(4, min(99, round(100 * reviewed_cards / max(1, reviewed_cards + remaining))))
                minutes = round(study_ms / 60000)
                decks_out.append({
                    "did": top_did,
                    "name": str(getattr(top, "name", "") or "Deck"),
                    "reviewed_today": reviewed_cards,
                    "remaining_today": remaining,
                    "minutes_today": minutes,
                    "study_ms": study_ms,
                    "progress_pct": pct,
                    "all_done": all_done,
                })

            decks_out.sort(
                key=lambda x: (
                    1 if (x["reviewed_today"] > 0 or x["study_ms"] > 0) else 0,
                    x["study_ms"] + x["reviewed_today"] * 5000 + x["remaining_today"] * 500,
                ),
                reverse=True,
            )
            return decks_out[: max(1, limit)], round(total_ms / 60000), total_revs
        except Exception as exc:
            print(f"{ADDON_NAME_LP}: deck rhythm query failed: {exc}")
            return [], 0, 0

    def get_upgraded_plan_state(self) -> Dict[str, Any]:
        today_key = _anki_today_key()
        decks, total_minutes, total_reviews = self.get_today_deck_rhythm(limit=4)
        focus_raw = self._load_focus_data()
        habits_out: List[Dict[str, Any]] = []
        done_habits = 0
        for item in focus_raw.get("habits", []):
            repeat = bool(item.get("repeat", True))
            created = str(item.get("created_date", "") or "")
            done_dates = [str(d) for d in (item.get("done_dates") or []) if d]
            done_today = today_key in done_dates
            if not repeat and created != today_key and done_dates:
                continue
            if done_today:
                done_habits += 1
            habits_out.append({
                "id": str(item.get("id", "")),
                "title": str(item.get("title", "")),
                "repeat": repeat,
                "done_today": done_today,
                "streak": self._compute_habit_streak(done_dates, today_key),
            })

        dated_items = self.get_plan_for_display()
        return {
            "today_key": today_key,
            "decks": decks,
            "habits": habits_out,
            "dated_items": dated_items,
            "summary": {
                "minutes": total_minutes,
                "reviews": total_reviews,
                "done_habits": done_habits,
                "total_habits": len(habits_out),
            },
        }
