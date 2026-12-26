import React from "react";
import axios from "axios";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AccountsPage } from "../Pages/SummaryPage/AccountsPage";
import { ExpensesPage } from "../Pages/ExpensesPage/ExpensesPage";
import { TransactionsPerCategoryPage } from "../Pages/TransactionsPerCategoryPage/TransactionsPerCategoryPage";
import { DonutChart } from "../Components/Charts/DonutChart";
import { CategoryExpensesCard } from "../Components/Cards/CategoryExpensesCard/CategoryExpensesCard";
import { CategoryTransactionsCard } from "../Components/Cards/CategoryTransactionsCard/CategoryTransactionsCard";
import {
  MASKED_CURRENCY,
  PRIVACY_STORAGE_KEY,
  formatCurrencyOrMask,
  setHideValues,
} from "../utils/privacyMode";

vi.mock("axios");

describe("Global privacy mode", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("formats or masks values based on hideValues flag", () => {
    expect(formatCurrencyOrMask("R$ 100,00", false)).toBe("R$ 100,00");
    expect(formatCurrencyOrMask("R$ 100,00", true)).toBe(MASKED_CURRENCY);
  });

  it("toggles privacy mode in AccountsPage, persists to localStorage, and keeps Vence dia DD and dash", async () => {
    localStorage.setItem("token", JSON.stringify("valid-jwt"));
    axios.get.mockResolvedValueOnce({
      data: [
        {
          id: 1,
          card_key: "account-1",
          account_type: "bank",
          bank_name: "Nubank",
          balance: 2450.5,
          primary_color: "820AD1",
          credit_card: {
            balance: 1280.9,
            credit_limit: 8000,
            due_date: "2026-12-08",
          },
        },
        {
          id: null,
          card_key: "credit-item-xp",
          account_type: "credit_only",
          bank_name: "XP Cartão",
          balance: null,
          primary_color: "1E1E1E",
          credit_card: {
            balance: 450,
            credit_limit: 5000,
            due_date: "2027-01-12",
          },
        },
      ],
    });

    render(
      <MemoryRouter initialEntries={["/accounts"]}>
        <AccountsPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Nubank")).toBeInTheDocument();
    expect(screen.getByText("Vence dia 08 • Limite R$ 8.000")).toBeInTheDocument();

    const hideBtn = screen.getByRole("button", { name: "Ocultar valores" });
    expect(hideBtn).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(hideBtn);

    expect(localStorage.getItem(PRIVACY_STORAGE_KEY)).toBe("true");
    const showBtn = screen.getByRole("button", { name: "Mostrar valores" });
    expect(showBtn).toHaveAttribute("aria-pressed", "true");

    // Saldo Total, Faturas Abertas, Saldo Nubank, Fatura Atual Nubank, Fatura Atual XP = 5 masked main values
    expect(screen.getAllByText(MASKED_CURRENCY).length).toBeGreaterThanOrEqual(5);
    expect(screen.getByText(`Vence dia 08 • Limite ${MASKED_CURRENCY}`)).toBeInTheDocument();
    expect(screen.getByText(`Vence dia 12 • Limite ${MASKED_CURRENCY}`)).toBeInTheDocument();
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.queryByText(/2\.450,50/)).not.toBeInTheDocument();
    expect(screen.queryByText(/1\.280,90/)).not.toBeInTheDocument();

    // Unmask again
    fireEvent.click(showBtn);
    expect(localStorage.getItem(PRIVACY_STORAGE_KEY)).toBe("false");
    expect(screen.getByText("Vence dia 08 • Limite R$ 8.000")).toBeInTheDocument();
    expect(screen.getAllByText(/2\.450,50/).length).toBeGreaterThanOrEqual(2);
  });

  it("masks ExpensesPage, DonutChart, CategoryExpensesCard, CategoryTransactionsCard, and keeps percentages", async () => {
    localStorage.setItem("token", JSON.stringify("valid-jwt"));
    localStorage.setItem(PRIVACY_STORAGE_KEY, "true");

    axios.get.mockImplementation((url) => {
      if (url.includes("/categories/fixed_transactions")) {
        return Promise.resolve({ data: { total_amount: 1000 } });
      }
      if (url.includes("/categories/transactions/cat-food")) {
        return Promise.resolve({
          data: {
            transactionsPerCategory: [
              { id: 1, description: "Mercado", amount: 500, category: "Supermercado", date: "2026-12-10" },
            ],
          },
        });
      }
      if (url.includes("/categories/transactions")) {
        return Promise.resolve({
          data: {
            amountsPerCategory: [
              { category_id: "cat-food", category: "Supermercado", total_amount: 500 },
            ],
          },
        });
      }
      return Promise.resolve({ data: [] });
    });

    render(
      <MemoryRouter initialEntries={["/expenses"]}>
        <Routes>
          <Route path="/expenses" element={<ExpensesPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText(/Total gasto em/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mostrar valores" })).toBeInTheDocument();
    expect(screen.getAllByText(MASKED_CURRENCY).length).toBeGreaterThanOrEqual(4);
    expect(screen.queryByText(/1\.500,00/)).not.toBeInTheDocument();
    expect(screen.queryByText(/1\.000,00/)).not.toBeInTheDocument();
    expect(screen.queryByText(/500,00/)).not.toBeInTheDocument();
    // Percentages and category counts remain visible
    expect(screen.getByText("2 ativas")).toBeInTheDocument();
    expect(screen.getByText("2 categorias")).toBeInTheDocument();
    expect(screen.getAllByText(/66\.7%/).length).toBeGreaterThanOrEqual(1);
  });

  it("masks TransactionsPerCategoryPage, DonutChart hover value, CategoryExpensesCard, and reacts to storage events", async () => {
    localStorage.setItem("token", JSON.stringify("valid-jwt"));
    axios.get.mockResolvedValueOnce({
      data: {
        transactionsPerCategory: [
          { id: 7, description: "Padaria", amount: 42.5, category: "Alimentos e bebidas", date: "2026-12-12" },
        ],
      },
    });

    render(
      <MemoryRouter initialEntries={["/expenses/11000000?month=12&year=2026"]}>
        <TransactionsPerCategoryPage />
        <DonutChart
          data={[{ category: "Supermercado", total_amount: 100 }]}
          totalAmount={100}
        />
        <CategoryExpensesCard
          amount={{ category: "Supermercado", total_amount: 100 }}
          totalMonth={200}
        />
        <CategoryTransactionsCard
          transaction={{ id: 8, description: "Café", amount: 15, category: "Supermercado", date: "2026-12-12" }}
        />
      </MemoryRouter>
    );

    expect(await screen.findByText("Padaria")).toBeInTheDocument();
    expect(screen.getAllByText(/42,50/).length).toBeGreaterThanOrEqual(2);

    // Simulate another tab toggling privacy mode via storage event
    act(() => {
      localStorage.setItem(PRIVACY_STORAGE_KEY, "true");
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: PRIVACY_STORAGE_KEY,
          newValue: "true",
        })
      );
    });

    expect(screen.getAllByText(MASKED_CURRENCY).length).toBeGreaterThanOrEqual(4);
    expect(screen.queryByText(/42,50/)).not.toBeInTheDocument();
    expect(screen.queryByText(/15,00/)).not.toBeInTheDocument();
    expect(screen.getByText("50.0%")).toBeInTheDocument();

    // Toggle back using helper
    act(() => {
      setHideValues(false);
    });
    expect(screen.getAllByText(/42,50/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/15,00/)).toBeInTheDocument();
  });
});
