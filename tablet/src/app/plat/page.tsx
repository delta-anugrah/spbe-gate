"use client";

import { useEffect, useState } from "react";

import { Shell } from "@/components/shell";
import { Viewer } from "@/components/viewer";
import { type AnprSource, edge, type PlateCapture, plateCaptureUrl, platePreviewUrl } from "@/lib/api";
import { errorText } from "@/lib/messages";

const VEHICLE_TYPE: Record<string, string> = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };
const TIME = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
const POLL_MS = 1000;

export default function PlatePage() {
  const [notice, setNotice] = useState<string | null>(null);
  const [sources, setSources] = useState<AnprSource[]>([]);
  const [source, setSource] = useState<string | null>(null);
  const [capture, setCapture] = useState<PlateCapture | null>(null);
  const [playing, setPlaying] = useState<boolean | null>(null); // null: a live camera, no controls
  const isVideo = sources.find((s) => s.id === source)?.video ?? false;

  useEffect(() => {
    if (!source || !isVideo) return;
    edge
      .playback(source)
      .then((p) => setPlaying(p.playing))
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [source, isVideo]);

  async function togglePlayback() {
    if (!source || playing === null) return;
    try {
      setPlaying((await edge.setPlayback(source, !playing)).playing);
    } catch (e) {
      setNotice(errorText(e));
    }
  }

  useEffect(() => {
    edge
      .anprSources()
      .then((list) => {
        setSources(list);
        setSource(list[0]?.id ?? null);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, []);

  // The live view reads plates as it plays; ask every second for the last plate it read.
  useEffect(() => {
    if (!source) return;
    let active = true;
    const poll = () =>
      edge
        .plateCapture(source)
        .then((c) => active && setCapture(c))
        .catch(() => {}); // a down edge shows on the Database pill; the next poll tries again
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [source]);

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
            <span className="muted">Langsung, plat dibaca terus</span>
          </div>
          {sources.length > 1 && (
            <div className="choices" role="group" aria-label="Sumber kamera">
              {sources.map((s) => (
                <button
                  key={s.id}
                  aria-pressed={s.id === source}
                  onClick={() => {
                    setSource(s.id);
                    setCapture(null);
                    setPlaying(null);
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
            live={playing !== false}
          >
            {playing === false && <span className="glass">Dijeda</span>}
          </Viewer>
          {playing !== null && (
            <button className={`wide${playing ? "" : " primary"}`} onClick={togglePlayback}>
              {playing ? "⏸ Jeda video" : "▶ Putar video"}
            </button>
          )}
        </section>
        <section className="panel">
          <div className="panel-head">
            <h2>Hasil baca</h2>
            <span className="muted">Gambar berganti saat plat lain terbaca</span>
          </div>
          {source && capture ? (
            <CaptureView source={source} capture={capture} />
          ) : (
            <p className="muted" role="status">
              Menunggu plat terbaca di kamera…
            </p>
          )}
        </section>
      </div>
    </Shell>
  );
}

function CaptureView({ source, capture }: { source: string; capture: PlateCapture }) {
  return (
    <div className="capture" role="status">
      <Viewer
        src={plateCaptureUrl(source, capture.at)}
        label={`Tertangkap ${TIME.format(new Date(capture.at))} WIB`}
        empty=""
        live={false}
      />
      <div className="plate">{capture.plate}</div>
      <p className="muted">
        conf {capture.conf.toFixed(2)} · OCR “{capture.raw_text}”
      </p>
      <p>
        {capture.vehicle ? (
          <>
            <span className="tag ok">Terdaftar</span> {VEHICLE_TYPE[capture.vehicle.type] ?? capture.vehicle.type} ·{" "}
            {capture.vehicle.company}
          </>
        ) : (
          <span className="tag warn">Tidak terdaftar di data kendaraan</span>
        )}
      </p>
    </div>
  );
}
