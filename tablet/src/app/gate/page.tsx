"use client";

import { type FormEvent, useEffect, useState } from "react";

import { FaceView, useFaceCamera } from "@/components/face-camera";
import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { edge, type FaceCamera, type Lane, type LaneInfo, type LaneState, type Vehicle } from "@/lib/api";
import { errorText, FLOW_TEXT, HOLD_TEXT, message, VEHICLE_TYPE } from "@/lib/messages";

const POLL_MS = 1000;
type Step = { state: LaneState; label: string };
const STEPS_IN: Step[] = [
  { state: "IDENTIFYING", label: "Identifikasi" },
  { state: "DOC_CHECK", label: "Dokumen" },
  { state: "FACE_CHECK", label: "Wajah awak" },
  { state: "CHECKLIST", label: "Checklist" },
  { state: "PASSING", label: "Palang" },
];
const STEPS_OUT: Step[] = [
  { state: "IDENTIFYING", label: "Identifikasi" },
  { state: "VISIT_CHECK", label: "Kunjungan" },
  { state: "EXIT_CHECK", label: "Cek keluar" },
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
  VISIT_CHECK: "Mencari catatan kendaraan ini saat masuk",
  EXIT_CHECK: "Isi jumlah yang dibawa keluar",
};
const DIRECTION_TEXT: Record<string, string> = { IN: "masuk", OUT: "keluar" };
const FACE_HOLDS = ["FACE_MISMATCH", "FACE_TIMEOUT", "LIVENESS_FAIL", "NO_ENROLLED_CREW"];
const IDENTITY_HOLDS = ["VEHICLE_UNKNOWN", "RFID_MISSING", "PLATE_RFID_MISMATCH"];
const VISIT_HOLDS = ["NO_OPEN_VISIT", "UNLOADING_INCOMPLETE", "QC_MISSING"]; // recorded later: check again
const EXIT_HOLDS = ["UNLOADING_INCOMPLETE", "QC_MISSING", "QTY_MISMATCH"];
// lane IN: the crew's face on screen from arrival to the checklist (the check itself takes about a
// second; the gate keeper also looks at the crew's APD)
const FACE_SHOWN: LaneState[] = ["IDENTIFYING", "DOC_CHECK", "FACE_CHECK", "CHECKLIST", "HOLD"];
const QTY = new Intl.NumberFormat("id-ID");
const LANE_KEY = "gate-lane"; // the lane last worked on: back on it after a trip to Proses

type Run = (action: () => Promise<Lane>) => Promise<boolean>;

function amount(qty: number, uom: string): string {
  return `${QTY.format(qty)} ${uom === "KG" ? "kg" : "tabung"}`;
}

/** Gate: the vehicle at a lane, from tag and plate to the open barrier. In (SPEC-EDGE §4.1): its
    document, its crew's face, the checklist. Out (§4.2): its visit, what was recorded inside,
    the amount for the Good Received / Good Issue. */
export default function GatePage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [lanes, setLanes] = useState<LaneInfo[]>([]);
  const [laneId, setLaneId] = useState<string | null>(null);
  const [lane, setLane] = useState<Lane | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const { camera } = useFaceCamera(setNotice);

  useEffect(() => {
    Promise.all([edge.lanes(), edge.vehicles()])
      .then(([laneList, vehicleList]) => {
        setLanes(laneList);
        const last = localStorage.getItem(LANE_KEY);
        setLaneId(laneList.find((l) => l.id === last)?.id ?? laneList[0]?.id ?? null);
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

  function choose(id: string) {
    setNotice(null);
    setLane(null); // not the other lane's vehicle while this one loads
    setLaneId(id);
    localStorage.setItem(LANE_KEY, id);
  }

  const info = lanes.find((l) => l.id === laneId);
  return (
    <Shell
      view="gate"
      title={info ? `Gate ${DIRECTION_TEXT[info.direction] ?? ""}` : "Gate"}
      subtitle={laneId ? `Lajur ${laneId}` : "Lajur gate"}
    >
      {lanes.length > 1 && (
        <div className="choices" role="group" aria-label="Lajur">
          {lanes.map((l) => (
            <button key={l.id} aria-pressed={l.id === laneId} onClick={() => choose(l.id)}>
              {l.id} · {DIRECTION_TEXT[l.direction] ?? l.direction}
            </button>
          ))}
        </div>
      )}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {laneId && lane && lane.lane === laneId ? (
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

function stepsOf(lane: Lane): Step[] {
  return lane.direction === "OUT" ? STEPS_OUT : STEPS_IN;
}

function stepOf(lane: Lane): number {
  const at = (s: LaneState) => stepsOf(lane).findIndex((x) => x.state === s);
  if (lane.state === "OPENING") return at("PASSING");
  if (lane.state === "HOLD") {
    const hold = lane.hold ?? "";
    if (hold === "DOC_NOT_FOUND") return at("DOC_CHECK");
    if (hold === "NO_OPEN_VISIT") return at("VISIT_CHECK");
    if (EXIT_HOLDS.includes(hold)) return at("EXIT_CHECK");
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
  const faceShown = lane.direction === "IN" && FACE_SHOWN.includes(lane.state);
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
        {stepsOf(lane).map((s, k) => (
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
            {VISIT_HOLDS.includes(hold) && (
              <button onClick={() => void run(() => edge.laneRecheck(laneId))}>Cek ulang</button>
            )}
            {hold === "QTY_MISMATCH" && (
              <button onClick={() => void run(() => edge.laneRecheck(laneId))}>Hitung ulang</button>
            )}
            {(hold === "UNLOADING_INCOMPLETE" || hold === "QC_MISSING") && (
              <a className="button" href="/proses/">
                Buka Proses
              </a>
            )}
            <button className="danger" onClick={() => void decide("reject")}>
              Tolak
            </button>
          </div>
        </div>
      )}
      {lane.state !== "IDLE" && <Details lane={lane} />}
      {faceShown && (
        <div className="gate-face">
          <FaceView camera={camera}>
            <FaceVerdict lane={lane} />
          </FaceView>
        </div>
      )}
      {lane.state === "CHECKLIST" && <ChecklistForm lane={lane} laneId={laneId} run={run} />}
      {lane.state === "EXIT_CHECK" && <ExitForm key={lane.visit_id} lane={lane} laneId={laneId} run={run} />}
      {modal}
    </section>
  );
}

/** Over the face camera: what the crew must do, then the face check's result. */
function FaceVerdict({ lane }: { lane: Lane }) {
  if (lane.state === "FACE_CHECK") return <span className="glass">Mencocokkan wajah awak…</span>;
  const f = lane.face;
  if (!f) return <span className="glass">Minta awak melihat ke kamera</span>;
  const crew = lane.crew;
  return (
    <div className={`verdict ${crew ? "ok" : "bad"}`} role="status">
      <strong>{crew ? `Cocok: ${crew.name}` : message(f.reason)}</strong>
      {crew && <span>{crew.code}</span>}
      {f.reason !== "NO_CANDIDATES" && (
        <span>
          skor {f.score.toFixed(2)} · live {f.live.toFixed(2)}
        </span>
      )}
    </div>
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
      <dd>{d ? `${d.number.startsWith(d.type) ? "" : `${d.type} `}${d.number} · ${amount(d.qty, d.uom)}` : "–"}</dd>
      {lane.direction === "IN" && (
        <>
          <dt>Awak</dt>
          <dd>
            {lane.crew ? `${lane.crew.name} (${lane.crew.code})` : lane.face ? message(lane.face.reason) : "–"}
          </dd>
        </>
      )}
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

function ExitForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const [qty, setQty] = useState("");
  const receiving = lane.flow === "RECEIVING";
  const d = lane.document;
  const value = qty.trim() === "" ? null : Number(qty);
  const valid = value === null ? receiving : Number.isFinite(value) && value > 0;

  async function submit(e: FormEvent) {
    e.preventDefault();
    await run(() => edge.laneExitQty(laneId, value));
  }

  return (
    <form onSubmit={submit}>
      <label className="field">
        <span className="label">
          {receiving
            ? `LPG diterima (kg)${d ? `: kosongkan bila sesuai SPA, ${amount(d.qty, d.uom)}` : ""}`
            : `Jumlah tabung isi yang dibawa keluar${d ? ` (LO: ${amount(d.qty, d.uom)})` : ""}`}
        </span>
        <input
          type="number"
          name="qty"
          inputMode="decimal"
          min="0"
          step={receiving ? "any" : "1"}
          autoComplete="off"
          required={!receiving}
          value={qty}
          onChange={(e) => setQty(e.target.value)}
        />
      </label>
      <button type="submit" className="primary" disabled={!valid}>
        {receiving ? "Catat Good Received, buka palang" : "Catat Good Issue, buka palang"}
      </button>
    </form>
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
  const [photo, setPhoto] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [photoRead, setPhotoRead] = useState<string | null>(null);

  useEffect(() => {
    if (!photo) return setPreview(null);
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);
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

  async function readPhoto(e: FormEvent) {
    e.preventDefault();
    if (!photo) return;
    setPhotoRead(null);
    await run(async () => {
      const r = await edge.lanePlatePhoto(laneId, photo);
      const known = r.vehicle ? "terdaftar" : "tidak terdaftar";
      setPhotoRead(`Terbaca ${r.plate} (${Math.round(r.plate_read.conf * 100)}%, ${known})`);
      return r;
    });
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
      <form onSubmit={readPhoto}>
        <label className="field">
          <span className="label">Foto truk (ganti kamera ANPR, simulasi)</span>
          <input
            type="file"
            name="photo"
            accept="image/*"
            onChange={(e) => {
              setPhoto(e.target.files?.[0] ?? null);
              setPhotoRead(null);
            }}
          />
        </label>
        {preview && (
          <img className="photo-preview" src={preview} alt="Foto truk yang dipilih" />
        )}
        {photoRead && (
          <p className="tag ok" role="status">
            {photoRead}
          </p>
        )}
        <button type="submit" disabled={!photo || !(idle || identifying)}>
          Baca plat dari foto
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
