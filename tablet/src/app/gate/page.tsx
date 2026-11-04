"use client";

import { type FormEvent, useEffect, useState } from "react";

import { FaceView, useFaceCamera } from "@/components/face-camera";
import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { edge, type FaceCamera, type Lane, type LaneState, type Vehicle } from "@/lib/api";
import { errorText, HOLD_TEXT, message, VEHICLE_TYPE } from "@/lib/messages";

const POLL_MS = 1000;
const STEPS: { state: LaneState; label: string }[] = [
  { state: "IDENTIFYING", label: "Identifikasi" },
  { state: "DOC_CHECK", label: "Dokumen" },
  { state: "FACE_CHECK", label: "Wajah awak" },
  { state: "CHECKLIST", label: "Checklist" },
  { state: "PASSING", label: "Palang" },
];
const STATE_TEXT: Record<LaneState, string> = {
  IDLE: "Menunggu kendaraan",
  IDENTIFYING: "Mengenali kendaraan dari tag RFID dan plat",
  DOC_CHECK: "Mencari SPA/LO kendaraan",
  FACE_CHECK: "Cek wajah: minta awak melihat ke kamera",
  CHECKLIST: "Checklist gate keeper",
  OPENING: "Membuka palang",
  PASSING: "Palang terbuka, kendaraan silakan lewat",
  HOLD: "Perlu keputusan gate keeper",
  REJECTED: "Ditolak, palang tetap tertutup",
};
const FLOW_TEXT: Record<string, string> = { RECEIVING: "Penerimaan (skid tank)", DISPATCH: "Penyaluran (truk agen)" };
const FACE_HOLDS = ["FACE_MISMATCH", "FACE_TIMEOUT", "LIVENESS_FAIL", "NO_ENROLLED_CREW"];
const IDENTITY_HOLDS = ["VEHICLE_UNKNOWN", "RFID_MISSING", "PLATE_RFID_MISMATCH"];
const QTY = new Intl.NumberFormat("id-ID");

type Run = (action: () => Promise<Lane>) => Promise<boolean>;

function amount(qty: number, uom: string): string {
  return `${QTY.format(qty)} ${uom === "KG" ? "kg" : "tabung"}`;
}

/** Gate masuk: the vehicle at the lane, from tag and plate to the open barrier (SPEC-EDGE §4.1). */
export default function GatePage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [laneId, setLaneId] = useState<string | null>(null);
  const [lane, setLane] = useState<Lane | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const { camera } = useFaceCamera(setNotice);

  useEffect(() => {
    Promise.all([edge.lanes(), edge.vehicles()])
      .then(([lanes, vehicleList]) => {
        setLaneId(lanes[0]?.id ?? null);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  // the lane, every second: its timeouts come due on the edge as it is polled
  useEffect(() => {
    if (!laneId) return;
    let active = true;
    const poll = () =>
      edge
        .lane(laneId)
        .then((l) => active && setLane(l))
        .catch(() => {}); // a down edge shows on the Database pill; the next poll tries again
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [laneId]);

  const run: Run = async (action) => {
    setNotice(null);
    try {
      setLane(await action());
      return true;
    } catch (e) {
      setNotice(errorText(e));
      return false;
    }
  };

  return (
    <Shell view="gate" title="Gate masuk" subtitle={laneId ? `Lajur ${laneId}` : "Lajur gate"}>
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {laneId && lane ? (
        <div className="columns">
          <LanePanel lane={lane} laneId={laneId} camera={camera} run={run} />
          <DevicePanel lane={lane} laneId={laneId} vehicles={vehicles} run={run} />
        </div>
      ) : (
        <p className="muted">Memuat lajur…</p>
      )}
    </Shell>
  );
}

function stepOf(lane: Lane): number {
  const at = (s: LaneState) => STEPS.findIndex((x) => x.state === s);
  if (lane.state === "OPENING") return at("PASSING");
  if (lane.state === "HOLD") {
    const hold = lane.hold ?? "";
    if (hold === "DOC_NOT_FOUND") return at("DOC_CHECK");
    if (FACE_HOLDS.includes(hold)) return at("FACE_CHECK");
    if (hold === "CHECKLIST_TIMEOUT") return at("CHECKLIST");
    return at("IDENTIFYING");
  }
  return at(lane.state); // IDLE, REJECTED: -1, no step lit
}

function LanePanel({
  lane,
  laneId,
  camera,
  run,
}: {
  lane: Lane;
  laneId: string;
  camera: FaceCamera | null;
  run: Run;
}) {
  const { prompt, modal } = useModal();
  const hold = lane.state === "HOLD" ? lane.hold : null;
  const faceStage = lane.state === "FACE_CHECK" || (hold !== null && FACE_HOLDS.includes(hold));
  const step = stepOf(lane);

  async function decide(action: "allow" | "reject") {
    const reason = await prompt({
      title: action === "allow" ? "Izinkan kendaraan lewat?" : "Tolak kendaraan?",
      message: `${HOLD_TEXT[hold ?? ""] ?? hold}. Alasannya dicatat di logbook.`,
      input: { label: "Alasan", placeholder: "Alasan, minimal 10 huruf", minLength: 10 },
      confirmLabel: action === "allow" ? "Izinkan" : "Tolak",
      danger: action === "reject",
    });
    if (reason) await run(() => edge.laneOverride(laneId, action, reason));
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Kendaraan di gate</h2>
        <span className={`tag ${lane.barrier === "open" ? "ok" : "warn"}`}>
          Palang {lane.barrier === "open" ? "terbuka" : "tertutup"}
        </span>
      </div>
      <ol className="steps" aria-label="Tahap">
        {STEPS.map((s, k) => (
          <li key={s.state} className={k < step ? "done" : k === step ? (hold ? "stop" : "now") : undefined}>
            {s.label}
          </li>
        ))}
      </ol>
      <p className={`lane-state${lane.state === "HOLD" || lane.state === "REJECTED" ? " bad" : ""}`} role="status">
        {STATE_TEXT[lane.state]}
      </p>
      {hold && (
        <div className="hold">
          <strong>{HOLD_TEXT[hold] ?? hold}</strong>
          <div className="acts">
            {lane.can_allow && (
              <button className="primary" onClick={() => void decide("allow")}>
                Izinkan
              </button>
            )}
            {FACE_HOLDS.includes(hold) && (
              <button onClick={() => void run(() => edge.laneRetryFace(laneId))}>Ulangi cek wajah</button>
            )}
            <button className="danger" onClick={() => void decide("reject")}>
              Tolak
            </button>
          </div>
        </div>
      )}
      {lane.state !== "IDLE" && <Details lane={lane} />}
      {faceStage && <FaceView camera={camera} />}
      {lane.state === "CHECKLIST" && <ChecklistForm lane={lane} laneId={laneId} run={run} />}
      {modal}
    </section>
  );
}

function Details({ lane }: { lane: Lane }) {
  const v = lane.vehicle;
  const d = lane.document;
  return (
    <dl className="kv">
      <dt>Kendaraan</dt>
      <dd>
        {v ? (
          <>
            <span className="plate small">{v.plate}</span> {VEHICLE_TYPE[v.type] ?? v.type}
          </>
        ) : (
          "Belum dikenali"
        )}
      </dd>
      <dt>Alur</dt>
      <dd>{lane.flow ? FLOW_TEXT[lane.flow] : "–"}</dd>
      <dt>Tag RFID</dt>
      <dd className="epc">{lane.rfid_epc ?? "–"}</dd>
      <dt>Plat terbaca</dt>
      <dd>{lane.plate ?? "–"}</dd>
      <dt>Dokumen</dt>
      <dd>{d ? `${d.type} ${d.number} · ${amount(d.qty, d.uom)}` : "–"}</dd>
      <dt>Awak</dt>
      <dd>{lane.crew ? `${lane.crew.name} (${lane.crew.code})` : lane.face ? message(lane.face.reason) : "–"}</dd>
      {lane.flags.length > 0 && (
        <>
          <dt>Catatan</dt>
          <dd className="tags">
            {lane.flags.map((f) => (
              <span key={f} className="tag warn">
                {HOLD_TEXT[f] ?? f}
              </span>
            ))}
          </dd>
        </>
      )}
    </dl>
  );
}

function ChecklistForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const { confirm, modal } = useModal();
  const [apd, setApd] = useState(false);
  const [second, setSecond] = useState(false);
  const [notes, setNotes] = useState("");
  const receiving = lane.flow === "RECEIVING";
  const lo = lane.document ? ` (${amount(lane.document.qty, lane.document.uom)})` : "";
  const secondLabel = receiving ? "Segel masih utuh, belum terbuka" : `Jumlah tabung yang dibawa sesuai LO${lo}`;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = apd && second;
    if (
      !ok &&
      !(await confirm({
        title: "Ada yang belum sesuai",
        message: "Kendaraan akan ditolak dan palang tetap tertutup.",
        confirmLabel: "Tolak kendaraan",
        danger: true,
      }))
    )
      return;
    await run(() =>
      edge.laneChecklist(laneId, {
        apd_ok: apd,
        ...(receiving ? { seal_ok: second } : { qty_ok: second }),
        ...(notes.trim() ? { notes } : {}),
      }),
    );
  }

  return (
    <>
      <form onSubmit={submit}>
        <label className="check">
          <input type="checkbox" name="apd_ok" checked={apd} onChange={(e) => setApd(e.target.checked)} />
          <span>Awak memakai APD dengan benar</span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            name={receiving ? "seal_ok" : "qty_ok"}
            checked={second}
            onChange={(e) => setSecond(e.target.checked)}
          />
          <span>{secondLabel}</span>
        </label>
        <input
          type="text"
          name="notes"
          autoComplete="off"
          placeholder="Catatan (boleh kosong)"
          aria-label="Catatan"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        <button type="submit" className="primary">
          {apd && second ? "Buka palang" : "Simpan checklist"}
        </button>
      </form>
      {modal}
    </>
  );
}

function DevicePanel({
  lane,
  laneId,
  vehicles,
  run,
}: {
  lane: Lane;
  laneId: string;
  vehicles: Vehicle[];
  run: Run;
}) {
  const [epc, setEpc] = useState("");
  const [plate, setPlate] = useState("");
  const idle = lane.state === "IDLE";
  const identifying =
    lane.state === "IDENTIFYING" || (lane.state === "HOLD" && IDENTITY_HOLDS.includes(lane.hold ?? ""));
  const tagged = vehicles.flatMap((v) => {
    const tag = v.tags.find((t) => t.status === "ACTIVE");
    return v.status === "ACTIVE" && tag ? [{ plate: v.plate, epc: tag.epc }] : [];
  });

  async function readTag(e: FormEvent) {
    e.preventDefault();
    if (await run(() => edge.laneRfid(laneId, epc))) setEpc("");
  }

  async function typePlate(e: FormEvent) {
    e.preventDefault();
    if (await run(() => edge.lanePlate(laneId, plate))) setPlate("");
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Perangkat (simulasi)</h2>
        <span className="muted">Sampai alat di gate terpasang</span>
      </div>
      <p className="hint">
        Loop detector, reader RFID gate dan palang belum terhubung: pakai tombol di sini. Reader RFID meja (mode
        keyboard) bisa langsung mengetik ke kolom tag.
      </p>
      <div className="device-row">
        <button className="primary" disabled={!idle} onClick={() => void run(() => edge.laneArrive(laneId))}>
          Kendaraan datang
        </button>
        <button disabled={idle} onClick={() => void run(() => edge.laneLeave(laneId))}>
          Kendaraan lewat / mundur
        </button>
      </div>
      <form onSubmit={readTag}>
        <select
          name="simulate"
          autoComplete="off"
          aria-label="Pilih tag kendaraan untuk simulasi"
          value=""
          onChange={(e) => setEpc(e.target.value)}
        >
          <option value="">Pilih kendaraan untuk simulasi tag…</option>
          {tagged.map((t) => (
            <option key={t.epc} value={t.epc}>
              {t.plate} · {t.epc}
            </option>
          ))}
        </select>
        <input
          type="text"
          name="epc"
          autoComplete="off"
          placeholder="Kode tag RFID (EPC)"
          aria-label="Kode tag RFID"
          value={epc}
          onChange={(e) => setEpc(e.target.value)}
        />
        <button type="submit" disabled={!epc.trim() || !(idle || identifying)}>
          Baca tag
        </button>
      </form>
      <form onSubmit={typePlate}>
        <input
          type="text"
          name="plate"
          autoComplete="off"
          placeholder="Plat, jika kamera tidak membacanya"
          aria-label="Plat manual"
          value={plate}
          onChange={(e) => setPlate(e.target.value)}
        />
        <button type="submit" disabled={!plate.trim() || !identifying}>
          Pakai plat
        </button>
      </form>
    </section>
  );
}
