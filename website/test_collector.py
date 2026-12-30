import unittest
from collector import parse_quote

class QuoteParserTests(unittest.TestCase):
    def test_parses_tencent_quote_fields(self):
        raw = 'v_sh600519="1~贵州茅台~600519~1500.00~1490.00~1495.00~10000~0~0~2026-12-30 14:50:00~10.00~0.67~1510.00~1480.00";'
        row = parse_quote("sh600519", raw, "stock")
        self.assertEqual(row["name"], "贵州茅台")
        self.assertEqual(row["price"], 1500.0)
        self.assertEqual(row["prev_close"], 1490.0)
        self.assertEqual(row["change_pct"], 0.67)
        self.assertEqual(row["high"], 1510.0)
        self.assertEqual(row["low"], 1480.0)

    def test_rejects_unrecognized_payload(self):
        with self.assertRaises(ValueError):
            parse_quote("sh600519", "unexpected response", "stock")

if __name__ == "__main__":
    unittest.main()
