import { RequireAuth } from "@/components/RequireAuth";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { ArrowLeftRight, LogOut, Plus, UserPlus } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  contributeToGroup,
  createGroup,
  getDolarQuotes,
  getAssets,
  getGroups,
  groupBuy,
  groupSell,
  leaveGroup,
  joinGroup,
  withdrawGroupShare,
  type Asset,
  type Group,
  type Moneda,
} from "@/lib/api";

export const Route = createFileRoute("/grupos")({
  validateSearch: (search: Record<string, unknown>) => ({
    groupId: typeof search.groupId === "string" ? search.groupId : undefined,
    symbol: typeof search.symbol === "string" ? search.symbol : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Invertix — Grupos de inversión" },
      { name: "description", content: "Creá o unite a un grupo con amigos, junten plata y compren activos entre todos." },
      { property: "og:title", content: "Invertix — Grupos de inversión" },
      { property: "og:description", content: "Invertí en equipo: un pozo común para comprar activos con tus amigos." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: () => (
    <RequireAuth>
      <Grupos />
    </RequireAuth>
  ),
});

const fmt = (n: number) =>
  n.toLocaleString("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 2 });
const fmtUsd = (n: number) =>
  n.toLocaleString("es-AR", { style: "currency", currency: "USD", maximumFractionDigits: 2 });

function Grupos() {
  const { groupId: requestedGroupId, symbol: requestedSymbol } = Route.useSearch();
  const { user } = useAuth();
  const [groups, setGroups] = useState<Group[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newPass, setNewPass] = useState("");
  const [code, setCode] = useState("");
  const [joinPass, setJoinPass] = useState("");
  const [groupAction, setGroupAction] = useState<"create" | "join" | null>(null);
  const [amount, setAmount] = useState(10000);
  const [currency, setCurrency] = useState<Moneda>("ARS");
  const [summaryCurrency, setSummaryCurrency] = useState<Moneda>("ARS");
  const [mep, setMep] = useState<number | null>(null);
  const [quoteError, setQuoteError] = useState("");
  const [symbol, setSymbol] = useState("");
  const [qty, setQty] = useState(1);
  const [sellQty, setSellQty] = useState(1);
  const [sellSymbol, setSellSymbol] = useState("");
  const [msg, setMsg] = useState("");
  const [buyError, setBuyError] = useState("");
  const [sellError, setSellError] = useState("");
  const [leaveDialogOpen, setLeaveDialogOpen] = useState(false);
  const [leavingGroup, setLeavingGroup] = useState(false);
  const [leaveError, setLeaveError] = useState("");
  const [withdrawDialogOpen, setWithdrawDialogOpen] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawError, setWithdrawError] = useState("");
  const [groupsLoading, setGroupsLoading] = useState(true);
  const [groupsError, setGroupsError] = useState("");
  const [assetsError, setAssetsError] = useState("");

  const refresh = async (selectId?: string | null) => {
    setGroupsLoading(true);
    setGroupsError("");
    try {
      const g = await getGroups();
      setGroups([...g]);
      setActiveId((cur) => selectId !== undefined ? selectId : cur ?? g[0]?.id ?? null);
    } catch (error) {
      setGroupsError(error instanceof Error ? error.message : "No se pudieron cargar tus grupos.");
    } finally {
      setGroupsLoading(false);
    }
  };

  useEffect(() => {
    refresh();
    getAssets().then((availableAssets) => {
      setAssets(availableAssets);
      setSymbol(availableAssets[0]?.symbol ?? "");
    }).catch((error: unknown) => {
      setAssetsError(error instanceof Error ? error.message : "No se pudieron cargar los activos.");
    });
    getDolarQuotes()
      .then((quotes) => setMep(quotes.mep))
      .catch((error: unknown) => {
        setQuoteError(error instanceof Error ? error.message : "No se pudo obtener MEP.");
      });
  }, []);

  useEffect(() => {
    if (requestedGroupId && groups.some((item) => item.id === requestedGroupId)) {
      setActiveId(requestedGroupId);
    }
    if (requestedSymbol && assets.some((item) => item.symbol === requestedSymbol)) {
      setSymbol(requestedSymbol);
    }
  }, [assets, groups, requestedGroupId, requestedSymbol]);

  const group = groups.find((g) => g.id === activeId) ?? null;
  const asset = assets.find((a) => a.symbol === symbol);
  const sellHolding =
    group?.holdings.find((holding) => holding.symbol === sellSymbol) ?? group?.holdings[0] ?? null;
  const sellAsset = sellHolding
    ? assets.find((availableAsset) => availableAsset.symbol === sellHolding.symbol)
    : undefined;
  const totalPool = group ? group.members.reduce((s, m) => s + m.contributed, 0) : 0;
  const ownParticipation = group?.members.find((member) => member.id === user?.id)?.participation ?? 0;
  const withdrawalAmount = group
    ? Math.round((group.cash * ownParticipation + Number.EPSILON) * 100) / 100
    : 0;
  const exchangeRate = mep !== null && mep > 0 ? mep : null;
  const formatSummaryAmount = (value: number) =>
    summaryCurrency === "ARS"
      ? fmt(value)
      : exchangeRate === null ? "No disponible" : fmtUsd(value / exchangeRate);
  const estimatedBuyTotal =
    asset ? asset.price * qty * 1.005 : null;
  const estimatedBuyDebitARS =
    !asset
      ? null
      : asset.currency === "USD"
        ? exchangeRate === null ? null : asset.price * qty * exchangeRate * 1.005
        : asset.price * qty * 1.005;
  const assetSelectionLabel = asset ? "Cambiar activo" : "Elegir activo";
  const estimatedSaleCreditARS = sellAsset
    ? sellAsset.currency === "USD"
      ? exchangeRate === null ? null : sellAsset.price * sellQty * exchangeRate * 0.995
      : sellAsset.price * sellQty * 0.995
    : null;
  async function onCreate() {
    if (!newName.trim()) return setMsg("Poné un nombre para el grupo.");
    if (newPass.length < 4) return setMsg("La contraseña debe tener al menos 4 caracteres.");
    let g;
    try {
      g = await createGroup(newName.trim(), newPass);
    } catch (e) {
      return setMsg((e as Error).message);
    }
    setNewName("");
    setNewPass("");
    setMsg(`Grupo creado. Compartí el nombre "${g.name}" y la contraseña con tus amigos.`);
    setGroupAction(null);
    refresh(g.id);
  }
  async function onJoin() {
    let g;
    try {
      g = await joinGroup(code.trim(), joinPass);
    } catch (e) {
      return setMsg((e as Error).message);
    }
    setCode("");
    setJoinPass("");
    setMsg(`Te uniste a "${g.name}".`);
    setGroupAction(null);
    refresh(g.id);
  }
  async function onContribute() {
    if (!group) return;
    if (!Number.isFinite(amount) || amount <= 0) {
      setMsg("Poné un monto mayor a cero.");
      return;
    }
    try {
      await contributeToGroup(group.id, amount, currency);
      setMsg(`Aportaste ${currency === "ARS" ? fmt(amount) : fmtUsd(amount)} al pozo.`);
      await refresh();
    } catch (e) {
      setMsg((e as Error).message);
    }
  }
  async function onBuy() {
    if (!group || !asset) return;
    setBuyError("");
    setMsg("");
    try {
      await groupBuy(group.id, asset.symbol, qty);
      setMsg(`Compra grupal: ${qty} ${asset.symbol}.`);
      refresh();
    } catch (reason) {
      setBuyError(
        reason instanceof Error
          ? reason.message
          : "No se pudo comprar el activo para el grupo.",
      );
    }
  }
  async function onSell() {
    if (!group || !sellHolding || !sellAsset) return;
    setSellError("");
    setMsg("");
    if (!Number.isFinite(sellQty) || sellQty <= 0) {
      setSellError("Ingresá una cantidad válida para vender.");
      return;
    }
    if (sellQty > sellHolding.qty) {
      setSellError(`El grupo solo tiene ${sellHolding.qty} unidades de ${sellHolding.symbol}.`);
      return;
    }
    try {
      await groupSell(group.id, sellHolding.symbol, sellQty);
      setMsg(`Venta grupal: ${sellQty} ${sellHolding.symbol}.`);
      await refresh(group.id);
    } catch (reason) {
      setSellError(
        reason instanceof Error
          ? reason.message
          : "No se pudo vender el activo del grupo.",
      );
    }
  }
  async function onLeaveGroup() {
    if (!group || leavingGroup) return;
    setLeavingGroup(true);
    setLeaveError("");
    setMsg("");
    try {
      await leaveGroup(group.id);
      setLeaveDialogOpen(false);
      setMsg(`Saliste de "${group.name}".`);
      const nextGroupId = groups.find((item) => item.id !== group.id)?.id ?? null;
      setGroups((current) => current.filter((item) => item.id !== group.id));
      setActiveId(nextGroupId);
      await refresh(nextGroupId);
    } catch (error) {
      setLeaveError(error instanceof Error ? error.message : "No se pudo salir del grupo.");
    } finally {
      setLeavingGroup(false);
    }
  }
  async function onWithdrawGroupShare() {
    if (!group || withdrawing) return;
    setWithdrawing(true);
    setWithdrawError("");
    setMsg("");
    try {
      const withdrawal = await withdrawGroupShare(group.id);
      setWithdrawDialogOpen(false);
      setMsg(
        `Retiraste ${fmt(withdrawal.amount)} (${withdrawal.percentage.toLocaleString("es-AR", {
          maximumFractionDigits: 2,
        })}% de participación). Tu porcentaje restante es ${withdrawal.remaining_percentage.toLocaleString(
          "es-AR",
          { maximumFractionDigits: 2 },
        )}%. El monto se acreditó a tu cuenta.`,
      );
      await refresh(group.id);
    } catch (error) {
      setWithdrawError(
        error instanceof Error ? error.message : "No se pudo retirar tu parte del pozo.",
      );
    } finally {
      setWithdrawing(false);
    }
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-8 px-4 py-6 sm:px-6 sm:py-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="font-display text-3xl font-bold">Grupos de inversión</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Juntá plata con amigos o conocidos y compren activos entre todos.
            </p>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setGroupAction("create")}
              className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
            >
              <Plus className="size-4" />
              Crear
            </button>
            <button
              type="button"
              onClick={() => setGroupAction("join")}
              className="inline-flex items-center gap-2 rounded-md border border-border bg-card px-4 py-2 text-sm font-semibold"
            >
              <UserPlus className="size-4" />
              Unirse
            </button>
          </div>
        </div>

        {groupAction === "create" && (
          <section className="ml-auto max-w-xl rounded-xl border border-border bg-card p-5">
            <div className="flex items-start justify-between gap-4">
              <h2 className="font-display text-lg font-semibold">Crear un grupo</h2>
              <button type="button" onClick={() => setGroupAction(null)} className="text-sm text-muted-foreground hover:text-foreground">
                Cerrar
              </button>
            </div>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Nombre del grupo"
                className="min-w-0 flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm" />
              <input type="password" value={newPass} onChange={(e) => setNewPass(e.target.value)} placeholder="Contraseña para unirse"
                className="min-w-0 flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm" />
              <button type="button" onClick={onCreate} className="rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Crear</button>
            </div>
          </section>
        )}

        {groupAction === "join" && (
          <section className="ml-auto max-w-xl rounded-xl border border-border bg-card p-5">
            <div className="flex items-start justify-between gap-4">
              <h2 className="font-display text-lg font-semibold">Unirme a un grupo</h2>
              <button type="button" onClick={() => setGroupAction(null)} className="text-sm text-muted-foreground hover:text-foreground">
                Cerrar
              </button>
            </div>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Nombre del grupo"
                className="min-w-0 flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm" />
              <input type="password" value={joinPass} onChange={(e) => setJoinPass(e.target.value)} placeholder="Contraseña"
                className="min-w-0 flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm" />
              <button type="button" onClick={onJoin} className="rounded-md bg-secondary px-4 py-2 text-sm font-semibold">Unirse</button>
            </div>
          </section>
        )}

        {msg && <p className="text-sm text-primary">{msg}</p>}
        {groupsError && (
          <p role="alert" className="flex flex-wrap items-center gap-3 text-sm text-loss">
            {groupsError}
            <button type="button" onClick={() => void refresh()} className="underline">
              Reintentar
            </button>
          </p>
        )}

        <section className="grid gap-6 lg:grid-cols-4">
          <aside className="space-y-2">
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Mis grupos</p>
            {groupsLoading && <p role="status" className="text-sm text-muted-foreground">Cargando grupos…</p>}
            {!groupsLoading && !groupsError && groups.length === 0 && (
              <p className="text-sm text-muted-foreground">Todavía no pertenecés a ningún grupo.</p>
            )}
            {groups.map((g) => (
              <button key={g.id} onClick={() => setActiveId(g.id)}
                className={`w-full rounded-lg border border-border p-3 text-left text-sm ${g.id === activeId ? "bg-muted" : "bg-card"}`}>
                <div className="font-semibold">{g.name}</div>
                <div className="text-xs text-muted-foreground">{g.members.length} miembros</div>
              </button>
            ))}
          </aside>

          {group && (
            <div className="space-y-6 lg:col-span-3">
              <div className="space-y-3">
                <div className="flex flex-wrap justify-end gap-2">
                  <Button
                    type="button"
                    variant="destructive"
                    onClick={() => {
                      setMsg("");
                      setLeaveError("");
                      setLeaveDialogOpen(true);
                    }}
                  >
                    <LogOut aria-hidden="true" />
                    Salir del grupo
                  </Button>
                  <button
                    type="button"
                    aria-label={`Mostrar pozo y total aportado en ${summaryCurrency === "ARS" ? "USD" : "ARS"}`}
                    onClick={() => setSummaryCurrency((value) => value === "ARS" ? "USD" : "ARS")}
                    className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground shadow-md transition hover:scale-[1.02] hover:bg-primary/90 hover:shadow-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <ArrowLeftRight className="size-4" aria-hidden="true" />
                    Ver en {summaryCurrency === "ARS" ? "USD" : "ARS"}
                  </button>
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  <Stat
                    label={`Pozo disponible (${summaryCurrency})`}
                    value={formatSummaryAmount(group.cash)}
                  />
                  <Stat
                    label={`Total aportado (${summaryCurrency})`}
                    value={formatSummaryAmount(totalPool)}
                  />
                </div>
              </div>
              {summaryCurrency === "USD" && exchangeRate === null && (
                <p role="status" className="text-xs text-muted-foreground">
                  {quoteError || "No hay una cotización MEP disponible para mostrar el pozo en USD."}
                </p>
              )}

              <div className="grid gap-6 md:grid-cols-2">
                <div className="rounded-xl border border-border bg-card p-5">
                  <h2 className="font-display text-lg font-semibold">Miembros y aportes</h2>
                  <ul className="mt-3 space-y-2 text-sm">
                    {group.members.map((m) => (
                      <li key={m.id} className="flex flex-col gap-1 sm:flex-row sm:justify-between">
                        <span className="break-words">{m.name}</span>
                        <span className="break-words font-mono sm:text-right">
                          {fmt(m.contributed)}
                          {m.contributedUsd > 0 && (
                            <span className="ml-1 text-xs text-muted-foreground">
                              ({fmtUsd(m.contributedUsd)} aportados)
                            </span>
                          )}{" "}
                          <span className="text-muted-foreground">
                            ({(m.participation * 100).toFixed(0)}%)
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <select
                      value={currency}
                      onChange={(event) => {
                        if (event.target.value === "ARS" || event.target.value === "USD") {
                          const nextCurrency = event.target.value;
                          setCurrency(nextCurrency);
                          setAmount(nextCurrency === "ARS" ? 10000 : 100);
                        }
                      }}
                      className="rounded-md border border-input bg-background px-3 py-2 text-sm">
                      <option value="ARS">ARS</option>
                      <option value="USD">USD</option>
                    </select>
                    <input type="number" min={0.01} step={0.01} value={amount} onChange={(e) => setAmount(Number(e.target.value))}
                      className="min-w-0 flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm" />
                    <button onClick={onContribute} className="min-h-10 rounded-md bg-primary px-4 text-sm font-semibold text-primary-foreground">Aportar</button>
                  </div>
                  {currency === "USD" && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      {mep
                        ? `Acreditación estimada: ${fmt(amount * mep)} al MEP de ${fmt(mep)}.`
                        : quoteError || "No hay una cotización MEP disponible."}
                    </p>
                  )}
                  <div className="mt-4 border-t border-border pt-4">
                    <p className="text-sm">
                      Tu participación:{" "}
                      <span className="font-semibold">
                        {(ownParticipation * 100).toLocaleString("es-AR", {
                          maximumFractionDigits: 2,
                        })}%
                      </span>
                      {" · "}
                      <span className="font-mono">{fmt(withdrawalAmount)}</span>
                      <span className="text-muted-foreground"> del efectivo disponible</span>
                    </p>
                    <Button
                      type="button"
                      variant="destructive"
                      className="mt-3"
                      disabled={withdrawalAmount <= 0 || ownParticipation <= 0}
                      onClick={() => {
                        setMsg("");
                        setWithdrawError("");
                        setWithdrawDialogOpen(true);
                      }}
                    >
                      Retirar mi parte del pozo
                    </Button>
                  </div>
                </div>

                <div className="min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5">
                  <h2 className="font-display text-lg font-semibold">Comprar con el pozo</h2>
                  {assetsError && <p role="alert" className="mt-2 text-sm text-loss">{assetsError}</p>}
                  {asset ? (
                    <div className="mt-3 rounded-lg border border-border bg-background p-3">
                      <p className="font-semibold">{asset.symbol} — {asset.name}</p>
                      <p className="mt-1 text-xs text-muted-foreground">{asset.type} · {asset.currency}</p>
                    </div>
                  ) : (
                    <p className="mt-3 text-sm text-muted-foreground">Todavía no elegiste un activo.</p>
                  )}
                  {assets.length > 0 ? (
                    <Button asChild variant="outline" className="mt-3 w-full">
                      <Link to="/operar" search={{ groupId: group.id }}>
                        {assetSelectionLabel}
                      </Link>
                    </Button>
                  ) : (
                    <Button type="button" variant="outline" className="mt-3 w-full" disabled>
                      {assetSelectionLabel}
                    </Button>
                  )}
                  <input type="number" min={1} value={qty} disabled={!asset} onChange={(e) => setQty(Math.max(1, Number(e.target.value)))}
                    className="mt-2 w-full rounded-md border border-input bg-background px-3 py-2 text-sm" />
                  <div className="mt-3 flex justify-between text-sm">
                    <span className="text-muted-foreground">
                      Total estimado en {asset?.currency ?? "ARS"} + comisión 0,5%
                    </span>
                    <span className="font-mono">
                      {estimatedBuyTotal === null
                        ? "—"
                        : asset?.currency === "USD" ? fmtUsd(estimatedBuyTotal) : fmt(estimatedBuyTotal)}
                    </span>
                  </div>
                  {asset?.currency === "USD" && (
                    <div className="mt-2 flex justify-between gap-3 text-xs">
                      <span className="text-muted-foreground">Débito aproximado del pozo (ARS)</span>
                      <span className="font-mono">
                        {estimatedBuyDebitARS === null ? "No disponible" : fmt(estimatedBuyDebitARS)}
                      </span>
                    </div>
                  )}
                  {asset?.currency === "USD" && exchangeRate === null && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      {quoteError || "No hay una cotización MEP disponible para estimar el débito en ARS."}
                    </p>
                  )}
                  <button disabled={!asset} onClick={onBuy} className="mt-4 w-full rounded-md bg-gain py-2 font-semibold text-background disabled:cursor-not-allowed disabled:opacity-50">Comprar para el grupo</button>
                  {buyError && <p role="alert" className="mt-2 text-sm text-loss">{buyError}</p>}
                </div>
              </div>

              <div className="rounded-xl border border-border bg-card p-5">
                <h2 className="font-display text-lg font-semibold">Cartera del grupo</h2>
                {group.holdings.length === 0 ? (
                  <p className="mt-2 text-sm text-muted-foreground">Todavía no compraron nada.</p>
                ) : (
                  <ul className="mt-3 space-y-2 text-sm">
                    {group.holdings.map((h) => {
                      const p = assets.find((a) => a.symbol === h.symbol)?.price ?? h.avgPrice;
                      const marketValue = p * h.qty;
                      const valueARS = h.currency === "ARS"
                        ? marketValue
                        : exchangeRate === null ? null : marketValue * exchangeRate;
                      const valueUSD = h.currency === "USD"
                        ? marketValue
                        : exchangeRate === null ? null : marketValue / exchangeRate;
                      const pnl = h.avgPrice > 0 ? ((p - h.avgPrice) / h.avgPrice) * 100 : 0;
                      return (
                        <li key={h.symbol} className="flex justify-between gap-4 border-t border-border pt-3">
                          <span className="shrink-0">
                            <b>{h.symbol}</b> <span className="text-muted-foreground">x{h.qty}</span>
                          </span>
                          <span className="text-right font-mono">
                            <span className="block">{valueARS === null ? "ARS —" : fmt(valueARS)}</span>
                            <span className="block text-muted-foreground">
                              {valueUSD === null ? "USD —" : fmtUsd(valueUSD)}
                            </span>
                            <span className={pnl >= 0 ? "text-gain" : "text-loss"}>{pnl.toFixed(1)}%</span>
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                )}
                <div className="mt-5 border-t border-border pt-4">
                  <h3 className="font-display text-base font-semibold">Vender activos del grupo</h3>
                  {group.holdings.length === 0 ? (
                    <p className="mt-2 text-sm text-muted-foreground">
                      El grupo todavía no tiene activos para vender.
                    </p>
                  ) : (
                    <>
                      <div className="mt-3 grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end">
                        <label className="grid gap-1 text-xs text-muted-foreground">
                          Activo
                          <select
                            value={sellHolding?.symbol ?? ""}
                            onChange={(event) => setSellSymbol(event.target.value)}
                            className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground"
                          >
                            {group.holdings.map((holding) => (
                              <option key={holding.symbol} value={holding.symbol}>
                                {holding.symbol} — {holding.qty} unidades
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="grid gap-1 text-xs text-muted-foreground">
                          Cantidad (máx. {sellHolding?.qty ?? 0})
                          <input
                            type="number"
                            min={0.0001}
                            max={sellHolding?.qty}
                            step={0.0001}
                            value={sellQty}
                            onChange={(event) => setSellQty(Number(event.target.value))}
                            className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground"
                          />
                        </label>
                        <Button
                          type="button"
                          variant="destructive"
                          onClick={onSell}
                          disabled={!sellAsset}
                        >
                          Vender
                        </Button>
                      </div>
                      {sellAsset?.currency === "USD" && exchangeRate === null && (
                        <p role="status" className="mt-2 text-xs text-muted-foreground">
                          {quoteError || "No hay una cotización MEP disponible para estimar la acreditación."}
                        </p>
                      )}
                      <p className="mt-2 text-sm">
                        <span className="text-muted-foreground">Acreditación estimada al pozo (ARS, neta de comisión): </span>
                        <span className="font-mono">
                          {estimatedSaleCreditARS === null
                            ? "No disponible"
                            : fmt(estimatedSaleCreditARS)}
                        </span>
                      </p>
                      {!sellAsset && (
                        <p role="status" className="mt-2 text-xs text-muted-foreground">
                          El activo seleccionado no está disponible para operar.
                        </p>
                      )}
                    </>
                  )}
                  {sellError && <p role="alert" className="mt-2 text-sm text-loss">{sellError}</p>}
                </div>
              </div>
            </div>
          )}
        </section>
      </main>
      <AlertDialog open={leaveDialogOpen} onOpenChange={setLeaveDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>¿Salir de {group?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              Ya no tendrás acceso al grupo. Tus aportes y las inversiones existentes no se revierten.
              El líder del grupo no puede salir.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {leaveError && <p role="alert" className="text-sm text-loss">{leaveError}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={leavingGroup}>Cancelar</AlertDialogCancel>
            <AlertDialogAction
              disabled={leavingGroup}
              onClick={(event) => {
                event.preventDefault();
                void onLeaveGroup();
              }}
              className="bg-destructive text-destructive-foreground shadow-sm hover:bg-destructive/90"
            >
              {leavingGroup ? "Saliendo…" : "Salir del grupo"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <AlertDialog open={withdrawDialogOpen} onOpenChange={setWithdrawDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>¿Retirar tu parte del pozo?</AlertDialogTitle>
            <AlertDialogDescription>
              Se acreditarán {fmt(withdrawalAmount)} en ARS a tu cuenta personal, según tu participación de{" "}
              {(ownParticipation * 100).toLocaleString("es-AR", {
                maximumFractionDigits: 2,
              })}% de participación vigente. El cálculo final se valida al confirmar; no se venden activos y tu porcentaje sobre la cartera restante se ajusta.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {withdrawError && <p role="alert" className="text-sm text-loss">{withdrawError}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={withdrawing}>Cancelar</AlertDialogCancel>
            <AlertDialogAction
              disabled={withdrawing}
              onClick={(event) => {
                event.preventDefault();
                void onWithdrawGroupShare();
              }}
              className="bg-destructive text-destructive-foreground shadow-sm hover:bg-destructive/90"
            >
              {withdrawing ? "Retirando…" : "Confirmar retiro"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5">
      <p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-2 break-words font-display text-xl font-semibold sm:text-2xl">{value}</p>
    </div>
  );
}
