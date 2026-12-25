import React, { useEffect, useState } from "react";
import axios from "axios";
import { FaPlus, FaTrash } from "react-icons/fa6";
import { BASE_URL } from "../../../constants";
import { RootPopUp } from "../RootPopUp/RootPopUp";
import { Loading } from "../../Loading/Loading";
import { AccountCard } from "../../Cards/AccountCard/AccountCard";
import {
  StyledTitle,
  StyledCloseButton,
  FormRow,
  StyledLabel,
  StyledInput,
  StyledAddButton,
} from "../AddAccountPopUp/StyledAddAccountPopUp";
import {
  ACCOUNT_COLOR_PRESETS,
  expandHex6,
  isLightBackground,
  sanitizeHexColor,
} from "../../../utils/accountColors";
import {
  ModalContent,
  PreviewSection,
  HelperCaption,
  SwatchGrid,
  PaletteSwatch,
  SelectedDot,
  FreeColorLabel,
  HiddenColorInput,
  FreeColorDot,
  SecondaryActionsRow,
  SecondaryButton,
  DeleteConfirmBox,
  DeleteConfirmTitle,
  DeleteConfirmText,
  ConfirmButtonsRow,
  ConfirmActionButton,
  ErrorBanner,
} from "./StyledEditAccountPopUp";

export const EditAccountPopUp = ({
  account,
  token,
  onClose,
  setUpdatePage,
}) => {
  const isCreditOnly =
    account.account_type === "credit_only" ||
    (account.balance === null && Boolean(account.credit_card));
  const isSynced = Boolean(account.is_synced || account.pluggy_item_id);

  const initialColor = expandHex6(account.primary_color) || "631027";
  const [displayName, setDisplayName] = useState(account.bank_name || "");
  const [selectedColor, setSelectedColor] = useState(initialColor);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setDisplayName(account.bank_name || "");
    setSelectedColor(expandHex6(account.primary_color) || "631027");
    setShowDeleteConfirm(false);
    setErrorMessage("");
  }, [account]);

  const authConfig = {
    headers: {
      Authorization: token,
    },
  };

  const presetMatch = ACCOUNT_COLOR_PRESETS.some(
    (preset) => preset.hex.toUpperCase() === selectedColor.toUpperCase()
  );

  const targetUrl = isCreditOnly
    ? `${BASE_URL}/accounts/credit-items/${encodeURIComponent(account.pluggy_item_id)}`
    : `${BASE_URL}/accounts/${account.id}`;

  const wrapPayload = (fields) =>
    isCreditOnly ? { credit_card: fields } : { account: fields };

  const previewAccount = {
    ...account,
    bank_name:
      displayName.trim() ||
      account.default_bank_name ||
      account.bank_name ||
      (isCreditOnly ? "Cartão de Crédito" : "Conta Bancária"),
    primary_color: selectedColor,
  };

  const helperCaption = isCreditOnly
    ? "Cartão sem conta corrente • Contraste automático"
    : isSynced
      ? "Saldo atualizado pela Pluggy (não editável)"
      : "Saldo não editável nesta tela";

  const handleSave = async () => {
    const trimmedName = String(displayName ?? "").trim();
    if (!trimmedName) {
      setErrorMessage("Informe um nome de exibição.");
      return;
    }

    const safeColor = sanitizeHexColor(selectedColor);
    if (!safeColor) {
      setErrorMessage("Selecione uma cor válida.");
      return;
    }

    try {
      setIsSubmitting(true);
      setErrorMessage("");
      await axios.put(
        targetUrl,
        wrapPayload({
          custom_name: trimmedName,
          custom_primary_color: safeColor,
        }),
        authConfig
      );
      if (setUpdatePage) setUpdatePage((prev) => !prev);
      onClose();
    } catch {
      setErrorMessage("Erro ao salvar alterações. Tente novamente.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = async () => {
    try {
      setIsSubmitting(true);
      setErrorMessage("");
      await axios.put(
        targetUrl,
        wrapPayload({ reset_customization: true }),
        authConfig
      );
      if (setUpdatePage) setUpdatePage((prev) => !prev);
      onClose();
    } catch {
      setErrorMessage("Erro ao restaurar padrão. Tente novamente.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    try {
      setIsSubmitting(true);
      setErrorMessage("");
      await axios.delete(targetUrl, authConfig);
      if (setUpdatePage) setUpdatePage((prev) => !prev);
      onClose();
    } catch {
      setErrorMessage("Erro ao excluir conta. Tente novamente.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleFreeColorChange = (event) => {
    const safe = expandHex6(event.target.value);
    if (safe) {
      setSelectedColor(safe);
    }
  };

  return (
    <RootPopUp setShowPopUp={onClose} showPopUp={true}>
      <ModalContent>
        <StyledCloseButton onClick={onClose} aria-label="Fechar" />
        <StyledTitle>{isCreditOnly ? "Editar Cartão" : "Editar Conta"}</StyledTitle>

        <PreviewSection>
          <AccountCard account={previewAccount} />
          <HelperCaption>{helperCaption}</HelperCaption>
        </PreviewSection>

        <FormRow>
          <StyledLabel htmlFor="custom_account_name">Nome de Exibição</StyledLabel>
          <StyledInput
            id="custom_account_name"
            type="text"
            maxLength={120}
            value={displayName}
            placeholder={isCreditOnly ? "Ex: Cartão XP" : "Ex: Nubank"}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </FormRow>

        <FormRow>
          <StyledLabel>Cor do Cartão</StyledLabel>
          <SwatchGrid>
            {ACCOUNT_COLOR_PRESETS.map((preset) => {
              const isSelected =
                preset.hex.toUpperCase() === selectedColor.toUpperCase();
              return (
                <PaletteSwatch
                  key={preset.hex}
                  type="button"
                  title={preset.name}
                  aria-label={preset.name}
                  $color={`#${preset.hex}`}
                  $isSelected={isSelected}
                  onClick={() => setSelectedColor(preset.hex)}
                >
                  {isSelected && <SelectedDot $dark={isLightBackground(preset.hex)} />}
                </PaletteSwatch>
              );
            })}

            <FreeColorLabel $isSelected={!presetMatch}>
              <FaPlus style={{ width: 11, height: 11 }} />
              {!presetMatch && <FreeColorDot $color={`#${selectedColor}`} />}
              <span>Cor livre</span>
              <HiddenColorInput
                type="color"
                aria-label="Cor livre"
                value={`#${expandHex6(selectedColor) || "631027"}`}
                onChange={handleFreeColorChange}
              />
            </FreeColorLabel>
          </SwatchGrid>
        </FormRow>

        {errorMessage && <ErrorBanner>{errorMessage}</ErrorBanner>}

        {showDeleteConfirm ? (
          <DeleteConfirmBox>
            <DeleteConfirmTitle>Confirmar exclusão?</DeleteConfirmTitle>
            <DeleteConfirmText>
              {isSynced
                ? "Esta conta é sincronizada pela Pluggy. Ao excluir, a conexão será removida e saldo/fatura deixarão de atualizar."
                : "Ao excluir, esta conta será removida permanentemente."}
            </DeleteConfirmText>
            <ConfirmButtonsRow>
              <ConfirmActionButton
                type="button"
                disabled={isSubmitting}
                onClick={() => setShowDeleteConfirm(false)}
              >
                Cancelar
              </ConfirmActionButton>
              <ConfirmActionButton
                type="button"
                $primary
                disabled={isSubmitting}
                onClick={handleDelete}
              >
                {isSubmitting ? <Loading /> : "Sim, Excluir"}
              </ConfirmActionButton>
            </ConfirmButtonsRow>
          </DeleteConfirmBox>
        ) : (
          <>
            <StyledAddButton
              type="button"
              onClick={handleSave}
              isLoading={isSubmitting}
              disabled={isSubmitting}
            >
              {isSubmitting ? <Loading /> : "Salvar Alterações"}
            </StyledAddButton>

            <SecondaryActionsRow>
              {isSynced && (
                <SecondaryButton
                  type="button"
                  disabled={isSubmitting}
                  onClick={handleReset}
                >
                  Restaurar
                </SecondaryButton>
              )}
              <SecondaryButton
                type="button"
                $danger
                disabled={isSubmitting}
                onClick={() => setShowDeleteConfirm(true)}
              >
                <FaTrash style={{ width: 12, height: 12 }} />
                <span>Excluir</span>
              </SecondaryButton>
            </SecondaryActionsRow>
          </>
        )}
      </ModalContent>
    </RootPopUp>
  );
};
