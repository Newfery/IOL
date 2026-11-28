import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import io
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from src.services.market_history import HistoricalQuote

logger = logging.getLogger(__name__)

RAVA_BASE_URL = "https://www.rava.com/perfil/descarga-historicos"
RAVA_TIMEOUT_SECONDS = 30
RAVA_REQUIRED_COLUMNS = {"apertura", "maximo", "minimo", "ultimo", "fecha"}


class RavaProviderError(RuntimeError):
    pass


class RavaHistoryNotFoundError(RavaProviderError):
    pass


def _positive_decimal(value: str | None) -> Decimal | None:
    try:
        number = Decimal(value or "")
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite() or number <= 0:
        return None
    return number


def parse_rava_bond_history(payload: str, ticker: str) -> list[HistoricalQuote]:
    reader = csv.DictReader(io.StringIO(payload.lstrip("\ufeff")))
    if not reader.fieldnames or not RAVA_REQUIRED_COLUMNS.issubset(reader.fieldnames):
        raise RavaProviderError(f"Rava devolvió un CSV inválido para {ticker}")

    quotes_by_date: dict[date, HistoricalQuote] = {}
    invalid_rows = 0
    missing_ohlc_rows = 0
    row_count = 0
    for row in reader:
        row_count += 1
        try:
            quote_date = date.fromisoformat(row["fecha"])
        except (KeyError, TypeError, ValueError):
            invalid_rows += 1
            continue

        close = _positive_decimal(row.get("ultimo"))
        open_price = _positive_decimal(row.get("apertura"))
        high = _positive_decimal(row.get("maximo"))
        low = _positive_decimal(row.get("minimo"))
        if close is None:
            invalid_rows += 1
            continue

        has_valid_ohlc = (
            open_price is not None
            and high is not None
            and low is not None
            and low <= min(open_price, close)
            and high >= max(open_price, close)
        )
        if not has_valid_ohlc:
            open_price = high = low = None
            missing_ohlc_rows += 1

        try:
            quotes_by_date[quote_date] = HistoricalQuote(
                quote_date=quote_date,
                price=close.quantize(Decimal("0.000001")),
                open=open_price.quantize(Decimal("0.000001")) if open_price else None,
                high=high.quantize(Decimal("0.000001")) if high else None,
                low=low.quantize(Decimal("0.000001")) if low else None,
            )
        except InvalidOperation:
            invalid_rows += 1

    if not quotes_by_date:
        if row_count == 0:
            raise RavaHistoryNotFoundError(f"Rava no devolvió historial para {ticker}")
        raise RavaProviderError(
            f"Rava devolvió {invalid_rows} filas sin fecha o cierre válido para {ticker}"
        )
    if invalid_rows:
        logger.warning(
            "Rava descartó %s filas sin fecha o cierre válido de %s para el bono %s",
            invalid_rows,
            row_count,
            ticker,
        )
    if missing_ohlc_rows:
        logger.info(
            "Rava devolvió %s cotizaciones sin OHLC válido de %s para el bono %s",
            missing_ohlc_rows,
            row_count,
            ticker,
        )
    return [quotes_by_date[day] for day in sorted(quotes_by_date)]


def fetch_rava_bond_history(ticker: str) -> list[HistoricalQuote]:
    url = f"{RAVA_BASE_URL}/{quote(ticker, safe='')}"
    request = Request(url, headers={"User-Agent": "Invertix/1.0 (market history)"})
    try:
        with urlopen(request, timeout=RAVA_TIMEOUT_SECONDS) as response:
            payload = response.read().decode("utf-8-sig")
    except HTTPError as exc:
        if exc.code == 404:
            raise RavaHistoryNotFoundError(
                f"Rava no tiene historial para {ticker}"
            ) from exc
        raise RavaProviderError(f"Rava respondió HTTP {exc.code} para {ticker}") from exc
    except (URLError, TimeoutError, OSError, UnicodeDecodeError) as exc:
        raise RavaProviderError(f"No se pudo consultar el historial de {ticker} en Rava") from exc
    return parse_rava_bond_history(payload, ticker)
