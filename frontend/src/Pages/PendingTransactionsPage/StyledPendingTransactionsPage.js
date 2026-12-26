import styled from "styled-components";

export const StyledPendingPage = styled.div`
  width: 100%;
  max-width: 820px;
  margin: 0 auto;
  padding: 1.25rem 1rem 10.5rem;
  opacity: ${(props) => (props.fadeIn ? 1 : 0)};
  transition: opacity 0.35s ease;

  @media (min-width: 768px) {
    padding: 2.5rem 2rem 10rem;
  }
`;

export const SyncButton = styled.button`
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.45rem 0.8rem;
  background: var(--bg-surface, #380916);
  color: var(--border-gold, #E5C07B);
  border: 2px solid var(--border-gold, #E5C07B);
  box-shadow: 3px 3px 0px #22050C;
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.68rem;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;

  &:hover:not(:disabled) {
    background: #4C0D1F;
  }

  &:disabled {
    opacity: 0.6;
    cursor: wait;
  }
`;

export const PendingList = styled.div`
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
`;

export const PendingCard = styled.div`
  display: flex;
  align-items: center;
  gap: 0.75rem;
  width: 100%;
  padding: 0.85rem 1rem;
  background: ${(props) =>
    props.selected ? "var(--bg-card-hover, #7A1430)" : "var(--bg-card, #631027)"};
  border: 3px solid
    ${(props) =>
      props.selected ? "var(--border-gold, #E5C07B)" : "var(--border-beige, #EAD7B3)"};
  outline: 2px solid #22050C;
  box-shadow: 4px 4px 0px #22050C;
  cursor: pointer;
  transition: transform 0.1s ease, box-shadow 0.1s ease, background 0.15s ease;

  &:hover {
    background: var(--bg-card-hover, #7A1430);
    transform: translate(-1px, -1px);
    box-shadow: 5px 5px 0px #22050C;
  }
`;

export const PendingCheckbox = styled.input.attrs({ type: "checkbox" })`
  width: 20px;
  height: 20px;
  min-width: 20px;
  accent-color: var(--border-gold, #E5C07B);
  cursor: pointer;
  font-size: 1rem;
`;

export const PendingBody = styled.div`
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 0;
  flex: 1;
`;

export const PendingDesc = styled.span`
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--text-primary, #F4E6C8);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
`;

export const PendingMeta = styled.div`
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.4rem;
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.7rem;
  color: var(--text-tertiary, #D6BC8B);
`;

export const StatusChip = styled.span`
  padding: 0.08rem 0.35rem;
  border: 1px solid var(--border-gold, #E5C07B);
  color: var(--border-gold, #E5C07B);
  font-size: 0.62rem;
  font-weight: 700;
  text-transform: uppercase;
`;

export const PendingAmount = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.9rem;
  font-weight: 700;
  color: var(--text-primary, #F4E6C8);
  white-space: nowrap;
`;

export const SelectionActionBar = styled.div`
  position: fixed;
  left: 50%;
  transform: translateX(-50%);
  bottom: calc(5.2rem + env(safe-area-inset-bottom, 0px));
  width: calc(100% - 1.5rem);
  max-width: 780px;
  z-index: 95;
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  padding: 0.75rem 0.9rem;
  background: var(--bg-surface, #380916);
  border: 3px solid var(--border-gold, #E5C07B);
  outline: 2px solid #22050C;
  box-shadow: 5px 5px 0px #22050C;

  @media (min-width: 640px) {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
  }

  @media (min-width: 1024px) {
    bottom: 1.75rem;
  }
`;

export const SelectionSummary = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.76rem;
  font-weight: 700;
  color: var(--border-gold, #E5C07B);
`;

export const SelectionButtons = styled.div`
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.45rem;
`;

export const BarBtn = styled.button`
  padding: 0.45rem 0.75rem;
  border: 2px solid #22050C;
  box-shadow: 2px 2px 0px #22050C;
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.68rem;
  font-weight: 700;
  cursor: pointer;
  background: ${(props) =>
    props.variant === "danger"
      ? "#9F1239"
      : props.variant === "secondary"
        ? "var(--bg-card, #631027)"
        : "var(--border-gold, #E5C07B)"};
  color: ${(props) =>
    props.variant === "danger" || props.variant === "secondary"
      ? "#FFF8E7"
      : "#22050C"};
`;

export const StatusBanner = styled.p`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.78rem;
  color: var(--border-gold, #E5C07B);
  background: rgba(34, 5, 12, 0.7);
  border: 2px solid var(--border-subtle, #8A5B63);
  padding: 0.55rem 0.85rem;
  margin: 0 0 1rem;
`;
