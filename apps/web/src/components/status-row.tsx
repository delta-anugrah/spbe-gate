"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { Fragment, useState, useSyncExternalStore } from "react";

import { edge, type Me } from "@/lib/api";
import { ago, type Health, type Light, lights } from "@/lib/health";
import { browserClock } from "@/lib/clock";
import { DAY, INT, SECONDS, TIME, WEEKDAY } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { forgetMe } from "@/lib/use-switches";

import { ButtonIcon } from "./button-icon";
import { InfoDialog } from "./dialog";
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

/** "12 dtk lalu" against the PC's time of the answer; "belum pernah" for null, nothing when unknown. */
function useAgo(checkedAt: string | undefined) {
  const t = useTranslations("shell");
  return (at: string | null | undefined): string | null => {
    if (at === undefined || checkedAt === undefined) return null;
    if (at === null) return t("never");
    const a = ago(at, checkedAt);
    return a ? t(`ago.${a.unit}`, { count: a.count }) : null;
  };
}

/** A PC time as "18 Des 2026 14.02.05" WIB, the app's zone; "-" when there is none. */
const stamp = (at: string | null): string => {
  const ms = at === null ? NaN : Date.parse(at);
  return Number.isNaN(ms) ? "-" : `${DAY.format(ms)} ${SECONDS.format(ms)}`;
};

// state: why it is down, in words, so every reader hears it; a tap opens when it was last up
function Status({
  light,
  label,
  state,
  since,
  checkedAt,
}: {
  light: Light;
  label: string;
  state: string;
  since: string | null;
  checkedAt: string | undefined;
}) {
  const t = useTranslations("shell");
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className={`status ${light.ok ? "ok" : "down"}`}
        title={label}
        onClick={() => setOpen(true)}
      >
        <i className="dot" aria-hidden="true" />
        <span className="status-name">{label}</span>
        {!light.ok && <span className="state">{state}</span>}
        {since && !light.ok && <small className="status-ago">{since}</small>}
      </button>
      {open && (
        <InfoDialog title={label} sub={light.ok ? t("up") : state} onClose={() => setOpen(false)}>
          <StatusTimes light={light} checkedAt={checkedAt} />
        </InfoDialog>
      )}
    </>
  );
}

/** A light's detail: each device's or cloud job's last time, the unsent count, and when the PC checked. */
function StatusTimes({ light, checkedAt }: { light: Light; checkedAt: string | undefined }) {
  const t = useTranslations("shell");
  const rows: [string, string][] = (light.times ?? []).map(([what, at]) => [
    light.key === "cloud" ? t(`cloudSync.${what}`) : what,
    stamp(at),
  ]);
  if (light.times === undefined && light.last !== undefined)
    rows.push([t("lastUp"), stamp(light.last)]);
  if (light.key === "cloud") rows.push([t("unsentLabel"), INT.format(light.unsent ?? 0)]);
  if (checkedAt) rows.push([t("checkedAt"), stamp(checkedAt)]);
  return (
    <dl className="kv">
      {rows.map(([name, value]) => (
        <Fragment key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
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
        <ButtonIcon name="logout" />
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

/** The edge's health, polled while mounted (undefined until the first answer of this page load), and a way to ask again now. */
export function useHealth(): [Health | null | undefined, () => Promise<void>] {
  const [health, setHealth] = usePoll(loadHealth, HEALTH_POLL_MS);
  const refresh = () => loadHealth().then(setHealth, () => setHealth(null));
  return [health ?? lastHealth, refresh];
}

/** Every device's light, in the menu above the pages, each with when it was last up; one line while all work, a tap lists them. */
export function DeviceStatuses({ health }: { health: Health | null | undefined }) {
  const t = useTranslations("shell");
  const since = useAgo(health?.checked_at);
  const all = lights(health);
  const allOk = all.every((l) => l.ok);
  const [listed, setListed] = useState(false);
  const state = (l: Light) => {
    if (l.simulated) return t("simulated");
    if (l.inactive) return t("noSite");
    if (l.unsent !== undefined) return t("unsent", { count: l.unsent });
    if (l.down?.length) return t("downWhich", { codes: l.down.join(", ") });
    return t("down");
  };
  return (
    <span className="statuses">
      {allOk && (
        <button
          type="button"
          className="status ok"
          aria-expanded={listed}
          onClick={() => setListed(!listed)}
        >
          <i className="dot" aria-hidden="true" />
          <span className="status-name">{t("allUp")}</span>
        </button>
      )}
      {(!allOk || listed) &&
        all.map((l) => (
          <Status
            key={l.key}
            light={l}
            state={state(l)}
            label={t(l.key)}
            since={since(l.last)}
            checkedAt={health?.checked_at}
          />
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
