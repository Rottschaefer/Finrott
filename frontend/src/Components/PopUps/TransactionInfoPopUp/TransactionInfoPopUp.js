import React, { useEffect, useState } from "react";
import {
  StyledAddButton,
  StyledCloseButton,
  StyledDeleteButton,
  StyledInput,
  StyledLabel,
  StyledSelect,
  StyledTitle,
  FormRow,
} from "./StyledTransactionInfoPopUp.js";
import categories from "../../../Assets/categories.json";
import {
  deleteTransaction,
  updateTransaction,
  updateFixedTransaction,
  deleteFixedTransaction,
} from "../../../Requests/transactionsRequests.js";
import { Loading } from "../../Loading/Loading.js";
import { MonthYearPicker } from "../../MonthYearPicker/MonthYearPicker.js";
import { useLocation } from "react-router-dom";
import { RootPopUp } from "../RootPopUp/RootPopUp.js";
import { parseBrlAmount } from "../../../utils/currency.js";
import { getStoredToken } from "../../../utils/tokenStorage.js";
import styled from "styled-components";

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

const FieldHint = styled.span`
  font-family: var(--font-pixel-mono);
  font-size: 0.72rem;
  color: var(--text-tertiary, #D6BC8B);
`;

const getTransactionFormState = (transaction) => ({
  description: transaction?.description ?? "",
  amount: transaction?.amount ?? "",
  category: transaction?.category ?? "",
  category_id: transaction?.category_id ?? "",
  date: transaction?.date
    ? String(transaction.date).split("T")[0]
    : new Date().toISOString().split("T")[0],
  effective_until: transaction?.effective_until
    ? String(transaction.effective_until).slice(0, 7)
    : "",
});

const resolveTargetPeriod = (monthProp, yearProp, dateStr) => {
  if (monthProp && yearProp) {
    return { month: Number(monthProp), year: Number(yearProp) };
  }
  if (dateStr && /^\d{4}-\d{2}/.test(String(dateStr))) {
    const [y, m] = String(dateStr).split("-");
    return { month: Number(m), year: Number(y) };
  }
  const now = new Date();
  return { month: now.getMonth() + 1, year: now.getFullYear() };
};

export const TransactionInfoPopUp = ({
  showTransactionInfoPopUp,
  setShowTransactionInfoPopUp,
  transaction,
  setUpdatePage,
  month,
  year,
}) => {
  const [errorMessage, setErrorMessage] = useState("");
  const token = getStoredToken();
  const [isUpdateLoading, setIsUpdateLoading] = useState(false);
  const [isDeleteLoading, setIsDeleteLoading] = useState(false);
  const [scope, setScope] = useState("from_this_month");

  const [state, setState] = useState(() => getTransactionFormState(transaction));

  useEffect(() => {
    setErrorMessage("");
    setScope("from_this_month");
    setState(getTransactionFormState(transaction));
  }, [transaction, showTransactionInfoPopUp]);

  const location = useLocation();
  const categoryParam = location.pathname.split("/")[2];
  const isFixed =
    categoryParam === "custos-fixos" ||
    Boolean(transaction?.is_a_fixed_transaction) ||
    Boolean(transaction?.series_id) ||
    Boolean(transaction?.effective_from);

  const targetPeriod = resolveTargetPeriod(month, year, state.date);

  function handleChange(event) {
    const { name, value } = event.target;
    setState((prev) => ({
      ...prev,
      [name]: value,
    }));
  }

  const handleUpdateTransaction = async () => {
    try {
      const trimmedDescription = String(state.description ?? "").trim();
      const isAmountEmpty =
        state.amount === "" ||
        state.amount === null ||
        state.amount === undefined ||
        String(state.amount).trim() === "";

      if (!trimmedDescription || !state.category || isAmountEmpty || !state.date) {
        setErrorMessage("Preencha todos os campos obrigatórios");
        return;
      }

      const parsedAmount = parseBrlAmount(state.amount);
      if (parsedAmount === null) {
        setErrorMessage("Informe um valor numérico válido maior que zero.");
        return;
      }

      if (isFixed && scope !== "this_month" && state.effective_until) {
        const minMonth =
          scope === "from_this_month"
            ? `${targetPeriod.year}-${String(targetPeriod.month).padStart(2, "0")}`
            : transaction?.effective_from
              ? String(transaction.effective_from).slice(0, 7)
              : state.date.slice(0, 7);

        if (state.effective_until < minMonth) {
          setErrorMessage("O mês de término não pode ser anterior ao início da vigência.");
          return;
        }
      }

      setIsUpdateLoading(true);
      setErrorMessage("");

      const categoryObject = categories.results.find(
        (cat) => cat.descriptionTranslated === state.category
      );

      const config = {
        headers: {
          Authorization: token,
        },
      };

      let body = {
        description: trimmedDescription,
        amount: parsedAmount,
        category: state.category,
        date: state.date,
        category_id: categoryObject ? categoryObject.id : "outros",
      };

      if (isFixed) {
        const fixedBody = {
          ...body,
          scope,
          month: targetPeriod.month,
          year: targetPeriod.year,
        };
        if (scope !== "this_month") {
          fixedBody.effective_until = state.effective_until || null;
        }
        await updateFixedTransaction(config, fixedBody, transaction.id);
      } else {
        body = { transactions: [body] };
        await updateTransaction(config, body, transaction.id);
      }

      setIsUpdateLoading(false);
      if (setUpdatePage) setUpdatePage((prev) => !prev);
      setShowTransactionInfoPopUp(false);
    } catch (error) {
      setIsUpdateLoading(false);
      setErrorMessage("Erro ao atualizar transação.");
    }
  };

  const handleDelete = async () => {
    const confirmDelete = window.confirm("Deseja realmente excluir esta transação?");
    if (!confirmDelete) return;

    try {
      setIsDeleteLoading(true);
      setErrorMessage("");

      const config = {
        headers: {
          Authorization: token,
        },
      };

      if (isFixed) {
        await deleteFixedTransaction(config, transaction.id, {
          scope,
          month: targetPeriod.month,
          year: targetPeriod.year,
        });
      } else {
        await deleteTransaction(config, transaction.id);
      }

      setIsDeleteLoading(false);
      if (setUpdatePage) setUpdatePage((prev) => !prev);
      setShowTransactionInfoPopUp(false);
    } catch (error) {
      setIsDeleteLoading(false);
      setErrorMessage("Erro ao excluir transação.");
    }
  };

  if (!transaction) return null;

  return (
    <RootPopUp
      setShowPopUp={setShowTransactionInfoPopUp}
      showPopUp={showTransactionInfoPopUp}
    >
      <div style={{ position: "relative", width: "100%" }}>
        <StyledCloseButton onClick={() => setShowTransactionInfoPopUp(false)} />
        <StyledTitle>Editar Transação</StyledTitle>

        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <FormRow>
            <StyledLabel htmlFor="edit-desc">Descrição</StyledLabel>
            <StyledInput
              id="edit-desc"
              name="description"
              value={state.description}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="edit-amount">Valor (R$)</StyledLabel>
            <StyledInput
              id="edit-amount"
              name="amount"
              type="text"
              inputMode="decimal"
              value={state.amount}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="edit-date">Data</StyledLabel>
            <StyledInput
              id="edit-date"
              type="date"
              name="date"
              value={state.date}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="edit-category">Categoria</StyledLabel>
            <StyledSelect
              id="edit-category"
              name="category"
              value={state.category}
              onChange={handleChange}
            >
              {categories.results.map((cat, idx) => (
                <option key={cat.id || idx} value={cat.descriptionTranslated}>
                  {cat.descriptionTranslated}
                </option>
              ))}
            </StyledSelect>
          </FormRow>

          {isFixed && (
            <>
              <FormRow>
                <StyledLabel htmlFor="edit-scope">Aplicar alteração em</StyledLabel>
                <StyledSelect
                  id="edit-scope"
                  name="scope"
                  value={scope}
                  onChange={(e) => setScope(e.target.value)}
                >
                  <option value="from_this_month">Deste mês em diante</option>
                  <option value="this_month">Somente este mês</option>
                  <option value="all">Todas as ocorrências</option>
                </StyledSelect>
              </FormRow>

              {scope !== "this_month" && (
                <FormRow>
                  <StyledLabel htmlFor="edit-effective-until-month">
                    Repetir até (opcional)
                  </StyledLabel>
                  <MonthYearPicker
                    idPrefix="edit-effective-until"
                    value={state.effective_until}
                    onChange={(nextVal) =>
                      setState((prev) => ({ ...prev, effective_until: nextVal }))
                    }
                    defaultYear={targetPeriod.year}
                    defaultMonth={targetPeriod.month}
                  />
                  <FieldHint>
                    Deixe em "Sem término" para repetir continuamente
                  </FieldHint>
                </FormRow>
              )}
            </>
          )}

          {errorMessage && <ErrorText>{errorMessage}</ErrorText>}

          <StyledAddButton
            onClick={handleUpdateTransaction}
            isLoading={isUpdateLoading}
          >
            {isUpdateLoading ? <Loading /> : "Salvar Alterações"}
          </StyledAddButton>

          <StyledDeleteButton
            onClick={handleDelete}
            isLoading={isDeleteLoading}
          >
            {isDeleteLoading ? <Loading /> : "Excluir Transação"}
          </StyledDeleteButton>
        </div>
      </div>
    </RootPopUp>
  );
};
