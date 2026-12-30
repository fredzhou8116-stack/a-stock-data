#!/usr/bin/env python3
"""Fetch and validate Tencent A-share quotes before publishing a complete snapshot."""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "market.json"
WATCHLIST = [
    {"code": "sh000001", "kind": "index"},
    {"code": "sz399001", "kind": "index"},
    {"code": "sz399006", "kind": "index"},
    {"code": "sh600519", "kind": "stock"},
    {"code": "sh601318", "kind": "stock"},
    {"code": "sh600036", "kind": "stock"},
    {"code": "sh601899", "kind": "stock"},
    {"code": "sz000001", "kind": "stock"},
    {"code": "sz000333", "kind": "stock"},
    {"code": "sz002594", "kind": "stock"},
    {"code": "sz002415", "kind": "stock"},
    {"code": "sz000858", "kind": "stock"},
]

BASE_FIELD = {
    "name": 1,
    "code": 2,
    "price": 3,
    "prev_close": 4,
    "open": 5,
    "volume": 6,
}
QUOTE_TIME_INDEX = 30
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def parse_quote_time(value: str) -> datetime:
    """Parse Tencent field 30 as a Shanghai-local provider timestamp."""
    raw = value.strip()
    try:
        if re.fullmatch(r"\\d{14}", raw):
            return datetime.strptime(raw, "%Y%m%d%H%M%S").replace(tzinfo=SHANGHAI_TZ)
        if re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}[ T]\\d{2}:\\d{2}:\\d{2}", raw):
            return datetime.strptime(raw.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=SHANGHAI_TZ)
    except ValueError as exc:
        raise ValueError("Invalid Tencent quote timestamp: " + raw) from exc
    raise ValueError("Invalid Tencent quote timestamp format: " + raw)
!/usr/bin/env python3
"""Fetch and validate Tencent A-share quotes before publishing a complete snapshot."""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "market.json"
WATCHLIST = [
    {"code": "sh000001", "kind": "index"},
    {"code": "sz399001", "kind": "index"},
    {"code": "sz399006", "kind": "index"},
    {"code": "sh600519", "kind": "stock"},
    {"code": "sh601318", "kind": "stock"},
    {"code": "sh600036", "kind": "stock"},
    {"code": "sh601899", "kind": "stock"},
    {"code": "sz000001", "kind": "stock"},
    {"code": "sz000333", "kind": "stock"},
    {"code": "sz002594", "kind": "stock"},
    {"code": "sz002415", "kind": "stock"},
    {"code": "sz000858", "kind": "stock"},
]

BASE_FIELD = {
    "name": 1,
    "code": 2,
    "price": 3,
    "prev_close": 4,
    "open": 5,
    "volume": 6,
}
QUOTE_TIME_INDEX = 30
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def parse_quote_time(value: str) -> datetime:
    """Parse Tencent field 30 as a Shanghai-local provider timestamp."""
    raw = value.strip()
    try:
        if re.fullmatch(r"\\d{14}", raw):
            return datetime.strptime(raw, "%Y%m%d%H%M%S").replace(tzinfo=SHANGHAI_TZ)
        if re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}[ T]\\d{2}:\\d{2}:\\d{2}", raw):
            return datetime.strptime(raw.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=SHANGHAI_TZ)
    except ValueError as exc:
        raise ValueError("Invalid Tencent quote timestamp: " + raw) from exc
    raise ValueError("Invalid Tencent quote timestamp format: " + raw)

