"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { PlateInput } from "@/components/plate-input";
import { edge, type Lane, type Vehicle } from "@/lib/api";
import { plateOk } from "@/lib/plate";

import type { Run } from "./run";
import { identifying } from "./steps";
import { Select } from "@/components/inputs";

const PERCENT = 100;

interface DeviceProps {
  lane: Lane;
  laneId: string;
  run: Run;
}

function TagForm({ lane, laneId, run, vehicles }: DeviceProps & { vehicles: Vehicle[] }) {
  const t = useTranslations("gate");
  const [epc, setEpc] = useState("");
  const open = lane.state === "IDLE" || identifying(lane);
  const tagged = vehicles.flatMap((v) => {
    const tag = v.tags.find((x) => x.status === "ACTIVE");
    return v.status === "ACTIVE" && tag ? [{ plate: v.plate, epc: tag.epc }] : [];
  });

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await run(() => edge.laneRfid(laneId, epc))) setEpc("");
  }

  return (
    <form onSubmit={(e) => void submit(e)}>
      <Select
        name="simulate"
        aria-label={t("pickTag")}
        value={tagged.some((x) => x.epc === epc) ? epc : ""}
        onValue={(v) => setEpc(v)}
      >
        <option value="">{t("pickTagOption")}</option>
        {tagged.map((x) => (
          <option key={x.epc} value={x.epc}>
            {t("tagOption", { plate: x.plate, epc: x.epc })}
          </option>
        ))}
      </Select>
      <input
        type="text"
        name="epc"
        autoComplete="off"
        placeholder={t("epcPlaceholder")}
        aria-label={t("epcLabel")}
        value={epc}
        onChange={(e) => setEpc(e.target.value)}
      />
      <button type="submit" disabled={!epc.trim() || !open}>
        <ButtonIcon name="scan" />
        {t("readTag")}
      </button>
    </form>
  );
}

/** The native file input hidden (its "Choose File" text is the browser's, in English): a button and the file's name instead. */
function PhotoPicker({ file, onPick }: { file: File | null; onPick: (file: File | null) => void }) {
  const t = useTranslations("gate");
  const input = useRef<HTMLInputElement>(null);
  const labelId = useId();
  return (
    <div className="field">
      <span className="label" id={labelId}>
        {t("photo")}
      </span>
      <input
        ref={input}
        type="file"
        name="photo"
        accept="image/*"
        hidden
        aria-labelledby={labelId}
        onChange={(e) => onPick(e.target.files?.[0] ?? null)}
      />
      <span className="file-pick">
        <button type="button" aria-describedby={labelId} onClick={() => input.current?.click()}>
          <ButtonIcon name="photo" />
          {t("pickPhoto")}
        </button>
        <span className="muted">{file?.name ?? t("noFile")}</span>
      </span>
    </div>
  );
}

/** A truck photo read as the lane's ANPR camera would read a frame; the photo stays in the browser. */
function PhotoForm({ lane, laneId, run }: DeviceProps) {
  const t = useTranslations("gate");
  const [photo, setPhoto] = useState<File | null>(null);
  const [read, setRead] = useState<string | null>(null);
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo]);
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  async function submit(e: FormEvent, file: File) {
    e.preventDefault();
    setRead(null);
    await run(async () => {
      const r = await edge.lanePlatePhoto(laneId, file);
      const said = {
        plate: r.plate ?? "",
        conf: Math.round(r.plate_read.conf * PERCENT),
        known: r.vehicle ? t("known") : t("unknown"),
      };
      setRead(t("photoRead", said));
      return r;
    });
  }

  return (
    <form onSubmit={(e) => (photo ? void submit(e, photo) : e.preventDefault())}>
      <PhotoPicker
        file={photo}
        onPick={(file) => {
          setPhoto(file);
          setRead(null);
        }}
      />
      {preview && <img className="photo-preview" src={preview} alt={t("photoAlt")} />}
      {read && (
        <p className="tag ok" role="status">
          {read}
        </p>
      )}
      <button type="submit" disabled={!photo || !(lane.state === "IDLE" || identifying(lane))}>
        <ButtonIcon name="scan" />
        {t("readPhoto")}
      </button>
    </form>
  );
}

function PlateForm({ lane, laneId, run }: DeviceProps) {
  const t = useTranslations("gate");
  const [plate, setPlate] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await run(() => edge.lanePlate(laneId, plate))) setPlate("");
  }

  return (
    <form onSubmit={(e) => void submit(e)}>
      <PlateInput
        name="plate"
        placeholder={t("platePlaceholder")}
        aria-label={t("plateLabel")}
        value={plate}
        onValue={setPlate}
      />
      <button type="submit" disabled={!plateOk(plate) || !identifying(lane)}>
        <ButtonIcon name="check" />
        {t("usePlate")}
      </button>
    </form>
  );
}

/** The gate's devices, simulated from the tablet until they are installed (M2/M7): loop, tag, ANPR, plate. */
export function DevicePanel({
  lane,
  laneId,
  vehicles,
  run,
}: DeviceProps & { vehicles: Vehicle[] }) {
  const t = useTranslations("gate");
  const idle = lane.state === "IDLE";
  return (
    <section className="panel device-panel">
      <div className="panel-head">
        <h2>{t("devices")}</h2>
        <span className="muted">{t("devicesHint")}</span>
      </div>
      <p className="hint">{t("devicesText")}</p>
      <div className="device-row">
        <button
          className="primary"
          disabled={!idle}
          onClick={() => void run(() => edge.laneArrive(laneId))}
        >
          <ButtonIcon name="truck" />
          {t("arrive")}
        </button>
        <button disabled={idle} onClick={() => void run(() => edge.laneLeave(laneId))}>
          <ButtonIcon name="check" />
          {t("leave")}
        </button>
      </div>
      <TagForm lane={lane} laneId={laneId} run={run} vehicles={vehicles} />
      <PhotoForm lane={lane} laneId={laneId} run={run} />
      <PlateForm lane={lane} laneId={laneId} run={run} />
    </section>
  );
}
