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
