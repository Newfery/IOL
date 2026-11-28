from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class HistoricalQuote:
    quote_date: date
    price: Decimal
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
