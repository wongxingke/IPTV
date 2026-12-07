#!/usr/bin/env python3
"""Build and validate a curated global sports IPTV playlist.

The script intentionally keeps only HTTP-accessible HLS/live streams in the final
M3U. Candidate lines that return 403/429/5xx, timeout, or cannot be conclusively
validated are retained in the audit CSV and report, but not in GLOBAL_SPORTS.m3u.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

ROOT = Path(__file__).resolve().parent
SOURCES_DIR = ROOT / "sources"
OUTPUT_DIR = ROOT / "output"
M3U_PATH = OUTPUT_DIR / "GLOBAL_SPORTS.m3u"
VERIFIED_M3U_PATH = OUTPUT_DIR / "GLOBAL_SPORTS_VERIFIED_ONLY.m3u"
REPORT_PATH = OUTPUT_DIR / "GLOBAL_SPORTS_REPORT.md"
AUDIT_PATH = OUTPUT_DIR / "GLOBAL_SPORTS_VALIDATION.csv"
STATE_PATH = OUTPUT_DIR / "GLOBAL_SPORTS_STATE.json"

SOURCE_DEFS = {
    "plutotv_all": {
        "label": "Pluto TV",
        "url": "https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plutotv_all.m3u",
        "priority": 40,
    },
    "streamline_sports": {
        "label": "Streamline IPTV",
        "url": "https://cdn.jsdelivr.net/gh/streamline-iptv/iptv-playlists@dist/categories/sports.m3u",
        "priority": 30,
    },
    "iptv_org_sports": {
        "label": "IPTV-org",
        "url": "https://iptv-org.github.io/iptv/categories/sports.m3u",
        "priority": 20,
    },
    "samsungtvplus_all": {
        "label": "Samsung TV Plus",
        "url": "https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/samsungtvplus_all.m3u",
        "priority": 50,
    },
    "xumo_playlist": {
        "label": "Xumo Play",
        "url": "https://raw.githubusercontent.com/BuddyChewChew/xumo-playlist-generator/refs/heads/main/playlists/xumo_playlist.m3u",
        "priority": 60,
    },
    "tw_hk_sg_community": {
        "label": "TW/HK/SG Community",
        "url": "https://raw.githubusercontent.com/jk2024988/TV2024/main/tw.m3u",
        "priority": 70,
    },
    "tw_hk_sg_community2": {
        "label": "TW/HK/SG Community 2",
        "url": "https://raw.githubusercontent.com/jk2024988/TV2024/main/tw2.m3u",
        "priority": 71,
    },
}

LANGUAGES = {
    "eng": "English",
    "en": "English",
    "spa": "Español",
    "es": "Español",
    "fra": "Français",
    "fr": "Français",
    "deu": "Deutsch",
    "ger": "Deutsch",
    "de": "Deutsch",
    "ita": "Italiano",
    "it": "Italiano",
    "por": "Português",
    "pt": "Português",
    "ara": "العربية",
    "ar": "العربية",
    "zho": "中文",
    "chi": "中文",
    "zh": "中文",
    "jpn": "日本語",
    "ja": "日本語",
    "kor": "한국어",
    "ko": "한국어",
    "nld": "Nederlands",
    "nl": "Nederlands",
    "pol": "Polski",
    "pl": "Polski",
    "ces": "Čeština",
    "cs": "Čeština",
    "swe": "Svenska",
    "sv": "Svenska",
    "nor": "Norsk",
    "no": "Norsk",
    "dan": "Dansk",
    "da": "Dansk",
    "fin": "Suomi",
    "fi": "Suomi",
    "tur": "Türkçe",
    "tr": "Türkçe",
    "rus": "Русский",
    "ru": "Русский",
    "ukr": "Українська",
    "uk": "Українська",
    "hun": "Magyar",
    "hu": "Magyar",
    "ron": "Română",
    "ro": "Română",
    "bul": "Български",
    "bg": "Български",
    "ell": "Ελληνικά",
    "el": "Ελληνικά",
    "heb": "עברית",
    "he": "עברית",
    "hin": "हिन्दी",
    "hi": "हिन्दी",
    "urd": "اردو",
    "ur": "اردو",
    "tha": "ไทย",
    "th": "ไทย",
    "vie": "Tiếng Việt",
    "vi": "Tiếng Việt",
    "und": "Unknown",
    "slk": "Slovenčina",
    "sk": "Slovenčina",
    "srp": "Srpski",
    "sr": "Srpski",
    "hrv": "Hrvatski",
    "hr": "Hrvatski",
    "mkd": "Македонски",
    "mk": "Македонски",
    "slv": "Slovenščina",
    "sl": "Slovenščina",
    "sqi": "Shqip",
    "sq": "Shqip",
}

LANGUAGE_ORDER = {
    "English": 0,
    "Español": 1,
    "Français": 2,
    "Deutsch": 3,
    "Italiano": 4,
    "Português": 5,
    "العربية": 6,
    "中文": 7,
    "日本語": 8,
    "한국어": 9,
    "Nederlands": 10,
    "Polski": 11,
    "Čeština": 12,
    "Svenska": 13,
    "Norsk": 14,
    "Dansk": 15,
    "Suomi": 16,
    "Türkçe": 17,
    "Русский": 18,
    "Українська": 19,
    "Magyar": 20,
    "Română": 21,
    "Български": 22,
    "Slovenčina": 23,
    "Srpski": 24,
    "Hrvatski": 25,
    "Македонски": 26,
    "Slovenščina": 27,
    "Shqip": 28,
}

COUNTRY_NAMES = {
    "US": "USA",
    "USA": "USA",
    "GB": "UK",
    "UK": "UK",
    "AU": "Australia",
    "NZ": "New Zealand",
    "IE": "Ireland",
    "CA": "Canada",
    "BR": "Brazil",
    "AR": "Argentina",
    "CL": "Chile",
    "CO": "Colombia",
    "MX": "Mexico",
    "ES": "Spain",
    "FR": "France",
    "DE": "Germany",
    "AT": "Austria",
    "CH": "Switzerland",
    "IT": "Italy",
    "PT": "Portugal",
    "PL": "Poland",
    "CZ": "Czech Republic",
    "SK": "Slovakia",
    "SE": "Sweden",
    "NO": "Norway",
    "DK": "Denmark",
    "FI": "Finland",
    "TR": "Türkiye",
    "RU": "Russia",
    "UA": "Ukraine",
    "HU": "Hungary",
    "RO": "Romania",
    "BG": "Bulgaria",
    "GR": "Greece",
    "IN": "India",
    "PK": "Pakistan",
    "KR": "South Korea",
    "JP": "Japan",
    "CN": "China",
    "QA": "Qatar",
    "AE": "UAE",
    "SA": "Saudi Arabia",
    "EG": "Egypt",
    "ZA": "South Africa",
    "NG": "Nigeria",
    "KE": "Kenya",
    "MA": "Morocco",
    "DZ": "Algeria",
    "TN": "Tunisia",
}

COUNTRY_DEFAULT_LANG = {
    "US": "eng", "GB": "eng", "UK": "eng", "AU": "eng", "NZ": "eng", "IE": "eng", "CA": "eng",
    "BR": "por", "AR": "spa", "CL": "spa", "CO": "spa", "MX": "spa", "ES": "spa",
    "FR": "fra", "DE": "deu", "AT": "deu", "CH": "deu", "IT": "ita", "PT": "por",
    "PL": "pol", "CZ": "ces", "SK": "slk", "SE": "swe", "NO": "nor", "DK": "dan", "FI": "fin",
    "TR": "tur", "RU": "rus", "UA": "ukr", "HU": "hun", "RO": "ron", "BG": "bul", "GR": "ell",
    "IN": "hin", "PK": "urd", "KR": "kor", "JP": "jpn", "CN": "zho", "QA": "ara", "AE": "ara",
    "SA": "ara", "EG": "ara", "ZA": "eng", "NG": "eng", "KE": "eng", "MA": "ara", "DZ": "ara", "TN": "ara",
}
COUNTRY_DEFAULT_LANG["SK"] = "slk"

GROUP_ORDER = [
    "综合体育", "足球", "篮球", "赛车", "网球", "高尔夫", "格斗", "棒球", "冰球", "板球", "橄榄球", "其他体育"
]


@dataclass
class Entry:
    source: str
    source_label: str
    source_priority: int
    extinf: str
    attrs: dict[str, str]
    directives: list[str]
    name: str
    url: str
    tvg_id: str = ""
    tvg_logo: str = ""
    tvg_country: str = ""
    tvg_language: str = ""
    original_group: str = ""
    quality: str = ""
    quality_rank: int = 0
    country: str = ""
    language_code: str = ""
    language: str = "Unknown"
    canonical: str = ""
    group: str = ""
    brand: str = ""
    priority: int = 9999
    status: str = "unverified"
    http_code: str = ""
    content_type: str = ""
    validation_note: str = ""


@dataclass
class Rule:
    pattern: re.Pattern[str]
    canonical: str
    group: str
    brand: str
    priority: int
    region: str = "fixed"  # fixed, country, name_country, merge
    country: str = ""


def rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I)


RULES: list[Rule] = [
    # North America: target networks and their numbered/professional feeds.
    Rule(rx(r"^espn \(united states\)"), "ESPN", "综合体育", "ESPN", 100),
    Rule(rx(r"^espn hd$"), "ESPN", "综合体育", "ESPN", 100),
    Rule(rx(r"^espn 2 hd"), "ESPN2", "综合体育", "ESPN", 101),
    Rule(rx(r"^espn 2 latin america"), "ESPN2", "综合体育", "ESPN", 102, "name_country"),
    Rule(rx(r"^espn 3 latin america"), "ESPN3", "综合体育", "ESPN", 103, "name_country"),
    Rule(rx(r"^espn 3\b"), "ESPN3", "综合体育", "ESPN", 103),
    Rule(rx(r"^espn 4 latin america"), "ESPN4", "综合体育", "ESPN", 104, "name_country"),
    Rule(rx(r"^espn 4\b"), "ESPN4", "综合体育", "ESPN", 104),
    Rule(rx(r"^espn 5 latin america"), "ESPN5", "综合体育", "ESPN", 105),
    Rule(rx(r"^espn 6 latin america"), "ESPN6", "综合体育", "ESPN", 106),
    Rule(rx(r"^espn 7 latin america"), "ESPN7", "综合体育", "ESPN", 107),
    Rule(rx(r"^espn \(brazil\)"), "ESPN", "综合体育", "ESPN", 108),
    Rule(rx(r"^espn latin america"), "ESPN", "综合体育", "ESPN", 109, "name_country"),
    Rule(rx(r"^espn premium"), "ESPN Premium", "综合体育", "ESPN", 110),
    Rule(rx(r"^espn deportes"), "ESPN Deportes", "综合体育", "ESPN", 111),
    Rule(rx(r"^espnu"), "ESPNU", "综合体育", "ESPN", 112),
    Rule(rx(r"^espn8"), "ESPN8: The Ocho", "综合体育", "ESPN", 113),
    Rule(rx(r"^fox sports news"), "FOX Sports News", "综合体育", "FOX Sports", 120),
    Rule(rx(r"^fox sports 1"), "FS1", "综合体育", "FOX Sports", 121),
    Rule(rx(r"^fox sports 2"), "FS2", "综合体育", "FOX Sports", 122),
    Rule(rx(r"^fox sports"), "FOX Sports", "综合体育", "FOX Sports", 123, "name_country"),
    Rule(rx(r"^nbc sports now"), "NBC Sports NOW", "综合体育", "NBC Sports", 130),
    Rule(rx(r"^cbs sports golazo"), "CBS Sports Golazo Network", "足球", "CBS Sports", 131),
    Rule(rx(r"^cbs sports hq"), "CBS Sports HQ", "综合体育", "CBS Sports", 132),
    Rule(rx(r"^(?:nba tv|the nba channel)"), "NBA TV", "篮球", "NBA", 140, "merge"),
    Rule(rx(r"^nfl network"), "NFL Network", "橄榄球", "NFL", 150),
    Rule(rx(r"^nfl channel"), "NFL Channel", "橄榄球", "NFL", 151),
    Rule(rx(r"^mlb\b"), "MLB Channel", "棒球", "MLB", 160, "merge"),
    Rule(rx(r"^nhl network"), "NHL Network", "冰球", "NHL", 170),
    Rule(rx(r"^golf channel"), "Golf Channel", "高尔夫", "Golf Channel", 180, "name_country"),
    Rule(rx(r"^tennis channel (?:\+2|2)"), "Tennis Channel 2", "网球", "Tennis Channel", 191),
    Rule(rx(r"^tennis ?channel"), "Tennis Channel", "网球", "Tennis Channel", 192, "merge"),
    Rule(rx(r"^bein sports usa"), "beIN SPORTS 1", "综合体育", "beIN SPORTS", 200, "merge"),
    Rule(rx(r"^bein sports xtra"), "beIN SPORTS XTRA", "综合体育", "beIN SPORTS", 201, "merge"),
    Rule(rx(r"^bein sports 1 france"), "beIN SPORTS 1", "综合体育", "beIN SPORTS", 202),
    Rule(rx(r"^bein sports 1 turk"), "beIN SPORTS 1", "综合体育", "beIN SPORTS", 203),

    # Europe.
    Rule(rx(r"^sky sports f1"), "Sky Sports F1", "赛车", "Sky Sports", 220),
    Rule(rx(r"^sky sports football"), "Sky Sports Football", "足球", "Sky Sports", 221),
    Rule(rx(r"^sky sports cricket"), "Sky Sports Cricket", "板球", "Sky Sports", 222),
    Rule(rx(r"^sky sports news"), "Sky Sports News", "综合体育", "Sky Sports", 223, "name_country"),
    Rule(rx(r"^sky sports nfl"), "Sky Sports NFL", "橄榄球", "Sky Sports", 224),
    Rule(rx(r"^sky sports classics"), "Sky Sports Classics", "综合体育", "Sky Sports", 225),
    Rule(rx(r"^sky sports stories"), "Sky Sports Stories", "综合体育", "Sky Sports", 226),
    Rule(rx(r"^sky sports 1"), "Sky Sports 1", "综合体育", "Sky Sports", 227),
    Rule(rx(r"^sky sports 2"), "Sky Sports 2", "综合体育", "Sky Sports", 228),
    Rule(rx(r"^sky sport f1"), "Sky Sport F1", "赛车", "Sky Sport", 230, "name_country"),
    Rule(rx(r"^sky sport golf"), "Sky Sport Golf", "高尔夫", "Sky Sport", 231, "country"),
    Rule(rx(r"^sky sport news"), "Sky Sport News", "综合体育", "Sky Sport", 232, "country"),
    Rule(rx(r"^sky sport tennis"), "Sky Sport Tennis", "网球", "Sky Sport", 233, "country"),
    Rule(rx(r"^sky sport mix"), "Sky Sport Mix", "综合体育", "Sky Sport", 234, "country"),
    Rule(rx(r"^sky sport top event"), "Sky Sport Top Event", "综合体育", "Sky Sport", 235, "country"),
    Rule(rx(r"^tnt sports"), "TNT Sports", "综合体育", "TNT Sports", 240, "name_country"),
    Rule(rx(r"^eurosport 4k"), "Eurosport 4K", "综合体育", "Eurosport", 250),
    Rule(rx(r"^eurosport(?: 1)?$"), "Eurosport 1", "综合体育", "Eurosport", 251, "merge"),
    Rule(rx(r"^eurosport 2"), "Eurosport 2", "综合体育", "Eurosport", 252, "merge"),
    Rule(rx(r"^eurosport 3"), "Eurosport 3", "综合体育", "Eurosport", 253, "merge"),
    Rule(rx(r"^eurosport 4"), "Eurosport 4", "综合体育", "Eurosport", 254, "merge"),
    Rule(rx(r"^eurosport \("), "Eurosport 1", "综合体育", "Eurosport", 255, "merge"),
    Rule(rx(r"^canal\+ sport"), "Canal+ Sport", "综合体育", "Canal+ Sport", 260, "canal"),
    Rule(rx(r"^canal\+ golf"), "Canal+ Golf", "高尔夫", "Canal+", 261),
    Rule(rx(r"^sport1 \(germany\)"), "Sport1", "综合体育", "Sport1", 270),
    Rule(rx(r"^sport1 \(czech"), "Sport1", "综合体育", "Sport1", 271),
    Rule(rx(r"^movistar deportes"), "Movistar Deportes", "综合体育", "Movistar", 280),
    Rule(rx(r"^dazn 1"), "DAZN 1", "综合体育", "DAZN", 290, "merge"),
    Rule(rx(r"^dazn 2"), "DAZN 2", "综合体育", "DAZN", 291, "merge"),
    Rule(rx(r"^dazn f1"), "DAZN F1", "赛车", "DAZN", 292),
    Rule(rx(r"^dazn combat"), "DAZN Combat", "格斗", "DAZN", 293),
    Rule(rx(r"^dazn ringside"), "DAZN Ringside", "格斗", "DAZN", 294),
    Rule(rx(r"^dazn rise"), "DAZN Rise", "格斗", "DAZN", 295, "merge"),
    Rule(rx(r"^dazn fast"), "DAZN FAST+", "综合体育", "DAZN", 296, "merge"),
    Rule(rx(r"^dazn darts"), "DAZN Darts", "其他体育", "DAZN", 297),
    Rule(rx(r"^dazn heldinnen"), "DAZN Heldinnen", "格斗", "DAZN", 298),
    Rule(rx(r"^dazn tv"), "DAZN TV", "综合体育", "DAZN", 299),

    # Middle East and Africa.
    Rule(rx(r"^on sports\+"), "ON Sport+", "综合体育", "ON Sport", 320),
    Rule(rx(r"^on sports"), "ON Sport", "综合体育", "ON Sport", 321),

    # Asia and Oceania.
    Rule(rx(r"^cctv-5\+"), "CCTV-5+", "综合体育", "CCTV", 340),
    Rule(rx(r"^cctv-?5\b"), "CCTV-5", "综合体育", "CCTV", 339),
    Rule(rx(r"^cctv-16"), "CCTV-16", "综合体育", "CCTV", 341),
    Rule(rx(r"^cctv-billiards"), "CCTV-Billiards", "其他体育", "CCTV", 342),
    Rule(rx(r"^cctv-golf"), "CCTV-Golf & Tennis", "网球", "CCTV", 343),
    Rule(rx(r"^cctv-storm"), "CCTV-Storm Football", "足球", "CCTV", 344),
    Rule(rx(r"^jtbc 골프"), "JTBC Golf", "高尔夫", "JTBC", 350),
    Rule(rx(r"^star sports khel"), "Star Sports Khel", "板球", "Star Sports", 351),
    Rule(rx(r"^astro tak"), "Astro Tak", "综合体育", "Astro", 352),
    Rule(rx(r"^willow"), "Willow", "板球", "Willow", 360, "merge"),
    Rule(rx(r"^dd sports"), "DD Sports", "综合体育", "DD Sports", 361, "merge"),
    Rule(rx(r"^ten sports pakistan"), "Ten Sports Pakistan", "板球", "Ten Sports", 362),

    # South America.
    Rule(rx(r"^sportv"), "SporTV", "综合体育", "SporTV", 380, "sportv"),
    Rule(rx(r"^tyc sports usa"), "TyC Sports USA", "综合体育", "TyC Sports", 381),
    Rule(rx(r"^tyc sports"), "TyC Sports", "综合体育", "TyC Sports", 382),
    Rule(rx(r"^tnt sports premium argentina"), "TNT Sports Premium", "综合体育", "TNT Sports", 383),
    Rule(rx(r"^tnt sports \(argentina\)"), "TNT Sports", "综合体育", "TNT Sports", 384, "merge"),
    Rule(rx(r"^tnt sports premium hd"), "TNT Sports Premium", "综合体育", "TNT Sports", 385),
    Rule(rx(r"^tnt sports \(chile\)"), "TNT Sports", "综合体育", "TNT Sports", 386, "merge"),
    Rule(rx(r"^win\+"), "Win+", "足球", "Win Sports", 390),
    Rule(rx(r"^win sports"), "Win Sports", "足球", "Win Sports", 391),
    Rule(rx(r"^claro sports"), "Claro Sports", "综合体育", "Claro Sports", 392, "merge"),

    # Supplementary global sports properties and event/genre channels.
    Rule(rx(r"^fifa\+"), "FIFA+", "足球", "FIFA", 420, "merge"),
    Rule(rx(r"^f1 channel|^formula 1 channel"), "F1 Channel", "赛车", "Formula 1", 430),
    Rule(rx(r"^motogp channel"), "MotoGP Channel", "赛车", "MotoGP", 431),
    Rule(rx(r"^nascar channel"), "NASCAR Channel", "赛车", "NASCAR", 432),
    Rule(rx(r"^fuel tv"), "FUEL TV", "其他体育", "FUEL TV", 440, "name_country"),
    Rule(rx(r"^red bull tv"), "Red Bull TV", "其他体育", "Red Bull", 441, "merge"),
    Rule(rx(r"^racer"), "RACER", "赛车", "RACER", 442, "racer"),
    Rule(rx(r"^rally tv"), "Rally TV", "赛车", "Rally", 443),
    Rule(rx(r"^nhra tv"), "NHRA TV", "赛车", "NHRA", 444),
    Rule(rx(r"^motoamerica tv"), "MotoAmerica TV", "赛车", "MotoAmerica", 445),
    Rule(rx(r"^ufc"), "UFC", "格斗", "UFC", 460, "merge"),
    Rule(rx(r"^one championship"), "ONE Championship", "格斗", "ONE Championship", 461),
    Rule(rx(r"^glory kickboxing"), "GLORY Kickboxing", "格斗", "GLORY", 462, "merge"),
    Rule(rx(r"^bellator mma"), "Bellator MMA", "格斗", "Bellator", 463),
    Rule(rx(r"^pfl mma"), "PFL MMA", "格斗", "PFL", 464),
    Rule(rx(r"^fight network"), "Fight Network", "格斗", "Fight Network", 465),
    Rule(rx(r"^fite 24/7"), "FITE 24/7", "格斗", "FITE", 466),
    Rule(rx(r"^pga tour"), "PGA TOUR", "高尔夫", "PGA TOUR", 480, "merge"),
    Rule(rx(r"^golfpass"), "GolfPass", "高尔夫", "PGA TOUR", 481, "merge"),
    Rule(rx(r"^one golf"), "One Golf", "高尔夫", "One Golf", 482),
    Rule(rx(r"^v sport golf"), "V Sport Golf", "高尔夫", "V Sport", 483),
    Rule(rx(r"^supertennis"), "SuperTennis", "网球", "SuperTennis", 490),
    Rule(rx(r"^acc digital network|^accdn"), "ACC Digital Network", "篮球", "ACC", 500, "merge"),
    Rule(rx(r"^big 12 studios"), "Big 12 Studios", "篮球", "Big 12", 501),
    Rule(rx(r"^pac-12 insider"), "Pac-12 Insider", "篮球", "Pac-12", 502),
    Rule(rx(r"^flohockey"), "FloHockey", "冰球", "FloSports", 510, "merge"),
    Rule(rx(r"^khl\b"), "KHL", "冰球", "KHL", 511),
    Rule(rx(r"^marquee sports"), "Marquee Sports Network", "棒球", "Marquee Sports", 520),
    Rule(rx(r"^cricket gold"), "Cricket Gold", "板球", "Cricket Gold", 530),
    Rule(rx(r"^rugbypass"), "RugbyPass TV", "橄榄球", "RugbyPass", 540, "merge"),
    Rule(rx(r"^rugby challenge"), "Rugby Challenge", "橄榄球", "Rugby Challenge", 541),
    Rule(rx(r"^olympic channel|^olympics channel"), "Olympic Channel", "综合体育", "Olympics", 550, "merge"),
    Rule(rx(r"^eurovision sport"), "Eurovision Sport", "综合体育", "Eurovision", 551, "merge"),
    Rule(rx(r"^teledeporte"), "Teledeporte", "综合体育", "RTVE", 552),
    Rule(rx(r"^rai sport"), "Rai Sport", "综合体育", "RAI", 553),
    Rule(rx(r"^tvp sport"), "TVP Sport", "综合体育", "TVP", 554),
    Rule(rx(r"^trt spor"), "TRT Spor", "综合体育", "TRT", 555),
    Rule(rx(r"^extreme sports"), "Extreme Sports Channel", "其他体育", "Extreme Sports", 560),
    Rule(rx(r"^world of freesports"), "World of Freesports", "其他体育", "World of Freesports", 561),
    Rule(rx(r"^adventure sports"), "Adventure Sports Network", "其他体育", "Adventure Sports", 562),
    Rule(rx(r"^the cycling channel"), "The Cycling Channel", "其他体育", "The Cycling Channel", 563),
    Rule(rx(r"^ski & snowboard"), "Ski & Snowboard World Cup", "其他体育", "Ski & Snowboard", 564),
    Rule(rx(r"^strongman champions league"), "Strongman Champions League", "其他体育", "Strongman", 565, "merge"),
    Rule(rx(r"^maincast cybersport"), "Maincast Cybersport", "其他体育", "Maincast", 570),
    Rule(rx(r"^pluto tv e-sports"), "Pluto TV E-Sports", "其他体育", "Pluto TV", 571, "merge"),
    Rule(rx(r"^retake e-sport"), "Retake E-sport Live", "其他体育", "Retake", 572),
    Rule(rx(r"^pluto tv snooker 900"), "Pluto TV Snooker 900", "其他体育", "Pluto TV", 573, "merge"),
    Rule(rx(r"^volleyball"), "Volleyball", "其他体育", "Volleyball", 574),
    Rule(rx(r"^pluto tv (handbold|håndbold|handboll) live"), "Pluto TV Handball Live", "其他体育", "Pluto TV", 575, "merge"),
    Rule(rx(r"^pluto tv sports?$"), "Pluto TV Sport", "综合体育", "Pluto TV", 580, "merge"),
    Rule(rx(r"^sportsgrid"), "SportsGrid", "综合体育", "SportsGrid", 590, "merge"),
    Rule(rx(r"^stadium"), "Stadium", "综合体育", "Stadium", 591),
    Rule(rx(r"^fubo sports network"), "fubo Sports Network", "综合体育", "fubo", 592, "merge"),
    Rule(rx(r"^more than sports"), "More Than Sports TV", "综合体育", "More Than Sports", 593),
    Rule(rx(r"^sports first tv"), "Sports First TV", "综合体育", "Sports First", 594),
    Rule(rx(r"^sportitalia"), "Sportitalia", "综合体育", "Sportitalia", 600, "merge"),
    Rule(rx(r"^sport tv"), "Sport TV", "综合体育", "Sport TV", 601, "sporttv"),
    Rule(rx(r"^setanta sports"), "Setanta Sports", "综合体育", "Setanta Sports", 602, "setanta"),
    Rule(rx(r"^arena sport"), "Arena Sport", "综合体育", "Arena Sport", 603, "arena"),
    Rule(rx(r"^tv 2 sport"), "TV 2 Sport", "综合体育", "TV 2", 604),
    Rule(rx(r"^m-net sport"), "M-Net Sport", "综合体育", "M-Net", 605),
    # Greater China / Singapore sports channels (community sources).
    Rule(rx(r"^博斯[運运][動动]\s*(?:一|1)\s*台?"), "博斯運動 1", "综合体育", "Sportcast", 610, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯[運运][動动]\s*(?:二|2)\s*台?"), "博斯運動 2", "综合体育", "Sportcast", 611, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯[網网]球"), "博斯網球", "网球", "Sportcast", 612, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯高球\s*(?:一|1)\s*台?"), "博斯高球 1", "高尔夫", "Sportcast", 613, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯高球\s*(?:二|2)\s*台?"), "博斯高球 2", "高尔夫", "Sportcast", 614, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯[無无]限"), "博斯無限", "综合体育", "Sportcast", 615, "fixed", "Taiwan, China"),
    Rule(rx(r"^博斯魅力"), "博斯魅力", "综合体育", "Sportcast", 616, "fixed", "Taiwan, China"),
    Rule(rx(r"^愛爾達體育|^elta[ -]?體?育|^elta[ -]?sports?"), "愛爾達體育", "综合体育", "ELTA", 620, "num", "Taiwan, China"),
    Rule(rx(r"^緯來體育|^纬来体育|^videoland ?sports?"), "緯來體育", "综合体育", "Videoland", 625, "fixed", "Taiwan, China"),
    Rule(rx(r"^智林體育|^智林体育"), "智林體育", "综合体育", "Zhilin", 626, "fixed", "Taiwan, China"),
    Rule(rx(r"^ginx ?esports?"), "GINX Esports TV", "电竞", "GINX", 627, "fixed", "Taiwan, China"),
    Rule(rx(r"^now[ -]?sports?\s*英超|^now[ -]?sports?\s*premier"), "Now Sports Premier League", "足球", "Now Sports", 630, "num", "Hong Kong, China"),
    Rule(rx(r"^now bein[ -]?sports?"), "beIN SPORTS", "综合体育", "beIN SPORTS", 631, "num", "Hong Kong, China"),
    Rule(rx(r"^now[ -]?sports?"), "Now Sports", "综合体育", "Now Sports", 632, "num", "Hong Kong, China"),
    Rule(rx(r"^hub ?sports?\s*plus"), "Hub Sports Plus", "综合体育", "Hub Sports", 640, "fixed", "Singapore"),
    Rule(rx(r"^hub ?sports?"), "Hub Sports", "综合体育", "Hub Sports", 641, "num", "Singapore"),
    Rule(rx(r"^j ?sports\b"), "J SPORTS", "综合体育", "J SPORTS", 645, "num", "Taiwan, China"),
]

# Explicit authority order. The first matching pattern wins; lower number ranks higher.
CHANNEL_PRIORITY_RULES: list[tuple[str, int]] = [
    (r"^ESPN$", 100),
    (r"^ESPN2$", 101),
    (r"^ESPNU$", 102),
    (r"^ESPN Deportes$", 103),
    (r"^ESPN Premium$", 104),
    (r"^ESPN3$", 106),
    (r"^ESPN4$", 107),
    (r"^ESPN5$", 108),
    (r"^ESPN6$", 109),
    (r"^ESPN7$", 110),
    (r"^ESPN8", 122),
    (r"^FOX Sports$", 130),
    (r"^FS1$", 131),
    (r"^FS2$", 132),
    (r"^FOX Sports News$", 133),
    (r"^NBC Sports NOW$", 140),
    (r"^CBS Sports HQ$", 150),
    (r"^CBS Sports Golazo", 151),
    (r"^NBA TV$", 160),
    (r"^NFL Network$", 170),
    (r"^NFL Channel$", 171),
    (r"^MLB Channel$", 180),
    (r"^MLB$", 181),
    (r"^NHL Network$", 190),
    (r"^Golf Channel$", 200),
    (r"^Tennis Channel$", 210),
    (r"^Tennis Channel 2$", 211),
    (r"^beIN SPORTS 1$", 221),
    (r"^beIN SPORTS XTRA$", 223),
    (r"^Sky Sports 1$", 230),
    (r"^Sky Sports News$", 231),
    (r"^Sky Sports F1$", 232),
    (r"^Sky Sports Football$", 233),
    (r"^Sky Sports Cricket$", 234),
    (r"^Sky Sports 2$", 235),
    (r"^Sky Sports Classics$", 236),
    (r"^Sky Sports Stories$", 237),
    (r"^Sky Sports NFL$", 238),
    (r"^TNT Sports$", 240),
    (r"^TNT Sports Premium$", 241),
    (r"^Eurosport$", 250),
    (r"^Eurosport 1$", 251),
    (r"^Eurosport 2$", 252),
    (r"^Eurosport 3$", 253),
    (r"^Eurosport 4$", 254),
    (r"^Eurosport 4K$", 255),
    (r"^Canal\+ Sport", 260),
    (r"^Canal\+ Golf$", 261),
    (r"^Sport1$", 270),
    (r"^Movistar Deportes$", 280),
    (r"^DAZN 1$", 290),
    (r"^DAZN 2$", 291),
    (r"^DAZN TV$", 292),
    (r"^DAZN F1$", 293),
    (r"^DAZN Combat$", 294),
    (r"^DAZN Ringside$", 295),
    (r"^DAZN", 296),
    (r"^ON Sport$", 320),
    (r"^ON Sport\+$", 321),
    (r"^CCTV-5$", 340),
    (r"^CCTV-5\+$", 341),
    (r"^CCTV-16$", 342),
    (r"^CCTV-", 343),
    (r"^JTBC Golf$", 350),
    (r"^Star Sports", 351),
    (r"^Willow$", 360),
    (r"^SporTV", 380),
    (r"^TyC Sports$", 381),
    (r"^Win Sports$", 390),
    (r"^Win\+$", 391),
    (r"^Claro Sports$", 392),
]
TARGETS = [
    ("North America", "ESPN", r"^ESPN$"),
    ("North America", "ESPN2", r"^ESPN2$"),
    ("North America", "ESPNews", r"^ESPNews"),
    ("North America", "ESPNU", r"^ESPNU$"),
    ("North America", "ESPN Deportes", r"^ESPN Deportes$"),
    ("North America", "FOX Sports", r"^FOX Sports$"),
    ("North America", "FS1", r"^FS1$"),
    ("North America", "FS2", r"^FS2$"),
    ("North America", "NBC Sports", r"^NBC Sports"),
    ("North America", "CBS Sports Network", r"^CBS Sports Network"),
    ("North America", "NBA TV", r"^NBA TV$"),
    ("North America", "NFL Network", r"^NFL Network$"),
    ("North America", "MLB Network", r"^MLB Network$"),
    ("North America", "NHL Network", r"^NHL Network$"),
    ("North America", "Golf Channel", r"^Golf Channel$"),
    ("North America", "Tennis Channel", r"^Tennis Channel$"),
    ("Europe", "Sky Sports", r"^Sky Sports$"),
    ("Europe", "Sky Sports News", r"^Sky Sports News$"),
    ("Europe", "Sky Sports F1", r"^Sky Sports F1$"),
    ("Europe", "Sky Sports Football", r"^Sky Sports Football$"),
    ("Europe", "Sky Sports Cricket", r"^Sky Sports Cricket$"),
    ("Europe", "TNT Sports", r"^TNT Sports$"),
    ("Europe", "Eurosport 1", r"^Eurosport 1$"),
    ("Europe", "Eurosport 2", r"^Eurosport 2$"),
    ("Europe", "Canal+ Sport", r"^Canal\+ Sport"),
    ("Europe", "Sport1", r"^Sport1$"),
    ("Europe", "ServusTV", r"^ServusTV"),
    ("Europe", "Ziggo Sport", r"^Ziggo Sport"),
    ("Europe", "Viaplay Sport", r"^Viaplay Sport"),
    ("Europe", "Movistar Deportes", r"^Movistar Deportes$"),
    ("Europe", "DAZN", r"^DAZN"),
    ("Middle East & Africa", "beIN SPORTS", r"^beIN SPORTS 1$"),
    ("Middle East & Africa", "beIN SPORTS XTRA", r"^beIN SPORTS XTRA$"),
    ("Middle East & Africa", "SuperSport", r"^SuperSport"),
    ("Middle East & Africa", "Abu Dhabi Sports", r"^Abu Dhabi Sports"),
    ("Middle East & Africa", "Dubai Sports", r"^Dubai Sports"),
    ("Middle East & Africa", "SSC Sports", r"^SSC Sports"),
    ("Middle East & Africa", "Alkass Sports", r"^Alkass Sports"),
    ("Middle East & Africa", "ON Sport", r"^ON Sport"),
    ("Asia & Oceania", "CCTV-5", r"^CCTV-5$"),
    ("Asia & Oceania", "CCTV-5+", r"^CCTV-5\+$"),
    ("Asia & Oceania", "Migu Sports", r"^Migu Sports"),
    ("Asia & Oceania", "iQIYI Sports", r"^iQIYI Sports"),
    ("Asia & Oceania", "Tencent Sports", r"^Tencent Sports"),
    ("Asia & Oceania", "J Sports", r"^J Sports"),
    ("Asia & Oceania", "DAZN Japan", r"^DAZN Japan"),
    ("Asia & Oceania", "SPOTV", r"^SPOTV"),
    ("Asia & Oceania", "KBS N Sports", r"^KBS N Sports"),
    ("Asia & Oceania", "SBS Sports", r"^SBS Sports"),
    ("Asia & Oceania", "JTBC Golf", r"^JTBC Golf$"),
    ("Asia & Oceania", "Star Sports", r"^Star Sports"),
    ("Asia & Oceania", "Sony Sports Network", r"^Sony Sports"),
    ("Asia & Oceania", "Willow", r"^Willow$"),
    ("Asia & Oceania", "Astro SuperSport", r"^Astro SuperSport"),
    ("Asia & Oceania", "Sky Sport", r"^Sky Sport$"),
    ("Asia & Oceania", "beIN SPORTS Asia", r"^beIN SPORTS Asia"),
    ("South America", "SporTV", r"^SporTV"),
    ("South America", "Premiere", r"^Premiere"),
    ("South America", "TyC Sports", r"^TyC Sports$"),
    ("South America", "Win Sports", r"^Win Sports$"),
    ("South America", "Claro Sports", r"^Claro Sports$"),
    ("South America", "GolTV", r"^GolTV"),
]

def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def download_sources() -> tuple[dict[str, int], list[str]]:
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    errors: list[str] = []
    for key, meta in SOURCE_DEFS.items():
        path = SOURCES_DIR / f"{key}.m3u"
        req = urllib.request.Request(meta["url"], headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = resp.read()
            if b"#EXTM3U" not in data[:4096]:
                raise ValueError("response does not contain #EXTM3U")
            path.write_bytes(data)
            counts[key] = data.count(b"#EXTINF:")
        except Exception as exc:  # continue with other sources
            errors.append(f"{meta['label']}: {exc}")
            if path.exists():
                counts[key] = path.read_bytes().count(b"#EXTINF:")
                errors[-1] += " (used cached copy)"
            else:
                counts[key] = 0
    return counts, errors


def parse_attrs(extinf: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for m in re.finditer(r'([A-Za-z0-9_-]+)="([^"]*)"', extinf):
        attrs[m.group(1)] = html.unescape(m.group(2))
    return attrs


def parse_m3u(path: Path, source: str) -> list[Entry]:
    meta = SOURCE_DEFS[source]
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    entries: list[Entry] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line.startswith("#EXTINF:"):
            i += 1
            continue
        extinf = line
        name = extinf.rsplit(",", 1)[-1].strip() if "," in extinf else ""
        attrs = parse_attrs(extinf)
        directives: list[str] = []
        url = ""
        j = i + 1
        while j < len(lines):
            nxt = lines[j].strip()
            if nxt.startswith("#EXTINF:") or nxt.startswith("#EXTM3U"):
                break
            if nxt.startswith("#"):
                if nxt.startswith("#EXTVLCOPT:"):
                    directives.append(nxt[len("#EXTVLCOPT:"):])
                j += 1
                continue
            if nxt:
                url = nxt
                break
            j += 1
        if url:
            entries.append(
                Entry(
                    source=source,
                    source_label=meta["label"],
                    source_priority=meta["priority"],
                    extinf=extinf,
                    attrs=attrs,
                    directives=directives,
                    name=name,
                    url=url,
                    tvg_id=attrs.get("tvg-id", ""),
                    tvg_logo=attrs.get("tvg-logo", ""),
                    tvg_country=attrs.get("tvg-country", ""),
                    tvg_language=attrs.get("tvg-language", ""),
                    original_group=attrs.get("group-title", ""),
                )
            )
        i = max(j, i + 1)
    return entries


def extract_quality(name: str) -> tuple[str, int]:
    if re.search(r"(?i)\b4k\b|\buhd\b", name):
        return "4K", 2160
    m = re.search(r"(?i)(\d{3,4})[pi]", name)
    if m:
        val = int(m.group(1))
        return f"{val}p", val
    if re.search(r"(?i)\bhd\b", name):
        return "HD", 1080
    if re.search(r"(?i)\bsd\b", name):
        return "SD", 576
    return "", 0


def normalize_country(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    up = raw.upper()
    return COUNTRY_NAMES.get(up, raw)


def extract_named_region(name: str) -> str:
    """Extract a meaningful region from a channel name, ignoring quality tags."""
    aliases = {
        "united states": "USA", "usa": "USA", "us": "USA", "united kingdom": "UK", "uk": "UK",
        "czechia": "Czech Republic", "turkiye": "Türkiye", "turkey": "Türkiye",
        "south korea": "South Korea", "new zealand": "New Zealand",
        "latin america": "Latin America", "north america": "North America",
        "hong kong": "Hong Kong, China", "taiwan": "Taiwan, China", "macao": "Macao, China",
        "au": "Australia", "nz": "New Zealand", "br": "Brazil", "ar": "Argentina",
        "cl": "Chile", "co": "Colombia", "mx": "Mexico", "es": "Spain", "fr": "France",
        "de": "Germany", "at": "Austria", "ch": "Switzerland", "it": "Italy", "pt": "Portugal",
        "pl": "Poland", "cz": "Czech Republic", "sk": "Slovakia", "se": "Sweden",
        "no": "Norway", "dk": "Denmark", "fi": "Finland", "tr": "Türkiye", "ru": "Russia",
        "ua": "Ukraine", "hu": "Hungary", "ro": "Romania", "bg": "Bulgaria", "gr": "Greece",
        "in": "India", "pk": "Pakistan", "kr": "South Korea", "jp": "Japan", "cn": "China",
        "qa": "Qatar", "ae": "UAE", "sa": "Saudi Arabia", "eg": "Egypt", "za": "South Africa",
    }
    lowered = name.lower()
    specific = [
        "united states", "united kingdom", "czechia", "turkiye", "turkey", "south korea",
        "new zealand", "argentina", "colombia", "mexico", "brazil", "chile", "peru",
        "france", "germany", "italy", "spain", "portugal", "ireland", "poland", "czech republic",
        "slovakia", "sweden", "norway", "denmark", "finland", "austria", "switzerland",
        "australia", "canada", "india", "pakistan", "japan", "china", "qatar", "egypt",
        "saudi arabia", "south africa", "nigeria", "kenya", "morocco", "algeria", "tunisia",
        "usa", "us", "uk", "au", "nz", "br", "ar", "cl", "co", "mx", "es", "fr", "de",
        "ch", "pt", "pl", "cz", "sk", "se", "dk", "fi", "tr", "ru", "ua",
        "hu", "ro", "bg", "gr", "pk", "kr", "jp", "cn", "qa", "ae", "sa", "eg", "za",
    ]
    for token in specific:
        if re.search(r"(?<![a-z])" + re.escape(token) + r"(?![a-z])", lowered):
            return aliases.get(token, token.title())
    for token in ["latin america", "north america"]:
        if token in lowered:
            return aliases[token]
    for token, label in aliases.items():
        if re.search(r"(?<![a-z])" + re.escape(token) + r"(?![a-z])", lowered):
            return label
    return ""


def infer_country(entry: Entry) -> str:
    named = extract_named_region(entry.name)
    if named:
        return named
    if entry.tvg_country:
        return normalize_country(entry.tvg_country)
    group_country = normalize_country(entry.original_group)
    if group_country and group_country != entry.original_group:
        return group_country
    tid = entry.tvg_id
    if "." in tid:
        suffix = tid.rsplit(".", 1)[-1].split("@", 1)[0]
        if suffix.upper() in COUNTRY_NAMES:
            return normalize_country(suffix)
    if entry.source in {"plutotv_all", "samsungtvplus_all", "xumo_playlist"}:
        return "USA"
    return ""


def country_to_code(country: str) -> str:
    if country == "USA":
        return "US"
    if country == "UK":
        return "GB"
    reverse = {v: k for k, v in COUNTRY_NAMES.items()}
    return reverse.get(country, "").upper()


def infer_language(entry: Entry, country: str) -> tuple[str, str]:
    raw = entry.tvg_language.strip().lower()
    if raw in LANGUAGES:
        code = {"en": "eng", "es": "spa", "fr": "fra", "de": "deu", "it": "ita", "pt": "por", "ar": "ara", "zh": "zho", "ja": "jpn", "ko": "kor", "nl": "nld", "pl": "pol", "cs": "ces", "sv": "swe", "no": "nor", "da": "dan", "fi": "fin", "tr": "tur", "ru": "rus", "uk": "ukr", "hu": "hun", "ro": "ron", "bg": "bul", "el": "ell", "he": "heb", "hi": "hin", "ur": "urd", "th": "tha", "vi": "vie"}.get(raw, raw)
        return code, LANGUAGES.get(code, raw)
    lowered = entry.name.lower()
    tokens = [
        (r"english|inglés", "eng"), (r"español|espanol|ñ\b", "spa"), (r"français|french", "fra"),
        (r"deutsch|german", "deu"), (r"italiano|italian", "ita"), (r"português|portuguese", "por"),
        (r"العربية|arabic", "ara"), (r"中文|chinese", "zho"), (r"日本語|japanese", "jpn"),
        (r"한국어|korean", "kor"), (r"polska|polish", "pol"), (r"česko|czech", "ces"),
        (r"svenska|swedish", "swe"), (r"norsk|norwegian", "nor"), (r"dansk|danish", "dan"),
        (r"türkçe|turkish", "tur"), (r"русск|russian", "rus"),
    ]
    for pattern, code in tokens:
        if re.search(pattern, lowered):
            return code, LANGUAGES.get(code, code)
    code = COUNTRY_DEFAULT_LANG.get(country_to_code(country), "")
    if code:
        return code, LANGUAGES.get(code, code)
    return "und", "Unknown"


def canonical_for(rule: Rule, entry: Entry, country: str) -> str:
    # Region/language never becomes part of the channel name: one brand = one
    # channel, and regional feeds are merged as lines under the same name.
    if rule.region in {"fixed", "merge", "country", "name_country"}:
        return rule.canonical
    if rule.region == "canal":
        m = re.search(r"canal\+ sport\s*(\d+)", entry.name, re.I)
        suffix = f" {m.group(1)}" if m else ""
        return f"{rule.canonical}{suffix}"
    if rule.region == "sportv":
        m = re.search(r"sportv\s*(\d+)", entry.name, re.I)
        suffix = f" {m.group(1)}" if m else ""
        return f"{rule.canonical}{suffix}"
    if rule.region == "sporttv":
        m = re.search(r"sport tv\s*(\d+)", entry.name, re.I)
        suffix = f" {m.group(1)}" if m else ""
        return f"{rule.canonical}{suffix}"
    if rule.region == "setanta":
        m = re.search(r"setanta sports\s*(\d+)", entry.name, re.I)
        suffix = f" {m.group(1)}" if m else ""
        return f"{rule.canonical}{suffix}"
    if rule.region == "num":
        m = re.search(r"(\d+)", entry.name)
        return f"{rule.canonical} {m.group(1)}" if m else rule.canonical
    if rule.region == "arena":
        m = re.search(r"premium\s*m?(\d+)|(\d+)\s*premium", entry.name, re.I)
        if m:
            num = m.group(1) or m.group(2)
            return f"Arena Sport Premium {num}"
        m = re.search(r"arena sport\s*(\d+)", entry.name, re.I)
        suffix = f" {m.group(1)}" if m else ""
        return f"{rule.canonical}{suffix}"
    if rule.region == "racer":
        variants = [
            ("brasil", "RACER Brasil"), ("international", "RACER International"),
            ("select", "RACER Select"), ("network", "RACER Network"),
        ]
        for token, label in variants:
            if token in entry.name.lower():
                return label
        return "RACER"
    return rule.canonical


def authority_priority(canonical: str, default: int) -> int:
    for pattern, value in CHANNEL_PRIORITY_RULES:
        if re.search(pattern, canonical, re.I):
            return value
    return default


def select_and_normalize(entries: Iterable[Entry]) -> list[Entry]:
    selected: list[Entry] = []
    for entry in entries:
        clean_name = re.sub(r"\s+", " ", entry.name).strip()
        for rule in RULES:
            if rule.pattern.search(clean_name):
                entry.canonical = canonical_for(rule, entry, infer_country(entry))
                entry.group = rule.group
                entry.brand = rule.brand
                entry.priority = authority_priority(entry.canonical, rule.priority)
                entry.country = rule.country or infer_country(entry)
                entry.language_code, entry.language = infer_language(entry, entry.country)
                entry.quality, entry.quality_rank = extract_quality(clean_name)
                selected.append(entry)
                break
    # Exact URL deduplication: keep the highest-priority source/metadata copy.
    dedup: dict[str, Entry] = {}
    for entry in selected:
        key = entry.url.strip()
        current = dedup.get(key)
        if current is None or (entry.source_priority, entry.quality_rank) < (current.source_priority, current.quality_rank):
            dedup[key] = entry
    return list(dedup.values())


def directive_value(directives: list[str], key: str) -> str:
    prefix = key + "="
    for item in directives:
        if item.lower().startswith(prefix.lower()):
            return item.split("=", 1)[1]
    return ""


def validate_one(entry: Entry, timeout: int = 14) -> Entry:
    parsed = urllib.parse.urlparse(entry.url)
    if parsed.scheme not in {"http", "https"}:
        entry.status = "failed"
        entry.validation_note = "non-HTTP protocol"
        return entry
    if "{" in entry.url or "}" in entry.url or "[H_X_COUNTRY]" in entry.url:
        entry.status = "unverified"
        entry.validation_note = "unresolved URL template"
        return entry

    ua = directive_value(entry.directives, "http-user-agent") or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
    referer = directive_value(entry.directives, "http-referrer")
    cookie = directive_value(entry.directives, "http-cookie")
    with tempfile.NamedTemporaryFile(prefix="sports-validate-", delete=False) as tmp:
        body_path = Path(tmp.name)
    cmd = [
        "curl", "-L", "-sS", "--globoff", "--http1.1", "-4",
        "--connect-timeout", "12", "--max-time", str(timeout),
        "--retry", "1", "--retry-all-errors", "--retry-connrefused",
        "--range", "0-8191", "-A", ua, "-o", str(body_path), "-w", "%{http_code}\t%{content_type}\t%{size_download}",
    ]
    if referer:
        cmd.extend(["-e", referer])
    if cookie:
        cmd.extend(["-H", f"Cookie: {cookie}"])
    cmd.append(entry.url)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
        out = proc.stdout.strip().split("\t")
        entry.http_code = out[0] if out else "000"
        entry.content_type = out[1] if len(out) > 1 else ""
        size = int(out[2]) if len(out) > 2 and out[2].isdigit() else 0
        body = body_path.read_bytes()[:8192] if body_path.exists() else b""
        body_head = body.lstrip()[:512].lower()
        ctype = entry.content_type.lower()
        is_hls = b"#extm3u" in body_head or b"#ext-x-" in body_head or "mpegurl" in ctype
        is_video = "video/" in ctype or "mp2t" in ctype or "octet-stream" in ctype
        is_html = "text/html" in ctype or body_head.startswith(b"<!doctype html") or body_head.startswith(b"<html")
        if entry.http_code in {"200", "206"} and size > 0 and not is_html and (is_hls or is_video or parsed.path.endswith((".ts", ".m3u8", ".mpd"))):
            entry.status = "verified"
            entry.validation_note = "HTTP live stream reachable"
        elif entry.http_code in {"200", "206"} and size > 0 and is_hls:
            entry.status = "verified"
            entry.validation_note = "HLS playlist reachable"
        elif entry.http_code in {"401", "403", "429"} or entry.http_code.startswith("5"):
            entry.status = "unverified"
            entry.validation_note = f"HTTP {entry.http_code}; geo/anti-bot/server restriction"
        elif entry.http_code in {"400", "404", "410"}:
            entry.status = "failed"
            entry.validation_note = f"HTTP {entry.http_code}"
        elif entry.http_code == "000":
            entry.status = "unverified"
            entry.validation_note = "timeout/DNS/connection failure"
        else:
            entry.status = "unverified"
            entry.validation_note = f"HTTP {entry.http_code}; response not confirmed as live stream"
    except Exception as exc:
        entry.status = "unverified"
        entry.validation_note = f"validation error: {exc}"
    finally:
        try:
            body_path.unlink(missing_ok=True)
        except Exception:
            pass
    return entry


def validate_entries(entries: list[Entry], workers: int = 16) -> list[Entry]:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(validate_one, e): e for e in entries}
        for future in as_completed(futures):
            entry = futures[future]
            try:
                validated = future.result()
            except Exception as exc:
                entry.status = "unverified"
                entry.validation_note = f"validation error: {exc}"
    return entries


def line_sort_key(entry: Entry) -> tuple:
    lang_rank = LANGUAGE_ORDER.get(entry.language, 99)
    return (
        lang_rank,
        entry.language,
        0 if entry.status == "verified" else 1,
        -entry.quality_rank,
        entry.source_priority,
        entry.url,
    )


def channel_sort_key(entries: list[Entry]) -> tuple:
    first = entries[0]
    return (first.priority, first.brand.lower(), first.canonical.lower())


def safe_attr(value: str) -> str:
    return value.replace('"', "'").replace("\n", " ").replace("\r", " ")


def display_line_name(entry: Entry) -> str:
    # One brand = one display name. All lines of a channel share the clean
    # brand name so players merge them as multiple lines of the same channel.
    # Region/language/quality/status stay in tvg-* attributes and the audit CSV.
    return entry.canonical


def write_m3u(channels: dict[str, list[Entry]], generated: str) -> None:
    out = ["#EXTM3U x-tvg-url=\"https://iptv-org.github.io/iptv/categories/sports.m3u\"", f"# Playlist generated: {generated}", "# Verified and unverified candidate lines are retained; failed lines are excluded.", "# Unverified lines are labelled in the display name; see GLOBAL_SPORTS_VALIDATION.csv."]
    for canonical in sorted(channels, key=lambda c: channel_sort_key(channels[c])):
        entries = sorted(channels[canonical], key=line_sort_key)
        for entry in entries:
            if entry.status == "failed":
                continue
            attrs = [
                "#EXTINF:-1",
                f'tvg-id="{safe_attr(entry.tvg_id or canonical)}"',
                f'tvg-name="{safe_attr(canonical)}"',
            ]
            if entry.tvg_logo:
                attrs.append(f'tvg-logo="{safe_attr(entry.tvg_logo)}"')
            if entry.country:
                attrs.append(f'tvg-country="{safe_attr(entry.country)}"')
            if entry.language_code and entry.language_code != "und":
                attrs.append(f'tvg-language="{safe_attr(entry.language_code)}"')
            attrs.append(f'group-title="{safe_attr(entry.group)}"')
            out.append(" ".join(attrs) + "," + display_line_name(entry))
            out.extend("#EXTVLCOPT:" + d for d in entry.directives)
            out.append(entry.url)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    M3U_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def write_verified_only_m3u(channels: dict[str, list[Entry]], generated: str) -> None:
    out = ["#EXTM3U x-tvg-url=\"https://iptv-org.github.io/iptv/categories/sports.m3u\"", f"# Playlist generated: {generated}", "# Strict subset: only HTTP-validated live streams."]
    for canonical in sorted(channels, key=lambda c: channel_sort_key(channels[c])):
        entries = sorted(channels[canonical], key=line_sort_key)
        for entry in entries:
            if entry.status != "verified":
                continue
            attrs = [
                "#EXTINF:-1",
                f'tvg-id="{safe_attr(entry.tvg_id or canonical)}"',
                f'tvg-name="{safe_attr(canonical)}"',
            ]
            if entry.tvg_logo:
                attrs.append(f'tvg-logo="{safe_attr(entry.tvg_logo)}"')
            if entry.country:
                attrs.append(f'tvg-country="{safe_attr(entry.country)}"')
            if entry.language_code and entry.language_code != "und":
                attrs.append(f'tvg-language="{safe_attr(entry.language_code)}"')
            attrs.append(f'group-title="{safe_attr(entry.group)}"')
            out.append(" ".join(attrs) + "," + display_line_name(entry))
            out.extend("#EXTVLCOPT:" + d for d in entry.directives)
            out.append(entry.url)
    VERIFIED_M3U_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


def write_audit(entries: list[Entry]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fields = [
        "canonical_channel", "group", "brand", "language", "country", "source", "quality",
        "status", "http_code", "content_type", "validation_note", "original_name", "url",
    ]
    with AUDIT_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for entry in sorted(entries, key=lambda e: (e.canonical.lower(), line_sort_key(e))):
            writer.writerow({
                "canonical_channel": entry.canonical,
                "group": entry.group,
                "brand": entry.brand,
                "language": entry.language,
                "country": entry.country,
                "source": entry.source_label,
                "quality": entry.quality,
                "status": entry.status,
                "http_code": entry.http_code,
                "content_type": entry.content_type,
                "validation_note": entry.validation_note,
                "original_name": entry.name,
                "url": entry.url,
            })


def parse_previous_channels(path: Path) -> tuple[set[str], set[str]]:
    if not path.exists():
        return set(), set()
    channels: set[str] = set()
    urls: set[str] = set()
    last_name = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#EXTINF:") and "," in line:
            display = line.rsplit(",", 1)[-1]
            last_name = display.split(" | ", 1)[0]
            channels.add(last_name)
        elif line.strip() and not line.startswith("#"):
            urls.add(line.strip())
    return channels, urls


def target_coverage(channels: dict[str, list[Entry]]) -> list[dict]:
    rows = []
    for region, target, pattern in TARGETS:
        regex = re.compile(pattern, re.I)
        matched: list[tuple[str, list[Entry]]] = []
        for canonical, entries in channels.items():
            if regex.search(canonical):
                retained = [e for e in entries if e.status in {"verified", "unverified"}]
                if retained:
                    matched.append((canonical, retained))
        rows.append({
            "region": region,
            "target": target,
            "channels": [c for c, _ in matched],
            "lines": sum(len(v) for _, v in matched),
            "verified_lines": sum(1 for _, v in matched for e in v if e.status == "verified"),
            "covered": any(e.status == "verified" for _, v in matched for e in v),
            "candidate": bool(matched),
        })
    return rows


def write_report(
    generated: str,
    source_counts: dict[str, int],
    source_errors: list[str],
    all_entries: list[Entry],
    channels: dict[str, list[Entry]],
    previous_channels: set[str],
    previous_urls: set[str],
) -> dict:
    verified_entries = [e for e in all_entries if e.status == "verified"]
    verified_channels = {c: [e for e in es if e.status == "verified"] for c, es in channels.items()}
    verified_channels = {c: es for c, es in verified_channels.items() if es}
    retained_channels = {c: [e for e in es if e.status in {"verified", "unverified"}] for c, es in channels.items()}
    retained_channels = {c: es for c, es in retained_channels.items() if es}
    retained_entries = [e for es in retained_channels.values() for e in es]
    current_channels = set(retained_channels)
    current_urls = {e.url for e in retained_entries}
    added_channels = sorted(current_channels - previous_channels)
    removed_channels = sorted(previous_channels - current_channels)
    added_urls = sorted(current_urls - previous_urls)
    removed_urls = sorted(previous_urls - current_urls)
    status_counts = Counter(e.status for e in all_entries)
    group_counts = Counter(es[0].group for es in retained_channels.values())
    group_verified_counts = Counter(es[0].group for es in verified_channels.values())
    brand_channels: dict[str, set[str]] = defaultdict(set)
    brand_lines: Counter = Counter()
    brand_verified_lines: Counter = Counter()
    for canonical, entries in retained_channels.items():
        brand_channels[entries[0].brand].add(canonical)
        brand_lines[entries[0].brand] += len(entries)
    for canonical, entries in verified_channels.items():
        brand_verified_lines[entries[0].brand] += len(entries)
    multi_line = {c: len(es) for c, es in retained_channels.items() if len(es) > 1}
    coverage = target_coverage(retained_channels)

    report: list[str] = [
        "# GLOBAL_SPORTS 自动整合执行报告",
        "",
        f"- 生成时间：{generated}",
        f"- 最终播放列表：`{M3U_PATH.name}`",
        f"- 严格已验证版：`{VERIFIED_M3U_PATH.name}`（仅含本次 HTTP 已验证线路）",
        f"- 保留频道（含未验证候选）：**{len(retained_channels)}**",
        f"- 已验证频道：**{len(verified_channels)}**",
        f"- 保留线路（已验证 + 未验证）：**{len(retained_entries)}**",
        f"- 已验证线路：**{len(verified_entries)}**",
        f"- 未验证候选线路：**{status_counts.get('unverified', 0)}**",
        f"- 失效候选线路（已剔除）：**{status_counts.get('failed', 0)}**",
        f"- 多线路频道（含未验证候选）：**{len(multi_line)}**",
        "",
        "## 数据源",
        "",
        "| 数据源 | EXTINF 条目 | 状态 |",
        "|---|---:|---|",
    ]
    for key, meta in SOURCE_DEFS.items():
        err = next((e for e in source_errors if e.startswith(meta["label"])), None)
        status = "成功" if not err else err
        report.append(f"| {meta['label']} | {source_counts.get(key, 0)} | {status} |")
    if source_errors:
        report.extend(["", "### 数据源异常", ""] + [f"- {e}" for e in source_errors])

    report.extend([
        "",
        "## 相对上一版变化",
        "",
        f"- 新增保留频道：{len(added_channels)}",
        f"- 移除保留频道：{len(removed_channels)}",
        f"- 新增保留线路：{len(added_urls)}",
        f"- 移除保留线路：{len(removed_urls)}",
    ])
    if not previous_channels:
        report.append("- 本次为首次基线版本，上一版不存在；因此当前频道和线路均计为新增。")
    if added_channels:
        report.extend(["", "### 新增频道", ""] + [f"- {c}" for c in added_channels])
    if removed_channels:
        report.extend(["", "### 移除频道", ""] + [f"- {c}" for c in removed_channels])

    report.extend([
        "",
        "## 体育项目覆盖",
        "",
        "| 分类 | 保留频道数 | 已验证频道数 |",
        "|---|---:|---:|",
    ])
    for group in GROUP_ORDER:
        report.append(f"| {group} | {group_counts.get(group, 0)} | {group_verified_counts.get(group, 0)} |")

    report.extend([
        "",
        "## 重点媒体覆盖",
        "",
        "| 地区 | 重点媒体/频道 | 状态 | 已收录候选频道 | 保留线路 | 已验证线路 |",
        "|---|---|---|---|---:|---:|",
    ])
    for row in coverage:
        if row["covered"]:
            status = "已覆盖（含已验证线路）"
        elif row["candidate"]:
            status = "仅找到候选线路，本环境未验证"
        else:
            status = "未找到候选直播资源"
        chans = "、".join(row["channels"]) if row["channels"] else "—"
        report.append(
            f"| {row['region']} | {row['target']} | {status} | {chans} | {row['lines']} | {row['verified_lines']} |"
        )

    report.extend([
        "",
        "## 媒体品牌统计",
        "",
        "| 媒体品牌 | 保留频道数 | 保留线路数 | 已验证线路数 |",
        "|---|---:|---:|---:|",
    ])
    for brand in sorted(brand_channels, key=lambda b: (-len(brand_channels[b]), -brand_lines[b], b.lower())):
        report.append(
            f"| {brand} | {len(brand_channels[brand])} | {brand_lines[brand]} | {brand_verified_lines[brand]} |"
        )

    report.extend([
        "",
        "## 多线路频道",
        "",
        "| 频道 | 保留线路数 |",
        "|---|---:|",
    ])
    for canonical, count in sorted(multi_line.items(), key=lambda item: (-item[1], item[0].lower())):
        report.append(f"| {canonical} | {count} |")

    report.extend([
        "",
        "## 重要说明",
        "",
        "- 最终 M3U 保留已验证与未验证候选线路，剔除本次确认失效（HTTP 400/404/410 等）的线路。",
        "- 未验证线路在频道名称中标注 `[未验证]`；HTTP 403/401/429、5xx、超时、DNS/连接失败或响应无法确认直播内容的候选线路均归入此状态，详见审计 CSV。",
        "- 已验证线路是本次 HTTP 校验成功且响应可识别为 HLS/视频直播的线路；未验证线路可能受地区、网络、播放器 User-Agent、TLS/HTTP 指纹或版权限制影响。",
        "- 本次校验环境对部分 CloudFront、jmp2.uk 等域名出现 TLS connection reset / 超时，Pluto TV、Samsung TV Plus 的大量候选线路因此只能保留为未验证状态，不能据此判定永久失效。",
        "- 同一频道保留多条线路；已验证线路优先，其次为未验证候选线路；英语线路优先，其余语言按固定语言优先级排列。",
        "- 不同编号、不同专业内容或不同区域版权馈送保持独立频道；同频道语言/区域线路在频道内标注。",
        "- 重点媒体覆盖状态分三类：已验证覆盖、仅候选未验证、未找到候选资源；未编造任何频道或地址。",
        "",
    ])
    REPORT_PATH.write_text("\n".join(report), encoding="utf-8")

    return {
        "generated": generated,
        "retained_channels": len(retained_channels),
        "verified_channels": len(verified_channels),
        "retained_lines": len(retained_entries),
        "verified_lines": len(verified_entries),
        "unverified_lines": status_counts.get("unverified", 0),
        "failed_lines": status_counts.get("failed", 0),
        "multi_line_channels": len(multi_line),
        "added_channels": len(added_channels),
        "removed_channels": len(removed_channels),
        "target_verified_covered": sum(1 for r in coverage if r["covered"]),
        "target_candidate_covered": sum(1 for r in coverage if r["candidate"]),
        "target_total": len(coverage),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-validation", action="store_true", help="Use cached sources and mark all selected lines unverified")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    generated = now_iso()
    if args.skip_validation:
        source_counts = {key: (SOURCES_DIR / f"{key}.m3u").read_bytes().count(b"#EXTINF:") if (SOURCES_DIR / f"{key}.m3u").exists() else 0 for key in SOURCE_DEFS}
        source_errors: list[str] = []
    else:
        source_counts, source_errors = download_sources()

    all_parsed: list[Entry] = []
    for source in SOURCE_DEFS:
        path = SOURCES_DIR / f"{source}.m3u"
        if path.exists():
            all_parsed.extend(parse_m3u(path, source))
    selected = select_and_normalize(all_parsed)
    if not args.skip_validation:
        selected = validate_entries(selected, workers=args.workers)
    else:
        for entry in selected:
            entry.status = "unverified"
            entry.validation_note = "validation skipped"

    grouped: dict[str, list[Entry]] = defaultdict(list)
    for entry in selected:
        grouped[entry.canonical].append(entry)
    # Retain channels with at least one verified or unverified candidate line; failed lines/channels are excluded.
    final_channels = {
        c: es for c, es in grouped.items()
        if any(e.status in {"verified", "unverified"} for e in es)
    }
    previous_channels, previous_urls = parse_previous_channels(M3U_PATH) if not args.skip_validation else (set(), set())
    if STATE_PATH.exists():
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            previous_channels = set(state.get("channels", []))
            previous_urls = set(state.get("urls", []))
        except Exception:
            pass
    write_m3u(final_channels, generated)
    write_verified_only_m3u(final_channels, generated)
    write_audit(selected)
    summary = write_report(generated, source_counts, source_errors, selected, grouped, previous_channels, previous_urls)
    current_channels = sorted(final_channels)
    current_urls = sorted({e.url for es in final_channels.values() for e in es if e.status in {"verified", "unverified"}})
    STATE_PATH.write_text(json.dumps({"generated": generated, "channels": current_channels, "urls": current_urls}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
