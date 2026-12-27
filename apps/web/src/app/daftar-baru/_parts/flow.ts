"use client";

import { useCallback, useEffect, useState } from "react";

import type { NoticeText } from "@/components/notice";
// relative: the unit tests resolve no "@/" alias for a value import
import { type Company, type Crew, type Document, edge, type Vehicle } from "../../../lib/api";
import { type DriverDraft, NO_DRIVER, type SavedFlow } from "./saved-flow";

export const STEPS = ["company", "vehicle", "driver", "document", "summary"] as const;
export type Step = (typeof STEPS)[number];
export type Dialog = "company" | "vehicle" | "tag" | "document" | null;

type Lists = [Company[], Vehicle[], Crew[]];

/** Everything the steps pick from; `onError` and `onLoaded` must be stable (they run the load). */
export function useFlowData(onError: (e: unknown) => void, onLoaded: (lists: Lists) => void) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [crews, setCrews] = useState<Crew[]>([]);
  const fetchAll = useCallback(
    () => Promise.all([edge.companies(), edge.vehicles(), edge.crews()]),
    [],
  );
  const store = useCallback(([c, v, k]: Lists) => {
    setCompanies(c);
    setVehicles(v);
    setCrews(k);
  }, []);
  const reload = useCallback(async () => store(await fetchAll()), [fetchAll, store]);
  useEffect(() => {
    fetchAll()
      .then((lists) => {
        store(lists);
        onLoaded(lists);
      })
      .catch(onError);
  }, [fetchAll, store, onError, onLoaded]);
  return { companies, vehicles, crews, reload };
}

/** The picks so far, from `saved` on; a new company drops the truck, driver and documents of the old one. */
export function usePicks(saved: SavedFlow) {
  const [company, setCompanyRaw] = useState<Company | null>(saved.company);
  const [vehicle, setVehicle] = useState<Vehicle | null>(saved.vehicle);
  const [crew, setCrew] = useState<Crew | null>(saved.crew);
  const [docs, setDocs] = useState<Document[]>(saved.docs);
  const [driver, setDriverRaw] = useState<DriverDraft>(saved.driver);
  const setDriver = (change: Partial<DriverDraft>) => setDriverRaw((d) => ({ ...d, ...change }));
  const drop = () => {
    setVehicle(null);
    setCrew(null);
    setDocs([]);
    setDriverRaw(NO_DRIVER);
  };
  const setCompany = (c: Company) => {
    if (c.code !== company?.code) drop();
    setCompanyRaw(c);
  };
  const clear = () => {
    setCompanyRaw(null);
    drop();
  };
  // a pick kept from before may have changed since (a tag, a name) or be gone
  const refresh = useCallback(([companies, vehicles, crews]: Lists) => {
    setCompanyRaw((c) => companies.find((x) => x.code === c?.code) ?? null);
    setVehicle((v) => vehicles.find((x) => x.id === v?.id) ?? null);
    setCrew((k) => crews.find((x) => x.id === k?.id) ?? null);
  }, []);
  const addDoc = (d: Document) => setDocs((list) => [...list, d]);
  const picks = { company, setCompany, vehicle, setVehicle, crew, setCrew, docs, addDoc };
  return { ...picks, driver, setDriver, clear, refresh };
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

/** The step to show: the one asked for, or the first before it whose pick is missing (deleted while another page was open). */
export function openStep(p: Picks, asked: Step): Step {
  return STEPS.slice(0, STEPS.indexOf(asked)).find((s) => !canGoOn(p, s)) ?? asked;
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
