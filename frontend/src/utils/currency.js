export function parseBrlAmount(rawValue, options = {}) {
  const { allowZero = false, allowNegative = false } = options;

  let num;

  if (typeof rawValue === "number") {
    num = rawValue;
  } else if (typeof rawValue === "string") {
    let normalized = rawValue.trim().replace(/^(-\s*)?r\$\s*/i, "$1").trim();

    if (normalized === "") {
      return null;
    }

    if (normalized.includes(",")) {
      const brlPattern = /^-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?$/;
      if (!brlPattern.test(normalized)) {
        return null;
      }
      normalized = normalized.replace(/\./g, "").replace(",", ".");
    } else {
      const dotPattern = /^-?\d+(?:\.\d+)?$/;
      if (!dotPattern.test(normalized)) {
        return null;
      }
    }

    num = Number(normalized);
  } else {
    return null;
  }

  if (!Number.isFinite(num)) {
    return null;
  }

  if (!allowNegative && num < 0) {
    return null;
  }

  if (!allowZero && num === 0) {
    return null;
  }

  return num === 0 ? 0 : num;
}
