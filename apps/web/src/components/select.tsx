"use client";

import {
  Children,
  isValidElement,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import { keyAction, moveActive, typeAhead } from "@/lib/listbox";
import { usePopover } from "@/lib/use-popover";

interface Option {
  value: string;
  label: string;
  disabled: boolean;
}

interface OptionProps {
  value?: string | number;
  disabled?: boolean;
  children?: ReactNode;
}

const TYPE_AHEAD_MS = 500;

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  return "";
}

/** The <option> children as data, so a Select keeps the markup a native select takes. */
function optionsOf(children: ReactNode): Option[] {
  return Children.toArray(children).flatMap((child) => {
    if (!isValidElement<OptionProps>(child) || child.type !== "option") return [];
    const label = textOf(child.props.children);
    const { value, disabled } = child.props;
    return [{ value: String(value ?? label), label, disabled: Boolean(disabled) }];
  });
}

/** A plain input, not type=hidden, under a custom field: it carries the value and `required` into the form's own check. */
export function FieldProxy(props: {
  field: RefObject<HTMLButtonElement | null>;
  name?: string;
  value: string;
  required?: boolean;
}) {
  if (props.name === undefined && !props.required) return null;
  return (
    <input
      className="field-proxy"
      tabIndex={-1}
      aria-hidden="true"
      name={props.name}
      value={props.value}
      required={props.required}
      onChange={() => undefined}
      onFocus={() => props.field.current?.focus()}
    />
  );
}

/** The list's state and the field's keys: open it, move in it, choose, close, find by typing. */
function useListbox(options: Option[], picked: number, pick: (option: Option) => void) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef({ text: "", at: 0 });
  const disabled = options.map((o) => o.disabled);
  const show = (at: number) => {
    setActive(at);
    setOpen(true);
  };
  const choose = (at: number) => {
    const option = options[at];
    if (option && !option.disabled) pick(option);
    setOpen(false);
  };
  const find = (key: string, typing: boolean, at: number) => {
    typed.current = { text: (typing ? typed.current.text : "") + key, at };
    const labels = options.map((o) => o.label);
    const found = typeAhead(labels, disabled, open ? active : picked, typed.current.text);
    if (found !== null) show(found);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.ctrlKey || e.metaKey) return;
    const typing = typed.current.text !== "" && e.timeStamp - typed.current.at < TYPE_AHEAD_MS;
    const action = keyAction(e.key, open, typing, e.altKey);
    if (action === null) return;
    if (action !== "commit") e.preventDefault();
    if (action === "close") e.stopPropagation(); // inside a modal, Esc closes the list, not the dialog
    const run = {
      close: () => setOpen(false),
      choose: () => choose(active),
      commit: () => choose(active),
      open: () => show(picked >= 0 ? picked : (moveActive("Home", -1, disabled) ?? -1)),
      move: () => show(moveActive(e.key, open ? active : -1, disabled) ?? active),
      type: () => find(e.key, typing, e.timeStamp),
    };
    run[action]();
  };
  return { open, setOpen, active, setActive, show, choose, onKey };
}

interface SelectListProps {
  id: string;
  pop: RefObject<HTMLDivElement | null>;
  label?: string;
  options: Option[];
  picked: number;
  active: number;
  setActive: (at: number) => void;
  choose: (at: number) => void;
}

/** The popover list; the field keeps focus, the active option is aria-activedescendant. */
function SelectList({
  id,
  pop,
  label,
  options,
  picked,
  active,
  setActive,
  choose,
}: SelectListProps) {
  return (
    <div
      ref={pop}
      id={id}
      popover="manual"
      role="listbox"
      aria-label={label}
      className="select-list"
    >
      {options.map((o, i) => (
        <div
          key={o.value}
          id={`${id}-${i}`}
          role="option"
          aria-selected={i === picked}
          aria-disabled={o.disabled || undefined}
          className={i === active ? "active" : undefined}
          onPointerDown={(e) => e.preventDefault()} // the field keeps focus
          onPointerMove={() => !o.disabled && setActive(i)}
          onClick={(e) => {
            e.preventDefault(); // inside a <label>: no second click on the field
            choose(i);
          }}
        >
          {o.label}
        </div>
      ))}
    </div>
  );
}

interface SelectProps {
  value: string | number;
  onValue: (value: string) => void;
  children: ReactNode; // <option value="…">label</option>, as in a native select
  name?: string;
  id?: string;
  required?: boolean;
  disabled?: boolean;
  "aria-label"?: string;
}

/**
 * The app's one select: a field that opens a small list under it (the platform's own popup filled the screen on
 * Mac and Android). ARIA select-only combobox: arrows, Home/End, Enter, Escape and typing a name's first letters.
 */
export function Select({ value, onValue, children, name, required, ...rest }: SelectProps) {
  const options = optionsOf(children);
  const current = String(value);
  const picked = options.findIndex((o) => o.value === current);
  const list = useListbox(options, picked, (o) => {
    if (o.value !== current) onValue(o.value);
  });
  const { field, pop } = usePopover(list.open, () => list.setOpen(false), true);
  const listId = useId();
  const optionId = (at: number) => `${listId}-${at}`;

  useEffect(() => {
    if (list.open && list.active >= 0) {
      document.getElementById(optionId(list.active))?.scrollIntoView({ block: "nearest" });
    }
  });

  return (
    <span className="select">
      <button
        {...rest}
        ref={field}
        type="button"
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={list.open}
        aria-controls={listId}
        aria-activedescendant={list.open && list.active >= 0 ? optionId(list.active) : undefined}
        onClick={() => (list.open ? list.setOpen(false) : list.show(picked))}
        onKeyDown={list.onKey}
      >
        <span className={picked >= 0 ? undefined : "muted"}>{options[picked]?.label ?? "–"}</span>
      </button>
      <FieldProxy
        field={field}
        name={name}
        value={picked >= 0 ? current : ""}
        required={required}
      />
      <SelectList
        id={listId}
        pop={pop}
        label={rest["aria-label"]}
        options={options}
        picked={picked}
        active={list.active}
        setActive={list.setActive}
        choose={list.choose}
      />
    </span>
  );
}
