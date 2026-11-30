import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppHeader } from "@/components/AppHeader";
import { RequireAuth } from "@/components/RequireAuth";
import { Button } from "@/components/ui/button";
import { getActivity, type ActivityItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export const Route = createFileRoute("/actividad")({ component: () => <RequireAuth><Activity /></RequireAuth> });

const PAGE_SIZE = 10;

function Activity() {
  const { user } = useAuth();
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [kind, setKind] = useState("todos");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const load = useCallback(() => {
    if (!user) return;
    setLoading(true); setError("");
    getActivity().then(setItems).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "No se pudo cargar la actividad."))
      .finally(() => setLoading(false));
  }, [user]);
  useEffect(() => { load(); }, [load]);
  const filtered = useMemo(() => items.filter((item) => {
    const day = item.date.slice(0, 10);
    return (kind === "todos" || item.kind === kind)
      && (!from || day >= from) && (!to || day <= to);
  }), [items, kind, from, to]);
  const pageCount = Math.ceil(filtered.length / PAGE_SIZE);
  const currentPage = Math.min(page, Math.max(1, pageCount));
  const pageStart = (currentPage - 1) * PAGE_SIZE;
  const pageItems = filtered.slice(pageStart, pageStart + PAGE_SIZE);
  const exportCsv = () => {
    const escape = (value: string | number) => `"${String(value).replaceAll('"', '""')}"`;
    const lines = [["Fecha", "Tipo", "Detalle", "Moneda", "Importe", "Comisión", "Estado"], ...filtered.map((i) => [i.date, i.kind, i.description, i.currency, i.amount, i.commission, i.status])];
    const blob = new Blob(["\uFEFF" + lines.map((line) => line.map(escape).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const link = document.createElement("a");
    link.href = url; link.download = "invertix-actividad.csv"; link.click(); URL.revokeObjectURL(url);
  };
  const money = (value: number, currency: string) => value.toLocaleString("es-AR", { style: "currency", currency, maximumFractionDigits: 2 });
  return <div className="min-h-screen bg-background text-foreground"><AppHeader /><main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">
    <div className="flex flex-wrap items-end justify-between gap-4"><div><h1 className="font-display text-2xl font-semibold">Actividad</h1><p className="text-sm text-muted-foreground">Operaciones, depósitos, retiros y liquidaciones de tu cuenta.</p></div><Button variant="outline" onClick={exportCsv} disabled={!filtered.length}>Descargar CSV</Button></div>
    <section className="flex flex-wrap gap-3 rounded-xl border border-border bg-card p-4">
      <label className="grid gap-1 text-xs text-muted-foreground">Tipo<select value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }} className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground"><option value="todos">Todos</option><option value="compra">Compras</option><option value="venta">Ventas</option><option value="deposito">Depósitos</option><option value="extraccion">Retiros</option></select></label>
      <label className="grid gap-1 text-xs text-muted-foreground">Desde<input type="date" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1); }} className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground" /></label>
      <label className="grid gap-1 text-xs text-muted-foreground">Hasta<input type="date" value={to} onChange={(e) => { setTo(e.target.value); setPage(1); }} className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground" /></label>
    </section>
    {loading && <p role="status" className="text-sm text-muted-foreground">Cargando actividad…</p>}
    {error && <p role="alert" className="flex gap-3 text-sm text-loss">{error}<button onClick={load} className="underline">Reintentar</button></p>}
    {!loading && !error && (filtered.length ? <>
      <div className="overflow-x-auto rounded-xl border border-border bg-card"><table className="w-full min-w-[720px] text-sm"><thead><tr className="border-b border-border text-left text-xs uppercase text-muted-foreground"><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Movimiento</th><th className="px-4 py-3 text-right">Importe</th><th className="px-4 py-3 text-right">Comisión</th><th className="px-4 py-3">Estado</th></tr></thead><tbody>{pageItems.map((item) => <tr key={`${item.kind}-${item.id}`} className="border-b border-border/50 last:border-0"><td className="px-4 py-3">{new Date(item.date).toLocaleString("es-AR")}</td><td className="px-4 py-3">{item.description}</td><td className="px-4 py-3 text-right font-mono">{money(item.amount, item.currency)}</td><td className="px-4 py-3 text-right font-mono">{money(item.commission, item.currency)}</td><td className="px-4 py-3">{item.status}</td></tr>)}</tbody></table></div>
      {pageCount > 1 && <nav aria-label="Paginación de actividad" className="flex flex-wrap items-center justify-between gap-3">
        <p aria-live="polite" className="text-sm text-muted-foreground">Mostrando {pageStart + 1}–{pageStart + pageItems.length} de {filtered.length} actividades</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" size="sm" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>Anterior</Button>
          <span className="text-sm">Página {currentPage} de {pageCount}</span>
          <Button type="button" variant="outline" size="sm" disabled={currentPage === pageCount} onClick={() => setPage(currentPage + 1)}>Siguiente</Button>
        </div>
      </nav>}
    </> : <div className="rounded-xl border border-border bg-card p-10 text-center text-sm text-muted-foreground">No hay movimientos para esos filtros.</div>)}
  </main></div>;
}
