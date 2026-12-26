import React from "react";
import { FaEye, FaEyeSlash } from "react-icons/fa6";
import { usePrivacyMode } from "../../utils/privacyMode";
import { ToggleButton } from "./StyledPrivacyToggle";

export const PrivacyToggle = ({ variant = "default" }) => {
  const { hideValues, toggleHideValues } = usePrivacyMode();
  const label = hideValues ? "Mostrar valores" : "Ocultar valores";

  return (
    <ToggleButton
      type="button"
      $variant={variant}
      $hidden={hideValues}
      onClick={toggleHideValues}
      aria-label={label}
      title={label}
      aria-pressed={hideValues}
    >
      {hideValues ? <FaEyeSlash aria-hidden="true" /> : <FaEye aria-hidden="true" />}
    </ToggleButton>
  );
};
