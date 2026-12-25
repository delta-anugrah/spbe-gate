"use client";

import { useEffect, useMemo, useState } from "react";

import { mayDo, mayOpen, VIEWS } from "@/components/views";
import type { Me } from "@/lib/api";
import { missionsFor } from "@/lib/learn/missions";
import { GATE_WORK, type Mission } from "@/lib/learn/step";

const DRAWER = "(max-width: 1100px)"; // globals.css: the pages move behind the menu button

/** The staff's missions on this screen; null until both are known. */
export function useMissions(me: Me | null): Mission[] | null {
  const [drawer, setDrawer] = useState<boolean | null>(null);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- the screen is known only in a browser
  useEffect(() => setDrawer(window.matchMedia(DRAWER).matches), []);
  return useMemo(() => {
    if (me === null || drawer === null) return null;
    const { doc_check, cargo_check, exit_check } = me.switches;
    const gate = mayOpen(me, { feature: "gate-langsung" }) ? "gate-langsung" : "gate";
    const demo = gate === "gate-langsung" ? "gate" : null; // two pages called Gate: the one they work on
    return missionsFor({
      docCheck: doc_check,
      cargoCheck: cargo_check,
      exitCheck: exit_check,
      drawer,
      gate: mayOpen(me, GATE_WORK),
      pages: VIEWS.filter((v) => v.group !== "developer" && v.id !== demo && mayOpen(me, v)),
      pull: mayOpen(me, { feature: "dokumen" }),
      emergency: mayDo(me, gate, "barrier_emergency"),
      register: mayOpen(me, { feature: "daftar-baru" }),
      makeDocument: mayDo(me, "dokumen", "buat_manual"),
    });
  }, [me, drawer]);
}
