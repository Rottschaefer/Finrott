import styled from "styled-components";

export const SourceBox = styled.div`
  background: var(--bg-surface, #380916);
  border: 2px solid var(--border-gold, #E5C07B);
  box-shadow: 3px 3px 0px var(--pixel-ink, #22050C);
  padding: 0.65rem 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
`;

export const SourceTitle = styled.span`
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--border-gold, #E5C07B);
`;

export const SourceSub = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.74rem;
  color: var(--text-tertiary, #D6BC8B);
  word-break: break-word;
`;

export const SecondaryActionButton = styled.button`
  width: 100%;
  height: 42px;
  border-radius: 0px !important;
  background: var(--bg-surface, #380916);
  border: 2px solid var(--border-gold, #E5C07B);
  outline: 2px solid var(--pixel-ink, #22050C);
  color: var(--text-primary, #F4E6C8);
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.72rem;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  box-shadow: 4px 4px 0px var(--pixel-ink, #22050C);
  cursor: pointer;
  opacity: ${(props) => (props.disabled ? 0.6 : 1)};

  &:hover:not(:disabled) {
    background: #4C0D1F;
    transform: translate(-1px, -1px);
    box-shadow: 5px 5px 0px var(--pixel-ink, #22050C);
  }

  &:active:not(:disabled) {
    transform: translate(2px, 2px);
    box-shadow: 2px 2px 0px var(--pixel-ink, #22050C);
  }
`;

export const HintText = styled.p`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.72rem;
  color: var(--text-tertiary, #D6BC8B);
  margin: 0;
`;

export const ErrorBox = styled.p`
  color: var(--bg-beige-light, #F4E6C8);
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.78rem;
  font-weight: 700;
  text-align: center;
  background: #9F1239;
  padding: 0.5rem;
  border: 2px solid var(--border-beige, #EAD7B3);
  box-shadow: 3px 3px 0px var(--pixel-ink, #22050C);
  margin: 0;
`;

export const BundleItemsBox = styled.div`
  background: var(--bg-surface, #380916);
  border: 2px solid var(--border-subtle, #8A5B63);
  padding: 0.6rem 0.7rem;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  max-height: 170px;
  overflow-y: auto;
`;

export const BundleItemRow = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding-bottom: 0.35rem;
  border-bottom: 1px dashed rgba(234, 215, 179, 0.25);

  &:last-child {
    border-bottom: none;
    padding-bottom: 0;
  }
`;

export const BundleItemDesc = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.74rem;
  color: var(--text-primary, #F4E6C8);
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
`;

export const BundleItemAmount = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--border-gold, #E5C07B);
  white-space: nowrap;
`;

export const SourceTag = styled.span`
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.62rem;
  font-weight: 700;
  padding: 0.08rem 0.3rem;
  border: 1px solid
    ${(props) => (props.manual ? "var(--border-beige, #EAD7B3)" : "var(--border-gold, #E5C07B)")};
  color: ${(props) =>
    props.manual ? "var(--text-primary, #F4E6C8)" : "var(--border-gold, #E5C07B)"};
  text-transform: uppercase;
  flex-shrink: 0;
`;

export const ManualAdderRow = styled.div`
  display: grid;
  grid-template-columns: 1fr 110px auto;
  gap: 0.45rem;
  align-items: center;

  @media (max-width: 480px) {
    grid-template-columns: 1fr;
  }
`;

export const MiniBtn = styled.button`
  height: 42px;
  padding: 0 0.75rem;
  background: ${(props) => (props.danger ? "#9F1239" : "var(--border-gold, #E5C07B)")};
  color: ${(props) => (props.danger ? "#FFF8E7" : "#22050C")};
  border: 2px solid #22050C;
  box-shadow: 2px 2px 0px #22050C;
  font-family: var(--font-pixel-display, "Silkscreen", monospace);
  font-size: 0.68rem;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
`;

export const TotalPreviewBox = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.55rem 0.75rem;
  background: rgba(34, 5, 12, 0.65);
  border: 2px solid var(--border-gold, #E5C07B);
  font-family: var(--font-pixel-mono, "IBM Plex Mono", monospace);
  font-size: 0.78rem;
  color: var(--text-primary, #F4E6C8);

  strong {
    font-family: var(--font-pixel-display, "Silkscreen", monospace);
    color: var(--border-gold, #E5C07B);
  }
`;
