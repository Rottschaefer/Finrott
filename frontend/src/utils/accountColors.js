export const HEX_COLOR_RE = /^(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$/;

export const ACCOUNT_COLOR_PRESETS = [
  { name: "Vinho Finrott", hex: "631027" },
  { name: "Roxo Nubank", hex: "820AD1" },
  { name: "Laranja Inter/Itaú", hex: "FF5E00" },
  { name: "Vermelho Santander/Bradesco", hex: "CC0000" },
  { name: "Amarelo Banco do Brasil", hex: "EAB308" },
  { name: "Azul Caixa", hex: "0066CC" },
  { name: "Azul Marinho BTG/Safra", hex: "0F2D5C" },
  { name: "Verde PicPay/Fintech", hex: "0E9F6E" },
  { name: "Preto C6/XP", hex: "1A1A1A" },
  { name: "Branco / Claro", hex: "F4F4F5" },
];

export const sanitizeHexColor = (value) => {
  if (typeof value !== "string") {
    return null;
  }
  const cleaned = value.trim().replace(/^#/, "").trim();
  return HEX_COLOR_RE.test(cleaned) ? cleaned.toUpperCase() : null;
};

export const expandHex6 = (value) => {
  const safe = sanitizeHexColor(value);
  if (!safe) {
    return null;
  }
  if (safe.length === 3) {
    return safe
      .split("")
      .map((ch) => ch + ch)
      .join("");
  }
  return safe;
};

export const isLightBackground = (value) => {
  const hex = expandHex6(value);
  if (!hex) {
    return false;
  }
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  const perceivedLuminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return perceivedLuminance > 0.62;
};
