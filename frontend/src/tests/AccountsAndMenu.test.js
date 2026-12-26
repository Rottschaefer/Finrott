import React from "react";
import axios from "axios";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { AccountsPage } from "../Pages/SummaryPage/AccountsPage";
import { Menu } from "../Components/Footer/Menu";
import { CategoryTransactionsCard } from "../Components/Cards/CategoryTransactionsCard/CategoryTransactionsCard";

vi.mock("axios");

describe("AccountsPage, Menu, and CategoryTransactionsCard", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  describe("AccountsPage", () => {
    it("redirects to /login when there is no token", async () => {
      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <Routes>
            <Route path="/accounts" element={<AccountsPage />} />
            <Route path="/login" element={<div>Login Screen</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Screen")).toBeInTheDocument();
    });

    it("loads and renders bank accounts and opens AddAccountPopUp", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          { id: 1, bank_name: "Nubank", balance: 1500.25, primary_color: "820AD1" },
          { id: 2, bank_name: "Itaú", balance: 300, primary_color: "FF5E00" },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Nubank")).toBeInTheDocument();
      expect(screen.getByText("Itaú")).toBeInTheDocument();

      fireEvent.click(screen.getByText("Nova Conta"));
      expect(await screen.findByText("Adicionar Conta")).toBeInTheDocument();
    });

    it("shows empty state when API returns no accounts or errors", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockRejectedValueOnce(new Error("Network error"));

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Nenhuma conta cadastrada")).toBeInTheDocument();
    });

    it("renders stacked credit bill and totals summary with timezone-safe date (CU-01, EB-03)", async () => {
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
              available_credit_limit: 6719.1,
              due_date: "2027-01-07T00:00:00.000Z",
              card_count: 1,
            },
          },
          {
            id: 2,
            card_key: "account-2",
            account_type: "bank",
            bank_name: "Carteira Local",
            balance: 250,
            primary_color: "631027",
            credit_card: null,
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Nubank")).toBeInTheDocument();
      expect(screen.getByText("Fatura Atual")).toBeInTheDocument();
      expect(screen.getAllByText(/1\.280,90/).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText("Vence dia 07 • Limite R$ 8.000")).toBeInTheDocument();
      expect(screen.getByText("Saldo Total")).toBeInTheDocument();
      expect(screen.getByText("Faturas Abertas")).toBeInTheDocument();
      expect(screen.getByText(/2\.700,50/)).toBeInTheDocument();
    });

    it("hides bill block and totals summary when no account has a credit card (CU-02)", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          { id: 1, bank_name: "Nubank", balance: 1500.25, primary_color: "820AD1" },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Nubank")).toBeInTheDocument();
      expect(screen.queryByText("Fatura Atual")).not.toBeInTheDocument();
      expect(screen.queryByText("Saldo Total")).not.toBeInTheDocument();
      expect(screen.queryByText("Faturas Abertas")).not.toBeInTheDocument();
    });

    it("renders credit_only card with dash balance and excludes it from Saldo Total (CU-03, EB-08)", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          {
            id: 1,
            card_key: "account-1",
            account_type: "bank",
            bank_name: "Itaú",
            balance: 1000,
            primary_color: "FF5E00",
            credit_card: null,
          },
          {
            id: null,
            card_key: "credit-item-xp",
            account_type: "credit_only",
            bank_name: "XP Cartão",
            balance: null,
            primary_color: "1E1E1E",
            credit_card: {
              balance: 450.5,
              credit_limit: 5000,
              due_date: "2027-01-12",
              card_count: 1,
            },
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("XP Cartão")).toBeInTheDocument();
      expect(screen.getByText("—")).toBeInTheDocument();
      expect(screen.getByText("Vence dia 12 • Limite R$ 5.000")).toBeInTheDocument();
      expect(screen.getByText("Saldo Total")).toBeInTheDocument();
      expect(screen.getAllByText(/1\.000,00/).length).toBeGreaterThanOrEqual(2);
      expect(screen.getAllByText(/450,50/).length).toBeGreaterThanOrEqual(2);
    });

    it("handles partial metadata, zero bill, and negative refund in Faturas Abertas (EB-04, EB-05)", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          {
            id: 1,
            card_key: "account-1",
            account_type: "bank",
            bank_name: "Banco A",
            balance: 500,
            credit_card: { balance: 200, credit_limit: null, due_date: "2027-01-05" },
          },
          {
            id: 2,
            card_key: "account-2",
            account_type: "bank",
            bank_name: "Banco B",
            balance: 300,
            credit_card: { balance: 0, credit_limit: 2500.5, due_date: null },
          },
          {
            id: 3,
            card_key: "account-3",
            account_type: "bank",
            bank_name: "Banco C",
            balance: 100,
            credit_card: { balance: -50.25, credit_limit: null, due_date: null },
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Banco A")).toBeInTheDocument();
      expect(screen.getByText("Vence dia 05")).toBeInTheDocument();
      expect(screen.getByText("Limite R$ 2.500,50")).toBeInTheDocument();
      expect(screen.queryByText(/•/)).not.toBeInTheDocument();
      expect(screen.getByText(/-?R\$\s*50,25/)).toBeInTheDocument();
      expect(screen.getByText(/^R\$\s*0,00$/)).toBeInTheDocument();
      // Total Faturas Abertas soma max(0, balance): 200 + 0 + 0 = 200 (não abate -50,25)
      expect(screen.getAllByText(/200,00/).length).toBeGreaterThanOrEqual(2);
    });

    it("formats past closed-bill due dates as Vence dia DD without overdue wording", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          {
            id: 1,
            card_key: "account-1",
            account_type: "bank",
            bank_name: "Nubank",
            balance: 1500,
            credit_card: {
              balance: 400,
              credit_limit: 5000,
              due_date: "2026-12-08",
              card_count: 1,
            },
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Vence dia 08 • Limite R$ 5.000")).toBeInTheDocument();
      expect(screen.queryByText(/08\/12/)).not.toBeInTheDocument();
    });

    it("ignores malformed primary_color values safely without CSS injection", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          {
            id: 1,
            card_key: "account-1",
            account_type: "bank",
            bank_name: "Safe Bank",
            balance: 100,
            primary_color: "820AD1; background-image: url(evil)",
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      const title = await screen.findByText("Safe Bank");
      const cardEl = title.closest("div")?.parentElement;
      expect(cardEl).not.toBeNull();
      const computedBg = window.getComputedStyle(cardEl).backgroundImage;
      expect(computedBg).not.toContain("evil");
    });

    it("opens EditAccountPopUp on synced card click, saves custom name/color without balance input, and resets", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      const syncedAccount = {
        id: 1,
        card_key: "account-1",
        account_type: "bank",
        bank_name: "Nu Pagamentos S.A.",
        default_bank_name: "Nu Pagamentos S.A.",
        primary_color: "EF294B",
        default_primary_color: "EF294B",
        balance: 2450.5,
        is_synced: true,
        pluggy_item_id: "item-nu",
        credit_card: {
          balance: 1280.9,
          credit_limit: 8000,
          due_date: "2027-01-07",
          card_count: 1,
        },
      };
      axios.get.mockResolvedValue({ data: [syncedAccount] });
      axios.put.mockResolvedValue({
        data: { ...syncedAccount, bank_name: "Nubank", primary_color: "F4F4F5" },
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      fireEvent.click(await screen.findByText("Nu Pagamentos S.A."));
      expect(await screen.findByText("Editar Conta")).toBeInTheDocument();
      // Não deve permitir editar saldo
      expect(screen.queryByLabelText(/saldo/i)).not.toBeInTheDocument();
      expect(screen.getByText(/Saldo atualizado pela Pluggy/i)).toBeInTheDocument();
      expect(screen.getByLabelText("Cor livre")).toBeInTheDocument();

      const nameInput = screen.getByLabelText("Nome de Exibição");
      fireEvent.change(nameInput, { target: { value: "Nubank" } });
      fireEvent.click(screen.getByTitle("Branco / Claro"));
      fireEvent.click(screen.getByRole("button", { name: "Salvar Alterações" }));

      await waitFor(() => {
        expect(axios.put).toHaveBeenCalledWith(
          expect.stringMatching(/\/accounts\/1$/),
          {
            account: {
              custom_name: "Nubank",
              custom_primary_color: "F4F4F5",
            },
          },
          { headers: { Authorization: "valid-jwt" } }
        );
      });

      // Reabre e clica em Restaurar padrão
      fireEvent.click(await screen.findByText("Nu Pagamentos S.A."));
      fireEvent.click(await screen.findByRole("button", { name: "Restaurar" }));
      await waitFor(() => {
        expect(axios.put).toHaveBeenCalledWith(
          expect.stringMatching(/\/accounts\/1$/),
          { account: { reset_customization: true } },
          { headers: { Authorization: "valid-jwt" } }
        );
      });
    });

    it("applies dark contrast text on light card backgrounds (Branco and Amarelo BB)", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValueOnce({
        data: [
          {
            id: 1,
            card_key: "account-1",
            account_type: "bank",
            bank_name: "Banco Branco",
            balance: 100,
            primary_color: "F4F4F5",
          },
          {
            id: 2,
            card_key: "account-2",
            account_type: "bank",
            bank_name: "Banco Amarelo",
            balance: 200,
            primary_color: "EAB308",
          },
        ],
      });

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      const whiteTitle = await screen.findByText("Banco Branco");
      const yellowTitle = screen.getByText("Banco Amarelo");
      expect(window.getComputedStyle(whiteTitle).color).toBe("rgb(34, 5, 12)");
      expect(window.getComputedStyle(yellowTitle).color).toBe("rgb(34, 5, 12)");
    });

    it("customizes and deletes a credit_only card via /accounts/credit-items endpoints", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      const cardOnly = {
        id: null,
        card_key: "credit-item-xp-1",
        account_type: "credit_only",
        bank_name: "XP Visa Infinite",
        primary_color: "1E1E1E",
        balance: null,
        is_synced: true,
        pluggy_item_id: "xp-1",
        credit_card: { balance: 750, credit_limit: 12000, due_date: "2027-01-12" },
      };
      axios.get.mockResolvedValue({ data: [cardOnly] });
      axios.put.mockResolvedValueOnce({ data: { ...cardOnly, bank_name: "Cartão XP", primary_color: "123456" } });
      axios.delete.mockResolvedValueOnce({});

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      fireEvent.click(await screen.findByText("XP Visa Infinite"));
      expect(await screen.findByText("Editar Cartão")).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText("Nome de Exibição"), {
        target: { value: "Cartão XP" },
      });
      fireEvent.change(screen.getByLabelText("Cor livre"), {
        target: { value: "#123456" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Salvar Alterações" }));

      await waitFor(() => {
        expect(axios.put).toHaveBeenCalledWith(
          expect.stringMatching(/\/accounts\/credit-items\/xp-1$/),
          {
            credit_card: {
              custom_name: "Cartão XP",
              custom_primary_color: "123456",
            },
          },
          { headers: { Authorization: "valid-jwt" } }
        );
      });

      // Confirmação inline e exclusão
      fireEvent.click(await screen.findByText("XP Visa Infinite"));
      fireEvent.click(await screen.findByRole("button", { name: /Excluir/i }));
      expect(screen.getByText("Confirmar exclusão?")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Sim, Excluir" }));

      await waitFor(() => {
        expect(axios.delete).toHaveBeenCalledWith(
          expect.stringMatching(/\/accounts\/credit-items\/xp-1$/),
          { headers: { Authorization: "valid-jwt" } }
        );
      });
    });

    it("handles manual account validation, cancel delete, and confirmed delete without Restaurar button", async () => {
      localStorage.setItem("token", JSON.stringify("valid-jwt"));
      axios.get.mockResolvedValue({
        data: [
          {
            id: 7,
            card_key: "account-7",
            account_type: "bank",
            bank_name: "Carteira Local",
            balance: 250,
            primary_color: "631027",
            is_synced: false,
          },
        ],
      });
      axios.delete.mockResolvedValueOnce({});

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <AccountsPage />
        </MemoryRouter>
      );

      fireEvent.click(await screen.findByText("Carteira Local"));
      expect(await screen.findByText("Editar Conta")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Restaurar" })).not.toBeInTheDocument();

      // Rejeita nome vazio
      fireEvent.change(screen.getByLabelText("Nome de Exibição"), { target: { value: "   " } });
      fireEvent.click(screen.getByRole("button", { name: "Salvar Alterações" }));
      expect(await screen.findByText("Informe um nome de exibição.")).toBeInTheDocument();

      // Cancela exclusão
      fireEvent.click(screen.getByRole("button", { name: /Excluir/i }));
      expect(screen.getByText("Confirmar exclusão?")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
      expect(screen.queryByText("Confirmar exclusão?")).not.toBeInTheDocument();
      expect(axios.delete).not.toHaveBeenCalled();

      // Confirma exclusão
      fireEvent.click(screen.getByRole("button", { name: /Excluir/i }));
      fireEvent.click(screen.getByRole("button", { name: "Sim, Excluir" }));
      await waitFor(() => {
        expect(axios.delete).toHaveBeenCalledWith(
          expect.stringMatching(/\/accounts\/7$/),
          { headers: { Authorization: "valid-jwt" } }
        );
      });
    });
  });

  describe("Menu", () => {
    it("hides on /login and /signup and navigates + clears localStorage on logout", async () => {
      const { container } = render(
        <MemoryRouter initialEntries={["/login"]}>
          <Menu />
        </MemoryRouter>
      );
      expect(container.firstChild).toBeNull();

      localStorage.setItem("token", JSON.stringify("abc"));
      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <Menu />
          <Routes>
            <Route path="/expenses" element={<div>Expenses View</div>} />
            <Route path="/accounts" element={<div>Accounts View</div>} />
            <Route path="/login" element={<div>Logged Out View</div>} />
          </Routes>
        </MemoryRouter>
      );

      fireEvent.click(screen.getByText("Contas"));
      expect(await screen.findByText("Accounts View")).toBeInTheDocument();

      fireEvent.click(screen.getByText("Despesas"));
      expect(await screen.findByText("Expenses View")).toBeInTheDocument();

      fireEvent.click(screen.getByText("Sair"));
      expect(await screen.findByText("Logged Out View")).toBeInTheDocument();
      expect(localStorage.getItem("token")).toBeNull();
    });
  });

  describe("CategoryTransactionsCard", () => {
    const tx = {
      id: 9,
      description: "Farmácia",
      category: "Saúde",
      amount: 64.9,
      date: "2026-12-10T12:00:00",
    };

    it("flips card and triggers onEdit and onDelete callbacks", () => {
      const onEdit = vi.fn();
      const onDelete = vi.fn();

      render(
        <CategoryTransactionsCard
          transaction={tx}
          onEdit={onEdit}
          onDelete={onDelete}
        />
      );

      expect(screen.getByText("Farmácia")).toBeInTheDocument();
      expect(screen.getByText(/64,90/)).toBeInTheDocument();

      fireEvent.click(screen.getByTitle("Clique para ver detalhes / ações"));
      fireEvent.click(screen.getByTitle("Editar transação"));
      expect(onEdit).toHaveBeenCalledWith(tx);

      fireEvent.click(screen.getByTitle("Excluir transação"));
      expect(onDelete).toHaveBeenCalledWith(tx);
    });

    it("opens local TransactionInfoPopUp when onEdit is not passed", async () => {
      localStorage.setItem("token", JSON.stringify("jwt"));

      render(
        <MemoryRouter>
          <CategoryTransactionsCard
            transaction={{ ...tx, description: "", date: null }}
            setUpdatePage={vi.fn()}
          />
        </MemoryRouter>
      );

      expect(screen.getByText("Sem descrição")).toBeInTheDocument();
      expect(screen.getByText("Data não informada")).toBeInTheDocument();

      fireEvent.click(screen.getByTitle("Editar transação"));
      expect(await screen.findByText("Editar Transação")).toBeInTheDocument();
    });
  });
});
