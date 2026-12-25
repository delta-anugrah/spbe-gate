// Line icons of the modals (24px grid, stroke drawn by the CSS); the ones a button also shows come from its set
import { ButtonIcon } from "./button-icon";

export function IconAlert() {
  return <ButtonIcon name="alert" />;
}

export function IconInfo() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5.5M12 7.5v.01" />
    </svg>
  );
}

export function IconLock() {
  return <ButtonIcon name="lock" />;
}

export function IconCheck() {
  return <ButtonIcon name="check" />;
}

export function IconClose() {
  return <ButtonIcon name="close" />;
}
