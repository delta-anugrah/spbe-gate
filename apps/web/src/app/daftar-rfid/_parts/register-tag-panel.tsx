"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { EmptyHint } from "@/components/empty-hint";
import { info, Notice, type NoticeText } from "@/components/notice";
import { ReaderState } from "@/components/rfid-reads";
import { SearchSelect } from "@/components/search-select";
import { ActiveTags } from "@/components/tag-side";
import { edge, type Vehicle } from "@/lib/api";
import { activeTags, type ReaderLive, rfid, type RfidReader } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { SeenTags } from "./seen-tags";
import { untagged } from "./standby";
import { useBindTag, useStandby, useWhere } from "./use-standby";

/** The vehicles and the enabled readers; `onError` must be stable (it runs the load). */
function useData(onError: (e: unknown) => void) {
  const [vehicles, setVehicles] = useState<Vehicle[] | null>(null);
  const [readers, setReaders] = useState<RfidReader[] | null>(null);
  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);
  useEffect(() => {
    Promise.all([edge.vehicles(), rfid.setup()])
      .then(([list, setup]) => {
        setVehicles(list);
        setReaders(setup.readers.filter((r) => r.enabled));
      })
      .catch(onError);
  }, [onError]);
  return { vehicles, readers, reload };
}

interface PickProps {
  vehicles: Vehicle[] | null;
  pick: string;
  onPick: (id: string) => void;
}

/** Step 1: a vehicle with room for a tag; to be picked with or without a reader (it was greyed out without one, Abel 2026-12-25). */
function VehiclePick({ vehicles, pick, onPick }: PickProps) {
  const t = useTranslations("rfidRegister");
  const choices = vehicles ? untagged(vehicles) : [];
  const vehicle = choices.find((v) => v.id === pick);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("vehicleTitle")}</h2>
      </div>
      <p className="hint">{t("vehicleHint")}</p>
      {vehicles && choices.length === 0 ? (
        <EmptyHint text={t("noVehicles")} href="/kendaraan?tab=kendaraan" link={t("goVehicles")} />
      ) : (
        <SearchSelect
          label={t("pick")}
          value={pick}
          onValue={onPick}
          options={[
            { value: "", label: t("pick") },
            ...choices.map((v) => ({
              value: v.id,
              label: `${v.plate} · ${v.company_name} · ${t("tagCount", { count: activeTags(v).length })}`,
            })),
          ]}
        />
      )}
      {vehicle && <ActiveTags vehicle={vehicle} />}
    </section>
  );
}

/** Every enabled reader on standby at once, each with how it is doing. */
function Readers({ readers, live }: { readers: RfidReader[]; live: ReaderLive[] }) {
  const t = useTranslations("rfidRegister");
  if (readers.length === 0) return <Notice text={info(t("noReader"))} />;
  return (
    <ul className="standby-readers" aria-label={t("readersTitle")}>
      {readers.map((r) => {
        const lanes = [...new Set(r.antennas.map((a) => a.lane_code ?? t("desk")))].join(", ");
        return (
          <li key={r.code}>
            <span>
              <b>{r.code}</b> · {r.name} <small className="muted">({lanes})</small>
            </span>
            <ReaderState enabled live={live.find((x) => x.code === r.code)} />
          </li>
        );
      })}
    </ul>
  );
}

/** Step 2's line: what standby is waiting for or why it does not ask. */
function StandbyStatus({ vehicle, step }: { vehicle?: Vehicle; step: Step }) {
  const t = useTranslations("rfidRegister");
  const where = useWhere();
  if (!vehicle) return <p className="hint">{t("pickFirst")}</p>;
  if (step.kind === "wait") return <p className="hint">{t("waiting", { plate: vehicle.plate })}</p>;
  if (step.kind === "confirm") return <p className="hint">{t("asking")}</p>;
  if (step.kind === "taken") {
    const plate = step.tag.owner?.plate ?? "";
    return (
      <p className="hint">{t("taken", { epc: step.tag.epc, where: where(step.tag), plate })}</p>
    );
  }
  return (
    <>
      <p className="hint">{t("many", { count: step.tags.length })}</p>
      <ul className="modal-list">
        {step.tags.map((d) => (
          <li key={d.epc}>
            {d.epc} · {where(d)}
            {d.owner ? ` · ${d.owner.plate}` : ""}
          </li>
        ))}
      </ul>
    </>
  );
}

type Step = ReturnType<typeof useStandby>["step"];

/** The picked vehicle; standby runs while one is. */
function usePick(vehicles: Vehicle[] | null, start: (on: boolean) => void) {
  const [pick, setPick] = useState("");
  const choose = (id: string) => {
    setPick(id);
    start(id !== "");
  };
  return { pick, vehicle: vehicles?.find((v) => v.id === pick), choose };
}

/** Kendaraan's tab Pasang Tag: pick a vehicle, then every reader (IN, OUT, the desk) waits for one new tag, and a confirmation binds it. */
export function RegisterTagPanel() {
  const t = useTranslations("rfidRegister");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { vehicles, readers, reload } = useData(onError);
  const standby = useStandby(readers, vehicles);
  const { pick, vehicle, choose } = usePick(vehicles, standby.start);
  const modal = useBindTag({
    vehicle,
    standby,
    setNotice,
    onError,
    onBound: async () => {
      choose("");
      await reload();
    },
  });
  return (
    <>
      <Notice text={notice} />
      {modal}
      <VehiclePick vehicles={vehicles} pick={pick} onPick={choose} />
      <section className="panel">
        <div className="panel-head">
          <h2>{t("readersTitle")}</h2>
        </div>
        {readers && <Readers readers={readers} live={standby.live?.readers ?? []} />}
        <div role="status">
          <StandbyStatus vehicle={vehicle} step={standby.step} />
        </div>
      </section>
      <SeenTags tags={standby.now} />
    </>
  );
}
