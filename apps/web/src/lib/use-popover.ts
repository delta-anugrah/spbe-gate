"use client";

import { useLayoutEffect, useRef } from "react";

import { placeBelow } from "./listbox";

/** Puts `el` under `at`, or over it when there is more room above; it scrolls when neither side fits it. */
function place(el: HTMLElement, at: HTMLElement, matchWidth: boolean) {
  const box = at.getBoundingClientRect();
  if (matchWidth) el.style.minWidth = `${box.width}px`;
  el.style.maxHeight = "";
  const spot = placeBelow(
    box,
    { width: el.offsetWidth, height: el.scrollHeight },
    { width: window.innerWidth, height: window.innerHeight },
  );
  el.style.top = `${spot.top}px`;
  el.style.left = `${spot.left}px`;
  el.style.maxHeight = `${spot.maxHeight}px`;
}

/**
 * A field and its popover="manual" element (the top layer: above a modal, never clipped by it), shown next to the
 * field while `open` and kept there on scroll and resize. A press outside both closes it.
 */
export function usePopover(open: boolean, close: () => void, matchWidth = false) {
  const field = useRef<HTMLButtonElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const onClose = useRef(close);
  useLayoutEffect(() => {
    onClose.current = close;
  });
  useLayoutEffect(() => {
    const el = pop.current;
    const at = field.current;
    if (!open || !el || !at) return;
    el.showPopover();
    const follow = () => place(el, at, matchWidth);
    const outside = (e: PointerEvent) => {
      const target = e.target as Node;
      if (!el.contains(target) && !at.contains(target)) onClose.current();
    };
    const scrolled = (e: Event) => {
      if (!el.contains(e.target as Node)) follow();
    };
    follow();
    document.addEventListener("pointerdown", outside, true);
    window.addEventListener("resize", follow);
    window.addEventListener("scroll", scrolled, true);
    return () => {
      document.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("resize", follow);
      window.removeEventListener("scroll", scrolled, true);
      if (el.matches(":popover-open")) el.hidePopover();
    };
  }, [open, matchWidth]);
  return { field, pop };
}
