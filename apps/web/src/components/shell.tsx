"use client";

import { useTranslations } from "next-intl";
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import type { Me } from "@/lib/api";
import { type Health, relayDown } from "@/lib/health";
import { FOLDED, SIDEBAR_COOKIE, UNFOLDED } from "@/lib/sidebar";
import { useMe } from "@/lib/use-switches";
import { useReloadOnNewVersion } from "@/lib/version-reload";

import { ConnectionNotice } from "./connection-notice";
import { PageNav } from "./page-nav";
import { PertaPasMark } from "./perta-pas-mark";
import { PullData } from "./pull-data";
import { DeviceStatuses, StaffMenu, StatusRow, useHealth } from "./status-row";
import { ToTop } from "./to-top";
import { type View, VIEWS } from "./views";

type ShellView = View | "account"; // opened by its own link, not from the groups
const GATE_VIEWS: ReadonlySet<ShellView> = new Set<ShellView>(["gate", "gateLive"]); // where barriers are worked

const FOLD_COOKIE_AGE_S = 31_536_000; // a year
const FOLD_EVENT = "sidebar-fold";

const noSubscribe = (): (() => void) => () => undefined;
const versionSnapshot = (): string => document.documentElement.dataset.version ?? "";

/** The app's version, which the root layout puts on <html> from APP_VERSION. */
function useVersion(): string {
  return useSyncExternalStore(noSubscribe, versionSnapshot, () => "");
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
  onClose: () => void;
  staff: Me | null;
}

function Brand({ folded, onFold, onClose, staff }: BrandProps) {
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
      <button type="button" className="menu-close" onClick={onClose} aria-label={t("closeMenu")}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
    </div>
  );
}

interface SidebarProps {
  view: ShellView;
  folded: boolean;
  onFold: () => void;
  onClose: () => void;
  staff: Me | null;
  health: Health | null | undefined;
  onPulled: () => Promise<void>;
}

function Sidebar({ view, folded, onFold, onClose, staff, health, onPulled }: SidebarProps) {
  const t = useTranslations("shell");
  const version = useVersion();
  return (
    // Client-side links: no full page load (and no splash) between pages; each camera closes as its page unmounts.
    <div id="pages" className="sidebar">
      <Brand folded={folded} onFold={onFold} onClose={onClose} staff={staff} />
      <div className="side-status">
        <DeviceStatuses health={health} />
      </div>
      <PullData staff={staff} onPulled={onPulled} />
      <PageNav view={view} folded={folded} onClose={onClose} staff={staff} />
      <div className="sidebar-foot">
        <div className="drawer-staff">
          <StaffMenu staff={staff} />
        </div>
        {version && <small className="app-version">{t("version", { version })}</small>}
      </div>
    </div>
  );
}

interface HeaderProps {
  view: ShellView;
  title: string;
  subtitle: string;
  staff: Me | null;
  health: Health | null | undefined;
  menuOpen: boolean;
  onMenu: () => void;
  menuButton: RefObject<HTMLButtonElement | null>;
  actions?: ReactNode;
}

function Header({
  view,
  title,
  subtitle,
  staff,
  health,
  menuOpen,
  onMenu,
  menuButton,
  actions,
}: HeaderProps) {
  const t = useTranslations("shell");
  const site = useSiteCode(staff);
  const group = VIEWS.find((v) => v.id === view)?.group;
  return (
    <header className="topbar">
      <button
        ref={menuButton}
        type="button"
        className="menu-button"
        onClick={onMenu}
        aria-expanded={menuOpen}
        aria-controls="pages"
        aria-label={t("menu")}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </button>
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
      {actions}
      <StatusRow staff={staff} health={health} />
    </header>
  );
}

/** The pages menu as a drawer (tablet): Escape, the scrim or a link closes it, focus goes back to its button. */
function useMenu() {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    document.querySelector<HTMLElement>("#pages a")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  return { open, toggle: () => setOpen((o) => !o), close: () => setOpen(false), button };
}

/** A site PC update holds the lanes: every screen says so until it is released. */
function MaintenanceNotice() {
  const t = useTranslations("shell");
  return (
    <p className="notice maintenance" role="status">
      {t("maintenance")}
    </p>
  );
}

interface ShellProps {
  view: ShellView;
  title: string;
  subtitle: string;
  actions?: ReactNode; // in the page header, always in view (the gate's Palang Darurat)
  children: ReactNode;
}

export function Shell({ view, title, subtitle, actions, children }: ShellProps) {
  const [folded, onFold] = useFold();
  const staff = useMe(); // the proxy has already let only a signed-in staff in
  const [health, refreshHealth] = useHealth();
  const { open, toggle, close, button } = useMenu();
  useReloadOnNewVersion(health?.versi);
  return (
    <div className="app" data-menu={open ? "open" : undefined}>
      <Sidebar
        view={view}
        folded={folded}
        onFold={onFold}
        onClose={close}
        staff={staff}
        health={health}
        onPulled={refreshHealth}
      />
      <button type="button" className="scrim" tabIndex={-1} aria-hidden="true" onClick={close} />
      <div className="page">
        <Header
          view={view}
          title={title}
          subtitle={subtitle}
          staff={staff}
          health={health}
          menuOpen={open}
          onMenu={toggle}
          menuButton={button}
          actions={actions}
        />
        <main className="view">
          {health?.pemeliharaan && <MaintenanceNotice />}
          {children}
        </main>
        <ConnectionNotice barrier={GATE_VIEWS.has(view) && relayDown(health)} />
        <ToTop />
      </div>
    </div>
  );
}
