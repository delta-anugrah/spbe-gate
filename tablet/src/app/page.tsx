"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { Shell } from "@/components/shell";
import { Viewer } from "@/components/viewer";
import { type Company, type Crew, edge, facePreviewUrl, type Role, type VerifyResult } from "@/lib/api";
import { errorText, message } from "@/lib/messages";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");
}

export default function FacePage() {
  const [lane, setLane] = useState<string | null>(null);
  const [cameraOn, setCameraOn] = useState(true);
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [faceResult, setFaceResult] = useState<VerifyResult | null>(null);

  const reloadCrews = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.faceCameras(), edge.companies(), edge.crews()])
      .then(([cameras, companyList, crewList]) => {
        setLane(cameras[0]?.lane ?? null);
        setCameraOn(cameras[0]?.on ?? true);
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  return (
    <Shell view="face" title="Face ID" subtitle="Verifikasi wajah crew">
      <section className="tally">
        <div className="panel">
          <span className="label">Crew</span>
          <b className="big">{crews.length}</b>
        </div>
        <div className="panel">
          <span className="label">Wajah terdaftar</span>
          <b className="big">{crews.filter((c) => c.templates > 0).length}</b>
        </div>
        <div className="panel">
          <span className="label">Izin biometrik</span>
          <b className="big">{crews.filter((c) => c.consent).length}</b>
        </div>
      </section>

      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}

      <div className="columns">
        <FacePanel
          lane={lane}
          on={cameraOn}
          setOn={setCameraOn}
          result={faceResult}
          setResult={setFaceResult}
          onNotice={setNotice}
        />
        <CrewPanel
          crews={crews}
          companies={companies}
          lane={cameraOn ? lane : null}
          reload={reloadCrews}
          onNotice={setNotice}
          clearFaceResult={() => setFaceResult(null)}
        />
      </div>
    </Shell>
  );
}

function FacePanel({
  lane,
  on,
  setOn,
  result,
  setResult,
  onNotice,
}: {
  lane: string | null;
  on: boolean;
  setOn: (on: boolean) => void;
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

  // off on the edge itself: the webcam closes at once, whatever else is reading it
  async function switchCamera() {
    if (!lane) return;
    setResult(null);
    onNotice(null);
    try {
      setOn((await edge.setFaceCamera(lane, !on)).on);
    } catch (e) {
      onNotice(errorText(e));
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>Kamera wajah</h2>
          <span className="muted">Tes wajah crew yang terdaftar</span>
        </div>
        {lane && (
          <button className={on ? undefined : "primary"} onClick={switchCamera} disabled={testing}>
            {on ? "Matikan kamera" : "Nyalakan kamera"}
          </button>
        )}
      </div>
      <Viewer
        src={lane && on ? facePreviewUrl(lane) : null}
        label={lane ? `Lane ${lane}` : null}
        empty={lane ? "Kamera dimatikan" : "Kamera wajah tidak ditemukan"}
      >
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
      <p className="hint">Kotak hijau: wajah siap. Oranye: ikuti petunjuk di atas kotak.</p>
      <button className="primary wide" onClick={test} disabled={!lane || !on || testing}>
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
    <section className="panel">
      <div className="panel-head">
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
                <span className={`tag ${crew.consent ? "ok" : "warn"}`}>{crew.consent ? "Izin ✓" : "Belum izin"}</span>
                <span className={`tag ${crew.templates > 0 ? "ok" : "bad"}`}>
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
                  Hapus wajah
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
              <button
                className="danger"
                disabled={busy !== null}
                onClick={() =>
                  window.confirm(`Hapus crew ${crew.name} (${crew.code})? Data wajahnya ikut dihapus.`) &&
                  act(crew, () => edge.deleteCrew(crew.id), `Crew ${crew.name} dihapus`)
                }
              >
                Hapus crew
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
