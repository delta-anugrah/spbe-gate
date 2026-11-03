"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { ApiError, type Company, type Crew, edge, type Role, type VerifyResult } from "@/lib/api";
import { message } from "@/lib/messages";

type Action = "enroll" | "delete" | "consent";

function errorText(e: unknown): string {
  return e instanceof ApiError ? message(e.reason) : "Edge tidak bisa dihubungi";
}

export default function WajahPage() {
  const [lane, setLane] = useState<string | null>(null);
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [busy, setBusy] = useState<{ crewId: string; action: Action } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<VerifyResult | null>(null);

  const reload = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.faceCameras(), edge.companies(), edge.crews()])
      .then(([cameras, companyList, crewList]) => {
        setLane(cameras[0]?.lane ?? null);
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  async function act(crew: Crew, action: Action, run: () => Promise<unknown>, done: string) {
    setBusy({ crewId: crew.id, action });
    setResult(null); // an old face-test result would no longer be true after this
    setNotice(action === "enroll" ? `${crew.name}: lihat lurus ke kamera, foto diambil otomatis…` : null);
    try {
      await run();
      setNotice(done);
      await reload();
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function testFace() {
    if (!lane) return;
    setTesting(true);
    setResult(null);
    setNotice(null);
    try {
      setResult(await edge.verify(lane));
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setTesting(false);
    }
  }

  return (
    <main className="page">
      <a href="/" className="muted">
        ← Beranda
      </a>
      <h1>Wajah crew</h1>
      <p className="muted">
        Daftarkan wajah AMT/driver, lalu tes pengenalannya. Wajah disimpan hanya sebagai template terenkripsi,
        tanpa foto.
      </p>
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}

      <div className="grid">
        <section className="panel">
          <h2>Kamera {lane ?? ""}</h2>
          {lane ? (
            // plain <img>: a live MJPEG stream, nothing for next/image to optimize
            <img className="camera" src={`/api/cameras/${lane}/face.mjpg`} alt="Kamera wajah langsung" />
          ) : (
            <p>Kamera wajah tidak ditemukan</p>
          )}
          <p className="muted">Kotak hijau: wajah siap. Oranye: baca keterangan di atas kotak.</p>
          <button onClick={testFace} disabled={!lane || testing || busy !== null}>
            {testing ? "Mengenali… lihat ke kamera" : "Tes wajah"}
          </button>
          {result && <VerifyCard result={result} />}
        </section>

        <section className="panel">
          <h2>Tambah crew</h2>
          <AddCrew
            companies={companies}
            onAdded={async (crew) => {
              setNotice(`${crew.name} (${crew.code}) ditambahkan`);
              await reload();
            }}
            onError={(e) => setNotice(errorText(e))}
          />
        </section>
      </div>

      <section className="panel">
        <h2>Daftar crew</h2>
        <table>
          <thead>
            <tr>
              <th>Kode</th>
              <th>Nama</th>
              <th>Peran</th>
              <th>Perusahaan</th>
              <th>Izin biometrik</th>
              <th>Wajah</th>
              <th>Aksi</th>
            </tr>
          </thead>
          <tbody>
            {crews.map((crew) => {
              const enrolling = busy?.crewId === crew.id && busy.action === "enroll";
              return (
                <tr key={crew.id}>
                  <td>{crew.code}</td>
                  <td>{crew.name}</td>
                  <td>{crew.role === "AMT" ? "AMT" : "Driver"}</td>
                  <td>{crew.company_name}</td>
                  <td>
                    <span className={`pill ${crew.consent ? "ok" : "warn"}`}>{crew.consent ? "Setuju" : "Belum"}</span>
                  </td>
                  <td>
                    <span className={`pill ${crew.templates > 0 ? "ok" : "bad"}`}>
                      {crew.templates > 0 ? `${crew.templates} template` : "Belum ada"}
                    </span>
                  </td>
                  <td className="actions">
                    <button
                      disabled={!crew.consent || !lane || busy !== null || testing}
                      onClick={() =>
                        lane && act(crew, "enroll", () => edge.enroll(crew.id, lane), `Wajah ${crew.name} terdaftar`)
                      }
                    >
                      {enrolling ? "Mengambil foto…" : crew.templates > 0 ? "Daftar ulang" : "Daftarkan wajah"}
                    </button>
                    {crew.templates > 0 && (
                      <button
                        className="danger"
                        disabled={busy !== null}
                        onClick={() =>
                          window.confirm(`Hapus wajah ${crew.name}?`) &&
                          act(crew, "delete", () => edge.deleteFace(crew.id), `Wajah ${crew.name} dihapus`)
                        }
                      >
                        Hapus wajah
                      </button>
                    )}
                    <button
                      className="secondary"
                      disabled={busy !== null}
                      onClick={() =>
                        (crew.consent ? window.confirm(`Cabut izin ${crew.name}? Wajahnya ikut dihapus.`) : true) &&
                        act(
                          crew,
                          "consent",
                          () => edge.setConsent(crew.id, !crew.consent),
                          crew.consent ? `Izin ${crew.name} dicabut, wajah dihapus` : `Izin ${crew.name} dicatat`,
                        )
                      }
                    >
                      {crew.consent ? "Cabut izin" : "Beri izin"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function VerifyCard({ result }: { result: VerifyResult }) {
  const crew = result.reason === "MATCH" ? result.crew : null;
  return (
    <div className={`result ${crew ? "ok" : "bad"}`} role="status">
      <strong>{crew ? `Cocok: ${crew.name} (${crew.code})` : message(result.reason)}</strong>
      <div className="muted">
        skor {result.score.toFixed(2)} · live {result.live_score.toFixed(2)} · {result.frames_used} frame
      </div>
    </div>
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
      const crew = await edge.createCrew({ name, role, company_code: company, consent });
      setName("");
      setConsent(false);
      await onAdded(crew);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <label>
        Nama
        <input type="text" value={name} onChange={(e) => setName(e.target.value)} required minLength={3} />
      </label>
      <label>
        Peran
        <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="AMT">AMT (skid tank)</option>
          <option value="DRIVER">Driver (truk agen)</option>
        </select>
      </label>
      <label>
        Perusahaan
        <select value={company} onChange={(e) => setCompanyCode(e.target.value)}>
          {fitting.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </select>
      </label>
      <label className="check">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>Crew menyetujui pengambilan dan pemrosesan data biometrik wajah (UU 27/2022 PDP).</span>
      </label>
      <button type="submit" disabled={saving || name.trim().length < 3 || !company}>
        {saving ? "Menyimpan…" : "Simpan crew"}
      </button>
    </form>
  );
}
