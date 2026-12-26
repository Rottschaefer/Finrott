import React from "react";
import axios from "axios";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { parseBrlAmount } from "../utils/currency";
import {
  getStoredToken,
  setStoredToken,
  clearStoredToken,
} from "../utils/tokenStorage";
import { ErrorBoundary } from "../Components/ErrorBoundary/ErrorBoundary";
import { ExpensesPage } from "../Pages/ExpensesPage/ExpensesPage";
import { TransactionsPerCategoryPage } from "../Pages/TransactionsPerCategoryPage/TransactionsPerCategoryPage";
import { AccountsPage } from "../Pages/SummaryPage/AccountsPage";
import { LoginPage } from "../Pages/LoginPage/LoginPage";
import * as txRequests from "../Requests/transactionsRequests";
import * as userRequests from "../Requests/userRequests";

vi.mock("axios");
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
vi.mock("../Requests/userRequests", () => ({
  logIn: vi.fn(),
  logInWithToken: vi.fn(),
  signUp: vi.fn(),
}));

describe("Milestone 2 Resilience, Validation & Safe Storage", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  describe("parseBrlAmount", () => {
    it.each([
      ["1.200,50", 1200.5],
      ["120,50", 120.5],
      ["42.5", 42.5],
      ["1.20", 1.2],
      ["1.000.000,00", 1000000],
      ["R$ 1.200,50", 1200.5],
      ["1500", 1500],
      [1500, 1500],
    ])("parses valid positive amount %j to %s", (input, expected) => {
      expect(parseBrlAmount(input)).toBe(expected);
    });

    it.each([
      "0",
      "-10",
      "0,00",
      "-10,50",
      "1.20,50",
      "12.34,56",
      "1.2.3",
      "12..3",
      "1,2,3",
      "abc",
      "",
      "   ",
      null,
      undefined,
      NaN,
      Infinity,
      true,
    ])("returns null for invalid or non-positive input %j by default", (input) => {
      expect(parseBrlAmount(input)).toBeNull();
    });

    it("supports allowZero and allowNegative options", () => {
      expect(parseBrlAmount("0", { allowZero: true })).toBe(0);
      expect(parseBrlAmount("0,00", { allowZero: true })).toBe(0);
      expect(parseBrlAmount("-10", { allowZero: true })).toBeNull();

      expect(parseBrlAmount("-10", { allowNegative: true })).toBe(-10);
      expect(parseBrlAmount("-1.200,50", { allowNegative: true })).toBe(-1200.5);
      expect(parseBrlAmount("0", { allowNegative: true })).toBeNull();
      expect(parseBrlAmount("0", { allowZero: true, allowNegative: true })).toBe(0);
    });
  });

  describe("tokenStorage", () => {
    it("reads, writes, and clears valid JSON tokens", () => {
      expect(getStoredToken()).toBeNull();

      setStoredToken("jwt-abc");
      expect(localStorage.getItem("token")).toBe(JSON.stringify("jwt-abc"));
      expect(getStoredToken()).toBe("jwt-abc");

      clearStoredToken();
      expect(localStorage.getItem("token")).toBeNull();
      expect(getStoredToken()).toBeNull();
    });

    it("handles malformed JSON and removes corrupted token", () => {
      localStorage.setItem("token", "{corrupted");
      expect(getStoredToken()).toBeNull();
      expect(localStorage.getItem("token")).toBeNull();
    });

    it.each([
      JSON.stringify({ id: 1 }),
      "123",
      "true",
      "null",
      JSON.stringify(""),
    ])("rejects non-string or empty JSON token %s and clears storage", (rawValue) => {
      localStorage.setItem("token", rawValue);
      expect(getStoredToken()).toBeNull();
      expect(localStorage.getItem("token")).toBeNull();
    });

    it("ignores invalid values passed to setStoredToken", () => {
      setStoredToken("");
      setStoredToken(null);
      setStoredToken(123);
      expect(localStorage.getItem("token")).toBeNull();
    });
  });

  describe("Malformed localStorage token handling across pages", () => {
    it("redirects ExpensesPage to /login without crashing on malformed token", async () => {
      localStorage.setItem("token", "{corrupted");

      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <Routes>
            <Route path="/expenses" element={<ExpensesPage />} />
            <Route path="/login" element={<div>Login Page Redirect</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Page Redirect")).toBeInTheDocument();
      expect(localStorage.getItem("token")).toBeNull();
      expect(txRequests.getAmountsPerCategory).not.toHaveBeenCalled();
    });

    it("redirects TransactionsPerCategoryPage to /login without crashing on malformed or missing token", async () => {
      localStorage.setItem("token", "{corrupted");

      const { unmount } = render(
        <MemoryRouter initialEntries={["/expenses/cat-food?month=12&year=2026"]}>
          <Routes>
            <Route path="/expenses/:category" element={<TransactionsPerCategoryPage />} />
            <Route path="/login" element={<div>Login Page Redirect</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Page Redirect")).toBeInTheDocument();
      expect(localStorage.getItem("token")).toBeNull();
      expect(txRequests.getTransactionsPerCategory).not.toHaveBeenCalled();
      unmount();

      localStorage.clear();
      render(
        <MemoryRouter initialEntries={["/expenses/custos-fixos?month=12&year=2026"]}>
          <Routes>
            <Route path="/expenses/:category" element={<TransactionsPerCategoryPage />} />
            <Route path="/login" element={<div>Login Page Redirect</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Page Redirect")).toBeInTheDocument();
    });

    it("redirects AccountsPage to /login without crashing on malformed token", async () => {
      localStorage.setItem("token", "{corrupted");

      render(
        <MemoryRouter initialEntries={["/accounts"]}>
          <Routes>
            <Route path="/accounts" element={<AccountsPage />} />
            <Route path="/login" element={<div>Login Page Redirect</div>} />
          </Routes>
        </MemoryRouter>
      );

      expect(await screen.findByText("Login Page Redirect")).toBeInTheDocument();
      expect(localStorage.getItem("token")).toBeNull();
      expect(axios.get).not.toHaveBeenCalled();
    });

    it("renders LoginPage normally without crashing on malformed token", () => {
      localStorage.setItem("token", "{corrupted");

      render(
        <MemoryRouter initialEntries={["/login"]}>
          <LoginPage />
        </MemoryRouter>
      );

      expect(screen.getByPlaceholderText(/e-mail/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /entrar/i })).toBeInTheDocument();
      expect(userRequests.logInWithToken).not.toHaveBeenCalled();
      expect(localStorage.getItem("token")).toBeNull();
    });
  });

  describe("ErrorBoundary", () => {
    const originalLocation = window.location;

    afterEach(() => {
      Object.defineProperty(window, "location", {
        value: originalLocation,
        configurable: true,
      });
      vi.restoreAllMocks();
    });

    it("renders children when there is no error", () => {
      render(
        <ErrorBoundary>
          <div>Conteúdo saudável</div>
        </ErrorBoundary>
      );

      expect(screen.getByText("Conteúdo saudável")).toBeInTheDocument();
    });

    it("catches a throwing child component and renders fallback UI with reload button", () => {
      vi.spyOn(console, "error").mockImplementation(() => {});
      const reloadMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { ...originalLocation, reload: reloadMock },
        configurable: true,
      });

      const BrokenComponent = () => {
        throw new Error("Render crash");
      };

      render(
        <ErrorBoundary>
          <BrokenComponent />
        </ErrorBoundary>
      );

      const reloadButton = screen.getByRole("button", { name: /recarregar página/i });
      expect(reloadButton).toBeInTheDocument();

      fireEvent.click(reloadButton);
      expect(reloadMock).toHaveBeenCalledTimes(1);
    });
  });
});
