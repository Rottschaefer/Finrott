import React from "react";
import styled from "styled-components";

const FallbackWrapper = styled.div`
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.5rem;
  background-color: var(--bg-canvas, #4c0d1f);
  color: var(--text-primary, #f4e6c8);
`;

const FallbackPanel = styled.div`
  width: 100%;
  max-width: 460px;
  background-color: var(--bg-card, #631027);
  border: 3px solid var(--border-beige, #ead7b3);
  box-shadow: var(--pixel-shadow-lg, 6px 6px 0px 0px #22050c);
  padding: 2rem 1.5rem;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 1rem;
`;

const FallbackTitle = styled.h1`
  font-family: var(--font-pixel-display, "Silkscreen", "Courier New", monospace);
  font-size: 1.25rem;
  color: var(--text-primary, #f4e6c8);
  text-shadow: 2px 2px 0px var(--pixel-ink, #22050c);
  margin: 0;
`;

const FallbackMessage = styled.p`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", "Courier New", monospace);
  font-size: 0.9rem;
  line-height: 1.5;
  color: var(--text-secondary, #e5c07b);
  margin: 0;
`;

const ReloadButton = styled.button`
  margin-top: 0.5rem;
  padding: 0.75rem 1.5rem;
  background-color: var(--bg-outer-beige, #ead7b3);
  color: var(--text-on-beige, #2b0912);
  border: 2px solid var(--pixel-ink, #22050c);
  box-shadow: var(--pixel-shadow, 4px 4px 0px 0px #22050c);
  font-family: var(--font-pixel-display, "Silkscreen", "Courier New", monospace);
  font-size: 0.85rem;
  font-weight: 700;
  cursor: pointer;

  &:hover {
    background-color: var(--border-hover, #fff6d6);
  }

  &:active {
    transform: translate(2px, 2px);
    box-shadow: var(--pixel-shadow-sm, 2px 2px 0px 0px #22050c);
  }
`;

export class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, errorInfo) {
    console.error("ErrorBoundary caught an error:", error, errorInfo);
  }

  handleReload = () => {
    if (typeof this.props.onReset === "function") {
      this.setState({ hasError: false });
      this.props.onReset();
      return;
    }

    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <FallbackWrapper role="alert">
          <FallbackPanel>
            <FallbackTitle>Algo deu errado</FallbackTitle>
            <FallbackMessage>
              Ocorreu um erro inesperado ao exibir esta tela. Recarregue a página para continuar.
            </FallbackMessage>
            <ReloadButton type="button" onClick={this.handleReload}>
              Recarregar página
            </ReloadButton>
          </FallbackPanel>
        </FallbackWrapper>
      );
    }

    return this.props.children;
  }
}
