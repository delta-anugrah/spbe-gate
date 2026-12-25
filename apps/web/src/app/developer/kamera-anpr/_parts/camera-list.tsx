"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { useModal } from "@/components/modal";
import { RowMenu } from "@/components/row-menu";
import { type AnprCamera, anprCameras, type CameraLive } from "@/lib/anpr-cameras";
import { useBusy } from "@/lib/use-busy";
import { useTable } from "@/lib/use-table";
import type { NoticeText } from "@/components/notice";
import { rowOpen } from "@/lib/row-open";

const COLUMNS = ["code", "name", "lane", "address", "status"] as const;
const address = (c: AnprCamera) => `${c.host}:${c.port}`;
const VALUE: Record<(typeof COLUMNS)[number], (c: AnprCamera) => string | number> = {
  code: (c) => c.code,
  name: (c) => c.name,
  lane: (c) => c.lane_code,
  address,
  status: (c) => (c.enabled ? 1 : 0),
};

/** Off, waiting for its password, giving frames, or not answering. */
export function CameraState({ camera, live }: { camera: AnprCamera; live?: CameraLive }) {
  const t = useTranslations("anprCameras");
  if (!camera.enabled) return <span className="tag">{t("status.off")}</span>;
  if (!camera.has_password) return <span className="tag warn">{t("status.noPassword")}</span>;
  if (live?.live) return <span className="tag ok">{t("status.live")}</span>;
  return <span className="tag bad">{t("status.down")}</span>;
}

interface CameraRowProps {
  c: AnprCamera;
  live?: CameraLive;
  busy: boolean;
  onEdit: () => void;
  onRemove: () => void;
}

function CameraRow({ c, live, busy, onEdit, onRemove }: CameraRowProps) {
  const t = useTranslations("anprCameras");
  return (
    <tr {...rowOpen(onEdit)}>
      <td>
        <span className="epc">{c.code}</span>
      </td>
      <td>
        <strong>{c.name}</strong>
      </td>
      <td>{c.lane_code}</td>
      <td>
        {address(c)} · {t(`brands.${c.brand}`)} · {t(`channels.${c.channel}`)}
      </td>
      <td>
        <CameraState camera={c} live={live} />
      </td>
      <td className="actions">
        <RowMenu
          name={c.name}
          disabled={busy}
          items={[
            { label: t("edit"), icon: "edit", onSelect: onEdit },
            { label: t("remove"), icon: "trash", danger: true, onSelect: onRemove },
          ]}
        />
      </td>
    </tr>
  );
}

interface CameraListProps {
  cameras: AnprCamera[];
  live: CameraLive[];
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
  onEdit: (camera: AnprCamera) => void;
}

/** The plate cameras of this site, one per lane; a deleted one the edge closes within seconds. */
export function CameraList({ cameras, live, reload, onNotice, onAdd, onEdit }: CameraListProps) {
  const t = useTranslations("anprCameras");
  const { confirm, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);
  const table = useTable(cameras, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (c) => [c.code, c.name, c.lane_code, address(c)].join(" "),
  });
  async function remove(c: AnprCamera) {
    const ok = await confirm({
      title: t("confirmRemove", { code: c.code }),
      message: t("removeHint"),
      confirmLabel: t("remove"),
      danger: true,
    });
    if (ok) await act(c.id, () => anprCameras.remove(c.id), t("removed", { code: c.code }));
  }
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: cameras.length })}
        table={table}
        empty={cameras.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((c) => (
          <CameraRow
            key={c.id}
            c={c}
            live={live.find((l) => l.code === c.code)}
            busy={busy !== null}
            onEdit={() => onEdit(c)}
            onRemove={() => void remove(c)}
          />
        ))}
      </DataTable>
      {modal}
    </>
  );
}
