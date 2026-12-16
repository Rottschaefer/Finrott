import axios from "axios";
import { BASE_URL } from "../constants.js";
import { setStoredToken } from "../utils/tokenStorage.js";
const path = `${BASE_URL}/users`;

export const signUp = async (body) => {
  let output;
  await axios
    .post(`${path}`, body)
    .then((response) => {
      if (response.data.token) {
        setStoredToken(response.data.token);
        output = response;
      }
    })
    .catch((error) => {
      const detail = error?.response?.data ?? error?.message ?? error;
      console.log(detail);
      throw new Error(detail);
    });

  return output;
};

export const logIn = async (body) => {
  let output;
  await axios
    .post(`${BASE_URL}/auth/login`, body)
    .then((response) => {
      console.log(response);
      if (response.data.token) {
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
        setStoredToken(response.data.token);
      }

      output = response.data;
    })
    .catch((error) => {
      throw new Error(error);
    });

  return output;
};

// export const getUsers = async () => {
//   let output;
//   await axios
//     .get(path)
//     .then((response) => {
//       output = response.data;
//     })
//     .catch((error) => {
//       console.log(error.response);
//     });

//   return output;
// };
