import axios from "axios";
import { clearSessionStorage } from "../utils/expenseCache.js";

let interceptorId = null;
let navigateHandler = null;
let isHandlingUnauthorized = false;

export function setUnauthorizedNavigateHandler(handler) {
  navigateHandler = typeof handler === "function" ? handler : null;
}

function normalizeUrlPath(url) {
  if (typeof url !== "string") {
    return "";
  }
  const withoutQuery = url.split("?")[0].trim().toLowerCase();
  return withoutQuery.replace(/\/+$/, "");
}

function parseRequestData(data) {
  if (!data) {
    return null;
  }
  if (typeof data === "string") {
    try {
      return JSON.parse(data);
    } catch {
      return null;
    }
  }
  if (typeof data === "object") {
    return data;
  }
  return null;
}

function isLoginEndpointRequest(config) {
  const method = config?.method?.toLowerCase();
  if (method !== "post") {
    return false;
  }
  return normalizeUrlPath(config?.url).endsWith("/auth/login");
}

function isCredentialLoginRequest(config) {
  if (!isLoginEndpointRequest(config)) {
    return false;
  }

  const parsed = parseRequestData(config?.data);
  if (!parsed || typeof parsed !== "object") {
    return false;
  }

  const authPayload =
    parsed.auth && typeof parsed.auth === "object" ? parsed.auth : parsed;
  return Boolean(authPayload.email || authPayload.password);
}

function isTokenAutoLoginRequest(config) {
  return isLoginEndpointRequest(config) && !isCredentialLoginRequest(config);
}

export function handleUnauthorizedResponse(error) {
  if (error?.response?.status !== 401) {
    return Promise.reject(error);
  }

  if (isCredentialLoginRequest(error?.config)) {
    return Promise.reject(error);
  }

  clearSessionStorage();

  if (isTokenAutoLoginRequest(error?.config)) {
    return Promise.reject(error);
  }

  if (!isHandlingUnauthorized) {
    isHandlingUnauthorized = true;
    Promise.resolve().then(() => {
      isHandlingUnauthorized = false;
    });

    if (typeof navigateHandler === "function") {
      navigateHandler("/login", {
        replace: true,
        state: { sessionExpired: true },
      });
    } else if (
      typeof window !== "undefined" &&
      window.location?.pathname !== "/login" &&
      typeof window.location?.assign === "function"
    ) {
      window.location.assign("/login");
    }
  }

  return Promise.reject(error);
}

export function setupAuthInterceptor(axiosInstance = axios) {
  const responseInterceptors = axiosInstance?.interceptors?.response;
  if (
    !responseInterceptors ||
    typeof responseInterceptors.use !== "function"
  ) {
    return () => {};
  }

  if (
    axiosInstance === axios &&
    interceptorId !== null &&
    typeof responseInterceptors.eject === "function"
  ) {
    responseInterceptors.eject(interceptorId);
    interceptorId = null;
  }

  const id = responseInterceptors.use(
    (response) => response,
    handleUnauthorizedResponse
  );

  if (axiosInstance === axios) {
    interceptorId = id;
  }

  return () => {
    if (typeof responseInterceptors.eject === "function") {
      responseInterceptors.eject(id);
    }
    if (axiosInstance === axios && interceptorId === id) {
      interceptorId = null;
    }
  };
}

export function resetAuthInterceptorForTests() {
  if (
    interceptorId !== null &&
    axios?.interceptors?.response &&
    typeof axios.interceptors.response.eject === "function"
  ) {
    axios.interceptors.response.eject(interceptorId);
  }
  interceptorId = null;
  navigateHandler = null;
  isHandlingUnauthorized = false;
}
