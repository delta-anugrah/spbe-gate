"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense } from "react";

import { useMe } from "@/lib/use-switches";

import { ButtonIcon, type IconName } from "./button-icon";
import { mayOpen } from "./may-open";

export interface Tab {
  id: string; // in the address: ?tab=<id>
  label: string;
  icon?: IconName;
  feature?: string; // shown only to a role that holds it (as the sidebar counts it)
  content: ReactNode;
}

interface TabsProps {
  label: string; // names the tab row for a screen reader
  tabs: Tab[];
}

/** The row of tabs alone, for a page whose tabs change more than what is under them. */
export function TabRow({
  label,
  tabs,
  current,
}: {
  label: string;
  tabs: readonly Pick<Tab, "id" | "label" | "icon">[];
  current: string | undefined;
}) {
  const path = usePathname();
  return (
    <div className="choices tabs" role="group" aria-label={label}>
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          aria-pressed={t.id === current}
          // the address only: no server round trip, useSearchParams follows it
          onClick={() => window.history.replaceState(null, "", `${path}?tab=${t.id}`)}
        >
          {t.icon && <ButtonIcon name={t.icon} />}
          {t.label}
        </button>
      ))}
    </div>
  );
}

function TabsIn({ label, tabs }: TabsProps) {
  const me = useMe();
  const asked = useSearchParams().get("tab");
  if (me === null) return null;
  const held = tabs.filter((t) => t.feature === undefined || mayOpen(me, { feature: t.feature }));
  // none held: the first tab, as the page showed before it had tabs (the proxy already let the staff in)
  const shown = held.length > 0 ? held : tabs.slice(0, 1);
  const current = shown.find((t) => t.id === asked) ?? shown[0];
  return (
    <>
      {shown.length > 1 && <TabRow label={label} tabs={shown} current={current?.id} />}
      {current?.content}
    </>
  );
}

/** One page made of several, one tab each: the tab picked is kept in the address, so an old page's redirect opens its tab. */
export function Tabs(props: TabsProps) {
  // the address's query is read on the client only; Next wants that behind a Suspense boundary
  return (
    <Suspense fallback={null}>
      <TabsIn {...props} />
    </Suspense>
  );
}
