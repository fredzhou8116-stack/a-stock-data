import unittest
from collector import parse_quote


def make_tencent_payload(
    code="600519",
    name="贵州茅台",
    price="1500.00",
    prev_close="1490.00",
    open_price="1495.00",
    volume="10000",
    quote_time="2026-12-30 14:50:00",
    change="10.00",
    change_pct="0.67",
    high="1510.00",
    low="1480.00",
):
    fields = [""] * 52
    fields[0] = "1"
    fields[1] = name
    fields[2] = code
    fields[3] = price
    fields[4] = prev_close
    fields[5] = open_price
    fields[6] = volume
    fields[30] = quote_time
    fields[31] = change
    fields[32] = change_pct
    fields[33] = high
    fields[34] = low
    return 'v_sh' + code + '="' + "~".join(fields) + '";'


class QuoteParserTests(unittest.TestCase):
    def setUp(self):
        self.valid = make_tencent_payload()

    def test_parses_tencent_quote_fields_at_documented_positions(self):
        row = parse_quote("sh600519", self.valid, "stock")
        self.assertEqual(row["name"], "贵州茅台")
        self.assertEqual(row["price"], 1500.0)
        self.assertEqual(row["prev_close"], 1490.0)
        self.assertEqual(row["change"], 10.0)
        self.assertEqual(row["change_pct"], 0.67)
        self.assertEqual(row["quote_time"], "2026-12-30 14:50:00")
        self.assertEqual(row["high"], 1510.0)
        self.assertEqual(row["low"], 1480.0)

    def test_rejects_unrecognized_payload(self):
        with self.assertRaises(ValueError):
            parse_quote("sh600519", "unexpected response", "stock")

    def test_rejects_code_mismatch(self):
        raw = make_tencent_payload(code="000001")
        with self.assertRaisesRegex(ValueError, "Code mismatch"):
            parse_quote("sh600519", raw, "stock")

    def test_rejects_zero_price(self):
        raw = make_tencent_payload(price="0")
        with self.assertRaisesRegex(ValueError, "Invalid price"):
            parse_quote("sh600519", raw, "stock")

    def test_rejects_invalid_high_low(self):
        raw = make_tencent_payload(high="1470.00", low="1480.00")
        with self.assertRaisesRegex(ValueError, "Invalid high/low"):
            parse_quote("sh600519", raw, "stock")

    def test_rejects_current_price_outside_daily_range(self):
        raw = make_tencent_payload(price="1520.00")
        with self.assertRaisesRegex(ValueError, "outside high/low"):
            parse_quote("sh600519", raw, "stock")

    def test_rejects_inconsistent_change_percent(self):
        raw = make_tencent_payload(change_pct="56.20")
        with self.assertRaisesRegex(ValueError, "Change percent inconsistent"):
            parse_quote("sh600519", raw, "stock")

    def test_rejects_missing_quote_time(self):
        raw = make_tencent_payload(quote_time="")
        with self.assertRaisesRegex(ValueError, "Missing quote time"):
            parse_quote("sh600519", raw, "stock")


if __name__ == "__main__":
    unittest.main()
