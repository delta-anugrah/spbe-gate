"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { SignaturePad } from "@/components/signature-pad";
import { edge, type QcSample, type Visit } from "@/lib/api";
import { errorText, FLOW_TEXT, VEHICLE_TYPE } from "@/lib/messages";

const TIME = new Intl.DateTimeFormat("id-ID", { timeZone: "Asia/Jakarta", hour: "2-digit", minute: "2-digit" });
const NUM = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });
const PHASE_TEXT = { START: "Awal bongkar", END: "Akhir bongkar" } as const;

function progress(v: Visit): { text: string; done: boolean } {
  if (v.flow === "RECEIVING") {
    const n = v.unloading.length;
    return { text: n === 0 ? "Bongkar belum dicatat" : n === 1 ? "Bongkar: awal tercatat" : "Bongkar lengkap", done: n >= 2 };
  }
  return v.qc ? { text: "QC sampling tercatat", done: true } : { text: "QC sampling belum dicatat", done: false };
}

/** Proses: what happens to a vehicle inside, before lane OUT lets it go (SPEC-EDGE §4.2): the
    skid tank's unloading readings, the agent truck's QC sampling with the agent's signature. */
export default function ProcessPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);

  const reload = useCallback(async () => setVisits(await edge.visits()), []);

  useEffect(() => {
    reload().catch((e: unknown) => setNotice(errorText(e)));
  }, [reload]);

  const visit = visits.find((v) => v.id === chosen) ?? null;

  async function saved(v: Visit, what: string) {
    setNotice(`${what} ${v.plate} tersimpan`);
    await reload();
  }

  return (
    <Shell view="process" title="Proses" subtitle="Bongkar skid tank dan QC sampling truk agen">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <div className="columns">
        <section className="panel">
          <div className="panel-head">
            <h2>Kendaraan di dalam</h2>
            <button onClick={() => void reload().catch((e: unknown) => setNotice(errorText(e)))}>Muat ulang</button>
          </div>
          {visits.length === 0 ? (
            <p className="muted">Tidak ada kendaraan di dalam SPBE.</p>
          ) : (
            <div className="crews">
              {visits.map((v) => {
                const p = progress(v);
                return (
                  <div key={v.id} className="vehicle">
                    <span className="plate small">{v.plate}</span>
                    <div className="who">
                      <strong>{FLOW_TEXT[v.flow]}</strong>
                      <span className="meta">
                        {v.company} · {v.document ?? "tanpa dokumen"} · masuk {TIME.format(new Date(v.gate_in_at))}
                      </span>
                      <div className="tags">
                        <span className={`tag ${p.done ? "ok" : "warn"}`}>{p.text}</span>
                      </div>
                    </div>
                    <div className="acts">
                      <button
                        className={v.id === chosen ? "primary" : undefined}
                        aria-pressed={v.id === chosen}
                        onClick={() => setChosen(v.id)}
                      >
                        {p.done ? "Lihat" : v.flow === "RECEIVING" ? "Isi bongkar" : "Isi QC"}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
        <section className="panel">
          {visit ? (
            <>
              <div className="panel-head">
                <h2>
                  {VEHICLE_TYPE[visit.vehicle_type] ?? visit.vehicle_type} {visit.plate}
                </h2>
                <span className="muted">{visit.document}</span>
              </div>
              {visit.flow === "RECEIVING" ? (
                <Unloading key={visit.id + visit.unloading.length} visit={visit} onSaved={saved} onNotice={setNotice} />
              ) : (
                <Qc key={visit.id} visit={visit} onSaved={saved} onNotice={setNotice} />
              )}
            </>
          ) : (
            <p className="muted">Pilih kendaraan di sebelah kiri.</p>
          )}
        </section>
      </div>
    </Shell>
  );
}

type Saved = (v: Visit, what: string) => Promise<void>;

function Unloading({ visit, onSaved, onNotice }: { visit: Visit; onSaved: Saved; onNotice: (t: string) => void }) {
  const { confirm, modal } = useModal();
  const [level, setLevel] = useState("");
  const [pressure, setPressure] = useState("");
  const [temp, setTemp] = useState("");
  const phase = visit.unloading.length === 0 ? "START" : visit.unloading.length === 1 ? "END" : null;
  const values = [level, pressure, temp].map((x) => Number(x));
  const ready =
    [level, pressure, temp].every((x) => x.trim() !== "") &&
    values.every(Number.isFinite) &&
    values[0] >= 0 &&
    values[0] <= 100;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!phase) return;
    const [level_pct, pressure_kgcm2, temp_c] = values;
    const ok = await confirm({
      title: `Simpan parameter ${PHASE_TEXT[phase].toLowerCase()}?`,
      message: `Level ${NUM.format(level_pct)} %, tekanan ${NUM.format(pressure_kgcm2)} kg/cm², suhu ${NUM.format(temp_c)} °C. Tidak bisa diubah sesudah disimpan.`,
      confirmLabel: "Simpan",
    });
    if (!ok) return;
    try {
      await onSaved(await edge.recordUnloading(visit.id, { phase, level_pct, pressure_kgcm2, temp_c }), PHASE_TEXT[phase]);
    } catch (err) {
      onNotice(errorText(err));
    }
  }

  return (
    <>
      {visit.unloading.length > 0 && (
        <dl className="kv">
          {visit.unloading.map((r) => (
            <div key={r.phase} style={{ display: "contents" }}>
              <dt>{PHASE_TEXT[r.phase]}</dt>
              <dd>
                {NUM.format(r.level_pct)} % · {NUM.format(r.pressure_kgcm2)} kg/cm² · {NUM.format(r.temp_c)} °C ·{" "}
                <span className="muted">{TIME.format(new Date(r.ts))}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
      {phase ? (
        <form onSubmit={submit}>
          <strong>{PHASE_TEXT[phase]}</strong>
          <label className="field">
            <span className="label">Level tangki (%)</span>
            <input type="number" name="level_pct" inputMode="decimal" min="0" max="100" step="any" autoComplete="off" required value={level} onChange={(e) => setLevel(e.target.value)} />
          </label>
          <div className="row">
            <label className="field">
              <span className="label">Tekanan (kg/cm²)</span>
              <input type="number" name="pressure_kgcm2" inputMode="decimal" min="0" step="any" autoComplete="off" required value={pressure} onChange={(e) => setPressure(e.target.value)} />
            </label>
            <label className="field">
              <span className="label">Suhu (°C)</span>
              <input type="number" name="temp_c" inputMode="decimal" step="any" autoComplete="off" required value={temp} onChange={(e) => setTemp(e.target.value)} />
            </label>
          </div>
          <button type="submit" className="primary" disabled={!ready}>
            Simpan {PHASE_TEXT[phase].toLowerCase()}
          </button>
        </form>
      ) : (
        <p className="tag ok">Bongkar lengkap: skid tank bisa keluar lewat gate keluar.</p>
      )}
      {modal}
    </>
  );
}

type Row = { weight: string; leak_ok: boolean };

function Qc({ visit, onSaved, onNotice }: { visit: Visit; onSaved: Saved; onNotice: (t: string) => void }) {
  const { confirm, modal } = useModal();
  const [rows, setRows] = useState<Row[]>([{ weight: "", leak_ok: true }]);
  const [agent, setAgent] = useState("");
  const [signature, setSignature] = useState<string | null>(null);

  if (visit.qc) {
    const qc = visit.qc;
    return (
      <dl className="kv">
        <dt>Sampel</dt>
        <dd className="tags">
          {qc.samples.map((x, k) => (
            <span key={k} className={`tag ${x.leak_ok ? "ok" : "bad"}`}>
              {NUM.format(x.weight_kg)} kg {x.leak_ok ? "tidak bocor" : "bocor"}
            </span>
          ))}
        </dd>
        <dt>Wakil agen</dt>
        <dd>{qc.agent_rep_name}</dd>
        <dt>Dicatat</dt>
        <dd>{TIME.format(new Date(qc.at))} WIB</dd>
      </dl>
    );
  }

  const samples: QcSample[] = rows.map((r) => ({ weight_kg: Number(r.weight), leak_ok: r.leak_ok }));
  const ready =
    samples.every((x) => Number.isFinite(x.weight_kg) && x.weight_kg > 0 && x.weight_kg <= 100) &&
    rows.every((r) => r.weight.trim() !== "") &&
    agent.trim().length >= 2 &&
    signature !== null;
  const set = (k: number, row: Partial<Row>) => setRows(rows.map((r, i) => (i === k ? { ...r, ...row } : r)));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!signature) return;
    const leaks = samples.filter((x) => !x.leak_ok).length;
    const ok = await confirm({
      title: "Simpan QC sampling?",
      message: `${samples.length} sampel${leaks ? `, ${leaks} bocor` : ""}, ditandatangani ${agent.trim()}. Tidak bisa diubah sesudah disimpan.`,
      confirmLabel: "Simpan",
    });
    if (!ok) return;
    try {
      await onSaved(await edge.recordQc(visit.id, { samples, agent_rep_name: agent.trim(), signature_png: signature }), "QC sampling");
    } catch (err) {
      onNotice(errorText(err));
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <strong>Sampel tabung isi</strong>
        {rows.map((r, k) => (
          <div key={k} className="sample">
            <input
              type="number"
              name={`weight_${k}`}
              inputMode="decimal"
              min="0"
              max="100"
              step="any"
              autoComplete="off"
              placeholder="Berat (kg)"
              aria-label={`Berat sampel ${k + 1} (kg)`}
              value={r.weight}
              onChange={(e) => set(k, { weight: e.target.value })}
            />
            <label className="check">
              <input type="checkbox" name={`leak_ok_${k}`} checked={r.leak_ok} onChange={(e) => set(k, { leak_ok: e.target.checked })} />
              <span>Tidak bocor</span>
            </label>
            <button type="button" disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, i) => i !== k))}>
              Hapus
            </button>
          </div>
        ))}
        <button type="button" onClick={() => setRows([...rows, { weight: "", leak_ok: true }])}>
          Tambah sampel
        </button>
        <label className="field">
          <span className="label">Nama wakil agen</span>
          <input type="text" name="agent_rep_name" autoComplete="name" required minLength={2} value={agent} onChange={(e) => setAgent(e.target.value)} />
        </label>
        <span className="label">Tanda tangan wakil agen</span>
        <SignaturePad label="Tanda tangan wakil agen" onChange={setSignature} />
        <button type="submit" className="primary" disabled={!ready}>
          Simpan QC sampling
        </button>
      </form>
      {modal}
    </>
  );
}
