import { clearStoredToken } from "./tokenStorage.js";

export const CACHE_PREFIX = "finrott:cache:";
const LEGACY_EXPENSES_KEY_REGEX = /^\d{1,2}-\d{4}$/;
const LEGACY_CATEGORY_KEY_REGEX = /^\d{1,2}--\d{4}--.+$/;

/**
 * Decodes the JWT payload segment safely without verifying signature,
 * returning the normalized user subject/email if present.
 */
export function decodeJwtSubject(token) {
  if (typeof token !== "string") {
    return null;
  }

  const trimmed = token.trim();
  const parts = trimmed.split(".");
  if (parts.length !== 3 || !parts[1]) {
    return null;
  }

  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padLength = (4 - (base64.length % 4)) % 4;
    const padded = base64 + "=".repeat(padLength);
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    const jsonString = new TextDecoder().decode(bytes);
    const payload = JSON.parse(jsonString);

    if (payload && typeof payload === "object") {
      const subject = payload.sub || payload.email;
      if (typeof subject === "string" && subject.trim()) {
        return subject.trim().toLowerCase();
      }
      return null;
    }

    if (typeof payload === "string" && payload.trim()) {
      return payload.trim().toLowerCase();
    }
  } catch {
    return null;
  }

  return null;
}

/**
 * Deterministic 64-bit FNV-1a-derived hex hash so raw email/token strings
 * are never exposed directly in localStorage key names.
 */
export function hashScope(value) {
  let h1 = 0x811c9dc5;
  let h2 = 0x9e3779b9;

  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    h1 ^= code;
    h1 = Math.imul(h1, 0x01000193);
    h2 ^= code + i;
    h2 = Math.imul(h2, 0x85ebca6b);
  }

  return (h1 >>> 0).toString(16).padStart(8, "0") + (h2 >>> 0).toString(16).padStart(8, "0");
}

export function getUserCacheScope(token) {
  if (typeof token !== "string" || !token.trim()) {
    return null;
  }

  const subject = decodeJwtSubject(token);
  const identifier = subject || token.trim();
  return hashScope(identifier);
}

export function getExpensesCacheKey(token, month, year) {
  const scope = getUserCacheScope(token);
  if (!scope) {
    return null;
  }
  return `${CACHE_PREFIX}${scope}:expenses:${month}-${year}`;
}

export function getCategoryTransactionsCacheKey(token, month, year, categoryId) {
  const scope = getUserCacheScope(token);
  if (!scope) {
    return null;
  }
  return `${CACHE_PREFIX}${scope}:category:${month}--${year}--${categoryId}`;
}

function readJsonCache(key) {
  if (!key) {
    return null;
  }

  try {
    const raw = localStorage.getItem(key);
    if (!raw) {
      return null;
    }
    return JSON.parse(raw);
  } catch {
    try {
      localStorage.removeItem(key);
    } catch {
      // Ignore storage removal errors
    }
    return null;
  }
}

function writeJsonCache(key, data) {
  if (!key) {
    return;
  }

  try {
    localStorage.setItem(key, JSON.stringify(data));
  } catch {
    // Ignore storage quota/access errors
  }
}

export function getCachedExpenses(token, month, year) {
  return readJsonCache(getExpensesCacheKey(token, month, year));
}

export function setCachedExpenses(token, month, year, data) {
  writeJsonCache(getExpensesCacheKey(token, month, year), data);
}

export function getCachedCategoryTransactions(token, month, year, categoryId) {
  return readJsonCache(
    getCategoryTransactionsCacheKey(token, month, year, categoryId)
  );
}

export function setCachedCategoryTransactions(token, month, year, categoryId, data) {
  writeJsonCache(
    getCategoryTransactionsCacheKey(token, month, year, categoryId),
    data
  );
}

export function clearFinancialCaches() {
  try {
    const keysToRemove = [];
    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i);
      if (
        typeof key === "string" &&
        (key.startsWith(CACHE_PREFIX) ||
          LEGACY_EXPENSES_KEY_REGEX.test(key) ||
          LEGACY_CATEGORY_KEY_REGEX.test(key))
      ) {
        keysToRemove.push(key);
      }
    }

    keysToRemove.forEach((key) => {
      localStorage.removeItem(key);
    });
  } catch {
    // Ignore storage access errors
  }
}

export function clearSessionStorage() {
  clearStoredToken();
  clearFinancialCaches();
}
