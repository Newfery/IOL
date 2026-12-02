import unittest
from decimal import Decimal
from unittest.mock import call, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.services.finnhub_service import (
    FinnhubAsset,
    _asset_type,
    _normalize_ticker,
    fetch_finnhub_assets,
    sync_finnhub_assets,
)
from src.db.models.activos_model import Activo


class FinnhubServiceTests(unittest.TestCase):
    def test_asset_type_maps_supported_database_types(self):
        self.assertEqual(_asset_type("Common Stock"), "accion")
        self.assertEqual(_asset_type("ETP"), "etf")
        self.assertEqual(_asset_type("American Depositary Receipt"), "accion")
        self.assertIsNone(_asset_type("Bond"))

    def test_us_ticker_is_namespaced(self):
        self.assertEqual(_normalize_ticker("AAPL", "US"), "AAPL.US")
        self.assertEqual(_normalize_ticker("AAPL.US", "US"), "AAPL.US")

    def test_argentine_ticker_removes_market_suffix(self):
        self.assertEqual(_normalize_ticker("GGAL.BA", "BUE"), "GGAL")

    @patch("src.services.finnhub_service.time.sleep")
    @patch("src.services.finnhub_service.finnhub.Client")
    def test_fetch_skips_existing_assets_and_throttles_every_quote(
        self,
        client_class,
        sleep,
    ):
        client = client_class.return_value
        client.stock_symbols.return_value = [
            {
                "symbol": "EXIST",
                "currency": "USD",
                "mic": "XNAS",
                "type": "Common Stock",
                "description": "Already added",
            },
            {
                "symbol": "NOQUOTE",
                "currency": "USD",
                "mic": "XNYS",
                "type": "Common Stock",
                "description": "No current quote",
            },
            {
                "symbol": "NEW",
                "currency": "USD",
                "mic": "XNAS",
                "type": "Common Stock",
                "description": "New asset",
            },
        ]
        client.quote.side_effect = [
            {"c": 0},
            {"c": 12.5, "dp": 1.25, "t": 1795640400},
        ]

        assets = fetch_finnhub_assets(
            limit=1,
            excluded_tickers={"EXIST.US"},
        )

        self.assertEqual([asset.ticker for asset in assets], ["NEW.US"])
        self.assertEqual(
            client.quote.call_args_list,
            [call("NOQUOTE"), call("NEW")],
        )
        self.assertEqual(sleep.call_count, 2)

    @patch("src.services.finnhub_service.time.sleep")
    @patch("src.services.finnhub_service.finnhub.Client")
    def test_fetch_refreshes_owned_assets_and_caps_new_assets(
        self,
        client_class,
        _sleep,
    ):
        client = client_class.return_value
        client.stock_symbols.return_value = [
            {
                "symbol": "OWNED",
                "currency": "USD",
                "mic": "XNAS",
                "type": "Common Stock",
                "description": "Owned asset",
            },
            {
                "symbol": "NEW",
                "currency": "USD",
                "mic": "XNYS",
                "type": "Common Stock",
                "description": "New asset",
            },
            {
                "symbol": "LATER",
                "currency": "USD",
                "mic": "XNYS",
                "type": "Common Stock",
                "description": "Later asset",
            },
        ]
        client.quote.return_value = {"c": 12.5}

        assets = fetch_finnhub_assets(
            limit=1,
            excluded_tickers={"OWNED.US"},
            refresh_tickers={"OWNED.US"},
        )

        self.assertEqual(
            [asset.ticker for asset in assets],
            ["OWNED.US", "NEW.US"],
        )
        self.assertEqual(
            client.quote.call_args_list,
            [call("OWNED"), call("NEW")],
        )

    @patch("src.services.finnhub_service.fetch_finnhub_assets")
    def test_sync_updates_only_finnhub_owned_assets(self, fetch_assets):
        engine = create_engine("sqlite:///:memory:")
        Activo.__table__.create(engine)
        db = sessionmaker(bind=engine)()
        try:
            finnhub_asset = Activo(
                ticker="OWNED.US",
                nombre="Old name",
                tipo="accion",
                fuente="finnhub",
                moneda="USD",
                precio_actual=Decimal("10"),
                nivel_riesgo=3,
            )
            other_asset = Activo(
                ticker="OTHER.US",
                nombre="Other provider",
                tipo="accion",
                fuente="yahoo",
                moneda="USD",
                precio_actual=Decimal("20"),
                nivel_riesgo=3,
            )
            db.add_all([finnhub_asset, other_asset])
            db.commit()
            fetch_assets.return_value = [
                FinnhubAsset(
                    ticker="OWNED.US",
                    name="Updated name",
                    asset_type="accion",
                    currency="USD",
                    price=Decimal("12"),
                    change=Decimal("2"),
                    quote_date=None,
                ),
                FinnhubAsset(
                    ticker="OTHER.US",
                    name="Should not update",
                    asset_type="accion",
                    currency="USD",
                    price=Decimal("22"),
                    change=Decimal("1"),
                    quote_date=None,
                ),
                FinnhubAsset(
                    ticker="NEW.US",
                    name="New asset",
                    asset_type="etf",
                    currency="USD",
                    price=Decimal("30"),
                    change=Decimal("0"),
                    quote_date=None,
                ),
            ]

            inserted, updated = sync_finnhub_assets(db)

            db.refresh(finnhub_asset)
            db.refresh(other_asset)
            new_asset = db.query(Activo).filter_by(ticker="NEW.US").one()
            self.assertEqual((inserted, updated), (1, 1))
            self.assertEqual(finnhub_asset.precio_actual, Decimal("12.000000"))
            self.assertEqual(other_asset.nombre, "Other provider")
            self.assertEqual(other_asset.precio_actual, Decimal("20.000000"))
            self.assertEqual(new_asset.fuente, "finnhub")
            fetch_assets.assert_called_once_with(
                excluded_tickers={"OWNED.US", "OTHER.US"},
                refresh_tickers={"OWNED.US"},
            )
        finally:
            db.close()
            engine.dispose()

