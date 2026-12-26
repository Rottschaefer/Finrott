import React, { useEffect, useMemo, useState } from "react";
import categories from "../../../Assets/categories.json";
import { RootPopUp } from "../RootPopUp/RootPopUp";
import { Loading } from "../../Loading/Loading";
import { parseBrlAmount } from "../../../utils/currency";
import { getStoredToken } from "../../../utils/tokenStorage";
import { usePrivacyMode } from "../../../utils/privacyMode";
import {
  approvePendingTransaction,
  attachPendingTransactions,
  bundlePendingTransactions,
  getTransactions,
  ignorePendingTransactions,
} from "../../../Requests/transactionsRequests";
import {
  FormRow,
  StyledAddButton,
  StyledCloseButton,
  StyledDeleteButton,
  StyledInput,
  StyledLabel,
  StyledSelect,
  StyledTitle,
} from "../TransactionInfoPopUp/StyledTransactionInfoPopUp";
import {
  BundleItemAmount,
  BundleItemDesc,
  BundleItemRow,
  BundleItemsBox,
  ErrorBox,
  HintText,
  ManualAdderRow,
  MiniBtn,
  SecondaryActionButton,
  SourceBox,
  SourceSub,
  SourceTag,
  SourceTitle,
  TotalPreviewBox,
} from "./StyledReviewPendingPopUp";

const formatBrl = (value) =>
  (Number(value) || 0).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

const formatDateShort = (dateStr) => {
  if (!dateStr) return "";
  const raw = String(dateStr).split("T")[0];
  const parts = raw.split("-");
  if (parts.length !== 3) return raw;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
};

const toIsoDate = (dateStr) => {
  if (!dateStr) return new Date().toISOString().split("T")[0];
  return String(dateStr).split("T")[0];
};

const findCategoryId = (categoryLabel) => {
  const matched = categories.results.find(
    (c) => c.descriptionTranslated === categoryLabel
  );
  return matched ? matched.id : "outros";
};

export const ReviewPendingPopUp = ({
  show,
  onClose,
  initialMode = "individual",
  selectedItems = [],
  onSuccess,
}) => {
  const token = getStoredToken();
  const { maskValue } = usePrivacyMode();
  const [mode, setMode] = useState(initialMode);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const firstItem = selectedItems[0] || null;
  const defaultCategory =
    categories.results[0]?.descriptionTranslated || "Outros";

  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState("");
  const [category, setCategory] = useState(defaultCategory);

  // Manual items added inside bundle creation
  const [manualItems, setManualItems] = useState([]);
  const [manualDesc, setManualDesc] = useState("");
  const [manualAmount, setManualAmount] = useState("");

  // Attach mode state
  const [existingTransactions, setExistingTransactions] = useState([]);
  const [isLoadingTargets, setIsLoadingTargets] = useState(false);
  const [targetTransactionId, setTargetTransactionId] = useState("");

  const pluggyTotal = useMemo(
    () =>
      selectedItems.reduce((sum, item) => sum + (Number(item.amount) || 0), 0),
    [selectedItems]
  );

  const manualTotal = useMemo(
    () =>
      manualItems.reduce((sum, item) => sum + (Number(item.amount) || 0), 0),
    [manualItems]
  );

  const computedBundleTotal = pluggyTotal + manualTotal;

  useEffect(() => {
    if (!show) return;
    setMode(initialMode);
    setErrorMessage("");
    setManualItems([]);
    setManualDesc("");
    setManualAmount("");
    setTargetTransactionId("");

    if (initialMode === "individual" && firstItem) {
      setDescription(firstItem.description || firstItem.description_raw || "");
      setAmount(
        firstItem.amount !== undefined && firstItem.amount !== null
          ? Number(firstItem.amount).toFixed(2).replace(".", ",")
          : ""
      );
      setDate(toIsoDate(firstItem.date));
      setCategory(defaultCategory);
    } else if (initialMode === "bundle") {
      setDescription(
        selectedItems.length > 1
          ? ""
          : firstItem?.description || ""
      );
      setAmount("");
      setDate(toIsoDate(firstItem?.date));
      setCategory(defaultCategory);
    }
  }, [show, initialMode, firstItem, selectedItems.length, defaultCategory]);

  useEffect(() => {
    if (!show || mode !== "attach" || !token) return;
    let active = true;
    setIsLoadingTargets(true);
    getTransactions({ headers: { Authorization: token } })
      .then((list) => {
        if (!active) return;
        const rows = Array.isArray(list) ? list : [];
        setExistingTransactions(rows);
        if (rows.length > 0 && !targetTransactionId) {
          setTargetTransactionId(String(rows[0].id));
        }
        setIsLoadingTargets(false);
      })
      .catch(() => {
        if (!active) return;
        setExistingTransactions([]);
        setIsLoadingTargets(false);
      });
    return () => {
      active = false;
    };
  }, [show, mode, token, targetTransactionId]);

  const handleAddManualItem = () => {
    const trimmed = manualDesc.trim();
    const parsed = parseBrlAmount(manualAmount);
    if (!trimmed || parsed === null) {
      setErrorMessage("Informe descrição e valor válido (> 0) para o item manual.");
      return;
    }
    setErrorMessage("");
    setManualItems((prev) => [
      ...prev,
      { description: trimmed, amount: parsed },
    ]);
    setManualDesc("");
    setManualAmount("");
  };

  const handleRemoveManualItem = (index) => {
    setManualItems((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleApproveIndividual = async () => {
    if (!firstItem) return;
    const trimmed = description.trim();
    const parsedAmount = parseBrlAmount(amount);
    if (!trimmed || !date || !category || parsedAmount === null) {
      setErrorMessage("Preencha descrição, valor (> 0), data e categoria.");
      return;
    }
    try {
      setIsLoading(true);
      setErrorMessage("");
      await approvePendingTransaction(
        { headers: { Authorization: token } },
        firstItem.id,
        {
          description: trimmed,
          amount: parsedAmount,
          date,
          category,
          category_id: findCategoryId(category),
        }
      );
      setIsLoading(false);
      if (onSuccess) onSuccess();
      onClose();
    } catch {
      setIsLoading(false);
      setErrorMessage("Erro ao importar transação.");
    }
  };

  const handleIgnore = async () => {
    if (!selectedItems.length) return;
    try {
      setIsLoading(true);
      setErrorMessage("");
      await ignorePendingTransactions(
        { headers: { Authorization: token } },
        selectedItems.map((i) => i.id)
      );
      setIsLoading(false);
      if (onSuccess) onSuccess();
      onClose();
    } catch {
      setIsLoading(false);
      setErrorMessage("Erro ao ignorar transação.");
    }
  };

  const handleCreateBundle = async () => {
    const trimmed = description.trim();
    if (!trimmed || !date || !category) {
      setErrorMessage("Informe o nome do pacote, data e categoria.");
      return;
    }
    let overrideAmount = null;
    if (String(amount).trim() !== "") {
      overrideAmount = parseBrlAmount(amount);
      if (overrideAmount === null) {
        setErrorMessage("Valor total do pacote inválido.");
        return;
      }
    }
    try {
      setIsLoading(true);
      setErrorMessage("");
      await bundlePendingTransactions(
        { headers: { Authorization: token } },
        {
          pending_ids: selectedItems.map((i) => i.id),
          description: trimmed,
          category,
          category_id: findCategoryId(category),
          date,
          ...(overrideAmount !== null ? { amount: overrideAmount } : {}),
          manual_items: manualItems.map((m) => ({
            description: m.description,
            amount: m.amount,
            date,
          })),
        }
      );
      setIsLoading(false);
      if (onSuccess) onSuccess();
      onClose();
    } catch {
      setIsLoading(false);
      setErrorMessage("Erro ao criar pacote de transações.");
    }
  };

  const handleAttach = async () => {
    if (!targetTransactionId) {
      setErrorMessage("Selecione um gasto existente.");
      return;
    }
    try {
      setIsLoading(true);
      setErrorMessage("");
      await attachPendingTransactions(
        { headers: { Authorization: token } },
        {
          pending_ids: selectedItems.map((i) => i.id),
          target_transaction_id: Number(targetTransactionId),
        }
      );
      setIsLoading(false);
      if (onSuccess) onSuccess();
      onClose();
    } catch {
      setIsLoading(false);
      setErrorMessage("Erro ao anexar ao gasto existente.");
    }
  };

  const selectedTarget = existingTransactions.find(
    (t) => String(t.id) === String(targetTransactionId)
  );

  if (!selectedItems.length) return null;

  return (
    <RootPopUp showPopUp={show} setShowPopUp={(val) => { if (!val) onClose(); }}>
      <div style={{ position: "relative", width: "100%" }}>
        <StyledCloseButton onClick={onClose} />
        <StyledTitle>
          {mode === "individual"
            ? "Avaliar Transação"
            : mode === "bundle"
              ? "Agrupar em Pacote"
              : "Anexar a Gasto Existente"}
        </StyledTitle>

        <div style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          {mode === "individual" && firstItem && (
            <>
              <SourceBox>
                <SourceTitle>
                  {(firstItem.account_name || firstItem.account_type || "Pluggy").toUpperCase()}{" "}
                  • {formatDateShort(firstItem.date)}
                </SourceTitle>
                <SourceSub>
                  Original: {firstItem.description_raw || firstItem.description} (
                  {maskValue(formatBrl(firstItem.amount))})
                </SourceSub>
              </SourceBox>

              <FormRow>
                <StyledLabel htmlFor="pending-desc">Descrição</StyledLabel>
                <StyledInput
                  id="pending-desc"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="pending-amount">Valor (R$)</StyledLabel>
                <StyledInput
                  id="pending-amount"
                  type="text"
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="pending-date">Data</StyledLabel>
                <StyledInput
                  id="pending-date"
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="pending-category">Categoria</StyledLabel>
                <StyledSelect
                  id="pending-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  {categories.results.map((cat, idx) => (
                    <option key={cat.id || idx} value={cat.descriptionTranslated}>
                      {cat.descriptionTranslated}
                    </option>
                  ))}
                </StyledSelect>
              </FormRow>

              {errorMessage && <ErrorBox>{errorMessage}</ErrorBox>}

              <StyledAddButton
                type="button"
                isLoading={isLoading}
                onClick={handleApproveIndividual}
              >
                {isLoading ? <Loading /> : "+ Importar Gasto"}
              </StyledAddButton>

              <SecondaryActionButton
                type="button"
                disabled={isLoading}
                onClick={() => {
                  setErrorMessage("");
                  setMode("attach");
                }}
              >
                Anexar a gasto existente
              </SecondaryActionButton>

              <StyledDeleteButton
                type="button"
                isLoading={isLoading}
                onClick={handleIgnore}
              >
                Ignorar (já existe / fixo)
              </StyledDeleteButton>

              <HintText>
                Itens ignorados não voltam nos próximos syncs.
              </HintText>
            </>
          )}

          {mode === "bundle" && (
            <>
              <BundleItemsBox>
                {selectedItems.map((item) => (
                  <BundleItemRow key={item.id}>
                    <SourceTag>Pluggy</SourceTag>
                    <BundleItemDesc>{item.description}</BundleItemDesc>
                    <BundleItemAmount>
                      {maskValue(formatBrl(item.amount))}
                    </BundleItemAmount>
                  </BundleItemRow>
                ))}
                {manualItems.map((m, idx) => (
                  <BundleItemRow key={`manual-${idx}`}>
                    <SourceTag manual>Manual</SourceTag>
                    <BundleItemDesc>{m.description}</BundleItemDesc>
                    <BundleItemAmount>
                      {maskValue(formatBrl(m.amount))}
                    </BundleItemAmount>
                    <button
                      type="button"
                      onClick={() => handleRemoveManualItem(idx)}
                      style={{
                        background: "transparent",
                        border: "none",
                        color: "var(--text-tertiary)",
                        cursor: "pointer",
                        fontWeight: 700,
                      }}
                      title="Remover item manual"
                    >
                      x
                    </button>
                  </BundleItemRow>
                ))}
              </BundleItemsBox>

              <FormRow>
                <StyledLabel htmlFor="manual-item-desc">
                  Adicionar item manual ao pacote (opcional)
                </StyledLabel>
                <ManualAdderRow>
                  <StyledInput
                    id="manual-item-desc"
                    placeholder="Ex: Gorjeta em dinheiro"
                    value={manualDesc}
                    onChange={(e) => setManualDesc(e.target.value)}
                  />
                  <StyledInput
                    id="manual-item-amount"
                    type="text"
                    inputMode="decimal"
                    placeholder="0,00"
                    value={manualAmount}
                    onChange={(e) => setManualAmount(e.target.value)}
                  />
                  <MiniBtn type="button" onClick={handleAddManualItem}>
                    + Item
                  </MiniBtn>
                </ManualAdderRow>
              </FormRow>

              <TotalPreviewBox>
                <span>Soma dos itens ({selectedItems.length + manualItems.length})</span>
                <strong>{maskValue(formatBrl(computedBundleTotal))}</strong>
              </TotalPreviewBox>

              <FormRow>
                <StyledLabel htmlFor="bundle-desc">Nome do Pacote</StyledLabel>
                <StyledInput
                  id="bundle-desc"
                  placeholder="Ex: Saída Sexta no Bar"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="bundle-amount">
                  Valor Total (opcional, padrão soma)
                </StyledLabel>
                <StyledInput
                  id="bundle-amount"
                  type="text"
                  inputMode="decimal"
                  placeholder={computedBundleTotal.toFixed(2).replace(".", ",")}
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="bundle-date">Data</StyledLabel>
                <StyledInput
                  id="bundle-date"
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                />
              </FormRow>

              <FormRow>
                <StyledLabel htmlFor="bundle-category">Categoria</StyledLabel>
                <StyledSelect
                  id="bundle-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  {categories.results.map((cat, idx) => (
                    <option key={cat.id || idx} value={cat.descriptionTranslated}>
                      {cat.descriptionTranslated}
                    </option>
                  ))}
                </StyledSelect>
              </FormRow>

              {errorMessage && <ErrorBox>{errorMessage}</ErrorBox>}

              <StyledAddButton
                type="button"
                isLoading={isLoading}
                onClick={handleCreateBundle}
              >
                {isLoading ? <Loading /> : "+ Criar Pacote"}
              </StyledAddButton>
            </>
          )}

          {mode === "attach" && (
            <>
              <SourceBox>
                <SourceTitle>
                  {selectedItems.length}{" "}
                  {selectedItems.length === 1
                    ? "ITEM SELECIONADO"
                    : "ITENS SELECIONADOS"}
                </SourceTitle>
                <SourceSub>
                  Soma a anexar: {maskValue(formatBrl(pluggyTotal))}
                </SourceSub>
              </SourceBox>

              {isLoadingTargets ? (
                <div style={{ display: "flex", justifyContent: "center", padding: "1rem" }}>
                  <Loading svgSize="32px" />
                </div>
              ) : existingTransactions.length === 0 ? (
                <HintText>
                  Nenhum gasto variável encontrado para anexar.
                </HintText>
              ) : (
                <>
                  <FormRow>
                    <StyledLabel htmlFor="attach-target">
                      Gasto Existente
                    </StyledLabel>
                    <StyledSelect
                      id="attach-target"
                      value={targetTransactionId}
                      onChange={(e) => setTargetTransactionId(e.target.value)}
                    >
                      {existingTransactions.map((tx) => (
                        <option key={tx.id} value={tx.id}>
                          {tx.description || "Sem descrição"} — {tx.category} (
                          {formatBrl(tx.amount)} • {formatDateShort(tx.date)})
                        </option>
                      ))}
                    </StyledSelect>
                  </FormRow>

                  {selectedTarget && (
                    <TotalPreviewBox>
                      <span>Novo total do gasto</span>
                      <strong>
                        {maskValue(
                          formatBrl(
                            (Number(selectedTarget.amount) || 0) + pluggyTotal
                          )
                        )}
                      </strong>
                    </TotalPreviewBox>
                  )}
                </>
              )}

              {errorMessage && <ErrorBox>{errorMessage}</ErrorBox>}

              <StyledAddButton
                type="button"
                isLoading={isLoading || existingTransactions.length === 0}
                onClick={handleAttach}
              >
                {isLoading ? <Loading /> : "+ Anexar ao Gasto"}
              </StyledAddButton>

              {initialMode === "individual" && (
                <SecondaryActionButton
                  type="button"
                  disabled={isLoading}
                  onClick={() => {
                    setErrorMessage("");
                    setMode("individual");
                  }}
                >
                  Voltar
                </SecondaryActionButton>
              )}
            </>
          )}
        </div>
      </div>
    </RootPopUp>
  );
};
