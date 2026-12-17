import axios from "axios";
import { BASE_URL } from "../constants.js";
import { getStoredToken, setStoredToken } from "../utils/tokenStorage.js";
import {
  clearFinancialCaches,
  getUserCacheScope,
} from "../utils/expenseCache.js";
const path = `${BASE_URL}/users`;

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
      const detail = error?.response?.data ?? error?.message ?? error;
      throw new Error(detail);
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
      throw new Error(error);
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
      throw new Error(error);
    });

  return output;
};
