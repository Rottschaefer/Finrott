import React, { useEffect, useState } from "react";
import axios from "axios";
import { BASE_URL } from "../../constants";
import { useNavigate } from "react-router-dom";
import { goToPage } from "../../Routes/Coordinator";
import { AccountCard } from "../../Components/Cards/AccountCard/AccountCard";
import {
  StyledSummaryPage,
  AccountsHeader,
  AccountsTitleRow,
  AccountsTitle,
  AccountsSubtitle,
  TotalsSummary,
  TotalStatBox,
  TotalStatLabel,
  TotalStatValue,
  AccountsGrid,
  EmptyAccountsState,
} from "./StyledAccountsPage";
import { AddingPlus } from "../../Components/AddingPlus/AddingPlus";
import { AddAccountPopUp } from "../../Components/PopUps/AddAccountPopUp/AddAccountPopUp";
import { EditAccountPopUp } from "../../Components/PopUps/EditAccountPopUp/EditAccountPopUp";
import { Loading } from "../../Components/Loading/Loading";
import { PrivacyToggle } from "../../Components/PrivacyToggle/PrivacyToggle";
import { getStoredToken } from "../../utils/tokenStorage";
import { usePrivacyMode } from "../../utils/privacyMode";
import { FaBuildingColumns } from "react-icons/fa6";

const formatCurrencyBrl = (value) =>
  Number(value).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

export const AccountsPage = () => {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [showAddAccountPopUp, setShowAddAccountPopUp] = useState(false);
  const [editingAccount, setEditingAccount] = useState(null);
  const [updatePage, setUpdatePage] = useState(false);
  const { maskValue } = usePrivacyMode();
  const token = getStoredToken();

  useEffect(() => {
    if (!token) {
      goToPage(navigate, "/login");
      return;
    }

    const fetchAccounts = async () => {
      try {
        const config = {
          headers: {
            Authorization: token,
          },
        };
        const response = await axios.get(`${BASE_URL}/accounts`, config);
        if (response && response.data) {
          setAccounts(response.data);
        }
      } catch {
        // Request failure leaves accounts list empty without logging sensitive details
      } finally {
        setIsLoading(false);
      }
    };

    fetchAccounts();
  }, [token, updatePage, navigate]);

  const hasCreditCards =
    !isLoading && accounts.some((acc) => Boolean(acc.credit_card));
  const totalBalance = accounts.reduce((sum, acc) => {
    const isCreditOnly =
      acc.account_type === "credit_only" ||
      (acc.balance === null && Boolean(acc.credit_card));
    if (isCreditOnly || acc.balance === null || acc.balance === undefined) {
      return sum;
    }
    return sum + Number(acc.balance);
  }, 0);
  const totalOpenBills = accounts.reduce((sum, acc) => {
    if (!acc.credit_card) {
      return sum;
    }
    return sum + Math.max(0, Number(acc.credit_card.balance ?? 0));
  }, 0);

  return (
    <StyledSummaryPage>
      <AccountsHeader>
        <div>
          <AccountsTitleRow>
            <AccountsTitle>Contas Bancárias</AccountsTitle>
            <PrivacyToggle />
          </AccountsTitleRow>
          <AccountsSubtitle>
            Gerencie seus saldos e contas conectadas
          </AccountsSubtitle>
        </div>
        {hasCreditCards && (
          <TotalsSummary>
            <TotalStatBox>
              <TotalStatLabel>Saldo Total</TotalStatLabel>
              <TotalStatValue>{maskValue(formatCurrencyBrl(totalBalance))}</TotalStatValue>
            </TotalStatBox>
            <TotalStatBox>
              <TotalStatLabel>Faturas Abertas</TotalStatLabel>
              <TotalStatValue $accent>{maskValue(formatCurrencyBrl(totalOpenBills))}</TotalStatValue>
            </TotalStatBox>
          </TotalsSummary>
        )}
      </AccountsHeader>

      {isLoading ? (
        <div style={{ display: "flex", justifyContent: "center", padding: "4rem 0" }}>
          <Loading svgSize="50px" />
        </div>
      ) : accounts.length === 0 ? (
        <EmptyAccountsState>
          <FaBuildingColumns />
          <h4>Nenhuma conta cadastrada</h4>
          <p>Adicione suas contas bancárias manualmente para acompanhar seus saldos.</p>
        </EmptyAccountsState>
      ) : (
        <AccountsGrid>
          {accounts.map((account, index) => (
            <AccountCard
              key={account.card_key || account.id || index}
              account={account}
              onClick={() => setEditingAccount(account)}
            />
          ))}
        </AccountsGrid>
      )}

      <AddingPlus
        label="Nova Conta"
        handleOnClick={() => setShowAddAccountPopUp(!showAddAccountPopUp)}
      />

      {showAddAccountPopUp && (
        <AddAccountPopUp
          setUpdatePage={setUpdatePage}
          setShowAddAccountPopUp={setShowAddAccountPopUp}
          token={token}
        />
      )}

      {editingAccount && (
        <EditAccountPopUp
          account={editingAccount}
          token={token}
          setUpdatePage={setUpdatePage}
          onClose={() => setEditingAccount(null)}
        />
      )}
    </StyledSummaryPage>
  );
};
