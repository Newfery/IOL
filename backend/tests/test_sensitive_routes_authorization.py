import unittest
from decimal import Decimal

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.db.connection import Base
from src.db.models.cuenta_model import Cuenta
from src.db.models.inversor_model import Inversor
from src.db.models.movimiento_model import Movimiento
from src.dtos.operacion_dto import OperacionCreate
from src.middlewares.auth_middleware import (
    get_current_admin,
    get_current_inversor,
    get_current_user,
)
from src.routers import (
    activos_router,
    cuenta_router,
    dashboard_router,
    inversor_router,
    movimiento_router,
    operacion_router,
)
from src.routers.cuenta_router import get_cuenta
from src.routers.inversor_router import get_inversor
from src.routers.movimiento_router import (
    get_movimiento,
    list_movimientos,
    replace_movimiento,
)
from src.routers.operacion_router import crear_operacion
from src.schemas.movimiento_schema import CreateMovimientoSchema
from src.utils.errors import ForbiddenError, UnauthorizedError
from src.utils.jwt import create_access_token


class SensitiveRoutesAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

        self.owner = Inversor(
            nombre="Inversor Demo",
            email="demo@example.com",
            cuit="20123456789",
            perfil_riesgo="moderado",
            password_hash="hashed",
            password_fingerprint="fingerprint-demo",
        )
        self.other = Inversor(
            nombre="Otro Inversor",
            email="otro@example.com",
            cuit="20987654321",
            perfil_riesgo="conservador",
            password_hash="hashed",
            password_fingerprint="fingerprint-otro",
        )
        self.db.add_all([self.owner, self.other])
        self.db.flush()

        self.owner_account = Cuenta(
            inversor_id=self.owner.id,
            numero_comitente="COM-OWNER",
            saldo_ars=Decimal("1000"),
            saldo_usd=Decimal("100"),
        )
        self.other_account = Cuenta(
            inversor_id=self.other.id,
            numero_comitente="COM-OTHER",
            saldo_ars=Decimal("2000"),
            saldo_usd=Decimal("200"),
        )
        self.db.add_all([self.owner_account, self.other_account])
        self.db.flush()

        self.owner_movement = Movimiento(
            cuenta_id=self.owner_account.id,
            tipo="deposito",
            moneda="ARS",
            monto=Decimal("50"),
        )
        self.other_movement = Movimiento(
            cuenta_id=self.other_account.id,
            tipo="deposito",
            moneda="ARS",
            monto=Decimal("75"),
        )
        self.db.add_all([self.owner_movement, self.other_movement])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_account_read_is_scoped_to_authenticated_investor(self):
        own_account = get_cuenta(self.owner_account.id, self.db, self.owner)
        self.assertEqual(own_account.id, self.owner_account.id)

        with self.assertRaises(HTTPException) as context:
            get_cuenta(self.other_account.id, self.db, self.owner)
        self.assertEqual(context.exception.status_code, 403)

    def test_operations_cannot_target_another_investors_account(self):
        payload = OperacionCreate(
            cuenta_id=self.other_account.id,
            activo_id=1,
            tipo="compra",
            cantidad=Decimal("1"),
        )
        with self.assertRaises(HTTPException) as context:
            crear_operacion(payload, self.db, self.owner)
        self.assertEqual(context.exception.status_code, 403)

    def test_movements_are_listed_and_read_only_for_the_owner(self):
        movements = list_movimientos(self.db, self.owner)
        self.assertEqual(
            [movement.id for movement in movements],
            [self.owner_movement.id],
        )

        with self.assertRaises(HTTPException) as context:
            get_movimiento(self.other_movement.id, self.db, self.owner)
        self.assertEqual(context.exception.status_code, 403)

        with self.assertRaises(HTTPException) as context:
            replace_movimiento(
                self.other_movement.id,
                CreateMovimientoSchema(
                    cuenta_id=self.owner_account.id,
                    tipo="deposito",
                    moneda="ARS",
                    monto=Decimal("10"),
                ),
                self.db,
                self.owner,
            )
        self.assertEqual(context.exception.status_code, 403)

    def test_investor_profile_is_scoped_to_authenticated_investor(self):
        with self.assertRaises(HTTPException) as context:
            get_inversor(self.other.id, self.db, self.owner)
        self.assertEqual(context.exception.status_code, 403)

    def test_sensitive_routes_declare_authentication_dependencies(self):
        protected_routes = (
            (dashboard_router.router, "DELETE", "/grupos/{group_id}/integrantes/me", get_current_inversor),
            (dashboard_router.router, "POST", "/grupos/{group_id}/retiros", get_current_inversor),
            (cuenta_router.router, "POST", "/cuentas/", get_current_admin),
            (cuenta_router.router, "GET", "/cuentas/", get_current_admin),
            (cuenta_router.router, "POST", "/cuentas/{cuenta_id}/mep", get_current_inversor),
            (cuenta_router.router, "GET", "/cuentas/{cuenta_id}/cartera", get_current_inversor),
            (cuenta_router.router, "GET", "/cuentas/{cuenta_id}/ganancias-realizadas", get_current_inversor),
            (cuenta_router.router, "GET", "/cuentas/{cuenta_id}/operaciones", get_current_inversor),
            (cuenta_router.router, "GET", "/cuentas/{cuenta_id}", get_current_inversor),
            (cuenta_router.router, "PUT", "/cuentas/{cuenta_id}", get_current_admin),
            (cuenta_router.router, "PATCH", "/cuentas/{cuenta_id}", get_current_admin),
            (cuenta_router.router, "DELETE", "/cuentas/{cuenta_id}", get_current_admin),
            (activos_router.router, "POST", "/activos/", get_current_admin),
            (activos_router.router, "PATCH", "/activos/{activo_id}/precio", get_current_admin),
            (activos_router.router, "PUT", "/activos/{activo_id}", get_current_admin),
            (activos_router.router, "PATCH", "/activos/{activo_id}", get_current_admin),
            (activos_router.router, "DELETE", "/activos/{activo_id}", get_current_admin),
            (inversor_router.router, "GET", "/inversores/{inversor_id}", get_current_inversor),
            (inversor_router.router, "PUT", "/inversores/{inversor_id}", get_current_inversor),
            (inversor_router.router, "PATCH", "/inversores/{inversor_id}", get_current_inversor),
            (inversor_router.router, "PATCH", "/inversores/{inversor_id}/perfil", get_current_inversor),
            (inversor_router.router, "DELETE", "/inversores/{inversor_id}", get_current_inversor),
            (operacion_router.router, "POST", "/operaciones/", get_current_inversor),
            (operacion_router.router, "GET", "/operaciones/{operacion_id}", get_current_inversor),
            (operacion_router.router, "GET", "/operaciones/cuenta/{cuenta_id}", get_current_inversor),
            (operacion_router.router, "GET", "/operaciones/cuenta/{cuenta_id}/historial", get_current_inversor),
            (movimiento_router.router, "POST", "/movimientos/", get_current_inversor),
            (movimiento_router.router, "GET", "/movimientos/", get_current_inversor),
            (movimiento_router.router, "GET", "/movimientos/{movimiento_id}", get_current_inversor),
            (movimiento_router.router, "PUT", "/movimientos/{movimiento_id}", get_current_inversor),
            (movimiento_router.router, "PATCH", "/movimientos/{movimiento_id}", get_current_inversor),
            (movimiento_router.router, "DELETE", "/movimientos/{movimiento_id}", get_current_inversor),
        )

        for router, method, path, dependency in protected_routes:
            with self.subTest(method=method, path=path):
                route = next(
                    route
                    for route in router.routes
                    if route.path == path and method in route.methods
                )
                self.assertIn(
                    dependency,
                    [item.call for item in route.dependant.dependencies],
                )

    def test_investor_token_cannot_satisfy_admin_dependency(self):
        with self.assertRaises(UnauthorizedError):
            get_current_user(credentials=None, db=self.db)
        token = create_access_token(
            {"sub": str(self.owner.id), "role": "inversor"}
        )
        with self.assertRaises(ForbiddenError):
            get_current_admin(
                current_user=get_current_user(
                    credentials=HTTPAuthorizationCredentials(
                        scheme="Bearer",
                        credentials=token,
                    ),
                    db=self.db,
                ),
            )


if __name__ == "__main__":
    unittest.main()
