import React, { useEffect, useRef, useState } from "react";
import {
  StyledAddButton,
  StyledCloseButton,
  StyledInput,
  StyledLabel,
  StyledSelect,
  StyledTitle,
  FormRow,
} from "./StyledAddTransactionPopUp.js";
import categories from "../../../Assets/categories.json";
import {
  addFixedTransaction,
  addTransaction,
} from "../../../Requests/transactionsRequests.js";
import { SpecialCheckBox } from "../../SpecialCheckBox/SpecialCheckBox.js";
import { Loading } from "../../Loading/Loading.js";
import { MonthYearPicker } from "../../MonthYearPicker/MonthYearPicker.js";
import { RootPopUp } from "../RootPopUp/RootPopUp.js";
import { parseBrlAmount } from "../../../utils/currency.js";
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

const CheckboxRow = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.75rem 0.5rem;
  width: 100%;
  border-top: 2px dashed var(--border-beige);
  border-bottom: 2px dashed var(--border-beige);
  margin: 0.25rem 0;
`;

const CheckboxLabelGroup = styled.div`
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
`;

const CheckboxTitle = styled.span`
  font-family: var(--font-pixel-display);
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--text-primary);
`;

const CheckboxSubtitle = styled.span`
  font-family: var(--font-pixel-mono);
  font-size: 0.75rem;
  color: var(--text-secondary);
`;

const FieldHint = styled.span`
  font-family: var(--font-pixel-mono);
  font-size: 0.72rem;
  color: var(--text-tertiary, #D6BC8B);
`;

const resolveDefaultDate = (defaultMonth, defaultYear) => {
  const today = new Date();
  const currentMonth = today.getMonth() + 1;
  const currentYear = today.getFullYear();

  if (
    defaultMonth &&
    defaultYear &&
    (Number(defaultMonth) !== currentMonth || Number(defaultYear) !== currentYear)
  ) {
    const mm = String(Number(defaultMonth)).padStart(2, "0");
    return `${Number(defaultYear)}-${mm}-01`;
  }

  return today.toISOString().split("T")[0];
};

const getInitialState = (defaultCat, defaultMonth, defaultYear) => ({
  description: "",
  amount: "",
  category: defaultCat,
  category_id: "",
  date: resolveDefaultDate(defaultMonth, defaultYear),
  is_a_fixed_transaction: false,
  effective_until: "",
});

export const AddTransactionPopUp = ({
  category,
  setShowAddTransactionPopUp,
  token,
  setUpdatePage,
  showAddTransactionPopUp,
  defaultMonth,
  defaultYear,
}) => {
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const defaultCategory =
    category && category.descriptionTranslated
      ? category.descriptionTranslated
      : (categories.results[0] && categories.results[0].descriptionTranslated) || "";

  const [state, setState] = useState(() =>
    getInitialState(defaultCategory, defaultMonth, defaultYear)
  );
  const wasOpenRef = useRef(showAddTransactionPopUp);

  useEffect(() => {
    if (showAddTransactionPopUp) {
      setErrorMessage("");
      if (!wasOpenRef.current) {
        setState(getInitialState(defaultCategory, defaultMonth, defaultYear));
      } else {
        setState((prev) => ({
          ...prev,
          category: defaultCategory,
        }));
      }
    }
    wasOpenRef.current = showAddTransactionPopUp;
  }, [defaultCategory, defaultMonth, defaultYear, showAddTransactionPopUp]);

  function handleChange(event) {
    const { name, value } = event.target;
    setState((prev) => ({
      ...prev,
      [name]: value,
    }));
  }

  const handleAddExpense = async () => {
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

      const startMonth = state.date.slice(0, 7);
      if (
        state.is_a_fixed_transaction &&
        state.effective_until &&
        state.effective_until < startMonth
      ) {
        setErrorMessage("O mês de término não pode ser anterior à data de início.");
        return;
      }

      setIsLoading(true);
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

      if (state.is_a_fixed_transaction) {
        const fixedBody = {
          ...body,
          effective_from: startMonth,
        };
        if (state.effective_until) {
          fixedBody.effective_until = state.effective_until;
        }
        await addFixedTransaction(config, fixedBody);
      } else {
        body = {
          transactions: [body],
        };
        await addTransaction(config, body);
      }

      setIsLoading(false);
      setState(getInitialState(defaultCategory, defaultMonth, defaultYear));
      setUpdatePage((prev) => !prev);
      setShowAddTransactionPopUp(false);
    } catch (error) {
      setIsLoading(false);
      setErrorMessage("Erro ao salvar transação. Verifique os dados.");
    }
  };

  return (
    <RootPopUp
      setShowPopUp={setShowAddTransactionPopUp}
      showPopUp={showAddTransactionPopUp}
    >
      <div style={{ position: "relative", width: "100%" }}>
        <StyledCloseButton onClick={() => setShowAddTransactionPopUp(false)} />
        <StyledTitle>Nova Transação</StyledTitle>

        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <FormRow>
            <StyledLabel htmlFor="description">Descrição</StyledLabel>
            <StyledInput
              id="description"
              name="description"
              placeholder="Ex: Almoço, Uber, Farmácia..."
              value={state.description}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="amount">Valor (R$)</StyledLabel>
            <StyledInput
              id="amount"
              name="amount"
              type="text"
              inputMode="decimal"
              placeholder="0,00"
              value={state.amount}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="date">Data</StyledLabel>
            <StyledInput
              id="date"
              type="date"
              name="date"
              value={state.date}
              onChange={handleChange}
            />
          </FormRow>

          <FormRow>
            <StyledLabel htmlFor="category">Categoria</StyledLabel>
            <StyledSelect
              id="category"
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

          <CheckboxRow>
            <CheckboxLabelGroup>
              <CheckboxTitle>Custo Fixo Mensal?</CheckboxTitle>
              <CheckboxSubtitle>Repete automaticamente todos os meses</CheckboxSubtitle>
            </CheckboxLabelGroup>
            <SpecialCheckBox setState={setState} state={state} />
          </CheckboxRow>

          {state.is_a_fixed_transaction && (
            <FormRow>
              <StyledLabel htmlFor="effective-until-month">
                Repetir até (opcional)
              </StyledLabel>
              <MonthYearPicker
                idPrefix="effective-until"
                value={state.effective_until}
                onChange={(nextVal) =>
                  setState((prev) => ({ ...prev, effective_until: nextVal }))
                }
                defaultYear={
                  Number(state.date?.slice(0, 4)) || new Date().getFullYear()
                }
                defaultMonth={
                  Number(state.date?.slice(5, 7)) || new Date().getMonth() + 1
                }
              />
              <FieldHint>Deixe em "Sem término" para repetir continuamente</FieldHint>
            </FormRow>
          )}

          {errorMessage && <ErrorText>{errorMessage}</ErrorText>}

          <StyledAddButton onClick={handleAddExpense} isLoading={isLoading}>
            {isLoading ? <Loading /> : "+ Adicionar Transação"}
          </StyledAddButton>
        </div>
      </div>
    </RootPopUp>
  );
};
