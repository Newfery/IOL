import { describe, expect, it } from "vitest";

import type { Asset } from "@/lib/api";
import { sortAssets, type AssetSortOrder } from "@/lib/asset-sorting";

const assets: Asset[] = [
  { id: 1, symbol: "BYMA", name: "BYMA", price: 20, change: 5, type: "Acción", currency: "ARS" },
  { id: 2, symbol: "ALUA", name: "Aluar", price: 30, change: -2, type: "Acción", currency: "ARS" },
  { id: 3, symbol: "GGAL", name: "Grupo Galicia", price: 10, change: 1, type: "Acción", currency: "ARS" },
];

const sortCases: Array<[AssetSortOrder, string[]]> = [
  ["symbol-asc", ["ALUA", "BYMA", "GGAL"]],
  ["symbol-desc", ["GGAL", "BYMA", "ALUA"]],
  ["price-asc", ["GGAL", "BYMA", "ALUA"]],
  ["price-desc", ["ALUA", "BYMA", "GGAL"]],
  ["change-asc", ["ALUA", "GGAL", "BYMA"]],
  ["change-desc", ["BYMA", "GGAL", "ALUA"]],
];

describe("asset sorting", () => {
  it.each(sortCases)("sorts by %s", (order, expectedSymbols) => {
    expect(sortAssets(assets, order).map((asset) => asset.symbol)).toEqual(expectedSymbols);
  });

  it("does not mutate the source array", () => {
    sortAssets(assets, "price-asc");

    expect(assets.map((asset) => asset.symbol)).toEqual(["BYMA", "ALUA", "GGAL"]);
  });
});
