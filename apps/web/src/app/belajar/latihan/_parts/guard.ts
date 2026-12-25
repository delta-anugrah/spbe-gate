/** What a hand on the tablet may do beside the lesson: scroll and keys only where it asks for them. */

const OWN = ".tour-card, .select-list"; // they scroll on their own

const button = (el: Element): boolean =>
  el.matches("button, a, input[type=checkbox], [role=button]");

/** Whether the key may act: Escape would close a form the lesson needs, Enter or Space press what is not lit. */
function mayPress(e: KeyboardEvent, lit: (el: Node) => boolean): boolean {
  if (!(e.target instanceof Element)) return true;
  if (e.key === "Escape") return false;
  if (e.key !== "Enter" && e.key !== " ") return true;
  if (e.target.closest(".tour") || e.target.matches("[role=combobox]")) return true;
  if (button(e.target)) return lit(e.target);
  return e.key === " "; // Enter in a field would send its form
}

const BURST_MS = 1000;

/** Whether a press on "Keluar latihan" is only the tail of quick taps on something else: the card came up under the finger. */
export function strays(): (onLeave: boolean, at: number) => boolean {
  let last = -Infinity;
  return (onLeave, at) => {
    const stray = onLeave && at - last < BURST_MS;
    last = at;
    return stray;
  };
}

/** Holds the page still under the lesson until the returned stop. */
export function guard(lit: (el: Node) => boolean): () => void {
  const held = new AbortController();
  const on = { capture: true, passive: false, signal: held.signal };
  const hold = (e: Event): void => {
    if (!(e.target instanceof Element && e.target.closest(OWN))) e.preventDefault();
  };
  const refuse = (e: Event): void => {
    e.preventDefault();
    e.stopPropagation();
  };
  const stray = strays();
  document.addEventListener("wheel", hold, on);
  document.addEventListener("touchmove", hold, on);
  document.addEventListener("cancel", refuse, on); // the tablet's back button on an open form
  const press = (e: MouseEvent): void => {
    if (!(e.target instanceof Element)) return;
    if (stray(e.target.closest(".tour-leave") !== null, e.timeStamp)) refuse(e);
  };
  document.addEventListener("click", press, on);
  document.addEventListener("keydown", (e) => mayPress(e, lit) || refuse(e), on);
  return () => held.abort();
}

/** Types a sample into the lit field the way a hand would: React listens to the native setter's event. */
export function type(target: string, text: string): void {
  const el = document.querySelector(target);
  const field = el instanceof HTMLInputElement ? el : el?.querySelector("input");
  if (!field) return;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(field, text);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}
