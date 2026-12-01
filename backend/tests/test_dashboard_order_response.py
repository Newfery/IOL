import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.routers.dashboard_router import create_order
from src.schemas.frontend_schema import OrderRequest


class DashboardOrderResponseTests(unittest.TestCase):
    @patch("src.routers.dashboard_router.OperacionService.comprar")
    def test_returns_server_execution_values(self, buy):
        buy.return_value = SimpleNamespace(
            id=42,
            precio_unitario=Decimal("1001.23"),
            cantidad=Decimal("1"),
            comision=Decimal("5.01"),
            total=Decimal("1006.24"),
        )
        account = SimpleNamespace(id=7)
        asset = SimpleNamespace(id=3, moneda="ARS")
        db = Mock()
        db.query.return_value.filter.return_value.first.side_effect = [account, asset]

        result = create_order(
            OrderRequest(symbol="TEST", side="buy", qty=Decimal("1"), price=Decimal("1000")),
            db,
            SimpleNamespace(id=11),
        )

        self.assertEqual(
            result,
            {
                "ok": True,
                "id": "42",
                "side": "buy",
                "qty": Decimal("1"),
                "price": Decimal("1001.23"),
                "amount": Decimal("1001.23"),
                "commission": Decimal("5.01"),
                "total": Decimal("1006.24"),
                "currency": "ARS",
            },
        )
        buy.assert_called_once_with(db, 7, 3, Decimal("1"))


if __name__ == "__main__":
    unittest.main()
