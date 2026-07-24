import unittest

from stock_tools.providers import parse_alpha_vantage_global_quote
from stock_tools.rendering import quotes_to_table


class MarketMonitorTests(unittest.TestCase):
    def test_parse_alpha_vantage_global_quote(self):
        payload = (
            '{"Global Quote":{"01. symbol":"AAPL","02. open":"200.1000",'
            '"03. high":"202.2000","04. low":"199.5000","05. price":"201.3300",'
            '"06. volume":"123456","07. latest trading day":"2026-06-12"}}'
        )

        quote = parse_alpha_vantage_global_quote(payload)

        self.assertEqual(quote.symbol, "AAPL")
        self.assertEqual(quote.close, 201.33)
        self.assertEqual(quote.volume, 123456)

    def test_threshold_alerts_are_rendered(self):
        quote = parse_alpha_vantage_global_quote(
            '{"Global Quote":{"01. symbol":"MSFT","02. open":"10",'
            '"03. high":"11","04. low":"9","05. price":"10.5",'
            '"06. volume":"200","07. latest trading day":"2026-06-12"}}'
        )

        quote.evaluate_thresholds(above=10)
        table = quotes_to_table([quote])

        self.assertIn("close >= 10", table)


if __name__ == "__main__":
    unittest.main()
