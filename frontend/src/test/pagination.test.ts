import { describe, expect, it } from "vitest";

import { getPaginationItems } from "@/lib/pagination";

describe("asset pagination", () => {
  it("shows the first five pages, a next-group button, and the last page", () => {
    expect(getPaginationItems(1, 319)).toEqual([
      { type: "page", page: 1 },
      { type: "page", page: 2 },
      { type: "page", page: 3 },
      { type: "page", page: 4 },
      { type: "page", page: 5 },
      { type: "ellipsis", direction: "next", targetPage: 6 },
      { type: "page", page: 319 },
    ]);
  });

  it("moves through five-page groups and keeps the final page reachable", () => {
    expect(getPaginationItems(8, 319)).toEqual([
      { type: "ellipsis", direction: "previous", targetPage: 1 },
      { type: "page", page: 6 },
      { type: "page", page: 7 },
      { type: "page", page: 8 },
      { type: "page", page: 9 },
      { type: "page", page: 10 },
      { type: "ellipsis", direction: "next", targetPage: 11 },
      { type: "page", page: 319 },
    ]);
  });

  it("does not duplicate the last page when it is in the current group", () => {
    expect(getPaginationItems(8, 8)).toEqual([
      { type: "ellipsis", direction: "previous", targetPage: 1 },
      { type: "page", page: 6 },
      { type: "page", page: 7 },
      { type: "page", page: 8 },
    ]);
  });
});
