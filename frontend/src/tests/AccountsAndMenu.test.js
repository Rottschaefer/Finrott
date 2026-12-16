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
