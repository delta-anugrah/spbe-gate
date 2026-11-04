"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { type Company, type Document, type DocumentType, edge, type Vehicle } from "@/lib/api";
import { errorText, PRODUCT } from "@/lib/messages";

const TYPES: { id: DocumentType; label: string }[] = [
  { id: "SPA", label: "SPA (skid tank)" },
  { id: "LO", label: "LO (agen)" },
  { id: "DO", label: "DO" },
  { id: "SPP", label: "SPP" },
  { id: "BPPK", label: "BPPK" },
];
const CYLINDERS = ["LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"];
const DAY = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  day: "numeric",
  month: "short",
  year: "numeric",
});
const QTY = new Intl.NumberFormat("id-ID");

const todayWib = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date()); // YYYY-MM-DD

function products(type: DocumentType): string[] {
  if (type === "SPA") return ["LPG_BULK"]; // a skid tank brings bulk LPG, in kg
  if (type === "LO") return CYLINDERS; // an LO counts filled cylinders
  return ["LPG_BULK", ...CYLINDERS];
}

/** Dokumen: the SPA (skid tank, penerimaan) and LO (agen, penyaluran) the gate checks a vehicle
    against, plus DO/SPP/BPPK. */
export default function DocumentsPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);

  const reload = useCallback(async () => setDocuments(await edge.documents()), []);

  useEffect(() => {
    Promise.all([edge.documents(), edge.companies(), edge.vehicles()])
      .then(([docs, companyList, vehicleList]) => {
        setDocuments(docs);
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  async function saved(d: Document) {
    setNotice(`${d.type} ${d.number} tersimpan`);
    await reload();
  }

  return (
    <Shell view="documents" title="Dokumen" subtitle="SPA, LO, dan dokumen lain yang dicek di gate">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <div className="columns">
        <AddDocument
          companies={companies}
          vehicles={vehicles}
          onSaved={saved}
          onError={(e) => setNotice(errorText(e))}
        />
        <DocumentList documents={documents} reload={reload} onNotice={setNotice} />
      </div>
    </Shell>
  );
}

function AddDocument({
  companies,
  vehicles,
  onSaved,
  onError,
}: {
  companies: Company[];
  vehicles: Vehicle[];
  onSaved: (d: Document) => Promise<void>;
  onError: (e: unknown) => void;
}) {
  const [type, setType] = useState<DocumentType>("SPA");
  const [number, setNumber] = useState("");
  const [companyCode, setCompanyCode] = useState("");
  const [plate, setPlate] = useState("");
  const [product, setProduct] = useState("LPG_BULK");
  const [qty, setQty] = useState("");
  const [from, setFrom] = useState(""); // none in the static HTML: set once mounted, in WIB
  const [to, setTo] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const today = todayWib();
    setFrom(today);
    setTo(today);
  }, []);

  const spa = type === "SPA";
  const fittingCompanies = type === "LO" ? companies.filter((c) => c.kind === "AGENT") : companies;
  const company = fittingCompanies.some((c) => c.code === companyCode)
    ? companyCode
    : (fittingCompanies[0]?.code ?? "");
  const active = vehicles.filter((v) => v.status === "ACTIVE");
  const fittingVehicles = spa
    ? active.filter((v) => v.type === "SKID_TANK")
    : active.filter((v) => v.company_code === company);
  const vehicle = fittingVehicles.find((v) => v.plate === plate) ?? (spa ? fittingVehicles[0] : undefined);
  const productList = products(type);
  const chosenProduct = productList.includes(product) ? product : productList[0];
  const unit = chosenProduct === "LPG_BULK" ? "kg" : "tabung";
  const ready = number.trim() !== "" && Number(qty) > 0 && (spa ? !!vehicle : !!company) && from !== "" && to >= from;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const d = await edge.createDocument({
        type,
        number,
        ...(spa ? {} : { company_code: company }),
        ...(vehicle ? { vehicle_plate: vehicle.plate } : {}),
        qty: Number(qty),
        product: chosenProduct,
        valid_from: `${from}T00:00:00+07:00`, // whole days, WIB
        valid_to: `${to}T23:59:59+07:00`,
      });
      setNumber("");
      setQty("");
      await onSaved(d);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Tambah dokumen</h2>
      </div>
      <p className="hint">
        SPA milik satu skid tank (penerimaan). LO milik agen dan berlaku untuk semua truknya (penyaluran). Tanggal
        dalam WIB.
      </p>
      <form onSubmit={submit}>
        <fieldset disabled={saving}>
          <div className="row">
            <select
              name="type"
              autoComplete="off"
              aria-label="Jenis dokumen"
              value={type}
              onChange={(e) => setType(e.target.value as DocumentType)}
            >
              {TYPES.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
            <input
              type="text"
              name="number"
              autoComplete="off"
              placeholder="Nomor dokumen"
              aria-label="Nomor dokumen"
              value={number}
              onChange={(e) => setNumber(e.target.value)}
              required
            />
          </div>
          {spa ? (
            <select
              name="vehicle" autoComplete="off"
              aria-label="Skid tank"
              value={vehicle?.plate ?? ""}
              onChange={(e) => setPlate(e.target.value)}
            >
              {fittingVehicles.length === 0 && <option value="">Belum ada skid tank terdaftar</option>}
              {fittingVehicles.map((v) => (
                <option key={v.id} value={v.plate}>
                  {v.plate} · {v.company_name}
                </option>
              ))}
            </select>
          ) : (
            <div className="row">
              <select
                name="company"
                autoComplete="off"
                aria-label="Perusahaan"
                value={company}
                onChange={(e) => setCompanyCode(e.target.value)}
              >
                {fittingCompanies.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
              <select
                name="vehicle" autoComplete="off"
                aria-label="Kendaraan"
                value={vehicle?.plate ?? ""}
                onChange={(e) => setPlate(e.target.value)}
              >
                <option value="">Semua kendaraan perusahaan ini</option>
                {fittingVehicles.map((v) => (
                  <option key={v.id} value={v.plate}>
                    {v.plate}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="row">
            <select
              name="product"
              autoComplete="off"
              aria-label="Produk"
              value={chosenProduct}
              disabled={productList.length === 1}
              onChange={(e) => setProduct(e.target.value)}
            >
              {productList.map((p) => (
                <option key={p} value={p}>
                  {PRODUCT[p]}
                </option>
              ))}
            </select>
            <input
              type="number"
              name="qty"
              autoComplete="off"
              min="1"
              step="1"
              inputMode="numeric"
              placeholder={`Jumlah (${unit})`}
              aria-label={`Jumlah dalam ${unit}`}
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              required
            />
          </div>
          <div className="row">
            <label className="field">
              <span className="label">Berlaku dari</span>
              <input type="date" name="valid_from" autoComplete="off" value={from} onChange={(e) => setFrom(e.target.value)} required />
            </label>
            <label className="field">
              <span className="label">Berlaku sampai</span>
              <input
                type="date"
                name="valid_to"
                autoComplete="off"
                value={to}
                min={from}
                onChange={(e) => setTo(e.target.value)}
                required
              />
            </label>
          </div>
          <button type="submit" className="primary" disabled={!ready}>
            {saving ? "Menyimpan…" : "Simpan dokumen"}
          </button>
        </fieldset>
      </form>
    </section>
  );
}

function state(d: Document, now: number): { label: string; tone: "ok" | "warn" | "bad" } {
  if (d.status === "CANCELLED") return { label: "Dibatalkan", tone: "bad" };
  if (d.status === "CONSUMED") return { label: "Selesai", tone: "ok" };
  if (d.status === "IN_USE") return { label: "Sedang dipakai", tone: "warn" };
  if (now < Date.parse(d.valid_from)) return { label: "Belum berlaku", tone: "warn" };
  if (now > Date.parse(d.valid_to)) return { label: "Kedaluwarsa", tone: "bad" };
  return { label: "Aktif, bisa dipakai di gate", tone: "ok" };
}

function DocumentList({
  documents,
  reload,
  onNotice,
}: {
  documents: Document[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const { confirm, modal } = useModal();
  const now = Date.now();

  async function cancel(d: Document) {
    const ok = await confirm({
      title: `Batalkan ${d.type} ${d.number}?`,
      message: "Dokumen ini tidak bisa dipakai di gate lagi.",
      confirmLabel: "Batalkan dokumen",
      danger: true,
    });
    if (!ok) return;
    setBusy(d.id);
    onNotice(null);
    try {
      await edge.cancelDocument(d.id);
      onNotice(`${d.type} ${d.number} dibatalkan`);
      await reload();
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Daftar dokumen</h2>
        <span className="muted">{documents.length} dokumen</span>
      </div>
      {documents.length === 0 && <p className="muted">Belum ada dokumen.</p>}
      <div className="crews">
        {documents.map((d) => {
          const s = state(d, now);
          return (
            <div className="crew" key={d.id}>
              <span className="avatar">{d.type}</span>
              <div className="who">
                <strong>{d.number}</strong>
                <div className="meta">
                  {d.company_name} · {d.vehicle_plate ?? "semua truk"}
                </div>
                <div className="meta">
                  {QTY.format(d.qty)} {d.uom === "KG" ? "kg" : "tabung"} {PRODUCT[d.product] ?? d.product} ·{" "}
                  {DAY.format(new Date(d.valid_from))} – {DAY.format(new Date(d.valid_to))}
                </div>
                <div className="tags">
                  <span className={`tag ${s.tone}`}>{s.label}</span>
                </div>
              </div>
              {d.status === "OPEN" && (
                <div className="acts">
                  <button className="danger" disabled={busy !== null} onClick={() => void cancel(d)}>
                    Batalkan
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {modal}
    </section>
  );
}
