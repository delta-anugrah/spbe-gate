"use client";

import { useEffect, useRef } from "react";
import { type SwipeTrack, type SwipeWay, swipeWay } from "@/lib/swipe";

// Elements that own their sideways drags; data-no-swipe marks any other.
const OWN_DRAG =
  "input, textarea, select, [contenteditable]:not([contenteditable='false']), canvas, video, iframe, [role='slider'], [data-no-swipe]";
// An open modal, popover or the pages drawer: they handle their own gestures.
const OPEN_LAYER = "dialog[open], [aria-modal='true'], :popover-open, [data-menu='open']";
const TOUCH = ["touchstart", "touchmove", "touchend", "touchcancel"] as const;

type Start = { x: number; y: number; at: number } | null;
type Handlers = Record<(typeof TOUCH)[number], (e: TouchEvent) => void>;

function scrollsSideways(from: Element): boolean {
  for (
    let el: Element | null = from;
    el && el !== document.documentElement;
    el = el.parentElement
  ) {
    const { overflowX } = getComputedStyle(el);
    if ((overflowX === "auto" || overflowX === "scroll") && el.scrollWidth > el.clientWidth)
      return true;
  }
  return false;
}

function mayStart(target: EventTarget | null): boolean {
  if (!(target instanceof Element) || document.querySelector(OPEN_LAYER)) return false;
  return !target.closest(OWN_DRAG) && !scrollsSideways(target);
}

/** Only history inside the app: the Navigation API leaves out other sites and the tab's first page. */
function canGo(way: SwipeWay): boolean {
  if (!("navigation" in window)) return false;
  return way === "back" ? window.navigation.canGoBack : window.navigation.canGoForward;
}

function trackOf(start: Start, e: TouchEvent): SwipeTrack | null {
  const touch = e.changedTouches[0];
  if (!start || !touch) return null;
  const { clientX: x, clientY: y } = touch;
  return { x0: start.x, y0: start.y, x, y, ms: e.timeStamp - start.at, width: window.innerWidth };
}

/** The four touch listeners of one gesture at a time; `show` points the arrow, or hides it with null. */
function gesture(show: (way: SwipeWay | null) => void): Handlers {
  let start: Start = null;
  const stop = (): void => {
    start = null;
    show(null);
  };
  return {
    touchstart: (e) => {
      const touch = e.touches[0];
      stop();
      if (e.touches.length === 1 && touch && mayStart(e.target))
        start = { x: touch.clientX, y: touch.clientY, at: e.timeStamp };
    },
    touchmove: (e) => {
      if (e.touches.length > 1) start = null;
      const s = trackOf(start, e);
      show(s && swipeWay({ ...s, ms: 0 }));
    },
    touchend: (e) => {
      const s = trackOf(start, e);
      const way = s && swipeWay(s);
      stop();
      if (way === "back" && canGo(way)) history.back();
      if (way === "forward" && canGo(way)) history.forward();
    },
    touchcancel: stop,
  };
}

/** One-finger swipe across any page: left to right goes back, right to left forward; an arrow shows where it goes. */
export function SwipeNav() {
  const hint = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = hint.current;
    if (!el) return;
    const on = gesture((way) => {
      el.dataset.way = way && canGo(way) ? way : "";
    });
    for (const type of TOUCH) window.addEventListener(type, on[type], { passive: true });
    return () => {
      for (const type of TOUCH) window.removeEventListener(type, on[type]);
    };
  }, []);
  return (
    <div ref={hint} className="swipe-hint" aria-hidden="true">
      <svg viewBox="0 0 24 24">
        <path d="M19 12H5M11 6l-6 6 6 6" />
      </svg>
    </div>
  );
}
