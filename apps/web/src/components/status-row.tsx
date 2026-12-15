"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useSyncExternalStore } from "react";

import { edge, type Me } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, TIME, WEEKDAY } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";

import { ThemeToggle } from "./theme-toggle";

// The header's right side: the edge's health, the time, the scheme switch and who signed in.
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

// down: the codes of the devices that are down, named in the state so every reader hears them
function Status({ ok, label, down = [] }: { ok: boolean; label: string; down?: string[] }) {
  const t = useTranslations("shell");
  return (
    <span className={`status ${ok ? "ok" : "down"}`} title={label}>
      <i className="dot" aria-hidden="true" />
      <span className="status-name">{label}</span>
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

export function StaffMenu({ staff }: { staff: Me | null }) {
  const t = useTranslations("shell");
  if (staff === null) return null;
  const signOut = () => void edge.logout().finally(() => window.location.assign("/login"));
  return (
    <span className="staff-menu">
      <Link href="/akun" className="staff-link" title={t("account")}>
        {t("staff", { name: staff.name, role: staff.roleName })}
      </Link>
      <button type="button" className="danger" onClick={signOut}>
        {t("logout")}
      </button>
    </span>
  );
}

export function StatusRow({ staff }: { staff: Me | null }) {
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
      <span className="header-staff">
        <StaffMenu staff={staff} />
      </span>
    </div>
  );
}
