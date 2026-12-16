"use client";

import type { ReactNode } from "react";

import { FormDialog } from "@/components/form-dialog";
import { NumberInput, TextInput } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";

// the parts the Developer's device forms share (Reader RFID, Kamera ANPR); each page gives its own labels

type Address = { host: string; port: string };

interface HostPortProps {
  labels: Address;
  value: Address;
  set: (patch: Partial<Address>) => void;
}

/** Where the device answers on the network. */
export function HostPort({ labels, value, set }: HostPortProps) {
  return (
    <>
      <TextInput
        name="host"
        placeholder={labels.host}
        aria-label={labels.host}
        value={value.host}
        onValue={(host) => set({ host })}
      />
      <NumberInput
        name="port"
        aria-label={labels.port}
        value={value.port}
        onValue={(port) => set({ port })}
      />
    </>
  );
}

interface EnabledProps {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

/** Whether the edge uses the device. */
export function EnabledCheck({ label, checked, onChange }: EnabledProps) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  );
}

interface DeviceDialogProps {
  labels: { add: string; edit: string; hint: string; save: string; saving: string };
  isNew: boolean;
  notice: NoticeText;
  saving: boolean;
  canSubmit: boolean;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}

/** A device's form, new or edited. */
export function DeviceFormDialog({ labels, isNew, saving, children, ...rest }: DeviceDialogProps) {
  return (
    <FormDialog
      title={isNew ? labels.add : labels.edit}
      hint={labels.hint}
      saving={saving}
      submitLabel={saving ? labels.saving : labels.save}
      {...rest}
    >
      {children}
    </FormDialog>
  );
}
