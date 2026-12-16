import React from "react";
import axios from "axios";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { AddTransactionPopUp } from "../Components/PopUps/AddTransactionPopUp/AddTransactionPopUp";
import { TransactionInfoPopUp } from "../Components/PopUps/TransactionInfoPopUp/TransactionInfoPopUp";
import { AddAccountPopUp } from "../Components/PopUps/AddAccountPopUp/AddAccountPopUp";
import { RootPopUp } from "../Components/PopUps/RootPopUp/RootPopUp";
import * as txRequests from "../Requests/transactionsRequests";

vi.mock("axios");
vi.mock("../Requests/transactionsRequests", () => ({
  addTransaction: vi.fn(),
  addFixedTransaction: vi.fn(),
  updateTransaction: vi.fn(),
  deleteTransaction: vi.fn(),
  updateFixedTransaction: vi.fn(),
  deleteFixedTransaction: vi.fn(),
}));

describe("CRUD Modals and PopUps", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("token", JSON.stringify("fake-jwt"));
    vi.clearAllMocks();
  });

  describe("RootPopUp", () => {
    it("renders children and closes when clicking the backdrop", () => {
      const setShowPopUp = vi.fn();
      const { container } = render(
        <RootPopUp showPopUp={true} setShowPopUp={setShowPopUp}>
          <div>Conteúdo do Modal</div>
        </RootPopUp>
      );

      expect(screen.getByText("Conteúdo do Modal")).toBeInTheDocument();
      // Second sibling rendered by RootPopUp is the backdrop div
      fireEvent.click(container.lastChild);
      expect(setShowPopUp).toHaveBeenCalledWith(false);
    });
  });

  describe("AddTransactionPopUp", () => {
    it("validates required fields and submits a variable transaction with comma amount", async () => {
      txRequests.addTransaction.mockResolvedValueOnce([]);
      const setUpdatePage = vi.fn();
      const setShow = vi.fn();

      render(
        <AddTransactionPopUp
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={setShow}
          setUpdatePage={setUpdatePage}
        />
      );

      // Submit empty -> validation message
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      expect(await screen.findByText(/preencha todos os campos obrigatórios/i)).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Almoço" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "42,50" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

      await waitFor(() => {
        expect(txRequests.addTransaction).toHaveBeenCalledTimes(1);
      });
      const [, sentBody] = txRequests.addTransaction.mock.calls[0];
      expect(sentBody.transactions[0].description).toBe("Almoço");
      expect(sentBody.transactions[0].amount).toBe(42.5);
      expect(setUpdatePage).toHaveBeenCalled();
      expect(setShow).toHaveBeenCalledWith(false);
    });

    it("submits fixed transaction when toggle is checked and shows error on failure", async () => {
      txRequests.addFixedTransaction.mockResolvedValueOnce({ id: 1 });
      const setUpdatePage = vi.fn();
      const setShow = vi.fn();

      render(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Moradia" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={setShow}
          setUpdatePage={setUpdatePage}
        />
      );

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Aluguel" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "1500" } });
      fireEvent.click(screen.getByRole("switch"));
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

      await waitFor(() => {
        expect(txRequests.addFixedTransaction).toHaveBeenCalledTimes(1);
      });

      // Error branch
      txRequests.addFixedTransaction.mockRejectedValueOnce(new Error("Network error"));
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      expect(await screen.findByText(/erro ao salvar transação/i)).toBeInTheDocument();
    });
  });

  describe("TransactionInfoPopUp", () => {
    const sampleTx = {
      id: 77,
      description: "Uber",
      amount: 35,
      category: "Transporte",
      date: "2026-12-10T00:00:00",
    };

    it("returns null when no transaction is provided", () => {
      const { container } = render(
        <MemoryRouter>
          <TransactionInfoPopUp
            transaction={null}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={vi.fn()}
          />
        </MemoryRouter>
      );
      expect(container.firstChild).toBeNull();
    });

    it("validates, updates, and deletes a variable transaction", async () => {
      txRequests.updateTransaction.mockResolvedValueOnce({ id: 77 });
      txRequests.deleteTransaction.mockResolvedValueOnce({});
      vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);

      const setUpdatePage = vi.fn();
      const setShow = vi.fn();

      render(
        <MemoryRouter initialEntries={["/expenses/cat-transport"]}>
          <TransactionInfoPopUp
            transaction={sampleTx}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={setShow}
            setUpdatePage={setUpdatePage}
          />
        </MemoryRouter>
      );

      // Clear description -> validation error
      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "" } });
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      expect(await screen.findByText(/preencha todos os campos obrigatórios/i)).toBeInTheDocument();

      // Update valid
      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Uber Aeroporto" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "80,25" } });
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));

      await waitFor(() => {
        expect(txRequests.updateTransaction).toHaveBeenCalledTimes(1);
      });
      expect(txRequests.updateTransaction.mock.calls[0][1].transactions[0].amount).toBe(80.25);

      // Cancel delete first
      fireEvent.click(screen.getByRole("button", { name: /excluir transação/i }));
      expect(txRequests.deleteTransaction).not.toHaveBeenCalled();

      // Confirm delete
      fireEvent.click(screen.getByRole("button", { name: /excluir transação/i }));
      await waitFor(() => {
        expect(txRequests.deleteTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "fake-jwt" } },
          77
        );
      });
    });

    it("updates and deletes fixed transactions and displays API errors", async () => {
      txRequests.updateFixedTransaction.mockRejectedValueOnce(new Error("fail"));
      txRequests.deleteFixedTransaction.mockResolvedValueOnce({});
      vi.spyOn(window, "confirm").mockReturnValue(true);

      render(
        <MemoryRouter initialEntries={["/expenses/custos-fixos"]}>
          <TransactionInfoPopUp
            transaction={{ ...sampleTx, id: 88, is_a_fixed_transaction: true }}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={vi.fn()}
            setUpdatePage={vi.fn()}
          />
        </MemoryRouter>
      );

      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      expect(await screen.findByText(/erro ao atualizar transação/i)).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /excluir transação/i }));
      await waitFor(() => {
        expect(txRequests.deleteFixedTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "fake-jwt" } },
          88
        );
      });
    });
  });

  describe("AddAccountPopUp", () => {
    it("validates bank name, picks color, creates account, and handles failure", async () => {
      axios.post.mockResolvedValueOnce({ data: { id: 1 } });
      const setUpdatePage = vi.fn();
      const setShow = vi.fn();

      render(
        <AddAccountPopUp
          token="fake-jwt"
          setUpdatePage={setUpdatePage}
          setShowAddAccountPopUp={setShow}
        />
      );

      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      expect(await screen.findByText(/informe o nome do banco/i)).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText(/nome do banco/i), { target: { value: "Inter" } });
      fireEvent.change(screen.getByLabelText(/saldo atual/i), { target: { value: "1234,56" } });
      fireEvent.click(screen.getByTitle("Laranja Inter/Itaú"));
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));

      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(
          expect.stringContaining("/accounts"),
          {
            account: {
              bank_name: "Inter",
              balance: 1234.56,
              primary_color: "FF5E00",
            },
          },
          { headers: { Authorization: "fake-jwt" } }
        );
      });
      expect(setUpdatePage).toHaveBeenCalled();
      expect(setShow).toHaveBeenCalledWith(false);

      // Error branch
      axios.post.mockRejectedValueOnce(new Error("fail"));
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      expect(await screen.findByText(/erro ao salvar conta/i)).toBeInTheDocument();
    });
  });
});
