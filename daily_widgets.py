# -*- coding: utf-8 -*-

import os
import re
import html
import hashlib
import math
import base64
import traceback
from datetime import date, datetime, timedelta
import time
from functools import lru_cache
from typing import Dict, List, Optional
import json

from aqt import mw

from .locales import _, get_effective_language

# --- Night Mode Detection ---
is_night_mode = False
try:
    if mw and mw.pm.night_mode():
        is_night_mode = True
except Exception:
    pass


def _is_night_mode() -> bool:
    try:
        if mw and getattr(mw, "pm", None):
            return bool(mw.pm.night_mode())
    except Exception:
        pass
    return bool(is_night_mode)

try:
    from .theme import palette as _palette, FONT_FAMILY as _FONT_FAMILY
except ImportError:
    def _palette(night): return {"blue": "#0071D3", "blue_bright": "#40A5FF" if night else "#007AFF"}  # type: ignore
    _FONT_FAMILY = "sans-serif"

# --- Import LearningPlanManager ---
try:
    from .learning_plan import LearningPlanManager
except ImportError:
    LearningPlanManager = object

# --- Translation Function ---
# NOTE on fact translations:
# The MEDICAL_FACTS / LAW_FACTS / GENERAL_FACTS / COUNTRY_FACTS dicts keep
# their English text as-is. The _() wrapper is applied at the READ site
# inside ``generate_fact_widget`` so that live language switches actually
# take effect on the next render. Wrapping the dict literals directly with
# _() would freeze the translations at module-import time and break the
# live-update contract for the fact widget.
try:
    from .locales import _
except ImportError:
    def _(text): return text  # safety fallback

# --- Debug offset (days) ---
_debug_day_offset = 0

# --- Konstanten & Konfiguration ---
PLAN_WIDGET_FLEX_GROW = "1"
PLAN_WIDGET_FLEX_SHRINK = "1"
PLAN_WIDGET_FLEX_BASIS = "280px"
PLAN_WIDGET_MAX_WIDTH = "350px"

FACT_WIDGET_FLEX_GROW = "2"
FACT_WIDGET_FLEX_SHRINK = "1"
FACT_WIDGET_FLEX_BASIS = "450px"
FACT_WIDGET_MAX_WIDTH = "600px"

PLAN_TEXT_COLOR = "white"
PLAN_COLOR_ADJUST_STEP = 15
PLAN_ROW_DONE_COLOR = "#6ABE57"
PLAN_ROW_PAUSED_COLOR = "#9A9A9A"

FACT_IMAGE_SUBFOLDER = "images"
IMAGE_MIME_TYPE = "image/png"


@lru_cache(maxsize=8)
def _image_data_uri(path: str, mtime_ns: int, size: int) -> str:
    """Return a small LRU-cached data URI for dashboard fact images.

    mtime/size are part of the key so an add-on update cannot leave a replaced
    image stale. The bounded cache prevents browsing debug facts from retaining
    the whole image library in memory.
    """
    del mtime_ns, size  # cache-key inputs; reading uses the validated path
    with open(path, "rb") as image_file:
        return (
            f"data:{IMAGE_MIME_TYPE};base64,"
            f"{base64.b64encode(image_file.read()).decode('utf-8')}"
        )
DAILY_WIDGETS_GAP = "15px"
DAILY_WIDGETS_MARGIN_BOTTOM = "12px"
DAILY_WIDGETS_MAX_WIDTH = "940px"

# --- Medizinische Fakten Liste ---
MEDICAL_FACTS = [
    {"text": "Did you know? Your brain consumes a significant amount of energy, about 20% of your body's total supply, despite only accounting for roughly 2% of your total body weight.", "image": "brain_energy.png"},
    {"text": "It's astounding: If you lined up all ~25 trillion erythrocytes (red blood cells) in your body end-to-end, they would form a chain long enough to circle the entire Earth four times at the equator!", "image": "erythrocyte_chain.png"},
    {"text": "Technically, you perceive sound with your brain, not directly with your ears. Your ears simply act as sophisticated collectors, converting sound waves into signals the brain interprets.", "image": "brain_hearing.png"},
    {"text": "Unique within the body, the cornea lacks its own blood supply. Instead, this transparent eye layer gets the oxygen it needs directly from the surrounding air.", "image": "cornea_oxygen.png"},
    {"text": "Your skeleton isn't static! Bones are constantly undergoing a process of breakdown and rebuilding, leading to a complete skeletal renewal approximately every 10 years.", "image": "bone_renewal.png"},
    {"text": "The power of the mind: The placebo effect can be so potent that treatments sometimes still work even when patients are fully aware they're receiving a placebo.", "image": "placebo_effect.png"},
    {"text": "Contrary to popular belief, human blood is never actually blue. It only appears bluish through the skin because of how different wavelengths of light penetrate and reflect off tissues.", "image": "blood_color.png"},
    {"text": "Those wrinkly fingers after a bath aren't just from water absorption! It's an active nervous system response, possibly evolved to improve grip on wet surfaces.", "image": "wrinkled_fingers.png"},
    {"text": "Your gut contains its own complex 'brain,' the enteric nervous system. This extensive network boasts over 100 million neurons, managing digestion largely independently.", "image": "gut_brain.png"},
    {"text": "The sheer complexity of the human brain is staggering: It contains more connections (synapses) between neurons than there are estimated stars in the entire Milky Way galaxy.", "image": "brain_synapses.png"},
    {"text": "During moments of intense fear, your body initiates the 'fight or flight' response, strategically redirecting blood flow away from non-essential areas and towards your major muscles.", "image": "fight_or_flight.png"},
    {"text": "A good laugh is like natural medicine! Laughter can actually increase your pain tolerance by triggering the release of endorphins, the body's natural feel-good chemicals, in the brain.", "image": "laughter_pain.png"},
    {"text": "Despite its widespread use in medicine for decades, the precise mechanisms of how general anesthesia works to induce unconsciousness remain surprisingly not fully understood by science.", "image": "anesthesia_mystery.png"},
    {"text": "Those tiny bumps on your skin? Goosebumps are a fascinating evolutionary leftover, a reflex inherited from our hairier ancestors used to raise fur for insulation or intimidation.", "image": "goosebumps_reflex.png"},
    {"text": "You're vastly outnumbered inside! Your gut microbiome hosts more individual bacterial cells than there are human cells comprising your entire body, playing vital roles in overall health.", "image": "gut_bacteria.png"},
    {"text": "A rare condition known as Superior Canal Dehiscence Syndrome allows some individuals to actually hear internal body sounds, such as their own eyeballs moving within their sockets.", "image": "eyeball_hearing.png"},
    {"text": "Why do we yawn? One leading theory suggests yawning might function as a natural thermostat, helping to cool down an overheating brain by increasing blood flow and air intake.", "image": "yawning_brain_cool.png"},
    {"text": "There's a physiological basis for connection: Studies show that when people hold hands or gaze into each other's eyes for a period, their heartbeats can actually synchronize.", "image": "heartbeat_sync.png"},
    {"text": "Over an average lifetime, you'll shed approximately 40 pounds (around 18kg) of dead skin cells. Much of the common household dust is actually composed of this sloughed-off skin.", "image": "skin_shedding.png"},
    {"text": "The brain's internal body map is powerful: Phantom limb sensations or even pain can occur in individuals born without that specific limb, demonstrating the map's innate nature.", "image": "phantom_limb.png"},
    {"text": "The liver possesses an incredible regenerative capacity. It's capable of regrowing back to its full, original size even if only 25% of the healthy tissue remains after damage or surgery.", "image": "liver_regrowth.png"},
    {"text": "Believe it or not, humans actually emit a faint glow through natural bioluminescence! However, this light is approximately 1,000 times weaker than what the unaided human eye is capable of detecting.", "image": "human_glow.png"},
    {"text": "You experience a slight height change daily! You're typically taller just after waking up because the cartilage discs in your spine gradually compress under gravity throughout the day.", "image": "spine_compression.png"},
    {"text": "Fibrodysplasia Ossificans Progressiva, sometimes called 'Stone Man Syndrome,' is an extremely rare genetic condition where injured muscle and connective tissue gradually ossify, turning into solid bone over time.", "image": "stone_man_syndrome.png"}
]

# --- Jura Fakten Liste ---
LAW_FACTS = [
    {"text": "The word 'lawyer' comes from the Middle English 'lawe,' meaning 'that which is laid down,' highlighting how laws were seen as fixed foundations of society.", "image": "lawyer_etymology.png"},
    {"text": "The first-year law curriculum is notoriously intense; it's designed less to teach content and more to train the mind to 'think like a lawyer.'", "image": "think_like_a_lawyer.png"},
    {"text": "Some students experience 'law school syndrome' — jokingly believing they have every legal condition they study, similar to medical student syndrome.", "image": "law_school_syndrome.png"},
    {"text": "Legal language, often mocked for being confusing, is intentionally precise, as small word choices can completely change a statute's interpretation.", "image": "legal_language_precision.png"},
    {"text": "The scales of justice, a symbol recognized globally, date back to ancient Egypt, representing the weighing of truth and fairness before the gods.", "image": "scales_of_justice.png"},
    {"text": "The adversarial system, where two sides argue before a neutral judge, is based on the belief that truth emerges from conflict, not harmony.", "image": "adversarial_system.png"},
    {"text": "In legal philosophy, a core debate exists between natural law (law based on morality) and legal positivism (law based on human-made rules).", "image": "natural_law_positivism.png"},
    {"text": "The phrase 'ignorance of the law is no excuse' exists in most legal systems, even though no one can possibly know all the laws that apply to them.", "image": "ignorance_no_excuse.png"},
    {"text": "Many of the world's influential legal systems, from civil law to common law, ultimately trace their roots back to Roman law.", "image": "roman_law_roots.png"},
    {"text": "The Latin phrases still used in modern law—like habeas corpus or mens rea—survive from medieval times, when Latin was the universal language of educated discourse.", "image": "latin_in_law.png"},
    {"text": "The first recorded 'law school' dates back to ancient Rome around 450 BCE, when the Twelve Tables were taught as the foundation of Roman law.", "image": "roman_law_school.png"},
    {"text": "Most legal disputes never reach a courtroom; the vast majority are settled privately through negotiation or mediation.", "image": "private_settlement.png"},
    {"text": "There's a famous saying in legal circles: 'Hard cases make bad law,' meaning emotionally charged cases often lead to poor general rules.", "image": "hard_cases_bad_law.png"},
    {"text": "In France, it is illegal to name a pig 'Napoleon' out of respect for the famous emperor.", "image": "napoleon_pig_law.png"},
    {"text": "In Samoa, it's illegal to forget your wife's birthday—a law meant to protect marital harmony.", "image": "samoa_birthday_law.png"},
    {"text": "The United States has more lawyers than any other country—roughly 1.3 million—which means about one lawyer for every 240 people.", "image": "usa_lawyer_count.png"},
    {"text": "In ancient Greece, lawyers didn't exist; citizens had to represent themselves in court, though they could hire speechwriters to craft their arguments.", "image": "ancient_greece_law.png"},
    {"text": "International law technically lacks a global 'police force'; compliance depends largely on mutual agreement and political pressure.", "image": "international_law.png"},
    {"text": "Lawyers are sometimes called 'professional pessimists,' as their job is to imagine every possible way something could go wrong to protect their clients.", "image": "professional_pessimist.png"},
    {"text": "The correct answer to almost any complex legal question is: 'It depends.'", "image": "it_depends.png"},
    {"text": "Many famous revolutions, from the American to the French, began not with weapons but with legal arguments about rights and legitimacy.", "image": "legal_revolutions.png"},
    {"text": "The phrase 'law and order' is misleading—in reality, law often creates conflict before it restores order, since every rule can be challenged or reinterpreted.", "image": "law_conflict_order.png"},
    {"text": "Law students often spend more time reading cases than attending lectures—a single case can run dozens of pages, filled with historical reasoning.", "image": "case_law_reading.png"},
    {"text": "In South Korea, law students may study for up to 20 hours a day before bar exams, preparing for years before even sitting the test.", "image": "south_korea_bar_exam.png"},
    {"text": "The shortest U.S. Supreme Court decision ever written contained only one word: 'Affirmed.' It meant the lower court's decision stood.", "image": "shortest_scotus_decision.png"},
    {"text": "In China, law students must study Marxist legal theory as part of their curriculum, as it is a foundation for the country's legal philosophy.", "image": "china_marxist_law.png"}
]

# --- Allgemeine Fakten Liste ---
GENERAL_FACTS = [
    {"text": "If you could remove all the empty space inside atoms, the entire human race would fit into a sugar cube.", "image": "sugar_cube_humanity.png"},
    {"text": "Sloths can hold their breath longer than dolphins — up to 40 minutes — by slowing their heart rate.", "image": "sloth_breath.png"},
    {"text": "The average cloud weighs around one million pounds, but floats because the air below it is even heavier.", "image": "cloud_weight.png"},
    {"text": "There are more trees on Earth than stars in the Milky Way — roughly three trillion versus 100–400 billion.", "image": "trees_vs_stars.png"},
    {"text": "A single strand of spider silk, if scaled up to the thickness of a pencil, could stop a passenger plane in flight.", "image": "spider_silk_plane.png"},
    {"text": "In Antarctica, there's a waterfall that runs red as blood — it's actually caused by oxidized iron in saltwater.", "image": "blood_falls_antarctica.png"},
    {"text": "Time passes slightly faster at your head than at your feet — thanks to Einstein's theory of relativity and gravity's effect on time.", "image": "time_relativity.png"},
    {"text": "Bananas are berries, but strawberries aren't — botanically speaking.", "image": "banana_berry.png"},
    {"text": "Wombat poop is cube-shaped, so it doesn't roll away and can be used to mark territory.", "image": "wombat_cube_poop.png"},
    {"text": "Octopuses have three hearts and blue blood; two hearts pump to the gills, one to the rest of the body.", "image": "octopus_hearts.png"},
    {"text": "Cleopatra lived closer in time to the invention of the iPhone than to the construction of the Great Pyramid.", "image": "cleopatra_iphone.png"},
    {"text": "There are more possible ways to shuffle a deck of cards than there are atoms on Earth.", "image": "card_shuffle.png"},
    {"text": "Sharks existed before trees did — by about 50 million years.", "image": "shark_before_trees.png"},
    {"text": "In theory, if you could fold a piece of paper 42 times, it would reach the Moon.", "image": "paper_fold_moon.png"},
    {"text": "The Eiffel Tower grows taller in summer; heat expands the metal by about 15 centimeters.", "image": "eiffel_tower_summer.png"},
    {"text": "Honey never spoils — archaeologists have found 3,000-year-old honey that's still edible.", "image": "honey_never_spoils.png"},
    {"text": "A day on Venus is longer than a year on Venus — it rotates so slowly that it spins once per orbit.", "image": "venus_day_year.png"},
    {"text": "The fingerprints of koalas are so similar to humans' that they've confused crime scene investigators.", "image": "koala_fingerprint.png"},
    {"text": "You can't hum while holding your nose closed — try it, it's impossible.", "image": "hum_nose.png"},
    {"text": "Some turtles can breathe through their rear ends during hibernation — it's called cloacal respiration.", "image": "turtle_breathe_rear.png"},
    {"text": "There's enough DNA in your body to stretch from the Sun to Pluto and back — 17 times.", "image": "dna_stretch.png"},
    {"text": "A teaspoon of neutron star material would weigh about six billion tons.", "image": "neutron_star_weight.png"},
    {"text": "The shortest war in history was between Britain and Zanzibar in 1896 — it lasted 38 minutes.", "image": "shortest_war.png"},
    {"text": "Cows have best friends and get stressed when they're separated.", "image": "cow_friends.png"},
    {"text": "Space smells like seared steak — astronauts report the odor comes from dying stars and cosmic dust.", "image": "space_smell.png"}
]

# --- Countries / Sprachen Fakten Liste ---
COUNTRY_FACTS = [
    {"text": "Did you know? Papua New Guinea is the most linguistically diverse country on Earth. With over 800 indigenous languages, it houses roughly 12% of the world's languages despite its small population.", "image": "png_languages.png"},
    {"text": "A musical masterpiece: South Africa's national anthem is globally unique. Its lyrics seamlessly switch between five of the country's twelve official languages: Xhosa, Zulu, Sesotho, Afrikaans, and English.", "image": "south_africa_anthem.png"},
    {"text": "A touch of antiquity: Because Latin is the official language of the Catholic Church, Vatican City is the only country in the world offering ATMs with a Latin language interface.", "image": "vatican_atm_latin.png"},
    {"text": "A matter of perception: Historically, Japan used only one word ('ao') for both blue and green. Due to this linguistic quirk, Japanese traffic lights often illuminate in a distinct blue instead of green.", "image": "japan_blue_traffic_lights.png"},
    {"text": "A record holder for inclusion: Bolivia holds the world record for the most official languages. Alongside Spanish, the country's constitution recognizes a staggering 36 indigenous languages as completely equal.", "image": "bolivia_official_languages.png"},
    {"text": "A linguistic quirk: The Irish language (Gaeilge) has no direct words for 'yes' or 'no'. Instead, you answer by repeating the question's verb in either a positive or negative form.", "image": "irish_yes_no.png"},
    {"text": "An artificial alphabet: The Korean script, Hangul, didn't evolve naturally; it was invented in 1443. The letter shapes ingeniously mimic the anatomical positions of your tongue and lips when speaking.", "image": "hangul_invention.png"},
    {"text": "Whistling instead of speaking: On the Canary Island of La Gomera, locals communicate across vast valleys using 'Silbo Gomero'—a fully whistled version of Spanish that translates vowels and consonants into tones.", "image": "silbo_gomero_whistling.png"},
    {"text": "Absolute orientation: The Australian Aboriginal language Guugu Yimithirr lacks words for 'left' or 'right'. Speakers use only cardinal directions, giving them an incredibly precise internal compass from birth.", "image": "aboriginal_compass.png"},
    {"text": "Strict naming rules: In Iceland, you can't just pick any name for a child. A government Naming Committee strictly reviews new names to ensure they follow traditional Icelandic grammatical rules.", "image": "iceland_naming_committee.png"},
    {"text": "It's astounding: Mandarin Chinese doesn't use a standard alphabet, but rather thousands of individual characters. To fluently read a daily newspaper, you must memorize approximately 3,000 of these logograms.", "image": "chinese_characters.png"},
    {"text": "Historical irony: Despite being linguistic rivals today, French was actually the official language of the English royal court and nobility for nearly 300 years following the Norman Conquest in 1066.", "image": "french_english_court.png"},
    {"text": "Living in the present: The Finnish language completely lacks a grammatical future tense. Finns simply use the present tense for future events, relying entirely on conversational context to establish the timeframe.", "image": "finnish_no_future.png"},
    {"text": "Mind your punctuation: When writing a question in Greek, don't use a standard question mark. The official Greek question mark actually looks exactly like an English semicolon (;).", "image": "greek_question_mark.png"},
    {"text": "An absolute mystery: Euskara, spoken by the Basque people in Spain and France, is a language isolate. It has absolutely no known genealogical relationship to any other living language on Earth.", "image": "basque_language_isolate.png"},
    {"text": "A singing culture: In the Indian village of Kongthong, residents don't use regular names. Instead, every person is assigned a unique melody composed by their mother, which is whistled to call them.", "image": "india_whistling_village.png"},
    {"text": "A completely different worldview: The Pirahã people of the Brazilian Amazon speak a language entirely lacking words for exact numbers or specific colors, relying only on concepts like 'few' or 'many'.", "image": "piraha_numbers.png"},
    {"text": "A historical misunderstanding: The name 'Canada' stems from an explorer's mistake. He wrongly believed the Iroquoian word 'kanata'—which simply means 'village' or 'settlement'—was the specific name for the entire country.", "image": "canada_name_origin.png"},
    {"text": "A surprising greeting: The famous word 'Ciao', used today in Italian for both 'hello' and 'goodbye', originated in the Venetian dialect where it literally translated to 'I am your slave'.", "image": "ciao_etymology.png"},
    {"text": "Culture encoded in law: The Kingdom of Bhutan measures national success by 'Gross National Happiness' rather than GDP. This Buddhist-inspired concept is officially enshrined directly in the country's constitution.", "image": "bhutan_national_happiness.png"},
    {"text": "A cartographical tongue-twister: The Welsh village of 'Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch' holds the record for Europe's longest place name. It meticulously describes the precise geographic location of the local parish church.", "image": "wales_long_name.png"},
    {"text": "A mark of inclusion: In 2006, New Zealand became the very first country in the world to make its national sign language (NZSL) an official state language, alongside English and Māori.", "image": "nz_sign_language.png"},
    {"text": "Unique in typography: The letter 'ß' (Eszett) exists exclusively in written German. Interestingly, it isn't even used in German-speaking Switzerland, where writers consistently use a double 'ss' instead.", "image": "german_eszett.png"},
    {"text": "No federal official language: Despite having the world's largest Spanish-speaking population, Spanish isn't Mexico's federal official language. Instead, 68 indigenous languages are recognized as co-equal national languages alongside it.", "image": "mexico_no_official_language.png"},
    {"text": "Linguistic distance: Despite being in Central Europe, Hungarian belongs to the Uralic language family. Distantly related to Finnish, it is completely incomprehensible to all of Hungary's direct geographical neighbors.", "image": "hungarian_uralic_language.png"}
]


# --- Hilfsfunktionen ---
def get_base_widget_style() -> str:
    return "background-color: var(--stat-bg); border-radius:12px; text-align: left;"

def get_widget_title_style(margin_bottom="8px") -> str:
    return f"font-size:1.1em; font-weight:bold; color: var(--text-color); margin:0 0 {margin_bottom} 0; text-align: left;"

def adjust_hex_color(hex_color: str, amount: int) -> str:
    hex_color = hex_color.lstrip('#')
    if not re.match(r'^[0-9a-fA-F]{6}$', hex_color): return f"#{hex_color}"
    try:
        rgb = list(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
        new_rgb = [max(0, min(255, val + amount)) for val in rgb]
        return "#{:02x}{:02x}{:02x}".format(*new_rgb)
    except Exception as e:
        print(f"ERROR: Adjusting color '{hex_color}': {e}"); traceback.print_exc()
        return f"#{hex_color}"

def format_seconds(seconds: float) -> str:
    """Format seconds into human readable string for display."""
    seconds = int(seconds)
    if seconds < 60:
        return _("{} sec").format(seconds)
    minutes = seconds // 60
    if minutes < 60:
        return _("{} min").format(minutes)
    hours = minutes // 60
    remaining_minutes = minutes % 60
    if remaining_minutes == 0:
        return _("{} h").format(hours)
    else:
        return _("{} h {} min").format(hours, remaining_minutes)

# --- Widget generators ---

def generate_learning_plan_widget(
    plan_data: List[Dict],
    upgraded_state: Optional[Dict] = None,
) -> str:
    base_style = get_base_widget_style()
    main_title_style = get_widget_title_style(margin_bottom="0")
    zh = get_effective_language() == "zh"
    widget_title = "今日计划" if zh else "Daily Focus"
    try:
        today = date.today()
        if zh:
            wk = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")[today.weekday()]
            today_str = f"{today.strftime('%m.%d')} {wk}"
        else:
            today_str = today.strftime("%a %b %d")
    except Exception:
        today_str = date.today().strftime("%Y-%m-%d")

    state = upgraded_state if isinstance(upgraded_state, dict) else {}
    decks = list(state.get("decks") or [])
    habits = list(state.get("habits") or [])
    dated_items = list(state.get("dated_items")) if isinstance(state.get("dated_items"), list) else list(plan_data or [])
    summary = state.get("summary") or {}
    summary_min = int(summary.get("minutes", 0) or 0)
    summary_rev = int(summary.get("reviews", 0) or 0)

    # Pre-compute translated labels for legacy dated timer rows
    label_done = _("Done")
    label_paused = _("Paused")
    label_pause = _("Pause")
    label_resume = _("Resume")
    label_reset = _("Reset")
    label_cancel = _("Cancel")
    label_mark_done = _("Mark as done")
    label_timer_running = _("Timer is running")
    label_timer_paused = _("Timer is paused")
    label_subject_finished = _("Subject finished")
    label_modal_title = _("Study Plan Timer")
    label_finished_tpl = _("Finished learning %s!")

    def _js(value: str) -> str:
        return json.dumps(str(value), ensure_ascii=False).replace("</", "<\\/")

    try:
        profile_folder = mw.pm.profileFolder() if mw and mw.pm else "default"
        profile_scope = hashlib.sha256(profile_folder.encode("utf-8")).hexdigest()[:16]
    except Exception:
        profile_scope = "default"
    try:
        cutoff = getattr(mw.col.sched, "day_cutoff", None)
        if cutoff is None:
            cutoff = getattr(mw.col.sched, "dayCutoff", None)
        plan_day_key = datetime.fromtimestamp(int(cutoff) - 86400).date().isoformat()
    except Exception:
        plan_day_key = date.today().isoformat()

    summary_pill = ""
    if summary_rev > 0 or summary_min > 0:
        pill_txt = f"{summary_min}分 · {summary_rev}卡" if zh else f"{summary_min}m · {summary_rev}"
        summary_pill = f'<span class="sp2-sum-pill">{html.escape(pill_txt)}</span>'

    add_title = "添加每日习惯或今日重点" if zh else "Add daily habit or today focus"
    cal_title = "日历定时排期" if zh else "Calendar schedule"
    cal_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/>'
        '<line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>'
    )

    date_style = (
        "font-size: 0.8em; font-weight: 700; color: var(--plan-date-color); white-space: nowrap; "
        "padding: 2px 8px; border-radius: 999px; background: rgba(77, 138, 96, 0.11);"
    )
    header_style = "display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 13px 15px 8px 15px;"
    header_html = (
        f'<div class="plan-widget-header" style="{header_style}">'
        f'<div style="display:flex;align-items:center;gap:8px;min-width:0;">'
        f'<h5 style="{main_title_style}">{widget_title}</h5>'
        f'</div>'
        f'<div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">'
        f'<span class="plan-widget-date" style="{date_style}">{today_str}</span>'
        f'<button type="button" class="sp2-icon-btn" id="sp2-add-open" title="{add_title}" '
        f'onclick="window.__sp2ToggleComposer && window.__sp2ToggleComposer()">+</button>'
        f'<button type="button" class="sp2-icon-btn" title="{cal_title}" '
        f'onclick="window.pycmd && window.pycmd(\'pycmd:planFocus:openCalendar\')">{cal_svg}</button>'
        f'</div></div>'
    )

    placeholder_txt = "输入今日重点或每日微习惯..." if zh else "Add a daily habit or today focus..."
    lbl_daily = "每日" if zh else "Daily"
    lbl_today = "仅今日" if zh else "Today"
    lbl_add = "添加" if zh else "Add"
    composer_html = f'''
    <div id="sp2-composer" class="sp2-composer" style="display:none;">
        <input id="sp2-habit-input" type="text" maxlength="80" placeholder="{html.escape(placeholder_txt, quote=True)}"
               onkeydown="if(event.key==='Enter'){{event.preventDefault();window.__sp2SubmitHabit && window.__sp2SubmitHabit();}}">
        <button type="button" id="sp2-repeat-btn" class="sp2-chip-btn on" data-repeat="1"
                onclick="window.__sp2ToggleRepeat && window.__sp2ToggleRepeat()">{lbl_daily}</button>
        <button type="button" id="sp2-submit-btn" class="sp2-submit-btn"
                onclick="window.__sp2SubmitHabit && window.__sp2SubmitHabit()">{lbl_add}</button>
    </div>
    '''

    # Section A: Auto Anki Deck Rhythm
    decks_inner = ""
    if decks:
        deck_rows_parts = []
        for dk in decks:
            did = int(dk.get("did", 0) or 0)
            dname = html.escape(str(dk.get("name", "Deck")))
            rem = int(dk.get("remaining_today", 0) or 0)
            rev = int(dk.get("reviewed_today", 0) or 0)
            mins = int(dk.get("minutes_today", 0) or 0)
            pct = max(0, min(100, int(dk.get("progress_pct", 0) or 0)))
            all_done = bool(dk.get("all_done", False))
            if all_done:
                stat_txt = (f"✓ {mins}分" if mins > 0 else "✓ 已清完") if zh else (f"✓ {mins}m" if mins > 0 else "✓ Done")
                stat_cls = "sp2-deck-stat done"
            elif mins > 0 or rev > 0:
                stat_txt = (f"{mins}分 · 剩{rem}" if mins > 0 else f"已学{rev} · 剩{rem}") if zh else (f"{mins}m · {rem} left" if mins > 0 else f"{rev} done · {rem} left")
                stat_cls = "sp2-deck-stat active"
            else:
                stat_txt = f"待学 {rem}" if zh else f"{rem} due"
                stat_cls = "sp2-deck-stat"
            fill_cls = "sp2-bar-fill done" if all_done else "sp2-bar-fill"
            deck_rows_parts.append(
                f'<div class="sp2-deck-row" onclick="window.pycmd && window.pycmd(\'open:{did}\')">'
                f'<div class="sp2-deck-top">'
                f'<span class="sp2-deck-name">{dname}</span>'
                f'<span class="{stat_cls}">{html.escape(stat_txt)}</span>'
                f'</div>'
                f'<div class="sp2-bar-track"><div class="{fill_cls}" style="width:{pct}%;"></div></div>'
                f'</div>'
            )
        decks_cls = "sp2-decks sp2-decks--grid" if len(deck_rows_parts) >= 2 else "sp2-decks"
        decks_inner = f'<div class="{decks_cls}">' + "".join(deck_rows_parts) + '</div>'
    else:
        empty_decks_msg = "今日牌组已清完，节奏稳健" if zh else "All decks caught up today."
        decks_inner = f'<div class="sp2-empty-hint">{html.escape(empty_decks_msg)}</div>'

    # Section B: Inline Daily Focus / Habit Checklist
    habits_inner = ""
    if habits:
        h_parts = []
        for hb in habits:
            hid = str(hb.get("id", ""))
            hid_esc = html.escape(hid, quote=True)
            title_esc = html.escape(str(hb.get("title", "")))
            done_today = bool(hb.get("done_today", False))
            repeat = bool(hb.get("repeat", True))
            streak = int(hb.get("streak", 0) or 0)
            row_cls = "sp2-habit-row is-done" if done_today else "sp2-habit-row"
            rep_tag = f'<span class="sp2-tag">{lbl_daily}</span>' if repeat else ""
            streak_tag = ""
            if streak >= 2:
                st_txt = f"🔥 {streak}天" if zh else f"🔥 {streak}d"
                streak_tag = f'<span class="sp2-streak">{st_txt}</span>'
            h_parts.append(
                f'<div class="{row_cls}" data-hid="{hid_esc}" '
                f'onclick="window.__sp2ToggleHabit && window.__sp2ToggleHabit(this)">'
                f'<span class="sp2-check" aria-hidden="true"></span>'
                f'<span class="sp2-habit-title">{title_esc}</span>'
                f'{rep_tag}{streak_tag}'
                f'<button type="button" class="sp2-del-btn" title="{"删除" if zh else "Delete"}" '
                f'onclick="window.__sp2DeleteHabit && window.__sp2DeleteHabit(this, event)">×</button>'
                f'</div>'
            )
        habits_inner = '<div class="sp2-habits">' + "".join(h_parts) + '</div>'
    elif not dated_items:
        hint_btn_txt = "添加每日微习惯或今日重点" if zh else "Add daily habit or today focus"
        habits_inner = (
            f'<button type="button" class="sp2-empty-cta" '
            f'onclick="window.__sp2ToggleComposer && window.__sp2ToggleComposer()">'
            f'<span class="sp2-empty-plus">+</span><span>{html.escape(hint_btn_txt)}</span>'
            f'</button>'
        )

    col_decks_lbl = "牌组进度" if zh else "Deck Rhythm"
    col_habits_lbl = "每日微习惯 · 今日聚焦" if zh else "Focus & Daily Habits"

    focus_js = f'''
    <script>
    (function() {{
        var LBL_D = {_js(lbl_daily)};
        var LBL_T = {_js(lbl_today)};
        window.__sp2ToggleComposer = function() {{
            var c = document.getElementById('sp2-composer');
            if (!c) return;
            var open = c.style.display === 'none';
            c.style.display = open ? 'flex' : 'none';
            if (open) {{
                var inp = document.getElementById('sp2-habit-input');
                if (inp) setTimeout(function() {{ inp.focus(); }}, 30);
            }}
        }};
        window.__sp2ToggleRepeat = function() {{
            var btn = document.getElementById('sp2-repeat-btn');
            if (!btn) return;
            var next = btn.dataset.repeat === '1' ? '0' : '1';
            btn.dataset.repeat = next;
            btn.textContent = next === '1' ? LBL_D : LBL_T;
            btn.classList.toggle('on', next === '1');
        }};
        window.__sp2SubmitHabit = function() {{
            var inp = document.getElementById('sp2-habit-input');
            var btn = document.getElementById('sp2-repeat-btn');
            if (!inp) return;
            var txt = (inp.value || '').trim();
            if (!txt) {{ inp.focus(); return; }}
            var rep = btn && btn.dataset.repeat === '0' ? '0' : '1';
            if (window.pycmd) {{
                window.pycmd('pycmd:planFocus:add:' + rep + ':' + encodeURIComponent(txt));
            }}
        }};
        window.__sp2ToggleHabit = function(rowEl) {{
            if (!rowEl) return;
            var hid = (rowEl.dataset && rowEl.dataset.hid) ? rowEl.dataset.hid : '';
            if (!hid) return;
            var becomingDone = !rowEl.classList.contains('is-done');
            rowEl.classList.toggle('is-done', becomingDone);
            if (becomingDone && window.__mygoHomeFirework) {{
                try {{ window.__mygoHomeFirework(); }} catch (e) {{}}
            }}
            if (window.pycmd) {{
                window.pycmd('pycmd:planFocus:toggle:' + encodeURIComponent(hid));
            }}
        }};
        window.__sp2DeleteHabit = function(btn, ev) {{
            if (ev) {{
                if (typeof ev.stopPropagation === 'function') ev.stopPropagation();
                if (typeof ev.preventDefault === 'function') ev.preventDefault();
            }}
            var row = btn && typeof btn.closest === 'function' ? btn.closest('.sp2-habit-row') : null;
            var hid = (row && row.dataset && row.dataset.hid) ? row.dataset.hid : '';
            if (!hid) return;
            if (row) {{
                row.style.opacity = '0.35';
                row.style.pointerEvents = 'none';
            }}
            if (window.pycmd) {{
                window.pycmd('pycmd:planFocus:delete:' + encodeURIComponent(hid));
            }}
        }};
    }})();
    </script>
    '''

    # Section C: Calendar Timed Study Plan Items
    modal_html = f'''
    <style>
        .ptm-btn {{
            border-radius: 10px; padding: 10px 14px; font-weight: 620; font-size: 13.5px;
            cursor: pointer; text-align: center; user-select: none; box-sizing: border-box;
            transition: filter 0.14s ease, transform 0.12s ease;
        }}
        .ptm-btn:hover {{ filter: brightness(0.96); }}
        .ptm-btn:active {{ transform: scale(0.98); }}
        #ptm-btn-cancel {{
            background-color: rgba(140, 134, 120, 0.12) !important;
            color: var(--text-color) !important;
            border: 1px solid rgba(140, 134, 120, 0.25) !important;
        }}
    </style>
    <div id="plan-timer-modal" style="display:none; position:fixed; z-index:10040; left:0; top:0; width:100%; height:100%; background:rgba(20, 24, 21, 0.36); backdrop-filter:blur(6px); -webkit-backdrop-filter:blur(6px); align-items:center; justify-content:center;">
        <div style="background-color:var(--stat-bg); border-radius:16px; padding:20px; width:310px; text-align:center; box-shadow: 0 20px 50px rgba(0,0,0,0.28); border: 1px solid var(--stat-border);">
            <h3 style="color:var(--text-color); margin-top:0; margin-bottom:8px; font-size:1.18em;">{label_modal_title}</h3>
            <p id="ptm-msg" style="color:var(--text-color-light); font-size:0.95em; margin-top:0; margin-bottom:16px;"></p>
            <div id="ptm-buttons" style="display:flex; flex-direction:column; gap:8px;"></div>
        </div>
    </div>
    '''

    dated_html = ""
    if dated_items:
        _night_now = _is_night_mode()
        _accent_now = _palette(_night_now)["blue"]
        _accent_b_now = _palette(_night_now)["blue_bright"]
        rows_content = ""
        js_timer_logic = f'''
        <script>
            (function() {{
                const STORAGE_KEY = 'synapsepro_plan_state_{profile_scope}';
                const TODAY_KEY = {_js(plan_day_key)};
                const LBL_DONE = {_js(label_done)};
                const LBL_PAUSED = {_js(label_paused)};
                const LBL_TIMER_RUNNING = {_js(label_timer_running)};
                const LBL_TIMER_PAUSED = {_js(label_timer_paused)};
                const LBL_SUBJECT_FINISHED = {_js(label_subject_finished)};
                const LBL_PAUSE = {_js(label_pause)};
                const LBL_RESUME = {_js(label_resume)};
                const LBL_RESET = {_js(label_reset)};
                const LBL_CANCEL = {_js(label_cancel)};
                const LBL_DONE_EARLY = {_js(label_mark_done)};

                function getState() {{
                    try {{ return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{{}}'); }} catch (e) {{ return {{}}; }}
                }}
                function saveState(state) {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }}
                function formatTime(totalSeconds) {{
                    if (totalSeconds <= 0) return LBL_DONE;
                    const h = Math.floor(totalSeconds / 3600);
                    const m = Math.floor((totalSeconds % 3600) / 60);
                    const s = totalSeconds % 60;
                    if (h > 0) return h + "h " + (m < 10 ? "0" + m : m) + "m " + (s < 10 ? "0" + s : s) + "s";
                    return m + "m " + (s < 10 ? "0" + s : s) + "s";
                }}
                function showCustomModal(msg, buttons) {{
                    const modal = document.getElementById('plan-timer-modal');
                    document.getElementById('ptm-msg').textContent = msg;
                    const container = document.getElementById('ptm-buttons');
                    container.innerHTML = '';
                    (buttons || []).forEach(function(b) {{
                        const el = document.createElement('div');
                        el.className = 'ptm-btn'; el.textContent = b.text;
                        el.style.backgroundColor = b.bg; el.style.color = b.color || 'white';
                        el.onclick = () => {{ modal.style.display = 'none'; if (b.cb) b.cb(); }};
                        container.appendChild(el);
                    }});
                    const cancel = document.createElement('div');
                    cancel.className = 'ptm-btn'; cancel.id = 'ptm-btn-cancel'; cancel.textContent = LBL_CANCEL;
                    cancel.onclick = () => {{ modal.style.display = 'none'; }};
                    container.appendChild(cancel);
                    modal.style.display = 'flex';
                }}
                function notifyTimerStart(subject, remainingSec) {{
                    if (window.pycmd && remainingSec > 0) {{
                        window.pycmd("pycmd:planTimer:start:" + Math.round(Date.now() + remainingSec * 1000) + ":" + encodeURIComponent(subject));
                    }}
                }}
                function notifyTimerCancel(subject) {{
                    if (window.pycmd) window.pycmd("pycmd:planTimer:cancel:" + encodeURIComponent(subject));
                }}
                window.handlePlanClick = function(element) {{
                    const subject = element.dataset.subject;
                    const duration = parseInt(element.dataset.seconds);
                    const state = getState();
                    const now = Date.now();
                    const key = subject + "_" + TODAY_KEY;
                    const BLUE = '{_accent_now}';
                    const RUNNING_COLOR = '{_accent_b_now}';
                    const DONE_COLOR = '{PLAN_ROW_DONE_COLOR}';
                    if (!state[key]) state[key] = {{ status: 'idle', elapsedTime: 0 }};
                    const actionPause = () => {{
                        state[key].status = 'paused';
                        state[key].elapsedTime = (state[key].elapsedTime || 0) + (Date.now() - state[key].startTime) / 1000;
                        saveState(state); notifyTimerCancel(subject); renderRow(element, state[key], duration);
                    }};
                    const actionReset = () => {{
                        state[key].status = 'idle'; state[key].elapsedTime = 0; delete state[key].startTime;
                        saveState(state); notifyTimerCancel(subject); renderRow(element, state[key], duration);
                    }};
                    const actionResume = () => {{
                        state[key].status = 'running'; state[key].startTime = Date.now();
                        saveState(state); notifyTimerStart(subject, duration - (state[key].elapsedTime || 0)); updateTimers();
                    }};
                    const actionDone = () => {{
                        state[key].status = 'done'; saveState(state); notifyTimerCancel(subject);
                        renderRow(element, state[key], duration);
                    }};
                    if (state[key].status === 'running') {{
                        showCustomModal(LBL_TIMER_RUNNING, [
                            {{ text: LBL_PAUSE, bg: 'rgba(140,134,120,0.20)', color: 'var(--text-color)', cb: actionPause }},
                            {{ text: LBL_DONE_EARLY, bg: DONE_COLOR, color: 'white', cb: actionDone }},
                            {{ text: LBL_RESET, bg: BLUE, color: 'white', cb: actionReset }}
                        ]);
                    }} else if (state[key].status === 'paused') {{
                        showCustomModal(LBL_TIMER_PAUSED, [
                            {{ text: LBL_RESUME, bg: RUNNING_COLOR, color: 'white', cb: actionResume }},
                            {{ text: LBL_DONE_EARLY, bg: DONE_COLOR, color: 'white', cb: actionDone }},
                            {{ text: LBL_RESET, bg: BLUE, color: 'white', cb: actionReset }}
                        ]);
                    }} else if (state[key].status === 'done') {{
                        showCustomModal(LBL_SUBJECT_FINISHED, [{{ text: LBL_RESET, bg: BLUE, color: 'white', cb: actionReset }}]);
                    }} else {{
                        state[key].status = 'running'; state[key].startTime = now; state[key].duration = duration;
                        if (!state[key].elapsedTime) state[key].elapsedTime = 0;
                        saveState(state); notifyTimerStart(subject, duration - (state[key].elapsedTime || 0)); updateTimers();
                    }}
                }};
                function renderRow(el, itemState, originalDuration) {{
                    const timeSpan = el.querySelector('.time-display');
                    const iconSpan = el.querySelector('.sp2-plan-icon');
                    const fillSpan = el.querySelector('.sp2-plan-prog-fill');
                    const dur = Math.max(1, originalDuration || 1);
                    el.style.removeProperty('background-color');
                    if (!itemState || itemState.status === 'idle') {{
                        el.setAttribute('data-state', 'idle');
                        if (iconSpan) iconSpan.textContent = '▶';
                        if (fillSpan) fillSpan.style.width = '0%';
                        if (timeSpan) timeSpan.textContent = el.dataset.initialText;
                        return;
                    }}
                    if (itemState.status === 'done') {{
                        el.setAttribute('data-state', 'done');
                        if (iconSpan) iconSpan.textContent = '✓';
                        if (fillSpan) fillSpan.style.width = '100%';
                        if (timeSpan) timeSpan.textContent = LBL_DONE;
                        return;
                    }}
                    if (itemState.status === 'paused') {{
                        const elapsed = Math.max(0, Math.min(dur, itemState.elapsedTime || 0));
                        const pct = Math.max(0, Math.min(100, Math.round((elapsed / dur) * 100)));
                        el.setAttribute('data-state', 'paused');
                        if (iconSpan) iconSpan.textContent = '⏸';
                        if (fillSpan) fillSpan.style.width = pct + '%';
                        if (timeSpan) timeSpan.textContent = formatTime(Math.max(0, Math.floor(dur - elapsed))) + " · " + LBL_PAUSED;
                        return;
                    }}
                    if (itemState.status === 'running') {{
                        const elapsed = (itemState.elapsedTime || 0) + (Date.now() - itemState.startTime) / 1000;
                        const remaining = dur - elapsed;
                        if (remaining <= 0) {{
                            itemState.status = 'done';
                            let st = getState(); st[el.dataset.subject + "_" + TODAY_KEY] = itemState; saveState(st);
                            el.setAttribute('data-state', 'done');
                            if (iconSpan) iconSpan.textContent = '✓';
                            if (fillSpan) fillSpan.style.width = '100%';
                            if (timeSpan) timeSpan.textContent = LBL_DONE;
                        }} else {{
                            const pct = Math.max(2, Math.min(100, Math.round((elapsed / dur) * 100)));
                            el.setAttribute('data-state', 'running');
                            if (iconSpan) iconSpan.textContent = '●';
                            if (fillSpan) fillSpan.style.width = pct + '%';
                            if (timeSpan) timeSpan.textContent = formatTime(Math.floor(remaining));
                        }}
                    }}
                }}
                function updateTimers() {{
                    const state = getState();
                    document.querySelectorAll('.plan-row-item').forEach(row => renderRow(row, state[row.dataset.subject + "_" + TODAY_KEY], parseInt(row.dataset.seconds)));
                }}
                setInterval(updateTimers, 1000);
                setTimeout(updateTimers, 100);
                setTimeout(function() {{
                    const st = getState();
                    document.querySelectorAll('.plan-row-item').forEach(function(row) {{
                        const s = st[row.dataset.subject + "_" + TODAY_KEY];
                        if (s && s.status === 'running' && s.startTime) {{
                            const dur = parseInt(row.dataset.seconds);
                            notifyTimerStart(row.dataset.subject, dur - ((s.elapsedTime || 0) + (Date.now() - s.startTime) / 1000));
                        }}
                    }});
                }}, 150);
            }})();
        </script>
        '''
        rows_content += js_timer_logic
        dated_total_sec = 0
        for i, item in enumerate(dated_items):
            subject = item.get('subject', _('Unknown Subject'))
            subject_safe = html.escape(str(subject), quote=True)
            try:
                target_seconds = max(1, min(86400, int(item.get('target_seconds', 0))))
            except (TypeError, ValueError):
                target_seconds = 1
            dated_total_sec += target_seconds
            time_display_text = format_seconds(target_seconds)
            rows_content += (
                f'<div id="lp-item-{i}" class="plan-row-item" data-state="idle" '
                f'data-subject="{subject_safe}" data-seconds="{target_seconds}" '
                f'data-initial-text="{html.escape(time_display_text, quote=True)}" '
                f'onclick="handlePlanClick(this)">'
                f'<div class="sp2-plan-main">'
                f'<span class="sp2-plan-icon" aria-hidden="true">▶</span>'
                f'<span class="sp2-plan-subj">{subject_safe}</span>'
                f'<span class="time-display sp2-plan-badge">{html.escape(time_display_text)}</span>'
                f'</div>'
                f'<div class="sp2-plan-prog"><div class="sp2-plan-prog-fill" style="width:0%;"></div></div>'
                f'</div>'
            )
        dated_kicker = "定时排期" if zh else "Scheduled Focus"
        dated_total_txt = (f"共 {format_seconds(dated_total_sec)}" if zh else f"{format_seconds(dated_total_sec)} total")
        dated_cls = "sp2-dated-section" if habits else "sp2-dated-section sp2-dated-section--lead"
        ghost_habit_btn = (
            ""
            if habits
            else (
                f'<button type="button" class="sp2-ghost-chip" title="{add_title}" '
                f'onclick="window.__sp2ToggleComposer && window.__sp2ToggleComposer()">'
                f'{"+ 微习惯" if zh else "+ Habit"}</button>'
            )
        )
        dated_html = (
            f'<div class="{dated_cls}">'
            f'<div class="sp2-kicker-row">'
            f'<span class="sp2-kicker">{dated_kicker}</span>'
            f'<span class="sp2-dated-actions">'
            f'{ghost_habit_btn}'
            f'<span class="sp2-dated-total" title="{cal_title}" '
            f'onclick="window.pycmd && window.pycmd(\'pycmd:planFocus:openCalendar\')">{html.escape(dated_total_txt)}</span>'
            f'</span>'
            f'</div>'
            f'<div class="plan-widget-rows sp2-dated">{rows_content}{modal_html}</div>'
            f'</div>'
        )

    if habits or not dated_items:
        habits_col_inner = f'<div class="sp2-kicker">{col_habits_lbl}</div>{composer_html}{habits_inner}{dated_html}'
    else:
        habits_col_inner = f'{composer_html}{dated_html}'

    two_col_html = (
        f'<div class="sp2-grid">'
        f'<div class="sp2-col sp2-col-decks"><div class="sp2-kicker-row"><span class="sp2-kicker">{col_decks_lbl}</span>{summary_pill}</div>{decks_inner}</div>'
        f'<div class="sp2-col sp2-col-habits">{habits_col_inner}</div>'
        f'</div>'
    )

    body_inner = f"{two_col_html}{focus_js}"
    rows_html = f'<div class="plan-widget-content sp2-body">{body_inner}</div>'

    widget_style = f"{base_style} width: 100%; min-width: 0; min-height: 0; display: flex; flex-direction: column; justify-content: flex-start;"
    is_truly_empty = not (decks or habits or dated_items)
    plan_state_class = " plan-widget-is-empty" if is_truly_empty else " plan-widget-is-multiple plan-widget-count-2"
    return f'<div class="daily-widget plan-widget sp2-plan-widget{plan_state_class}" style="{widget_style}">{header_html}{rows_html}</div>'

def generate_fact_widget(
    fact_theme: str = "Random",
    display_index=None,
    settings: Optional[Dict] = None,
) -> str:
    """Render the AI-Era Mind Studio widget (with graceful fallback to legacy facts)."""
    try:
        from . import ai_mind_studio
        zh = (get_effective_language() == "zh")
        return ai_mind_studio.render_mind_widget_html(
            topic=fact_theme,
            settings=settings,
            zh=zh,
            palette_fn=_palette,
            is_night=_is_night_mode(),
            display_index=display_index,
        )
    except Exception as e:
        print(f"WARNING: ai_mind_studio render fallback: {e}")
    return _legacy_generate_fact_widget(fact_theme, display_index)


def _legacy_generate_fact_widget(fact_theme: str = "Medical", display_index=None) -> str:
    """Fallback static fact card if Mind Studio is unavailable."""
    global _debug_day_offset

    if fact_theme == "Random":
        active_facts = MEDICAL_FACTS + LAW_FACTS + GENERAL_FACTS + COUNTRY_FACTS
        fact_title = _("Daily Fact")
    elif fact_theme == "Law":
        active_facts = LAW_FACTS
        fact_title = _("Daily Legal Fact")
    elif fact_theme == "General":
        active_facts = GENERAL_FACTS
        fact_title = _("Daily General Fact")
    elif fact_theme == "Countries":
        active_facts = COUNTRY_FACTS
        fact_title = _("Daily Country Fact")
    else:
        active_facts = MEDICAL_FACTS
        fact_title = _("Daily Medical Fact")

    base_style = get_base_widget_style()
    title_style = get_widget_title_style(margin_bottom="8px")
    text_style = "font-size:0.9em; color: var(--text-color); margin:0; line-height:1.4; text-align: left;"
    img_style = "max-width: 130px; max-height: 90px; border-radius: 8px; object-fit: cover; flex-shrink: 0; display: block;"

    fact_text = _("No daily facts available.")
    image_filename = None

    if active_facts:
        try:
            num_facts = len(active_facts)
            day_of_year = date.today().timetuple().tm_yday
            effective_day = day_of_year + _debug_day_offset
            if fact_theme == "Random":
                # Stable for the day, mixed across the complete catalog.
                seed = str(date.today().toordinal() + _debug_day_offset).encode('ascii')
                fact_index = int(hashlib.sha256(seed).hexdigest(), 16) % num_facts
            else:
                fact_index = (effective_day - 1) % num_facts
            if display_index is not None:
                fact_index = max(0, min(len(active_facts)-1, int(display_index)))
            selected_fact = active_facts[fact_index]
            # Translate the fact text on read. Wrapping the dict literals
            # with _() would freeze translations at module-import time; this
            # read-site call ensures live language switches work correctly.
            raw_text = selected_fact.get("text", "")
            fact_text = _(raw_text) if raw_text else _("Fact text missing.")
            image_filename = selected_fact.get("image")
        except Exception as e:
            print(f"ERROR selecting daily fact: {e}"); traceback.print_exc()
            fact_text = _("Error loading daily fact."); image_filename = None
    else:
        print(f"WARNING: {fact_theme.upper()}_FACTS list is empty.")

    def _svg_emblem(theme_label: str) -> str:
        c = _palette(is_night_mode)
        bg = c["surface"]
        acc = c["blue"]
        acc_b = c["blue_bright"]
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="130" height="90" viewBox="0 0 130 90">'
            f'<rect width="130" height="90" rx="10" fill="{bg}"/>'
            f'<circle cx="65" cy="45" r="24" fill="none" stroke="{acc}" stroke-width="2" stroke-opacity="0.45"/>'
            f'<circle cx="65" cy="45" r="14" fill="{acc_b}" fill-opacity="0.16" stroke="{acc_b}" stroke-width="1.8"/>'
            f'<circle cx="65" cy="45" r="4" fill="{acc}"/>'
            f'</svg>'
        )
        return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("utf-8")

    image_src_base64 = ""
    if image_filename:
        try:
            addon_dir = None
            if mw and hasattr(mw, 'addonManager'):
                addon_package_name = mw.addonManager.addonFromModule(__name__)
                if addon_package_name:
                    addon_dir = os.path.join(mw.addonManager.addonsFolder(), addon_package_name)
            if not addon_dir:
                addon_dir = os.path.dirname(__file__)
            image_filesystem_path = os.path.join(addon_dir, FACT_IMAGE_SUBFOLDER, image_filename) if addon_dir else ""
            if image_filesystem_path and os.path.exists(image_filesystem_path):
                stat = os.stat(image_filesystem_path)
                image_src_base64 = _image_data_uri(
                    image_filesystem_path, stat.st_mtime_ns, stat.st_size)
            else:
                image_src_base64 = _svg_emblem(fact_theme)
        except Exception:
            image_src_base64 = _svg_emblem(fact_theme)
    else:
        image_src_base64 = _svg_emblem(fact_theme)

    alt_text = _("Fact Image")

    widget_inner_style = "padding: 15px; display:flex; gap: 15px; align-items: flex-start; width: 100%; box-sizing: border-box;"
    widget_outer_style = f"{base_style} flex: {FACT_WIDGET_FLEX_GROW} {FACT_WIDGET_FLEX_SHRINK} {FACT_WIDGET_FLEX_BASIS}; max-width: {FACT_WIDGET_MAX_WIDTH}; min-width: 300px; min-height: 100px;"
    widget_html = f'''
    <div class="daily-widget fact-widget" style="{widget_outer_style}">
      <div class="fact-widget-content" style="{widget_inner_style}">
        <div class="fact-widget-text" style="flex: 1; text-align: left;">
            <h5 style="{title_style}">{fact_title}</h5>
            <p style="{text_style}">{fact_text}</p>
        </div>
        <img src="{image_src_base64}" style="{img_style}" alt="{alt_text}">
      </div>
    </div>
    '''
    return widget_html

def generate_todo_widget() -> str:
    """Read the existing snapshot without creating a second task store."""
    failed = False
    try:
        from .notebook_sidebar import load_todo_preview_snapshot
        tasks = json.loads(load_todo_preview_snapshot())
        if not isinstance(tasks, list):
            raise ValueError("Invalid task list")
        completed_count = sum(1 for t in tasks if isinstance(t, dict) and t.get("done"))
        tasks = [t for t in tasks if isinstance(t, dict) and not t.get("done") and t.get("due_on", date.today().isoformat()) <= date.today().isoformat() and isinstance(t.get("text"), str)]
    except Exception:
        tasks = []
        failed = True
        completed_count = 0
    esc = lambda value: html.escape(str(value), quote=True)
    rows = ''.join(
        f'<li><button type="button" class="sp-task-check" data-task-id="{esc(t.get("id", ""))}" aria-label="{esc(_("Complete task") + ": " + t["text"])}" onclick="event.stopPropagation();pycmd(&quot;pycmd:synapsepro:todo_complete:&quot;+encodeURIComponent(this.dataset.taskId));" {"disabled" if not t.get("id") else ""}></button><span class="sp-task-label" title="{esc(t["text"])}">{esc(t["text"])}</span>{chr(32) + "<span class=sp-task-repeat title=" + chr(34) + esc(_("Recurring task")) + chr(34) + ">↻</span>" if t.get("repeat") in ("daily", "weekly", "weekdays") else ""}</li>'
        for t in tasks[:8]
    )
    if not rows:
        message = _("Open Tasks to view your list.") if failed else _("All done. No open tasks.")
        rows = f'<li class="sp-task-empty">{esc(message)}</li>'
    count = '' if failed else f'<span class="sp-task-count" title="{esc(_("Open tasks"))}" aria-label="{esc(_("Open tasks"))}: {len(tasks)}">{len(tasks)}</span><span class="sp-task-count sp-task-completed" title="{esc(_("Completed tasks"))}" aria-label="{esc(_("Completed tasks"))}: {completed_count}">{completed_count}</span>'
    return f'''<style>
    .sp-todo-widget {{box-sizing:border-box;display:flex;flex-direction:column;height:100%;min-width:0;width:100%;max-width:100%;flex:1 1 300px;padding:12px 16px 16px;background:var(--stat-bg,var(--sp-min-surface));color:var(--text-color,var(--sp-min-text));border:1px solid var(--stat-border,var(--sp-min-border));border-radius:12px;text-align:left;}}
    .sp-task-heading {{display:flex;align-items:center;gap:8px;margin:0 0 12px;flex-wrap:wrap;}}
    .sp-task-heading h5 {{margin:0 auto 0 0;font-size:1.1em;}}
    .sp-task-manager {{font:inherit;font-size:10px;line-height:1.2;min-height:0;background:transparent;color:inherit;border:1px solid var(--stat-border,var(--sp-min-border));border-radius:5px;padding:2px 5px;cursor:pointer;}}
    .sp-task-completed {{color:var(--plan-date-color,var(--sp-min-accent));}}
    .sp-task-count {{font-size:12px;font-weight:500;border:1px solid currentColor;border-radius:12px;padding:1px 7px;}}
    .sp-todo-widget ul {{display:flex;flex-wrap:wrap;gap:8px 22px;list-style:none;margin:0;padding:0;}}
    .sp-todo-widget li {{display:flex;align-items:flex-start;gap:9px;min-width:0;flex:0 1 auto;max-width:100%;padding:5px 0;font-size:14px;line-height:1.4;}}
    .sp-task-check {{appearance:none;box-sizing:border-box;width:18px;height:18px;flex:0 0 18px;min-width:0;min-height:0;margin:1px 0 0;padding:0;background:transparent;color:inherit;border:1px solid currentColor;border-radius:4px;box-shadow:none;cursor:pointer;}}
    .sp-task-check:hover {{border-color:var(--plan-date-color,var(--sp-min-accent));}}
    .sp-todo-widget .sp-task-check,.sp-todo-widget .sp-task-manager,
    .sp-todo-widget .sp-task-check:hover,.sp-todo-widget .sp-task-manager:hover,
    .sp-todo-widget .sp-task-check:active,.sp-todo-widget .sp-task-manager:active,
    .sp-todo-widget .sp-task-check:focus,.sp-todo-widget .sp-task-manager:focus {{box-shadow:none !important;filter:none !important;transform:none !important;}}
    .sp-todo-widget .sp-task-check {{border-radius:4px !important;width:18px !important;height:18px !important;}}
    .sp-task-check:focus-visible,.sp-task-manager:focus-visible {{outline:2px solid currentColor;outline-offset:3px;}}
    .sp-task-repeat {{color:var(--plan-date-color,var(--sp-min-accent));flex-shrink:0;}}
    .sp-task-label {{min-width:0;white-space:normal;overflow-wrap:anywhere;}}
    .sp-min-plan-fact-row.sp-min-tasks-row {{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:stretch;}}
    @media(max-width:650px) {{.sp-min-plan-fact-row.sp-min-tasks-row {{grid-template-columns:minmax(0,1fr);}}}}
    </style><div class="daily-widget sp-todo-widget">
    <div class="sp-task-heading"><h5>{esc(_('Tasks'))}</h5><button type="button" class="sp-task-manager" onclick="event.stopPropagation();pycmd('pycmd:synapsepro:todo_viewer')">{esc(_('Open Manager'))}</button>{count}</div>
    <ul>{rows}</ul></div>''' 


# --- Entry point ---
def generate_daily_widgets_html(
    learning_plan_data: List[Dict], fact_theme: str,
    show_study_plan: bool = True, show_daily_fact: bool = True,
    widget_content: str = "facts",
    display_fact_index=None,
    upgraded_plan_state: Optional[Dict] = None,
    settings: Optional[Dict] = None,
) -> str:
    _cl = _palette(False)
    _cd = _palette(True)
    css_styles = f"""
    <style>
        :root {{
            --stat-bg: {_cl["surface"]};
            --stat-border: {_cl["grey_light"]};
            --text-color: {_cl["text"]};
            --text-color-light: {_cl["text_muted"]};
            --plan-date-color: {_cl["blue"]};
        }}
        .daily-widget {{
            border: 1px solid var(--stat-border);
        }}
        #daily-widgets-container:not(.single-widget) .plan-widget-is-empty .plan-widget-header {{
            display: grid !important;
            grid-template-columns: minmax(0, 1fr) auto;
            align-items: start !important;
            gap: 8px 12px;
            width: 100%;
            box-sizing: border-box;
            padding: 15px !important;
        }}
        #daily-widgets-container:not(.single-widget) .plan-widget-is-empty .plan-widget-header h5 {{
            grid-column: 1;
            grid-row: 1;
            min-width: 0;
        }}
        #daily-widgets-container:not(.single-widget) .plan-widget-is-empty .plan-widget-date {{
            grid-column: 2;
            grid-row: 1;
            justify-self: end;
        }}
        #daily-widgets-container:not(.single-widget) .plan-widget-is-empty .plan-widget-empty-status {{
            grid-column: 1 / -1;
            grid-row: 2;
            color: var(--text-color-light);
            font-size: 0.82em;
            font-weight: 500;
            line-height: 1.35;
            text-align: left;
        }}
        #daily-widgets-container.single-widget .daily-widget {{
            flex: 1 1 100% !important;
            width: 100%;
            max-width: none !important;
        }}
        #daily-widgets-container.single-widget .fact-widget-content {{
            gap: clamp(28px, 4vw, 56px) !important;
        }}
        #daily-widgets-container.single-widget .fact-widget-text {{
            min-width: 0;
        }}
        #daily-widgets-container.single-widget .plan-widget {{
            flex-direction: column !important;
            min-height: 0 !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-header {{
            width: 100%;
            box-sizing: border-box;
            flex-direction: row;
            align-items: center !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-content {{
            flex: 1 1 auto;
            min-width: 0;
            box-sizing: border-box;
            padding-top: 10px !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-empty {{
            min-height: 0 !important;
            align-items: stretch;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-empty .plan-widget-header {{
            display: grid !important;
            grid-template-columns: auto minmax(0, 1fr) auto;
            gap: 16px;
            padding: 11px 15px !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-single {{
            display: flex !important;
            flex-direction: row !important;
            align-items: center;
            gap: 28px;
            padding: 0;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-single .plan-widget-header {{
            flex: 1 1 auto;
            width: auto;
            justify-content: flex-start !important;
            gap: 22px;
            padding: 15px 0 15px 15px !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-single .plan-widget-content {{
            flex: 0 1 320px;
            width: min(320px, 42%);
            padding: 11px 15px 11px 0 !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-single .plan-widget-date {{
            margin-left: 0;
        }}
        #daily-widgets-container.single-widget .plan-widget-is-single .plan-row-item {{
            width: 100%;
            margin: 0 !important;
        }}
        #daily-widgets-container.single-widget .plan-widget-empty-status {{
            min-width: 0;
            color: var(--text-color-light);
            font-size: 0.82em;
            font-weight: 500;
            text-align: center;
            overflow-wrap: anywhere;
        }}
        #daily-widgets-container.single-widget .plan-widget-rows {{
            display: grid;
            gap: 8px;
        }}
        #daily-widgets-container.single-widget .plan-widget-count-2 .plan-widget-rows {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        #daily-widgets-container.single-widget .plan-widget-count-many .plan-widget-rows {{
            grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
        }}
        #daily-widgets-container.single-widget .plan-row-item {{
            width: auto;
            min-width: 0;
            margin-bottom: 0 !important;
            box-sizing: border-box;
        }}
        #daily-widgets-container.single-widget .plan-row-item > span:first-child {{
            min-width: 0;
            overflow-wrap: anywhere;
        }}
        @media (max-width: 650px) {{
            #daily-widgets-container.single-widget .fact-widget-content {{
                gap: 20px !important;
            }}
            #daily-widgets-container.single-widget .plan-widget-content {{
                width: 100%;
                padding-top: 0 !important;
            }}
            #daily-widgets-container.single-widget .plan-widget-rows {{
                grid-template-columns: 1fr;
            }}
            #daily-widgets-container.single-widget .plan-widget-is-empty .plan-widget-header {{
                gap: 8px;
            }}
            #daily-widgets-container.single-widget .plan-widget-is-single {{
                flex-direction: column !important;
                align-items: stretch;
                gap: 10px 16px;
            }}
            #daily-widgets-container.single-widget .plan-widget-is-single .plan-widget-header {{
                width: 100%;
                padding: 12px 15px 0 15px !important;
            }}
            #daily-widgets-container.single-widget .plan-widget-is-single .plan-widget-content {{
                width: 100%;
                padding: 0 15px 12px 15px !important;
            }}
            #daily-widgets-container.single-widget .plan-widget-count-2 .plan-widget-rows,
            #daily-widgets-container.single-widget .plan-widget-count-many .plan-widget-rows {{
                grid-template-columns: 1fr;
            }}
        }}
        body.night_mode {{
            --stat-bg: {_cd["surface"]};
            --stat-border: {_cd["grey_mid"]};
            --text-color: {_cd["text"]};
            --text-color-light: {_cd["text_muted"]};
            --plan-date-color: {_cd["blue_bright"]};
        }}
        body.night_mode .daily-widget {{
            border: 1px solid {_cd["grey_mid"]} !important;
        }}
        .sp2-plan-widget .plan-widget-header,
        #daily-widgets-container.single-widget .sp2-plan-widget .plan-widget-header,
        #daily-widgets-container:not(.single-widget) .sp2-plan-widget .plan-widget-header {{
            display: flex !important;
            justify-content: space-between !important;
            align-items: center !important;
            padding: 13px 16px 8px 16px !important;
            gap: 10px !important;
            width: 100%;
            box-sizing: border-box;
        }}
        .sp2-plan-widget .plan-widget-header h5 {{
            font-size: 14.5px !important;
            font-weight: 700 !important;
            white-space: nowrap !important;
            flex-shrink: 0;
        }}
        .sp2-grid {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}
        .sp2-kicker {{
            font-size: 12px;
            font-weight: 620;
            letter-spacing: 0.02em;
            text-transform: uppercase;
            color: var(--text-color-light);
            margin-bottom: 5px;
            text-align: left;
        }}
        .sp2-kicker-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 5px;
        }}
        .sp2-kicker-row .sp2-kicker {{
            margin-bottom: 0;
        }}
        #daily-widgets-container.single-widget .sp2-grid {{
            display: grid;
            grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr);
            gap: 18px;
            align-items: start;
        }}
        #daily-widgets-container.single-widget .sp2-col-habits {{
            border-left: 1px solid rgba(140, 134, 120, 0.16);
            padding-left: 18px;
        }}
        body.night_mode #daily-widgets-container.single-widget .sp2-col-habits,
        body.nightMode #daily-widgets-container.single-widget .sp2-col-habits {{
            border-left-color: rgba(255, 255, 255, 0.08);
        }}
        @media (max-width: 650px) {{
            #daily-widgets-container.single-widget .sp2-grid {{
                grid-template-columns: minmax(0, 1fr);
                gap: 12px;
            }}
            #daily-widgets-container.single-widget .sp2-col-habits {{
                border-left: none;
                padding-left: 0;
                border-top: 1px solid rgba(140, 134, 120, 0.16);
                padding-top: 10px;
            }}
        }}
        .sp2-sum-pill {{
            font-size: 11.5px;
            font-weight: 650;
            padding: 2px 7px;
            border-radius: 999px;
            background: rgba(97, 153, 113, 0.13);
            color: {_cl["blue"]};
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
        }}
        body.night_mode .sp2-sum-pill, body.nightMode .sp2-sum-pill {{
            background: rgba(143, 212, 164, 0.16);
            color: {_cd["blue_bright"]};
        }}
        .sp2-icon-btn {{
            width: 22px; height: 22px; padding: 0; border-radius: 7px;
            border: 1px solid rgba(140, 134, 120, 0.25);
            background: rgba(255, 255, 255, 0.45);
            color: var(--text-color); font: inherit; font-size: 13px; font-weight: 700;
            display: inline-flex; align-items: center; justify-content: center;
            cursor: pointer; line-height: 1; transition: background-color 0.15s ease, transform 0.12s ease;
        }}
        .sp2-icon-btn:hover {{ background: rgba(97, 153, 113, 0.16); border-color: var(--plan-date-color); }}
        .sp2-icon-btn:active {{ transform: scale(0.92); }}
        body.night_mode .sp2-icon-btn, body.nightMode .sp2-icon-btn {{
            background: rgba(255, 255, 255, 0.08);
            border-color: rgba(255, 255, 255, 0.14);
        }}
        .sp2-body {{ padding: 0 14px 12px 14px; display: flex; flex-direction: column; gap: 8px; }}
        .sp2-composer {{
            gap: 6px; align-items: center;
            padding: 6px 8px; border-radius: 10px;
            background: rgba(140, 134, 120, 0.10);
            border: 1px solid rgba(140, 134, 120, 0.20);
        }}
        .sp2-composer input {{
            flex: 1; min-width: 0; border: none; background: transparent; outline: none;
            color: var(--text-color); font: inherit; font-size: 12px;
        }}
        .sp2-chip-btn {{
            border: 1px solid rgba(140, 134, 120, 0.28); border-radius: 7px;
            padding: 3px 7px; font: inherit; font-size: 10.5px; font-weight: 600;
            background: transparent; color: var(--text-color-light); cursor: pointer; white-space: nowrap;
        }}
        .sp2-chip-btn.on {{
            border-color: var(--plan-date-color);
            color: var(--plan-date-color);
            background: rgba(97, 153, 113, 0.12);
        }}
        .sp2-submit-btn {{
            border: none; border-radius: 7px; padding: 4px 10px;
            font: inherit; font-size: 11px; font-weight: 650;
            background: var(--plan-date-color); color: #fff; cursor: pointer; white-space: nowrap;
        }}
        .sp2-decks {{ display: flex; flex-direction: column; gap: 6px; }}
        .sp2-decks.sp2-decks--grid {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 6px;
        }}
        @media (max-width: 520px) {{
            .sp2-decks.sp2-decks--grid {{
                grid-template-columns: minmax(0, 1fr);
            }}
        }}
        .sp2-deck-row {{
            padding: 6px 9px; border-radius: 10px; cursor: pointer;
            min-width: 0;
            background: rgba(255, 255, 255, 0.72);
            border: 1px solid rgba(140, 134, 120, 0.14);
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }}
        .sp2-deck-row:hover {{
            background: rgba(97, 153, 113, 0.12);
            border-color: rgba(77, 138, 96, 0.28);
        }}
        html.night-mode .sp2-deck-row,
        body.night_mode .sp2-deck-row, body.nightMode .sp2-deck-row {{
            background: rgba(255, 255, 255, 0.06);
            border-color: rgba(255, 255, 255, 0.08);
        }}
        .sp2-deck-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 4px; }}
        .sp2-deck-name {{ font-size: 13px; font-weight: 600; color: var(--text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
        .sp2-deck-stat {{ font-size: 12px; color: var(--text-color-light); font-variant-numeric: tabular-nums; white-space: nowrap; }}
        .sp2-deck-stat.active {{ color: var(--plan-date-color); font-weight: 650; }}
        .sp2-deck-stat.done {{ color: #3D8B5B; font-weight: 650; }}
        body.night_mode .sp2-deck-stat.done, body.nightMode .sp2-deck-stat.done {{ color: #8FD4A4; }}
        .sp2-bar-track {{ height: 4px; border-radius: 999px; background: rgba(140, 134, 120, 0.18); overflow: hidden; }}
        .sp2-bar-fill {{ height: 100%; border-radius: 999px; background: linear-gradient(90deg, {_cl["blue"]}, {_cl["blue_bright"]}); transition: width 0.3s ease; }}
        .sp2-bar-fill.done {{ background: #4E9F6E; }}
        .sp2-habits {{ display: flex; flex-direction: column; gap: 4px; margin-top: 2px; }}
        .sp2-habit-row {{
            display: flex; align-items: center; gap: 7px; padding: 5px 8px; border-radius: 8px;
            cursor: pointer; transition: background-color 0.15s ease; font-size: 13px;
        }}
        .sp2-habit-row:hover {{ background: rgba(140, 134, 120, 0.10); }}
        .sp2-check {{
            width: 14px; height: 14px; border-radius: 50%; flex-shrink: 0;
            border: 1.5px solid var(--plan-date-color); display: inline-flex; align-items: center; justify-content: center;
            transition: background-color 0.15s ease;
        }}
        .sp2-habit-row.is-done .sp2-check {{ background: var(--plan-date-color); }}
        .sp2-habit-row.is-done .sp2-check::after {{ content: "✓"; color: #fff; font-size: 9.5px; font-weight: 800; line-height: 1; }}
        .sp2-habit-title {{ flex: 1; min-width: 0; color: var(--text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; }}
        .sp2-habit-row.is-done .sp2-habit-title {{ text-decoration: line-through; opacity: 0.55; }}
        .sp2-tag, .sp2-streak {{
            font-size: 10px; font-weight: 600; padding: 1px 6px; border-radius: 999px;
            background: rgba(140, 134, 120, 0.14); color: var(--text-color-light); white-space: nowrap;
        }}
        .sp2-streak {{ background: rgba(212, 148, 69, 0.16); color: #B47120; }}
        body.night_mode .sp2-streak, body.nightMode .sp2-streak {{ color: #F5D58A; }}
        .sp2-del-btn {{
            opacity: 0.48; border: none; background: transparent; color: var(--text-color-light);
            font-size: 13px; cursor: pointer; padding: 0 3px; line-height: 1; transition: opacity 0.15s ease;
        }}
        .sp2-habit-row:hover .sp2-del-btn {{ opacity: 0.85; }}
        .sp2-del-btn:hover {{ opacity: 1 !important; color: #D9635B; }}
        .sp2-empty-hint {{ font-size: 11.5px; color: var(--text-color-light); text-align: left; padding: 4px 2px; }}
        .sp2-empty-cta {{
            width: 100%; display: inline-flex; align-items: center; gap: 7px;
            padding: 7px 10px; border-radius: 10px; box-sizing: border-box;
            border: 1px dashed rgba(140, 134, 120, 0.34);
            background: rgba(255, 255, 255, 0.45);
            color: var(--text-color-light); font: inherit; font-size: 12px; font-weight: 560;
            cursor: pointer; text-align: left;
            transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
        }}
        .sp2-empty-cta:hover {{
            border-color: var(--plan-date-color);
            color: var(--plan-date-color);
            background: rgba(77, 138, 96, 0.08);
        }}
        html.night-mode .sp2-empty-cta,
        body.night_mode .sp2-empty-cta, body.nightMode .sp2-empty-cta {{
            background: rgba(255, 255, 255, 0.04);
            border-color: rgba(255, 255, 255, 0.16);
        }}
        .sp2-empty-plus {{
            width: 16px; height: 16px; border-radius: 5px; flex-shrink: 0;
            display: inline-flex; align-items: center; justify-content: center;
            background: rgba(77, 138, 96, 0.15); color: var(--plan-date-color);
            font-weight: 800; font-size: 12px; line-height: 1;
        }}
        .sp2-dated-section {{
            border-top: 1px solid rgba(140, 134, 120, 0.16);
            padding-top: 9px; margin-top: 8px;
        }}
        .sp2-dated-section.sp2-dated-section--lead {{
            border-top: none;
            padding-top: 0;
            margin-top: 0;
        }}
        html.night-mode .sp2-dated-section,
        body.night_mode .sp2-dated-section, body.nightMode .sp2-dated-section {{
            border-top-color: rgba(255, 255, 255, 0.09);
        }}
        .sp2-dated-actions {{
            display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0;
        }}
        .sp2-ghost-chip {{
            border: 1px dashed rgba(140, 134, 120, 0.34);
            background: rgba(255, 255, 255, 0.45);
            color: var(--text-color-light);
            font: inherit; font-size: 10.5px; font-weight: 600;
            padding: 1.5px 7px; border-radius: 999px;
            cursor: pointer; white-space: nowrap;
            transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
        }}
        .sp2-ghost-chip:hover {{
            border-color: var(--plan-date-color);
            color: var(--plan-date-color);
            background: rgba(77, 138, 96, 0.09);
        }}
        html.night-mode .sp2-ghost-chip,
        body.night_mode .sp2-ghost-chip, body.nightMode .sp2-ghost-chip {{
            background: rgba(255, 255, 255, 0.05);
            border-color: rgba(255, 255, 255, 0.16);
        }}
        #daily-widgets-container {{
            display: grid;
            grid-template-columns: minmax(290px, 0.96fr) minmax(0, 1.38fr);
            align-items: stretch;
            gap: 14px;
            width: 100%;
            max-width: {DAILY_WIDGETS_MAX_WIDTH};
            margin: 0 auto {DAILY_WIDGETS_MARGIN_BOTTOM} auto;
            padding: 0 10px;
            box-sizing: border-box;
        }}
        #daily-widgets-container.single-widget {{
            grid-template-columns: minmax(0, 1fr);
        }}
        #daily-widgets-container > .daily-widget {{
            width: 100% !important;
            max-width: none !important;
            min-width: 0 !important;
            height: 100%;
            box-sizing: border-box;
        }}
        @media (max-width: 760px) {{
            #daily-widgets-container {{
                grid-template-columns: minmax(0, 1fr);
            }}
        }}
        .sp2-dated-total {{
            font-size: 11px; font-weight: 650; color: var(--plan-date-color);
            background: rgba(77, 138, 96, 0.11); padding: 1.5px 7px; border-radius: 999px;
            cursor: pointer; white-space: nowrap; font-variant-numeric: tabular-nums;
        }}
        .sp2-dated {{ display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }}
        .plan-row-item {{
            display: flex; flex-direction: column; gap: 6px;
            padding: 9px 11px 7px; border-radius: 12px; cursor: pointer;
            background: rgba(255, 255, 255, 0.86);
            border: 1px solid rgba(140, 134, 120, 0.22);
            color: var(--text-color);
            box-sizing: border-box;
            transition: transform 0.15s ease, border-color 0.18s ease, background-color 0.18s ease;
        }}
        .plan-row-item:hover {{
            border-color: rgba(77, 138, 96, 0.45);
            background: rgba(255, 255, 255, 0.96);
        }}
        .plan-row-item[data-state="running"] {{
            background: rgba(77, 138, 96, 0.13);
            border-color: rgba(77, 138, 96, 0.46);
        }}
        .plan-row-item[data-state="paused"] {{
            background: rgba(212, 148, 69, 0.13);
            border-color: rgba(212, 148, 69, 0.40);
        }}
        .plan-row-item[data-state="done"] {{
            background: rgba(77, 138, 96, 0.14);
            border-color: rgba(77, 138, 96, 0.38);
        }}
        .sp2-plan-main {{
            display: flex; align-items: center; gap: 8px; min-width: 0; pointer-events: none;
        }}
        .sp2-plan-icon {{
            width: 20px; height: 20px; border-radius: 999px; flex-shrink: 0;
            display: inline-flex; align-items: center; justify-content: center;
            font-size: 9.5px; font-weight: 800; line-height: 1;
            background: rgba(77, 138, 96, 0.14); color: var(--plan-date-color);
        }}
        .plan-row-item[data-state="running"] .sp2-plan-icon {{
            background: var(--plan-date-color); color: #fff;
            animation: sp2-dot-pulse 1.6s ease-in-out infinite;
        }}
        .plan-row-item[data-state="paused"] .sp2-plan-icon {{
            background: rgba(212, 148, 69, 0.22); color: #9A5E14;
        }}
        .plan-row-item[data-state="done"] .sp2-plan-icon {{
            background: #3D8B5B; color: #fff; font-size: 11px;
        }}
        .sp2-plan-subj {{
            flex: 1 1 auto; min-width: 0; text-align: left;
            font-size: 13px; font-weight: 640; color: var(--text-color);
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
        }}
        .plan-row-item[data-state="done"] .sp2-plan-subj {{
            opacity: 0.78;
        }}
        .sp2-plan-badge {{
            flex: 0 0 auto; font-size: 11.5px; font-weight: 680;
            padding: 2px 8px; border-radius: 999px; white-space: nowrap;
            font-variant-numeric: tabular-nums;
            background: rgba(140, 134, 120, 0.12); color: var(--text-color);
        }}
        .plan-row-item[data-state="running"] .sp2-plan-badge {{
            background: var(--plan-date-color); color: #fff;
        }}
        .plan-row-item[data-state="paused"] .sp2-plan-badge {{
            background: rgba(212, 148, 69, 0.22); color: #8A5311;
        }}
        .plan-row-item[data-state="done"] .sp2-plan-badge {{
            background: rgba(77, 138, 96, 0.18); color: #245B38; font-weight: 720;
        }}
        .sp2-plan-prog {{
            width: 100%; height: 3.5px; border-radius: 999px; overflow: hidden;
            background: rgba(140, 134, 120, 0.16); pointer-events: none;
        }}
        .sp2-plan-prog-fill {{
            height: 100%; border-radius: 999px;
            background: linear-gradient(90deg, {_cl["blue"]}, {_cl["blue_bright"]});
            transition: width 0.35s ease;
        }}
        .plan-row-item[data-state="paused"] .sp2-plan-prog-fill {{ background: #D49445; }}
        .plan-row-item[data-state="done"] .sp2-plan-prog-fill {{ background: #4E9F6E; }}
        html.night-mode .plan-row-item,
        body.night_mode .plan-row-item, body.nightMode .plan-row-item {{
            background: rgba(255, 255, 255, 0.08);
            border-color: rgba(255, 255, 255, 0.13);
        }}
        html.night-mode .plan-row-item:hover,
        body.night_mode .plan-row-item:hover, body.nightMode .plan-row-item:hover {{
            background: rgba(255, 255, 255, 0.12);
            border-color: rgba(143, 212, 164, 0.42);
        }}
        html.night-mode .plan-row-item[data-state="running"],
        body.night_mode .plan-row-item[data-state="running"], body.nightMode .plan-row-item[data-state="running"],
        html.night-mode .plan-row-item[data-state="done"],
        body.night_mode .plan-row-item[data-state="done"], body.nightMode .plan-row-item[data-state="done"] {{
            background: rgba(111, 179, 130, 0.18);
            border-color: rgba(143, 212, 164, 0.36);
        }}
        html.night-mode .plan-row-item[data-state="done"] .sp2-plan-badge,
        body.night_mode .plan-row-item[data-state="done"] .sp2-plan-badge, body.nightMode .plan-row-item[data-state="done"] .sp2-plan-badge {{
            background: rgba(111, 179, 130, 0.24); color: #A6EAC0;
        }}
        html.night-mode .plan-row-item[data-state="paused"] .sp2-plan-badge,
        body.night_mode .plan-row-item[data-state="paused"] .sp2-plan-badge, body.nightMode .plan-row-item[data-state="paused"] .sp2-plan-badge {{
            color: #F5D58A;
        }}
        html.night-mode .sp2-plan-badge,
        body.night_mode .sp2-plan-badge, body.nightMode .sp2-plan-badge {{
            background: rgba(255, 255, 255, 0.10);
        }}
        @keyframes sp2-dot-pulse {{
            0%, 100% {{ transform: scale(1); opacity: 1; }}
            50% {{ transform: scale(1.12); opacity: 0.78; }}
        }}
    </style>
    """

    plan_widget_html = ""; fact_widget_html = ""
    if show_study_plan:
        try: plan_widget_html = generate_learning_plan_widget(learning_plan_data, upgraded_state=upgraded_plan_state)
        except Exception as e: print(f"ERROR generating plan widget: {e}"); traceback.print_exc(); plan_widget_html = "<!-- Error -->"
    if show_daily_fact:
        try: fact_widget_html = generate_todo_widget() if widget_content == "tasks" else generate_fact_widget(fact_theme, display_fact_index, settings=settings)
        except Exception as e: print(f"ERROR generating fact widget: {e}"); traceback.print_exc(); fact_widget_html = "<!-- Error -->"

    enabled_widget_count = int(show_study_plan) + int(show_daily_fact)
    container_class = "single-widget" if enabled_widget_count == 1 else ""
    container_html = f'''<div id="daily-widgets-container" class="{container_class}">{plan_widget_html}{fact_widget_html}</div>'''

    return css_styles + container_html
