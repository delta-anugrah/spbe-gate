/** A voice clip's address; the app's version in it makes a tablet fetch the clips once per release, then never again (next.config.ts). */
export function clipUrl(clip: string): string {
  const version =
    typeof document === "undefined" ? undefined : document.documentElement.dataset.version;
  return `/suara/${clip}.mp3${version ? `?v=${encodeURIComponent(version)}` : ""}`;
}
