"use client";

import { type ReactNode, useEffect, useState } from "react";

import { edge, type Health } from "@/lib/api";

// The side rail, one entry per page. Plain <a>: a full page load closes the camera stream of
// the page being left (an MJPEG <img> removed by React can keep its connection open).
const VIEWS = [
  {
    id: "gate",
    href: "/gate/",
    label: "Gate",
    icon: (
      <>
        <path d="M5 21V4" />
        <path d="M2 21h6" />
        <path d="M5 7h16v3H5" />
        <path d="M10 7l-2 3M15 7l-2 3M20 7l-2 3" />
      </>
    ),
  },
  {
    id: "process",
    href: "/proses/",
    label: "Proses",
    icon: (
      <>
        <circle cx="12" cy="13" r="8" />
        <path d="M12 13l4-3" />
        <path d="M9 3h6" />
      </>
    ),
  },
  {
    id: "logbook",
    href: "/logbook/",
    label: "Logbook",
    icon: (
      <>
        <path d="M5 3h12a2 2 0 0 1 2 2v16H7a2 2 0 0 1-2-2z" />
        <path d="M5 19a2 2 0 0 1 2-2h12" />
        <path d="M9 7h6M9 11h6" />
      </>
    ),
  },
  {
    id: "check",
    href: "/",
    label: "Absen",
    icon: (
      <>
        <path d="M3 8V6a3 3 0 0 1 3-3h2" />
        <path d="M16 3h2a3 3 0 0 1 3 3v2" />
        <path d="M21 16v2a3 3 0 0 1-3 3h-2" />
        <path d="M8 21H6a3 3 0 0 1-3-3v-2" />
        <path d="M9 9.5v1M15 9.5v1" />
        <path d="M9 15.5c1.7 1.3 4.3 1.3 6 0" />
      </>
    ),
  },
  {
    id: "register",
    href: "/daftar/",
    label: "Daftar",
    icon: (
      <>
        <circle cx="9" cy="8" r="4" />
        <path d="M2 21v-1a7 7 0 0 1 14 0v1" />
        <path d="M19 8v6M16 11h6" />
      </>
    ),
  },
  {
    id: "plate",
    href: "/plat/",
    label: "Plat",
    icon: (
      <>
        <rect x="2" y="7" width="20" height="10" rx="2" />
        <path d="M6 12h3M11 12h2M15 12h3" />
      </>
    ),
  },
  {
    id: "vehicles",
    href: "/kendaraan/",
    label: "Kendaraan",
    icon: (
      <>
        <path d="M2 6h12v10H2z" />
        <path d="M14 9h4.5l3.5 3.5V16h-8" />
        <circle cx="6.5" cy="17.5" r="1.8" />
        <circle cx="17.5" cy="17.5" r="1.8" />
      </>
    ),
  },
  {
    id: "documents",
    href: "/dokumen/",
    label: "Dokumen",
    icon: (
      <>
        <path d="M6 2h8l5 5v15H6z" />
        <path d="M14 2v5h5" />
        <path d="M9 12h7M9 16h7" />
      </>
    ),
  },
] as const;

export type View = (typeof VIEWS)[number]["id"];

const DAY = new Intl.DateTimeFormat("id-ID", { timeZone: "Asia/Jakarta", weekday: "short" });
const TIME = new Intl.DateTimeFormat("id-ID", { timeZone: "Asia/Jakarta", hour: "2-digit", minute: "2-digit" });

function useNow(): Date | null {
  const [now, setNow] = useState<Date | null>(null); // none in the static HTML, set once mounted
  useEffect(() => {
    const tick = () => setNow(new Date());
    tick();
    const id = setInterval(tick, 15_000);
    return () => clearInterval(id);
  }, []);
  return now;
}

function useHealth(): Health | null {
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    const poll = () =>
      edge
        .health()
        .then(setHealth)
        .catch(() => setHealth(null));
    poll();
    const id = setInterval(poll, 10_000);
    return () => clearInterval(id);
  }, []);
  return health;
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
  const now = useNow();
  const health = useHealth();
  const camerasOk = health !== null && Object.values(health.cameras).every(Boolean);

  return (
    <>
      <nav className="rail" aria-label="Halaman">
        <span className="logo" aria-hidden="true">
          SG
        </span>
        {VIEWS.map((v) => (
          <a key={v.id} href={v.href} aria-current={v.id === view ? "page" : undefined}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              {v.icon}
            </svg>
            {v.label}
          </a>
        ))}
      </nav>
      <header className="topbar">
        <div className="title">
          <h1>{title}</h1>
          <span className="muted">SPBE-DEMO · {subtitle}</span>
        </div>
        <div className="status-row">
          <span className="status">
            <i className={`dot ${health?.db ? "ok" : ""}`} />
            Database
          </span>
          <span className="status">
            <i className={`dot ${camerasOk ? "ok" : ""}`} />
            Kamera wajah
          </span>
          <span className="status clock">
            {now && (
              <>
                <span className="muted">{DAY.format(now)}</span>
                <b>{TIME.format(now)}</b>
                <span className="muted">WIB</span>
              </>
            )}
          </span>
        </div>
      </header>
      <main className="view">{children}</main>
    </>
  );
}
