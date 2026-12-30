#!/usr/bin/env python3
"""Fetch and validate Tencent A-share quotes before publishing a complete snapshot."""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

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

BASE_FIELD = {"name": 1, "code": 2, "price": 3, "prev_close": 4, "open": 5, "volume": 6}
QUOTE_TIME_INDEX = 30
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def build_session() -> requests.Session:
    retry = Retry(
        total=3, connect=3, read=2, status=3, backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; AStockMarketSite/1.0)",
        "Referer": "https://gu.qq.com/",
    })
    return session


def extract_fields(symbol: str, payload: str) -> list[str]:
    match = re.search(r'v_' + re.escape(symbol) + r'="([^"]*)"', payload)
    if not match:
        match = re.search(r'="([^"]*)";?\s*$', payload.strip())
    if not match:
        raise ValueError("Unrecognized quote response for " + symbol)
    fields = match.group(1).split("~")
    if len(fields) <= QUOTE_TIME_INDEX + 4:
        raise ValueError("Incomplete Tencent quote fields for " + symbol)
    return fields


def parse_quote_time(value: str) -> datetime:
    """Tencent field 30 is a provider update timestamp in China Standard Time."""
    raw = value.strip()
    try:
        if re.fullmatch(r"\d{14}", raw):
            return datetime.strptime(raw, "%Y%m%d%H%M%S").replace(tzinfo=SHANGHAI_TZ)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}", raw):
            return datetime.strptime(raw.replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=SHANGHAI_TZ)
    except ValueError as exc:
        raise ValueError("Invalid Tencent quote timestamp: " + raw) from exc
    raise ValueError("Invalid Tencent quote timestamp format: " + raw)


def parse_quote(symbol: str, payload: str, kind: str, now: datetime | None = None) -> dict:
    fields = extract_fields(symbol, payload)

    def number(index: int):
        try:
            value = float(fields[index].strip())
            return value if math.isfinite(value) else None
        except (ValueError, IndexError):
            return None

    code = fields[BASE_FIELD["code"]].strip()
    if code != symbol[-6:]:
        raise ValueError("Code mismatch for " + symbol + ": " + code)

    name = fields[BASE_FIELD["name"]].strip()
    price = number(BASE_FIELD["price"])
    prev_close = number(BASE_FIELD["prev_close"])
    open_price = number(BASE_FIELD["open"])
    volume = number(BASE_FIELD["volume"])

    if not name:
        raise ValueError("Missing security name for " + symbol)
    if price is None or price <= 0 or prev_close is None or prev_close <= 0:
        raise ValueError("Invalid price/previous close for " + symbol)

    # Do not search the entire payload for any 14-digit number: use the documented
    # Tencent quote-time slot so a numeric field elsewhere cannot be mistaken for time.
    quote_time = fields[QUOTE_TIME_INDEX].strip()
    quote_datetime = parse_quote_time(quote_time)
    reference_now = now or datetime.now(SHANGHAI_TZ)
    if reference_now.tzinfo is None:
        reference_now = reference_now.replace(tzinfo=SHANGHAI_TZ)
    if quote_datetime > reference_now + timedelta(minutes=5):
        raise ValueError("Tencent quote timestamp is in the future for " + symbol)

    change = number(QUOTE_TIME_INDEX + 1)
    change_pct = number(QUOTE_TIME_INDEX + 2)
    high = number(QUOTE_TIME_INDEX + 3)
    low = number(QUOTE_TIME_INDEX + 4)

    if high is None or low is None or high <= 0 or low <= 0 or high < low:
        raise ValueError("Invalid high/low for " + symbol + " at Tencent indexes 33/34")
    if not (low - 0.000001 <= price <= high + 0.000001):
        raise ValueError("Current price outside high/low range for " + symbol)
    if change is None or change_pct is None:
        raise ValueError("Missing change fields for " + symbol)

    calculated_change = price - prev_close
    calculated_pct = calculated_change / prev_close * 100
    if abs(change - calculated_change) > max(0.03, price * 0.0005):
        raise ValueError("Change amount inconsistent with prices for " + symbol)
    if abs(change_pct - calculated_pct) > 0.15:
        raise ValueError("Change percent inconsistent with prices for " + symbol)

    return {
        "code": code,
        "symbol": symbol,
        "name": name,
        "kind": kind,
        "price": price,
        "prev_close": prev_close,
        "open": open_price,
        "volume": volume,
        "quote_time": quote_time,
        "quote_time_iso": quote_datetime.isoformat(),
        "change": change,
        "change_pct": change_pct,
        "high": high,
        "low": low,
    }


def parse_response(response_text: str, expected: dict) -> tuple[dict, list[str]]:
    records = {}
    errors = []
    for match in re.finditer(r'v_([A-Za-z0-9]+)="([^"]*)";?', response_text):
        symbol = match.group(1)
        item = expected.get(symbol)
        if not item:
            continue
        try:
            payload = 'v_' + symbol + '="' + match.group(2) + '";'
            records[symbol] = parse_quote(symbol, payload, item["kind"])
        except ValueError as exc:
            errors.append(str(exc))
    return records, errors



def parse_sina_quotes(response_text: str, expected: dict) -> tuple[dict, list[str]]:
    """Parse Sina's independent comma-separated quote snapshot."""
    records = {}
    errors = []
    for match in re.finditer(r'var\\s+hq_str_([A-Za-z0-9]+)="([^"]*)";?', response_text):
        symbol = match.group(1)
        if symbol not in expected:
            continue
        fields = match.group(2).split(",")
        try:
            if len(fields) < 32 or not fields[0].strip():
                raise ValueError("Incomplete Sina fields")
            def val(index):
                value = float(fields[index].strip())
                if not math.isfinite(value):
                    raise ValueError("Non-finite Sina field")
                return value
            row = {
                "name": fields[0].strip(),
                "price": val(3),
                "prev_close": val(2),
                "open": val(1),
                "high": val(4),
                "low": val(5),
                "volume": val(8),
                "amount": val(9),
                "quote_date": fields[30].strip(),
                "quote_clock": fields[31].strip(),
            }
            if row["price"] <= 0 or row["prev_close"] <= 0:
                raise ValueError("Invalid Sina price")
            if row["high"] <= 0 or row["low"] <= 0 or row["high"] < row["low"]:
                raise ValueError("Invalid Sina high/low")
            records[symbol] = row
        except (ValueError, IndexError) as exc:
            errors.append(symbol + ": " + str(exc))
    return records, errors


def verify_with_sina(tencent_records: dict, sina_records: dict) -> dict:
    """Annotate Tencent rows; secondary-source failure never silently overwrites primary data."""
    matched = 0
    mismatched = []
    unavailable = []
    for symbol, primary in tencent_records.items():
        secondary = sina_records.get(symbol)
        if not secondary:
            primary["cross_check"] = "unavailable"
            unavailable.append(symbol)
            continue
        fields = ("price", "prev_close", "high", "low")
        diffs = {}
        for field in fields:
            a = float(primary[field])
            b = float(secondary[field])
            tolerance = max(0.02, abs(a) * 0.0002)
            if abs(a - b) > tolerance:
                diffs[field] = {"tencent": a, "sina": b}
        if diffs:
            primary["cross_check"] = "mismatch"
            primary["cross_check_details"] = diffs
            mismatched.append(symbol)
        else:
            primary["cross_check"] = "matched"
            matched += 1
    return {
        "source": "新浪财经公开行情接口",
        "status": "mismatch" if mismatched else "partial" if unavailable else "matched",
        "matched_count": matched,
        "mismatched_symbols": mismatched,
        "unavailable_symbols": unavailable,
    }

def collect_quotes(session: requests.Session | None = None) -> dict:
    client = session or build_session()
    expected = {item["code"]: item for item in WATCHLIST}
    symbols = ",".join(expected)
    response = client.get(
        "https://qt.gtimg.cn/q=" + quote(symbols, safe=","),
        timeout=(10, 25),
    )
    response.raise_for_status()
    response.encoding = "gbk"
    records, errors = parse_response(response.text, expected)

    # Retry missing or invalid symbols individually before rejecting the batch.
    unresolved = [item for item in WATCHLIST if item["code"] not in records]
    for item in unresolved:
        symbol = item["code"]
        try:
            single = client.get(
                "https://qt.gtimg.cn/q=" + quote(symbol, safe=""),
                timeout=(10, 25),
            )
            single.raise_for_status()
            single.encoding = "gbk"
            recovered, single_errors = parse_response(single.text, {symbol: item})
            if symbol in recovered:
                records[symbol] = recovered[symbol]
            elif single_errors:
                errors.extend(single_errors)
            else:
                errors.append("No quote row returned for " + symbol)
        except requests.RequestException as exc:
            errors.append("Individual retry failed for " + symbol + ": " + str(exc))

    missing = [item["code"] for item in WATCHLIST if item["code"] not in records]
    if missing:
        details = "; ".join(errors[-12:])
        raise RuntimeError(
            "Incomplete or invalid quote batch; refusing to publish snapshot. Missing: "
            + ", ".join(missing) + (". Diagnostics: " + details if details else "")
        )

    # Cross-check Tencent's primary quote against Sina. If Sina is blocked or
    # unavailable, retain validated Tencent data but report that verification gap.
    sina_records = {}
    sina_errors = []
    try:
        sina_response = client.get(
            "https://hq.sinajs.cn/list=" + ",".join(expected),
            headers={"Referer": "https://finance.sina.com.cn/"},
            timeout=(10, 25),
        )
        sina_response.raise_for_status()
        sina_response.encoding = "gb18030"
        sina_records, sina_errors = parse_sina_quotes(sina_response.text, expected)
    except requests.RequestException as exc:
        sina_errors.append("Sina request failed: " + str(exc))
    cross_check = verify_with_sina(records, sina_records)

    stocks = [records[x["code"]] for x in WATCHLIST if x["kind"] == "stock"]
    indices = [records[x["code"]] for x in WATCHLIST if x["kind"] == "index"]
    return {
        "status": "ok",
        "source": "腾讯财经公开行情接口",
        "fetched_at": datetime.now(SHANGHAI_TZ).isoformat(timespec="seconds"),
        "cross_check": cross_check,
        "cross_check_errors": sina_errors[:12],
        "note": "腾讯主行情12/12条通过字段与价格校验；同时尝试新浪独立交叉核验。交叉核验结果见 cross_check；新浪不可用或不一致时不会覆盖腾讯数据。quote_time 为行情源更新时间，不等同于交易所成交时间。",
        "record_count": len(records),
        "expected_count": len(WATCHLIST),
        "missing_symbols": [],
        "errors": [],
        "indices": indices,
        "stocks": stocks,
    }


def main() -> int:
    payload = collect_quotes()
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = DATA_FILE.with_suffix(".json.tmp")
    temporary_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary_file.replace(DATA_FILE)
    print(
        "Collected {}/{} quote records ({} stocks, {} indices)".format(
            payload["record_count"], payload["expected_count"],
            len(payload["stocks"]), len(payload["indices"])
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("Collector failed: " + str(exc), file=sys.stderr)
        raise
