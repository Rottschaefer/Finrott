import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ExpensesPage } from "../Pages/ExpensesPage/ExpensesPage";
import { TransactionsPerCategoryPage } from "../Pages/TransactionsPerCategoryPage/TransactionsPerCategoryPage";
import * as txRequests from "../Requests/transactionsRequests";
import { setCachedExpenses } from "../utils/expenseCache";

vi.mock("../Requests/transactionsRequests", () => ({
  getAmountsPerCategory: vi.fn(),
  getFixedTransactionsAmount: vi.fn(),
  getTransactionsPerCategory: vi.fn(),
  getFixedTransactions: vi.fn(),
  deleteTransaction: vi.fn(),
  deleteFixedTransaction: vi.fn(),
  addTransaction: vi.fn(),
  addFixedTransaction: vi.fn(),
  updateTransaction: vi.fn(),
  updateFixedTransaction: vi.fn(),
  getPendingTransactionsSummary: vi.fn(() => Promise.resolve(null)),
  getTransactionItems: vi.fn(() => Promise.resolve([])),
  addTransactionItem: vi.fn(),
  deleteTransactionItem: vi.fn(),
}));

describe("ExpensesPage & TransactionsPerCategoryPage Flows", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    Object.defineProperty(window, "innerWidth", {
      writable: true,
      configurable: true,
      value: 1280,
    });
  });

  describe("ExpensesPage", () => {
    it("redirects to /login when unauthenticated", async () => {
      txRequests.getAmountsPerCategory.mockResolvedValue([]);
      txRequests.getFixedTransactionsAmount.mockResolvedValue(0);

      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <Routes>
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/login" element={<div>Login Redirect</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Redirect")).toBeInTheDocument();
    });

    it("loads monthly totals, switches months, opens desktop split view, and deletes items", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      txRequests.getAmountsPerCategory.mockResolvedValue([
        { category_id: "cat-food", category: "Alimentação", total_amount: 500 },
      ]);
      txRequests.getFixedTransactionsAmount.mockResolvedValue(1000);
      txRequests.getTransactionsPerCategory.mockResolvedValue([
        { id: 1, description: "Supermercado", amount: 500, category: "Alimentação", date: "2026-12-10" },
      ]);
      txRequests.getFixedTransactions.mockResolvedValue([
        { id: 2, description: "Aluguel Apartamento", amount: 1000, category: "Moradia", date: "2026-12-05" },
      ]);
      txRequests.deleteTransaction.mockResolvedValue({});
      txRequests.deleteFixedTransaction.mockResolvedValue({});
      vi.spyOn(window, "confirm").mockReturnValue(true);

      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <ExpensesPage />
        </MemoryRouter>
      );

      // Total = 1000 + 500 = 1.500,00
      expect(await screen.findByText(/1\.500,00/)).toBeInTheDocument();
      expect(screen.getByText("2 ativas")).toBeInTheDocument();

      // Switch to previous month & jump back to "Hoje"
      fireEvent.click(screen.getByTitle("Mês anterior"));
      expect(await screen.findByText("Hoje")).toBeInTheDocument();
      fireEvent.click(screen.getByText("Hoje"));

      // Desktop split view: click variable category card (appears after DonutChart legend)
      const foodMatches = screen.getAllByText("Alimentação");
      fireEvent.click(foodMatches[foodMatches.length - 1]);
      expect(await screen.findByText("Supermercado")).toBeInTheDocument();

      // Open edit modal from split view
      fireEvent.click(screen.getByTitle("Editar transação"));
      expect(await screen.findByText("Editar Transação")).toBeInTheDocument();

      // Delete variable transaction from split view
      fireEvent.click(screen.getByTitle("Excluir transação"));
      await waitFor(() => {
        expect(txRequests.deleteTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "valid-jwt" } },
          1
        );
      });

      // Desktop split view: click Custos Fixos card (66.7% of R$ 1.500,00) and delete fixed transaction via scope modal
      fireEvent.click(screen.getByText(/66\.7% do total do mês/));
      expect(await screen.findByText("Aluguel Apartamento")).toBeInTheDocument();
      fireEvent.click(screen.getByTitle("Excluir transação"));
      expect(await screen.findByText("Excluir Custo Fixo")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: /confirmar exclusão/i }));
      const now = new Date();
      await waitFor(() => {
        expect(txRequests.deleteFixedTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "valid-jwt" } },
          2,
          {
            scope: "from_this_month",
            month: now.getMonth() + 1,
            year: now.getFullYear(),
          }
        );
      });
    });

    it("navigates to category detail route on mobile viewport and supports cache hydration", async () => {
      Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 375 });
      localStorage.setItem("token", JSON.stringify("valid-jwt"));

      const now = new Date();
      setCachedExpenses("valid-jwt", now.getMonth() + 1, now.getFullYear(), {
        amountsPerCategory: [{ category_id: "cat-food", category: "Alimentação", total_amount: 200 }],
        fixedTransactionsAmount: 0,
        totalMonthAmount: "R$ 200,00",
        numericTotal: 200,
      });

      txRequests.getAmountsPerCategory.mockResolvedValue([
        { category_id: "cat-food", category: "Alimentação", total_amount: 200 },
      ]);
      txRequests.getFixedTransactionsAmount.mockResolvedValue(0);

      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <Routes>
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/expenses/:category" element={<div>Mobile Category Page</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect((await screen.findAllByText(/200,00/)).length).toBeGreaterThan(0);
      const foodMatches = screen.getAllByText("Alimentação");
      fireEvent.click(foodMatches[foodMatches.length - 1]);
      expect(await screen.findByText("Mobile Category Page")).toBeInTheDocument();
    });
  });

  describe("TransactionsPerCategoryPage", () => {
    it("loads variable category transactions, handles delete, and navigates back", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      txRequests.getTransactionsPerCategory.mockResolvedValue([
        { id: 10, description: "Padaria", amount: 30, category: "Alimentação", date: "2026-12-08" },
      ]);
      txRequests.deleteTransaction.mockResolvedValue({});
      vi.spyOn(window, "confirm").mockReturnValue(true);

      render(
        <MemoryRouter initialEntries={["/expenses/cat-food?month=12&year=2026"]}>
          <Routes>
            <Route path="/expenses/:category" element={<TransactionsPerCategoryPage />} />
            <Route path="/expenses" element={<div>Back to Expenses</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Padaria")).toBeInTheDocument();
      expect(screen.getByText("Dezembro de 2026")).toBeInTheDocument();
      expect(screen.getByText("1 transação registrada")).toBeInTheDocument();

      fireEvent.click(screen.getByTitle("Excluir transação"));
      await waitFor(() => {
        expect(txRequests.deleteTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "valid-jwt" } },
          10
        );
      });

      fireEvent.click(screen.getByText("Despesas"));
      expect(await screen.findByText("Back to Expenses")).toBeInTheDocument();
    });

    it("loads Custos Fixos page, passes month/year, and opens scoped delete modal", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      txRequests.getFixedTransactions
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce([
          {
            id: 21,
            description: "Academia",
            amount: 120,
            category: "Saúde",
            date: "2026-12-05",
            is_a_fixed_transaction: true,
          },
        ]);
      txRequests.deleteFixedTransaction.mockResolvedValueOnce({});

      const { unmount } = render(
        <MemoryRouter initialEntries={["/expenses/custos-fixos?month=12&year=2026"]}>
          <TransactionsPerCategoryPage />
        </MemoryRouter>
      );

      expect(await screen.findByRole("heading", { name: "Custos Fixos" })).toBeInTheDocument();
      expect(screen.getByText("Nenhuma transação nesta categoria")).toBeInTheDocument();
      expect(txRequests.getFixedTransactions).toHaveBeenCalledWith(
        { headers: { Authorization: "valid-jwt" } },
        12,
        2026
      );

      fireEvent.click(screen.getByText("Adicionar Gasto"));
      expect(await screen.findByText("Nova Transação")).toBeInTheDocument();
      unmount();

      render(
        <MemoryRouter initialEntries={["/expenses/custos-fixos?month=12&year=2026"]}>
          <TransactionsPerCategoryPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Academia")).toBeInTheDocument();
      fireEvent.click(screen.getByTitle("Excluir transação"));
      expect(await screen.findByText("Excluir Custo Fixo")).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText(/escopo da exclusão/i), {
        target: { value: "this_month" },
      });
      fireEvent.click(screen.getByRole("button", { name: /confirmar exclusão/i }));

      await waitFor(() => {
        expect(txRequests.deleteFixedTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "valid-jwt" } },
          21,
          { scope: "this_month", month: 12, year: 2026 }
        );
      });
    });
  });
});
