"use client";

import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from "react";

import {
  type AnprSource,
  ApiError,
  type Company,
  type Crew,
  edge,
  facePreviewUrl,
  type Health,
  platePreviewUrl,
  type PlateRead,
  type Role,
  type VerifyResult,
} from "@/lib/api";
import { message } from "@/lib/messages";

const VEHICLE_TYPE: Record<string, string> = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };

function errorText(e: unknown): string {
  return e instanceof ApiError ? message(e.reason) : "Edge tidak bisa dihubungi";
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");
}

function useClock(): string {
  const [now, setNow] = useState("");
  useEffect(() => {
    const fmt = new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta",
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
    const tick = () => setNow(`${fmt.format(new Date())} WIB`);
    tick();
    const id = setInterval(tick, 15_000);
    return () => clearInterval(id);
  }, []);
  return now;
}

export default function GatePage() {
  const clock = useClock();
  const [health, setHealth] = useState<Health | null>(null);
  const [lane, setLane] = useState<string | null>(null);
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [faceResult, setFaceResult] = useState<VerifyResult | null>(null);

  const reloadCrews = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.faceCameras(), edge.companies(), edge.crews()])
      .then(([cameras, companyList, crewList]) => {
        setLane(cameras[0]?.lane ?? null);
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
    const poll = () =>
      edge
        .health()
        .then(setHealth)
        .catch(() => setHealth(null));
    poll();
    const id = setInterval(poll, 10_000);
    return () => clearInterval(id);
  }, []);

  const camerasOk = health !== null && Object.values(health.cameras).every(Boolean);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">SG</span>SPBE Gate
        </div>
        <span className="chip">SPBE-DEMO</span>
        <span className="spacer" />
        <span className="chip">
          <i className={`dot ${health?.db ? "ok" : ""}`} />
          Database
        </span>
        <span className="chip">
          <i className={`dot ${camerasOk ? "ok" : ""}`} />
          Kamera
        </span>
        <span className="chip">{clock}</span>
      </header>

      <section className="hero">
        <div>
          <h1>Pos gate</h1>
          <p>Verifikasi wajah crew dan baca nomor plat kendaraan.</p>
        </div>
        <div className="stats">
          <div className="stat">
            <strong>{crews.length}</strong>
            <span>Crew</span>
          </div>
          <div className="stat">
            <strong>{crews.filter((c) => c.templates > 0).length}</strong>
            <span>Wajah terdaftar</span>
          </div>
          <div className="stat">
            <strong>{crews.filter((c) => c.consent).length}</strong>
            <span>Izin biometrik</span>
          </div>
        </div>
      </section>

      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}

      <main className="split">
        <div className="column">
          <FacePanel lane={lane} result={faceResult} setResult={setFaceResult} onNotice={setNotice} />
          <CrewPanel
            crews={crews}
            companies={companies}
            lane={lane}
            reload={reloadCrews}
            onNotice={setNotice}
            clearFaceResult={() => setFaceResult(null)}
          />
        </div>
        <div className="column">
          <PlatePanel onNotice={setNotice} />
        </div>
      </main>
    </div>
  );
}

function Viewer({
  src,
  label,
  empty,
  children,
}: {
  src: string | null;
  label: string | null;
  empty: string;
  children?: ReactNode;
}) {
  return (
    <div className="viewer">
      {src ? (
        // plain <img>: a live MJPEG stream, nothing for next/image to optimize
        <img src={src} alt={label ?? "Kamera"} />
      ) : (
        <div className="empty">{empty}</div>
      )}
      <div className="overlay-top">
        {src && <span className="glass live">LIVE</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}

function FacePanel({
  lane,
  result,
  setResult,
  onNotice,
}: {
  lane: string | null;
  result: VerifyResult | null;
  setResult: (r: VerifyResult | null) => void;
  onNotice: (text: string | null) => void;
}) {
  const [testing, setTesting] = useState(false);
  const crew = result?.reason === "MATCH" ? result.crew : null;

  async function test() {
    if (!lane) return;
    setTesting(true);
    setResult(null);
    onNotice(null);
    try {
      setResult(await edge.verify(lane));
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setTesting(false);
    }
  }

  return (
    <section className="card">
      <div className="card-head">
        <h2>Face ID</h2>
        <span className="muted">Verifikasi wajah crew</span>
      </div>
      <Viewer src={lane ? facePreviewUrl(lane) : null} label={lane ? `Lane ${lane}` : null} empty="Kamera wajah tidak ditemukan">
        {result && (
          <span className={`glass ${crew ? "ok" : "bad"}`}>
            {crew ? `Cocok: ${crew.name} (${crew.code})` : message(result.reason)}
          </span>
        )}
        {result && (
          <span className="glass">
            skor {result.score.toFixed(2)} · live {result.live_score.toFixed(2)} · {result.frames_used} frame
          </span>
        )}
      </Viewer>
      <p className="hint">Kotak hijau: wajah siap. Oranye: baca keterangan di atas kotak.</p>
      <button className="primary wide" onClick={test} disabled={!lane || testing}>
        {testing ? "Mengenali… lihat ke kamera" : "Tes wajah"}
      </button>
    </section>
  );
}

function CrewPanel({
  crews,
  companies,
  lane,
  reload,
  onNotice,
  clearFaceResult,
}: {
  crews: Crew[];
  companies: Company[];
  lane: string | null;
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  clearFaceResult: () => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  async function act(crew: Crew, run: () => Promise<unknown>, done: string, start: string | null = null) {
    setBusy(crew.id);
    clearFaceResult(); // an old face-test result would no longer be true after this
    onNotice(start);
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

  return (
    <section className="card">
      <div className="card-head">
        <h2>Crew &amp; wajah</h2>
        <button onClick={() => setAdding(!adding)}>{adding ? "Tutup" : "+ Tambah crew"}</button>
      </div>
      {adding && (
        <AddCrew
          companies={companies}
          onAdded={async (crew) => {
            onNotice(`${crew.name} (${crew.code}) ditambahkan`);
            setAdding(false);
            await reload();
          }}
          onError={(e) => onNotice(errorText(e))}
        />
      )}
      <div className="crews">
        {crews.map((crew) => (
          <div className="crew" key={crew.id}>
            <span className="avatar">{initials(crew.name)}</span>
            <div className="who">
              <strong>{crew.name}</strong>
              <span>
                {crew.code} · {crew.role === "AMT" ? "AMT" : "Driver"} · {crew.company_name}
              </span>
              <div className="tags">
                <span className={`pill ${crew.consent ? "ok" : "warn"}`}>{crew.consent ? "Izin ✓" : "Belum izin"}</span>
                <span className={`pill ${crew.templates > 0 ? "ok" : "bad"}`}>
                  {crew.templates > 0 ? `${crew.templates} template` : "Belum ada wajah"}
                </span>
              </div>
            </div>
            <div className="acts">
              <button
                className="primary"
                disabled={!crew.consent || !lane || busy !== null}
                onClick={() =>
                  lane &&
                  act(
                    crew,
                    () => edge.enroll(crew.id, lane),
                    `Wajah ${crew.name} terdaftar`,
                    `${crew.name}: lihat lurus ke kamera wajah, foto diambil otomatis…`,
                  )
                }
              >
                {busy === crew.id ? "Memproses…" : crew.templates > 0 ? "Daftar ulang" : "Daftarkan wajah"}
              </button>
              {crew.templates > 0 && (
                <button
                  className="danger"
                  disabled={busy !== null}
                  onClick={() =>
                    window.confirm(`Hapus wajah ${crew.name}?`) &&
                    act(crew, () => edge.deleteFace(crew.id), `Wajah ${crew.name} dihapus`)
                  }
                >
                  Hapus
                </button>
              )}
              <button
                disabled={busy !== null}
                onClick={() =>
                  (!crew.consent ||
                    window.confirm(`Cabut izin ${crew.name}?${crew.templates > 0 ? " Wajahnya ikut dihapus." : ""}`)) &&
                  act(
                    crew,
                    () => edge.setConsent(crew.id, !crew.consent),
                    crew.consent ? `Izin ${crew.name} dicabut, wajah dihapus` : `Izin ${crew.name} dicatat`,
                  )
                }
              >
                {crew.consent ? "Cabut izin" : "Beri izin"}
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function AddCrew({
  companies,
  onAdded,
  onError,
}: {
  companies: Company[];
  onAdded: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("AMT");
  const [companyCode, setCompanyCode] = useState("");
  const [consent, setConsent] = useState(false);
  const [saving, setSaving] = useState(false);
  const fitting = companies.filter((c) => c.kind === (role === "AMT" ? "TRANSPORTER" : "AGENT"));
  const company = fitting.some((c) => c.code === companyCode) ? companyCode : (fitting[0]?.code ?? "");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await onAdded(await edge.createCrew({ name, role, company_code: company, consent }));
      setName("");
      setConsent(false);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <input type="text" placeholder="Nama crew" aria-label="Nama" value={name} onChange={(e) => setName(e.target.value)} required minLength={3} />
      <div className="row">
        <select aria-label="Peran" value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="AMT">AMT (skid tank)</option>
          <option value="DRIVER">Driver (truk agen)</option>
        </select>
        <select aria-label="Perusahaan" value={company} onChange={(e) => setCompanyCode(e.target.value)}>
          {fitting.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </select>
      </div>
      <label className="check">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>Crew menyetujui pengambilan dan pemrosesan data biometrik wajah (UU 27/2022 PDP).</span>
      </label>
      <button type="submit" className="primary" disabled={saving || name.trim().length < 3 || !company}>
        {saving ? "Menyimpan…" : "Simpan crew"}
      </button>
    </form>
  );
}

function PlatePanel({ onNotice }: { onNotice: (text: string | null) => void }) {
  const [sources, setSources] = useState<AnprSource[]>([]);
  const [source, setSource] = useState<string | null>(null);
  const [reading, setReading] = useState(false);
  const [result, setResult] = useState<PlateRead | null>(null);

  useEffect(() => {
    edge
      .anprSources()
      .then((list) => {
        setSources(list);
        setSource(list[0]?.id ?? null);
      })
      .catch((e: unknown) => onNotice(errorText(e)));
  }, [onNotice]);

  async function read() {
    if (!source) return;
    setReading(true);
    setResult(null);
    onNotice(null);
    try {
      setResult(await edge.readPlate(source));
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setReading(false);
    }
  }

  return (
    <section className="card">
      <div className="card-head">
        <h2>Nomor plat (ANPR)</h2>
        <span className="muted">Kamera atau video uji</span>
      </div>
      {sources.length > 1 && (
        <div className="pills" role="group" aria-label="Sumber kamera">
          {sources.map((s) => (
            <button
              key={s.id}
              aria-pressed={s.id === source}
              onClick={() => {
                setSource(s.id);
                setResult(null);
              }}
            >
              {s.label}
            </button>
          ))}
        </div>
      )}
      <Viewer
        src={source ? platePreviewUrl(source) : null}
        label={sources.find((s) => s.id === source)?.label ?? null}
        empty="Belum ada sumber kamera"
      >
        {result?.plate && <span className="glass ok">{result.plate}</span>}
      </Viewer>
      <p className="hint">Kotak oranye: teks terdeteksi. Hijau: dibaca sebagai plat.</p>
      <button className="primary wide" onClick={read} disabled={!source || reading}>
        {reading ? "Membaca plat…" : "Baca plat"}
      </button>
      {result && <PlateCard result={result} />}
    </section>
  );
}

function PlateCard({ result }: { result: PlateRead }) {
  if (!result.plate) {
    return (
      <div className="result dark" role="status">
        <strong>Plat tidak terbaca</strong>
        <div className="muted">Arahkan kamera ke plat, lalu coba lagi.</div>
      </div>
    );
  }
  return (
    <div className="result dark" role="status">
      <div className="muted">Hasil baca</div>
      <div className="plate">{result.plate}</div>
      <div className="votes" aria-label={`${result.votes} dari ${result.frames} frame setuju`}>
        {Array.from({ length: result.frames }, (_, i) => (
          <i key={i} className={i < result.votes ? "on" : ""} />
        ))}
      </div>
      <div className="muted">
        {result.votes}/{result.frames} frame setuju · conf {result.conf.toFixed(2)} · OCR “{result.raw_text}”
      </div>
      <p className="verdict">
        {result.vehicle ? (
          <>
            <span className="pill ok">Terdaftar</span> {VEHICLE_TYPE[result.vehicle.type] ?? result.vehicle.type} ·{" "}
            {result.vehicle.company}
          </>
        ) : (
          <span className="pill warn">Tidak terdaftar di data kendaraan</span>
        )}
      </p>
    </div>
  );
}
