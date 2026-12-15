import type { MouseEvent } from "react";

/** A table row that opens its detail on a click anywhere in it; a click on a control inside the row (its ⋯ menu, a button, a link) keeps its own action. The row's menu stays the keyboard's way in. */
export function rowOpen(open: () => void) {
  return {
    className: "row-open",
    onClick: (e: MouseEvent<HTMLTableRowElement>) => {
      if (e.target instanceof Element && e.target.closest("button, a, input, select, [popover]"))
        return;
      open();
    },
  };
}
