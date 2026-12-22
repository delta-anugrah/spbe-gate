"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { DeviceFormDialog, EnabledCheck, HostPort } from "@/components/device-form";
import { Select, TextInput } from "@/components/inputs";
import {
  ANPR_BRANDS,
  ANPR_CHANNELS,
  type AnprBrand,
  type AnprCamera,
  anprCameras,
  type AnprChannel,
  type AnprSetup,
  type CameraForm,
  cameraInput,
} from "@/lib/anpr-cameras";
import { useSubmit } from "@/lib/use-submit";
import type { NoticeText } from "@/components/notice";

const DEFAULT_PORT = "554"; // RTSP

type Lanes = AnprSetup["lanes"];
type Set = (patch: Partial<CameraForm>) => void;

const formOf = (c: AnprCamera | null, lanes: Lanes): CameraForm =>
  c
    ? { ...c, port: String(c.port), password: "" }
    : {
        name: "",
        lane_id: lanes[0]?.id ?? "",
        host: "",
        port: DEFAULT_PORT,
        username: "admin",
        channel: ANPR_CHANNELS[0],
        brand: ANPR_BRANDS[0],
        enabled: true,
        password: "",
      };

/** The main stream reads plates best; the sub stream costs the mini PC less. */
function ChannelSelect({ form, set }: { form: CameraForm; set: Set }) {
  const t = useTranslations("anprCameras");
  return (
    <Select
      name="channel"
      aria-label={t("channel")}
      value={form.channel}
      onValue={(v) => set({ channel: Number(v) as AnprChannel })}
    >
      {ANPR_CHANNELS.map((c) => (
        <option key={c} value={c}>
          {t(`channels.${c}`)}
        </option>
      ))}
    </Select>
  );
}

/** The camera's maker: the edge builds its RTSP and picture address from it. */
function BrandSelect({ form, set }: { form: CameraForm; set: Set }) {
  const t = useTranslations("anprCameras");
  return (
    <Select
      name="brand"
      aria-label={t("brand")}
      value={form.brand}
      onValue={(v) => set({ brand: v as AnprBrand })}
    >
      {ANPR_BRANDS.map((b) => (
        <option key={b} value={b}>
          {t(`brands.${b}`)}
        </option>
      ))}
    </Select>
  );
}

/** Which lane the camera watches, and its RTSP address. */
function WhereFields({ form, set, lanes }: { form: CameraForm; set: Set; lanes: Lanes }) {
  const t = useTranslations("anprCameras");
  return (
    <>
      <TextInput
        name="name"
        placeholder={t("namePlaceholder")}
        aria-label={t("name")}
        value={form.name}
        onValue={(name) => set({ name })}
        required
      />
      <Select
        name="lane"
        aria-label={t("lane")}
        value={form.lane_id}
        onValue={(v) => set({ lane_id: v })}
      >
        {lanes.map((l) => (
          <option key={l.id} value={l.id}>
            {l.code}
          </option>
        ))}
      </Select>
      <BrandSelect form={form} set={set} />
      <HostPort labels={{ host: t("host"), port: t("port") }} value={form} set={set} />
      <ChannelSelect form={form} set={set} />
    </>
  );
}

/** The camera's login; an empty password keeps the one the edge holds. */
function LoginFields({ form, set, saved }: { form: CameraForm; set: Set; saved: boolean }) {
  const t = useTranslations("anprCameras");
  return (
    <>
      <TextInput
        name="username"
        aria-label={t("username")}
        placeholder={t("username")}
        value={form.username}
        onValue={(username) => set({ username })}
      />
      <input
        type="password"
        name="password"
        autoComplete="new-password"
        aria-label={t("password")}
        placeholder={saved ? t("passwordKeep") : t("password")}
        value={form.password}
        onChange={(e) => set({ password: e.target.value })}
      />
      <EnabledCheck
        label={t("enabled")}
        checked={form.enabled}
        onChange={(enabled) => set({ enabled })}
      />
    </>
  );
}

interface CameraFormProps {
  camera: AnprCamera | null; // null: a new one
  lanes: Lanes;
  notice: NoticeText;
  onSaved: (camera: AnprCamera) => Promise<void>;
  onError: (e: unknown) => void;
  onClose: () => void;
}

function useCameraForm({ camera, lanes, onSaved, onError }: CameraFormProps) {
  const [form, setForm] = useState(() => formOf(camera, lanes));
  const { saving, submit } = useSubmit(onError);
  const input = cameraInput(form);
  const [created, setCreated] = useState<AnprCamera | null>(null); // saved, its password not yet
  const set: Set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const save = () =>
    submit(async () => {
      if (!input) return;
      const target = camera ?? created;
      const saved = target
        ? await anprCameras.update(target.id, input.camera)
        : await anprCameras.create(input.camera);
      setCreated(saved); // a failed password below retries as an edit, not a second camera
      if (input.password !== null) await anprCameras.setPassword(saved.id, input.password);
      await onSaved(saved);
    });
  return { form, set, input, saving, save };
}

/** A camera, new or edited; the edge opens (or reopens) its stream within a few seconds. */
export function CameraFormDialog(props: CameraFormProps) {
  const t = useTranslations("anprCameras");
  const f = useCameraForm(props);
  return (
    <DeviceFormDialog
      labels={{
        add: t("addTitle"),
        edit: t("editTitle", { code: props.camera?.code ?? "" }),
        hint: t("formHint"),
        save: t("save"),
        saving: t("saving"),
      }}
      isNew={props.camera === null}
      notice={props.notice}
      saving={f.saving}
      canSubmit={f.input !== null}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <WhereFields form={f.form} set={f.set} lanes={props.lanes} />
      <LoginFields form={f.form} set={f.set} saved={props.camera?.has_password ?? false} />
    </DeviceFormDialog>
  );
}
