"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense } from "react";

import { useMe } from "@/lib/use-switches";

import { mayOpen } from "./views";

export interface Tab {
  id: string; // in the address: ?tab=<id>
  label: string;
  feature?: string; // shown only to a role that holds it (as the sidebar counts it)
  content: ReactNode;
}

interface TabsProps {
  label: string; // names the tab row for a screen reader
  tabs: Tab[];
}

function TabsIn({ label, tabs }: TabsProps) {
  const me = useMe();
  const path = usePathname();
  const asked = useSearchParams().get("tab");
  if (me === null) return null;
  const held = tabs.filter((t) => t.feature === undefined || mayOpen(me, { feature: t.feature }));
  // none held: the first tab, as the page showed before it had tabs (the proxy already let the staff in)
  const shown = held.length > 0 ? held : tabs.slice(0, 1);
  const current = shown.find((t) => t.id === asked) ?? shown[0];
  return (
    <>
      {shown.length > 1 && (
        <div className="choices" role="group" aria-label={label}>
          {shown.map((t) => (
            <button
              key={t.id}
              type="button"
              aria-pressed={t === current}
              // the address only: no server round trip, useSearchParams follows it
              onClick={() => window.history.replaceState(null, "", `${path}?tab=${t.id}`)}
            >
              {t.label}
            </button>
          ))}
        </div>
      )}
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
