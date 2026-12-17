import React, { useEffect, useState } from "react";
import styled from "styled-components";
import { RootPopUp } from "../RootPopUp/RootPopUp.js";
import {
  FormRow,
  StyledAddButton,
  StyledCloseButton,
  StyledDeleteButton,
  StyledLabel,
  StyledSelect,
  StyledTitle,
} from "../TransactionInfoPopUp/StyledTransactionInfoPopUp.js";
import { Loading } from "../../Loading/Loading.js";

const SummaryText = styled.p`
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 0.85rem;
  line-height: 1.45;
  color: var(--text-primary, #F4E6C8);
  margin: 0;
`;

const ErrorText = styled.p`
  color: var(--bg-beige-light);
  font-family: var(--font-pixel-mono);
  font-size: 0.8rem;
  font-weight: 700;
  text-align: center;
  background: #9F1239;
  padding: 0.5rem;
  border-radius: 0;
  border: 2px solid var(--border-beige);
  box-shadow: 3px 3px 0px var(--pixel-ink);
`;

export const FixedDeleteScopePopUp = ({
  show,
  transaction,
  month,
  year,
  onClose,
  onConfirm,
  isLoading = false,
  errorMessage = "",
}) => {
  const [scope, setScope] = useState("from_this_month");

  useEffect(() => {
    if (show) {
      setScope("from_this_month");
    }
  }, [show, transaction]);

  if (!transaction) {
    return null;
  }

  const periodLabel =
    month && year
      ? `${String(month).padStart(2, "0")}/${year}`
      : "competência atual";

  return (
    <RootPopUp showPopUp={show} setShowPopUp={(val) => !val && onClose()}>
      <div style={{ position: "relative", width: "100%" }}>
        <StyledCloseButton onClick={onClose} />
        <StyledTitle>Excluir Custo Fixo</StyledTitle>

        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <SummaryText>
            Escolha como deseja remover{" "}
            <strong>{transaction.description || "este custo fixo"}</strong>{" "}
            a partir de <strong>{periodLabel}</strong>:
          </SummaryText>

          <FormRow>
            <StyledLabel htmlFor="delete-fixed-scope">
              Escopo da exclusão
            </StyledLabel>
            <StyledSelect
              id="delete-fixed-scope"
              name="deleteScope"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
            >
              <option value="from_this_month">Deste mês em diante</option>
              <option value="this_month">Somente este mês</option>
              <option value="all">Todas as ocorrências</option>
            </StyledSelect>
          </FormRow>

          {errorMessage && <ErrorText>{errorMessage}</ErrorText>}

          <StyledDeleteButton
            type="button"
            onClick={() => onConfirm(scope)}
            isLoading={isLoading}
          >
            {isLoading ? <Loading /> : "Confirmar Exclusão"}
          </StyledDeleteButton>

          <StyledAddButton type="button" onClick={onClose} isLoading={isLoading}>
            Cancelar
          </StyledAddButton>
        </div>
      </div>
    </RootPopUp>
  );
};
