import axios from "axios";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { signUp, logIn, logInWithToken, formatAuthError } from "../Requests/userRequests";
import {
  getAmountsPerCategory,
  getTransactionsPerCategory,
  addTransaction,
  updateTransaction,
  deleteTransaction,
  getFixedTransactionsAmount,
  getFixedTransactions,
  updateFixedTransaction,
  addFixedTransaction,
  deleteFixedTransaction,
} from "../Requests/transactionsRequests";
import {
  goToSignUpPage,
  goToLogInPage,
  goToSummaryPage,
  goToCommentsPage,
  goToPage,
} from "../Routes/Coordinator";
import { getCategoryMeta } from "../Assets/categoriesIcons";

vi.mock("axios");

describe("Requests, Coordinator and Category Helpers", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    vi.spyOn(console, "log").mockImplementation(() => {});
  });

  describe("userRequests", () => {
    it("signUp stores token on success and throws friendly errors on failure", async () => {
      axios.post.mockResolvedValueOnce({ data: { token: "jwt-signup", name: "Edu" } });

      const res = await signUp({ user: { name: "Edu", email: "edu@test.com", password: "password123" } });
      expect(res.data.token).toBe("jwt-signup");
      expect(JSON.parse(localStorage.getItem("token"))).toBe("jwt-signup");

      axios.post.mockRejectedValueOnce({ response: { status: 422, data: { detail: ["Email já está em uso"] } } });
      await expect(signUp({ user: {} })).rejects.toThrow("Email já está em uso");

      axios.post.mockRejectedValueOnce({
        response: {
          status: 422,
          data: { detail: [{ loc: ["body", "password"], msg: "Value error, A senha deve ter no mínimo 8 caracteres." }] },
        },
      });
      await expect(signUp({ user: {} })).rejects.toThrow("A senha deve ter no mínimo 8 caracteres.");
    });

    it("logIn stores token on success and maps 401/429/network errors without leaking AxiosError", async () => {
      axios.post.mockResolvedValueOnce({ data: { token: "jwt-login", id: 1 } });

      const data = await logIn({ auth: { email: "edu@test.com", password: "password123" } });
      expect(data.token).toBe("jwt-login");
      expect(JSON.parse(localStorage.getItem("token"))).toBe("jwt-login");

      axios.post.mockRejectedValueOnce({
        message: "AxiosError: Request failed with status code 401",
        response: { status: 401, data: { detail: { message: "Incorrect email or password" } } },
      });
      await expect(logIn({ auth: {} })).rejects.toThrow("E-mail ou senha incorretos.");

      axios.post.mockRejectedValueOnce({
        response: { status: 429, data: { detail: "Too many requests" } },
      });
      await expect(logIn({ auth: {} })).rejects.toThrow(
        "Muitas tentativas seguidas. Aguarde um momento e tente novamente."
      );

      axios.post.mockRejectedValueOnce({
        code: "ERR_NETWORK",
        message: "Network Error",
      });
      await expect(logIn({ auth: {} })).rejects.toThrow(
        "Não foi possível conectar ao servidor. Verifique sua conexão e tente novamente."
      );
    });

    it("logInWithToken refreshes token on success and maps errors on failure", async () => {
      axios.post.mockResolvedValueOnce({ data: { token: "jwt-refreshed" } });

      const data = await logInWithToken({ headers: { Authorization: "old-jwt" } });
      expect(data.token).toBe("jwt-refreshed");
      expect(JSON.parse(localStorage.getItem("token"))).toBe("jwt-refreshed");

      axios.post.mockRejectedValueOnce({ response: { status: 401 } });
      await expect(logInWithToken({})).rejects.toThrow("Sua sessão expirou. Faça login novamente.");
    });

    it("formatAuthError maps 422 email/name, 5xx, and fallback messages", () => {
      expect(
        formatAuthError({ response: { status: 422, data: { detail: [{ loc: ["body", "email"], msg: "invalid" }] } } }, "signup")
      ).toBe("Formato de e-mail inválido.");
      expect(
        formatAuthError({ response: { status: 422, data: { detail: [{ loc: ["body", "name"], msg: "too short" }] } } }, "signup")
      ).toBe("O seu nome precisa ter no mínimo 2 caracteres.");
      expect(
        formatAuthError({ response: { status: 503, data: {} } }, "login")
      ).toBe("Serviço temporariamente indisponível. Tente novamente em instantes.");
      expect(formatAuthError(new Error("AxiosError: boom"), "signup")).toBe(
        "Erro ao realizar cadastro. Tente novamente."
      );
      expect(formatAuthError(new Error("AxiosError: boom"), "login")).toBe(
        "Erro ao fazer login. Tente novamente."
      );
    });
  });

  describe("transactionsRequests", () => {
    const config = { headers: { Authorization: "jwt-token" } };

    it("handles variable transaction endpoints (success and error)", async () => {
      axios.get.mockResolvedValueOnce({ data: { amountsPerCategory: [{ category: "Food", total_amount: 100 }] } });
      expect(await getAmountsPerCategory(config, 12, 2026)).toHaveLength(1);

      axios.get.mockRejectedValueOnce({ response: { status: 500 } });
      expect(await getAmountsPerCategory(config, 12, 2026)).toBeUndefined();

      axios.get.mockResolvedValueOnce({ data: { transactionsPerCategory: [{ id: 1 }] } });
      expect(await getTransactionsPerCategory(config, 12, 2026, "cat-1")).toEqual([{ id: 1 }]);

      axios.get.mockRejectedValueOnce({ response: { status: 500 } });
      expect(await getTransactionsPerCategory(config, 12, 2026, "cat-1")).toBeUndefined();

      axios.post.mockResolvedValueOnce({ data: { transactionsPerCategory: [{ id: 2 }] } });
      expect(await addTransaction(config, { transactions: [] })).toEqual([{ id: 2 }]);

      axios.post.mockRejectedValueOnce({ response: { status: 422 } });
      await expect(addTransaction(config, {})).rejects.toBeDefined();

      axios.put.mockResolvedValueOnce({ data: { id: 2, amount: 50 } });
      expect(await updateTransaction(config, { amount: 50 }, 2)).toEqual({ id: 2, amount: 50 });

      axios.put.mockRejectedValueOnce({ response: { status: 404 } });
      await expect(updateTransaction(config, {}, 2)).rejects.toBeDefined();

      axios.delete.mockResolvedValueOnce({ data: { ok: true } });
      expect(await deleteTransaction(config, 2)).toEqual({ ok: true });

      axios.delete.mockRejectedValueOnce({ response: { status: 404 } });
      await expect(deleteTransaction(config, 2)).rejects.toBeDefined();
    });

    it("handles fixed transaction endpoints (success and error)", async () => {
      axios.get.mockResolvedValueOnce({ data: { total_amount: 1200 } });
      expect(await getFixedTransactionsAmount(config, 12, 2026)).toBe(1200);

      axios.get.mockRejectedValueOnce({ response: { status: 500 } });
      expect(await getFixedTransactionsAmount(config, 12, 2026)).toBeUndefined();

      axios.get.mockResolvedValueOnce({ data: [{ id: 10, description: "Aluguel" }] });
      expect(await getFixedTransactions(config, 12, 2026)).toEqual([{ id: 10, description: "Aluguel" }]);
      expect(axios.get).toHaveBeenLastCalledWith(
        expect.stringContaining("/fixed_transactions?month=12&year=2026"),
        config
      );

      axios.get.mockRejectedValueOnce({ response: { status: 500 } });
      expect(await getFixedTransactions(config)).toBeUndefined();

      axios.put.mockResolvedValueOnce({ data: { id: 10, amount: 1500 } });
      expect(await updateFixedTransaction(config, { amount: 1500 }, 10)).toEqual({ id: 10, amount: 1500 });

      axios.put.mockRejectedValueOnce({ response: { status: 404 } });
      await expect(updateFixedTransaction(config, {}, 10)).rejects.toBeDefined();

      axios.post.mockResolvedValueOnce({ data: { id: 11 } });
      expect(await addFixedTransaction(config, { description: "Internet" })).toEqual({ id: 11 });

      axios.post.mockRejectedValueOnce({ response: { status: 422 } });
      await expect(addFixedTransaction(config, {})).rejects.toBeDefined();

      axios.delete.mockResolvedValueOnce({ data: "" });
      expect(await deleteFixedTransaction(config, 11)).toBe("");

      axios.delete.mockResolvedValueOnce({ data: "" });
      expect(
        await deleteFixedTransaction(config, 11, {
          scope: "from_this_month",
          month: 12,
          year: 2026,
        })
      ).toBe("");
      expect(axios.delete).toHaveBeenLastCalledWith(
        expect.stringContaining("/fixed_transactions/11?scope=from_this_month&month=12&year=2026"),
        config
      );

      axios.delete.mockRejectedValueOnce({ response: { status: 404 } });
      await expect(deleteFixedTransaction(config, 11)).rejects.toBeDefined();
    });
  });

  describe("Coordinator and categoriesIcons", () => {
    it("calls navigate with expected routes", () => {
      const navigate = vi.fn();
      goToSignUpPage(navigate);
      goToLogInPage(navigate);
      goToSummaryPage(navigate, 1);
      goToCommentsPage(navigate, 42);
      goToPage(navigate, "/expenses");

      expect(navigate).toHaveBeenNthCalledWith(1, "/signup");
      expect(navigate).toHaveBeenNthCalledWith(2, "/login");
      expect(navigate).toHaveBeenNthCalledWith(3, "/summary");
      expect(navigate).toHaveBeenNthCalledWith(4, "/feed/42");
      expect(navigate).toHaveBeenNthCalledWith(5, "/expenses");
    });

    it("resolves known and fallback category icons", () => {
      const known = getCategoryMeta("Transporte");
      const fallback = getCategoryMeta("Categoria Inexistente");
      const empty = getCategoryMeta("");

      expect(known.svg).toBeDefined();
      expect(fallback.svg).toBeDefined();
      expect(empty.svg).toBeDefined();
    });
  });
});
