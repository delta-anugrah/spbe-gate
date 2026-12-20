import { PertaPasMark } from "@/components/perta-pas-mark";

/** The installed app's opening screen: CSS only (globals.css `.splash`), shown once per page load, never in a browser tab. */
export function Splash({ title, version }: { title: string; version: string }) {
  return (
    <div className="splash" aria-hidden="true">
      <div className="splash-mark">
        <PertaPasMark />
      </div>
      <div className="splash-name">{title}</div>
      <div className="splash-bar">
        <span />
      </div>
      {version && <small className="splash-version">{version}</small>}
    </div>
  );
}
