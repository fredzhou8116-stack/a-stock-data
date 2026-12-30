#!/usr/bin/env python3
"""Fetch a small set of Tencent A-share quotes and write website/data/market.json."""
from __future__ import annotations
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
import requests

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "market.json"
WATCHLIST = [
    {"code":"sh000001","kind":"index"},{"code":"sz399001","kind":"index"},{"code":"sz399006","kind":"index"},
    {"code":"sh600519","kind":"stock"},{"code":"sh601318","kind":"stock"},{"code":"sh600036","kind":"stock"},
    {"code":"sh601899","kind":"stock"},{"code":"sz000001","kind":"stock"},{"code":"sz000333","kind":"stock"},
    {"code":"sz002594","kind":"stock"},{"code":"sz002415","kind":"stock"},{"code":"sz000858","kind":"stock"}
]

def parse_quote(symbol: str, payload: str, kind: str) -> dict:
    match = re.search(r'="(.*?)";?\s*$', payload.strip())
    if not match:
        raise ValueError("Unrecognized quote response for " + symbol)
    fields = match.group(1).split("~")
    if len(fields) < 14:
        raise ValueError("Incomplete quote response for " + symbol + ": " + str(len(fields)))
    def number(index):
        try:
            return float(fields[index].strip())
        except (ValueError, IndexError):
            return None
    code = fields[2].strip() or symbol[-6:]
    return {
        "code":code,"symbol":symbol,"name":fields[1].strip() or code,"kind":kind,
        "price":number(3),"prev_close":number(4),"open":number(5),"volume":number(6),
        "quote_time":fields[9].strip() if len(fields)>9 else None,
        "change":number(10),"change_pct":number(11),"high":number(12),"low":number(13)
    }

def main() -> int:
    symbols = ",".join(item["code"] for item in WATCHLIST)
    url = "https://qt.gtimg.cn/q=" + quote(symbols, safe=",")
    response = requests.get(url,timeout=20,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"})
    response.raise_for_status()
    response.encoding = "gbk"
    records = {}
    for line in response.text.splitlines():
        line=line.strip()
        if not line or "=" not in line:
            continue
        symbol=line.split("=",1)[0].removeprefix("v_")
        item=next((x for x in WATCHLIST if x["code"]==symbol),None)
        if item:
            records[symbol]=parse_quote(symbol,line,item["kind"])
    if not records:
        raise RuntimeError("Tencent quote endpoint returned no matching records")
    stocks=[records[x["code"]] for x in WATCHLIST if x["kind"]=="stock" and x["code"] in records]
    indices=[records[x["code"]] for x in WATCHLIST if x["kind"]=="index" and x["code"] in records]
    payload={
        "status":"ok" if len(records)==len(WATCHLIST) else "partial",
        "source":"腾讯财经公开行情接口",
        "fetched_at":datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "note":"采集时间为任务执行时间；GitHub Actions 调度可能延迟，非交易时段为最近一次行情。",
        "record_count":len(records),"expected_count":len(WATCHLIST),"indices":indices,"stocks":stocks
    }
    DATA_FILE.parent.mkdir(parents=True,exist_ok=True)
    DATA_FILE.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Collected " + str(len(records)) + "/" + str(len(WATCHLIST)) + " quote records")
    if not stocks:
        raise RuntimeError("No stock quotes parsed; refusing to publish empty stock data")
    return 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("Collector failed: " + str(exc),file=sys.stderr)
        raise, payload.strip())
    if not match:
        raise ValueError("Unrecognized quote response for " + symbol)
    fields = match.group(1).split("~")
    if len(fields) < 14:
        raise ValueError("Incomplete quote response for " + symbol + ": " + str(len(fields)))
    def number(index):
        try:
            return float(fields[index].strip())
        except (ValueError, IndexError):
            return None
    code = fields[2].strip() or symbol[-6:]
    return {
        "code":code,"symbol":symbol,"name":fields[1].strip() or code,"kind":kind,
        "price":number(3),"prev_close":number(4),"open":number(5),"volume":number(6),
        "quote_time":fields[9].strip() if len(fields)>9 else None,
        "change":number(10),"change_pct":number(11),"high":number(12),"low":number(13)
    }

def main() -> int:
    symbols = ",".join(item["code"] for item in WATCHLIST)
    url = "https://qt.gtimg.cn/q=" + quote(symbols)
    response = requests.get(url,timeout=20,headers={"User-Agent":"Mozilla/5.0","Referer":"https://gu.qq.com/"})
    response.raise_for_status()
    response.encoding = "gbk"
    records = {}
    for line in response.text.splitlines():
        line=line.strip()
        if not line or "=" not in line:
            continue
        symbol=line.split("=",1)[0].removeprefix("v_")
        item=next((x for x in WATCHLIST if x["code"]==symbol),None)
        if item:
            records[symbol]=parse_quote(symbol,line,item["kind"])
    if not records:
        raise RuntimeError("Tencent quote endpoint returned no matching records")
    stocks=[records[x["code"]] for x in WATCHLIST if x["kind"]=="stock" and x["code"] in records]
    indices=[records[x["code"]] for x in WATCHLIST if x["kind"]=="index" and x["code"] in records]
    payload={
        "status":"ok" if len(records)==len(WATCHLIST) else "partial",
        "source":"腾讯财经公开行情接口",
        "fetched_at":datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "note":"采集时间为任务执行时间；GitHub Actions 调度可能延迟，非交易时段为最近一次行情。",
        "record_count":len(records),"expected_count":len(WATCHLIST),"indices":indices,"stocks":stocks
    }
    DATA_FILE.parent.mkdir(parents=True,exist_ok=True)
    DATA_FILE.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\\n",encoding="utf-8")
    print("Collected " + str(len(records)) + "/" + str(len(WATCHLIST)) + " quote records")
    if not stocks:
        raise RuntimeError("No stock quotes parsed; refusing to publish empty stock data")
    return 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("Collector failed: " + str(exc),file=sys.stderr)
        raise