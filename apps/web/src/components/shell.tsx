"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";

import { edge, type Me } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, TIME, WEEKDAY } from "@/lib/format";
import { FOLDED, SIDEBAR_COOKIE, UNFOLDED } from "@/lib/sidebar";
import { usePoll } from "@/lib/use-poll";

import { PertaPasMark } from "./perta-pas-mark";
import { ThemeToggle } from "./theme-toggle";
import { GROUPS, mayOpen, type View, VIEWS } from "./views";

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
function useStaff(): Me | null {
  const [staff, setStaff] = useState<Me | null>(null);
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

/** This edge's site code, empty until the staff is known, the fallback before the PC is activated. */
function useSiteCode(staff: Me | null): string {
  const t = useTranslations("shell");
  if (staff === null) return "";
  return staff.site?.code ?? t("noSite");
}

interface BrandProps {
  folded: boolean;
  onFold: () => void;
  staff: Me | null;
}

function Brand({ folded, onFold, staff }: BrandProps) {
  const t = useTranslations("shell");
  const site = useSiteCode(staff);
  const action = t(folded ? "unfold" : "fold");
  return (
    <div className="brand">
      <span className="logo" aria-hidden="true">
        <PertaPasMark />
      </span>
      <span className="brand-name">
        <span className="brand-maker">{t("maker")}</span>
        <b>{t("app")}</b>
        <span title={staff?.site?.name}>{site}</span>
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

interface SidebarProps {
  view: ShellView;
  folded: boolean;
  onFold: () => void;
  staff: Me | null;
}

function Sidebar({ view, folded, onFold, staff }: SidebarProps) {
  const t = useTranslations("shell");
  // a row on top (portrait tablet): the current page scrolled into the row, not cut off at its end
  useEffect(() => {
    document
      .querySelector('.sidebar a[aria-current="page"]')
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [staff, view]);
  return (
    // Plain <a>: a full page load closes the camera stream of the page being left.
    <nav className="sidebar" aria-label={t("pages")}>
      <Brand folded={folded} onFold={onFold} staff={staff} />
      {GROUPS.map((group) => {
        const views = VIEWS.filter((v) => v.group === group && staff !== null && mayOpen(staff, v));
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
                <span className="nav-name">
                  {t(`nav.${v.id}`)}
                  {staff?.disabled.includes(v.feature) === true && (
                    <span className="tag warn nav-off">{t("off")}</span>
                  )}
                </span>
              </a>
            ))}
          </div>
        );
      })}
    </nav>
  );
}

// down: the codes of the devices that are down, named in the state so every reader hears them
function Status({ ok, label, down = [] }: { ok: boolean; label: string; down?: string[] }) {
  const t = useTranslations("shell");
  return (
    <span className={`status ${ok ? "ok" : "down"}`}>
      <i className="dot" aria-hidden="true" />
      {label}
      {!ok && (
        <span className="state">
          {down.length > 0 ? t("downWhich", { codes: down.join(", ") }) : t("down")}
        </span>
      )}
    </span>
  );
}

// Codes -> connected; null when none is configured, so the light is not shown.
function devices(byCode: Record<string, boolean> | undefined) {
  const entries = Object.entries(byCode ?? {});
  if (entries.length === 0) return null;
  const down = entries.filter(([, up]) => !up).map(([code]) => code);
  return { ok: down.length === 0, down };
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

function StaffMenu({ staff }: { staff: Me | null }) {
  const t = useTranslations("shell");
  if (staff === null) return null;
  const signOut = () => void edge.logout().finally(() => window.location.assign("/login"));
  return (
    <span className="status">
      <Link href="/akun" className="staff-link" title={t("account")}>
        {t("staff", { name: staff.name, role: staff.roleName })}
      </Link>
      <button type="button" onClick={signOut}>
        {t("logout")}
      </button>
    </span>
  );
}

function StatusRow({ staff }: { staff: Me | null }) {
  const t = useTranslations("shell");
  const [health] = usePoll(edge.health, HEALTH_POLL_MS);
  const camerasOk = health !== null && Object.values(health.cameras).every(Boolean);
  const io = Object.values(health?.io ?? {}); // empty: no modbus_tcp module, nothing to show
  const plates = devices(health?.anpr);
  const readers = devices(health?.rfid);
  return (
    <div className="status-row">
      <span className="statuses">
        <Status ok={health?.db === true} label={t("database")} />
        <Status ok={camerasOk} label={t("faceCamera")} />
        {io.length > 0 && <Status ok={io.every(Boolean)} label={t("ioModule")} />}
        {plates && <Status ok={plates.ok} down={plates.down} label={t("plateCamera")} />}
        {readers && <Status ok={readers.ok} down={readers.down} label={t("rfidReader")} />}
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
  staff: Me | null;
}

function Header({ view, title, subtitle, staff }: HeaderProps) {
  const t = useTranslations("shell");
  const site = useSiteCode(staff);
  const group = VIEWS.find((v) => v.id === view)?.group;
  return (
    <header className="topbar">
      <div className="title">
        <span className="eyebrow" title={staff?.site?.name}>
          {site}
          {group !== undefined && (
            <>
              {site && " · "}
              {t(`groups.${group}`)}
            </>
          )}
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
