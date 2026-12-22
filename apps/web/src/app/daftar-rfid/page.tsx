"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { EmptyHint } from "@/components/empty-hint";
import { Select } from "@/components/inputs";
import { info, Notice, type NoticeText } from "@/components/notice";
import { ReaderState } from "@/components/rfid-reads";
import { Shell } from "@/components/shell";
import { ActiveTags, SidePick, useSideLabel } from "@/components/tag-side";
import { edge, type Vehicle } from "@/lib/api";
import { onlySide, type ReaderLive, rfid, type RfidReader, type TagSide } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { SeenTags } from "./_parts/seen-tags";
import { untagged } from "./_parts/standby";
import { useBindTag, useStandby, useWhere } from "./_parts/use-standby";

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
  ready: boolean; // the readers are known and at least one is on
  pick: string;
  onPick: (id: string) => void;
  side: TagSide | "";
  onSide: (side: TagSide | "") => void;
}

/** Step 1: a vehicle with room for a tag, then the side of the truck the tag goes on. */
function VehiclePick({ vehicles, ready, pick, onPick, side, onSide }: PickProps) {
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
        <EmptyHint text={t("noVehicles")} href="/kendaraan" link={t("goVehicles")} />
      ) : (
        <Select aria-label={t("pick")} value={pick} onValue={onPick} disabled={!ready}>
          <option value="">{t("pick")}</option>
          {choices.map((v) => (
            <option key={v.id} value={v.id}>
              {v.plate} · {v.company_name}
            </option>
          ))}
        </Select>
      )}
      {vehicle && (
        <>
          <p className="hint">{t("sideHint")}</p>
          <ActiveTags vehicle={vehicle} />
          <SidePick vehicle={vehicle} value={side} onValue={onSide} disabled={!ready} />
        </>
      )}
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
function StandbyStatus({
  vehicle,
  side,
  step,
}: {
  vehicle?: Vehicle;
  side: TagSide | "";
  step: Step;
}) {
  const t = useTranslations("rfidRegister");
  const where = useWhere();
  const sideText = useSideLabel();
  if (!vehicle || !side) return <p className="hint">{t("pickFirst")}</p>;
  if (step.kind === "wait")
    return <p className="hint">{t("waiting", { plate: vehicle.plate, side: sideText(side) })}</p>;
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

/** The picked vehicle and side; standby runs once both are picked (the one free side is preselected). */
function usePick(vehicles: Vehicle[] | null, start: (on: boolean) => void) {
  const [pick, setPick] = useState("");
  const [side, setSide] = useState<TagSide | "">("");
  const pickSide = (id: string, s: TagSide | "") => {
    setSide(s);
    start(id !== "" && s !== "");
  };
  const choose = (id: string) => {
    setPick(id);
    const v = vehicles?.find((x) => x.id === id);
    pickSide(id, v ? onlySide(v) : "");
  };
  const vehicle = vehicles?.find((v) => v.id === pick);
  return { pick, side, vehicle, choose, onSide: (s: TagSide | "") => pickSide(pick, s) };
}

/** Daftar RFID: pick a vehicle and its side, then every reader (IN, OUT, the desk) waits for one new tag, and a confirmation binds it. */
export default function RegisterTagPage() {
  const t = useTranslations("rfidRegister");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { vehicles, readers, reload } = useData(onError);
  const standby = useStandby(readers, vehicles);
  const { pick, side, vehicle, choose, onSide } = usePick(vehicles, standby.start);
  const modal = useBindTag({
    vehicle,
    side,
    standby,
    setNotice,
    onError,
    onBound: async () => {
      choose("");
      await reload();
    },
  });
  const ready = standby.live !== null && (readers?.length ?? 0) > 0;
  return (
    <Shell view="rfid" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      {modal}
      <VehiclePick
        vehicles={vehicles}
        ready={ready}
        pick={pick}
        onPick={choose}
        side={side}
        onSide={onSide}
      />
      <section className="panel">
        <div className="panel-head">
          <h2>{t("readersTitle")}</h2>
        </div>
        {readers && <Readers readers={readers} live={standby.live?.readers ?? []} />}
        <div role="status">
          <StandbyStatus vehicle={vehicle} side={side} step={standby.step} />
        </div>
      </section>
      <SeenTags tags={standby.now} />
    </Shell>
  );
}
