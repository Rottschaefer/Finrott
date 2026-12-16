import { useEffect } from "react";
import {
  StyledRootPopUp,
  StyledRootPopUpBackground,
} from "./StyledRootPopUp.js";

export const RootPopUp = ({ children, setShowPopUp, showPopUp }) => {
  useEffect(() => {
    if (!showPopUp) return undefined;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setShowPopUp(false);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [showPopUp, setShowPopUp]);

  return (
    <>
      <StyledRootPopUp showPopUp={showPopUp}>{children}</StyledRootPopUp>
      <StyledRootPopUpBackground
        showPopUp={showPopUp}
        onClick={() => setShowPopUp(false)}
      />
    </>
  );
};
