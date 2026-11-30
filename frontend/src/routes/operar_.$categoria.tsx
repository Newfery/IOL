import { createFileRoute, Link, notFound } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { AssetTable } from "@/components/AssetTable";
import { RequireAuth } from "@/components/RequireAuth";
import { Button } from "@/components/ui/button";
import { getAssets, type Asset } from "@/lib/api";
import { sortAssets, type AssetSortOrder } from "@/lib/asset-sorting";
import { findCategory } from "@/lib/categories";
import { useAuth } from "@/lib/auth";
import { getPaginationItems } from "@/lib/pagination";
import { useFavorites } from "@/lib/use-favorites";

const PAGE_SIZE = 20;

export const Route = createFileRoute("/operar_/$categoria")({
  validateSearch: (search: Record<string, unknown>) => ({
    groupId: typeof search.groupId === "string" ? search.groupId : undefined,
  }),
  head: ({ params }) => {
    const category = findCategory(params.categoria);
    const title = `Invertix — ${category?.label ?? "Categoría no disponible"}`;
    const description = category?.desc ?? "La categoría que buscás no está disponible.";
    return {
      meta: [
        { title },
        { name: "description", content: description },
        { property: "og:title", content: title },
        { property: "og:description", content: description },
        { property: "og:type", content: "website" },
        { name: "twitter:card", content: "summary" },
      ],
    };
  },
  loader: ({ params }) => {
    if (!findCategory(params.categoria)) throw notFound();
  },
  component: () => (
    <RequireAuth>
      <CategoryPage />
    </RequireAuth>
  ),
});

function CategoryPage() {
  const { categoria } = Route.useParams();
  const { groupId } = Route.useSearch();
  const category = findCategory(categoria);
  const { user } = useAuth();
  const [assets, setAssets] = useState<Asset[]>([]);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<AssetSortOrder>("symbol-asc");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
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
        if (active) setError(reason instanceof Error ? reason.message : "No se pudieron cargar los activos.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setPage(1);
  }, [categoria]);

  const categoryAssets = category?.type === "Favoritos"
    ? assets.filter((asset) => favorites.includes(asset.symbol))
    : assets.filter((asset) => category?.matches(asset) ?? false);
  const query = search.trim().toLowerCase();
  const shown = sortAssets(categoryAssets.filter(
    (asset) => !query
      || asset.symbol.toLowerCase().includes(query)
      || asset.name.toLowerCase().includes(query),
  ), sort);
  const pageCount = Math.ceil(shown.length / PAGE_SIZE);
  const currentPage = Math.min(page, Math.max(1, pageCount));
  const pageAssets = shown.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);
  const paginationItems = getPaginationItems(currentPage, pageCount);
  const emptyMessage = category?.type === "Favoritos" && !query
    ? "Todavía no tenés favoritos. Marcá activos con la estrella."
    : query
      ? "No hay activos que coincidan con la búsqueda."
      : "Todavía no hay activos en esta categoría.";
  const showTable = !loading
    && !error
    && !(category?.type === "Favoritos" && (favoritesLoading || favoritesLoadError));

  return (
    <div className="min-h-screen bg-background text-foreground">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <Link
          to="/operar"
          search={{ groupId }}
          className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-muted-foreground hover:bg-muted"
        >
          <ArrowLeft className="h-4 w-4" />
          Volver a Invertir
        </Link>
        {groupId && (
          <Link
            to="/grupos"
            search={{ groupId }}
            className="ml-2 inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-muted-foreground hover:bg-muted"
          >
            Volver al grupo
          </Link>
        )}

        <section>
          <h1 className="font-display text-2xl font-semibold">{category?.label}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{category?.desc}</p>
          <div className="relative mt-4 max-w-md">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              placeholder="Buscar por nombre o símbolo"
              className="w-full rounded-md border border-input bg-card py-2 pl-9 pr-3 text-sm"
            />
          </div>
        </section>

        {error && <p role="alert" className="text-sm text-loss">{error}</p>}
        {favoritesError && <p role="alert" className="text-sm text-loss">{favoritesError}</p>}
        {loading && <p role="status" className="text-sm text-muted-foreground">Cargando activos…</p>}
        {category?.type === "Favoritos" && favoritesLoading && (
          <p role="status" className="text-sm text-muted-foreground">Cargando favoritos…</p>
        )}
        {showTable && (
          <section className="overflow-x-auto rounded-lg border border-border bg-card">
            <div className="flex justify-end border-b border-border p-3"><label className="flex items-center gap-2 text-xs text-muted-foreground">Ordenar<select value={sort} onChange={(event) => { setSort(event.target.value as AssetSortOrder); setPage(1); }} className="rounded border border-input bg-background px-2 py-1 text-sm text-foreground"><option value="symbol-asc">Símbolo (A-Z)</option><option value="symbol-desc">Símbolo (Z-A)</option><option value="price-asc">Precio (menor a mayor)</option><option value="price-desc">Precio (mayor a menor)</option><option value="change-asc">Variación (menor a mayor)</option><option value="change-desc">Variación (mayor a menor)</option></select></label></div>
            <AssetTable
              assets={pageAssets}
              favorites={favorites}
              onToggleFavorite={toggleFavorite}
              emptyMessage={emptyMessage}
              pendingFavorites={pendingFavorites}
              favoriteActionsDisabled={favoritesLoading || Boolean(favoritesLoadError)}
              selectionGroupId={groupId}
            />
          </section>
        )}
        {showTable && pageCount > 1 && (
          <nav aria-label="Paginación de activos" className="flex flex-wrap items-center justify-between gap-4">
            <p aria-live="polite" className="text-sm text-muted-foreground">
              Mostrando {(currentPage - 1) * PAGE_SIZE + 1}–{Math.min(currentPage * PAGE_SIZE, shown.length)} de {shown.length} activos
            </p>
            <div
              role="group"
              aria-label="Páginas de activos"
              tabIndex={0}
              className="flex w-full min-w-0 items-center gap-1 overflow-x-auto whitespace-nowrap pb-1 sm:hidden"
            >
              {Array.from({ length: pageCount }, (_, index) => {
                const pageNumber = index + 1;
                return (
                  <Button
                    key={pageNumber}
                    type="button"
                    variant={pageNumber === currentPage ? "default" : "outline"}
                    size="sm"
                    aria-label={`Página ${pageNumber}`}
                    aria-current={pageNumber === currentPage ? "page" : undefined}
                    onClick={() => setPage(pageNumber)}
                    className="shrink-0"
                  >
                    {pageNumber}
                  </Button>
                );
              })}
            </div>
            <div className="hidden flex-wrap items-center justify-center gap-1 sm:flex">
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label="Página anterior"
                disabled={currentPage === 1}
                onClick={() => setPage(currentPage - 1)}
              >
                <ChevronLeft aria-hidden="true" />
                Anterior
              </Button>
              {paginationItems.map((item) =>
                item.type === "page" ? (
                  <Button
                    key={`page-${item.page}`}
                    type="button"
                    variant={item.page === currentPage ? "default" : "outline"}
                    size="sm"
                    aria-label={`Página ${item.page}`}
                    aria-current={item.page === currentPage ? "page" : undefined}
                    onClick={() => setPage(item.page)}
                  >
                    {item.page}
                  </Button>
                ) : (
                  <Button
                    key={`ellipsis-${item.direction}`}
                    type="button"
                    variant="outline"
                    size="sm"
                    aria-label={
                      item.direction === "next"
                        ? "Mostrar páginas siguientes"
                        : "Mostrar páginas anteriores"
                    }
                    onClick={() => setPage(item.targetPage)}
                  >
                    ...
                  </Button>
                ),
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label="Página siguiente"
                disabled={currentPage === pageCount}
                onClick={() => setPage(currentPage + 1)}
              >
                Siguiente
                <ChevronRight aria-hidden="true" />
              </Button>
            </div>
          </nav>
        )}
      </main>
    </div>
  );
}
