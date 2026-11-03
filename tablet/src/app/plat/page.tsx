"use client";

import { useEffect, useState } from "react";

import { Shell } from "@/components/shell";
import { Viewer } from "@/components/viewer";
import { type AnprSource, edge, platePreviewUrl, type PlateRead } from "@/lib/api";
import { errorText } from "@/lib/messages";

const VEHICLE_TYPE: Record<string, string> = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };

export default function PlatePage() {
  const [notice, setNotice] = useState<string | null>(null);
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
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  async function read() {
    if (!source) return;
    setReading(true);
    setResult(null);
    setNotice(null);
    try {
      setResult(await edge.readPlate(source));
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setReading(false);
    }
  }

  return (
    <Shell view="plate" title="Nomor plat" subtitle="Baca plat kendaraan (ANPR)">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <div className="columns">
        <section className="panel">
          <div className="panel-head">
            <h2>Kamera</h2>
            <span className="muted">Kamera ANPR atau video uji</span>
          </div>
          {sources.length > 1 && (
            <div className="choices" role="group" aria-label="Sumber kamera">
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
        </section>
        <section className="panel">
          <div className="panel-head">
            <h2>Hasil baca</h2>
          </div>
          {result ? (
            <PlateResult result={result} />
          ) : (
            <p className="muted" role="status">
              {reading ? "Membaca plat dari beberapa frame…" : "Tekan Baca plat saat kendaraan di depan kamera."}
            </p>
          )}
        </section>
      </div>
    </Shell>
  );
}

function PlateResult({ result }: { result: PlateRead }) {
  if (!result.plate) {
    return (
      <div role="status">
        <strong>Plat tidak terbaca</strong>
        <p className="muted">Arahkan kamera ke plat, lalu coba lagi.</p>
      </div>
    );
  }
  return (
    <div role="status">
      <div className="plate">{result.plate}</div>
      <div className="votes" aria-label={`${result.votes} dari ${result.frames} frame setuju`}>
        {Array.from({ length: result.frames }, (_, i) => (
          <i key={i} className={i < result.votes ? "on" : ""} />
        ))}
      </div>
      <p className="muted">
        {result.votes}/{result.frames} frame setuju · conf {result.conf.toFixed(2)} · OCR “{result.raw_text}”
      </p>
      <p>
        {result.vehicle ? (
          <>
            <span className="tag ok">Terdaftar</span> {VEHICLE_TYPE[result.vehicle.type] ?? result.vehicle.type} ·{" "}
            {result.vehicle.company}
          </>
        ) : (
          <span className="tag warn">Tidak terdaftar di data kendaraan</span>
        )}
      </p>
    </div>
  );
}
