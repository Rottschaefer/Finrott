import axios from "axios";
import { BASE_URL } from "../constants";

export const getAmountsPerCategory = async (config, monthPage, yearPage) => {
  console.log("searching");

  let output;
  await axios
    .get(
      `${BASE_URL}/categories/transactions?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      output = response.data.amountsPerCategory;
    })
    .catch((error) => {
      console.log(error.response);
    });

  return output;
};

export const getTransactionsPerCategory = async (
  config,
  monthPage,
  yearPage,
  categoryId
) => {
  console.log("searching");
  console.log(categoryId);
  let output;
  await axios
    .get(
      `${BASE_URL}/categories/transactions/${categoryId}?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      console.log(response.data);
      output = response.data.transactionsPerCategory;
    })
    .catch((error) => {
      console.log(error.response);
    });

  return output;
};

export const addTransaction = async (config, body) => {
  console.log("creating");
  console.log(body);
  try {
    const response = await axios.post(`${BASE_URL}/transactions/`, body, config);
    return response.data?.transactionsPerCategory ?? response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
};

export const updateTransaction = async (config, body, id) => {
  console.log("updating");
  console.log(body);
  try {
    const response = await axios.put(
      `${BASE_URL}/transactions/${id}`,
      body,
      config
    );
    return response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
};

export const deleteTransaction = async (config, id) => {
  console.log("deleting");
  try {
    const response = await axios.delete(
      `${BASE_URL}/transactions/${id}`,
      config
    );
    return response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
};

export const getFixedTransactionsAmount = async (
  config,
  monthPage,
  yearPage
) => {
  console.log("searching");
  let output;
  await axios
    .get(
      `${BASE_URL}/categories/fixed_transactions?month=${monthPage}&year=${yearPage}`,
      config
    )
    .then((response) => {
      output = response.data.total_amount;
      console.log(response.data.total_amount);
    })
    .catch((error) => {
      console.log(error.response);
    });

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
      console.log(response.data);
      output = response.data;
    })
    .catch((error) => {
      console.log(error.response);
    });

  return output;
};

export const updateFixedTransaction = async (config, body, id) => {
  console.log("updating");
  try {
    const response = await axios.put(
      `${BASE_URL}/fixed_transactions/${id}`,
      body,
      config
    );
    return response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
};

export const addFixedTransaction = async (config, body) => {
  console.log("creating");
  try {
    const response = await axios.post(
      `${BASE_URL}/fixed_transactions/`,
      body,
      config
    );
    return response.data;
  } catch (error) {
    console.log(error?.response);
    throw error;
  }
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
