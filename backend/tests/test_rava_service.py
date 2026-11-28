from datetime import date
from decimal import Decimal
import unittest

from src.services.market_history import HistoricalQuote
from src.services.rava_service import (
    RavaProviderError,
    parse_rava_bond_history,
)


class RavaServiceTests(unittest.TestCase):
    def test_parser_sorts_rows_and_uses_ultimo_as_close(self):
        quotes = parse_rava_bond_history(
            "\ufeffespecie,apertura,maximo,minimo,ultimo,fecha,cierre\n"
            "AL30,102,105,101,104,2026-11-24,0\n"
            "AL30,100,103,99,102,2026-11-23,0\n",
            "AL30",
        )

        self.assertEqual(
            quotes,
            [
                HistoricalQuote(
                    date(2026, 11, 23),
                    Decimal("102.000000"),
                    Decimal("100.000000"),
                    Decimal("103.000000"),
                    Decimal("99.000000"),
                ),
                HistoricalQuote(
                    date(2026, 11, 24),
                    Decimal("104.000000"),
                    Decimal("102.000000"),
                    Decimal("105.000000"),
                    Decimal("101.000000"),
                ),
            ],
        )

    def test_parser_keeps_close_when_ohlc_is_invalid(self):
        quotes = parse_rava_bond_history(
            "especie,apertura,maximo,minimo,ultimo,fecha\n"
            "AL30,105,104,103,102,2026-11-24\n",
            "AL30",
        )

        self.assertEqual(len(quotes), 1)
        self.assertEqual(quotes[0].price, Decimal("102.000000"))
        self.assertIsNone(quotes[0].open)
        self.assertIsNone(quotes[0].high)
        self.assertIsNone(quotes[0].low)

    def test_parser_rejects_rows_without_valid_close(self):
        with self.assertRaises(RavaProviderError):
            parse_rava_bond_history(
                "especie,apertura,maximo,minimo,ultimo,fecha\n"
                "AL30,105,106,103,0,2026-11-24\n",
                "AL30",
            )

    def test_parser_rejects_unexpected_csv_headers(self):
        with self.assertRaises(RavaProviderError):
            parse_rava_bond_history("error\nnot found\n", "AL30")


if __name__ == "__main__":
    unittest.main()
