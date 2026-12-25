/** The on-screen keyboard and the room it leaves: the card as a low strip, or only its title and buttons. */

import { sight } from "./sight";

const TIGHT = "tight";
const BARE = "bare";
const KEYBOARD = 120; // px: more than Chrome's own bars ever take

const typing = (): boolean => window.innerHeight - sight().h > KEYBOARD;

/** Puts the on-screen keyboard away when the part to light is not the field it types in (a page may focus one itself). */
export function stopTyping(el: Element): void {
  const at = document.activeElement;
  if (at instanceof HTMLElement && at.matches("input, textarea") && !el.contains(at)) at.blur();
}

/** Gives the card the largest of its sizes that has room. Only while it is out of sight. */
export function trim(card: HTMLElement, hasRoom: () => boolean): void {
  card.classList.remove(TIGHT, BARE);
  if (hasRoom()) return;
  card.classList.add(TIGHT);
  if (typing() && !hasRoom()) card.classList.add(BARE);
}

/** Whether the card has the size it should: `trim` could give it nothing better now. */
export function trimmed(card: HTMLElement, hasRoom: () => boolean): boolean {
  if (card.classList.contains(BARE)) return typing(); // the keyboard went away: the whole text again
  return hasRoom() || (!typing() && card.classList.contains(TIGHT));
}
