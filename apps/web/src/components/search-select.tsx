"use client";

import { useTranslations } from "next-intl";
import {
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { ButtonIcon } from "@/components/button-icon";
import { matching, moveActive } from "@/lib/listbox";
import { usePopover } from "@/lib/use-popover";

export interface SearchOption {
  value: string;
  label: string;
}

interface SearchSelectProps {
  label: string;
  value: string;
  onValue: (value: string) => void;
  options: SearchOption[];
}

/** The open list's state: what is typed, the options left and the active one. */
function useSearch({ value, onValue, options }: SearchSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const { field, pop } = usePopover(open, () => setOpen(false), true);
  const shown = matching(options, query);
  const picked = options.findIndex((o) => o.value === value);
  const search = (text: string, at = 0) => {
    setQuery(text);
    setActive(at);
  };
  const show = () => {
    search("", Math.max(0, picked));
    setOpen(true);
  };
  const close = () => {
    setOpen(false);
    field.current?.focus();
  };
  const choose = (option?: SearchOption) => {
    if (!option) return;
    if (option.value !== value) onValue(option.value);
    close();
  };
  return {
    open,
    setOpen,
    query,
    active,
    setActive,
    shown,
    show,
    close,
    choose,
    search,
    field,
    pop,
  };
}

type Search = ReturnType<typeof useSearch>;

/** The open list's keys; Home, End, left and right stay the text cursor's. */
function onKey(e: KeyboardEvent, s: Search) {
  if (e.key === "Tab") return s.close(); // focus is back on the field, so Tab moves on from it
  if (e.key === "Escape") {
    e.stopPropagation(); // inside a modal, Esc closes the list, not the dialog
    s.close();
  } else if (e.key === "Enter") s.choose(s.shown[s.active]);
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const none = s.shown.map(() => false); // no option is disabled
    s.setActive(moveActive(e.key, s.active, none) ?? s.active);
  } else return;
  e.preventDefault();
}

/** The search box, focused as the list opens, and the active option kept in view. */
function useOpened(open: boolean, optionId: string) {
  const box = useRef<HTMLInputElement>(null);
  useLayoutEffect(() => {
    // not on a touch screen: its keyboard would cover the list before anything is read
    if (open && !window.matchMedia("(pointer: coarse)").matches) box.current?.focus();
  }, [open]);
  useEffect(() => {
    if (open) document.getElementById(optionId)?.scrollIntoView({ block: "nearest" });
  }, [open, optionId]);
  return box;
}

/** The app's select with a search box on top, for a long list; `Select` stays the one for a short list. */
export function SearchSelect(props: SearchSelectProps) {
  const id = useId();
  const s = useSearch(props);
  const { field, pop } = s;
  const optionId = `${id}-${s.active}`;
  const box = useOpened(s.open, optionId);
  const picked = props.options.find((o) => o.value === props.value);
  return (
    <span className="select">
      <button
        ref={field}
        type="button"
        role="combobox"
        aria-label={props.label}
        aria-haspopup="listbox"
        aria-expanded={s.open}
        aria-controls={id}
        onClick={() => (s.open ? s.setOpen(false) : s.show())}
        onKeyDown={(e) => (s.open ? onKey(e, s) : e.key === "ArrowDown" && s.show())}
      >
        <span>{picked?.label ?? "–"}</span>
      </button>
      <div ref={pop} popover="manual" className="select-list">
        <SearchBox id={id} optionId={optionId} box={box} s={s} />
        <SearchList id={id} s={s} label={props.label} value={props.value} />
      </div>
    </span>
  );
}

interface SearchBoxProps {
  id: string;
  optionId: string;
  box: RefObject<HTMLInputElement | null>;
  s: Search;
}

function SearchBox({ id, optionId, box, s }: SearchBoxProps) {
  const t = useTranslations("searchSelect");
  return (
    <>
      <label className="table-search">
        <ButtonIcon name="search" />
        <input
          ref={box}
          type="search"
          autoComplete="off"
          placeholder={t("search")}
          aria-label={t("search")}
          aria-controls={id}
          aria-activedescendant={s.shown.length > 0 ? optionId : undefined}
          value={s.query}
          onChange={(e) => s.search(e.target.value)}
          onKeyDown={(e) => onKey(e, s)}
        />
      </label>
      {s.shown.length === 0 && (
        <p className="hint" role="status">
          {t("none")}
        </p>
      )}
    </>
  );
}

interface SearchListProps {
  id: string;
  s: Search;
  label: string;
  value: string;
}

/** The matching options; the search box keeps focus. */
function SearchList({ id, s, label, value }: SearchListProps) {
  return (
    <div id={id} role="listbox" aria-label={label}>
      {s.shown.map((o, i) => (
        <div
          key={o.value}
          id={`${id}-${i}`}
          role="option"
          aria-selected={o.value === value}
          className={i === s.active ? "active" : undefined}
          onPointerDown={(e) => e.preventDefault()}
          onPointerMove={() => s.setActive(i)}
          onClick={() => s.choose(o)}
        >
          {o.label}
        </div>
      ))}
    </div>
  );
}
