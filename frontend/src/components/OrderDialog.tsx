import { useCallback, useEffect, useState } from "react";
import { X } from "lucide-react";
import {
  getBalance,
  getPortfolio,
  placeOrder,
  type Asset,
  type Holding,
  type OrderExecution,
} from "@/lib/api";

const fmtCurrency = (value: number, currency: Asset["currency"]) =>
  value.toLocaleString("es-AR", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  });

const fmt = (value: number, asset: Asset) => fmtCurrency(value, asset.currency);

const roundMoney = (value: number) => Math.round((value + Number.EPSILON) * 100) / 100;

export function OrderDialog({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const [side, setSide] = useState<"buy" | "sell">("buy");
  const [qtyText, setQtyText] = useState("1");
  const qty = Math.max(0, Math.floor(Number(qtyText) || 0));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [execution, setExecution] = useState<OrderExecution | null>(null);
  const [balance, setBalance] = useState<{ ars: number; usd: number } | null>(null);
  const [holding, setHolding] = useState<Holding | null>(null);
  const [loadingAvailability, setLoadingAvailability] = useState(true);

  const loadAvailability = useCallback(async () => {
    setLoadingAvailability(true);
    try {
      const [availableBalance, portfolio] = await Promise.all([getBalance(), getPortfolio()]);
      setBalance(availableBalance);
      setHolding(portfolio.find((item) => item.symbol === asset.symbol) ?? null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cargar la disponibilidad.");
    } finally {
      setLoadingAvailability(false);
    }
  }, [asset.symbol]);

  useEffect(() => {
    void loadAvailability();
  }, [loadAvailability]);

  const availableCash = balance
    ? asset.currency === "ARS" ? balance.ars : balance.usd
    : 0;
  const availableUnits = holding ? Math.floor(holding.qty) : 0;
  const availableText = side === "buy"
    ? fmt(availableCash, asset)
    : `${availableUnits} unidad${availableUnits === 1 ? "" : "es"}`;
  const estimatedAmount = asset.price * qty;
  const estimatedCommission = roundMoney(estimatedAmount * 0.005);
  const estimatedTotal = roundMoney(
    side === "buy"
      ? estimatedAmount + estimatedCommission
      : estimatedAmount - estimatedCommission,
  );

  async function submit() {
    if (qty < 1) {
      setError("Ingresá una cantidad válida.");
      return;
    }
    if (loadingAvailability) {
      setError("Esperá a que cargue la disponibilidad.");
      return;
    }
    if (side === "sell" && qty > availableUnits) {
      setError(`Solo tenés ${availableUnits} unidad${availableUnits === 1 ? "" : "es"} de ${asset.symbol}.`);
      return;
    }
    if (side === "buy" && estimatedTotal > availableCash) {
      setError(`No tenés suficiente saldo disponible para comprar ${qty} unidad${qty === 1 ? "" : "es"}.`);
      return;
    }

    setSubmitting(true);
    setError("");
    setExecution(null);
    try {
      const result = await placeOrder({ symbol: asset.symbol, side, qty, price: asset.price });
      await loadAvailability();
      setExecution(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo ejecutar la orden.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 px-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="order-dialog-title"
        className="w-full max-w-md rounded-xl border border-border bg-card p-6"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div>
            <h2 id="order-dialog-title" className="font-display text-lg font-semibold">Operar {asset.symbol}</h2>
            <p className="text-sm text-muted-foreground">{asset.name} · {fmt(asset.price, asset)}</p>
          </div>
          <button onClick={onClose} aria-label="Cerrar" className="text-muted-foreground hover:text-foreground">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => setSide("buy")}
            className={`rounded-md py-2 text-sm font-semibold ${side === "buy" ? "bg-gain text-background" : "bg-muted"}`}
          >
            Comprar
          </button>
          <button
            type="button"
            onClick={() => setSide("sell")}
            className={`rounded-md py-2 text-sm font-semibold ${side === "sell" ? "bg-loss text-background" : "bg-muted"}`}
          >
            Vender
          </button>
        </div>
        <div className="mt-4 flex items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground">
            {side === "buy" ? "Plata disponible para invertir" : "Unidades disponibles"}
          </p>
          <p className="font-mono text-sm font-semibold" aria-live="polite">
            {loadingAvailability ? "Cargando..." : availableText}
          </p>
        </div>
        <div className="mt-3 flex items-end gap-2">
          <div className="min-w-0 flex-1">
            <label htmlFor="order-quantity" className="block text-xs text-muted-foreground">Cantidad</label>
            <input
              id="order-quantity"
              type="number"
              min={1}
              step={1}
              value={qtyText}
              disabled={submitting}
              onChange={(event) => setQtyText(event.target.value)}
              className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
            />
          </div>
          <button
            type="button"
            disabled={submitting || loadingAvailability}
            onClick={() => {
              if (side === "sell") {
                setQtyText(String(availableUnits));
              } else {
                const maxAffordable = availableCash > 0
                  ? Math.floor(availableCash / (asset.price * 1.005))
                  : 0;
                setQtyText(String(maxAffordable));
              }
            }}
            className="mb-0 rounded-md border border-border px-3 py-2 text-xs font-semibold hover:bg-muted disabled:opacity-60"
          >
            Máximo
          </button>
        </div>
        <div className="mt-3 space-y-1.5 border-t border-border pt-3 text-sm">
          <div className="flex justify-between gap-3">
            <span className="text-muted-foreground">Importe</span>
            <span className="font-mono">{fmt(estimatedAmount, asset)}</span>
          </div>
          <div className="flex justify-between gap-3">
            <span className="text-muted-foreground">Comisión (0,5%)</span>
            <span className="font-mono">{fmt(estimatedCommission, asset)}</span>
          </div>
          <div className="flex justify-between gap-3 font-semibold">
            <span>{side === "buy" ? "Débito total estimado" : "Acreditación neta estimada"}</span>
            <span className="font-mono">{fmt(estimatedTotal, asset)}</span>
          </div>
        </div>
        <button
          type="button"
          onClick={submit}
          disabled={submitting || loadingAvailability}
          className="mt-4 w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground disabled:opacity-60"
        >
          {submitting ? "Procesando..." : "Confirmar orden"}
        </button>
        {error && <p role="alert" className="mt-3 text-xs text-loss">{error}</p>}
        {execution && (
          <div role="status" className="mt-3 space-y-1 rounded-md bg-muted p-3 text-xs">
            <p className="font-semibold text-gain">
              Orden ejecutada ({execution.side === "buy" ? "compra" : "venta"} {execution.qty} {asset.symbol}).
            </p>
            <p className="flex justify-between gap-3">
              <span className="text-muted-foreground">Cotización aplicada por el servidor</span>
              <span className="font-mono">{fmtCurrency(execution.price, execution.currency)} / unidad</span>
            </p>
            <p className="flex justify-between gap-3">
              <span className="text-muted-foreground">Importe ejecutado</span>
              <span className="font-mono">{fmtCurrency(execution.amount, execution.currency)}</span>
            </p>
            <p className="flex justify-between gap-3">
              <span className="text-muted-foreground">Comisión ejecutada</span>
              <span className="font-mono">{fmtCurrency(execution.commission, execution.currency)}</span>
            </p>
            <p className="flex justify-between gap-3 font-semibold">
              <span>{execution.side === "buy" ? "Débito total" : "Acreditación neta"}</span>
              <span className="font-mono">{fmtCurrency(execution.total, execution.currency)}</span>
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
