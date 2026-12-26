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
  const response = await axios.delete(
    `${BASE_URL}/fixed_transactions/${id}${query}`,
    config
  );
  return response.data;
};

export const getTransactions = async (config, month, year) => {
  const params = new URLSearchParams();
  if (month) params.set("month", String(month));
  if (year) params.set("year", String(year));
  const query = params.toString() ? `?${params.toString()}` : "";
  const response = await axios.get(`${BASE_URL}/transactions${query}`, config);
  return response.data;
};

export const getPendingTransactionsSummary = async (config) => {
  try {
    const response = await axios.get(
      `${BASE_URL}/transactions/pending/summary`,
      config
    );
    return response.data;
  } catch {
    return null;
  }
};

export const getPendingTransactions = async (config) => {
  const response = await axios.get(`${BASE_URL}/transactions/pending`, config);
  return response.data;
};

export const syncPendingTransactions = async (config) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/pending/sync`,
    {},
    config
  );
  return response.data;
};

export const approvePendingTransaction = async (config, pendingId, body) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/pending/${pendingId}/approve`,
    body,
    config
  );
  return response.data;
};

export const ignorePendingTransactions = async (config, pendingIds) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/pending/ignore`,
    { pending_ids: pendingIds },
    config
  );
  return response.data;
};

export const bundlePendingTransactions = async (config, body) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/pending/bundle`,
    body,
    config
  );
  return response.data;
};

export const attachPendingTransactions = async (config, body) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/pending/attach`,
    body,
    config
  );
  return response.data;
};

export const getTransactionItems = async (config, transactionId) => {
  const response = await axios.get(
    `${BASE_URL}/transactions/${transactionId}/items`,
    config
  );
  return response.data;
};

export const addTransactionItem = async (config, transactionId, body) => {
  const response = await axios.post(
    `${BASE_URL}/transactions/${transactionId}/items`,
    body,
    config
  );
  return response.data;
};

export const deleteTransactionItem = async (config, transactionId, itemId) => {
  const response = await axios.delete(
    `${BASE_URL}/transactions/${transactionId}/items/${itemId}`,
    config
  );
  return response.data;
};
