"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { EnabledCheck } from "@/components/device-form";
import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { fail, type NoticeText, ok } from "@/components/notice";
import { useReasonText } from "@/lib/reasons";
import {
  type NetworkForm,
  networkInput,
  readerActionFailure,
  readerAt,
  type ReaderNetwork,
  type RfidReader,
  rfid,
} from "@/lib/rfid";

type Notify = (text: NoticeText) => void;

/** A failed reader action in words: unknown, not an Electron, not answering, else the usual text; never the edge's own. */
function useActionError() {
  const t = useTranslations("rfidReaders.electron.fail");
  const { errorText } = useReasonText();
  return (e: unknown): NoticeText => {
    const why = readerActionFailure(e);
    return fail(why ? t(why) : errorText(e));
  };
}

/** One action at a time: what it did goes to onNotice, or why not. */
function useAction(onNotice: Notify) {
  const failure = useActionError();
  const [busy, setBusy] = useState(false);
  async function run(work: () => Promise<void>, done: string) {
    setBusy(true);
    try {
      await work();
      onNotice(ok(done));
    } catch (e) {
      onNotice(failure(e));
    } finally {
      setBusy(false);
    }
  }
  return { busy, run };
}

const FIELDS = ["ip", "netmask", "gateway", "port"] as const;

interface NetworkDialogProps {
  reader: RfidReader;
  now: ReaderNetwork;
  onSaved: (reader: RfidReader) => Promise<void>;
  onClose: () => void;
}

/** Ubah jaringan: the new address goes to the reader, then the reader's host and port here follow it. */
function NetworkDialog({ reader, now, onSaved, onClose }: NetworkDialogProps) {
  const t = useTranslations("rfidReaders.electron");
  const failure = useActionError();
  const [form, setForm] = useState<NetworkForm>({ ...now, port: String(now.port) });
  const [sure, setSure] = useState(false);
  const [notice, setNotice] = useState<NoticeText>(null);
  const [saving, setSaving] = useState(false);
  const input = networkInput(form);
  async function save() {
    if (!input) return;
    setSaving(true);
    try {
      await rfid.setNetwork(reader.code, input);
      await onSaved(await rfid.update(reader.id, readerAt(reader, input.ip, input.port)));
    } catch (e) {
      setNotice(failure(e));
    } finally {
      setSaving(false);
    }
  }
  return (
    <FormDialog
      title={t("netTitle", { code: reader.code })}
      hint={t("netWarning")}
      saving={saving}
      submitLabel={t("netSave")}
      canSubmit={input !== null && sure}
      notice={notice}
      onSubmit={() => void save()}
      onClose={onClose}
    >
      {FIELDS.map((f) => (
        <TextInput
          key={f}
          aria-label={t(`net.${f}`)}
          placeholder={t(`net.${f}`)}
          inputMode={f === "port" ? "numeric" : "decimal"}
          value={form[f]}
          onValue={(v) => setForm({ ...form, [f]: v })}
        />
      ))}
      <EnabledCheck label={t("netSure")} checked={sure} onChange={setSure} />
    </FormDialog>
  );
}

/** The reader's network as it reports it, and Ubah jaringan. */
function NetworkPart({ reader, onNotice, onSaved }: ElectronActionsProps) {
  const t = useTranslations("rfidReaders.electron");
  const { busy, run } = useAction(onNotice);
  const [net, setNet] = useState<ReaderNetwork | null>(null);
  const [editing, setEditing] = useState(false);
  const read = () => run(async () => setNet(await rfid.network(reader.code)), t("netRead"));
  return (
    <>
      <span className="row-tools">
        <button type="button" disabled={busy} onClick={() => void read()}>
          <ButtonIcon name="scan" />
          {t("netLoad")}
        </button>
        <button type="button" disabled={busy || net === null} onClick={() => setEditing(true)}>
          <ButtonIcon name="edit" />
          {t("netEdit")}
        </button>
      </span>
      {net && (
        <p className="hint">
          {t("netNow", { ...net, dhcp: net.dhcp ? t("dhcpOn") : t("dhcpOff") })}
        </p>
      )}
      {editing && net && (
        <NetworkDialog
          reader={reader}
          now={net}
          onClose={() => setEditing(false)}
          onSaved={async (moved) => {
            setEditing(false);
            setNet(null);
            await onSaved(moved);
          }}
        />
      )}
    </>
  );
}

interface ElectronActionsProps {
  reader: RfidReader;
  onNotice: Notify;
  onSaved: (reader: RfidReader) => Promise<void>; // its address moved with Ubah jaringan
}

/** An enabled Electron reader's own tools; nothing for another reader. */
export function ElectronActions(props: ElectronActionsProps) {
  const { driver, enabled, id } = props.reader;
  // keyed: another reader starts with its relays released
  return driver === "electron_tcp" && enabled ? <ElectronPanel key={id} {...props} /> : null;
}

/** An Electron reader's own tools: its two relays, a test beep, and its network. */
function ElectronPanel(props: ElectronActionsProps) {
  const t = useTranslations("rfidReaders.electron");
  const { reader, onNotice } = props;
  const { busy, run } = useAction(onNotice);
  const [relays, setRelays] = useState<[boolean, boolean]>([false, false]); // not stored: a reboot releases both
  const flip = (i: 0 | 1) => {
    const next: [boolean, boolean] = i === 0 ? [!relays[0], relays[1]] : [relays[0], !relays[1]];
    return run(
      async () => {
        await rfid.relay(reader.code, ...next);
        setRelays(next);
      },
      t("relayDone", { n: i + 1, state: next[i] ? t("relayOn") : t("relayOff") }),
    );
  };
  return (
    <section className="panel" aria-label={t("toolsTitle", { code: reader.code })}>
      <div className="panel-head">
        <h2>{t("toolsTitle", { code: reader.code })}</h2>
      </div>
      <span className="row-tools">
        {([0, 1] as const).map((i) => (
          <button
            key={i}
            type="button"
            aria-pressed={relays[i]}
            disabled={busy}
            onClick={() => void flip(i)}
          >
            {t("relay", { n: i + 1, state: relays[i] ? t("relayOn") : t("relayOff") })}
          </button>
        ))}
        <button
          type="button"
          disabled={busy}
          onClick={() => void run(() => rfid.beep(reader.code), t("beepDone"))}
        >
          <ButtonIcon name="sound" />
          {t("beepTest")}
        </button>
      </span>
      <p className="hint">{t("relayHint")}</p>
      <NetworkPart {...props} />
    </section>
  );
}
