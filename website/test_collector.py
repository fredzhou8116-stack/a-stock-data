import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from collector import parse_quote, parse_sina_quotes, verify_with_sina

SHANGHAI = ZoneInfo("Asia/Shanghai")
FIXED_NOW = datetime(2026, 12, 30, 17, 0, 0, tzinfo=SHANGHAI)


def make_tencent_payload(
    code="600519", name="贵州茅台", price="1500.00", prev_close="1490.00",
    open_price="1495.00", volume="10000", quote_time="20261230145000",
    change="10.00", change_pct="0.67", high="1510.00", low="1480.00",
    time_index=30,
):
    fields = [""] * 55
    fields[0] = "1"
    fields[1] = name
    fields[2] = code
    fields[3] = price
    fields[4] = prev_close
    fields[5] = open_price
    fields[6] = volume
    fields[time_index] = quote_time
    fields[time_index + 1] = change
    fields[time_index + 2] = change_pct
    fields[time_index + 3] = high
    fields[time_index + 4] = low
    return 'v_sh' + code + '="' + "~".join(fields) + '";'


class QuoteParserTests(unittest.TestCase):
    def test_parses_tencent_documented_timestamp_position(self):
        row = parse_quote("sh600519", make_tencent_payload(), "stock", now=FIXED_NOW)
        self.assertEqual(row["name"], "贵州茅台")
        self.assertEqual(row["price"], 1500.0)
        self.assertEqual(row["change"], 10.0)
        self.assertEqual(row["change_pct"], 0.67)
        self.assertEqual(row["quote_time"], "20261230145000")
        self.assertEqual(row["quote_time_iso"], "2026-12-30T14:50:00+08:00")
        self.assertEqual(row["high"], 1510.0)
        self.assertEqual(row["low"], 1480.0)

    def test_accepts_timestamp_after_market_close_as_provider_update_time(self):
        row = parse_quote(
            "sh600519",
            make_tencent_payload(quote_time="20261230161427"),
            "stock",
            now=FIXED_NOW,
        )
        self.assertEqual(row["quote_time"], "20261230161427")

    def test_rejects_timestamp_in_wrong_field_even_if_it_looks_valid(self):
        with self.assertRaisesRegex(ValueError, "Invalid Tencent quote timestamp"):
            parse_quote(
                "sh600519",
                make_tencent_payload(time_index=35),
                "stock",
                now=FIXED_NOW,
            )

    def test_rejects_future_timestamp(self):
        with self.assertRaisesRegex(ValueError, "in the future"):
            parse_quote(
                "sh600519",
                make_tencent_payload(quote_time="20261230170600"),
                "stock",
                now=FIXED_NOW,
            )

    def test_rejects_invalid_calendar_timestamp(self):
        with self.assertRaisesRegex(ValueError, "Invalid Tencent quote timestamp"):
            parse_quote(
                "sh600519",
                make_tencent_payload(quote_time="20261330145000"),
                "stock",
                now=FIXED_NOW,
            )

    def test_rejects_unrecognized_payload(self):
        with self.assertRaises(ValueError):
            parse_quote("sh600519", "unexpected response", "stock", now=FIXED_NOW)

    def test_rejects_code_mismatch(self):
        with self.assertRaisesRegex(ValueError, "Code mismatch"):
            parse_quote(
                "sh600519", make_tencent_payload(code="000001"), "stock", now=FIXED_NOW
            )

    def test_rejects_zero_price(self):
        with self.assertRaisesRegex(ValueError, "Invalid price"):
            parse_quote(
                "sh600519", make_tencent_payload(price="0"), "stock", now=FIXED_NOW
            )

    def test_rejects_invalid_high_low(self):
        with self.assertRaisesRegex(ValueError, "Invalid high/low"):
            parse_quote(
                "sh600519",
                make_tencent_payload(high="1470.00", low="1480.00"),
                "stock",
                now=FIXED_NOW,
            )

    def test_rejects_inconsistent_change_percent(self):
        with self.assertRaisesRegex(ValueError, "Change percent inconsistent"):
            parse_quote(
                "sh600519",
                make_tencent_payload(change_pct="56.20"),
                "stock",
                now=FIXED_NOW,
            )

    def test_parses_sina_secondary_quote(self):
        fields = ["贵州茅台", "1531.88", "1532.00", "1568.00", "1575.00", "1529.00"]
        fields += ["0"] * (30 - len(fields))
        fields += ["2026-12-30", "15:00:00", "00"]
        raw = 'var hq_str_sh600519="' + ",".join(fields) + '";'
        rows, errors = parse_sina_quotes(raw, {"sh600519": {"kind": "stock"}})
        self.assertFalse(errors)
        self.assertEqual(rows["sh600519"]["price"], 1568.0)
        self.assertEqual(rows["sh600519"]["quote_clock"], "15:00:00")

    def test_cross_source_match(self):
        primary = {"sh600519": {"price": 1568.0, "prev_close": 1532.0, "high": 1575.0, "low": 1529.0}}
        secondary = {"sh600519": {"price": 1568.0, "prev_close": 1532.0, "high": 1575.0, "low": 1529.0}}
        result = verify_with_sina(primary, secondary)
        self.assertEqual(result["status"], "matched")
        self.assertEqual(primary["sh600519"]["cross_check"], "matched")

    def test_cross_source_mismatch_is_flagged_not_overwritten(self):
        primary = {"sh600519": {"price": 1568.0, "prev_close": 1532.0, "high": 1575.0, "low": 1529.0}}
        secondary = {"sh600519": {"price": 1560.0, "prev_close": 1532.0, "high": 1575.0, "low": 1529.0}}
        result = verify_with_sina(primary, secondary)
        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(primary["sh600519"]["price"], 1568.0)
        self.assertEqual(primary["sh600519"]["cross_check"], "mismatch")

    def test_missing_secondary_source_is_reported(self):
        primary = {"sh600519": {"price": 1568.0, "prev_close": 1532.0, "high": 1575.0, "low": 1529.0}}
        result = verify_with_sina(primary, {})
        self.assertEqual(result["status"], "partial")
        self.assertEqual(primary["sh600519"]["cross_check"], "unavailable")

    def test_rejects_missing_timestamp(self):
        fields = [""] * 55
        fields[1:7] = ["贵州茅台", "600519", "1500", "1490", "1495", "10000"]
        with self.assertRaisesRegex(ValueError, "Invalid Tencent quote timestamp"):
            parse_quote(
                "sh600519",
                'v_sh600519="' + "~".join(fields) + '";',
                "stock",
                now=FIXED_NOW,
            )


if __name__ == "__main__":
    unittest.main()
