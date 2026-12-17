import axios from "axios";
import { BASE_URL } from "../constants";

export const getAmountsPerCategory = async (config, monthPage, yearPage) => {
  let output;
  await axios
    .get(
      `${BASE_URL}/categories/transactions?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      output = response.data.amountsPerCategory;
    })
    .catch(() => {});

  return output;
};

export const getTransactionsPerCategory = async (
  config,
  monthPage,
  yearPage,
  categoryId
) => {
  let output;
  await axios
    .get(
      `${BASE_URL}/categories/transactions/${categoryId}?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      output = response.data.transactionsPerCategory;
    })
    .catch(() => {});

  return output;
};

export const addTransaction = async (config, body) => {
  const response = await axios.post(`${BASE_URL}/transactions/`, body, config);
  return response.data?.transactionsPerCategory ?? response.data;
};

export const updateTransaction = async (config, body, id) => {
  const response = await axios.put(
    `${BASE_URL}/transactions/${id}`,
    body,
    config
  );
  return response.data;
};

export const deleteTransaction = async (config, id) => {
  const response = await axios.delete(
    `${BASE_URL}/transactions/${id}`,
    config
  );
  return response.data;
};

export const getFixedTransactionsAmount = async (
  config,
  monthPage,
  yearPage
) => {
  let output;
  await axios
    .get(
      `${BASE_URL}/categories/fixed_transactions?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      output = response.data.total_amount;
    })
    .catch(() => {});

  return output;
};

export const getFixedTransactions = async (config, monthPage, yearPage) => {
  console.log("searching");
  let output;
  const query =
    monthPage && yearPage ? `?month=${monthPage}&year=${yearPage}` : "";
  await axios
    .get(`${BASE_URL}/fixed_transactions${query}`, config)
    .then((response) => {
      output = response.data;
    })
    .catch(() => {});

  return output;
};

export const updateFixedTransaction = async (config, body, id) => {
  const response = await axios.put(
    `${BASE_URL}/fixed_transactions/${id}`,
    body,
    config
  );
  return response.data;
};

export const addFixedTransaction = async (config, body) => {
  const response = await axios.post(
    `${BASE_URL}/fixed_transactions/`,
    body,
    config
  );
  return response.data;
};

export const deleteFixedTransaction = async (config, id, options = {}) => {
  console.log("deleting");
  const params = new URLSearchParams();
  if (options?.scope) {
    params.set("scope", options.scope);
  }
  if (options?.month !== undefined && options?.month !== null) {
    params.set("month", String(options.month));
  }
  if (options?.year !== undefined && options?.year !== null) {
    params.set("year", String(options.year));
  }
  const query = params.toString() ? `?${params.toString()}` : "";
  try {
    const response = await axios.delete(
      `${BASE_URL}/fixed_transactions/${id}${query}`,
      config
    );
    return response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
};
