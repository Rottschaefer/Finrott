import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FaArrowLeft, FaInbox, FaRotate } from "react-icons/fa6";
import { goToPage } from "../../Routes/Coordinator";
import { getStoredToken } from "../../utils/tokenStorage";
import { usePrivacyMode } from "../../utils/privacyMode";
import {
  getPendingTransactions,
  ignorePendingTransactions,
  syncPendingTransactions,
} from "../../Requests/transactionsRequests";
import { Loading } from "../../Components/Loading/Loading";
import { ReviewPendingPopUp } from "../../Components/PopUps/ReviewPendingPopUp/ReviewPendingPopUp";
import {
  BackButton,
  CategoryCount,
  CategoryHeaderCard,
  CategoryHeading,
  CategoryIconBox,
  CategoryMetaBadge,
  CategoryTitleGroup,
  EmptyTransactionsState,
  HeaderMainContent,
  HeaderTopRow,
  TotalAmountBadge,
  TotalLabel,
  TotalValue,
} from "../TransactionsPerCategoryPage/StyledTransactionsPerCategoryPage";
import {
  BarBtn,
  PendingAmount,
  PendingBody,
  PendingCard,
  PendingCheckbox,
  PendingDesc,
  PendingList,
  PendingMeta,
  SelectionActionBar,
  SelectionButtons,
  SelectionSummary,
  StatusBanner,
  StatusChip,
  StyledPendingPage,
  SyncButton,
} from "./StyledPendingTransactionsPage";

const formatBrl = (value) =>
  (Number(value) || 0).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

const formatDateShort = (dateStr) => {
  if (!dateStr) return "";
  try {
    return new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "short",
    }).format(new Date(dateStr));
  } catch {
    return String(dateStr).split("T")[0];
  }
};

export const PendingTransactionsPage = () => {
  const navigate = useNavigate();
  const [token] = useState(() => getStoredToken());
  const { maskValue } = usePrivacyMode();

  const [items, setItems] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [statusMessage, setStatusMessage] = useState("");
  const [fadeIn, setFadeIn] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState("individual");
  const [modalItems, setModalItems] = useState([]);

  const fetchPending = useCallback(async () => {
    if (!token) return;
    try {
      const list = await getPendingTransactions({
        headers: { Authorization: token },
      });
      setItems(Array.isArray(list) ? list : []);
      setSelectedIds([]);
      setIsLoading(false);
      setFadeIn(true);
    } catch (error) {
      setItems([]);
      setIsLoading(false);
      setFadeIn(true);
      if (error?.response?.status === 403) {
        setStatusMessage("Sincronização Pluggy não habilitada para esta conta.");
      } else {
        setStatusMessage("Não foi possível carregar as transações pendentes.");
      }
    }
  }, [token]);

  useEffect(() => {
    if (!token) {
      goToPage(navigate, "/login");
      return;
    }
    fetchPending();
  }, [token, navigate, fetchPending]);

  const totalPending = useMemo(
    () => items.reduce((sum, item) => sum + (Number(item.amount) || 0), 0),
    [items]
  );

  const selectedItems = useMemo(
    () => items.filter((item) => selectedIds.includes(item.id)),
    [items, selectedIds]
  );

  const selectedTotal = useMemo(
    () =>
      selectedItems.reduce((sum, item) => sum + (Number(item.amount) || 0), 0),
    [selectedItems]
  );

  const toggleSelect = (id, event) => {
    event.stopPropagation();
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleOpenIndividual = (item) => {
    setModalItems([item]);
    setModalMode("individual");
    setModalOpen(true);
  };

  const handleOpenBundle = () => {
    if (!selectedItems.length) return;
    setModalItems(selectedItems);
    setModalMode("bundle");
    setModalOpen(true);
  };

  const handleOpenAttach = () => {
    if (!selectedItems.length) return;
    setModalItems(selectedItems);
    setModalMode("attach");
    setModalOpen(true);
  };

  const handleBatchIgnore = async () => {
    if (!selectedIds.length) return;
    try {
      await ignorePendingTransactions(
        { headers: { Authorization: token } },
        selectedIds
      );
      setStatusMessage("Transações ignoradas.");
      fetchPending();
    } catch {
      setStatusMessage("Erro ao ignorar transações selecionadas.");
    }
  };

  const handleSync = async () => {
    try {
      setIsSyncing(true);
      setStatusMessage("");
      const result = await syncPendingTransactions({
        headers: { Authorization: token },
      });
      setIsSyncing(false);
      if (result?.errors?.length) {
        setStatusMessage(
          `Sync concluído com ${result.errors.length} aviso(s).`
        );
      } else {
        setStatusMessage(
          `Sincronizado: ${result?.pending_count ?? 0} pendente(s).`
        );
      }
      fetchPending();
    } catch {
      setIsSyncing(false);
      setStatusMessage("Erro ao sincronizar transações com a Pluggy.");
    }
  };

  if (isLoading) {
    return (
      <div
        style={{
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          minHeight: "80vh",
        }}
      >
        <Loading svgSize="60px" />
      </div>
    );
  }

  return (
    <StyledPendingPage fadeIn={fadeIn}>
      <CategoryHeaderCard>
        <HeaderTopRow style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
          <CategoryMetaBadge>PLUGGY • INBOX</CategoryMetaBadge>
          <SyncButton
            type="button"
            disabled={isSyncing}
            onClick={handleSync}
          >
            <FaRotate />
            <span>{isSyncing ? "Sincronizando..." : "Sincronizar"}</span>
          </SyncButton>
        </HeaderTopRow>

        <BackButton onClick={() => goToPage(navigate, "/expenses")}>
          <FaArrowLeft />
          <span>Despesas</span>
        </BackButton>

        <HeaderMainContent>
          <CategoryTitleGroup>
            <CategoryIconBox bg="rgba(229, 192, 123, 0.16)" color="#E5C07B">
              <FaInbox />
            </CategoryIconBox>
            <div>
              <CategoryHeading>Transações Pendentes</CategoryHeading>
              <CategoryCount>
                {items.length}{" "}
                {items.length === 1
                  ? "transação aguardando revisão"
                  : "transações aguardando revisão"}
              </CategoryCount>
            </div>
          </CategoryTitleGroup>

          <TotalAmountBadge>
            <TotalLabel>Total pendente</TotalLabel>
            <TotalValue>{maskValue(formatBrl(totalPending))}</TotalValue>
          </TotalAmountBadge>
        </HeaderMainContent>
      </CategoryHeaderCard>

      {statusMessage && <StatusBanner>{statusMessage}</StatusBanner>}

      {items.length === 0 ? (
        <EmptyTransactionsState>
          <FaInbox />
          <h4>Tudo em dia!</h4>
          <p>
            Nenhuma transação pendente de avaliação. Novos débitos da Pluggy
            aparecerão aqui automaticamente.
          </p>
        </EmptyTransactionsState>
      ) : (
        <PendingList>
          {items.map((item) => {
            const isSelected = selectedIds.includes(item.id);
            return (
              <PendingCard
                key={item.id}
                selected={isSelected}
                onClick={() => handleOpenIndividual(item)}
                data-testid={`pending-card-${item.id}`}
              >
                <PendingCheckbox
                  checked={isSelected}
                  onClick={(e) => e.stopPropagation()}
                  onChange={(e) => toggleSelect(item.id, e)}
                  aria-label={`Selecionar ${item.description}`}
                />
                <PendingBody>
                  <PendingDesc>{item.description || "Transação Pluggy"}</PendingDesc>
                  <PendingMeta>
                    <span>{item.account_name || item.account_type}</span>
                    <span>•</span>
                    <span>{formatDateShort(item.date)}</span>
                    {String(item.pluggy_status).toUpperCase() === "PENDING" && (
                      <StatusChip>Pendente</StatusChip>
                    )}
                  </PendingMeta>
                </PendingBody>
                <PendingAmount>
                  {maskValue(formatBrl(item.amount))}
                </PendingAmount>
              </PendingCard>
            );
          })}
        </PendingList>
      )}

      {selectedItems.length > 0 && (
        <SelectionActionBar data-testid="pending-selection-bar">
          <SelectionSummary>
            {selectedItems.length}{" "}
            {selectedItems.length === 1 ? "selecionada" : "selecionadas"} •{" "}
            {maskValue(formatBrl(selectedTotal))}
          </SelectionSummary>
          <SelectionButtons>
            <BarBtn type="button" onClick={handleOpenBundle}>
              Agrupar
            </BarBtn>
            <BarBtn type="button" variant="secondary" onClick={handleOpenAttach}>
              Anexar
            </BarBtn>
            <BarBtn type="button" variant="danger" onClick={handleBatchIgnore}>
              Ignorar
            </BarBtn>
          </SelectionButtons>
        </SelectionActionBar>
      )}

      <ReviewPendingPopUp
        show={modalOpen}
        onClose={() => setModalOpen(false)}
        initialMode={modalMode}
        selectedItems={modalItems}
        onSuccess={fetchPending}
      />
    </StyledPendingPage>
  );
};
