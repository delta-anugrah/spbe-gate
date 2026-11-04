"use client";

import { useCallback, useEffect, useState } from "react";

import { Shell } from "@/components/shell";
import { edge, type LogEntry, type LogStep } from "@/lib/api";
import { errorText, FLOW_TEXT, HOLD_TEXT, VEHICLE_TYPE } from "@/lib/messages";

const TIME = new Intl.DateTimeFormat("id-ID", { timeZone: "Asia/Jakarta", hour: "2-digit", minute: "2-digit" });
const SECONDS = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
const NUM = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });
const OUTCOME: Record<string, { text: string; tone: string }> = {
  PASSED: { text: "Lewat", tone: "ok" },
  REJECTED: { text: "Ditolak", tone: "bad" },
  ABANDONED: { text: "Mundur", tone: "warn" },
};
const STATE_TEXT: Record<string, string> = {
  IDLE: "Selesai",
  IDENTIFYING: "Identifikasi",
  DOC_CHECK: "Cek dokumen",
  FACE_CHECK: "Cek wajah",
  CHECKLIST: "Checklist",
  OPENING: "Membuka palang",
  PASSING: "Palang terbuka",
  HOLD: "Tahan",
  REJECTED: "Ditolak",
  VISIT_CHECK: "Cek kunjungan",
  EXIT_CHECK: "Cek keluar",
};

const todayWib = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date()); // YYYY-MM-DD

function stepText(e: LogStep): string {
  const p = e.payload;
  if (e.type === "STATE_CHANGE") {
    const to = String(p.to);
    const why = typeof p.reason === "string" ? (HOLD_TEXT[p.reason] ?? p.reason) : null;
    return `${STATE_TEXT[to] ?? to}${why ? `: ${why}` : ""}`;
  }
  if (e.type === "BARRIER") return p.action === "open" ? "Palang dibuka" : "Palang ditutup";
  if (e.type === "OVERRIDE") {
    const hold = String(p.hold);
    return `${p.action === "allow" ? "Diizinkan" : "Ditolak"} gate keeper (${HOLD_TEXT[hold] ?? hold}): ${String(p.reason)}`;
  }
  return e.type;
}

/** Logbook: every pass through the gates on a day, in place of the manual logbook; each with its
    steps as the edge recorded them (gate_events). */
export default function LogbookPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [day, setDay] = useState(""); // none in the static HTML: set once mounted, in WIB
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [steps, setSteps] = useState<LogStep[]>([]);

  const reload = useCallback(async (d: string) => {
    setNotice(null);
    try {
      setEntries(await edge.logbook(d));
    } catch (e) {
      setNotice(errorText(e));
    }
  }, []);

  useEffect(() => setDay(todayWib()), []);
  useEffect(() => {
    if (day) void reload(day);
  }, [day, reload]);

  async function toggle(id: string) {
    if (open === id) return setOpen(null);
    try {
      setSteps(await edge.logbookSteps(id));
      setOpen(id);
    } catch (e) {
      setNotice(errorText(e));
    }
  }

  const passed = entries.filter((e) => e.outcome === "PASSED");
  return (
    <Shell view="logbook" title="Logbook" subtitle="Semua kendaraan yang lewat gate">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <section className="panel">
        <div className="panel-head">
          <h2>
            {entries.length} kejadian · {passed.filter((e) => e.direction === "IN").length} masuk ·{" "}
            {passed.filter((e) => e.direction === "OUT").length} keluar
          </h2>
          <div className="device-row">
            <input type="date" name="day" aria-label="Tanggal" value={day} onChange={(e) => setDay(e.target.value)} />
            <button onClick={() => void reload(day)}>Muat ulang</button>
          </div>
        </div>
        {entries.length === 0 ? (
          <p className="muted">Belum ada kendaraan di tanggal ini.</p>
        ) : (
          <div className="crews">
            {entries.map((e) => {
              const o = e.outcome ? OUTCOME[e.outcome] : { text: "Di gate", tone: "warn" };
              const v = e.visit;
              const t = e.direction === "OUT" ? v?.transaction : null;
              return (
                <div key={e.id} className="log">
                  <b className="log-time">{TIME.format(new Date(e.started_at))}</b>
                  <div className="who">
                    <strong>
                      {e.plate ?? "Kendaraan tidak dikenal"}{" "}
                      <span className="muted">
                        · {e.direction === "IN" ? "masuk" : "keluar"} {e.lane}
                        {e.vehicle_type ? ` · ${VEHICLE_TYPE[e.vehicle_type] ?? e.vehicle_type}` : ""}
                      </span>
                    </strong>
                    {v && (
                      <span className="meta">
                        {FLOW_TEXT[v.flow]} · {v.company} · {v.document ?? "tanpa dokumen"}
                        {v.crew ? ` · ${v.crew}` : ""}
                        {t
                          ? ` · ${t.kind === "GR" ? "Good Received" : "Good Issue"} ${NUM.format(t.qty)} ${t.uom === "KG" ? "kg" : "tabung"}${t.variance ? ` (selisih ${NUM.format(t.variance)})` : ""}`
                          : ""}
                      </span>
                    )}
                    <div className="tags">
                      <span className={`tag ${o.tone}`}>{o.text}</span>
                      {e.flags.map((f) => (
                        <span key={f} className="tag warn">
                          {HOLD_TEXT[f] ?? f}
                        </span>
                      ))}
                    </div>
                    {open === e.id && (
                      <ol className="log-steps">
                        {steps.map((s, k) => (
                          <li key={k}>
                            <span className="muted">{SECONDS.format(new Date(s.ts))}</span> {stepText(s)}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                  <button aria-expanded={open === e.id} onClick={() => void toggle(e.id)}>
                    {open === e.id ? "Tutup" : "Langkah"}
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </Shell>
  );
}
