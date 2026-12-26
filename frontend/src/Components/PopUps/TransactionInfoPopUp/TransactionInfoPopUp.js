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
  getTransactionItems,
  addTransactionItem,
  deleteTransactionItem,
} from "../../../Requests/transactionsRequests.js";
import { Loading } from "../../Loading/Loading.js";
import { MonthYearPicker } from "../../MonthYearPicker/MonthYearPicker.js";
import { useLocation } from "react-router-dom";
import { RootPopUp } from "../RootPopUp/RootPopUp.js";
import { parseBrlAmount } from "../../../utils/currency.js";
import { getStoredToken } from "../../../utils/tokenStorage.js";
import { usePrivacyMode } from "../../../utils/privacyMode.js";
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

const BundleSection = styled.div`
  border-top: 2px dashed rgba(234, 215, 179, 0.35);
  padding-top: 0.85rem;
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
`;

const BundleList = styled.div`
  background: var(--bg-surface, #380916);
  border: 2px solid var(--border-subtle, #8A5B63);
  padding: 0.55rem 0.65rem;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  max-height: 160px;
  overflow-y: auto;
`;

const BundleRow = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  font-family: var(--font-pixel-mono);
  font-size: 0.74rem;
  color: var(--text-primary, #F4E6C8);
`;

const BundleBadgeTag = styled.span`
  font-size: 0.6rem;
  font-weight: 700;
  padding: 0.06rem 0.28rem;
  border: 1px solid ${(props) => (props.manual ? "#EAD7B3" : "#E5C07B")};
  color: ${(props) => (props.manual ? "#F4E6C8" : "#E5C07B")};
  text-transform: uppercase;
  flex-shrink: 0;
`;

const BundleMiniToggle = styled.button`
  background: transparent;
  border: none;
  padding: 0.15rem 0;
  color: var(--text-tertiary, #D6BC8B);
  font-family: var(--font-pixel-mono);
  font-size: 0.72rem;
  text-decoration: underline;
  cursor: pointer;
  align-self: center;
`;

const BundleAddRow = styled.div`
  display: grid;
  grid-template-columns: 1fr 100px auto;
  gap: 0.4rem;
  align-items: center;

  @media (max-width: 480px) {
    grid-template-columns: 1fr;
  }
`;

const BundleAddBtn = styled.button`
  height: 42px;
  padding: 0 0.75rem;
  background: var(--border-gold, #E5C07B);
  color: #22050C;
  border: 2px solid #22050C;
  font-family: var(--font-pixel-display);
  font-size: 0.68rem;
  font-weight: 700;
  cursor: pointer;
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
  const { maskValue } = usePrivacyMode();
  const [isUpdateLoading, setIsUpdateLoading] = useState(false);
  const [isDeleteLoading, setIsDeleteLoading] = useState(false);
  const [scope, setScope] = useState("from_this_month");
  const [bundleItems, setBundleItems] = useState([]);
  const [showBundleForm, setShowBundleForm] = useState(false);
  const [newItemDesc, setNewItemDesc] = useState("");
  const [newItemAmount, setNewItemAmount] = useState("");
  const [isBundleMutating, setIsBundleMutating] = useState(false);

  const [state, setState] = useState(() => getTransactionFormState(transaction));

  useEffect(() => {
    setErrorMessage("");
    setScope("from_this_month");
    setState(getTransactionFormState(transaction));
    setShowBundleForm(false);
    setNewItemDesc("");
    setNewItemAmount("");
  }, [transaction, showTransactionInfoPopUp]);

  const location = useLocation();
  const categoryParam = location.pathname.split("/")[2];
  const isFixed =
    categoryParam === "custos-fixos" ||
    Boolean(transaction?.is_a_fixed_transaction) ||
    Boolean(transaction?.series_id) ||
    Boolean(transaction?.effective_from);

  const targetPeriod = resolveTargetPeriod(month, year, state.date);

  useEffect(() => {
    if (
      !showTransactionInfoPopUp ||
      !transaction?.id ||
      isFixed ||
      !token ||
      !(Number(transaction?.items_count) > 0)
    ) {
      setBundleItems([]);
      return;
    }
    let active = true;
    getTransactionItems({ headers: { Authorization: token } }, transaction.id)
      .then((rows) => {
        if (active) setBundleItems(Array.isArray(rows) ? rows : []);
      })
      .catch(() => {
        if (active) setBundleItems([]);
      });
    return () => {
      active = false;
    };
  }, [showTransactionInfoPopUp, transaction?.id, transaction?.items_count, isFixed, token]);

  const handleAddBundleItem = async () => {
    const trimmed = newItemDesc.trim();
    const parsed = parseBrlAmount(newItemAmount);
    if (!trimmed || parsed === null) {
      setErrorMessage("Informe descrição e valor válido (> 0) para o sub-item.");
      return;
    }
    try {
      setIsBundleMutating(true);
      setErrorMessage("");
      const updated = await addTransactionItem(
        { headers: { Authorization: token } },
        transaction.id,
        { description: trimmed, amount: parsed, date: state.date }
      );
      setBundleItems(Array.isArray(updated?.items) ? updated.items : []);
      if (updated?.amount !== undefined) {
        setState((prev) => ({ ...prev, amount: updated.amount }));
      }
      setNewItemDesc("");
      setNewItemAmount("");
      setIsBundleMutating(false);
      if (setUpdatePage) setUpdatePage((prev) => !prev);
    } catch {
      setIsBundleMutating(false);
      setErrorMessage("Erro ao adicionar sub-item ao pacote.");
    }
  };

  const handleRemoveBundleItem = async (itemId) => {
    try {
      setIsBundleMutating(true);
      setErrorMessage("");
      const updated = await deleteTransactionItem(
        { headers: { Authorization: token } },
        transaction.id,
        itemId
      );
      setBundleItems(Array.isArray(updated?.items) ? updated.items : []);
      if (updated?.amount !== undefined) {
        setState((prev) => ({ ...prev, amount: updated.amount }));
      }
      setIsBundleMutating(false);
      if (setUpdatePage) setUpdatePage((prev) => !prev);
    } catch (err) {
      setIsBundleMutating(false);
      setErrorMessage(
        err?.response?.data?.detail || "Erro ao remover sub-item."
      );
    }
  };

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

          {!isFixed && (bundleItems.length > 0 || showBundleForm) && (
            <BundleSection data-testid="bundle-items-section">
              <StyledLabel>Itens do Pacote ({bundleItems.length})</StyledLabel>
              {bundleItems.length > 0 && (
                <BundleList>
                  {bundleItems.map((item) => (
                    <BundleRow key={item.id}>
                      <BundleBadgeTag manual={item.source === "manual"}>
                        {item.source === "manual" ? "Manual" : "Pluggy"}
                      </BundleBadgeTag>
                      <span
                        style={{
                          flex: 1,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {item.description}
                      </span>
                      <span style={{ color: "#E5C07B", fontWeight: 700, whiteSpace: "nowrap" }}>
                        {maskValue(
                          (Number(item.amount) || 0).toLocaleString("pt-BR", {
                            style: "currency",
                            currency: "BRL",
                          })
                        )}
                      </span>
                      {bundleItems.length > 1 && (
                        <button
                          type="button"
                          disabled={isBundleMutating}
                          onClick={() => handleRemoveBundleItem(item.id)}
                          title="Remover sub-item"
                          style={{
                            background: "transparent",
                            border: "none",
                            color: "#D6BC8B",
                            cursor: "pointer",
                            fontWeight: 700,
                          }}
                        >
                          x
                        </button>
                      )}
                    </BundleRow>
                  ))}
                </BundleList>
              )}
              <BundleAddRow>
                <StyledInput
                  aria-label="Descrição do sub-item"
                  placeholder="Novo item manual..."
                  value={newItemDesc}
                  onChange={(e) => setNewItemDesc(e.target.value)}
                />
                <StyledInput
                  aria-label="Valor do sub-item"
                  type="text"
                  inputMode="decimal"
                  placeholder="0,00"
                  value={newItemAmount}
                  onChange={(e) => setNewItemAmount(e.target.value)}
                />
                <BundleAddBtn
                  type="button"
                  disabled={isBundleMutating}
                  onClick={handleAddBundleItem}
                >
                  + Item
                </BundleAddBtn>
              </BundleAddRow>
            </BundleSection>
          )}

          {!isFixed && bundleItems.length === 0 && !showBundleForm && (
            <BundleMiniToggle
              type="button"
              onClick={() => setShowBundleForm(true)}
            >
              + Agrupar / Adicionar sub-itens
            </BundleMiniToggle>
          )}
        </div>
      </div>
    </RootPopUp>
  );
};
