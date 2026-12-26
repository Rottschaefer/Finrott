import React, { useEffect, useState } from "react";
import { FaCheck, FaCircle, FaEye, FaEyeSlash } from "react-icons/fa6";
import {
  StyledSignUpPage,
  SignUpCard,
  StyledTitle,
  StyledSubTitle,
  StyledSignUpForm,
  StyledSignUpInput,
  PasswordFieldWrapper,
  PasswordToggleButton,
  PasswordRulesBox,
  PasswordRuleItem,
  StyledWarning,
  StyledContinueButton,
  StyledLoginButton,
} from "./StyledSignUpPage.js";
import { useNavigate } from "react-router-dom";
import { signUp } from "../../Requests/userRequests.js";
import { goToLogInPage, goToPage } from "../../Routes/Coordinator.js";

export const SignUpPage = () => {
  const navigate = useNavigate();

  const [fade, setFade] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [badRequest, setBadRequest] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  useEffect(() => {
    setFade(true);
  }, []);

  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const hasMinLength = password.length >= 8;
  const passwordsMatch =
    password.length > 0 &&
    confirmPassword.length > 0 &&
    password === confirmPassword;

  const isFormValid = () => {
    const trimmedName = name.trim();
    const trimmedEmail = email.trim();

    if (!trimmedName || !password || !confirmPassword || !trimmedEmail) {
      setBadRequest(true);
      setErrorMessage("É preciso preencher todos os campos para se cadastrar.");
      return false;
    } else if (trimmedName.length < 2) {
      setBadRequest(true);
      setErrorMessage("O seu nome precisa ter no mínimo 2 caracteres.");
      return false;
    } else if (!emailRegex.test(trimmedEmail)) {
      setBadRequest(true);
      setErrorMessage("Formato de e-mail inválido.");
      return false;
    } else if (!hasMinLength) {
      setBadRequest(true);
      setErrorMessage("A senha deve ter no mínimo 8 caracteres.");
      return false;
    } else if (password !== confirmPassword) {
      setBadRequest(true);
      setErrorMessage("As senhas não coincidem.");
      return false;
    }
    return true;
  };

  const createNewUser = async () => {
    try {
      if (!isFormValid()) {
        return;
      }

      setBadRequest(false);
      setIsLoading(true);

      const body = {
        user: {
          name: name.trim(),
          password,
          email: email.trim(),
        },
      };
      await signUp(body);

      goToPage(navigate, "/expenses");
    } catch (error) {
      setBadRequest(true);
      setIsLoading(false);
      setErrorMessage(error.message || "Erro ao realizar cadastro.");
    }
  };

  return (
    <StyledSignUpPage fade={fade}>
      <SignUpCard>
        <StyledTitle>Finrott_</StyledTitle>
        <StyledSubTitle>Crie sua conta e assuma o controle do seu dinheiro</StyledSubTitle>

        <StyledSignUpForm onSubmit={(e) => { e.preventDefault(); createNewUser(); }}>
          <StyledSignUpInput
            id="name"
            name="name"
            type="text"
            autoComplete="name"
            placeholder="Nome ou Apelido"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />

          <StyledSignUpInput
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="E-mail"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <PasswordFieldWrapper>
            <StyledSignUpInput
              $hasToggle
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Senha"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <PasswordToggleButton
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Ocultar senha" : "Mostrar senha"}
              aria-pressed={showPassword}
            >
              {showPassword ? <FaEyeSlash /> : <FaEye />}
            </PasswordToggleButton>
          </PasswordFieldWrapper>

          <PasswordFieldWrapper>
            <StyledSignUpInput
              $hasToggle
              id="confirm-password"
              name="confirmPassword"
              type={showConfirmPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Confirmar senha"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
            <PasswordToggleButton
              type="button"
              onClick={() => setShowConfirmPassword((prev) => !prev)}
              aria-label={
                showConfirmPassword
                  ? "Ocultar confirmação de senha"
                  : "Mostrar confirmação de senha"
              }
              aria-pressed={showConfirmPassword}
            >
              {showConfirmPassword ? <FaEyeSlash /> : <FaEye />}
            </PasswordToggleButton>
          </PasswordFieldWrapper>

          <PasswordRulesBox aria-live="polite">
            <PasswordRuleItem $valid={hasMinLength}>
              {hasMinLength ? (
                <FaCheck style={{ width: 11, height: 11 }} aria-hidden="true" />
              ) : (
                <FaCircle style={{ width: 6, height: 6 }} aria-hidden="true" />
              )}
              <span>Mínimo de 8 caracteres</span>
            </PasswordRuleItem>
            <PasswordRuleItem $valid={passwordsMatch}>
              {passwordsMatch ? (
                <FaCheck style={{ width: 11, height: 11 }} aria-hidden="true" />
              ) : (
                <FaCircle style={{ width: 6, height: 6 }} aria-hidden="true" />
              )}
              <span>As senhas coincidem</span>
            </PasswordRuleItem>
          </PasswordRulesBox>

          {badRequest && <StyledWarning>{errorMessage}</StyledWarning>}

          <StyledContinueButton
            type="submit"
            isLoading={isLoading}
          >
            {isLoading ? "Criando conta..." : "Criar Conta"}
          </StyledContinueButton>
        </StyledSignUpForm>

        <StyledLoginButton onClick={() => goToLogInPage(navigate)}>
          Já tem uma conta? Faça login!
        </StyledLoginButton>
      </SignUpCard>
    </StyledSignUpPage>
  );
};
