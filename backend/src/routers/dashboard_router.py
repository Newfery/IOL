import logging
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from uuid import uuid4

import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.db.connection import get_db
from src.db.models.aporte_grupo_model import AporteGrupo
from src.db.models.activos_model import Activo
from src.db.models.activo_cotizacion_historica_model import ActivoCotizacionHistorica
from src.db.models.cuenta_model import Cuenta
from src.db.models.grupo_de_inversion_model import GrupoDeInversion
from src.db.models.grupo_inversor_model import GrupoInversor
from src.db.models.inversor_model import Inversor
from src.db.models.operacion_model import Operacion
from src.db.models.movimiento_model import Movimiento
from src.db.models.tenencia_grupo_model import TenenciaGrupo
from src.middlewares.auth_middleware import get_current_inversor
from src.schemas.frontend_schema import (
    GroupContributionRequest,
    GroupCredentialsRequest,
    GroupOperationRequest,
    OrderRequest,
)
from src.services.grupo_inversor_service import GrupoInversorService
from src.services.operacion_service import OperacionService
from src.services.dolar_service import DolarQuoteError, DolarQuoteService
from src.services.data912_service import (
    Data912HistoryNotFoundError,
    Data912ProviderError,
    fetch_data912_bond_history,
    fetch_data912_cedear_history,
)
from src.services.market_history import HistoricalQuote
from src.services.rava_service import (
    RavaHistoryNotFoundError,
    RavaProviderError,
    fetch_rava_bond_history,
)
from src.utils.errors import NotFoundError
from src.utils.hash import hash_password, verify_password

router = APIRouter(tags=["frontend"])
logger = logging.getLogger(__name__)
MIN_BOND_HISTORY_POINTS = 3
PARTICIPATION_QUANTUM = Decimal("0.00000001")


def _merge_history(
    provider_history: list[HistoricalQuote],
    stored_history: list[dict[str, str | float]],
) -> list[dict[str, str | float]]:
    points_by_date: dict[str, dict[str, str | float]] = {}
    for quote in provider_history:
        point: dict[str, str | float] = {
            "date": quote.quote_date.isoformat(),
            "price": float(quote.price),
        }
        if quote.open is not None and quote.high is not None and quote.low is not None:
            point.update({
                "open": float(quote.open),
                "high": float(quote.high),
                "low": float(quote.low),
            })
        points_by_date[quote.quote_date.isoformat()] = point
    for point in stored_history:
        points_by_date.setdefault(str(point["date"]), point)
    return [points_by_date[day] for day in sorted(points_by_date)]


def _count_valid_bond_candles(history: list[dict[str, str | float]]) -> int:
    return sum(
        all(point.get(key) is not None for key in ("open", "high", "low"))
        for point in history
    )


def _has_sufficient_bond_history(history: list[dict[str, str | float]]) -> bool:
    return _count_valid_bond_candles(history) >= MIN_BOND_HISTORY_POINTS


def _group_participation_shares(
    memberships: list[tuple[GrupoInversor, Inversor]],
    contributions: dict[int, Decimal],
) -> dict[int, float]:
    if any(membership.participacion is not None for membership, _ in memberships):
        stakes = {
            membership.inversor_id: Decimal(str(membership.participacion or 0))
            for membership, _ in memberships
        }
    else:
        stakes = {
            membership.inversor_id: Decimal(str(contributions.get(membership.inversor_id, 0)))
            for membership, _ in memberships
        }

    total_stake = sum(stakes.values(), Decimal("0"))
    if total_stake <= 0:
        return {member_id: 0.0 for member_id in stakes}
    return {
        member_id: float(stake / total_stake)
        for member_id, stake in stakes.items()
    }


def _group_payload(db: Session, group: GrupoDeInversion) -> dict:
    memberships = db.query(GrupoInversor, Inversor).join(
        Inversor, Inversor.id == GrupoInversor.inversor_id
    ).filter(GrupoInversor.grupo_id == group.id).all()
    totals = dict(db.query(AporteGrupo.inversor_id, func.coalesce(func.sum(AporteGrupo.monto), 0))
                  .filter(AporteGrupo.grupo_id == group.id)
                  .group_by(AporteGrupo.inversor_id).all())
    usd_totals = dict(
        db.query(
            AporteGrupo.inversor_id,
            func.coalesce(func.sum(AporteGrupo.monto_original), 0),
        )
        .filter(AporteGrupo.grupo_id == group.id, AporteGrupo.moneda == "USD")
        .group_by(AporteGrupo.inversor_id)
        .all()
    )
    participation_shares = _group_participation_shares(
        memberships,
        {
            membership.inversor_id: Decimal(str(totals.get(membership.inversor_id, 0)))
            for membership, _ in memberships
        },
    )
    holdings = db.query(TenenciaGrupo, Activo).join(
        Activo, Activo.id == TenenciaGrupo.activo_id
    ).filter(TenenciaGrupo.grupo_id == group.id).all()
    return {
        "id": str(group.id), "name": group.nombre, "code": group.codigo_union,
        "cash": float(group.plata_disponible),
        "members": [{
            "id": investor.id,
            "name": investor.nombre,
            "contributed": float(totals.get(investor.id, 0)),
            "contributedUsd": float(usd_totals.get(investor.id, 0)),
            "participation": participation_shares.get(investor.id, 0),
        }
                    for _, investor in memberships],
        "holdings": [{"symbol": asset.ticker, "qty": float(holding.cantidad),
                      "avgPrice": float(holding.precio_promedio),
                      "currency": asset.moneda} for holding, asset in holdings],
    }


@router.get("/market/assets")
def market_assets(db: Session = Depends(get_db)):
    assets = db.query(Activo).filter(Activo.activo.is_(True)).order_by(Activo.ticker).all()
    type_names = {
        "accion": "Acción",
        "cedear": "CEDEAR",
        "bono": "Bono",
        "etf": "ETF",
    }
    return [
        {
            "id": asset.id,
            "symbol": asset.ticker,
            "name": asset.nombre,
            "price": float(asset.precio_actual),
            "change": float(asset.variacion_porcentual),
            "type": type_names[asset.tipo],
            "currency": asset.moneda,
        }
        for asset in assets
    ]


@router.get("/market/assets/{symbol}/history")
def market_asset_history(symbol: str, db: Session = Depends(get_db)):
    ticker = symbol.strip().upper()
    asset = db.query(Activo).filter(Activo.ticker == ticker).one_or_none()
    stored_history = []
    if asset is not None:
        history = db.query(ActivoCotizacionHistorica).filter(
            ActivoCotizacionHistorica.activo_id == asset.id
        ).order_by(ActivoCotizacionHistorica.fecha.desc()).limit(366).all()
        history.reverse()
        stored_history = [
            {"date": quote.fecha.isoformat(), "price": float(quote.precio)}
            for quote in history
        ]
        if asset.tipo == "cedear":
            try:
                data912_history = fetch_data912_cedear_history(ticker)
            except Data912HistoryNotFoundError as exc:
                logger.warning(
                    "Data912 no tiene historial para el CEDEAR %s; usando otras fuentes: %s",
                    ticker,
                    exc,
                )
            except Data912ProviderError as exc:
                logger.warning(
                    "No se pudo consultar Data912 para el CEDEAR %s; usando otras fuentes: %s",
                    ticker,
                    exc,
                )
            else:
                return _merge_history(data912_history, stored_history)
        if asset.tipo == "bono":
            try:
                data912_history = fetch_data912_bond_history(ticker)
            except Data912HistoryNotFoundError as exc:
                logger.warning(
                    "Data912 no tiene historial para el bono %s; se probarán otras fuentes: %s",
                    ticker,
                    exc,
                )
            except Data912ProviderError as exc:
                logger.warning(
                    "No se pudo consultar Data912 para el bono %s; se probarán otras fuentes: %s",
                    ticker,
                    exc,
                )
            else:
                merged_history = _merge_history(data912_history, stored_history)
                if _has_sufficient_bond_history(merged_history):
                    return merged_history
                logger.warning(
                    "Data912 devolvió solo %s velas OHLC válidas para el bono %s; se probarán otras fuentes",
                    _count_valid_bond_candles(merged_history),
                    ticker,
                )
                stored_history = merged_history

            try:
                rava_history = fetch_rava_bond_history(ticker)
            except RavaHistoryNotFoundError as exc:
                logger.warning(
                    "Rava no tiene historial para el bono %s; se probará Yahoo Finance: %s",
                    ticker,
                    exc,
                )
            except RavaProviderError as exc:
                logger.warning(
                    "No se pudo consultar Rava para el bono %s; se probará Yahoo Finance: %s",
                    ticker,
                    exc,
                )
            else:
                merged_history = _merge_history(rava_history, stored_history)
                if _has_sufficient_bond_history(merged_history):
                    return merged_history
                logger.warning(
                    "Rava devolvió solo %s velas OHLC válidas para el bono %s; se probará Yahoo Finance",
                    _count_valid_bond_candles(merged_history),
                    ticker,
                )
                stored_history = merged_history

    if ticker.endswith(".US"):
        market_symbol = ticker[:-3]
    else:
        market_symbol = ticker if "." in ticker else f"{ticker}.BA"
    try:
        history = yf.Ticker(market_symbol).history(period="1y", interval="1d", auto_adjust=False)
    except Exception as exc:
        if stored_history:
            logger.warning(
                "No se pudo consultar Yahoo para %s; se usarán cotizaciones disponibles localmente: %s",
                ticker,
                exc,
            )
            return stored_history
        raise HTTPException(status_code=502, detail="No se pudo consultar el historial") from exc
    if history.empty or "Close" not in history:
        if stored_history:
            return stored_history
        raise NotFoundError(f"No se encontraron cotizaciones para {ticker}")
    points_by_date: dict[str, dict[str, str | float]] = {}
    for date, row in history.dropna(subset=["Close"]).iterrows():
        quote_day = date.isoformat()[:10]
        point = {"date": quote_day, "price": float(row["Close"])}
        ohlc = row.reindex(["Open", "High", "Low"])
        if ohlc.notna().all():
            point.update({key.lower(): float(value) for key, value in ohlc.items()})
        points_by_date[quote_day] = point
    for point in stored_history:
        quote_day = str(point["date"])
        existing_point = points_by_date.get(quote_day)
        if existing_point is None:
            points_by_date[quote_day] = point
        else:
            for key in ("open", "high", "low"):
                if key not in existing_point and key in point:
                    existing_point[key] = point[key]
    return [points_by_date[day] for day in sorted(points_by_date)]


@router.get("/market/dolar")
def market_dolar(db: Session = Depends(get_db)):
    by_ticker = {str(a.ticker): Decimal(str(a.precio_actual)) for a in db.query(Activo).filter(
        Activo.ticker.in_(["AL30", "AL30D", "GD30", "GD30C"]), Activo.activo.is_(True)
    ).all()}

    return {
        "mep": _dolar_rate(db, by_ticker, "AL30", "AL30D", "mep"),
        "ccl": _dolar_rate(db, by_ticker, "GD30", "GD30C", "ccl"),
    }


def _dolar_rate(
    db: Session,
    prices: dict[str, Decimal] | None,
    local_a: str,
    local_b: str,
    quote_type: Literal["mep", "ccl"],
) -> float | None:
    if prices is None:
        rates = {
            str(asset.ticker): Decimal(str(asset.precio_actual))
            for asset in db.query(Activo).filter(
                Activo.ticker.in_([local_a, local_b]),
                Activo.activo.is_(True),
            ).all()
        }
    else:
        rates = prices
    price_a, price_b = rates.get(local_a), rates.get(local_b)
    if price_a is not None and price_b is not None and price_b > 0:
        return float(price_a / price_b)
    try:
        return float(DolarQuoteService.obtener(quote_type))
    except DolarQuoteError as exc:
        logger.warning("No se pudo obtener la cotización %s: %s", quote_type, exc)
        return None


def _group_equity_ars(db: Session, group: GrupoDeInversion) -> Decimal:
    holdings = (
        db.query(TenenciaGrupo, Activo)
        .join(Activo, Activo.id == TenenciaGrupo.activo_id)
        .filter(TenenciaGrupo.grupo_id == group.id)
        .all()
    )
    mep = None
    if any(str(asset.moneda) == "USD" for _, asset in holdings):
        mep = _dolar_rate(db, None, "AL30", "AL30D", "mep")
        if mep is None or mep <= 0:
            raise HTTPException(
                status_code=503,
                detail="No hay una cotización MEP disponible para calcular la participación del grupo",
            )

    equity = Decimal(str(group.plata_disponible))
    for holding, asset in holdings:
        value = Decimal(str(holding.cantidad)) * Decimal(str(asset.precio_actual))
        if str(asset.moneda) == "USD":
            value *= Decimal(str(mep))
        equity += value
    if equity <= 0:
        raise HTTPException(status_code=400, detail="El valor actual del grupo no es positivo")
    return equity


def _rebalance_group_participations(
    db: Session,
    group: GrupoDeInversion,
    memberships: list[GrupoInversor],
) -> Decimal:
    if any(member.participacion is not None for member in memberships):
        previous_stakes = {
            member.inversor_id: Decimal(str(member.participacion or 0))
            for member in memberships
        }
    else:
        member_ids = [member.inversor_id for member in memberships]
        previous_stakes = dict(
            db.query(
                AporteGrupo.inversor_id,
                func.coalesce(func.sum(AporteGrupo.monto), 0),
            )
            .filter(
                AporteGrupo.grupo_id == group.id,
                AporteGrupo.inversor_id.in_(member_ids),
            )
            .group_by(AporteGrupo.inversor_id)
            .all()
        )
        previous_stakes = {
            member_id: Decimal(str(previous_stakes.get(member_id, 0)))
            for member_id in member_ids
        }

    total_previous_stakes = sum(previous_stakes.values(), Decimal("0"))
    if total_previous_stakes <= 0:
        raise HTTPException(
            status_code=400,
            detail="Necesitás tener aportes registrados para retirar tu parte",
        )

    equity = _group_equity_ars(db, group)
    for member in memberships:
        stake = previous_stakes.get(member.inversor_id, Decimal("0"))
        member.participacion = (equity * stake / total_previous_stakes).quantize(
            PARTICIPATION_QUANTUM,
            rounding=ROUND_HALF_UP,
        )
    return equity


@router.get("/inversores/{inversor_id}/cuenta")
def account_for_inversor(inversor_id: int, db: Session = Depends(get_db),
                         current: Inversor = Depends(get_current_inversor)):
    if current.id != inversor_id:
        raise HTTPException(status_code=403, detail="No autorizado")
    account = db.query(Cuenta).filter(Cuenta.inversor_id == inversor_id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    OperacionService.acreditar_liquidaciones_vencidas(db, account)
    return account


@router.get("/account/balance")
def account_balance(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    OperacionService.acreditar_liquidaciones_vencidas(db, account)
    return {"ars": float(account.saldo_ars), "usd": float(account.saldo_usd)}


@router.get("/cuenta/plazos")
def account_plazos(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    OperacionService.acreditar_liquidaciones_vencidas(db, account)
    settling = db.query(Operacion, Activo).join(Activo, Activo.id == Operacion.activo_id).filter(
        Operacion.cuenta_id == account.id,
        Operacion.tipo == "venta",
        Operacion.estado == "ejecutada",
        Operacion.liquidacion_acreditada.is_(False),
    ).all()
    due = {1: {"ARS": 0.0, "USD": 0.0}, 2: {"ARS": 0.0, "USD": 0.0}}
    for operation, asset in settling:
        bucket = min(max(operation.liquidacion_dias, 1), 2)
        due[bucket][str(asset.moneda)] += float(operation.total)
    return [
        {"label": "Disponible para operar", "detalle": "Liquidación inmediata",
         "ars": float(account.saldo_ars), "usd": float(account.saldo_usd)},
        {"label": "En liquidación (24 hs)", "detalle": "Ventas de acciones y CEDEARs",
         "ars": due[1]["ARS"], "usd": due[1]["USD"]},
        {"label": "En liquidación (48 hs)", "detalle": "Ventas de bonos",
         "ars": due[2]["ARS"], "usd": due[2]["USD"]},
    ]


@router.get("/ordenes/pendientes")
def pending_orders(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    OperacionService.acreditar_liquidaciones_vencidas(db, account)
    rows = db.query(Operacion, Activo).join(Activo, Activo.id == Operacion.activo_id).filter(
        Operacion.cuenta_id == account.id, Operacion.estado == "pendiente").all()
    result = [{"desc": f"{op.tipo.title()} {asset.ticker} x{op.cantidad}",
               "ars": float(op.total) if asset.moneda == "ARS" else 0,
               "usd": float(op.total) if asset.moneda == "USD" else 0} for op, asset in rows]
    sales_to_settle = db.query(Operacion, Activo).join(Activo, Activo.id == Operacion.activo_id).filter(
        Operacion.cuenta_id == account.id,
        Operacion.tipo == "venta",
        Operacion.estado == "ejecutada",
        Operacion.liquidacion_acreditada.is_(False),
    ).all()
    for operation, asset in sales_to_settle:
        result.append({
            "desc": f"Venta {asset.ticker} x{operation.cantidad} (liquidación {operation.liquidacion_dias * 24} hs)",
            "ars": float(operation.total) if asset.moneda == "ARS" else 0,
            "usd": float(operation.total) if asset.moneda == "USD" else 0,
        })
    return result


@router.get("/portfolio")
def portfolio(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    from src.db.models.tenencia_model import Tenencia
    holdings = db.query(Tenencia, Activo).join(Activo, Activo.id == Tenencia.activo_id).filter(
        Tenencia.cuenta_id == account.id).all()
    return [{"symbol": asset.ticker, "qty": float(holding.cantidad),
             "avgPrice": float(holding.precio_promedio),
             "currency": asset.moneda} for holding, asset in holdings]


@router.get("/account/activity")
def account_activity(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    account = db.query(Cuenta).filter_by(inversor_id=current.id).first()
    if account is None:
        raise NotFoundError("Cuenta no encontrada")
    operations = db.query(Operacion, Activo).join(Activo, Activo.id == Operacion.activo_id).filter(
        Operacion.cuenta_id == account.id
    ).order_by(Operacion.fecha.desc()).all()
    rows = []
    for operation, asset in operations:
        status_label = "En liquidación" if operation.tipo == "venta" and not operation.liquidacion_acreditada else operation.estado
        rows.append({
            "id": operation.id,
            "date": operation.fecha.isoformat() if operation.fecha else "",
            "kind": operation.tipo,
            "description": f"{operation.tipo.title()} {asset.ticker} × {operation.cantidad}",
            "currency": str(asset.moneda),
            "amount": float(operation.total),
            "commission": float(operation.comision),
            "status": status_label,
        })
    movements = db.query(Movimiento).filter_by(cuenta_id=account.id).order_by(Movimiento.fecha.desc()).all()
    for movement in movements:
        rows.append({
            "id": -movement.id,
            "date": movement.fecha.isoformat() if movement.fecha else "",
            "kind": movement.tipo,
            "description": movement.descripcion or movement.tipo.title(),
            "currency": movement.moneda,
            "amount": float(movement.monto),
            "commission": 0,
            "status": "Acreditado",
        })
    return sorted(rows, key=lambda item: item["date"], reverse=True)

@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderRequest, db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    symbol, side = payload.symbol, payload.side
    qty, price = payload.qty, payload.price
    if side not in ("buy", "sell") or qty <= 0 or price <= 0:
        raise HTTPException(status_code=422, detail="Orden inválida")
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    asset = db.query(Activo).filter(Activo.ticker == symbol, Activo.activo.is_(True)).first()
    if account is None or asset is None:
        raise NotFoundError("Cuenta o activo no encontrado")
    operation = (OperacionService.comprar if side == "buy" else OperacionService.vender)(
        db, account.id, asset.id, qty)
    return {
        "ok": True,
        "id": str(operation.id),
        "side": side,
        "qty": operation.cantidad,
        "price": operation.precio_unitario,
        "amount": operation.cantidad * operation.precio_unitario,
        "commission": operation.comision,
        "total": operation.total,
        "currency": asset.moneda,
    }


@router.get("/grupos")
def my_groups(db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    groups = db.query(GrupoDeInversion).join(GrupoInversor,
        GrupoInversor.grupo_id == GrupoDeInversion.id).filter(
        GrupoInversor.inversor_id == current.id).order_by(GrupoDeInversion.id).all()
    return [_group_payload(db, group) for group in groups]


@router.post("/grupos", status_code=status.HTTP_201_CREATED)
def create_group(payload: GroupCredentialsRequest, db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    name, password = payload.nombre.strip(), payload.password
    if not name:
        raise HTTPException(status_code=422, detail="El nombre no puede quedar vacío")
    if db.query(GrupoDeInversion).filter(GrupoDeInversion.nombre == name).first():
        raise HTTPException(status_code=409, detail="Ya existe un grupo con ese nombre")
    group = GrupoDeInversion(nombre=name, codigo_union=uuid4().hex[:10].upper(),
        password_hash=hash_password(password), creador_id=current.id, plata_disponible=0)
    db.add(group); db.flush()
    db.add(GrupoInversor(grupo_id=group.id, inversor_id=current.id)); db.commit(); db.refresh(group)
    return _group_payload(db, group)


@router.post("/grupos/unirse")
def join_group(payload: GroupCredentialsRequest, db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    name, password = payload.nombre.strip(), payload.password
    group = db.query(GrupoDeInversion).filter(GrupoDeInversion.nombre == name).first()
    if group is None or not group.password_hash or not verify_password(password, group.password_hash):
        raise HTTPException(status_code=401, detail="Nombre de grupo o contraseña incorrectos")
    membership = db.get(GrupoInversor, (group.id, current.id))
    if membership is None:
        db.add(GrupoInversor(grupo_id=group.id, inversor_id=current.id)); db.commit()
    return _group_payload(db, group)


@router.delete("/grupos/{group_id}/integrantes/me", status_code=status.HTTP_204_NO_CONTENT)
def leave_group(
    group_id: int,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    if not GrupoInversorService(db).delete(group_id, current.id):
        raise HTTPException(status_code=404, detail="No pertenecés al grupo")


@router.post("/grupos/{group_id}/aportes")
def contribute_group(group_id: int, payload: GroupContributionRequest, db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    amount = payload.monto
    group = db.get(GrupoDeInversion, group_id)
    membership = db.get(GrupoInversor, (group_id, current.id))
    account = db.query(Cuenta).filter(Cuenta.inversor_id == current.id).first()
    if group is None: raise NotFoundError("Grupo no encontrado")
    if membership is None: raise HTTPException(status_code=403, detail="No pertenecés al grupo")
    if amount <= 0: raise HTTPException(status_code=422, detail="El aporte debe ser mayor a cero")
    if account is not None:
        OperacionService.acreditar_liquidaciones_vencidas(db, account)
    group = (
        db.query(GrupoDeInversion)
        .filter(GrupoDeInversion.id == group_id)
        .with_for_update()
        .first()
    )
    if group is None:
        raise NotFoundError("Grupo no encontrado")
    if db.get(GrupoInversor, (group_id, current.id)) is None:
        raise HTTPException(status_code=403, detail="No pertenecés al grupo")
    account = (
        db.query(Cuenta)
        .filter(Cuenta.inversor_id == current.id)
        .with_for_update()
        .first()
    )
    account_balance = (
        Decimal(str(account.saldo_ars if payload.moneda == "ARS" else account.saldo_usd))
        if account is not None
        else Decimal("0")
    )
    if account is None or account_balance < amount:
        raise HTTPException(
            status_code=400,
            detail=f"Saldo {payload.moneda} insuficiente para aportar",
        )
    rate = None
    credited_ars = amount
    if payload.moneda == "USD":
        mep = _dolar_rate(db, None, "AL30", "AL30D", "mep")
        if mep is None or mep <= 0:
            raise HTTPException(
                status_code=503,
                detail="No hay una cotización MEP disponible para convertir el aporte",
            )
        rate = Decimal(str(mep)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        credited_ars = (amount * rate).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    try:
        memberships = (
            db.query(GrupoInversor)
            .filter(GrupoInversor.grupo_id == group_id)
            .order_by(GrupoInversor.inversor_id)
            .with_for_update()
            .all()
        )
        if any(member.participacion is not None for member in memberships):
            _rebalance_group_participations(db, group, memberships)
            current_membership = next(
                member for member in memberships if member.inversor_id == current.id
            )
            current_membership.participacion = (
                Decimal(str(current_membership.participacion or 0)) + credited_ars
            ).quantize(PARTICIPATION_QUANTUM, rounding=ROUND_HALF_UP)
        if payload.moneda == "ARS":
            account.saldo_ars = account_balance - amount
        else:
            account.saldo_usd = account_balance - amount
        group.plata_disponible = Decimal(str(group.plata_disponible)) + credited_ars
        db.add(AporteGrupo(
            grupo_id=group_id,
            inversor_id=current.id,
            monto=credited_ars,
            moneda=payload.moneda,
            monto_original=amount,
            cotizacion_mep=rate,
        ))
        db.commit()
    except Exception:
        db.rollback(); raise
    return _group_payload(db, group)


@router.post("/grupos/{group_id}/retiros")
def withdraw_group_share(
    group_id: int,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    group = (
        db.query(GrupoDeInversion)
        .filter(GrupoDeInversion.id == group_id)
        .with_for_update()
        .first()
    )
    if group is None:
        raise NotFoundError("Grupo no encontrado")

    memberships = (
        db.query(GrupoInversor)
        .filter(GrupoInversor.grupo_id == group_id)
        .order_by(GrupoInversor.inversor_id)
        .with_for_update()
        .all()
    )
    if not any(member.inversor_id == current.id for member in memberships):
        raise HTTPException(status_code=403, detail="No pertenecés al grupo")

    account = (
        db.query(Cuenta)
        .filter(Cuenta.inversor_id == current.id)
        .with_for_update()
        .first()
    )
    if account is None:
        raise NotFoundError("Cuenta no encontrada")

    available_cash = Decimal(str(group.plata_disponible))
    if available_cash <= 0:
        raise HTTPException(status_code=400, detail="No hay efectivo disponible en el pozo")

    try:
        _rebalance_group_participations(db, group, memberships)
        total_stake = sum(
            (Decimal(str(member.participacion or 0)) for member in memberships),
            Decimal("0"),
        )
        current_membership = next(
            member for member in memberships if member.inversor_id == current.id
        )
        own_stake = Decimal(str(current_membership.participacion or 0))
        if total_stake <= 0 or own_stake <= 0:
            raise HTTPException(
                status_code=400,
                detail="No tenés participación disponible para retirar",
            )
        percentage = (
            own_stake * Decimal("100") / total_stake
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        amount = OperacionService._dinero(
            available_cash * own_stake / total_stake
        )
        if amount <= 0:
            raise HTTPException(
                status_code=400,
                detail="Tu parte del efectivo disponible es menor a $0,01",
            )
        if amount > own_stake:
            raise HTTPException(
                status_code=409,
                detail="El retiro supera el valor de tu participación actual",
            )

        current_membership.participacion = (
            own_stake - amount
        ).quantize(PARTICIPATION_QUANTUM, rounding=ROUND_HALF_UP)
        remaining_stake = total_stake - amount
        if remaining_stake > 0:
            remaining_percentage = (
                Decimal(str(current_membership.participacion or 0))
                * Decimal("100")
                / remaining_stake
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            remaining_percentage = Decimal("0")
        group.plata_disponible = available_cash - amount
        account.saldo_ars = Decimal(str(account.saldo_ars)) + amount
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "amount": float(amount),
        "percentage": float(percentage),
        "remaining_percentage": float(remaining_percentage),
    }


@router.post("/grupos/{group_id}/operaciones")
def group_operation(group_id: int, payload: GroupOperationRequest, db: Session = Depends(get_db), current: Inversor = Depends(get_current_inversor)):
    OperacionService.verificar_horario()
    group = (
        db.query(GrupoDeInversion)
        .filter(GrupoDeInversion.id == group_id)
        .with_for_update()
        .first()
    )
    if group is None: raise NotFoundError("Grupo no encontrado")
    if db.get(GrupoInversor, (group_id, current.id)) is None:
        raise HTTPException(status_code=403, detail="No pertenecés al grupo")
    ticker = payload.ticker.upper()
    quantity = payload.cantidad
    asset = db.query(Activo).filter(Activo.ticker == ticker, Activo.activo.is_(True)).first()
    if asset is None: raise NotFoundError("Activo no encontrado")
    if quantity <= 0: raise HTTPException(status_code=422, detail="La cantidad debe ser mayor a cero")
    price = Decimal(str(asset.precio_actual))
    gross = quantity * price
    if payload.side == "sell":
        holding = (
            db.query(TenenciaGrupo)
            .filter_by(grupo_id=group_id, activo_id=asset.id)
            .with_for_update()
            .first()
        )
        if holding is None or Decimal(str(holding.cantidad)) < quantity:
            raise HTTPException(
                status_code=400,
                detail="El grupo no tiene suficientes unidades para vender",
            )
        gross_ars = gross
        if str(asset.moneda) == "USD":
            mep = _dolar_rate(db, None, "AL30", "AL30D", "mep")
            if mep is None or mep <= 0:
                raise HTTPException(
                    status_code=503,
                    detail="No hay una cotización MEP disponible para vender este activo",
                )
            gross_ars *= Decimal(str(mep))
        net_ars = OperacionService._dinero(gross_ars * Decimal("0.995"))
        try:
            remaining_quantity = Decimal(str(holding.cantidad)) - quantity
            if remaining_quantity == 0:
                db.delete(holding)
            else:
                holding.cantidad = remaining_quantity
            group.plata_disponible = Decimal(str(group.plata_disponible)) + net_ars
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(group)
        return _group_payload(db, group)

    gross_ars = gross
    if str(asset.moneda) == "USD":
        mep = _dolar_rate(db, None, "AL30", "AL30D", "mep")
        if mep is None or mep <= 0:
            raise HTTPException(
                status_code=503,
                detail="No hay una cotización MEP disponible para comprar este activo",
            )
        gross_ars *= Decimal(str(mep))
    total = (gross_ars * Decimal("1.005")).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    if Decimal(str(group.plata_disponible)) < total:
        raise HTTPException(status_code=400, detail="El pozo del grupo no alcanza")
    holding = db.query(TenenciaGrupo).filter_by(grupo_id=group_id, activo_id=asset.id).first()
    if holding:
        old_qty = Decimal(str(holding.cantidad)); new_qty = old_qty + quantity
        holding.precio_promedio = (old_qty * Decimal(str(holding.precio_promedio)) + gross) / new_qty
        holding.cantidad = new_qty
    else:
        db.add(TenenciaGrupo(grupo_id=group_id, activo_id=asset.id, cantidad=quantity, precio_promedio=price))
    group.plata_disponible = Decimal(str(group.plata_disponible)) - total
    db.commit(); db.refresh(group)
    return _group_payload(db, group)
