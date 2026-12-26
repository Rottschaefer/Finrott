import axios from "axios";
import { BASE_URL } from "../constants.js";
import { getStoredToken, setStoredToken } from "../utils/tokenStorage.js";
import {
  clearFinancialCaches,
  getUserCacheScope,
} from "../utils/expenseCache.js";
const path = `${BASE_URL}/users`;

export const formatAuthError = (error, context = "login") => {
  const response = error?.response;
  if (response) {
    const { status, data } = response;
    if (status === 429) {
      return "Muitas tentativas seguidas. Aguarde um momento e tente novamente.";
    }
    if (status === 401) {
      if (context === "token") {
        return "Sua sessão expirou. Faça login novamente.";
      }
      if (context === "login") {
        return "E-mail ou senha incorretos.";
      }
      return "Não autorizado. Verifique suas credenciais.";
    }
    if (status === 422) {
      if (typeof data === "string" && data.trim()) {
        return data.trim();
      }
      const detail = data?.detail;
      if (typeof detail === "string" && detail.trim()) {
        return detail.trim();
      }
      if (Array.isArray(detail) && detail.length > 0) {
        if (typeof detail[0] === "string") {
          return detail.join(" ");
        }
        const first = detail[0];
        const msg = String(first?.msg || "");
        const loc = Array.isArray(first?.loc) ? first.loc.map(String) : [];
        if (msg.includes("mínimo 8 caracteres") || loc.includes("password")) {
          return "A senha deve ter no mínimo 8 caracteres.";
        }
        if (loc.includes("email")) {
          return "Formato de e-mail inválido.";
        }
        if (loc.includes("name")) {
          return "O seu nome precisa ter no mínimo 2 caracteres.";
        }
      }
      return "Verifique os dados informados e tente novamente.";
    }
    if (status >= 500) {
      return "Serviço temporariamente indisponível. Tente novamente em instantes.";
    }
    if (typeof data === "string" && data.trim()) {
      return data.trim();
    }
  }

  if (
    error?.code === "ERR_NETWORK" ||
    (error?.request && !error?.response)
  ) {
    return "Não foi possível conectar ao servidor. Verifique sua conexão e tente novamente.";
  }

  if (context === "token") {
    return "Sua sessão expirou. Faça login novamente.";
  }
  if (context === "signup") {
    return "Erro ao realizar cadastro. Tente novamente.";
  }
  return "Erro ao fazer login. Tente novamente.";
};

export const signUp = async (body) => {
  let output;
  await axios
    .post(`${path}`, body)
    .then((response) => {
      if (response.data.token) {
        clearFinancialCaches();
        setStoredToken(response.data.token);
        output = response;
      }
    })
    .catch((error) => {
      throw new Error(formatAuthError(error, "signup"));
    });

  return output;
};

export const logIn = async (body) => {
  let output;
  await axios
    .post(`${BASE_URL}/auth/login`, body)
    .then((response) => {
      if (response.data.token) {
        clearFinancialCaches();
        setStoredToken(response.data.token);
      }

      output = response.data;
    })
    .catch((error) => {
      throw new Error(formatAuthError(error, "login"));
    });

  return output;
};

export const logInWithToken = async (config) => {
  let output;
  await axios
    .post(`${BASE_URL}/auth/login`, {}, config)
    .then((response) => {
      if (response.data.token) {
        const previousToken = getStoredToken();
        if (
          getUserCacheScope(previousToken) !==
          getUserCacheScope(response.data.token)
        ) {
          clearFinancialCaches();
        }
        setStoredToken(response.data.token);
      }

      output = response.data;
    })
    .catch((error) => {
      throw new Error(formatAuthError(error, "token"));
    });

  return output;
};
