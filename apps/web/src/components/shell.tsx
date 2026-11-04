"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";

import { edge, type Staff } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { TIME, WEEKDAY } from "@/lib/format";
import { GATE_KEEPER_PAGES } from "@/lib/pages";
import { usePoll } from "@/lib/use-poll";

import { type View, VIEWS } from "./views";

const CLOCK_TICK_MS = 15_000;
const HEALTH_POLL_MS = 10_000;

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

function Rail({ view, staff }: { view: View; staff: Staff | null }) {
  const t = useTranslations("shell");
  const views = VIEWS.filter(
    (v) => staff?.role === "SITE_SUPERVISOR" || GATE_KEEPER_PAGES.includes(v.href),
  );
  return (
    // Plain <a>: a full page load closes the camera stream of the page being left.
    <nav className="rail" aria-label={t("pages")}>
      <span className="logo" aria-hidden="true">
        {t("logo")}
      </span>
      {views.map((v) => (
        <a key={v.id} href={v.href} aria-current={v.id === view ? "page" : undefined}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            {v.icon}
          </svg>
          {t(`nav.${v.id}`)}
        </a>
      ))}
    </nav>
  );
}

function StaffMenu({ staff }: { staff: Staff | null }) {
  const t = useTranslations("shell");
  const roles = useTranslations("staffRole");
  if (staff === null) return null;
  const signOut = () => void edge.logout().finally(() => window.location.assign("/login"));
  return (
    <span className="status">
      {t("staff", { name: staff.name, role: roles(staff.role) })}
      <button type="button" onClick={signOut}>
        {t("logout")}
      </button>
    </span>
  );
}

function StatusRow({ staff }: { staff: Staff | null }) {
  const t = useTranslations("shell");
  const now = useNow();
  const [health] = usePoll(edge.health, HEALTH_POLL_MS);
  const camerasOk = health !== null && Object.values(health.cameras).every(Boolean);
  return (
    <div className="status-row">
      <span className="status">
        <i className={`dot ${health?.db ? "ok" : ""}`} />
        {t("database")}
      </span>
      <span className="status">
        <i className={`dot ${camerasOk ? "ok" : ""}`} />
        {t("faceCamera")}
      </span>
      <span className="status clock">
        {now && (
          <>
            <span className="muted">{WEEKDAY.format(now)}</span>
            <b>{TIME.format(now)}</b>
            <span className="muted">{t("wib")}</span>
          </>
        )}
      </span>
      <StaffMenu staff={staff} />
    </div>
  );
}

export function Shell({
  view,
  title,
  subtitle,
  children,
}: {
  view: View;
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const staff = useStaff();
  return (
    <>
      <Rail view={view} staff={staff} />
      <header className="topbar">
        <div className="title">
          <h1>{title}</h1>
          <span className="muted">{t("subtitle", { site: t("site"), subtitle })}</span>
        </div>
        <StatusRow staff={staff} />
      </header>
      <main className="view">{children}</main>
    </>
  );
}
