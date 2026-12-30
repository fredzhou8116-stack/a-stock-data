#!/usr/bin/env python3
"""Fetch a small set of Tencent A-share quotes and write website/data/market.json."""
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


def build_session() -> requests.Session:
    """Retry transient network/server errors without retrying bad quote payloads."""
    retry = Retry(
        total=3,
        connect=3,
        read=2,
        status=3,
        backoff_factor=1,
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


def parse_quote(symbol: str, payload: str, kind: str) -> dict:
    match = re.search(r'="(.*?)";?\s*$', payload.strip())
    if not match:
        raise ValueError("Unrecognized quote response for " + symbol)
    fields = match.group(1).split("~")
    if len(fields) < 14:
        raise ValueError("Incomplete quote response for " + symbol + ": " + str(len(fields)))

    def number(index: int):
        try:
            value = float(fields[index].strip())
            return value if math.isfinite(value) else None
        except (ValueError, IndexError):
            return None

    code = fields[2].strip() or symbol[-6:]
    if code != symbol[-6:]:
        raise ValueError("Code mismatch for " + symbol + ": " + code)
    price, prev_close = number(3), number(4)
    high, low = number(12), number(13)
    if not fields[1].strip():
        raise ValueError("Missing security name for " + symbol)
    if price is None or price <= 0 or prev_close is None or prev_close <= 0:
        raise ValueError("Invalid price/previous close for " + symbol)
    if high is None or low is None or high <= 0 or low <= 0 or high < low:
        raise ValueError("Invalid high/low for " + symbol)

    return {
        "code": code,
        "symbol": symbol,
        "name": fields[1].strip(),
        "kind": kind,
        "price": price,
        "prev_close": prev_close,
        "open": number(5),
        "volume": number(6),
        "quote_time": fields[9].strip() or None,
        "change": number(10),
        "change_pct": number(11),
        "high": high,
        "low": low,
    }


def collect_quotes(session: requests.Session | None = None) -> dict:
    symbols = ",".join(item["code"] for item in WATCHLIST)
    url = "https://qt.gtimg.cn/q=" + quote(symbols, safe=",")
    client = session or build_session()
    response = client.get(url, timeout=(10, 25))
    response.raise_for_status()
    response.encoding = "gbk"

    expected = {item["code"]: item for item in WATCHLIST}
    records = {}
    errors = []
    for match in re.finditer(r'v_([A-Za-z0-9]+)="([^"]*)";?', response.text):
        symbol = match.group(1)
        item = expected.get(symbol)
        if not item:
            continue
        try:
            records[symbol] = parse_quote(
                symbol, 'v_' + symbol + '="' + match.group(2) + '";', item["kind"]
            )
        except ValueError as exc:
            errors.append(str(exc))

    stocks = [records[x["code"]] for x in WATCHLIST if x["kind"] == "stock" and x["code"] in records]
    indices = [records[x["code"]] for x in WATCHLIST if x["kind"] == "index" and x["code"] in records]
    missing = [item["code"] for item in WATCHLIST if item["code"] not in records]
    if not stocks:
        raise RuntimeError(
            "No valid stock quotes; refusing to replace the last published snapshot. "
            + "; ".join(errors[:3])
        )

    return {
        "status": "ok" if not missing else "partial",
        "source": "腾讯财经公开行情接口",
        "fetched_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "note": "采集时间为任务执行时间，不等于每只证券的报价时间；GitHub Actions 可能延迟，非交易时段显示最近一次成功行情。",
        "record_count": len(records),
        "expected_count": len(WATCHLIST),
        "missing_symbols": missing,
        "errors": errors[:10],
        "indices": indices,
        "stocks": stocks,
    }


def main() -> int:
    payload = collect_quotes()
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = DATA_FILE.with_suffix(".json.tmp")
    temporary_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_file.replace(DATA_FILE)
    print(
        "Collected {}/{} quote records ({} stocks, {} indices)".format(
            payload["record_count"], payload["expected_count"],
            len(payload["stocks"]), len(payload["indices"])
        )
    )
    if payload["status"] == "partial":
        print("Missing symbols: " + ", ".join(payload["missing_symbols"]))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("Collector failed: " + str(exc), file=sys.stderr)
        raise
