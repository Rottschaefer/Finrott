import styled from "styled-components";

export const ToggleButton = styled.button`
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: ${(props) => (props.$variant === "hero" ? "28px" : "32px")};
  height: ${(props) => (props.$variant === "hero" ? "28px" : "32px")};
  padding: 0;
  border-radius: 0px;
  cursor: pointer;
  color: var(--border-beige, #ead7b3);
  border: 2px solid var(--border-beige, #ead7b3);
  background: ${(props) =>
    props.$variant === "hero"
      ? props.$hidden
        ? "#22050c"
        : "rgba(34, 5, 12, 0.55)"
      : props.$hidden
        ? "var(--bg-card-hover, #4d0d1f)"
        : "var(--bg-surface, #380916)"};
  box-shadow: 2px 2px 0px var(--pixel-ink, #22050c);
  transition: transform 0.1s ease, box-shadow 0.1s ease, background 0.1s ease;

  svg {
    width: ${(props) => (props.$variant === "hero" ? "14px" : "15px")};
    height: ${(props) => (props.$variant === "hero" ? "14px" : "15px")};
  }

  &:hover {
    background: var(--border-beige, #ead7b3);
    color: var(--pixel-ink, #22050c);
  }

  &:active {
    transform: translate(2px, 2px);
    box-shadow: 0px 0px 0px var(--pixel-ink, #22050c);
  }

  &:focus-visible {
    outline: 2px solid #fff6d6;
    outline-offset: 2px;
  }
`;
