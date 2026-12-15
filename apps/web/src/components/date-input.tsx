"use client";

import { useTranslations } from "next-intl";
import {
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react";

import {
  addDays,
  addMonths,
  clampDay,
  inRange,
  isDay,
  monthGrid,
  monthOf,
  weekEdge,
} from "@/lib/calendar";
import { todayWib } from "@/lib/clock";
import { DAY } from "@/lib/format";
import { usePopover } from "@/lib/use-popover";

import { FieldProxy } from "./select";

const WEEK = 7;
const YEAR = 12; // months
const A_MONDAY = "2024-01-01";
const MONTH = new Intl.DateTimeFormat("id-ID", { month: "long", year: "numeric", timeZone: "UTC" });
const WEEKDAY = new Intl.DateTimeFormat("id-ID", { weekday: "short", timeZone: "UTC" });
const utc = (day: string): Date => new Date(`${day}T00:00:00Z`);
const WEEKDAYS = Array.from({ length: WEEK }, (_, i) => WEEKDAY.format(utc(addDays(A_MONDAY, i))));
const dayName = (day: string): string => DAY.format(new Date(`${day}T00:00:00+07:00`));

// a key in the days: where the focused day goes; with Shift, Page Up/Down go a year
const MOVES: Record<string, (day: string, shift: boolean) => string> = {
  ArrowLeft: (d) => addDays(d, -1),
  ArrowRight: (d) => addDays(d, 1),
  ArrowUp: (d) => addDays(d, -WEEK),
  ArrowDown: (d) => addDays(d, WEEK),
  Home: (d) => weekEdge(d, "start"),
  End: (d) => weekEdge(d, "end"),
  PageUp: (d, shift) => addMonths(d, shift ? -YEAR : -1),
  PageDown: (d, shift) => addMonths(d, shift ? YEAR : 1),
};

interface CalendarProps {
  value: string;
  min?: string;
  max?: string;
  onPick: (day: string) => void;
}

interface DaysProps extends CalendarProps {
  focus: string;
  today: string;
  move: (day: string, byKey: boolean) => void;
}

/** Six weeks, Monday first; the focused day is the one Tab reaches. */
function Days({ value, min, max, onPick, focus, today, move }: DaysProps) {
  const month = monthOf(focus);
  const onKey = (e: KeyboardEvent) => {
    const to = MOVES[e.key];
    if (!to) return;
    e.preventDefault();
    move(to(focus, e.shiftKey), true);
  };
  return (
    <div className="calendar-grid" onKeyDown={onKey}>
      {WEEKDAYS.map((w) => (
        <span key={w} className="calendar-weekday" aria-hidden="true">
          {w}
        </span>
      ))}
      {monthGrid(focus).map((day) => (
        <button
          key={day}
          type="button"
          data-day={day}
          tabIndex={day === focus ? 0 : -1}
          className={monthOf(day) === month ? undefined : "out"}
          aria-label={dayName(day)}
          aria-pressed={day === value}
          aria-current={day === today ? "date" : undefined}
          disabled={!inRange(day, min, max)}
          onClick={() => onPick(day)}
        >
          {Number(day.split("-").at(-1))}
        </button>
      ))}
    </div>
  );
}

/** One month: arrows move by day and week, Page Up/Down by month; Kosongkan and Hari ini below. */
function Calendar(props: CalendarProps) {
  const { value, min, max, onPick } = props;
  const t = useTranslations("calendar");
  const today = todayWib();
  const [focus, setFocus] = useState(clampDay(isDay(value) ? value : today, min, max));
  const box = useRef<HTMLDivElement>(null);
  const keyed = useRef(true); // focus follows the day on opening and after a key, not after the month buttons

  useEffect(() => {
    if (keyed.current) box.current?.querySelector<HTMLElement>(`[data-day="${focus}"]`)?.focus();
  }, [focus]);

  const move = (day: string, byKey: boolean) => {
    keyed.current = byKey;
    setFocus(clampDay(day, min, max));
  };
  return (
    <div ref={box}>
      <div className="calendar-head">
        <button
          type="button"
          aria-label={t("prevMonth")}
          onClick={() => move(addMonths(focus, -1), false)}
        >
          ‹
        </button>
        <b aria-live="polite">{MONTH.format(utc(monthOf(focus)))}</b>
        <button
          type="button"
          aria-label={t("nextMonth")}
          onClick={() => move(addMonths(focus, 1), false)}
        >
          ›
        </button>
      </div>
      <Days {...props} focus={focus} today={today} move={move} />
      <div className="calendar-foot">
        <button type="button" disabled={!value} onClick={() => onPick("")}>
          {t("clear")}
        </button>
        <button type="button" disabled={!inRange(today, min, max)} onClick={() => onPick(today)}>
          {t("today")}
        </button>
      </div>
    </div>
  );
}

interface CalendarPopoverProps {
  pop: RefObject<HTMLDivElement | null>;
  label: string;
  close: () => void; // Esc: closed, focus back on the field
  leave: () => void; // focus went elsewhere: closed
  children: ReactNode;
}

function CalendarPopover({ pop, label, close, leave, children }: CalendarPopoverProps) {
  return (
    <div
      ref={pop}
      popover="manual"
      tabIndex={-1} // a press on its blank parts keeps focus inside, so onBlur leaves it open
      role="dialog"
      aria-label={label}
      className="calendar"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault(); // inside a modal, Esc closes the calendar, not the dialog
        e.stopPropagation();
        close();
      }}
      onBlur={(e) => {
        const to = e.relatedTarget;
        if (!e.currentTarget.contains(to) && to !== e.currentTarget.parentElement?.firstChild)
          leave();
      }}
    >
      {children}
    </div>
  );
}

interface DateInputProps {
  value: string; // YYYY-MM-DD, empty for none
  onValue: (value: string) => void;
  name?: string;
  id?: string;
  min?: string;
  max?: string;
  required?: boolean;
  disabled?: boolean;
  placeholder?: string;
  "aria-label"?: string;
}

/** The app's one date field: the day as the gate reads it (16 Des 2026) with a calendar icon; a tap opens the app's own calendar. */
export function DateInput(props: DateInputProps) {
  const { value, onValue, name, required, min, max, placeholder = "–", ...rest } = props;
  const label = rest["aria-label"];
  const t = useTranslations("calendar");
  const [open, setOpen] = useState(false);
  const { field, pop } = usePopover(open, () => setOpen(false));
  const text = value ? dayName(value) : placeholder;
  const close = () => {
    setOpen(false);
    field.current?.focus();
  };
  return (
    <span className="date-input">
      <button
        {...rest}
        ref={field}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={label ? `${label}: ${text}` : undefined}
        onClick={() => setOpen(!open)}
      >
        <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3.5" y="5" width="17" height="15" rx="2.5" />
          <path d="M3.5 10h17M8 3v4M16 3v4" />
        </svg>
        <span className={value ? undefined : "muted"}>{text}</span>
      </button>
      <FieldProxy field={field} name={name} value={value} required={required} />
      <CalendarPopover
        pop={pop}
        label={label ?? t("pick")}
        close={close}
        leave={() => setOpen(false)}
      >
        {open && (
          <Calendar
            value={value}
            min={min}
            max={max}
            onPick={(day) => {
              onValue(day);
              close();
            }}
          />
        )}
      </CalendarPopover>
    </span>
  );
}
