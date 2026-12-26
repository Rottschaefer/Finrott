import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { FaEye, FaEyeSlash } from "react-icons/fa6";
import { logIn, logInWithToken } from "../../Requests/userRequests.js";
import {
  LoginCard,
  PasswordFieldWrapper,
  PasswordToggleButton,
  StyledContinueButton,
  StyledDiv,
  StyledErrorMessage,
  StyledForm,
  StyledInput,
  StyledLoginPage,
  StyledSignUpButton,
  StyledSubTitle,
  StyledTitle,
} from "./StyledLoginPage.js";
import {
  goToPage,
  goToSignUpPage,
  goToSummaryPage,
} from "../../Routes/Coordinator.js";
import { getStoredToken } from "../../utils/tokenStorage.js";
import { clearSessionStorage } from "../../utils/expenseCache.js";

export const LoginPage = () => {
  const navigate = useNavigate();
  const location = useLocation();

  const [fade, setFade] = useState(false);

  useEffect(() => {
    setFade(true);
  }, []);
  //Fade-in quando trocar pra esta página

  //Controle de inputs abaixo
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const handleEmail = (event) => {
    setEmail(event.target.value);
  };

  const handlePassword = (event) => {
    setPassword(event.target.value);
  };

  const [badRequest, setBadRequest] = useState(false); //Estado que define se aparecerá uma mensagem de erro ou não
  const [errorMessage, setErrorMessage] = useState(""); //Mensagem de erro que irá aparecer
  const [isLoading, setIsLoading] = useState(false); //Estado que define a animação de carregando no botão

  const [token, setToken] = useState(() => getStoredToken());
  const [loadingTimes, setLoadingTimes] = useState(0); //Estado para fazer com que a mensagem de erro não seja mostrada caso não tenha token no local storage

  useEffect(() => {
    setLoadingTimes(1);
    if (token) {
      handleLogIn();
    }
  }, []);

  useEffect(() => {
    if (location.state?.sessionExpired) {
      setToken(null);
      setBadRequest(true);
      setErrorMessage("Sua sessão expirou. Faça login novamente.");
    }
  }, [location.state]);

  const handleLogIn = async () => {
    try {
      let payload;
      if (token) {
        const config = {
          headers: {
            Authorization: token,
          },
        };
        payload = await logInWithToken(config);

        goToPage(navigate, "/expenses");
      } else {
        if (!password || !email) {
          setBadRequest(true);
          setErrorMessage(
            "É preciso preencher todos os campos para fazer login"
          );
        } else {
          setBadRequest(false);
          setIsLoading(true);
          const body = { auth: { email, password } };

          await logIn(body);

          goToPage(navigate, "/expenses");
        }
      }
    } catch (error) {
      if (token) {
        clearSessionStorage();
        setToken(null);
      }
      setIsLoading(false);

      setBadRequest(true);
      setErrorMessage(error.message);
    }
  };

  return (
    <StyledLoginPage fade={fade}>
      <LoginCard>
        <StyledTitle>Finrott_</StyledTitle>
        <StyledSubTitle>Faça login para controlar suas finanças</StyledSubTitle>

        <StyledForm onSubmit={(e) => { e.preventDefault(); handleLogIn(); }}>
          <StyledInput
            onChange={handleEmail}
            type="email"
            id="email"
            name="email"
            autoComplete="email"
            placeholder="E-mail"
            value={email}
          />
          <PasswordFieldWrapper>
            <StyledInput
              $hasToggle
              onChange={handlePassword}
              type={showPassword ? "text" : "password"}
              id="password"
              name="password"
              autoComplete="current-password"
              placeholder="Senha"
              value={password}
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

          {badRequest && (
            <StyledErrorMessage>{errorMessage}</StyledErrorMessage>
          )}

          <StyledContinueButton
            type="submit"
            isLoading={isLoading}
          >
            {isLoading ? "Entrando..." : "Entrar"}
          </StyledContinueButton>
        </StyledForm>

        <StyledSignUpButton onClick={() => goToSignUpPage(navigate)}>
          Não tem uma conta? Crie uma agora!
        </StyledSignUpButton>
      </LoginCard>
    </StyledLoginPage>
  );
};
