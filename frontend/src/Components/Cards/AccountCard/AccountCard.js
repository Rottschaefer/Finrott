import React from "react";
import {
  StyledAccountCard,
  CardTop,
  StyledCardTitle,
  CardBottom,
  BalanceLabel,
  StyledBalance,
  CreditBillBox,
  CreditBillHeader,
  CreditBillLabel,
  CreditBillAmount,
  CreditBillMeta,
} from "./StyledAccountCard";
import { FaBuildingColumns, FaCreditCard } from "react-icons/fa6";
import { isLightBackground } from "../../../utils/accountColors";
import { usePrivacyMode } from "../../../utils/privacyMode";

const formatCurrencyBrl = (value) =>
  Number(value).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

const formatLimitBrl = (value) => {
  const numeric = Number(value);
  const hasCents = !Number.isInteger(numeric);
  return numeric
    .toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
      minimumFractionDigits: hasCents ? 2 : 0,
      maximumFractionDigits: hasCents ? 2 : 0,
    })
    .replace(/\u00a0/g, " ");
};

const formatDueDayLabel = (dateValue) => {
  if (typeof dateValue !== "string") {
    return null;
  }
  const match = dateValue.trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match) {
    return null;
  }
  return `Vence dia ${match[3]}`;
};

export const AccountCard = ({ account, onClick }) => {
  const { maskValue } = usePrivacyMode();
  const creditCard = account.credit_card || null;
  const isCreditOnly =
    account.account_type === "credit_only" ||
    (account.balance === null && Boolean(creditCard));
  const isLight = isLightBackground(account.primary_color);
  const iconColor = isLight ? "rgba(34, 5, 12, 0.85)" : "rgba(255, 255, 255, 0.7)";
  const isClickable = typeof onClick === "function";

  const rawFormattedValue = isCreditOnly
    ? "—"
    : account.balance !== null && account.balance !== undefined
      ? formatCurrencyBrl(account.balance)
      : "R$ 0,00";
  const formattedValue = isCreditOnly ? "—" : maskValue(rawFormattedValue);

  const billMetaParts = [];
  if (creditCard) {
    const formattedDueDay = formatDueDayLabel(creditCard.due_date);
    if (formattedDueDay) {
      billMetaParts.push(formattedDueDay);
    }
    if (
      creditCard.credit_limit !== null &&
      creditCard.credit_limit !== undefined
    ) {
      billMetaParts.push(`Limite ${maskValue(formatLimitBrl(creditCard.credit_limit))}`);
    }
  }
  const billMeta = billMetaParts.join(" • ");

  const handleKeyDown = (event) => {
    if (!isClickable) {
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onClick(account);
    }
  };

  return (
    <StyledAccountCard
      color={account.primary_color}
      $clickable={isClickable}
      onClick={isClickable ? () => onClick(account) : undefined}
      role={isClickable ? "button" : undefined}
      tabIndex={isClickable ? 0 : undefined}
      onKeyDown={isClickable ? handleKeyDown : undefined}
    >
      <CardTop>
        <StyledCardTitle $isLight={isLight}>
          {account.bank_name || (isCreditOnly ? "Cartão de Crédito" : "Conta Bancária")}
        </StyledCardTitle>
        {isCreditOnly ? (
          <FaCreditCard style={{ color: iconColor, width: 22, height: 22 }} />
        ) : (
          <FaBuildingColumns style={{ color: iconColor, width: 22, height: 22 }} />
        )}
      </CardTop>
      <CardBottom>
        <BalanceLabel $isLight={isLight}>Saldo Disponível</BalanceLabel>
        <StyledBalance $isLight={isLight}>{formattedValue}</StyledBalance>
      </CardBottom>
      {creditCard && (
        <CreditBillBox>
          <CreditBillHeader>
            <CreditBillLabel>
              <FaCreditCard style={{ width: 13, height: 13 }} />
              <span>Fatura Atual</span>
            </CreditBillLabel>
            <CreditBillAmount>
              {maskValue(formatCurrencyBrl(creditCard.balance ?? 0))}
            </CreditBillAmount>
          </CreditBillHeader>
          {billMeta && <CreditBillMeta>{billMeta}</CreditBillMeta>}
        </CreditBillBox>
      )}
    </StyledAccountCard>
  );
};
