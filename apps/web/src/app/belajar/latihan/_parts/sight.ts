/** Reads the page for the spotlight: where a part is, what is in sight, how far to scroll. */

import { type Box, clip, grow, scrollBy, type Size } from "@/lib/learn/spot";

export const PAD = 8; // around the lit part
const NO_SCROLL = 2; // px: not worth moving the page for
export const FAR = 24; // a move longer than this glides, a shorter one follows at once

export const boxOf = (el: Element): Box => {
  const r = el.getBoundingClientRect();
  return { x: r.x, y: r.y, w: r.width, h: r.height };
};
export const sizeOf = (el: HTMLElement): Size => ({ w: el.offsetWidth, h: el.offsetHeight });
export const list = (b: Box): number[] => [b.x, b.y, b.w, b.h];
export const unlist = ([x = 0, y = 0, w = 0, h = 0]: readonly number[]): Box => ({ x, y, w, h });

export const find = (selector: string | null): Element | null =>
  selector === null
    ? null
    : ([...document.querySelectorAll(selector)].find((el) => el.checkVisibility()) ?? null);

/** The part of the window in sight: less the on-screen keyboard. */
export function sight(): Box {
  const v = window.visualViewport;
  if (!v) return { x: 0, y: 0, w: window.innerWidth, h: window.innerHeight };
  return { x: v.offsetLeft, y: v.offsetTop, w: v.width, h: v.height };
}

function scrollerOf(el: Element): Element {
  for (let at = el.parentElement; at && at !== document.body; at = at.parentElement) {
    const { overflowY } = getComputedStyle(at);
    if ((overflowY === "auto" || overflowY === "scroll") && at.scrollHeight > at.clientHeight)
      return at;
  }
  return document.documentElement;
}

/** What of a drawer or form is in sight: less the bars that stand over its ends. */
function viewOf(scroller: Element, all: Box): Box {
  const view = clip(boxOf(scroller), all);
  const top = scroller.querySelector(".modal-title");
  const foot = scroller.querySelector(".modal-actions, .sidebar-foot");
  const from = top ? Math.max(view.y, top.getBoundingClientRect().bottom) : view.y;
  const to = foot ? Math.min(view.y + view.h, boxOf(foot).y) : view.y + view.h;
  return { ...view, y: from, h: Math.max(0, to - from) };
}

/** What of the page is in sight: less the top bar. */
function pageView(el: Element, all: Box): Box {
  const bar = el.closest(".topbar") ? null : document.querySelector(".topbar");
  if (!bar) return all;
  const { bottom } = bar.getBoundingClientRect();
  return clip({ ...all, y: bottom }, all);
}

/** The buttons that stand over a form's end are always in sight themselves. */
const STANDING = ".modal-title, .modal-actions, .sidebar-foot";
const OVER_PAGE = "dialog, .sidebar"; // these do not move with the page

/** Where a scroller has to be so that the part can be lit with its card beside it; null: fine as it is. */
export function scrollTo(
  el: Element,
  card: HTMLElement,
): { scroller: Element; top: number } | null {
  const scroller = scrollerOf(el);
  const page = scroller === document.documentElement;
  if (el.closest(page ? OVER_PAGE : STANDING)) return null;
  const view = page ? pageView(el, sight()) : viewOf(scroller, sight());
  const light = grow(boxOf(el), PAD);
  // inside a drawer or a form the card may stand outside it: only the part itself has to be in view
  const by = scrollBy(light, page ? sizeOf(card) : { w: 0, h: 0 }, view);
  const top = Math.min(
    Math.max(0, scroller.scrollTop + by),
    scroller.scrollHeight - scroller.clientHeight,
  );
  return Math.abs(top - scroller.scrollTop) < NO_SCROLL ? null : { scroller, top };
}

/** Whether two boxes are further apart than a glide-less step. */
export const far = (a: Box, b: Box): boolean =>
  list(a).some((v, i) => Math.abs(v - (list(b)[i] ?? 0)) > FAR);
