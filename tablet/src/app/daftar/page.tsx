"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";

import { CameraSwitch, FaceView, useFaceCamera } from "@/components/face-camera";
import { useModal } from "@/components/modal";
import { Shell } from "@/components/shell";
import { ApiError, type Company, type Crew, edge, type FaceCamera, type FaceDraft, type Role } from "@/lib/api";
import { errorText } from "@/lib/messages";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");
}

/** Daftar Face ID: the face first (with the crew's consent), then the crew's data. */
export default function RegisterPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const { camera, toggle } = useFaceCamera(setNotice);
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<FaceDraft | null>(null);
  const lane = camera?.on ? camera.lane : null; // taking a face needs the camera on

  const reloadCrews = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.crews()])
      .then(([companyList, crewList]) => {
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  async function saved(crew: Crew) {
    setNotice(`${crew.name} (${crew.code}) terdaftar dengan ${crew.templates} foto wajah`);
    setDraft(null);
    setConsent(false); // the next crew is asked again
    await reloadCrews();
  }

  function failed(e: unknown) {
    setNotice(errorText(e));
    if (e instanceof ApiError && e.reason === "FACE_DRAFT_GONE") setDraft(null);
  }

  return (
    <Shell view="register" title="Daftar Face ID" subtitle="Wajah dulu, lalu data crew">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}

      <div className="columns">
        <FaceStep
          camera={camera}
          toggle={toggle}
          lane={lane}
          consent={consent}
          setConsent={setConsent}
          draft={draft}
          setDraft={setDraft}
          onNotice={setNotice}
        />
        <CrewStep companies={companies} draft={draft} onSaved={saved} onError={failed} />
      </div>

      <CrewList crews={crews} lane={lane} reload={reloadCrews} onNotice={setNotice} />
    </Shell>
  );
}

function FaceStep({
  camera,
  toggle,
  lane,
  consent,
  setConsent,
  draft,
  setDraft,
  onNotice,
}: {
  camera: FaceCamera | null;
  toggle: () => Promise<void>;
  lane: string | null;
  consent: boolean;
  setConsent: (consent: boolean) => void;
  draft: FaceDraft | null;
  setDraft: (draft: FaceDraft | null) => void;
  onNotice: (text: string | null) => void;
}) {
  const [capturing, setCapturing] = useState(false);

  async function capture() {
    if (!lane) return;
    setCapturing(true);
    onNotice("Lihat lurus ke kamera, foto diambil otomatis…");
    try {
      setDraft(await edge.captureFace(lane, consent));
      onNotice("Wajah siap. Lanjut isi data crew.");
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setCapturing(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>1. Ambil wajah</h2>
        <CameraSwitch camera={camera} onClick={() => void toggle()} disabled={capturing} />
      </div>
      <FaceView camera={camera}>
        {draft && <span className="glass ok">Wajah siap · {draft.templates} foto</span>}
      </FaceView>
      <label className="check">
        <input
          type="checkbox"
          checked={consent}
          disabled={capturing || draft !== null}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>Crew menyetujui pengambilan dan pemrosesan data biometrik wajah (UU 27/2022 PDP).</span>
      </label>
      {draft ? (
        <button className="wide" onClick={() => setDraft(null)}>
          Ulangi ambil wajah
        </button>
      ) : (
        <button className="primary wide" onClick={capture} disabled={!consent || !lane || capturing}>
          {capturing ? "Mengambil wajah…" : "Ambil wajah"}
        </button>
      )}
    </section>
  );
}

function CrewStep({
  companies,
  draft,
  onSaved,
  onError,
}: {
  companies: Company[];
  draft: FaceDraft | null;
  onSaved: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("AMT");
  const [companyCode, setCompanyCode] = useState("");
  const [saving, setSaving] = useState(false);
  const fitting = companies.filter((c) => c.kind === (role === "AMT" ? "TRANSPORTER" : "AGENT"));
  const company = fitting.some((c) => c.code === companyCode) ? companyCode : (fitting[0]?.code ?? "");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!draft) return;
    setSaving(true);
    try {
      const crew = await edge.createCrew({ name, role, company_code: company, consent: true, face_token: draft.token });
      setName("");
      await onSaved(crew);
    } catch (err) {
      onError(err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>2. Data crew</h2>
      </div>
      {!draft && <p className="hint">Ambil wajah dulu, lalu isi data crew di sini.</p>}
      <form onSubmit={submit}>
        <fieldset disabled={!draft || saving}>
          <input
            type="text"
            name="name"
            autoComplete="off"
            placeholder="Nama crew"
            aria-label="Nama"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            minLength={3}
          />
          <div className="row">
            <select name="role" autoComplete="off" aria-label="Peran" value={role} onChange={(e) => setRole(e.target.value as Role)}>
              <option value="AMT">AMT (skid tank)</option>
              <option value="DRIVER">Driver (truk agen)</option>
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
          <button type="submit" className="primary" disabled={name.trim().length < 3 || !company}>
            {saving ? "Menyimpan…" : "Simpan crew"}
          </button>
        </fieldset>
      </form>
    </section>
  );
}

function CrewList({
  crews,
  lane,
  reload,
  onNotice,
}: {
  crews: Crew[];
  lane: string | null;
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const { confirm, modal } = useModal();

  async function act(crew: Crew, run: () => Promise<unknown>, done: string, start: string | null = null) {
    setBusy(crew.id);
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

  async function removeFace(crew: Crew) {
    const ok = await confirm({ title: `Hapus wajah ${crew.name}?`, confirmLabel: "Hapus wajah", danger: true });
    if (ok) await act(crew, () => edge.deleteFace(crew.id), `Wajah ${crew.name} dihapus`);
  }

  async function toggleConsent(crew: Crew) {
    const ok =
      !crew.consent || // giving consent needs no confirmation
      (await confirm({
        title: `Cabut izin ${crew.name}?`,
        message: crew.templates > 0 ? "Wajahnya ikut dihapus." : undefined,
        confirmLabel: "Cabut izin",
        danger: true,
      }));
    if (ok) {
      const done = crew.consent ? `Izin ${crew.name} dicabut, wajah dihapus` : `Izin ${crew.name} dicatat`;
      await act(crew, () => edge.setConsent(crew.id, !crew.consent), done);
    }
  }

  async function removeCrew(crew: Crew) {
    const ok = await confirm({
      title: `Hapus crew ${crew.name} (${crew.code})?`,
      message: "Data wajahnya ikut dihapus.",
      confirmLabel: "Hapus crew",
      danger: true,
    });
    if (ok) await act(crew, () => edge.deleteCrew(crew.id), `Crew ${crew.name} dihapus`);
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Crew terdaftar</h2>
        <span className="muted">
          {crews.length} crew · {crews.filter((c) => c.templates > 0).length} wajah terdaftar ·{" "}
          {crews.filter((c) => c.consent).length} izin biometrik
        </span>
      </div>
      {crews.length === 0 && <p className="muted">Belum ada crew. Daftarkan wajahnya di atas.</p>}
      <div className="crews wide">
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
                <button className="danger" disabled={busy !== null} onClick={() => void removeFace(crew)}>
                  Hapus wajah
                </button>
              )}
              <button disabled={busy !== null} onClick={() => void toggleConsent(crew)}>
                {crew.consent ? "Cabut izin" : "Beri izin"}
              </button>
              <button className="danger" disabled={busy !== null} onClick={() => void removeCrew(crew)}>
                Hapus crew
              </button>
            </div>
          </div>
        ))}
      </div>
      {modal}
    </section>
  );
}
