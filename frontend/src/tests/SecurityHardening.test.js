import fs from "node:fs";
import path from "node:path";
import React from "react";
import axios from "axios";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import App from "../App";
import { ExpensesPage } from "../Pages/ExpensesPage/ExpensesPage";
import { TransactionsPerCategoryPage } from "../Pages/TransactionsPerCategoryPage/TransactionsPerCategoryPage";
import { LoginPage } from "../Pages/LoginPage/LoginPage";
import {
  CACHE_PREFIX,
  clearFinancialCaches,
  clearSessionStorage,
  decodeJwtSubject,
  getCachedCategoryTransactions,
  getCachedExpenses,
  getCategoryTransactionsCacheKey,
  getExpensesCacheKey,
  getUserCacheScope,
  setCachedCategoryTransactions,
  setCachedExpenses,
} from "../utils/expenseCache";
import {
  handleUnauthorizedResponse,
  resetAuthInterceptorForTests,
  setUnauthorizedNavigateHandler,
  setupAuthInterceptor,
} from "../Requests/httpInterceptors";
import { logIn, logInWithToken, signUp } from "../Requests/userRequests";
import * as txRequests from "../Requests/transactionsRequests";

function makeJwt(payload) {
  const encodeBase64Url = (obj) => {
    const json = JSON.stringify(obj);
    return btoa(json).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };
  return `${encodeBase64Url({ alg: "HS256", typ: "JWT" })}.${encodeBase64Url(payload)}.sig`;
}

describe("Issue #61 Security Hardening", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
    resetAuthInterceptorForTests();
  });

  afterEach(() => {
    resetAuthInterceptorForTests();
    vi.restoreAllMocks();
  });

  describe("vercel.json HTTP security headers", () => {
    it("configures strict CSP, security headers, and preserves SPA rewrite", () => {
      const vercelPath = path.resolve(process.cwd(), "vercel.json");
      const config = JSON.parse(fs.readFileSync(vercelPath, "utf-8"));

      expect(config.rewrites).toEqual([
        { source: "/(.*)", destination: "/index.html" },
      ]);

      const globalHeaderRule = config.headers.find((h) => h.source === "/(.*)");
      expect(globalHeaderRule).toBeDefined();

      const headerMap = Object.fromEntries(
        globalHeaderRule.headers.map((item) => [item.key, item.value])
      );

      expect(headerMap["X-Frame-Options"]).toBe("DENY");
      expect(headerMap["X-Content-Type-Options"]).toBe("nosniff");
      expect(headerMap["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
      expect(headerMap["Permissions-Policy"]).toBe(
        "camera=(), microphone=(), geolocation=(), payment=()"
      );

      const csp = headerMap["Content-Security-Policy"];
      expect(csp).toContain("default-src 'self'");
      expect(csp).toContain("script-src 'self'");
      expect(csp).toContain("style-src 'self' 'unsafe-inline' https://fonts.googleapis.com");
      expect(csp).toContain("font-src 'self' https://fonts.gstatic.com");
      expect(csp).toContain(
        "connect-src 'self' https://finrott-backend-rails-0065747041b6.herokuapp.com"
      );
      expect(csp).toContain("frame-ancestors 'none'");
      expect(csp).toContain("object-src 'none'");
    });
  });

  describe("User-scoped localStorage cache isolation", () => {
    it("derives distinct opaque cache keys per user and cleans legacy/namespaced caches", () => {
      const aliceJwt = makeJwt({ sub: "Alice@Test.com", exp: 9999999999 });
      const aliceJwtRefreshed = makeJwt({ sub: "alice@test.com", exp: 99999999999 });
      const bobJwt = makeJwt({ sub: "bob@test.com", exp: 9999999999 });
      const legacyRailsJwt = makeJwt("carol@test.com");

      expect(decodeJwtSubject(aliceJwt)).toBe("alice@test.com");
      expect(decodeJwtSubject(legacyRailsJwt)).toBe("carol@test.com");
      expect(decodeJwtSubject("opaque-token")).toBeNull();
      expect(decodeJwtSubject(null)).toBeNull();

      expect(getUserCacheScope(aliceJwt)).toBe(getUserCacheScope(aliceJwtRefreshed));
      expect(getUserCacheScope(aliceJwt)).not.toBe(getUserCacheScope(bobJwt));
      expect(getUserCacheScope(aliceJwt)).not.toBe(getUserCacheScope("opaque-token"));
      expect(getUserCacheScope("")).toBeNull();

      const aliceKey = getExpensesCacheKey(aliceJwt, 12, 2026);
      const bobKey = getExpensesCacheKey(bobJwt, 12, 2026);
      expect(aliceKey).not.toBe(bobKey);
      expect(aliceKey.startsWith(CACHE_PREFIX)).toBe(true);
      expect(aliceKey).not.toContain("alice");
      expect(aliceKey).not.toContain(aliceJwt);

      const catKey = getCategoryTransactionsCacheKey(aliceJwt, 12, 2026, "cat-food");
      expect(catKey.startsWith(CACHE_PREFIX)).toBe(true);

      localStorage.setItem("12-2026", JSON.stringify({ numericTotal: 999 }));
      localStorage.setItem("12--2026--cat-food", JSON.stringify({ transactionsPerCategory: [] }));
      localStorage.setItem("unrelated-preference", "dark");
      setCachedExpenses(aliceJwt, 12, 2026, { numericTotal: 150 });
      setCachedCategoryTransactions(aliceJwt, 12, 2026, "cat-food", {
        transactionsPerCategory: [{ id: 1 }],
      });

      expect(getCachedExpenses(aliceJwt, 12, 2026)).toEqual({ numericTotal: 150 });
      expect(getCachedExpenses(bobJwt, 12, 2026)).toBeNull();
      expect(getCachedCategoryTransactions(aliceJwt, 12, 2026, "cat-food")).toEqual({
        transactionsPerCategory: [{ id: 1 }],
      });
      expect(getCachedCategoryTransactions(bobJwt, 12, 2026, "cat-food")).toBeNull();

      clearFinancialCaches();
      expect(localStorage.getItem("12-2026")).toBeNull();
      expect(localStorage.getItem("12--2026--cat-food")).toBeNull();
      expect(localStorage.getItem(aliceKey)).toBeNull();
      expect(localStorage.getItem(catKey)).toBeNull();
      expect(localStorage.getItem("unrelated-preference")).toBe("dark");
    });

    it("prevents cross-user cache flash on ExpensesPage and TransactionsPerCategoryPage", async () => {
      const aliceToken = makeJwt({ sub: "alice@finrott.com" });
      const bobToken = makeJwt({ sub: "bob@finrott.com" });
      const now = new Date();
      const month = now.getMonth() + 1;
      const year = now.getFullYear();

      // Seed Alice's scoped cache and a legacy unscoped cache
      setCachedExpenses(aliceToken, month, year, {
        amountsPerCategory: [
          { category_id: "cat-food", category: "Alimentação", total_amount: 9999 },
        ],
        fixedTransactionsAmount: 0,
        totalMonthAmount: "R$ 9.999,00",
        numericTotal: 9999,
      });
      localStorage.setItem(
        `${month}-${year}`,
        JSON.stringify({
          amountsPerCategory: [],
          fixedTransactionsAmount: 0,
          totalMonthAmount: "R$ 8.888,00",
          numericTotal: 8888,
        })
      );

      // Bob logs in with a fresh account
      localStorage.setItem("token", JSON.stringify(bobToken));
      vi.spyOn(txRequests, "getAmountsPerCategory").mockResolvedValueOnce([]);
      vi.spyOn(txRequests, "getFixedTransactionsAmount").mockResolvedValueOnce(0);

      render(
        <MemoryRouter initialEntries={["/expenses"]}>
          <ExpensesPage />
        </MemoryRouter>
      );

      expect(await screen.findByText(/Total gasto em/i)).toBeInTheDocument();
      expect(screen.queryByText(/9\.999,00/)).not.toBeInTheDocument();
      expect(screen.queryByText(/8\.888,00/)).not.toBeInTheDocument();

      // Seed category cache for Alice and verify Bob does not see it
      setCachedCategoryTransactions(aliceToken, 12, 2026, "cat-food", {
        transactionsPerCategory: [
          { id: 99, description: "Segredo da Alice", amount: 500, category: "Alimentação", date: "2026-12-10" },
        ],
      });
      vi.spyOn(txRequests, "getTransactionsPerCategory").mockResolvedValueOnce([]);

      render(
        <MemoryRouter initialEntries={["/expenses/cat-food?month=12&year=2026"]}>
          <TransactionsPerCategoryPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Nenhuma transação nesta categoria")).toBeInTheDocument();
      expect(screen.queryByText("Segredo da Alice")).not.toBeInTheDocument();
    });

    it("clears existing financial caches on logIn, signUp, and cross-user logInWithToken", async () => {
      const aliceToken = makeJwt({ sub: "alice@finrott.com" });
      const bobToken = makeJwt({ sub: "bob@finrott.com" });

      setCachedExpenses(aliceToken, 12, 2026, { numericTotal: 500 });
      localStorage.setItem("12-2026", JSON.stringify({ numericTotal: 500 }));

      vi.spyOn(axios, "post").mockResolvedValueOnce({
        data: { id: 2, name: "Bob", email: "bob@finrott.com", token: bobToken },
      });

      await logIn({ auth: { email: "bob@finrott.com", password: "123" } });
      expect(getCachedExpenses(aliceToken, 12, 2026)).toBeNull();
      expect(localStorage.getItem("12-2026")).toBeNull();

      setCachedExpenses(bobToken, 12, 2026, { numericTotal: 300 });
      vi.spyOn(axios, "post").mockResolvedValueOnce({
        data: { id: 3, name: "Carol", email: "carol@finrott.com", token: aliceToken },
      });

      await signUp({ user: { name: "Carol", email: "carol@finrott.com", password: "123" } });
      expect(getCachedExpenses(bobToken, 12, 2026)).toBeNull();

      localStorage.setItem("token", JSON.stringify(aliceToken));
      setCachedExpenses(aliceToken, 12, 2026, { numericTotal: 700 });
      vi.spyOn(axios, "post").mockResolvedValueOnce({
        data: { id: 2, name: "Bob", email: "bob@finrott.com", token: bobToken },
      });

      await logInWithToken({ headers: { Authorization: aliceToken } });
      expect(getCachedExpenses(aliceToken, 12, 2026)).toBeNull();
    });
  });

  describe("Global 401 Axios interceptor & session expiry handling", () => {
    it("clears token & cache and redirects once on authenticated 401 responses", async () => {
      const token = makeJwt({ sub: "user@finrott.com" });
      localStorage.setItem("token", JSON.stringify(token));
      setCachedExpenses(token, 12, 2026, { numericTotal: 400 });
      localStorage.setItem("12-2026", JSON.stringify({ numericTotal: 400 }));

      const navigateMock = vi.fn();
      setUnauthorizedNavigateHandler(navigateMock);

      const client = axios.create({
        adapter: async (config) => {
          const error = new Error("Unauthorized");
          error.config = config;
          error.response = { status: 401, data: { detail: "Please log in" } };
          throw error;
        },
      });
      const cleanup = setupAuthInterceptor(client);

      const results = await Promise.allSettled([
        client.get("/categories/transactions"),
        client.get("/categories/fixed_transactions"),
      ]);

      expect(results[0].status).toBe("rejected");
      expect(results[1].status).toBe("rejected");
      expect(localStorage.getItem("token")).toBeNull();
      expect(getCachedExpenses(token, 12, 2026)).toBeNull();
      expect(localStorage.getItem("12-2026")).toBeNull();
      expect(navigateMock).toHaveBeenCalledTimes(1);
      expect(navigateMock).toHaveBeenCalledWith("/login", {
        replace: true,
        state: { sessionExpired: true },
      });

      cleanup();
    });

    it("does not clear storage or redirect on credential login 401, and skips redirect on token auto-login 401", async () => {
      const token = makeJwt({ sub: "user@finrott.com" });
      localStorage.setItem("token", JSON.stringify(token));
      setCachedExpenses(token, 12, 2026, { numericTotal: 100 });

      const navigateMock = vi.fn();
      setUnauthorizedNavigateHandler(navigateMock);

      // Credential login failure should leave storage intact and not redirect
      await expect(
        handleUnauthorizedResponse({
          response: { status: 401 },
          config: {
            method: "post",
            url: "https://api.example.com/auth/login",
            data: JSON.stringify({ auth: { email: "a@b.com", password: "wrong" } }),
          },
        })
      ).rejects.toBeDefined();

      expect(localStorage.getItem("token")).not.toBeNull();
      expect(navigateMock).not.toHaveBeenCalled();

      // Token auto-login failure clears session storage silently without redirecting
      await expect(
        handleUnauthorizedResponse({
          response: { status: 401 },
          config: {
            method: "post",
            url: "https://api.example.com/auth/login/",
            data: {},
          },
        })
      ).rejects.toBeDefined();

      expect(localStorage.getItem("token")).toBeNull();
      expect(getCachedExpenses(token, 12, 2026)).toBeNull();
      expect(navigateMock).not.toHaveBeenCalled();
    });

    it("renders session expired message on LoginPage via App interceptor redirect and clears stale token on rejected auto-login", async () => {
      render(
        <MemoryRouter
          initialEntries={[{ pathname: "/login", state: { sessionExpired: true } }]}
        >
          <App />
        </MemoryRouter>
      );

      expect(
        await screen.findByText("Sua sessão expirou. Faça login novamente.")
      ).toBeInTheDocument();

      // Stale token auto-login rejection clears token so user can submit credentials right after
      const staleToken = makeJwt({ sub: "stale@finrott.com" });
      localStorage.setItem("token", JSON.stringify(staleToken));
      setCachedExpenses(staleToken, 12, 2026, { numericTotal: 50 });

      vi.spyOn(axios, "post")
        .mockRejectedValueOnce({
          response: { status: 401, data: { detail: { message: "Please log in" } } },
          config: { method: "post", url: "/auth/login", data: {} },
        })
        .mockResolvedValueOnce({
          data: { id: 1, name: "User", email: "user@finrott.com", token: makeJwt({ sub: "user@finrott.com" }) },
        });

      render(
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/expenses" element={<div>Recovered Expenses</div>} />
          </Routes>
        </MemoryRouter>
      );

      await waitFor(() => {
        expect(localStorage.getItem("token")).toBeNull();
      });

      fireEvent.change(screen.getAllByPlaceholderText(/e-mail/i)[1], {
        target: { value: "user@finrott.com" },
      });
      fireEvent.change(screen.getAllByPlaceholderText(/senha/i)[1], {
        target: { value: "secret123" },
      });
      fireEvent.click(screen.getAllByRole("button", { name: /entrar/i })[1]);

      expect(await screen.findByText("Recovered Expenses")).toBeInTheDocument();
    });

    it("clears both token and financial caches via clearSessionStorage", () => {
      const token = makeJwt({ sub: "clear@test.com" });
      localStorage.setItem("token", JSON.stringify(token));
      setCachedExpenses(token, 12, 2026, { numericTotal: 25 });

      clearSessionStorage();

      expect(localStorage.getItem("token")).toBeNull();
      expect(getCachedExpenses(token, 12, 2026)).toBeNull();
    });
  });

  describe("Zero production console.log / console.error audit", () => {
    it("contains no console.log or console.error calls in frontend/src outside tests", () => {
      const srcDir = path.resolve(process.cwd(), "src");
      const violations = [];

      function walk(dir) {
        for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
          const fullPath = path.join(dir, entry.name);
          if (entry.isDirectory()) {
            if (entry.name === "tests" || entry.name === "test-utils") continue;
            walk(fullPath);
          } else if (/\.(js|jsx|ts|tsx)$/.test(entry.name)) {
            const content = fs.readFileSync(fullPath, "utf-8");
            const lines = content.split("\n");
            lines.forEach((line, idx) => {
              const trimmed = line.trim();
              if (trimmed.startsWith("//") || trimmed.startsWith("*")) return;
              if (/console\.(log|error)\s*\(/.test(line)) {
                violations.push(`${path.relative(srcDir, fullPath)}:${idx + 1}`);
              }
            });
          }
        }
      }

      walk(srcDir);
      expect(violations).toEqual([]);
    });
  });
});
