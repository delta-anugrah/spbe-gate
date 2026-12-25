"use client";

import { useTranslations } from "next-intl";

import { type NoticeText, ok } from "@/components/notice";
import { AddDocument } from "@/app/dokumen/_parts/add-document";
import { AddVehicle } from "@/app/kendaraan/_parts/add-vehicle";
import { TagDialog } from "@/app/kendaraan/_parts/tag-dialog";
import { AddCompany } from "@/app/perusahaan/_parts/add-company";
import type { Company } from "@/lib/api";

import { type Dialog, type FlowNotice, type Picks, plateAsked, plateDone } from "./flow";

interface FlowDialogsProps {
  dialog: Dialog;
  setDialog: (d: Dialog) => void;
  p: Picks;
  notice: NoticeText;
  setNotice: FlowNotice;
  onError: (e: unknown) => void;
  reload: () => Promise<void>;
}

type DialogProps = Omit<FlowDialogsProps, "dialog">;

const common = (props: DialogProps) => ({
  notice: props.notice,
  onError: props.onError,
  onClose: () => props.setDialog(null),
});

function CompanyDialog(props: DialogProps) {
  const t = useTranslations("registerFlow");
  return (
    <AddCompany
      {...common(props)}
      kind="AGENT"
      onSaved={async (c) => {
        props.setDialog(null);
        props.p.setCompany(c);
        props.setNotice(ok(t("companySaved", { name: c.name })));
        await props.reload();
      }}
    />
  );
}

function VehicleDialog({ company, ...props }: DialogProps & { company: Company }) {
  return (
    <AddVehicle
      {...common(props)}
      companies={[company]}
      type={company.kind === "AGENT" ? "AGENT_TRUCK" : "SKID_TANK"}
      plate={plateAsked()}
      onSaved={async (v) => {
        plateDone();
        props.p.setVehicle(v);
        props.setDialog("tag"); // straight on to the tag, as Kendaraan does
        await props.reload();
      }}
    />
  );
}

function TagFlowDialog(props: DialogProps) {
  const tv = useTranslations("vehicles");
  const vehicle = props.p.vehicle;
  if (!vehicle) return null;
  return (
    <TagDialog
      {...common(props)}
      vehicle={vehicle}
      cancelLabel={tv("tagLater")}
      onSaved={async (v) => {
        props.setDialog(null);
        props.p.setVehicle(v);
        props.setNotice(ok(tv("tagSaved", { plate: v.plate })));
        await props.reload();
      }}
    />
  );
}

function DocumentDialog({ company, ...props }: DialogProps & { company: Company }) {
  const t = useTranslations("registerFlow");
  const vehicle = props.p.vehicle;
  return (
    <AddDocument
      {...common(props)}
      companies={[company]}
      vehicles={vehicle ? [vehicle] : []}
      initial={{
        kind: vehicle?.type === "SKID_TANK" ? "SPA" : "LO",
        companyCode: company.code,
        plate: vehicle?.plate ?? "",
      }}
      onSaved={(d) => {
        props.setDialog(null);
        props.p.addDoc(d);
        props.setNotice(ok(t("docMade", { type: d.type, number: d.number })));
        return Promise.resolve();
      }}
    />
  );
}

/** The open dialog: the existing Tambah forms of Perusahaan, Kendaraan (with Pasang tag) and Dokumen, fed with the picks so far. */
export function FlowDialogs({ dialog, ...props }: FlowDialogsProps) {
  const company = props.p.company;
  if (dialog === "company") return <CompanyDialog {...props} />;
  if (dialog === "tag") return <TagFlowDialog {...props} />;
  if (!company) return null;
  if (dialog === "vehicle") return <VehicleDialog {...props} company={company} />;
  if (dialog === "document") return <DocumentDialog {...props} company={company} />;
  return null;
}
