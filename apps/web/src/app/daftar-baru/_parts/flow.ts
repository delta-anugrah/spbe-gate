"use client";

import { useCallback, useEffect, useState } from "react";

import type { NoticeText } from "@/components/notice";
// relative: the unit tests resolve no "@/" alias for a value import
import { type Company, type Crew, type Document, edge, type Vehicle } from "../../../lib/api";

export const STEPS = ["company", "vehicle", "driver", "document", "summary"] as const;
export type Step = (typeof STEPS)[number];
export type Dialog = "company" | "vehicle" | "tag" | "document" | null;

/** Everything the steps pick from; `onError` must be stable (it runs the load). */
export function useFlowData(onError: (e: unknown) => void) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [crews, setCrews] = useState<Crew[]>([]);
  const fetchAll = useCallback(
    () => Promise.all([edge.companies(), edge.vehicles(), edge.crews()]),
    [],
  );
  const store = useCallback(([c, v, k]: [Company[], Vehicle[], Crew[]]) => {
    setCompanies(c);
    setVehicles(v);
    setCrews(k);
  }, []);
  const reload = useCallback(async () => store(await fetchAll()), [fetchAll, store]);
  useEffect(() => {
    fetchAll().then(store).catch(onError);
  }, [fetchAll, store, onError]);
  return { companies, vehicles, crews, reload };
}

/** The picks so far; a new company drops the truck, driver and documents of the old one. */
export function usePicks() {
  const [company, setCompanyRaw] = useState<Company | null>(null);
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [crew, setCrew] = useState<Crew | null>(null);
  const [docs, setDocs] = useState<Document[]>([]);
  const setCompany = (c: Company) => {
    if (c.code !== company?.code) {
      setVehicle(null);
      setCrew(null);
      setDocs([]);
    }
    setCompanyRaw(c);
  };
  const clear = () => {
    setCompanyRaw(null);
    setVehicle(null);
    setCrew(null);
    setDocs([]);
  };
  const addDoc = (d: Document) => setDocs((list) => [...list, d]);
  return { company, setCompany, vehicle, setVehicle, crew, setCrew, docs, addDoc, clear };
}

export type Picks = ReturnType<typeof usePicks>;

/** The steps already done, which the stepper lets the gate keeper go back to. */
export function doneSteps(p: Picks, step: Step): Set<Step> {
  const done = new Set<Step>();
  if (p.company) done.add("company");
  if (p.vehicle) done.add("vehicle");
  if (p.crew) done.add("driver");
  if (step === "summary") done.add("document");
  return done;
}

/** Whether Lanjut may go on from this step: each needs its pick, the document step may be skipped. */
export function canGoOn(p: Picks, step: Step): boolean {
  if (step === "company") return p.company !== null;
  if (step === "vehicle") return p.vehicle !== null;
  if (step === "driver") return p.crew !== null;
  return true;
}

/** The step after or before this one. */
export function stepBy(step: Step, by: 1 | -1): Step {
  return STEPS[STEPS.indexOf(step) + by] ?? step;
}

/** The vehicle's active tag, if it has one. */
export function activeTag(v: Vehicle | null): string | undefined {
  return v?.tags.find((x) => x.status === "ACTIVE")?.epc;
}

/** The plate of an unknown vehicle held at the gate, which sent the gate keeper here (hold-box.tsx). */
export const plateAsked = (): string =>
  typeof window === "undefined"
    ? ""
    : (new URLSearchParams(window.location.search).get("plat") ?? "");

/** That vehicle is registered: the next one starts with an empty plate. */
export function plateDone(): void {
  const url = new URL(window.location.href);
  url.searchParams.delete("plat");
  window.history.replaceState(null, "", url);
}

export type FlowNotice = (text: NoticeText) => void;
