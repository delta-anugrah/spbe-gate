"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { type Company, edge, type Vehicle, type VehicleType } from "@/lib/api";
import { errorText, VEHICLE_TYPE } from "@/lib/messages";

const COMPANY_KIND: Record<VehicleType, Company["kind"]> = { SKID_TANK: "TRANSPORTER", AGENT_TRUCK: "AGENT" };

/** Kendaraan: the plate (ANPR) and the RFID tag the gate knows a vehicle by. */
export default function VehiclesPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);

  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles()])
      .then(([companyList, vehicleList]) => {
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  async function saved(v: Vehicle) {
    const tag = v.tags.find((t) => t.status === "ACTIVE");
    setNotice(`${v.plate} terdaftar${tag ? ` dengan tag RFID ${tag.epc}` : ", tag RFID belum diisi"}`);
    await reload();
  }

  return (
    <Shell view="vehicles" title="Kendaraan" subtitle="Plat nomor dan tag RFID">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <div className="columns">
        <AddVehicle companies={companies} onSaved={saved} onError={(e) => setNotice(errorText(e))} />
        <VehicleList vehicles={vehicles} reload={reload} onNotice={setNotice} />
      </div>
    </Shell>
  );
}

function AddVehicle({
  companies,
  onSaved,
  onError,
}: {
  companies: Company[];
  onSaved: (v: Vehicle) => Promise<void>;
  onError: (e: unknown) => void;
}) {
  const [plate, setPlate] = useState("");
  const [type, setType] = useState<VehicleType>("SKID_TANK");
  const [companyCode, setCompanyCode] = useState("");
  const [epc, setEpc] = useState("");
  const [saving, setSaving] = useState(false);
  const fitting = companies.filter((c) => c.kind === COMPANY_KIND[type]);
  const company = fitting.some((c) => c.code === companyCode) ? companyCode : (fitting[0]?.code ?? "");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const v = await edge.createVehicle({
        plate,
        type,
        company_code: company,
        ...(epc.trim() ? { epc } : {}),
      });
      setPlate("");
      setEpc("");
      await onSaved(v);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Daftar kendaraan</h2>
      </div>
      <p className="hint">
        Plat boleh ditulis bebas (mis. b9123kxa), disimpan dalam format plat Indonesia. Kode tag RFID boleh dikosongkan
        dan diisi nanti.
      </p>
      <form onSubmit={submit}>
        <fieldset disabled={saving}>
          <input
            type="text"
            name="plate"
            autoComplete="off"
            placeholder="Nomor plat, mis. B 9123 KXA"
            aria-label="Nomor plat"
            value={plate}
            onChange={(e) => setPlate(e.target.value)}
            required
          />
          <div className="row">
            <select
              name="type"
              autoComplete="off"
              aria-label="Jenis kendaraan"
              value={type}
              onChange={(e) => setType(e.target.value as VehicleType)}
            >
              <option value="SKID_TANK">Skid tank</option>
              <option value="AGENT_TRUCK">Truk agen</option>
            </select>
            <select
              name="company"
              autoComplete="off"
              aria-label="Perusahaan"
              value={company}
              onChange={(e) => setCompanyCode(e.target.value)}
            >
              {fitting.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <input
            type="text"
            name="epc"
            autoComplete="off"
            placeholder="Kode tag RFID (EPC), mis. E28011700000020A1B2C3D01"
            aria-label="Kode tag RFID"
            value={epc}
            onChange={(e) => setEpc(e.target.value)}
          />
          <button type="submit" className="primary" disabled={plate.trim().length < 3 || !company}>
            {saving ? "Menyimpan…" : "Simpan kendaraan"}
          </button>
        </fieldset>
      </form>
    </section>
  );
}

function VehicleList({
  vehicles,
  reload,
  onNotice,
}: {
  vehicles: Vehicle[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const { confirm, prompt, modal } = useModal();

  async function act(v: Vehicle, run: () => Promise<unknown>, done: string) {
    setBusy(v.id);
    onNotice(null);
    try {
      await run();
      onNotice(done);
      await reload();
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function changeTag(v: Vehicle, replacing: boolean) {
    // a desk RFID reader in keyboard mode types the code into the field; its Enter saves
    const epc = await prompt({
      title: `${replacing ? "Ganti" : "Isi"} tag RFID ${v.plate}`,
      message: replacing ? "Tag lama dicabut dan tidak dikenali gate lagi." : undefined,
      input: { label: "Kode tag RFID", placeholder: "Kode tag RFID (EPC), mis. E28011700000020A1B2C3D01" },
      confirmLabel: "Simpan tag",
    });
    if (epc) await act(v, () => edge.setVehicleTag(v.id, epc), `Tag RFID ${v.plate} disimpan`);
  }

  async function remove(v: Vehicle) {
    const ok = await confirm({
      title: `Hapus kendaraan ${v.plate}?`,
      message: "Tag RFID-nya ikut dicabut.",
      confirmLabel: "Hapus",
      danger: true,
    });
    if (ok) await act(v, () => edge.deleteVehicle(v.id), `Kendaraan ${v.plate} dihapus`);
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Kendaraan terdaftar</h2>
        <span className="muted">{vehicles.length} kendaraan</span>
      </div>
      {vehicles.length === 0 && <p className="muted">Belum ada kendaraan.</p>}
      <div className="crews">
        {vehicles.map((v) => {
          const tag = v.tags.find((t) => t.status === "ACTIVE");
          return (
            <div className="vehicle" key={v.id}>
              <span className="plate small">{v.plate}</span>
              <div className="who">
                <strong>{VEHICLE_TYPE[v.type] ?? v.type}</strong>
                <span>{v.company_name}</span>
                <div className="tags">
                  {tag ? (
                    <span className="tag ok">
                      RFID <span className="epc">{tag.epc}</span>
                    </span>
                  ) : (
                    <span className="tag warn">Belum ada tag RFID</span>
                  )}
                  {v.status !== "ACTIVE" && <span className="tag bad">Diblokir</span>}
                </div>
              </div>
              <div className="acts">
                <button disabled={busy !== null} onClick={() => void changeTag(v, tag !== undefined)}>
                  {tag ? "Ganti tag" : "Isi tag"}
                </button>
                <button className="danger" disabled={busy !== null} onClick={() => void remove(v)}>
                  Hapus
                </button>
              </div>
            </div>
          );
        })}
      </div>
      {modal}
    </section>
  );
}
