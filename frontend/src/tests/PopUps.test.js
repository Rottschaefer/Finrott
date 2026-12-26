import React from "react";
import axios from "axios";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { AddTransactionPopUp } from "../Components/PopUps/AddTransactionPopUp/AddTransactionPopUp";
import { TransactionInfoPopUp } from "../Components/PopUps/TransactionInfoPopUp/TransactionInfoPopUp";
import { AddAccountPopUp } from "../Components/PopUps/AddAccountPopUp/AddAccountPopUp";
import { FixedDeleteScopePopUp } from "../Components/PopUps/FixedDeleteScopePopUp/FixedDeleteScopePopUp";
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
  getTransactionItems: vi.fn(() => Promise.resolve([])),
  addTransactionItem: vi.fn(),
  deleteTransactionItem: vi.fn(),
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

    it("locks body scroll when open, restores it on close/unmount, and closes on Escape", () => {
      document.body.style.overflow = "auto";
      const setShowPopUp = vi.fn();

      const { rerender, unmount } = render(
        <RootPopUp showPopUp={true} setShowPopUp={setShowPopUp}>
          <div>Modal Aberto</div>
        </RootPopUp>
      );

      expect(document.body.style.overflow).toBe("hidden");

      fireEvent.keyDown(window, { key: "Enter" });
      expect(setShowPopUp).not.toHaveBeenCalled();

      fireEvent.keyDown(window, { key: "Escape" });
      expect(setShowPopUp).toHaveBeenCalledWith(false);

      rerender(
        <RootPopUp showPopUp={false} setShowPopUp={setShowPopUp}>
          <div>Modal Aberto</div>
        </RootPopUp>
      );
      expect(document.body.style.overflow).toBe("auto");

      rerender(
        <RootPopUp showPopUp={true} setShowPopUp={setShowPopUp}>
          <div>Modal Aberto</div>
        </RootPopUp>
      );
      expect(document.body.style.overflow).toBe("hidden");
      unmount();
      expect(document.body.style.overflow).toBe("auto");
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

      const amountInput = screen.getByLabelText(/valor/i);
      expect(amountInput).toHaveAttribute("inputMode", "decimal");

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Almoço" } });
      fireEvent.change(amountInput, { target: { value: "42,50" } });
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

    it("submits fixed transaction, resets form after success, and shows error on failure", async () => {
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

      const descInput = screen.getByLabelText(/descrição/i);
      const amountInput = screen.getByLabelText(/valor/i);

      fireEvent.change(descInput, { target: { value: "Aluguel" } });
      fireEvent.change(amountInput, { target: { value: "1500" } });
      fireEvent.click(screen.getByRole("switch"));
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

      await waitFor(() => {
        expect(txRequests.addFixedTransaction).toHaveBeenCalledTimes(1);
      });

      // Form resets cleanly after submission
      expect(descInput.value).toBe("");
      expect(amountInput.value).toBe("");

      // Re-fill and test error branch
      txRequests.addFixedTransaction.mockRejectedValueOnce(new Error("Network error"));
      fireEvent.change(descInput, { target: { value: "Internet" } });
      fireEvent.change(amountInput, { target: { value: "120" } });
      fireEvent.click(screen.getByRole("switch"));
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      expect(await screen.findByText(/erro ao salvar transação/i)).toBeInTheDocument();
    });

    it("supports optional effective_until for fixed expenses and pre-fills viewed month", async () => {
      txRequests.addFixedTransaction.mockResolvedValueOnce({ id: 99 });

      render(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Moradia" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
          defaultMonth={1}
          defaultYear={2027}
        />
      );

      expect(screen.getByLabelText(/data/i).value).toBe("2027-01-01");
      expect(screen.queryByLabelText(/repetir até/i)).not.toBeInTheDocument();

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Curso Anual" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "300" } });
      fireEvent.click(screen.getByRole("switch"));

      const endMonthSelect = screen.getByLabelText(/repetir até/i);
      const endYearSelect = screen.getByLabelText(/ano de término/i);
      expect(endMonthSelect.tagName).toBe("SELECT");
      expect(endYearSelect.tagName).toBe("SELECT");

      // Selecting month auto-selects default year (2027); changing year to 2026 triggers range error
      fireEvent.change(endMonthSelect, { target: { value: "12" } });
      expect(endYearSelect.value).toBe("2027");
      fireEvent.change(endYearSelect, { target: { value: "2026" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      expect(
        await screen.findByText(/mês de término não pode ser anterior/i)
      ).toBeInTheDocument();
      expect(txRequests.addFixedTransaction).not.toHaveBeenCalled();

      // Clearing via "Sem término" clears year too, then pick Junho / 2027
      fireEvent.change(endMonthSelect, { target: { value: "" } });
      expect(endYearSelect.value).toBe("");
      fireEvent.change(endYearSelect, { target: { value: "2027" } });
      expect(endMonthSelect.value).toBe("01");
      fireEvent.change(endMonthSelect, { target: { value: "06" } });

      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      await waitFor(() => {
        expect(txRequests.addFixedTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "fake-jwt" } },
          expect.objectContaining({
            description: "Curso Anual",
            amount: 300,
            effective_from: "2027-01",
            effective_until: "2027-06",
          })
        );
      });
    });

    it("syncs selected category when category prop changes", () => {
      const { rerender } = render(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Moradia" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
        />
      );

      expect(screen.getByLabelText(/categoria/i).value).toBe("Moradia");

      rerender(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Transporte" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
        />
      );

      expect(screen.getByLabelText(/categoria/i).value).toBe("Transporte");
    });

    it("resets fields, fixed switch, and error message when closed without submitting and reopened", async () => {
      const { rerender } = render(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Moradia" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
        />
      );

      // Trigger validation error and fill partial inputs
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));
      expect(await screen.findByText(/preencha todos os campos obrigatórios/i)).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Rascunho" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "99,90" } });
      fireEvent.click(screen.getByRole("switch"));
      expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");

      // Close without submitting
      rerender(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Moradia" }}
          token="fake-jwt"
          showAddTransactionPopUp={false}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
        />
      );

      // Reopen with a different category
      rerender(
        <AddTransactionPopUp
          category={{ descriptionTranslated: "Transporte" }}
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={vi.fn()}
          setUpdatePage={vi.fn()}
        />
      );

      expect(screen.getByLabelText(/descrição/i).value).toBe("");
      expect(screen.getByLabelText(/valor/i).value).toBe("");
      expect(screen.getByLabelText(/categoria/i).value).toBe("Transporte");
      expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "false");
      expect(screen.queryByText(/preencha todos os campos obrigatórios/i)).not.toBeInTheDocument();
    });

    it.each(["0", "-10", "0,00", "abc", "1.20,50", "1.2.3"])(
      "rejects invalid or non-positive amount %j without calling API or closing modal",
      async (badAmount) => {
        const setShow = vi.fn();

        render(
          <AddTransactionPopUp
            token="fake-jwt"
            showAddTransactionPopUp={true}
            setShowAddTransactionPopUp={setShow}
            setUpdatePage={vi.fn()}
          />
        );

        fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Teste" } });
        fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: badAmount } });
        fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

        expect(await screen.findByText(/valor.*válido|maior que zero/i)).toBeInTheDocument();
        expect(txRequests.addTransaction).not.toHaveBeenCalled();
        expect(txRequests.addFixedTransaction).not.toHaveBeenCalled();
        expect(setShow).not.toHaveBeenCalledWith(false);
      }
    );

    it("parses BRL thousand separator '1.200,50' and stays open with error banner on variable API rejection", async () => {
      txRequests.addTransaction
        .mockResolvedValueOnce([])
        .mockRejectedValueOnce(new Error("API down"));
      const setShow = vi.fn();

      render(
        <AddTransactionPopUp
          token="fake-jwt"
          showAddTransactionPopUp={true}
          setShowAddTransactionPopUp={setShow}
          setUpdatePage={vi.fn()}
        />
      );

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Notebook" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "1.200,50" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

      await waitFor(() => {
        expect(txRequests.addTransaction).toHaveBeenCalledTimes(1);
      });
      expect(txRequests.addTransaction.mock.calls[0][1].transactions[0].amount).toBe(1200.5);

      setShow.mockClear();
      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Falha API" } });
      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "50,00" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ adicionar transação/i }));

      expect(await screen.findByText(/erro ao salvar transação/i)).toBeInTheDocument();
      expect(setShow).not.toHaveBeenCalledWith(false);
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
      const editAmountInput = screen.getByLabelText(/valor/i);
      expect(editAmountInput).toHaveAttribute("inputMode", "decimal");

      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "Uber Aeroporto" } });
      fireEvent.change(editAmountInput, { target: { value: "80,25" } });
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

    it("updates and deletes fixed transactions with scope selector and displays API errors", async () => {
      txRequests.updateFixedTransaction
        .mockRejectedValueOnce(new Error("fail"))
        .mockResolvedValueOnce({ id: 88 });
      txRequests.deleteFixedTransaction.mockResolvedValueOnce({});
      vi.spyOn(window, "confirm").mockReturnValue(true);

      render(
        <MemoryRouter initialEntries={["/expenses/custos-fixos"]}>
          <TransactionInfoPopUp
            transaction={{
              ...sampleTx,
              id: 88,
              is_a_fixed_transaction: true,
              effective_until: "2027-08-01",
            }}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={vi.fn()}
            setUpdatePage={vi.fn()}
            month={12}
            year={2026}
          />
        </MemoryRouter>
      );

      const scopeSelect = screen.getByLabelText(/aplicar alteração em/i);
      expect(scopeSelect.value).toBe("from_this_month");
      const editEndMonthSelect = screen.getByLabelText(/repetir até/i);
      const editEndYearSelect = screen.getByLabelText(/ano de término/i);
      expect(editEndMonthSelect.value).toBe("08");
      expect(editEndYearSelect.value).toBe("2027");

      // Clearing via empty year resets both selects
      fireEvent.change(editEndYearSelect, { target: { value: "" } });
      expect(editEndMonthSelect.value).toBe("");

      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      expect(await screen.findByText(/erro ao atualizar transação/i)).toBeInTheDocument();

      // Switch to "this_month" (hides effective_until) and update
      fireEvent.change(scopeSelect, { target: { value: "this_month" } });
      expect(screen.queryByLabelText(/repetir até/i)).not.toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      await waitFor(() => {
        expect(txRequests.updateFixedTransaction).toHaveBeenLastCalledWith(
          { headers: { Authorization: "fake-jwt" } },
          expect.objectContaining({
            scope: "this_month",
            month: 12,
            year: 2026,
          }),
          88
        );
      });

      fireEvent.click(screen.getByRole("button", { name: /excluir transação/i }));
      await waitFor(() => {
        expect(txRequests.deleteFixedTransaction).toHaveBeenCalledWith(
          { headers: { Authorization: "fake-jwt" } },
          88,
          { scope: "this_month", month: 12, year: 2026 }
        );
      });
    });

    it("renders FixedDeleteScopePopUp and forwards selected scope", () => {
      const onClose = vi.fn();
      const onConfirm = vi.fn();

      render(
        <FixedDeleteScopePopUp
          show={true}
          transaction={{ id: 55, description: "Aluguel" }}
          month={12}
          year={2026}
          onClose={onClose}
          onConfirm={onConfirm}
        />
      );

      expect(screen.getByText("Excluir Custo Fixo")).toBeInTheDocument();
      expect(screen.getByLabelText(/escopo da exclusão/i).value).toBe("from_this_month");

      fireEvent.change(screen.getByLabelText(/escopo da exclusão/i), {
        target: { value: "all" },
      });
      fireEvent.click(screen.getByRole("button", { name: /confirmar exclusão/i }));
      expect(onConfirm).toHaveBeenCalledWith("all");

      fireEvent.click(screen.getByRole("button", { name: /cancelar/i }));
      expect(onClose).toHaveBeenCalled();
    });

    it("syncs form fields and clears errors when transaction prop changes", async () => {
      const { rerender } = render(
        <MemoryRouter initialEntries={["/expenses/cat-transport"]}>
          <TransactionInfoPopUp
            transaction={sampleTx}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={vi.fn()}
            setUpdatePage={vi.fn()}
          />
        </MemoryRouter>
      );

      expect(screen.getByLabelText(/descrição/i).value).toBe("Uber");
      fireEvent.change(screen.getByLabelText(/descrição/i), { target: { value: "" } });
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      expect(await screen.findByText(/preencha todos os campos obrigatórios/i)).toBeInTheDocument();

      const nextTx = {
        id: 99,
        description: "Supermercado",
        amount: 245.5,
        category: "Supermercado",
        date: "2026-12-12T00:00:00",
      };

      rerender(
        <MemoryRouter initialEntries={["/expenses/cat-food"]}>
          <TransactionInfoPopUp
            transaction={nextTx}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={vi.fn()}
            setUpdatePage={vi.fn()}
          />
        </MemoryRouter>
      );

      expect(screen.getByLabelText(/descrição/i).value).toBe("Supermercado");
      expect(screen.getByLabelText(/valor/i).value).toBe("245.5");
      expect(screen.getByLabelText(/categoria/i).value).toBe("Supermercado");
      expect(screen.getByLabelText(/data/i).value).toBe("2026-12-12");
      expect(screen.queryByText(/preencha todos os campos obrigatórios/i)).not.toBeInTheDocument();
    });

    it.each(["0", "-5", "abc", "1.20,50"])(
      "rejects invalid or non-positive amount %j in TransactionInfoPopUp",
      async (badAmount) => {
        const setShow = vi.fn();

        render(
          <MemoryRouter initialEntries={["/expenses/cat-transport"]}>
            <TransactionInfoPopUp
              transaction={sampleTx}
              showTransactionInfoPopUp={true}
              setShowTransactionInfoPopUp={setShow}
              setUpdatePage={vi.fn()}
            />
          </MemoryRouter>
        );

        fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: badAmount } });
        fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));

        expect(await screen.findByText(/valor.*válido|maior que zero/i)).toBeInTheDocument();
        expect(txRequests.updateTransaction).not.toHaveBeenCalled();
        expect(setShow).not.toHaveBeenCalledWith(false);
      }
    );

    it("parses '1.200,50' and stays open with error banner on update and delete API rejections", async () => {
      txRequests.updateTransaction
        .mockResolvedValueOnce({ id: 77 })
        .mockRejectedValueOnce(new Error("update fail"));
      txRequests.deleteTransaction.mockRejectedValueOnce(new Error("delete fail"));
      vi.spyOn(window, "confirm").mockReturnValue(true);

      const setShow = vi.fn();

      render(
        <MemoryRouter initialEntries={["/expenses/cat-transport"]}>
          <TransactionInfoPopUp
            transaction={sampleTx}
            showTransactionInfoPopUp={true}
            setShowTransactionInfoPopUp={setShow}
            setUpdatePage={vi.fn()}
          />
        </MemoryRouter>
      );

      fireEvent.change(screen.getByLabelText(/valor/i), { target: { value: "1.200,50" } });
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));

      await waitFor(() => {
        expect(txRequests.updateTransaction).toHaveBeenCalledTimes(1);
      });
      expect(txRequests.updateTransaction.mock.calls[0][1].transactions[0].amount).toBe(1200.5);

      setShow.mockClear();
      fireEvent.click(screen.getByRole("button", { name: /salvar alterações/i }));
      expect(await screen.findByText(/erro ao atualizar transação/i)).toBeInTheDocument();
      expect(setShow).not.toHaveBeenCalledWith(false);

      fireEvent.click(screen.getByRole("button", { name: /excluir transação/i }));
      expect(await screen.findByText(/erro ao excluir transação/i)).toBeInTheDocument();
      expect(setShow).not.toHaveBeenCalledWith(false);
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

      const balanceInput = screen.getByLabelText(/saldo atual/i);
      expect(balanceInput).toHaveAttribute("inputMode", "decimal");

      fireEvent.change(screen.getByLabelText(/nome do banco/i), { target: { value: "Inter" } });
      fireEvent.change(balanceInput, { target: { value: "1234,56" } });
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

      // Error branch keeps modal open
      axios.post.mockRejectedValueOnce(new Error("fail"));
      setShow.mockClear();
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      expect(await screen.findByText(/erro ao salvar conta/i)).toBeInTheDocument();
      expect(setShow).not.toHaveBeenCalledWith(false);
    });

    it("parses BRL thousand separator '1.200,50', accepts '0' and negative balance, and rejects malformed balance", async () => {
      axios.post.mockResolvedValue({ data: { id: 2 } });
      const setShow = vi.fn();

      render(
        <AddAccountPopUp
          token="fake-jwt"
          setUpdatePage={vi.fn()}
          setShowAddAccountPopUp={setShow}
        />
      );

      fireEvent.change(screen.getByLabelText(/nome do banco/i), { target: { value: "BTG" } });

      // Invalid balance
      fireEvent.change(screen.getByLabelText(/saldo atual/i), { target: { value: "abc" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      expect(await screen.findByText(/saldo.*válido|valor.*válido/i)).toBeInTheDocument();
      expect(axios.post).not.toHaveBeenCalled();
      expect(setShow).not.toHaveBeenCalledWith(false);

      // BRL thousand separator
      fireEvent.change(screen.getByLabelText(/saldo atual/i), { target: { value: "1.200,50" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(
          expect.stringContaining("/accounts"),
          expect.objectContaining({
            account: expect.objectContaining({ bank_name: "BTG", balance: 1200.5 }),
          }),
          { headers: { Authorization: "fake-jwt" } }
        );
      });

      // Zero balance
      fireEvent.change(screen.getByLabelText(/saldo atual/i), { target: { value: "0" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(
          expect.stringContaining("/accounts"),
          expect.objectContaining({
            account: expect.objectContaining({ bank_name: "BTG", balance: 0 }),
          }),
          { headers: { Authorization: "fake-jwt" } }
        );
      });

      // Negative balance
      fireEvent.change(screen.getByLabelText(/saldo atual/i), { target: { value: "-50,25" } });
      fireEvent.click(screen.getByRole("button", { name: /\+ cadastrar conta/i }));
      await waitFor(() => {
        expect(axios.post).toHaveBeenCalledWith(
          expect.stringContaining("/accounts"),
          expect.objectContaining({
            account: expect.objectContaining({ bank_name: "BTG", balance: -50.25 }),
          }),
          { headers: { Authorization: "fake-jwt" } }
        );
      });
    });
  });
});
