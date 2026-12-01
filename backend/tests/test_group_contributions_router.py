import unittest
from decimal import Decimal
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.db.connection import Base
from src.db.models.activos_model import Activo
from src.db.models.aporte_grupo_model import AporteGrupo
from src.db.models.cuenta_model import Cuenta
from src.db.models.grupo_de_inversion_model import GrupoDeInversion
from src.db.models.grupo_inversor_model import GrupoInversor
from src.db.models.inversor_model import Inversor
from src.db.models.tenencia_grupo_model import TenenciaGrupo
from src.routers.dashboard_router import (
    contribute_group,
    group_operation,
    my_groups,
    withdraw_group_share,
)
from src.schemas.frontend_schema import GroupContributionRequest, GroupOperationRequest
from src.services.dolar_service import DolarQuoteError
from src.services.operacion_service import OperacionService


class GroupContributionRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.investor = Inversor(
            nombre="Inversor Demo",
            email="demo@example.com",
            cuit="20123456789",
            perfil_riesgo="moderado",
            password_hash="hashed",
            password_fingerprint="fingerprint-demo",
        )
        self.db.add(self.investor)
        self.db.flush()
        self.account = Cuenta(
            inversor_id=self.investor.id,
            numero_comitente="COMITENTE-1",
            saldo_ars=Decimal("1000.00"),
            saldo_usd=Decimal("100.00"),
        )
        self.group = GrupoDeInversion(
            nombre="Grupo Demo",
            codigo_union="DEMO1",
            creador_id=self.investor.id,
            password_hash="hashed",
            plata_disponible=Decimal("50.00"),
        )
        self.db.add_all([self.account, self.group])
        self.db.flush()
        self.investor_id = getattr(self.investor, "id")
        self.group_id = getattr(self.group, "id")
        self.db.add(
            GrupoInversor(grupo_id=self.group_id, inversor_id=self.investor_id)
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_group_list_includes_groups_with_membership(self):
        groups = my_groups(self.db, self.investor)

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["id"], str(self.group_id))
        self.assertEqual(groups[0]["members"][0]["contributedUsd"], 0)

    def test_group_withdraws_cash_proportionally_to_member_contributions(self):
        other = Inversor(
            nombre="Otro inversor",
            email="otro@example.com",
            cuit="20987654321",
            perfil_riesgo="moderado",
            password_hash="hashed",
            password_fingerprint="fingerprint-otro",
        )
        self.db.add(other)
        self.db.flush()
        self.db.add(GrupoInversor(grupo_id=self.group_id, inversor_id=other.id))
        asset = Activo(
            ticker="TEST",
            nombre="Test",
            tipo="accion",
            moneda="ARS",
            precio_actual=Decimal("50.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.db.add(asset)
        self.db.flush()
        self.db.add(
            TenenciaGrupo(
                grupo_id=self.group_id,
                activo_id=asset.id,
                cantidad=Decimal("1"),
                precio_promedio=Decimal("50.00"),
            )
        )
        self.db.add_all(
            [
                AporteGrupo(
                    grupo_id=self.group_id,
                    inversor_id=self.investor_id,
                    monto=Decimal("25.00"),
                    moneda="ARS",
                    monto_original=Decimal("25.00"),
                ),
                AporteGrupo(
                    grupo_id=self.group_id,
                    inversor_id=other.id,
                    monto=Decimal("75.00"),
                    moneda="ARS",
                    monto_original=Decimal("75.00"),
                ),
            ]
        )
        self.db.commit()

        result = withdraw_group_share(self.group_id, self.db, self.investor)

        self.assertEqual(result["amount"], 12.5)
        self.assertEqual(result["percentage"], 25)
        self.assertEqual(result["remaining_percentage"], 14.29)
        second_result = withdraw_group_share(self.group_id, self.db, self.investor)
        self.assertEqual(second_result["amount"], 5.36)
        self.assertEqual(second_result["percentage"], 14.29)
        self.assertEqual(second_result["remaining_percentage"], 8.69)
        self.db.refresh(self.group)
        self.db.refresh(self.account)
        self.assertEqual(self.group.plata_disponible, Decimal("32.14"))
        self.assertEqual(self.account.saldo_ars, Decimal("1017.86"))
        self.assertEqual(self.db.query(TenenciaGrupo).count(), 1)
        member_shares = {
            member["id"]: member["participation"]
            for member in my_groups(self.db, self.investor)[0]["members"]
        }
        self.assertAlmostEqual(member_shares[self.investor_id], 7.14 / 82.14)

    def test_member_without_contributions_cannot_withdraw(self):
        other = Inversor(
            nombre="Otro inversor",
            email="otro@example.com",
            cuit="20987654321",
            perfil_riesgo="moderado",
            password_hash="hashed",
            password_fingerprint="fingerprint-otro",
        )
        self.db.add(other)
        self.db.flush()
        self.db.add(GrupoInversor(grupo_id=self.group_id, inversor_id=other.id))
        self.db.add(
            AporteGrupo(
                grupo_id=self.group_id,
                inversor_id=other.id,
                monto=Decimal("50.00"),
                moneda="ARS",
                monto_original=Decimal("50.00"),
            )
        )
        self.db.commit()

        with self.assertRaises(HTTPException) as context:
            withdraw_group_share(self.group_id, self.db, self.investor)

        self.assertEqual(context.exception.status_code, 400)
        self.db.refresh(self.group)
        self.db.refresh(self.account)
        self.assertEqual(self.group.plata_disponible, Decimal("50.00"))
        self.assertEqual(self.account.saldo_ars, Decimal("1000.00"))

    def test_contribution_after_withdrawal_adds_to_current_participation(self):
        other = Inversor(
            nombre="Otro inversor",
            email="otro@example.com",
            cuit="20987654321",
            perfil_riesgo="moderado",
            password_hash="hashed",
            password_fingerprint="fingerprint-otro",
        )
        self.db.add(other)
        self.db.flush()
        self.db.add(GrupoInversor(grupo_id=self.group_id, inversor_id=other.id))
        self.db.add_all(
            [
                AporteGrupo(
                    grupo_id=self.group_id,
                    inversor_id=self.investor_id,
                    monto=Decimal("25.00"),
                    moneda="ARS",
                    monto_original=Decimal("25.00"),
                ),
                AporteGrupo(
                    grupo_id=self.group_id,
                    inversor_id=other.id,
                    monto=Decimal("75.00"),
                    moneda="ARS",
                    monto_original=Decimal("75.00"),
                ),
            ]
        )
        self.db.commit()

        withdraw_group_share(self.group_id, self.db, self.investor)
        group = contribute_group(
            self.group_id,
            GroupContributionRequest(monto=Decimal("10.00"), moneda="ARS"),
            self.db,
            self.investor,
        )

        member_shares = {
            member["id"]: member["participation"] for member in group["members"]
        }
        self.assertAlmostEqual(member_shares[self.investor_id], 10 / 47.5)
        self.assertAlmostEqual(member_shares[other.id], 37.5 / 47.5)
        self.assertEqual(group["cash"], 47.5)
        self.db.refresh(self.account)
        self.assertEqual(self.account.saldo_ars, Decimal("1002.50"))

    def test_group_buys_us_stock_using_mep_and_returns_holding_currency(self):
        asset = Activo(
            ticker="AAPL.US",
            nombre="Apple",
            tipo="accion",
            moneda="USD",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=3,
            activo=True,
        )
        self.group.plata_disponible = Decimal("50000.00")
        self.db.add(asset)
        self.db.commit()

        with (
            patch.object(OperacionService, "verificar_horario"),
            patch(
                "src.routers.dashboard_router._dolar_rate",
                return_value=Decimal("1500"),
            ) as quote_mock,
        ):
            response = group_operation(
                self.group_id,
                GroupOperationRequest(ticker="AAPL.US", cantidad=Decimal("2")),
                self.db,
                self.investor,
            )

        self.assertEqual(response["cash"], 19850)
        self.assertEqual(
            response["holdings"],
            [{"symbol": "AAPL.US", "qty": 2, "avgPrice": 10, "currency": "USD"}],
        )
        quote_mock.assert_called_once_with(self.db, None, "AL30", "AL30D", "mep")

    def test_group_sells_ars_asset_and_credits_net_amount_to_pool(self):
        asset = Activo(
            ticker="TEST",
            nombre="Test",
            tipo="accion",
            moneda="ARS",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.db.add(asset)
        self.db.flush()
        holding = TenenciaGrupo(
            grupo_id=self.group_id,
            activo_id=asset.id,
            cantidad=Decimal("3"),
            precio_promedio=Decimal("8"),
        )
        self.db.add(holding)
        self.db.commit()

        with patch.object(OperacionService, "verificar_horario"):
            response = group_operation(
                self.group_id,
                GroupOperationRequest(
                    ticker="TEST",
                    cantidad=Decimal("1"),
                    side="sell",
                ),
                self.db,
                self.investor,
            )

        self.assertEqual(response["cash"], 59.95)
        self.assertEqual(response["holdings"][0]["qty"], 2)

    def test_group_sells_usd_asset_using_mep(self):
        asset = Activo(
            ticker="TEST.US",
            nombre="Test en dólares",
            tipo="accion",
            moneda="USD",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.db.add(asset)
        self.db.flush()
        self.db.add(
            TenenciaGrupo(
                grupo_id=self.group_id,
                activo_id=asset.id,
                cantidad=Decimal("2"),
                precio_promedio=Decimal("8"),
            )
        )
        self.db.commit()

        with (
            patch.object(OperacionService, "verificar_horario"),
            patch(
                "src.routers.dashboard_router._dolar_rate",
                return_value=Decimal("1500"),
            ) as quote_mock,
        ):
            response = group_operation(
                self.group_id,
                GroupOperationRequest(
                    ticker="TEST.US",
                    cantidad=Decimal("2"),
                    side="sell",
                ),
                self.db,
                self.investor,
            )

        self.assertEqual(response["cash"], 29900)
        self.assertEqual(response["holdings"], [])
        quote_mock.assert_called_once_with(self.db, None, "AL30", "AL30D", "mep")

    def test_group_usd_sale_does_not_change_holdings_without_mep_quote(self):
        asset = Activo(
            ticker="TEST.US",
            nombre="Test en dólares",
            tipo="accion",
            moneda="USD",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.db.add(asset)
        self.db.flush()
        holding = TenenciaGrupo(
            grupo_id=self.group_id,
            activo_id=asset.id,
            cantidad=Decimal("1"),
            precio_promedio=Decimal("8"),
        )
        self.db.add(holding)
        self.db.commit()

        with (
            patch.object(OperacionService, "verificar_horario"),
            patch("src.routers.dashboard_router._dolar_rate", return_value=None),
        ):
            with self.assertRaises(HTTPException) as context:
                group_operation(
                    self.group_id,
                    GroupOperationRequest(
                        ticker="TEST.US",
                        cantidad=Decimal("1"),
                        side="sell",
                    ),
                    self.db,
                    self.investor,
                )

        self.assertEqual(context.exception.status_code, 503)
        self.db.refresh(self.group)
        self.db.refresh(holding)
        self.assertEqual(self.group.plata_disponible, Decimal("50.00"))
        self.assertEqual(holding.cantidad, Decimal("1.0000"))

    def test_group_sale_rejects_quantity_above_holding(self):
        asset = Activo(
            ticker="TEST",
            nombre="Test",
            tipo="accion",
            moneda="ARS",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.db.add(asset)
        self.db.flush()
        holding = TenenciaGrupo(
            grupo_id=self.group_id,
            activo_id=asset.id,
            cantidad=Decimal("0.25"),
            precio_promedio=Decimal("8"),
        )
        self.db.add(holding)
        self.db.commit()

        with patch.object(OperacionService, "verificar_horario"):
            with self.assertRaises(HTTPException) as context:
                group_operation(
                    self.group_id,
                    GroupOperationRequest(
                        ticker="TEST",
                        cantidad=Decimal("0.5"),
                        side="sell",
                    ),
                    self.db,
                    self.investor,
                )

        self.assertEqual(context.exception.status_code, 400)
        self.db.refresh(self.group)
        self.db.refresh(holding)
        self.assertEqual(self.group.plata_disponible, Decimal("50.00"))
        self.assertEqual(holding.cantidad, Decimal("0.2500"))

    def test_group_buy_checks_market_hours_before_processing(self):
        asset = Activo(
            ticker="TEST",
            nombre="Test",
            tipo="accion",
            moneda="ARS",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=1,
            activo=True,
        )
        self.group.plata_disponible = Decimal("500.00")
        self.db.add(asset)
        self.db.commit()
        closed_market = HTTPException(
            status_code=400,
            detail="El mercado opera de 11:00 a 17:00",
        )

        with patch.object(
            OperacionService,
            "verificar_horario",
            side_effect=closed_market,
        ) as verify_mock:
            with self.assertRaises(HTTPException) as context:
                group_operation(
                    self.group_id,
                    GroupOperationRequest(ticker="TEST", cantidad=Decimal("2")),
                    self.db,
                    self.investor,
                )

        self.assertIs(context.exception, closed_market)
        verify_mock.assert_called_once_with()
        self.db.refresh(self.group)
        self.assertEqual(self.group.plata_disponible, Decimal("500.00"))
        self.assertEqual(self.db.query(TenenciaGrupo).count(), 0)

    def test_group_does_not_buy_usd_asset_without_mep_quote(self):
        asset = Activo(
            ticker="ETF.US",
            nombre="ETF en dólares",
            tipo="etf",
            moneda="USD",
            precio_actual=Decimal("10.00"),
            variacion_porcentual=Decimal("0"),
            nivel_riesgo=3,
            activo=True,
        )
        self.group.plata_disponible = Decimal("50000.00")
        self.db.add(asset)
        self.db.commit()

        with patch.object(OperacionService, "verificar_horario"):
            with patch("src.routers.dashboard_router._dolar_rate", return_value=None):
                with self.assertRaises(HTTPException) as context:
                    group_operation(
                        self.group_id,
                        GroupOperationRequest(
                            ticker="ETF.US",
                            cantidad=Decimal("2"),
                        ),
                        self.db,
                        self.investor,
                    )

        self.assertEqual(context.exception.status_code, 503)
        self.db.refresh(self.group)
        self.assertEqual(self.group.plata_disponible, Decimal("50000.00"))
        self.assertEqual(self.db.query(TenenciaGrupo).count(), 0)

    @patch("src.routers.dashboard_router.OperacionService.acreditar_liquidaciones_vencidas")
    @patch("src.routers.dashboard_router.DolarQuoteService.obtener")
    def test_usd_contribution_debits_usd_and_credits_ars_at_mep(
        self,
        quote_mock,
        _settlement_mock,
    ):
        quote_mock.return_value = Decimal("1500.25")

        response = contribute_group(
            self.group_id,
            GroupContributionRequest(monto=Decimal("10.00"), moneda="USD"),
            self.db,
            self.investor,
        )

        self.assertEqual(response["cash"], 15052.5)
        self.assertEqual(response["members"][0]["contributed"], 15002.5)
        self.assertEqual(response["members"][0]["contributedUsd"], 10)
        self.db.refresh(self.account)
        self.assertEqual(self.account.saldo_usd, Decimal("90.00"))
        self.assertEqual(self.account.saldo_ars, Decimal("1000.00"))
        contribution = self.db.query(AporteGrupo).one()
        self.assertEqual(contribution.moneda, "USD")
        self.assertEqual(contribution.monto_original, Decimal("10.00"))
        self.assertEqual(contribution.cotizacion_mep, Decimal("1500.2500"))
        quote_mock.assert_called_once_with("mep")
        _settlement_mock.assert_called_once_with(self.db, self.account)

    @patch("src.routers.dashboard_router.OperacionService.acreditar_liquidaciones_vencidas")
    @patch("src.routers.dashboard_router.DolarQuoteService.obtener")
    def test_ars_contribution_remains_the_default(
        self,
        quote_mock,
        _settlement_mock,
    ):
        response = contribute_group(
            self.group_id,
            GroupContributionRequest(monto=Decimal("25.00")),
            self.db,
            self.investor,
        )

        self.assertEqual(response["cash"], 75)
        self.assertEqual(response["members"][0]["contributed"], 25)
        self.assertEqual(response["members"][0]["contributedUsd"], 0)
        self.db.refresh(self.account)
        self.assertEqual(self.account.saldo_ars, Decimal("975.00"))
        contribution = self.db.query(AporteGrupo).one()
        self.assertEqual(contribution.moneda, "ARS")
        self.assertEqual(contribution.cotizacion_mep, None)
        quote_mock.assert_not_called()
        _settlement_mock.assert_called_once_with(self.db, self.account)

    @patch("src.routers.dashboard_router.OperacionService.acreditar_liquidaciones_vencidas")
    @patch("src.routers.dashboard_router.DolarQuoteService.obtener")
    def test_usd_contribution_fails_without_mep_without_changing_balances(
        self,
        quote_mock,
        _settlement_mock,
    ):
        quote_mock.side_effect = DolarQuoteError("offline")

        with self.assertRaises(HTTPException) as context:
            contribute_group(
                self.group_id,
                GroupContributionRequest(monto=Decimal("10.00"), moneda="USD"),
                self.db,
                self.investor,
            )

        self.assertEqual(context.exception.status_code, 503)
        self.db.refresh(self.account)
        self.db.refresh(self.group)
        self.assertEqual(self.account.saldo_usd, Decimal("100.00"))
        self.assertEqual(self.group.plata_disponible, Decimal("50.00"))
        self.assertEqual(self.db.query(AporteGrupo).count(), 0)
        _settlement_mock.assert_called_once_with(self.db, self.account)

    @patch("src.routers.dashboard_router.OperacionService.acreditar_liquidaciones_vencidas")
    @patch("src.routers.dashboard_router.DolarQuoteService.obtener")
    def test_usd_contribution_uses_local_bond_quotes_before_external_mep(
        self,
        quote_mock,
        _settlement_mock,
    ):
        self.db.add_all(
            [
                Activo(
                    ticker="AL30",
                    nombre="AL30",
                    tipo="bono",
                    moneda="ARS",
                    precio_actual=Decimal("1000"),
                    variacion_porcentual=Decimal("0"),
                    nivel_riesgo=1,
                    activo=True,
                ),
                Activo(
                    ticker="AL30D",
                    nombre="AL30D",
                    tipo="bono",
                    moneda="USD",
                    precio_actual=Decimal("1"),
                    variacion_porcentual=Decimal("0"),
                    nivel_riesgo=1,
                    activo=True,
                ),
            ]
        )
        self.db.commit()

        result = contribute_group(
            self.group_id,
            GroupContributionRequest(monto=Decimal("1.00"), moneda="USD"),
            self.db,
            self.investor,
        )

        self.assertEqual(result["cash"], 1050)
        contribution = self.db.query(AporteGrupo).one()
        self.assertEqual(contribution.cotizacion_mep, Decimal("1000.0000"))
        quote_mock.assert_not_called()
        _settlement_mock.assert_called_once_with(self.db, self.account)

    @patch("src.routers.dashboard_router.OperacionService.acreditar_liquidaciones_vencidas")
    @patch("src.routers.dashboard_router.DolarQuoteService.obtener")
    def test_rejects_usd_contribution_over_available_usd_balance(
        self,
        quote_mock,
        _settlement_mock,
    ):
        setattr(self.account, "saldo_usd", Decimal("5.00"))
        self.db.commit()

        with self.assertRaises(HTTPException) as context:
            contribute_group(
                self.group_id,
                GroupContributionRequest(monto=Decimal("10.00"), moneda="USD"),
                self.db,
                self.investor,
            )

        self.assertEqual(context.exception.status_code, 400)
        self.db.refresh(self.account)
        self.assertEqual(self.account.saldo_usd, Decimal("5.00"))
        self.assertEqual(self.db.query(AporteGrupo).count(), 0)
        quote_mock.assert_not_called()
        _settlement_mock.assert_called_once_with(self.db, self.account)


if __name__ == "__main__":
    unittest.main()
