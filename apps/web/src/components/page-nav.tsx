"use client";

import { useTranslations } from "next-intl";
import Link, { useLinkStatus } from "next/link";
import { useSyncExternalStore } from "react";

import type { Me } from "@/lib/api";
import { GATE_WORK } from "@/lib/learn/step";

import { LEAVE } from "./viewer";
import { type Group, GROUPS, mayOpen, type View, viewOff, VIEWS } from "./views";

// The sidebar's pages in their groups; a group's name folds it shut, remembered on this device.
const CLOSED_GROUPS_KEY = "nav-groups-closed"; // localStorage: the groups shut, comma-separated
const CLOSED_EVENT = "nav-groups";

function subscribeClosed(onChange: () => void): () => void {
  window.addEventListener(CLOSED_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CLOSED_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

const closedSnapshot = (): string => localStorage.getItem(CLOSED_GROUPS_KEY) ?? "";

/** Belajar, for whoever works a gate: its own link above the groups. */
function LearnLink({
  open,
  folded,
  onClose,
}: {
  open: boolean;
  folded: boolean;
  onClose: () => void;
}) {
  const t = useTranslations("learn");
  return (
    <div className="nav-links">
      <Link
        href="/belajar"
        onClick={onClose}
        aria-current={open ? "page" : undefined}
        title={folded ? t("title") : undefined}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 9l9-4 9 4-9 4-9-4z" />
          <path d="M7 11v5c1.5 1.3 3 2 5 2s3.5-.7 5-2v-5M21 9v5" />
        </svg>
        <span className="nav-name">{t("title")}</span>
      </Link>
    </div>
  );
}

/** The groups shut by hand; none while rendering on the server. */
function useClosedGroups(): [Set<string>, (group: Group) => void] {
  const closed = new Set(
    useSyncExternalStore(subscribeClosed, closedSnapshot, () => "")
      .split(",")
      .filter(Boolean),
  );
  const toggle = (group: Group): void => {
    if (!closed.delete(group)) closed.add(group);
    localStorage.setItem(CLOSED_GROUPS_KEY, [...closed].join(","));
    window.dispatchEvent(new Event(CLOSED_EVENT));
  };
  return [closed, toggle];
}

/** The pressed link, from the press until its page is there. */
function Opening() {
  const { pending } = useLinkStatus();
  return <span className="nav-opening" data-pending={pending || undefined} aria-hidden="true" />;
}

interface NavGroupProps {
  group: Group;
  view: View | "account" | "learn";
  folded: boolean;
  shut: boolean;
  onToggle: () => void;
  onClose: () => void;
  staff: Me;
}

interface NavLinkProps extends Pick<NavGroupProps, "view" | "folded" | "onClose" | "staff"> {
  v: (typeof VIEWS)[number];
}

function NavLink({ v, view, folded, onClose, staff }: NavLinkProps) {
  const t = useTranslations("shell");
  return (
    <Link
      href={v.href}
      onClick={onClose}
      // not on click: a link opened in a new tab leaves this page as it is
      onNavigate={() => {
        if (v.id !== view) window.dispatchEvent(new Event(LEAVE));
      }}
      aria-current={v.id === view ? "page" : undefined}
      title={folded ? t(`nav.${v.id}`) : undefined}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {v.icon}
      </svg>
      <span className="nav-name">
        {t(`nav.${v.id}`)}
        {"demo" in v && <span className="tag nav-off">{t("demo")}</span>}
        {viewOff(staff, v) && <span className="tag warn nav-off">{t("off")}</span>}
      </span>
      <Opening />
    </Link>
  );
}

function NavGroup({ group, view, folded, shut, onToggle, onClose, staff }: NavGroupProps) {
  const t = useTranslations("shell");
  const views = VIEWS.filter((v) => v.group === group && mayOpen(staff, v));
  if (views.length === 0) return null;
  const id = `nav-${group}`;
  return (
    <div
      className="nav-group"
      role="group"
      aria-label={t(`groups.${group}`)}
      data-closed={shut || undefined}
    >
      {/* the open page's group cannot shut */}
      <button
        type="button"
        className="group-name"
        aria-expanded={!shut}
        aria-controls={id}
        disabled={views.some((v) => v.id === view)}
        onClick={onToggle}
      >
        {t(`groups.${group}`)}
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      <div id={id} className="nav-links">
        {views.map((v) => (
          <NavLink key={v.id} {...{ v, view, folded, onClose, staff }} />
        ))}
      </div>
    </div>
  );
}

export function PageNav({
  view,
  folded,
  onClose,
  staff,
}: {
  view: View | "account" | "learn";
  folded: boolean;
  onClose: () => void;
  staff: Me | null;
}) {
  const t = useTranslations("shell");
  const [closed, toggle] = useClosedGroups();
  const current = VIEWS.find((v) => v.id === view)?.group;
  return (
    <nav className="sidebar-pages" aria-label={t("pages")}>
      {staff !== null && mayOpen(staff, GATE_WORK) && (
        <LearnLink open={view === "learn"} folded={folded} onClose={onClose} />
      )}
      {staff !== null &&
        GROUPS.map((group) => (
          <NavGroup
            key={group}
            group={group}
            view={view}
            folded={folded}
            shut={group !== current && closed.has(group)}
            onToggle={() => toggle(group)}
            onClose={onClose}
            staff={staff}
          />
        ))}
    </nav>
  );
}
