import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getBalance, getPortfolio, placeOrder, type Asset } from "@/lib/api";
import { OrderDialog } from "@/components/OrderDialog";

vi.mock("@/lib/api", () => ({
  getBalance: vi.fn(),
  getPortfolio: vi.fn(),
  placeOrder: vi.fn(),
}));

const asset: Asset = {
  id: 1,
  symbol: "TEST",
  name: "Activo de prueba",
  price: 1000,
  change: 0,
  type: "Acción",
  currency: "ARS",
};

describe("OrderDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getBalance).mockResolvedValue({ ars: 10000, usd: 0 });
    vi.mocked(getPortfolio).mockResolvedValue([]);
  });

  it("shows amount, commission and total, then displays the server execution price", async () => {
    vi.mocked(placeOrder).mockResolvedValue({
      ok: true,
      id: "42",
      side: "buy",
      qty: 1,
      price: 1001.23,
      amount: 1001.23,
      commission: 5.01,
      total: 1006.24,
      currency: "ARS",
    });

    render(<OrderDialog asset={asset} onClose={vi.fn()} />);

    expect(await screen.findByText("Importe")).toBeTruthy();
    expect(screen.getByText("Importe").parentElement?.textContent).toContain("1.000,00");
    expect(screen.getByText("Comisión (0,5%)").parentElement?.textContent).toContain("5,00");
    expect(screen.getByText("Débito total estimado").parentElement?.textContent).toContain("1.005,00");

    fireEvent.click(screen.getByRole("button", { name: "Confirmar orden" }));

    await waitFor(() => expect(placeOrder).toHaveBeenCalledWith({
      symbol: "TEST",
      side: "buy",
      qty: 1,
      price: 1000,
    }));
    expect(await screen.findByRole("status")).toHaveTextContent("1.001,23");
    expect(screen.getByRole("status")).toHaveTextContent("1.006,24");
  });

  it("shows estimated net proceeds for a sale", async () => {
    vi.mocked(getPortfolio).mockResolvedValue([
      { symbol: "TEST", qty: 1, avgPrice: 800, currency: "ARS" },
    ]);

    render(<OrderDialog asset={asset} onClose={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Vender" }));

    expect(screen.getByText("Acreditación neta estimada").parentElement?.textContent).toContain("995,00");
  });
});
