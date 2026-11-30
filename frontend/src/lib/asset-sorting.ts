import type { Asset } from "@/lib/api";

export type AssetSortOrder =
  | "symbol-asc"
  | "symbol-desc"
  | "price-asc"
  | "price-desc"
  | "change-asc"
  | "change-desc";

export function sortAssets(assets: Asset[], order: AssetSortOrder): Asset[] {
  const direction = order.endsWith("desc") ? -1 : 1;
  const field = order.startsWith("symbol") ? "symbol" : order.startsWith("price") ? "price" : "change";

  return [...assets].sort((a, b) => {
    const comparison = field === "symbol"
      ? a.symbol.localeCompare(b.symbol, "es")
      : a[field] - b[field];
    return comparison * direction;
  });
}
