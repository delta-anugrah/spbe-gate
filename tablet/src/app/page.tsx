"use client";

import { useState } from "react";

import { CameraSwitch, FaceView, useFaceCamera } from "@/components/face-camera";
import { Shell } from "@/components/shell";
import { edge, type VerifyResult } from "@/lib/api";
import { errorText, message } from "@/lib/messages";

/** Absen / izin masuk: the crew looks at the camera, the edge says who it is (1:N). */
export default function CheckPage() {
  const [notice, setNotice] = useState<string | null>(null);
  const { camera, toggle } = useFaceCamera(setNotice);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<VerifyResult | null>(null);
  const crew = result?.reason === "MATCH" ? result.crew : null;

  async function check() {
    if (!camera) return;
    setChecking(true);
    setResult(null);
    setNotice(null);
    try {
      setResult(await edge.verify(camera.lane));
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setChecking(false);
    }
  }

  return (
    <Shell view="check" title="Absen Face ID" subtitle="Cek wajah crew untuk absen / izin masuk">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <section className="panel">
        <div className="panel-head">
          <h2>Kamera wajah</h2>
          <CameraSwitch
            camera={camera}
            onClick={() => {
              setResult(null);
              void toggle();
            }}
            disabled={checking}
          />
        </div>
        <FaceView camera={camera} big>
          {result && (
            <div className={`verdict ${crew ? "ok" : "bad"}`} role="status">
              <strong>{crew ? `Cocok: ${crew.name}` : message(result.reason)}</strong>
              {crew && (
                <span>
                  {crew.code} · {crew.role === "AMT" ? "AMT" : "Driver"} · {crew.company_name}
                </span>
              )}
              <span>
                skor {result.score.toFixed(2)} · live {result.live_score.toFixed(2)} · {result.frames_used} frame
              </span>
            </div>
          )}
        </FaceView>
        <button className="primary wide large" onClick={check} disabled={!camera?.on || checking}>
          {checking ? "Mengenali… lihat ke kamera" : "Cek wajah"}
        </button>
      </section>
    </Shell>
  );
}
