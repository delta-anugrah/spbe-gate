"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useSyncExternalStore } from "react";

import { edge, type Me } from "@/lib/api";
import type { Health } from "@/lib/health";
import { browserClock } from "@/lib/clock";
import { DAY, TIME, WEEKDAY } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { forgetMe } from "@/lib/use-switches";

import { ThemeToggle } from "./theme-toggle";

// The header's right side: a red dot while a device is down; the lights themselves sit in the menu.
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

// state: why it is down, in words, so every reader hears it
function Status({ ok, label, state }: { ok: boolean; label: string; state: string }) {
  return (
    <span className={`status ${ok ? "ok" : "down"}`} title={label}>
      <i className="dot" aria-hidden="true" />
      <span className="status-name">{label}</span>
      {!ok && <span className="state">{state}</span>}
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
          <span className="clock-date">
            {WEEKDAY.format(now)}, {DAY.format(now)}
          </span>
          <span className="clock-time">
            <b>{TIME.format(now)}</b>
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
  const signOut = () => {
    forgetMe();
    void edge.logout().finally(() => window.location.assign("/login"));
  };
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

// The last answer of this page load: undefined before any, null when the edge was down.
let lastHealth: Health | null | undefined;
const loadHealth = (): Promise<Health> =>
  edge.health().then(
    (h) => (lastHealth = h),
    (e: unknown) => {
      lastHealth = null;
      throw e;
    },
  );

/** The edge's health, polled while mounted; undefined until the first answer of this page load. */
export function useHealth(): Health | null | undefined {
  const [health] = usePoll(loadHealth, HEALTH_POLL_MS);
  return health ?? lastHealth;
}

type Light = {
  key: "database" | "ioModule" | "plateCamera" | "rfidReader" | "cloud";
  ok: boolean;
  simulated?: boolean; // no real device set up: red, "simulasi"
  inactive?: boolean; // cloud before activation: red, "Belum aktivasi"
  down?: string[]; // the codes of the devices that are down
  unsent?: number; // cloud: the events still waiting
};

const CLOUD_LATE_S = 300; // an event waiting longer: agen-lokasi or the link to the cloud is stuck

// What waits for the BPT Auto cloud; red before activation, when nothing is sent yet.
function cloud(health: Health | null | undefined): Light {
  const outbox = health?.outbox;
  if (!outbox) return { key: "cloud", ok: false, inactive: !!health };
  const ok = outbox.pending === 0 || (outbox.oldest_age_s ?? 0) < CLOUD_LATE_S;
  return { key: "cloud", ok, unsent: outbox.pending };
}

// Database, RFID, plate camera, cloud always (no face light: the tablet camera is live only on a face view)
function lights(health: Health | null | undefined): Light[] {
  const io = Object.values(health?.io ?? {});
  const device = (key: "plateCamera" | "rfidReader", byCode?: Record<string, boolean>): Light => {
    const set = devices(byCode);
    return set ? { key, ...set } : { key, ok: false, simulated: !!health };
  };
  const all: (Light | false)[] = [
    { key: "database", ok: health?.db === true },
    device("rfidReader", health?.rfid),
    device("plateCamera", health?.anpr),
    io.length > 0 && { key: "ioModule", ok: io.every(Boolean) },
    cloud(health),
  ];
  return all.filter((l): l is Light => !!l);
}

/** Every device's light, in the menu above the pages. */
export function DeviceStatuses({ health }: { health: Health | null | undefined }) {
  const t = useTranslations("shell");
  const state = (l: Light) => {
    if (l.simulated) return t("simulated");
    if (l.inactive) return t("noSite");
    if (l.unsent !== undefined) return t("unsent", { count: l.unsent });
    if (l.down?.length) return t("downWhich", { codes: l.down.join(", ") });
    return t("down");
  };
  return (
    <span className="statuses">
      {lights(health).map((l) => (
        <Status key={l.key} ok={l.ok} state={state(l)} label={t(l.key)} />
      ))}
    </span>
  );
}

/** The header's one red dot while a device is down; nothing while all work (or before the first answer). */
function HealthAlert({ health }: { health: Health | null | undefined }) {
  const t = useTranslations("shell");
  if (health === undefined || lights(health).every((l) => l.ok)) return null;
  return (
    <span className="health-alert" role="img" aria-label={t("someDown")} title={t("someDown")}>
      <i className="dot" aria-hidden="true" />
      <span className="health-alert-text">{t("someDownShort")}</span>
    </span>
  );
}

export function StatusRow({
  staff,
  health,
}: {
  staff: Me | null;
  health: Health | null | undefined;
}) {
  return (
    <div className="status-row">
      <HealthAlert health={health} />
      <Clock />
      <ThemeToggle />
      <span className="header-staff">
        <StaffMenu staff={staff} />
      </span>
    </div>
  );
}
