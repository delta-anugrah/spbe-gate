"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";

import { edge, type Staff } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, TIME, WEEKDAY } from "@/lib/format";
import { FOLDED, SIDEBAR_COOKIE, UNFOLDED } from "@/lib/sidebar";
import { usePoll } from "@/lib/use-poll";

import { ThemeToggle } from "./theme-toggle";
import { GROUPS, type View, VIEWS } from "./views";

type ShellView = View | "account"; // the account page is opened from the staff menu, not the sidebar

const CLOCK_TICK_MS = 15_000;
const HEALTH_POLL_MS = 10_000;
const FOLD_COOKIE_AGE_S = 31_536_000; // a year
const FOLD_EVENT = "sidebar-fold";

function subscribeClock(onTick: () => void): () => void {
  const id = setInterval(onTick, CLOCK_TICK_MS);
  return () => clearInterval(id);
}

// The time rounded down to the tick: the same value between ticks, as useSyncExternalStore needs.
const clockSnapshot = (): number =>
  Math.floor(browserClock.now().getTime() / CLOCK_TICK_MS) * CLOCK_TICK_MS;

/** The time in the browser, none while rendering on the server (so the HTML never shows a stale clock). */
function useNow(): Date | null {
  const ms = useSyncExternalStore(subscribeClock, clockSnapshot, () => null);
  return ms === null ? null : new Date(ms);
}

/** Who signed in; null until known (the proxy has already let only a signed-in staff in). */
function useStaff(): Staff | null {
  const [staff, setStaff] = useState<Staff | null>(null);
  useEffect(() => {
    edge
      .me()
      .then(setStaff)
      .catch(() => setStaff(null));
  }, []);
  return staff;
}

function subscribeFold(onFold: () => void): () => void {
  window.addEventListener(FOLD_EVENT, onFold);
  return () => window.removeEventListener(FOLD_EVENT, onFold);
}

const isFolded = (): boolean => document.documentElement.dataset.sidebar === FOLDED;

/** The sidebar folded to its icons, and the switch; the layout reads the cookie on the next page. */
function useFold(): [boolean, () => void] {
  const folded = useSyncExternalStore(subscribeFold, isFolded, () => false);
  const toggle = (): void => {
    const next = isFolded() ? UNFOLDED : FOLDED;
    document.documentElement.dataset.sidebar = next;
    document.cookie = `${SIDEBAR_COOKIE}=${next}; path=/; max-age=${FOLD_COOKIE_AGE_S}; samesite=lax`;
    window.dispatchEvent(new Event(FOLD_EVENT));
  };
  return [folded, toggle];
}

function Brand({ folded, onFold }: { folded: boolean; onFold: () => void }) {
  const t = useTranslations("shell");
  const action = t(folded ? "unfold" : "fold");
  return (
    <div className="brand">
      <span className="logo" aria-hidden="true">
        {t("logo")}
      </span>
      <span className="brand-name">
        <span className="brand-maker">{t("maker")}</span>
        <b>{t("app")}</b>
        <span>{t("site")}</span>
      </span>
      <button
        type="button"
        className="fold"
        onClick={onFold}
        aria-expanded={!folded}
        aria-label={action}
        title={action}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3" y="4" width="18" height="16" rx="3" />
          <path d="M9 4v16" />
          <path d={folded ? "M13 10l2 2-2 2" : "M16 10l-2 2 2 2"} />
        </svg>
      </button>
    </div>
  );
}

// shortcut: the gate keeper's seeded pages, until the sidebar reads the role's grants from /api/auth/me
const GATE_KEEPER_PAGES = ["/", "/gate", "/gate-langsung", "/proses", "/logbook", "/plat"];

/** A page the staff may open: the gate keeper's own, any for another role (the proxy enforces it). */
const mayOpen = (staff: Staff | null, href: string): boolean =>
  (staff !== null && staff.role !== "GATE_KEEPER") || GATE_KEEPER_PAGES.includes(href);

interface SidebarProps {
  view: ShellView;
  folded: boolean;
  onFold: () => void;
  staff: Staff | null;
}

function Sidebar({ view, folded, onFold, staff }: SidebarProps) {
  const t = useTranslations("shell");
  return (
    // Plain <a>: a full page load closes the camera stream of the page being left.
    <nav className="sidebar" aria-label={t("pages")}>
      <Brand folded={folded} onFold={onFold} />
      {GROUPS.map((group) => {
        const views = VIEWS.filter((v) => v.group === group && mayOpen(staff, v.href));
        if (views.length === 0) return null;
        return (
          <div key={group} className="nav-group" role="group" aria-label={t(`groups.${group}`)}>
            <span className="group-name" aria-hidden="true">
              {t(`groups.${group}`)}
            </span>
            {views.map((v) => (
              <a
                key={v.id}
                href={v.href}
                aria-current={v.id === view ? "page" : undefined}
                title={folded ? t(`nav.${v.id}`) : undefined}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  {v.icon}
                </svg>
                <span className="nav-name">{t(`nav.${v.id}`)}</span>
              </a>
            ))}
          </div>
        );
      })}
    </nav>
  );
}

function Status({ ok, label }: { ok: boolean; label: string }) {
  const t = useTranslations("shell");
  return (
    <span className={`status ${ok ? "ok" : "down"}`}>
      <i className="dot" aria-hidden="true" />
      {label}
      {!ok && <span className="state">{t("down")}</span>}
    </span>
  );
}

function Clock() {
  const t = useTranslations("shell");
  const now = useNow();
  return (
    <span className="clock">
      {now && (
        <>
          <b>{TIME.format(now)}</b>
          <span className="clock-day">
            {WEEKDAY.format(now)}, {DAY.format(now)}
            <span>{t("wib")}</span>
          </span>
        </>
      )}
    </span>
  );
}

function StaffMenu({ staff }: { staff: Staff | null }) {
  const t = useTranslations("shell");
  const roles = useTranslations("staffRole");
  if (staff === null) return null;
  const signOut = () => void edge.logout().finally(() => window.location.assign("/login"));
  return (
    <span className="status">
      <Link href="/akun" className="staff-link" title={t("account")}>
        {t("staff", { name: staff.name, role: roles(staff.role) })}
      </Link>
      <button type="button" onClick={signOut}>
        {t("logout")}
      </button>
    </span>
  );
}

function StatusRow({ staff }: { staff: Staff | null }) {
  const t = useTranslations("shell");
  const [health] = usePoll(edge.health, HEALTH_POLL_MS);
  const camerasOk = health !== null && Object.values(health.cameras).every(Boolean);
  return (
    <div className="status-row">
      <span className="statuses">
        <Status ok={health?.db === true} label={t("database")} />
        <Status ok={camerasOk} label={t("faceCamera")} />
      </span>
      <Clock />
      <ThemeToggle />
      <StaffMenu staff={staff} />
    </div>
  );
}

interface HeaderProps {
  view: ShellView;
  title: string;
  subtitle: string;
  staff: Staff | null;
}

function Header({ view, title, subtitle, staff }: HeaderProps) {
  const t = useTranslations("shell");
  const group = VIEWS.find((v) => v.id === view)?.group;
  return (
    <header className="topbar">
      <div className="title">
        <span className="eyebrow">
          {t("site")}
          {group !== undefined && <> · {t(`groups.${group}`)}</>}
        </span>
        <h1>{title}</h1>
        <span className="muted">{subtitle}</span>
      </div>
      <StatusRow staff={staff} />
    </header>
  );
}

export function Shell({
  view,
  title,
  subtitle,
  children,
}: {
  view: ShellView;
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  const [folded, onFold] = useFold();
  const staff = useStaff();
  return (
    <div className="app">
      <Sidebar view={view} folded={folded} onFold={onFold} staff={staff} />
      <div className="page">
        <Header view={view} title={title} subtitle={subtitle} staff={staff} />
        <main className="view">{children}</main>
      </div>
    </div>
  );
}
