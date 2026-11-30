import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { AssetTable } from "@/components/AssetTable";
import { RequireAuth } from "@/components/RequireAuth";
import { getAssets, type Asset } from "@/lib/api";
import { sortAssets, type AssetSortOrder } from "@/lib/asset-sorting";
import { CATEGORIES } from "@/lib/categories";
import { useAuth } from "@/lib/auth";
import { useFavorites } from "@/lib/use-favorites";

export const Route = createFileRoute("/operar")({
  validateSearch: (search: Record<string, unknown>) => ({
    groupId: typeof search.groupId === "string" ? search.groupId : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Invertix — Invertir" },
      { name: "description", content: "Explorá activos, categorías e inversiones disponibles en Invertix." },
      { property: "og:title", content: "Invertix — Invertir" },
      { property: "og:description", content: "Explorá activos, categorías e inversiones disponibles en Invertix." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: () => (
    <RequireAuth>
      <Investments />
    </RequireAuth>
  ),
});

function Investments() {
  const { groupId } = Route.useSearch();
  const { user } = useAuth();
  const [assets, setAssets] = useState<Asset[]>([]);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<AssetSortOrder>("symbol-asc");
  const [assetsLoading, setAssetsLoading] = useState(true);
  const [assetsError, setAssetsError] = useState("");
  const {
    favorites,
    pendingFavorites,
    loading: favoritesLoading,
    error: favoriteActionError,
    loadError: favoritesLoadError,
    toggleFavorite,
  } = useFavorites(user?.id, assets);
  const favoritesError = favoritesLoadError || favoriteActionError;

  useEffect(() => {
    let active = true;
    getAssets()
      .then((result) => {
        if (active) setAssets(result);
      })
      .catch((reason: unknown) => {
        if (active) setAssetsError(reason instanceof Error ? reason.message : "No se pudieron cargar los activos.");
      })
      .finally(() => {
        if (active) setAssetsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const query = search.trim().toLowerCase();
  const results = sortAssets(assets.filter(
    (asset) => asset.symbol.toLowerCase().includes(query)
      || asset.name.toLowerCase().includes(query),
  ), sort);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-8 px-4 py-6 sm:px-6 sm:py-8">
        <section>
          {groupId && (
            <Link
              to="/grupos"
              search={{ groupId }}
              className="mb-4 inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-muted-foreground hover:bg-muted"
            >
              Volver al grupo
            </Link>
          )}
          <h1 className="font-display text-2xl font-semibold">¿En qué querés invertir?</h1>
          <p className="mt-1 text-sm text-muted-foreground">Explorá las categorías o buscá un activo por nombre o símbolo.</p>
          <div className="relative mt-4 max-w-md">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar por nombre o símbolo"
              className="w-full rounded-md border border-input bg-card py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {CATEGORIES.map((category) => {
              const Icon = category.icon;
              return (
                <Link
                  key={category.slug}
                  to="/operar/$categoria"
                  params={{ categoria: category.slug }}
                  search={{ groupId }}
                  className="rounded-xl border border-border bg-card p-5 text-left transition-colors hover:bg-muted"
                >
                  <Icon className="h-6 w-6 text-muted-foreground" />
                  <p className="mt-3 font-display font-semibold">{category.label}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{category.desc}</p>
                </Link>
              );
            })}
          </div>
        </section>

        {assetsError && <p role="alert" className="text-sm text-loss">{assetsError}</p>}
        {assetsLoading && <p role="status" className="text-sm text-muted-foreground">Cargando activos…</p>}
        {favoritesError && <p role="alert" className="text-sm text-loss">{favoritesError}</p>}
        {query && !assetsLoading && !assetsError && (
          <section className="overflow-x-auto rounded-xl border border-border bg-card">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border p-4">
              <h2 className="font-display text-lg font-semibold">Resultados de búsqueda</h2>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">Ordenar<select value={sort} onChange={(e) => setSort(e.target.value as AssetSortOrder)} className="rounded border border-input bg-background px-2 py-1 text-sm text-foreground"><option value="symbol-asc">Símbolo (A-Z)</option><option value="symbol-desc">Símbolo (Z-A)</option><option value="price-asc">Precio (menor a mayor)</option><option value="price-desc">Precio (mayor a menor)</option><option value="change-asc">Variación (menor a mayor)</option><option value="change-desc">Variación (mayor a menor)</option></select></label>
            </div>
            <AssetTable
              assets={results}
              favorites={favorites}
              onToggleFavorite={toggleFavorite}
              emptyMessage="No hay activos que coincidan con la búsqueda."
              pendingFavorites={pendingFavorites}
              favoriteActionsDisabled={favoritesLoading || Boolean(favoritesLoadError)}
              selectionGroupId={groupId}
            />
          </section>
        )}
      </main>
    </div>
  );
}
