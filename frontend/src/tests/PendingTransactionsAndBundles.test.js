import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ExpensesPage } from "../Pages/ExpensesPage/ExpensesPage";
import { PendingTransactionsPage } from "../Pages/PendingTransactionsPage/PendingTransactionsPage";
import { CategoryTransactionsCard } from "../Components/Cards/CategoryTransactionsCard/CategoryTransactionsCard";
import { TransactionInfoPopUp } from "../Components/PopUps/TransactionInfoPopUp/TransactionInfoPopUp";
import * as txRequests from "../Requests/transactionsRequests";

vi.mock("../Requests/transactionsRequests", () => ({
  getAmountsPerCategory: vi.fn(),
  getFixedTransactionsAmount: vi.fn(),
  getTransactionsPerCategory: vi.fn(),
  getFixedTransactions: vi.fn(),
  getTransactions: vi.fn(),
  deleteTransaction: vi.fn(),
  deleteFixedTransaction: vi.fn(),
  addTransaction: vi.fn(),
  addFixedTransaction: vi.fn(),
  updateTransaction: vi.fn(),
  updateFixedTransaction: vi.fn(),
  getPendingTransactionsSummary: vi.fn(),
  getPendingTransactions: vi.fn(),
  syncPendingTransactions: vi.fn(),
  approvePendingTransaction: vi.fn(),
  ignorePendingTransactions: vi.fn(),
  bundlePendingTransactions: vi.fn(),
  attachPendingTransactions: vi.fn(),
  getTransactionItems: vi.fn(),
  addTransactionItem: vi.fn(),
  deleteTransactionItem: vi.fn(),
}));

const SAMPLE_PENDING = [
  {
    id: 11,
    pluggy_transaction_id: "ptx-11",
    pluggy_item_id: "item-1",
    pluggy_account_id: "acc-1",
    account_type: "CREDIT",
    account_name: "Nubank Crédito",
    description: "Uber Volta",
    description_raw: "UBER *TRIP",
    amount: 25.0,
    date: "2026-12-12T22:00:00",
    pluggy_status: "PENDING",
    review_status: "pending",
  },
  {
    id: 12,
    pluggy_transaction_id: "ptx-12",
    pluggy_item_id: "item-1",
    pluggy_account_id: "acc-1",
    account_type: "BANK",
    account_name: "Nubank Conta",
    description: "PIX Bar",
    description_raw: "PIX ENVIADO",
    amount: 40.0,
    date: "2026-12-12T23:00:00",
    pluggy_status: "POSTED",
    review_status: "pending",
  },
];

describe("Pending Transactions Inbox & Unified Bundles", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("token", JSON.stringify("valid-token"));
    vi.clearAllMocks();
    txRequests.getAmountsPerCategory.mockResolvedValue([]);
    txRequests.getFixedTransactionsAmount.mockResolvedValue(0);
    txRequests.getPendingTransactionsSummary.mockResolvedValue(null);
    txRequests.getPendingTransactions.mockResolvedValue(SAMPLE_PENDING);
    txRequests.getTransactions.mockResolvedValue([
      {
        id: 201,
        description: "Saída Sábado",
        amount: 100.0,
        category: "Lazer",
        category_id: "lazer",
        date: "2026-12-12",
        items_count: 0,
      },
    ]);
  });

  it("hides Option A banner on ExpensesPage when summary is null or 0", async () => {
    txRequests.getPendingTransactionsSummary.mockResolvedValue({
      pending_count: 0,
      total_amount: 0,
    });
    render(
      <MemoryRouter initialEntries={["/expenses"]}>
        <Routes>
          <Route path="/expenses" element={<ExpensesPage />} />
        </Routes>
      </MemoryRouter>
    );
    await waitFor(() => expect(txRequests.getPendingTransactionsSummary).toHaveBeenCalled());
    expect(screen.queryByTestId("pending-inbox-banner")).not.toBeInTheDocument();
  });

  it("shows Option A banner when pending_count > 0 and navigates to /expenses/pending", async () => {
    txRequests.getPendingTransactionsSummary.mockResolvedValue({
      pending_count: 2,
      total_amount: 65.0,
    });
    render(
      <MemoryRouter initialEntries={["/expenses"]}>
        <Routes>
          <Route path="/expenses" element={<ExpensesPage />} />
          <Route path="/expenses/pending" element={<PendingTransactionsPage />} />
        </Routes>
      </MemoryRouter>
    );

    const banner = await screen.findByTestId("pending-inbox-banner");
    expect(banner).toHaveTextContent("2 transações pendentes");
    fireEvent.click(screen.getByRole("button", { name: /Revisar/i }));
    expect(await screen.findByText("Transações Pendentes")).toBeInTheDocument();
    expect(await screen.findByText("Uber Volta")).toBeInTheDocument();
  });

  it("approves individual pending item with edited amount", async () => {
    txRequests.approvePendingTransaction.mockResolvedValue({ id: 301, amount: 12.5 });
    render(
      <MemoryRouter initialEntries={["/expenses/pending"]}>
        <Routes>
          <Route path="/expenses/pending" element={<PendingTransactionsPage />} />
        </Routes>
      </MemoryRouter>
    );

    const card = await screen.findByTestId("pending-card-11");
    fireEvent.click(card);
    expect(await screen.findByText("Avaliar Transação")).toBeInTheDocument();

    const amountInput = screen.getByLabelText("Valor (R$)");
    fireEvent.change(amountInput, { target: { value: "12,50" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Importar Gasto" }));

    await waitFor(() =>
      expect(txRequests.approvePendingTransaction).toHaveBeenCalledWith(
        expect.anything(),
        11,
        expect.objectContaining({ amount: 12.5, description: "Uber Volta" })
      )
    );
  });

  it("bundles multiple selected Pluggy items with an extra manual item", async () => {
    txRequests.bundlePendingTransactions.mockResolvedValue({ id: 400, amount: 75.0 });
    render(
      <MemoryRouter initialEntries={["/expenses/pending"]}>
        <Routes>
          <Route path="/expenses/pending" element={<PendingTransactionsPage />} />
        </Routes>
      </MemoryRouter>
    );

    await screen.findByTestId("pending-card-11");
    fireEvent.click(screen.getByLabelText("Selecionar Uber Volta"));
    fireEvent.click(screen.getByLabelText("Selecionar PIX Bar"));
    expect(screen.getByTestId("pending-selection-bar")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Agrupar" }));
    expect(await screen.findByText("Agrupar em Pacote")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Ex: Gorjeta em dinheiro"), {
      target: { value: "Gorjeta" },
    });
    fireEvent.change(screen.getByPlaceholderText("0,00"), {
      target: { value: "10,00" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ Item" }));

    fireEvent.change(screen.getByLabelText("Nome do Pacote"), {
      target: { value: "Saída Sexta" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ Criar Pacote" }));

    await waitFor(() =>
      expect(txRequests.bundlePendingTransactions).toHaveBeenCalledWith(
        expect.anything(),
        expect.objectContaining({
          pending_ids: [11, 12],
          description: "Saída Sexta",
          manual_items: [expect.objectContaining({ description: "Gorjeta", amount: 10 })],
        })
      )
    );
  });

  it("attaches pending item to an existing transaction and supports manual sync/ignore", async () => {
    txRequests.attachPendingTransactions.mockResolvedValue({ id: 201, amount: 125.0 });
    txRequests.syncPendingTransactions.mockResolvedValue({
      synced_items: 1,
      synced_transactions: 2,
      pending_count: 2,
      errors: [],
    });
    txRequests.ignorePendingTransactions.mockResolvedValue({ ignored_count: 1 });

    render(
      <MemoryRouter initialEntries={["/expenses/pending"]}>
        <Routes>
          <Route path="/expenses/pending" element={<PendingTransactionsPage />} />
        </Routes>
      </MemoryRouter>
    );

    await screen.findByTestId("pending-card-11");
    fireEvent.click(screen.getByRole("button", { name: /Sincronizar/i }));
    await waitFor(() => expect(txRequests.syncPendingTransactions).toHaveBeenCalled());

    fireEvent.click(screen.getByTestId("pending-card-11"));
    fireEvent.click(screen.getByRole("button", { name: "Anexar a gasto existente" }));
    expect(await screen.findByText("Anexar a Gasto Existente")).toBeInTheDocument();
    await screen.findByLabelText("Gasto Existente");

    fireEvent.click(screen.getByRole("button", { name: "+ Anexar ao Gasto" }));
    await waitFor(() =>
      expect(txRequests.attachPendingTransactions).toHaveBeenCalledWith(
        expect.anything(),
        { pending_ids: [11], target_transaction_id: 201 }
      )
    );
  });

  it("renders bundle badge on CategoryTransactionsCard and manages items in TransactionInfoPopUp", async () => {
    txRequests.getTransactionItems.mockResolvedValue([
      { id: 1, source: "pluggy", description: "Uber", amount: 25.0 },
      { id: 2, source: "manual", description: "Gorjeta", amount: 10.0 },
    ]);
    txRequests.addTransactionItem.mockResolvedValue({
      id: 99,
      amount: 50.0,
      items: [
        { id: 1, source: "pluggy", description: "Uber", amount: 25.0 },
        { id: 2, source: "manual", description: "Gorjeta", amount: 10.0 },
        { id: 3, source: "manual", description: "Água", amount: 15.0 },
      ],
    });
    txRequests.deleteTransactionItem.mockResolvedValue({
      id: 99,
      amount: 25.0,
      items: [{ id: 1, source: "pluggy", description: "Uber", amount: 25.0 }],
    });

    const tx = {
      id: 99,
      description: "Saída",
      amount: 35.0,
      category: "Lazer",
      category_id: "lazer",
      date: "2026-12-12",
      items_count: 2,
    };

    const { rerender } = render(
      <MemoryRouter initialEntries={["/expenses/lazer"]}>
        <CategoryTransactionsCard transaction={tx} />
      </MemoryRouter>
    );
    expect(screen.getByText("2 itens")).toBeInTheDocument();

    rerender(
      <MemoryRouter initialEntries={["/expenses/lazer"]}>
        <TransactionInfoPopUp
          showTransactionInfoPopUp={true}
          setShowTransactionInfoPopUp={vi.fn()}
          transaction={tx}
          setUpdatePage={vi.fn()}
        />
      </MemoryRouter>
    );

    expect(await screen.findByText("Itens do Pacote (2)")).toBeInTheDocument();
    expect(screen.getByText("Gorjeta")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Descrição do sub-item"), {
      target: { value: "Água" },
    });
    fireEvent.change(screen.getByLabelText("Valor do sub-item"), {
      target: { value: "15,00" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ Item" }));
    await waitFor(() =>
      expect(txRequests.addTransactionItem).toHaveBeenCalledWith(
        expect.anything(),
        99,
        expect.objectContaining({ description: "Água", amount: 15 })
      )
    );

    const removeButtons = screen.getAllByTitle("Remover sub-item");
    fireEvent.click(removeButtons[0]);
    await waitFor(() =>
      expect(txRequests.deleteTransactionItem).toHaveBeenCalledWith(
        expect.anything(),
        99,
        1
      )
    );
  });
});
