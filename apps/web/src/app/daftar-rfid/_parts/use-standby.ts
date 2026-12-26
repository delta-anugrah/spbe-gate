"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useModal } from "@/components/modal";
import { type NoticeText, ok } from "@/components/notice";
import { edge, type Vehicle } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { nextSide, rfid, type RfidReader } from "@/lib/rfid";
import { usePoll } from "@/lib/use-poll";

import { arrivals, type Detected, detected, forget, type Marks, nextStep } from "./standby";

const LIVE_POLL_MS = 1000;

/** Where a tag was read, in the gate keeper's words: the reader and its lane, or the desk. */
export function useWhere() {
  const t = useTranslations("rfidRegister");
  return (d: Detected) =>
    d.lane
      ? t("whereLane", { reader: d.reader, lane: d.lane })
      : t("whereDesk", { reader: d.reader });
}

/** Every reader read every second; the marks forget a tag the moment no reader sees it any more. */
export function useStandby(readers: RfidReader[] | null, vehicles: Vehicle[] | null) {
  const [marks, setMarks] = useState<Marks>(() => ({ before: null, skipped: new Set() }));
  const here = useRef(new Set<string>());
  const load = useCallback(async () => {
    const live = await rfid.live();
    here.current = new Set(live.flatMap((r) => r.reads.map((x) => x.epc)));
    setMarks((m) => forget(m, here.current));
    return { readers: live, at: browserClock.now().getTime() };
  }, []);
  const [live] = usePoll(load, LIVE_POLL_MS);
  const now = live && readers && vehicles ? detected(live.readers, readers, vehicles) : [];
  const fresh = marks.before ? arrivals(now, marks.before, marks.skipped) : [];
  return {
    live,
    now, // every tag read now, picked vehicle or not (Tag terbaca)
    fresh,
    step: nextStep(fresh),
    // standby starts (a vehicle picked) or stops (none): what is there now never counts
    start: (on: boolean) =>
      setMarks({ before: on ? new Set(here.current) : null, skipped: new Set() }),
    skip: (epc: string) => setMarks((m) => ({ ...m, skipped: new Set(m.skipped).add(epc) })),
  };
}

interface BindProps {
  vehicle: Vehicle | undefined;
  standby: ReturnType<typeof useStandby>;
  setNotice: (n: NoticeText) => void;
  onError: (e: unknown) => void;
  onBound: () => Promise<void>;
}

/** Once one free tag came in: ask, read standby again (another tag may have come meanwhile), then bind it. */
export function useBindTag({ vehicle, standby, setNotice, onError, onBound }: BindProps) {
  const t = useTranslations("rfidRegister");
  const where = useWhere();
  const { confirm, modal } = useModal();
  const asking = useRef(false);
  const latest = useRef(standby.fresh);
  useEffect(() => {
    latest.current = standby.fresh;
  });

  async function bind(v: Vehicle, tag: Detected) {
    const said = { epc: tag.epc, where: where(tag), plate: v.plate };
    const yes = await confirm({
      title: t("confirmTitle", { plate: v.plate }),
      message: t("confirmMessage", said),
      confirmLabel: t("confirmYes"),
    });
    if (!yes) return standby.skip(tag.epc);
    const still = latest.current;
    if (still.length !== 1 || still[0]?.epc !== tag.epc) return setNotice(t("changed")); // never guess
    const saved = await edge.vehicleTag(v.id, tag.epc, nextSide(v));
    setNotice(ok(t("saved", { ...said, plate: saved.plate })));
    await onBound();
  }

  useEffect(() => {
    const { step } = standby;
    if (step.kind !== "confirm" || !vehicle || asking.current) return;
    asking.current = true;
    bind(vehicle, step.tag)
      .catch((e: unknown) => {
        standby.skip(step.tag.epc); // not asked again until it is taken away and held up again
        onError(e);
      })
      .finally(() => (asking.current = false));
  });

  return modal;
}
