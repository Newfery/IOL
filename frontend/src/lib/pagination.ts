export type PaginationItem =
  | { type: "page"; page: number }
  | { type: "ellipsis"; direction: "previous" | "next"; targetPage: number };

export function getPaginationItems(currentPage: number, pageCount: number): PaginationItem[] {
  if (pageCount < 1) return [];

  const groupStart = Math.floor((currentPage - 1) / 5) * 5 + 1;
  const groupEnd = Math.min(groupStart + 4, pageCount);
  const items: PaginationItem[] = [];

  if (groupStart > 1) {
    items.push({
      type: "ellipsis",
      direction: "previous",
      targetPage: Math.max(1, groupStart - 5),
    });
  }

  for (let page = groupStart; page <= groupEnd; page += 1) {
    items.push({ type: "page", page });
  }

  if (groupEnd < pageCount - 1) {
    items.push({ type: "ellipsis", direction: "next", targetPage: groupEnd + 1 });
  }

  if (groupEnd < pageCount) {
    items.push({ type: "page", page: pageCount });
  }

  return items;
}
