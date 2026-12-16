import { Menu } from "./Components/Footer/Menu.js";
import { ErrorBoundary } from "./Components/ErrorBoundary/ErrorBoundary.js";
import { Router } from "./Routes/Router.js";
import GlobalStyle from "./globalStyles.js";

function App() {
  return (
    <ErrorBoundary>
      <GlobalStyle />
      <Router />
      <Menu />
    </ErrorBoundary>
  );
}

export default App;
