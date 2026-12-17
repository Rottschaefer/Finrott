import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Menu } from "./Components/Footer/Menu.js";
import { ErrorBoundary } from "./Components/ErrorBoundary/ErrorBoundary.js";
import { Router } from "./Routes/Router.js";
import GlobalStyle from "./globalStyles.js";
import {
  setUnauthorizedNavigateHandler,
  setupAuthInterceptor,
} from "./Requests/httpInterceptors.js";

function App() {
  const navigate = useNavigate();

  useEffect(() => {
    setUnauthorizedNavigateHandler(navigate);
    const cleanupInterceptor = setupAuthInterceptor();

    return () => {
      cleanupInterceptor();
      setUnauthorizedNavigateHandler(null);
    };
  }, [navigate]);

  return (
    <ErrorBoundary>
      <GlobalStyle />
      <Router />
      <Menu />
    </ErrorBoundary>
  );
}

export default App;
