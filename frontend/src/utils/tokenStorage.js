const TOKEN_KEY = "token";

export function getStoredToken() {
  try {
    const raw = localStorage.getItem(TOKEN_KEY);
    if (!raw) {
      return null;
    }

    const parsed = JSON.parse(raw);
    if (typeof parsed !== "string" || parsed.trim().length === 0) {
      localStorage.removeItem(TOKEN_KEY);
      return null;
    }

    return parsed;
  } catch (error) {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      // Ignore storage removal errors
    }
    return null;
  }
}

export function setStoredToken(token) {
  if (typeof token === "string" && token.length > 0) {
    localStorage.setItem(TOKEN_KEY, JSON.stringify(token));
  }
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_KEY);
}
