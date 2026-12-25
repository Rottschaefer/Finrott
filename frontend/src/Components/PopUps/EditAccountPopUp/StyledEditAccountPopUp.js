import styled from "styled-components";

export const ModalContent = styled.div`
  position: relative;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
`;

export const PreviewSection = styled.div`
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
`;

export const HelperCaption = styled.p`
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 0.72rem;
  color: var(--text-tertiary, #D6BC8B);
`;

export const SwatchGrid = styled.div`
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.25rem;
`;

export const PaletteSwatch = styled.button`
  position: relative;
  width: 32px;
  height: 32px;
  border-radius: 0px !important;
  background: ${(props) => props.$color};
  border: ${(props) =>
    props.$isSelected
      ? "3px solid var(--border-hover, #FFF6D6)"
      : "2px solid var(--pixel-ink, #22050C)"};
  box-shadow: ${(props) =>
    props.$isSelected
      ? "2px 2px 0px var(--pixel-ink, #22050C)"
      : "none"};
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: transform 0.1s ease;

  &:hover {
    transform: translate(-1px, -1px);
    border-color: var(--border-beige, #EAD7B3);
  }
`;

export const SelectedDot = styled.span`
  width: 8px;
  height: 8px;
  background: ${(props) => (props.$dark ? "#22050C" : "#FFF6D6")};
`;

export const FreeColorLabel = styled.label`
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  height: 32px;
  padding: 0 0.65rem;
  background: var(--bg-card, #631027);
  border: ${(props) =>
    props.$isSelected
      ? "3px solid var(--border-hover, #FFF6D6)"
      : "2px solid var(--border-gold, #E5C07B)"};
  color: var(--text-secondary, #E5C07B);
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 0.72rem;
  font-weight: 700;
  cursor: pointer;
  overflow: hidden;
  transition: transform 0.1s ease;

  &:hover {
    transform: translate(-1px, -1px);
  }
`;

export const HiddenColorInput = styled.input`
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
  border: 0;
  padding: 0;
`;

export const FreeColorDot = styled.span`
  width: 10px;
  height: 10px;
  border: 1px solid var(--pixel-ink, #22050C);
  background: ${(props) => props.$color};
`;

export const SecondaryActionsRow = styled.div`
  display: flex;
  gap: 0.65rem;
  width: 100%;
`;

export const SecondaryButton = styled.button`
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 0.6rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  background: ${(props) =>
    props.$danger ? "var(--accent-ruby, #9F1239)" : "var(--bg-card, #631027)"};
  color: var(--text-primary, #F4E6C8);
  border: 2px solid
    ${(props) =>
      props.$danger ? "var(--border-beige, #EAD7B3)" : "var(--border-subtle, #D6BC8B)"};
  box-shadow: 3px 3px 0px var(--pixel-ink, #22050C);
  font-family: var(--font-pixel-display, 'Silkscreen', monospace);
  font-size: 0.72rem;
  font-weight: 700;
  opacity: ${(props) => (props.disabled ? 0.6 : 1)};
  transition: transform 0.1s ease, box-shadow 0.1s ease;

  &:hover:not(:disabled) {
    transform: translate(-1px, -1px);
    box-shadow: 4px 4px 0px var(--pixel-ink, #22050C);
  }
`;

export const DeleteConfirmBox = styled.div`
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  padding: 0.85rem;
  background: var(--accent-ruby, #9F1239);
  border: 2px solid var(--border-beige, #EAD7B3);
  box-shadow: 4px 4px 0px var(--pixel-ink, #22050C);
`;

export const DeleteConfirmTitle = styled.h4`
  font-family: var(--font-pixel-display, 'Silkscreen', monospace);
  font-size: 0.8rem;
  color: var(--text-primary, #F4E6C8);
  text-shadow: 1px 1px 0px var(--pixel-ink, #22050C);
`;

export const DeleteConfirmText = styled.p`
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 0.75rem;
  line-height: 1.4;
  color: var(--text-primary, #F4E6C8);
`;

export const ConfirmButtonsRow = styled.div`
  display: flex;
  gap: 0.65rem;
  width: 100%;
`;

export const ConfirmActionButton = styled.button`
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 0.6rem;
  background: ${(props) =>
    props.$primary ? "var(--bg-outer-beige, #EAD7B3)" : "var(--bg-surface, #380916)"};
  color: ${(props) =>
    props.$primary ? "var(--pixel-ink, #22050C)" : "var(--text-primary, #F4E6C8)"};
  border: 2px solid
    ${(props) =>
      props.$primary ? "var(--pixel-ink, #22050C)" : "var(--border-beige, #EAD7B3)"};
  font-family: var(--font-pixel-display, 'Silkscreen', monospace);
  font-size: 0.7rem;
  font-weight: 700;
  opacity: ${(props) => (props.disabled ? 0.6 : 1)};
`;

export const ErrorBanner = styled.p`
  color: var(--bg-beige-light, #F4E6C8);
  font-family: var(--font-pixel-mono, 'IBM Plex Mono', monospace);
  font-size: 0.78rem;
  font-weight: 700;
  text-align: center;
  background: #9F1239;
  padding: 0.5rem;
  border: 2px solid var(--border-beige, #EAD7B3);
  box-shadow: 3px 3px 0px var(--pixel-ink, #22050C);
`;
