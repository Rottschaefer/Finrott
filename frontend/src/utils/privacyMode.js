import { useCallback, useSyncExternalStore } from "react";

export const PRIVACY_STORAGE_KEY = "finrott:privacy:hideValues";
export const MASKED_CURRENCY = "R$ ••••";

const listeners = new Set();

function notifyListeners() {
  listeners.forEach((listener) => {
    listener();
  });
}

export function getHideValues() {
  if (typeof window === "undefined") {
    return false;
  }
  try {
    return window.localStorage.getItem(PRIVACY_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function setHideValues(nextValue) {
  const normalized = Boolean(nextValue);
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(PRIVACY_STORAGE_KEY, normalized ? "true" : "false");
    } catch {
      // Ignore storage quota/availability errors without leaking details
    }
  }
  notifyListeners();
  return normalized;
}

export function toggleHideValues() {
  return setHideValues(!getHideValues());
}

export function subscribePrivacyMode(listener) {
  listeners.add(listener);

  const handleStorage = (event) => {
    if (event.key === null || event.key === PRIVACY_STORAGE_KEY) {
      listener();
    }
  };

  if (typeof window !== "undefined") {
    window.addEventListener("storage", handleStorage);
  }

  return () => {
    listeners.delete(listener);
    if (typeof window !== "undefined") {
      window.removeEventListener("storage", handleStorage);
    }
  };
}

export function formatCurrencyOrMask(formattedValue, hideValues) {
  return hideValues ? MASKED_CURRENCY : formattedValue;
}

export function usePrivacyMode() {
  const hideValues = useSyncExternalStore(
    subscribePrivacyMode,
    getHideValues,
    () => false
  );

  const maskValue = useCallback(
    (formattedValue) => formatCurrencyOrMask(formattedValue, hideValues),
    [hideValues]
  );

  return {
    hideValues,
    setHideValues,
    toggleHideValues,
    maskValue,
  };
}
