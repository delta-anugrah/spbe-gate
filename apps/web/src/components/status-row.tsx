"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useSyncExternalStore } from "react";

import { edge, type Health, type Me } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, TIME, WEEKDAY } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { forgetMe } from "@/lib/use-switches";

import { ThemeToggle } from "./theme-toggle";

// The header's right side: a red dot while a device is down, the time, the scheme switch and who
// signed in; the devices' own lights sit in the menu (DeviceStatuses).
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

// The last answer of this page load, so a page opened by a link shows it at once:
// undefined before any answer, null when the last ask failed (the edge is down).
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
  key: "database" | "faceCamera" | "ioModule" | "plateCamera" | "rfidReader";
  ok: boolean;
  down?: string[];
};

// One light per device kind; one with nothing configured is left out.
function lights(health: Health | null | undefined): Light[] {
  const io = Object.values(health?.io ?? {}); // empty: no modbus_tcp module, nothing to show
  const plates = devices(health?.anpr);
  const readers = devices(health?.rfid);
  const all: (Light | false | null)[] = [
    { key: "database", ok: health?.db === true },
    { key: "faceCamera", ok: !!health && Object.values(health.cameras).every(Boolean) },
    io.length > 0 && { key: "ioModule", ok: io.every(Boolean) },
    plates && { key: "plateCamera", ...plates },
    readers && { key: "rfidReader", ...readers },
  ];
  return all.filter((l): l is Light => !!l);
}

/** Every device's light, in the menu above the pages. */
export function DeviceStatuses({ health }: { health: Health | null | undefined }) {
  const t = useTranslations("shell");
  return (
    <span className="statuses">
      {lights(health).map((l) => (
        <Status key={l.key} ok={l.ok} down={l.down} label={t(l.key)} />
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
