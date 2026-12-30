#!/usr/bin/env python3
"""Fetch and validate Tencent A-share quotes before publishing a complete snapshot."""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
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
TIME_PATTERNS = (
    re.compile(r"^\\d{14}$"),
    re.compile(r"^\\d{4}-\\d{2}-\\d{2}[ T]\\d{2}:\\d{2}:\\d{2}$"),
)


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
        # Also accept a single-symbol response whose variable name is omitted by a proxy.
        match = re.search(r'="([^"]*)";?\\s*$', payload.strip())
    if not match:
        raise ValueError("Unrecognized quote response for " + symbol)
    fields = match.group(1).split("~")
    if len(fields) <= BASE_FIELD["volume"]:
        raise ValueError("Incomplete Tencent quote fields for " + symbol + ": " + str(len(fields)))
    return fields


def find_time_field(fields: list[str], symbol: str) -> int:
    # Tencent's payload layout has varied across quote types and response versions.
    # Locate the actual timestamp rather than assuming a fixed absolute index.
    for index in range(25, len(fields)):
        value = fields[index].strip()
        if any(pattern.fullmatch(value) for pattern in TIME_PATTERNS):
            return index
    raise ValueError(
        "Cannot locate Tencent quote timestamp for " + symbol
        + "; field_count=" + str(len(fields))
    )


def parse_quote(symbol: str, payload: str, kind: str) -> dict:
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

    time_index = find_time_field(fields, symbol)
    quote_time = fields[time_index].strip()
    change = number(time_index + 1)
    change_pct = number(time_index + 2)
    high = number(time_index + 3)
    low = number(time_index + 4)

    if high is None or low is None or high <= 0 or low <= 0 or high < low:
        raise ValueError(
            "Invalid high/low for " + symbol + " at dynamic indexes "
            + str(time_index + 3) + "/" + str(time_index + 4)
        )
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


def collect_quotes(session: requests.Session | None = None) -> dict:
    client = session or build_session()
    expected = {item["code"]: item for item in WATCHLIST}
    symbols = ",".join(expected)
    url = "https://qt.gtimg.cn/q=" + quote(symbols, safe=",")
    response = client.get(url, timeout=(10, 25))
    response.raise_for_status()
    response.encoding = "gbk"

    records, errors = parse_response(response.text, expected)

    # Tencent occasionally omits some symbols from a multi-symbol response.
    # Retry only missing/invalid symbols individually before failing the batch.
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

    stocks = [records[x["code"]] for x in WATCHLIST if x["kind"] == "stock"]
    indices = [records[x["code"]] for x in WATCHLIST if x["kind"] == "index"]
    return {
        "status": "ok",
        "source": "腾讯财经公开行情接口",
        "fetched_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "note": "12/12 个观察标的均通过字段与价格一致性校验。采集时间为任务执行时间，不等于每只证券的报价时间；GitHub Actions 可能延迟，非交易时段显示最近一次成功行情。",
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
        json.dumps(payload, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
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
